# Rehearsing on PostgreSQL and MySQL

`scripts/rehearse.py` automates SQLite. For server databases, follow the same steps by hand with the commands below. Always work on a **disposable copy**, never on production.

## 1. Make the copy

**PostgreSQL**

```bash
# From a dump (works across servers)
pg_dump --format=custom --no-owner "$SOURCE_URL" > before.dump
createdb rehearsal_before && pg_restore --no-owner -d rehearsal_before before.dump
createdb rehearsal_after  && pg_restore --no-owner -d rehearsal_after  before.dump

# Or on the same server, if nothing is connected to the source
# CREATE DATABASE rehearsal_after TEMPLATE app_copy;
```

**MySQL / MariaDB**

```bash
mysqldump --single-transaction --routines --triggers app > before.sql
mysql -e "CREATE DATABASE rehearsal_before; CREATE DATABASE rehearsal_after;"
mysql rehearsal_before < before.sql
mysql rehearsal_after  < before.sql
```

Run the up migration against `rehearsal_after` only (point the migration tool's connection URL at it).

## 2. Compare before and after

Export one fingerprint per row from each copy and compare the files. This works the same on any server and needs no cross-database queries.

**PostgreSQL: one fingerprint per row**

```sql
-- run in both copies, save as before.csv / after.csv
\copy (SELECT id, md5(row(t.*)::text) FROM users t ORDER BY id) TO 'users_before.csv' CSV
```

**MySQL**

```sql
SELECT id, MD5(CONCAT_WS('|', email, full_name, phone, created_at)) FROM users ORDER BY id;
```

Then diff the files: ids only in before = rows removed; same id, different hash = values changed. For a changed column, compare that column alone the same way to see which values changed.

## 3. Checks and foreign keys

Write the same kind of checks as for SQLite (queries that return 0 when the intent holds), run against the after copy, comparing with values exported from before where needed.

Foreign keys: PostgreSQL and MySQL (InnoDB) enforce declared foreign keys, so a migration that would orphan rows usually **fails** instead; the rehearsal then tells you that. For relationships without declared constraints, check with `LEFT JOIN ... WHERE parent.id IS NULL`.

## 4. Rollback

Copy `rehearsal_after` (or restore the dump again and run up), run the down migration, and compare with `rehearsal_before` using the fingerprints above. Identical fingerprints for every table = the rollback restores the data.

## 5. Clean up

```bash
dropdb rehearsal_before; dropdb rehearsal_after
mysql -e "DROP DATABASE rehearsal_before; DROP DATABASE rehearsal_after;"
```

Delete the dump files too if they contain personal data.
