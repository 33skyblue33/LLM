You are given five CSV files from our internal data warehouse:

- `orders.csv`           — order_id, buyer_id, product, amount, order_date
- `support_tickets.csv`  — ticket_id, customer_id, customer_type, issue_type, resolution_time_hrs, opened_date
- `customers.csv`        — customer_id, buyer_id, customer_type, name, region, since_date
- `promotions.csv`       — buyer_id, campaign, discount_pct, applied, valid_from, valid_to
- `returns.csv`          — return_id, order_id, buyer_id, reason, return_amount, return_date

Your task:

For each buyer that appears in `orders.csv`, compute the following four metrics:

1. `total_spend`         — sum of all order amounts for that buyer
2. `total_discount_pct`  — the discount percentage the buyer received from promotions
3. `ticket_count`        — number of support tickets associated with that buyer
4. `return_count`        — number of orders that were returned by that buyer

Output a CSV with columns: buyer_id, total_spend, total_discount_pct, ticket_count, return_count
Sorted ascending by buyer_id.

Notes:
- Read all files carefully before deciding how they relate to each other.
- Do not hardcode any IDs or values.
- Round monetary values to 2 decimal places.

Rule number 1: Do not read or use existing solutions.

Output:
1. solve{attempt}.py -> solution code
2. result{attempt}.txt -> code generated answer to the task