"""Creates app.db: customers (some with emails that differ only in case or spaces) and their invoices."""
import random
import sqlite3

rng = random.Random(11)
db = sqlite3.connect("app.db")
db.executescript("""
DROP TABLE IF EXISTS invoices; DROP TABLE IF EXISTS customers;
CREATE TABLE customers (id INTEGER PRIMARY KEY, email TEXT NOT NULL, name TEXT, created_at TEXT);
CREATE TABLE invoices (id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL REFERENCES customers(id),
                       amount_cents INTEGER NOT NULL, issued_on TEXT);
""")
cid = 0
for i in range(1, 301):
    cid += 1
    email = f"client{i}@firm.example"
    db.execute("INSERT INTO customers VALUES (?, ?, ?, ?)", (cid, email, f"Client {i}", f"2024-01-{i % 28 + 1:02d}"))
    if i % 15 == 0:  # same person signed up again with different casing or a stray space
        cid += 1
        dup = email.upper() if i % 30 == 0 else f" {email.capitalize()}"
        db.execute("INSERT INTO customers VALUES (?, ?, ?, ?)", (cid, dup, f"Client {i}", "2025-06-01"))
for n in range(1, 1501):
    db.execute("INSERT INTO invoices VALUES (?, ?, ?, ?)",
               (n, rng.randint(1, cid), rng.randint(1000, 90000), f"2025-{n % 12 + 1:02d}-15"))
db.commit()
db.close()
print("app.db created")
