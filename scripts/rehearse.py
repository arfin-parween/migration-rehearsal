#!/usr/bin/env python3
"""Rehearse a database migration on a throwaway copy and report exactly what data it changes.

The original database is never opened for writing. The script copies it, runs the
migration on the copy, and compares the two row by row (matched on primary key):

  - tables and columns dropped or added, with how many non-empty values were lost
  - rows removed or added per table
  - values changed in every surviving column, with examples
  - foreign keys left pointing at rows that no longer exist
  - your own checks: SQL queries over `old` and `new` that should return 0
  - with --down: whether the rollback restores the original data exactly

Usage:
  python rehearse.py --db app.db --up migrations/005_up.sql [--down migrations/005_down.sql]
                     [--checks checks.json] [--json report.json]

--up/--down take a .sql file (run with sqlite3) or a shell command. In a command,
{db} is replaced with the path of the copy, which is also set as DATABASE_PATH and
DATABASE_URL=sqlite:///<path>, so ORM migration tools (Alembic, Django, Prisma,
Knex...) can be pointed at the copy.

checks.json is a list of {"name": "...", "sql": "SELECT count(*) FROM ..."}; each
query sees the pre-migration data as schema `old` and the migrated data as `new`.

SQLite only. For PostgreSQL/MySQL, see references/other-databases.md.
Only the Python standard library is used.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path


def q(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def run_step(spec: str, db: Path) -> tuple[bool, str, float]:
    start = time.time()
    if spec.lower().endswith(".sql") and Path(spec).is_file():
        try:
            con = sqlite3.connect(db)
            con.executescript(Path(spec).read_text(encoding="utf-8"))
            con.commit()
            con.close()
            return True, "", time.time() - start
        except sqlite3.Error as e:
            return False, f"{type(e).__name__}: {e}", time.time() - start
    env = dict(os.environ, DATABASE_PATH=str(db), DATABASE_URL=f"sqlite:///{db}")
    proc = subprocess.run(spec.replace("{db}", str(db)), shell=True, env=env, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, errors="replace")
    tail = "\n".join(proc.stdout.strip().splitlines()[-10:])
    return proc.returncode == 0, tail, time.time() - start


def tables(con, schema):
    rows = con.execute(f"SELECT name FROM {schema}.sqlite_master WHERE type='table' "
                       "AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()
    return [r[0] for r in rows]


def columns(con, schema, table):
    return con.execute(f"PRAGMA {schema}.table_info({q(table)})").fetchall()  # cid, name, type, notnull, dflt, pk


def key_cols(con, schema, table):
    pk = [c[1] for c in sorted(columns(con, schema, table), key=lambda c: c[5]) if c[5] > 0]
    return pk or ["rowid"]


def compare(con, a="old", b="new", sample=3):
    """Differences between schema a and schema b. Returns a list of per-table dicts."""
    out = []
    ta, tb = set(tables(con, a)), set(tables(con, b))
    for t in sorted(ta - tb):
        n = con.execute(f"SELECT count(*) FROM {a}.{q(t)}").fetchone()[0]
        out.append({"table": t, "dropped_table": True, "rows_lost": n})
    for t in sorted(tb - ta):
        n = con.execute(f"SELECT count(*) FROM {b}.{q(t)}").fetchone()[0]
        out.append({"table": t, "added_table": True, "rows": n})
    for t in sorted(ta & tb):
        ca = {c[1]: c for c in columns(con, a, t)}
        cb = {c[1]: c for c in columns(con, b, t)}
        keys = key_cols(con, a, t)
        if not all(k in cb or k == "rowid" for k in keys):
            keys = ["rowid"]
        on = " AND ".join(f"x.{q(k)} IS y.{q(k)}" for k in keys)
        info = {"table": t, "key": keys}
        info["rows_before"] = con.execute(f"SELECT count(*) FROM {a}.{q(t)}").fetchone()[0]
        info["rows_after"] = con.execute(f"SELECT count(*) FROM {b}.{q(t)}").fetchone()[0]
        info["rows_removed"] = con.execute(
            f"SELECT count(*) FROM {a}.{q(t)} x WHERE NOT EXISTS (SELECT 1 FROM {b}.{q(t)} y WHERE {on})").fetchone()[0]
        info["rows_added"] = con.execute(
            f"SELECT count(*) FROM {b}.{q(t)} y WHERE NOT EXISTS (SELECT 1 FROM {a}.{q(t)} x WHERE {on})").fetchone()[0]
        info["dropped_columns"] = {
            c: con.execute(f"SELECT count({q(c)}) FROM {a}.{q(t)}").fetchone()[0] for c in ca if c not in cb}
        info["added_columns"] = {
            c: con.execute(f"SELECT count({q(c)}) FROM {b}.{q(t)}").fetchone()[0] for c in cb if c not in ca}
        # A dropped column whose values all reappear, row for row, in an added column was renamed.
        info["renamed_columns"] = {}
        for old_c in list(info["dropped_columns"]):
            for new_c in list(info["added_columns"]):
                kept, diff_n = con.execute(
                    f"SELECT count(x.{q(old_c)}), sum(x.{q(old_c)} IS NOT y.{q(new_c)}) "
                    f"FROM {a}.{q(t)} x JOIN {b}.{q(t)} y ON {on}").fetchone()
                if kept and not diff_n:
                    info["renamed_columns"][old_c] = {"to": new_c, "values": kept}
                    del info["dropped_columns"][old_c]
                    del info["added_columns"][new_c]
                    break
        changed = {}
        for c in ca:
            if c not in cb or c in keys:
                continue
            n = con.execute(f"SELECT count(*) FROM {a}.{q(t)} x JOIN {b}.{q(t)} y ON {on} "
                            f"WHERE x.{q(c)} IS NOT y.{q(c)}").fetchone()[0]
            if n:
                ex = con.execute(f"SELECT x.{q(c)}, y.{q(c)} FROM {a}.{q(t)} x JOIN {b}.{q(t)} y ON {on} "
                                 f"WHERE x.{q(c)} IS NOT y.{q(c)} LIMIT {sample}").fetchall()
                nulled = con.execute(f"SELECT count(*) FROM {a}.{q(t)} x JOIN {b}.{q(t)} y ON {on} "
                                     f"WHERE x.{q(c)} IS NOT NULL AND y.{q(c)} IS NULL").fetchone()[0]
                changed[c] = {"count": n, "nulled": nulled, "examples": [[repr(o), repr(n_)] for o, n_ in ex]}
        info["changed"] = changed
        out.append(info)
    fk = con.execute(f"PRAGMA {b}.foreign_key_check").fetchall()
    if fk:
        counts = {}
        for row in fk:
            counts[(row[0], row[2])] = counts.get((row[0], row[2]), 0) + 1
        out.append({"foreign_keys": [{"table": t, "parent": p, "orphans": n} for (t, p), n in counts.items()]})
    return out


def is_identical(diff):
    for d in diff:
        if d.get("dropped_table") or d.get("added_table") or d.get("foreign_keys"):
            return False
        if d.get("rows_removed") or d.get("rows_added") or d.get("dropped_columns") or d.get("added_columns") \
                or d.get("changed") or d.get("renamed_columns"):
            return False
    return True


def print_diff(diff, indent="  "):
    lost = 0
    w = max([len(d.get("table", "")) for d in diff] + [len(f["table"]) for d in diff for f in d.get("foreign_keys", [])] + [8]) + 2
    for d in diff:
        if "foreign_keys" in d:
            for f in d["foreign_keys"]:
                print(f"{indent}{f['table']:<{w}}{f['orphans']:,} rows point to missing {f['parent']} rows (broken foreign key)")
                lost += f["orphans"]
            continue
        t = d["table"]
        if d.get("dropped_table"):
            print(f"{indent}{t:<{w}}TABLE DROPPED: {d['rows_lost']:,} rows gone")
            lost += d["rows_lost"]
            continue
        if d.get("added_table"):
            print(f"{indent}{t:<{w}}new table ({d['rows']:,} rows)")
            continue
        lines = []
        if d["rows_removed"] or d["rows_added"]:
            lines.append(f"rows {d['rows_before']:,} -> {d['rows_after']:,}"
                         + (f"   {d['rows_removed']:,} removed" if d["rows_removed"] else "")
                         + (f"   {d['rows_added']:,} added" if d["rows_added"] else ""))
            lost += d["rows_removed"]
        for c, r in d.get("renamed_columns", {}).items():
            lines.append(f"column {c} renamed to {r['to']}: all {r['values']:,} values kept")
        for c, n in d["dropped_columns"].items():
            lines.append(f"column {c} dropped: {n:,} values gone")
            lost += n
        for c, n in d["added_columns"].items():
            lines.append(f"column {c} added ({n:,} values filled)")
        for c, ch in d["changed"].items():
            ex = ", ".join(f"{o} -> {n}" for o, n in ch["examples"])
            nul = f" ({ch['nulled']:,} emptied)" if ch["nulled"] else ""
            lines.append(f"{c}: {ch['count']:,} values changed{nul}   e.g. {ex}")
            lost += ch["count"]
        for i, line in enumerate(lines):
            print(f"{indent}{t if i == 0 else '':<{w}}{line}")
    if lost == 0:
        print(f"{indent}no data changes")
    return lost


def run_checks(con, checks):
    results = []
    for c in checks:
        try:
            v = con.execute(c["sql"]).fetchone()[0]
            results.append({"name": c["name"], "value": v, "ok": v == 0})
        except sqlite3.Error as e:
            results.append({"name": c["name"], "value": None, "ok": False, "error": str(e)})
    return results


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", required=True, help="SQLite database to rehearse against (never modified)")
    ap.add_argument("--up", required=True)
    ap.add_argument("--down")
    ap.add_argument("--checks", help="JSON list of {name, sql} that should return 0")
    ap.add_argument("--json", dest="json_out")
    ap.add_argument("--keep", action="store_true", help="keep the working copies and print where they are")
    args = ap.parse_args()

    src = Path(args.db)
    if not src.is_file():
        sys.exit(f"{src} not found")
    work = Path(tempfile.mkdtemp(prefix="rehearsal-"))
    base, migrated, rolled = work / "before.db", work / "after_up.db", work / "after_down.db"
    # Copy through the SQLite backup API so a live database gives a consistent snapshot.
    with sqlite3.connect(f"file:{src.resolve().as_posix()}?mode=ro", uri=True) as s, sqlite3.connect(base) as d:
        s.backup(d)
    shutil.copy2(base, migrated)
    report = {"db": str(src)}

    print(f"Rehearsal on a copy of {src.name} (the original is not touched)\n")
    ok, out, secs = run_step(args.up, migrated)
    print(f"UP    {args.up}: {'ran OK' if ok else 'FAILED'} in {secs:.1f}s")
    if not ok:
        print(out)
        report["up"] = {"ok": False, "output": out}
    else:
        con = sqlite3.connect(":memory:")
        con.execute(f"ATTACH DATABASE '{base.as_posix()}' AS old")
        con.execute(f"ATTACH DATABASE '{migrated.as_posix()}' AS new")
        print("\nWhat the migration changes:")
        diff = compare(con)
        changed_values = print_diff(diff)
        report["up"] = {"ok": True, "diff": diff, "values_touched": changed_values}

        if args.checks:
            checks = json.loads(Path(args.checks).read_text(encoding="utf-8"))
            results = run_checks(con, checks)
            print("\nYour checks (each should be 0):")
            for r in results:
                status = "ok  " if r["ok"] else "FAIL"
                val = r.get("error") or f"{r['value']:,}" if r["value"] is not None else r.get("error")
                print(f"  {status} {str(val):>8}  {r['name']}")
            report["checks"] = results
        con.close()

        if args.down:
            shutil.copy2(migrated, rolled)
            ok, out, secs = run_step(args.down, rolled)
            print(f"\nDOWN  {args.down}: {'ran OK' if ok else 'FAILED'} in {secs:.1f}s")
            if not ok:
                print(out)
                report["down"] = {"ok": False, "output": out}
            else:
                con = sqlite3.connect(":memory:")
                con.execute(f"ATTACH DATABASE '{base.as_posix()}' AS old")
                con.execute(f"ATTACH DATABASE '{rolled.as_posix()}' AS new")
                back = compare(con)
                same = is_identical(back)
                print(f"Rollback restores the original data exactly: {'YES' if same else 'NO'}")
                if not same:
                    print_diff(back)
                report["down"] = {"ok": True, "identical": same, "diff": back}
                con.close()

    if args.json_out:
        Path(args.json_out).write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    if args.keep:
        print(f"\nWorking copies kept in {work}")
    else:
        shutil.rmtree(work, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
