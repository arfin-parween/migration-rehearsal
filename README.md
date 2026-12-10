# migration-rehearsal

**Day 4 of [30 Days of Claude Skills](https://github.com/arfin-parween/30-days-of-claude-skills)**

![Before and after: the first-draft migration loses 804 phone numbers, puts 2 prices off by a cent, orphans 117 orders, deletes 40 users and its rollback fails; the fixed migration loses nothing and its rollback restores the data exactly](assets/before-after.png)

Your AI wrote a migration. It runs without errors. It also deletes **804 phone numbers**, leaves **117 orders** without a customer, and its rollback doesn't bring any of it back.

`migration-rehearsal` makes Claude run every migration on a throwaway copy first, compare the data row by row, and fix the migration until nothing is lost and the rollback restores the data exactly.

```
FIRST DRAFT                                           FIXED
What the migration changes:                           What the migration changes:
  users  rows 1,040 -> 1,000   40 removed               users   rows 1,040 -> 1,000   40 removed (merged)
         column phone dropped: 835 values gone                  column phone renamed to phone_number:
         column phone_number added (0 values filled)            all 804 values kept
  orders 117 rows point to missing users rows

Your checks (each should be 0):                       Your checks (each should be 0):
  FAIL  804  every phone number survives the rename     ok  0  every phone number survives the rename
  FAIL    2  price_cents is the old price to the cent   ok  0  price_cents is the old price to the cent
  FAIL  117  every order still belongs to a user        ok  0  every order still belongs to a user

Rollback restores the original data exactly: NO       Rollback restores the original data exactly: YES
```

That's real output from [`examples/shop`](examples/shop) (trimmed to fit side by side). Run it yourself:

```bash
git clone https://github.com/arfin-parween/migration-rehearsal
cd migration-rehearsal/examples/shop
python make_db.py
python ../../scripts/rehearse.py --db shop.db --up before/up.sql --down before/down.sql --checks checks.json
python ../../scripts/rehearse.py --db shop.db --up after/up.sql  --down after/down.sql  --checks checks.json
```

## What was wrong with the first draft

The migration had three reasonable goals and three quiet data bugs:

| Goal | First draft | What happened |
|---|---|---|
| Rename `phone` to `phone_number` | add new column, drop old one | 804 phone numbers gone |
| Store prices in cents | `CAST(price * 100 AS INTEGER)` | 74.49 became 7448 (floating point) |
| Unique emails, ignoring case | delete the newer duplicate users | 40 users deleted, 117 of their orders orphaned |

And the rollback recreated the dropped columns **empty**, so undoing it wouldn't have helped.

The fixed migration renames properly, rounds, **merges** duplicate accounts (moving their orders to the older account), and keeps backup tables so the rollback restores everything, byte for byte.

## Why not just review the SQL?

Several migration skills already exist, and they read the migration and list risks. That catches the obvious ones. Rehearsal **runs** it:

- **Every row compared**, matched on primary key: rows removed, values changed (with examples), values emptied, columns dropped with how many values went with them, broken foreign keys.
- **Renames detected automatically**, so a correct rename isn't reported as data loss.
- **Your intent as checks:** small SQL queries over `old` and `new` that should return 0 ("every order still belongs to a user").
- **The rollback is tested**, not assumed.

## What Claude does with this skill

1. Makes a copy (never touches the original; never runs against production).
2. Writes down what the migration is supposed to do to the data, as checks.
3. Rehearses up and down with [`scripts/rehearse.py`](scripts/rehearse.py).
4. Sorts every change into intended or bug, fixes the bugs, rehearses again.
5. Reports the before/after table, what the rehearsal couldn't cover (like lock time on huge tables), and what to do before running it for real.

Works with SQL files or your migration tool (`--up "alembic upgrade head"`; the copy's path is passed as `{db}`, `DATABASE_PATH` and `DATABASE_URL`). The script automates **SQLite**; for PostgreSQL and MySQL, Claude follows [the same steps by hand](references/other-databases.md). More patterns in the [hazard list](references/migration-hazards.md).

It triggers when you write, review or are about to run a migration, or say things like *"rename this column"*, *"is this migration safe?"* or *"write the down migration"*.

## Install

**Claude Code** (all projects):

```bash
git clone https://github.com/arfin-parween/migration-rehearsal ~/.claude/skills/migration-rehearsal
```

For one project only, clone it into `.claude/skills/migration-rehearsal` inside that project. To update: `git -C ~/.claude/skills/migration-rehearsal pull`

**Claude.ai**: download the repo as a ZIP (Code → Download ZIP) and upload it under Settings → Capabilities → Skills.

## Requirements

Python 3.8+ (standard library only). SQLite 3.35+ for the demo's `DROP COLUMN` (bundled with current Python releases).

## License

MIT
