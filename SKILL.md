---
name: migration-rehearsal
description: Run a database migration on a throwaway copy before it touches real data, and prove what it does - rows removed, values lost or changed, foreign keys broken - plus whether its rollback restores the data exactly. Use whenever you write, review or are about to run a schema or data migration (SQL files, Alembic, Django, Prisma, Rails, Knex, Flyway, Liquibase...), when the user mentions renaming or dropping a column, changing a column type, backfilling, deduplicating, splitting or merging tables, a "down" migration or rollback plan, or asks "is this migration safe?". Also use before running any migration against a database with real data, even if the user didn't ask for a check.
---

# Migration Rehearsal

A migration that looks right can still destroy data: a "rename" written as add-then-drop, a type change that truncates, a dedupe that deletes rows other tables point to. Reading the SQL catches some of this. Running it on a copy and comparing every row catches the rest, and it also answers the question nobody tests until the night they need it: **does the rollback actually work?**

## The workflow

### 1. Get a copy, never the original

Rehearse against a copy of real-shaped data. In order of preference:

1. A recent copy of production data that the user is allowed to use locally (anonymised if it holds personal data).
2. A staging or development database.
3. A seeded database built to look like production (realistic row counts, NULLs, duplicates, edge cases). Say clearly that results on seeded data are weaker evidence.

For SQLite, `scripts/rehearse.py` makes the copy itself and never writes to the original. For PostgreSQL/MySQL, follow `references/other-databases.md` to create a disposable copy. **Never run a migration against a production database as part of this skill**, and never point the script at one: rehearsal is the step before that, and running it for real is the user's call.

### 2. Write down what the migration is supposed to do

Before running anything, list the intended data effects in one line each, for example:

- `users.phone` renamed to `phone_number`: every value kept.
- `products.price` (REAL) becomes `price_cents` (INTEGER): same amount to the cent.
- Users whose emails differ only in case are merged: their orders move to the kept account.

Then turn each line into a check: a SQL query over `old` (before) and `new` (after) that returns 0 when the intent holds. Also add the invariants that should never change: no orders lost, every order still has a user, totals unchanged. See `examples/shop/checks.json`. If you don't know what the user intends for some data (should duplicates be merged or flagged?), ask.

### 3. Rehearse

```bash
python <skill-dir>/scripts/rehearse.py --db app.db --up <up migration> --down <down migration> --checks checks.json
```

`--up`/`--down` take a `.sql` file or a shell command; in a command, `{db}` is the copy's path, also exported as `DATABASE_PATH` and `DATABASE_URL`, so you can run the project's real migration tool against the copy (for example `--up "alembic upgrade head"`, `--down "alembic downgrade -1"`).

The report shows:

- **What changed:** rows removed/added per table, columns dropped (with how many non-empty values went with them), renames detected automatically when every value carries over, every changed value with examples, and broken foreign keys.
- **Your checks**, each with its count.
- **Rollback:** whether running down after up gives back the original data exactly, and if not, what's missing.

### 4. Fix and re-rehearse

Every change in the report is either **intended** (it matches a line from step 2 and its check passes) or **a bug**. Fix the bugs and rehearse again until:

- every check returns 0,
- every remaining change in the report is one you can explain from step 2,
- the rollback restores the data exactly, or the user has agreed that this migration is one-way (and there's a backup plan).

Common fixes (see the examples in `references/migration-hazards.md`):

- Rename with `RENAME COLUMN` or copy the data before dropping the old column.
- Type changes with explicit rounding and a check that nothing was truncated or overflowed.
- Never delete rows other tables point to without moving or archiving those references first.
- Keep what the rollback needs (backup tables of removed rows and overwritten values) and drop those tables in a later migration, once the change has proven itself.
- Large tables: batch updates and avoid long locks; say when the rehearsal's data was too small to show lock or timing problems.

### 5. Report

```
## Migration rehearsal: 005_unique_emails

On a copy of <which data, how many rows>.

|                         | First draft | Fixed |
|-------------------------|------------:|------:|
| Phone numbers lost      | 804         | 0     |
| Prices off by a cent    | 2           | 0     |
| Orders without a user   | 117         | 0     |
| Rollback restores data  | no          | yes   |

Intended changes (all checks pass): 40 duplicate users merged into their oldest account; 117 orders moved with them.
Not covered by this rehearsal: <e.g. lock time on the 40M-row production table>
Before running it for real: <backup, maintenance window, order of deploys>
```

## Scope

- One small migration: steps 2-5 in a few minutes; a handful of checks is enough.
- Several migrations at once: rehearse them in order on one copy, then the rollbacks in reverse.
- Schema-only changes on empty tables (a new table, a new nullable column) don't need a rehearsal; say so in one line.
