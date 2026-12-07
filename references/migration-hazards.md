# Migration hazards

Patterns that lose or corrupt data, how the rehearsal report shows them, and the usual fix.

| Pattern | Shows up in the report as | Fix |
|---|---|---|
| "Rename" written as add new column + drop old | `column x dropped: N values gone`, new column empty | `ALTER TABLE ... RENAME COLUMN`, or `UPDATE t SET new = old` before dropping |
| Float to integer with `CAST(x * 100 AS INTEGER)` | values changed by 1 (19.99 -> 1998) | `CAST(round(x * 100) AS INTEGER)`; check every row |
| Narrowing a type (`VARCHAR(255)` -> `VARCHAR(50)`, `BIGINT` -> `INT`) | values changed (truncated) or the migration fails partway | Check `max(length(x))` / ranges first; clean or reject the outliers explicitly |
| Changing timezone semantics (`timestamp` <-> `timestamptz`) | every value shifted by the server offset | Convert with an explicit `AT TIME ZONE`; check a few known timestamps |
| Deleting duplicates | rows removed + broken foreign keys | Merge: repoint children to the kept row, archive removed rows, then delete |
| Adding `NOT NULL` with a default to existing rows | values changed from NULL to the default | Decide what NULL meant; backfill deliberately before adding the constraint |
| Splitting a column (`full_name` -> `first`, `last`) | old column dropped; check fails for names with 1 or 3+ parts | Keep the original column until the split is verified; handle the odd cases |
| Merging tables | rows removed where the join didn't match | Outer join and count unmatched rows before deleting the source |
| Re-encoding / normalising text (`lower()`, trimming) | many values changed | Fine if intended: keep the original values for rollback |
| `ON DELETE CASCADE` on a table you delete from | rows removed in child tables you didn't touch | Check cascades before deleting; rehearse shows every affected table |
| Down migration that recreates a dropped column empty | rollback: NO, values emptied | Keep the dropped data in a backup table (or column) until the migration has proven itself |
| Data migration in application code using the current model | fails or silently skips once the model changes later | Use plain SQL or historical models in data migrations |

## What rehearsal can't show

- **Lock duration and timeouts** on large tables: a 10k-row copy finishes instantly; 40M rows in production may lock writes for minutes. Use online schema change tools or batched updates, and say so when the copy is much smaller than production.
- **Concurrent writes** during the migration: rows written by the app between steps.
- **App compatibility:** old app versions still running against the new schema during a deploy. Use expand-then-contract (add new, deploy app, backfill, remove old) for zero-downtime changes.
