# SQL practice with DevData-01

Use this guide to practice realistic SaaS analytics on the repository's six **synthetic** CSV tables. No customer information or paid account is required. Each example is a read-only query, with observed output from the published v1.1.0 dataset (seed 42, commit `217a8742fdcc683324c9d2cdb1323cb0c51f467e`).

## Setup

If you have PostgreSQL and `psql`, follow the [existing import script](../scripts/import_postgres.sql) from the repository root. **Use a new, empty development database only**: the script drops existing tables with these names. Never run it against a database that contains data you need.

For SQLite, follow the [SQLite import instructions](../README.md#sqlite-import-instructions) and open the new database in your SQLite client.

The examples below use standard SQL joins, aggregation, filtering and `LIMIT`. The results were reproduced with SQLite using all six canonical CSV files, with empty nullable timestamps imported as NULL and invoice amounts stored as integers.

## 1. Understand user roles

```sql
SELECT role, COUNT(*) AS users
FROM users
GROUP BY role
ORDER BY role;
```

Observed: admin 438, member 1,362, owner 200 (total 2,000).

## 2. Analyze the subscription lifecycle

```sql
SELECT status, COUNT(*) AS subscriptions
FROM subscriptions
GROUP BY status
ORDER BY status;
```

Observed: active 150, canceled 99, expired 28, past_due 12, trialing 11 (total 300). Do not interpret a subscription's historical status as current real-world churn.

## 3. Compare invoice states, not fictional revenue

```sql
SELECT currency_code, status, COUNT(*) AS invoices,
       SUM(amount_minor) AS amount_minor
FROM invoices
GROUP BY currency_code, status
ORDER BY currency_code, status;
```

| Currency | Status | Count | Total minor units |
| --- | --- | ---: | ---: |
| USD | draft | 14 | 169600 |
| USD | open | 54 | 1349300 |
| USD | paid | 1397 | 22489200 |
| USD | uncollectible | 16 | 121400 |
| USD | void | 19 | 521200 |

Only the paid state represents recorded paid invoices in this dataset. Do not treat draft, void or open amounts as collected revenue. Use minor units rather than floating-point currency.

## 4. Join organizations, users and events

```sql
SELECT o.organization_id, COUNT(a.event_id) AS events
FROM organizations o
JOIN users u ON u.organization_id = o.organization_id
JOIN activity_logs a ON a.user_id = u.user_id
GROUP BY o.organization_id
ORDER BY events DESC, o.organization_id
LIMIT 5;
```

Observed top five: org_0052 (142), org_0078 (134), org_0167 (133), org_0190 (132), org_0179 (130). The secondary sort makes ties reproducible.

## 5. Validate tenant ownership

```sql
SELECT COUNT(*) AS mismatched_tickets
FROM support_tickets t
JOIN users u ON u.user_id = t.created_by_user_id
WHERE t.organization_id <> u.organization_id;
```

Observed: **0**. This validates one relationship within this synthetic dataset; it is not application authorization or a general security guarantee.

## 6. Find unresolved support tickets

```sql
SELECT priority, COUNT(*) AS unresolved
FROM support_tickets
WHERE resolved_at IS NULL
GROUP BY priority
ORDER BY priority;
```

Observed: high 36, low 40, medium 69, urgent 12 (total 157).

## 7. Detect orphan invoices

```sql
SELECT COUNT(*) AS orphan_invoices
FROM invoices i
LEFT JOIN subscriptions s ON s.subscription_id = i.subscription_id
WHERE s.subscription_id IS NULL;
```

Observed: **0**. This is a targeted foreign-key check, not a substitute for the full dataset validation.

## Next steps

- Compare the results with the [data quality report](DATA_QUALITY_REPORT.md) and [schema dictionary](data_dictionary.md).
- Extend the queries with date filters, per-tenant scope, or ranked window functions. Keep dates, amounts and status semantics explicit.
- Try the [DuckDB quickstart](DUCKDB.md), reproduce its top-organization activity results, then contribute a new reproducible query using the [open issues](https://github.com/VedrajSingh21/devdata-01-synthetic-saas-dataset/issues). Include the engine version, commands and actual results.

All records and measurements are illustrative synthetic data under the dataset's [CC BY 4.0 license](../LICENSE), not factual data about real SaaS companies.
