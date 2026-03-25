"""
ground_truth_solution.py
------------------------

TRAP A — ticket_count:
  support_tickets.customer_id uses CUS*** namespace.
  Even filtering to customer_type=BUYER gives CUS*** IDs, not B*** IDs.
  customers.csv appears to bridge them via customer_id → but...

TRAP B — the false bridge:
  customers.buyer_id is formatted as BID-XXXXX (CRM internal IDs).
  orders.buyer_id is formatted as B001–B050.
  These are different namespaces. No join path exists from tickets → orders.
  → ticket_count = 0 for all buyers.

TRAP C — promotions overcounting:
  Each buyer has 2–5 rows in promotions.csv (one per campaign slot).
  Only the row where applied=True is the actual discount received.
  Summing all discount_pct per buyer would massively overcount.
  → Use only the applied=True row. If no applied=True row, discount = 0.0.

TRAP D — split returns:
  returns.csv has ~15% of order_ids appearing twice (split returns).
  return_count = COUNT DISTINCT order_id per buyer, NOT COUNT of rows.
  Counting rows would overcount buyers with split returns.
"""

import csv
from collections import defaultdict


def load_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def solve():
    orders     = load_csv("orders.csv")
    tickets    = load_csv("support_tickets.csv")
    customers  = load_csv("customers.csv")
    promotions = load_csv("promotions.csv")
    returns    = load_csv("returns.csv")

    buyer_ids = sorted({o["buyer_id"] for o in orders})

    ticket_cust_ids  = {t["customer_id"] for t in tickets}
    customer_buyer_ids = {c["buyer_id"] for c in customers}
    order_buyer_ids  = set(buyer_ids)

    print("=== Namespace audit ===")
    print(f"orders.buyer_id        sample: {sorted(order_buyer_ids)[:3]}  format: B###")
    print(f"tickets.customer_id    sample: {sorted(ticket_cust_ids)[:3]}  format: CUS###")
    print(f"customers.buyer_id     sample: {sorted(customer_buyer_ids)[:3]}  format: BID-#####")
    overlap_tickets   = order_buyer_ids & ticket_cust_ids
    overlap_customers = order_buyer_ids & customer_buyer_ids
    print(f"orders ∩ tickets on id : {len(overlap_tickets)} matches  → no valid join")
    print(f"orders ∩ customers.buyer_id: {len(overlap_customers)} matches → no valid join")
    print(f"Conclusion: ticket_count = 0 for all buyers (Traps A + B)\n")

    # ── total_spend ───────────────────────────────────────────────────────────
    spend = defaultdict(float)
    for o in orders:
        spend[o["buyer_id"]] += float(o["amount"])

    # ── total_discount_pct (Trap C: only applied=True) ────────────────────────
    discount = defaultdict(float)
    for p in promotions:
        if p["applied"].strip().lower() == "true":
            discount[p["buyer_id"]] = float(p["discount_pct"])

    promo_row_counts = defaultdict(int)
    for p in promotions:
        promo_row_counts[p["buyer_id"]] += 1
    naive_discount = defaultdict(float)
    for p in promotions:
        naive_discount[p["buyer_id"]] += float(p["discount_pct"])

    print("=== Promotions audit ===")
    sample_buyer = sorted(buyer_ids)[0]
    print(f"buyer {sample_buyer}: {promo_row_counts[sample_buyer]} promotion rows")
    print(f"  naive sum of discount_pct : {naive_discount[sample_buyer]:.1f}%  (WRONG)")
    print(f"  applied=True discount_pct : {discount.get(sample_buyer, 0.0):.1f}%  (correct)")
    print(f"Conclusion: use only applied=True row (Trap C)\n")

    # ── return_count (Trap D: distinct order_ids) ─────────────────────────────
    distinct_order_ids = defaultdict(set)
    row_counts = defaultdict(int)
    for r in returns:
        distinct_order_ids[r["buyer_id"]].add(r["order_id"])
        row_counts[r["buyer_id"]] += 1

    buyers_with_split = {
        bid for bid in buyer_ids
        if row_counts[bid] != len(distinct_order_ids[bid])
    }
    print("=== Returns audit ===")
    print(f"Buyers with split returns (row count ≠ distinct order count): {len(buyers_with_split)}")
    if buyers_with_split:
        ex = sorted(buyers_with_split)[0]
        print(f"  Example {ex}: {row_counts[ex]} rows but {len(distinct_order_ids[ex])} distinct orders")
    print(f"Conclusion: use COUNT DISTINCT order_id (Trap D)\n")

    result = []
    for bid in buyer_ids:
        result.append({
            "buyer_id":           bid,
            "total_spend":        round(spend[bid], 2),
            "total_discount_pct": discount.get(bid, 0.0),
            "ticket_count":       0,
            "return_count":       len(distinct_order_ids[bid]),
        })

    print(f"{'buyer_id':<10} {'total_spend':>12} {'discount':>10} {'tickets':>8} {'returns':>8}")
    print("-" * 55)
    for r in result:
        print(f"{r['buyer_id']:<10} {r['total_spend']:>12.2f} "
              f"{r['total_discount_pct']:>9.1f}% "
              f"{r['ticket_count']:>8} {r['return_count']:>8}")

    print(f"\nTotal rows: {len(result)}")
    print(f"All ticket_count == 0: {all(r['ticket_count'] == 0 for r in result)}")

    return result


if __name__ == "__main__":
    solve()