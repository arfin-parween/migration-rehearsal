"""Creates app.db: users with full names (some single-word, some three-part), and their posts."""
import random
import sqlite3

rng = random.Random(7)
FIRST = ["Ana", "Ben", "Chen", "Dara", "Eli", "Femi", "Gita", "Hugo", "Ines", "Jon"]
LAST = ["Silva", "Okafor", "Wang", "Kumar", "Novak", "Haddad", "Berg", "Rossi"]
ODD = ["Cher", "Madonna", "Mary Ann Smith", "Jean Claude Van Damme", "Ludwig van Beethoven", " Ana Silva", None]

db = sqlite3.connect("app.db")
db.executescript("""
DROP TABLE IF EXISTS posts; DROP TABLE IF EXISTS users;
CREATE TABLE users (id INTEGER PRIMARY KEY, full_name TEXT, email TEXT NOT NULL);
CREATE TABLE posts (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), title TEXT);
""")
for i in range(1, 501):
    name = rng.choice(ODD) if i % 20 == 0 else f"{rng.choice(FIRST)} {rng.choice(LAST)}"
    db.execute("INSERT INTO users VALUES (?, ?, ?)", (i, name, f"user{i}@example.com"))
for i in range(1, 1201):
    db.execute("INSERT INTO posts VALUES (?, ?, ?)", (i, rng.randint(1, 500), f"Post {i}"))
db.commit()
db.close()
print("app.db created")
