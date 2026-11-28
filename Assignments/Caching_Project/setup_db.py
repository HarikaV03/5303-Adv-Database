# setup_db.py - makes shop.db with 500,000 purchases (same as the handout)
# I added an index on customer_id so part E has a fast lookup to compare with

import random
import sqlite3

random.seed(42)

conn = sqlite3.connect("shop.db")
conn.execute("DROP TABLE IF EXISTS purchases")

conn.execute("""
    CREATE TABLE purchases (
        purchase_id INTEGER PRIMARY KEY,
        customer_id INTEGER,
        amount REAL
    )
""")

rows = []
for i in range(500000):
    rows.append((random.randint(1, 10000), round(random.uniform(5, 500), 2)))

conn.executemany("INSERT INTO purchases (customer_id, amount) VALUES (?, ?)", rows)
conn.execute("CREATE INDEX idx_customer ON purchases (customer_id)")
conn.commit()
conn.close()

print("Created 500,000 purchase records.")
