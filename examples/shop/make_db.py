"""Build the demo shop.db: 1,040 users (40 with an email that differs from another only in case),
50 products, 3,000 orders. Deterministic: the same file every time."""
import random
import sqlite3
import sys
from pathlib import Path

out = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).with_name("shop.db"))
out.unlink(missing_ok=True)
rng = random.Random(42)
FIRST = ["Ana", "Ben", "Chen", "Divya", "Eli", "Fatima", "Gus", "Hana", "Ivan", "Jo", "Kofi", "Lena", "Mo", "Nia", "Omar", "Priya"]
LAST = ["Silva", "Okafor", "Wang", "Sharma", "Cohen", "Haddad", "Berg", "Sato", "Petrov", "Kim", "Mensah", "Fischer"]

con = sqlite3.connect(out)
con.executescript("""
CREATE TABLE users (
  id INTEGER PRIMARY KEY,
  email TEXT NOT NULL,
  full_name TEXT NOT NULL,
  phone TEXT,
  created_at TEXT NOT NULL
);
CREATE TABLE products (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  price REAL NOT NULL
);
CREATE TABLE orders (
  id INTEGER PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id),
  product_id INTEGER NOT NULL REFERENCES products(id),
  qty INTEGER NOT NULL
);
""")

users = []
for i in range(1, 1001):
    f, l = rng.choice(FIRST), rng.choice(LAST)
    email = f"{f}.{l}{i}@example.com".lower()
    phone = f"+1-555-{rng.randint(1000000, 9999999)}" if rng.random() < 0.8 else None
    users.append((i, email, f"{f} {l}", phone, f"2025-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}"))
# 40 later sign-ups that reuse an existing email with different capitalisation
for i in range(1001, 1041):
    orig = rng.choice(users[:1000])
    email = orig[1].title()
    phone = f"+1-555-{rng.randint(1000000, 9999999)}" if rng.random() < 0.8 else None
    users.append((i, email, orig[2], phone, "2026-03-01"))
con.executemany("INSERT INTO users VALUES (?, ?, ?, ?, ?)", users)

cents = [99, 95, 49, 50, 29, 0, 89, 75]
products = [(i, f"Product {i}", float(f"{rng.randint(1, 120)}.{rng.choice(cents):02d}")) for i in range(1, 51)]
con.executemany("INSERT INTO products VALUES (?, ?, ?)", products)

orders = [(i, rng.randint(1, 1040), rng.randint(1, 50), rng.randint(1, 4)) for i in range(1, 3001)]
con.executemany("INSERT INTO orders VALUES (?, ?, ?, ?)", orders)
con.commit()
con.close()
print(f"wrote {out}: {len(users)} users, {len(products)} products, {len(orders)} orders")
