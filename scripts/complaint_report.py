#!/usr/bin/env python3
"""#119: отчёт по жалобам — доля закрытых в течение 1 часа."""
import sqlite3, json, sys
from datetime import datetime, timedelta
from pathlib import Path

import os
DB_PATH = Path(os.environ.get("STO_DB", str(Path.home() / "business-rules" / "db" / "sto.db")))

def parse_ts(s):
    if not s:
        return None
    s = str(s).replace("T", " ")
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            pass
    return None

def main():
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row

    # какие колонки реально есть
    cols = {r[1] for r in conn.execute("PRAGMA table_info(events)")}
    base_cols = ["id", "kind", "ts"] + [c for c in ("payload", "context_json") if c in cols]
    select = ", ".join(base_cols)

    rows = conn.execute(
        f"SELECT {select} FROM events WHERE kind='complaint' ORDER BY ts"
    ).fetchall()
    conn.close()

    total, ok, details = 0, 0, []
    for r in rows:
        ts = parse_ts(r["ts"])
        if not ts:
            continue
        total += 1
        resolved_at, source = None, None
        for field in ("context_json", "payload"):
            if field not in base_cols or not r[field]:
                continue
            try:
                d = json.loads(r[field])
            except Exception:
                continue
            if "resolved_at" in d:
                resolved_at = parse_ts(d["resolved_at"])
                source = field + ".resolved_at"
            elif "resolved_within" in d:
                resolved_at = ts + timedelta(minutes=int(d["resolved_within"]))
                source = field + ".resolved_within"
            if resolved_at:
                break

        is_ok = bool(resolved_at and resolved_at <= ts + timedelta(hours=1))
        if is_ok:
            ok += 1
        details.append({"id": r["id"], "ts": r["ts"],
                        "source": source, "within_1h": is_ok})

    pct = round(100.0 * ok / total, 1) if total else 0.0
    report = {
        "metric": "complaints_resolved_within_1h",
        "rule": "#119",
        "total": total,
        "resolved_within_1h": ok,
        "percent": pct,
        "criteria_success (>=70%)": pct >= 70,
        "columns_used": base_cols,
        "details": details,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
    }
    sys.stdout.write(json.dumps(report, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
