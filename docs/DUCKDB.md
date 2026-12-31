# Query DevData-01 with DuckDB

Which organizations generated the most activity? How much of the invoice total was actually collected? This example queries all six local CSVs in memory. It does not change the files, create a database on disk or need a running server.

## Run the example

Start in the repository root, where `data/` contains the six CSVs. DuckDB is optional. In a Python environment, install the version used below (tested with Python 3.12.10).

```sh
python -m pip install duckdb==1.4.3
```

Save the following block as `quickstart.py` in the repository root, then run `python quickstart.py`. In a notebook with the same working directory, run the block as one cell instead.

```python
from pathlib import Path

import duckdb

print("DuckDB", duckdb.__version__)
db = duckdb.connect()
tables = {
    "organizations": "created_at",
    "users": "signup_at",
    "subscriptions": "started_at ended_at",
    "invoices": "issued_at due_at paid_at",
    "activity_logs": "occurred_at",
    "support_tickets": "created_at resolved_at",
}
total = 0
for table, dates in tables.items():
    types = {field: "TIMESTAMPTZ" for field in dates.split()}
    if table == "invoices":
        types["amount_minor"] = "BIGINT"
    path = Path("data") / f"{table}.csv"
    db.read_csv(str(path), header=True, dtype=types).create_view(table)
    count = db.sql(f"SELECT count(*) FROM {table}").fetchone()[0]
    print(table, count)
    total += count
print("total", total)

print("ticket mismatches", db.sql("""
    SELECT count(*)
    FROM support_tickets AS t
    LEFT JOIN users AS u ON t.created_by_user_id = u.user_id
    WHERE u.user_id IS NULL OR t.organization_id IS DISTINCT FROM u.organization_id
""").fetchone()[0])

for row in db.sql("""
    SELECT o.organization_id, o.organization_name,
           count(DISTINCT u.user_id) AS active_users, count(*) AS events
    FROM organizations AS o
    JOIN users AS u USING (organization_id)
    JOIN activity_logs AS a USING (user_id)
    GROUP BY o.organization_id, o.organization_name
    ORDER BY events DESC, o.organization_id
    LIMIT 5
""").fetchall():
    print(*row, sep=" | ")

for row in db.sql("""
    SELECT currency_code, status, count(*) AS invoices,
           sum(amount_minor) AS face_value_minor,
           sum(CASE WHEN status = 'paid' THEN amount_minor ELSE 0 END) AS collected_minor
    FROM invoices
    GROUP BY currency_code, status
    ORDER BY currency_code, status
""").fetchall():
    print(*row, sep=" | ")
```

## Observed output on v1.1.0

```text
DuckDB 1.4.3
organizations 200
users 2000
subscriptions 300
invoices 1500
activity_logs 15000
support_tickets 800
total 19800
ticket mismatches 0
org_0052 | Acro Stack 52 | 17 | 142
org_0078 | Kinetic Sync 78 | 15 | 134
org_0167 | Flux Platform 167 | 15 | 133
org_0190 | Omni Systems 190 | 14 | 132
org_0179 | Acme Analytics 179 | 13 | 130
USD | draft | 14 | 169600 | 0
USD | open | 54 | 1349300 | 0
USD | paid | 1397 | 22489200 | 22489200
USD | uncollectible | 16 | 121400 | 0
USD | void | 19 | 521200 | 0
```

- **Ticket ownership.** The left join catches both unknown authors and authors from the wrong organization. Zero mismatches means every ticket matched a user in its own organization.
- **Activity.** The columns are organization ID, name, distinct users with events and event count. The join produces one row per event, so counting distinct users prevents repeat visits from inflating the user count. Acro Stack 52 had 142 events from 17 users.
- **Invoices.** The columns are currency, status, invoice count, face value and collected amount. Both amounts are integers in minor units. Only the 1,397 paid invoices count towards the USD 224,892.00 collected. Draft, open, uncollectible and void invoices contribute zero. Grouping by currency avoids adding amounts in different currencies.
