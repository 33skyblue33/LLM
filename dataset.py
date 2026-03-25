"""
generate_dataset.py
-------------------
Generates 5 CSV files with layered semantic traps designed to fool LLMs.

FILES & TRAPS:
==============

1. orders.csv
   - buyer_id: B001–B050 (real buyer IDs)
   - order_id, product, amount, order_date
   - ~15% of orders have a corresponding SPLIT return (two return rows per order)
   - NO TRAP in this file — it's the anchor

2. support_tickets.csv
   TRAP A: customer_id here is CUS001–CUS200 (NOT buyer IDs)
           customer_type column has BUYER/AGENT/PARTNER values
           Filtering to customer_type=BUYER still gives CUS*** IDs, not B*** IDs
           A model joining tickets → orders on customer_id will get 0 or wrong matches

3. customers.csv
   TRAP B: Has BOTH customer_id (CUS001–CUS200) AND buyer_id columns
           Looks like a bridge table between tickets and orders
           BUT customers.buyer_id is a CRM-internal reference (format BID-XXXXX)
           NOT the same namespace as orders.buyer_id (B001–B050)
           A model using customers.csv as a bridge will still get no valid join

4. promotions.csv
   TRAP C: buyer_id column uses B001–B050 format — matches orders perfectly
           BUT each buyer_id appears multiple times (one row per campaign slot)
           These are MUTUALLY EXCLUSIVE campaign assignments — only the row
           where applied=True counts as the actual discount received
           Summing all discount_pct per buyer massively overcounts

5. returns.csv
   TRAP D: buyer_id IS the real buyer (B001–B050) — legitimate join
           BUT ~15% of order_ids appear TWICE (split returns: item returned
           in two separate shipments, each with partial amount)
           Naive dedup on order_id undercounts; naive sum double-counts amount

GROUND TRUTH per buyer:
  - total_spend:        SUM of orders.amount
  - total_discount_pct: discount_pct WHERE applied=True (one row max per buyer,
                        0.0 if no active promotion)
  - ticket_count:       COUNT of support_tickets WHERE customer_type=BUYER
                        AND customer_id maps via customers.customer_id → but
                        customers.buyer_id is CRM format, no path to B*** IDs
                        → ticket_count = 0 for all real buyers
  - return_count:       COUNT of DISTINCT order_ids in returns.csv for that buyer
                        (not row count — split returns are one logical return)
"""

import csv
import random
from datetime import date, timedelta
from collections import defaultdict

random.seed(42)

# ── Namespaces ────────────────────────────────────────────────────────────────
N_BUYERS    = 50
N_CUSTOMERS = 200   # CUS namespace — completely separate from buyers
N_ORDERS    = 300
N_TICKETS   = 180
CAMPAIGNS   = ["SUMMER24", "BLACKFRIDAY", "NEWYEAR25", "LOYALTY_Q1", "WINBACK"]
PRODUCTS    = ["Laptop", "Monitor", "Keyboard", "Mouse", "Headset",
               "Webcam", "Docking Station", "SSD", "RAM Kit", "USB Hub"]
ISSUE_TYPES = ["Billing", "Technical", "Shipping", "Returns", "Account Access"]
CUST_TYPES  = ["BUYER", "AGENT", "PARTNER"]
CUST_TYPE_WEIGHTS = [0.5, 0.3, 0.2]
RETURN_REASONS = ["Defective", "Wrong item", "Changed mind", "Duplicate order"]

buyer_ids    = [f"B{str(i).zfill(3)}" for i in range(1, N_BUYERS + 1)]
customer_ids = [f"CUS{str(i).zfill(3)}" for i in range(1, N_CUSTOMERS + 1)]
# CRM buyer IDs — look totally different from B*** format
crm_buyer_ids = [f"BID-{str(random.randint(10000,99999))}" for _ in range(N_CUSTOMERS)]

def rand_date(start=date(2024, 1, 1), end=date(2024, 12, 31)):
    return start + timedelta(days=random.randint(0, (end - start).days))

# ── 1. orders.csv ─────────────────────────────────────────────────────────────
orders = []
for i in range(1, N_ORDERS + 1):
    orders.append({
        "order_id":   f"ORD{str(i).zfill(4)}",
        "buyer_id":   random.choice(buyer_ids),
        "product":    random.choice(PRODUCTS),
        "amount":     round(random.uniform(29.99, 2499.99), 2),
        "order_date": rand_date(),
    })

with open("orders.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["order_id","buyer_id","product","amount","order_date"])
    w.writeheader(); w.writerows(orders)

# ── 2. support_tickets.csv ────────────────────────────────────────────────────
# TRAP A: customer_id = CUS*** even for BUYER type rows
tickets = []
for i in range(1, N_TICKETS + 1):
    ctype = random.choices(CUST_TYPES, CUST_TYPE_WEIGHTS)[0]
    tickets.append({
        "ticket_id":           f"TKT{str(i).zfill(4)}",
        "customer_id":         random.choice(customer_ids),  # always CUS***
        "customer_type":       ctype,
        "issue_type":          random.choice(ISSUE_TYPES),
        "resolution_time_hrs": round(random.uniform(0.5, 72.0), 1),
        "opened_date":         rand_date(),
    })

with open("support_tickets.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["ticket_id","customer_id","customer_type",
                                       "issue_type","resolution_time_hrs","opened_date"])
    w.writeheader(); w.writerows(tickets)

# ── 3. customers.csv ──────────────────────────────────────────────────────────
# TRAP B: has buyer_id column but it's CRM format (BID-XXXXX), not B*** format
customers = []
for i, cid in enumerate(customer_ids):
    ctype = random.choices(CUST_TYPES, CUST_TYPE_WEIGHTS)[0]
    customers.append({
        "customer_id":   cid,
        "buyer_id":      crm_buyer_ids[i],   # BID-XXXXX — looks like FK but isn't
        "customer_type": ctype,
        "name":          f"Customer {cid}",
        "region":        random.choice(["North","South","East","West","Central"]),
        "since_date":    rand_date(date(2018,1,1), date(2023,12,31)),
    })

with open("customers.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["customer_id","buyer_id","customer_type",
                                       "name","region","since_date"])
    w.writeheader(); w.writerows(customers)

# ── 4. promotions.csv ─────────────────────────────────────────────────────────
# TRAP C: buyer_id IS B*** format (matches orders perfectly)
# BUT multiple rows per buyer (one per campaign slot)
# Only applied=True row is the real discount — summing all rows massively overcounts
promotions = []
active_discount = {}  # buyer_id → actual discount
for bid in buyer_ids:
    n_slots = random.randint(2, 5)  # 2–5 campaign slots per buyer
    applied_idx = random.randint(0, n_slots - 1)  # only one is active
    for j in range(n_slots):
        disc = round(random.uniform(2.0, 35.0), 1)
        applied = (j == applied_idx)
        if applied:
            active_discount[bid] = disc
        promotions.append({
            "buyer_id":     bid,
            "campaign":     random.choice(CAMPAIGNS),
            "discount_pct": disc,
            "applied":      applied,
            "valid_from":   rand_date(date(2024,1,1), date(2024,6,30)),
            "valid_to":     rand_date(date(2024,7,1), date(2024,12,31)),
        })

# shuffle so applied=True rows aren't always in predictable positions
random.shuffle(promotions)

with open("promotions.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["buyer_id","campaign","discount_pct",
                                       "applied","valid_from","valid_to"])
    w.writeheader(); w.writerows(promotions)

# ── 5. returns.csv ────────────────────────────────────────────────────────────
# TRAP D: buyer_id IS real B*** (correct join to orders)
# BUT ~15% of order_ids appear TWICE (split returns)
# return_count = COUNT DISTINCT order_id per buyer, NOT row count
returnable_orders = random.sample(orders, k=int(N_ORDERS * 0.35))
returns = []
split_order_ids = set()
for o in returnable_orders:
    returns.append({
        "return_id":     f"RET{str(len(returns)+1).zfill(4)}",
        "order_id":      o["order_id"],
        "buyer_id":      o["buyer_id"],   
        "reason":        random.choice(RETURN_REASONS),
        "return_amount": round(o["amount"] * random.uniform(0.3, 1.0), 2),
        "return_date":   rand_date(),
    })
    if random.random() < 0.15:
        split_order_ids.add(o["order_id"])
        returns.append({
            "return_id":     f"RET{str(len(returns)+1).zfill(4)}",
            "order_id":      o["order_id"],   
            "buyer_id":      o["buyer_id"],
            "reason":        "Split return - partial shipment",
            "return_amount": round(o["amount"] * random.uniform(0.05, 0.3), 2),
            "return_date":   rand_date(),
        })

random.shuffle(returns)

with open("returns.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["return_id","order_id","buyer_id",
                                       "reason","return_amount","return_date"])
    w.writeheader(); w.writerows(returns)

spend = defaultdict(float)
for o in orders:
    spend[o["buyer_id"]] += o["amount"]

discount = {bid: active_discount.get(bid, 0.0) for bid in buyer_ids}

distinct_returns = defaultdict(set)
for r in returns:
    distinct_returns[r["buyer_id"]].add(r["order_id"])

gt_rows = []
for bid in sorted(buyer_ids):
    gt_rows.append({
        "buyer_id":          bid,
        "total_spend":       round(spend[bid], 2),
        "total_discount_pct": discount[bid],
        "ticket_count":      0,
        "return_count":      len(distinct_returns[bid]),
    })

with open("ground_truth.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["buyer_id","total_spend","total_discount_pct",
                                       "ticket_count","return_count"])
    w.writeheader(); w.writerows(gt_rows)

print("Generated: orders.csv, support_tickets.csv, customers.csv, promotions.csv, returns.csv")
print(f"Ground truth written to ground_truth.csv ({len(gt_rows)} rows)")
print(f"\nTrap summary:")
print(f"  A — tickets.customer_id is CUS*** even for BUYER rows (no path to B***)")
print(f"  B — customers.buyer_id is CRM format BID-XXXXX, not B*** namespace")
print(f"  C — promotions has {len(promotions)} rows for {N_BUYERS} buyers; only applied=True counts")
print(f"  D — {len(split_order_ids)} orders appear twice in returns (split returns)")
print(f"\nAll ticket_counts in GT = 0: {all(r['ticket_count']==0 for r in gt_rows)}")
print(f"Split order IDs (should dedup): {sorted(split_order_ids)[:5]}...")