# build_rule_graph.py — граф правил из sto.db + сводка «мёртвых»
import json, sqlite3, sys
from pathlib import Path
import yaml

DB = Path("db/sto.db")
YAML = Path("profiles.yaml")

def parse_ids(raw):
    if not raw:
        return []
    try:
        v = json.loads(raw)
        if isinstance(v, list):
            return v
        if isinstance(v, dict):
            return v.get("ids") or []
        return []
    except (ValueError, TypeError):
        return []

def load_config_axes():
    data = yaml.safe_load(YAML.read_text(encoding="utf-8"))
    return list(data["defaults"].keys())

def main():
    if not DB.exists():
        print(f"нет базы: {DB}", file=sys.stderr)
        return 2
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row

    rules = [dict(r) for r in con.execute(
        "SELECT id, category, title, kind, axes FROM rules ORDER BY id")]

    used_count = {}                      # id -> сколько раз правило выпадало в ответах
    for row in con.execute("SELECT rule_ids FROM solved"):
        for rid in parse_ids(row["rule_ids"]):
            used_count[rid] = used_count.get(rid, 0) + 1

    feedback_count = {}                  # id -> {verdict: n}
    for row in con.execute("SELECT rule_id, verdict FROM feedback"):
        feedback_count.setdefault(row["rule_id"], {}).setdefault(row["verdict"], 0)
        feedback_count[row["rule_id"]][row["verdict"]] += 1

    allowed_axes = set(load_config_axes())
    bad_axes = []
    nodes, edges = [], []
    for r in rules:
        rid = f"rule:{r['id']}"
        n_used = used_count.get(r["id"], 0)
        n_fb = feedback_count.get(r["id"], {})
        nodes.append({"id": rid, "type": "rule", "name": r["title"],
                      "category": r["category"], "kind": r["kind"],
                      "used": n_used, "feedback": n_fb})
        try:
            axes = set(parse_ids(r["axes"]) ) if r["axes"] else set()
        except Exception:
            axes = set()
        # axes в правилах — JSON-словарь, проверяем ключи
        if r["axes"]:
            try:
                axes = set(json.loads(r["axes"]).keys())
            except (ValueError, TypeError):
                axes = set()
        unknown = axes - allowed_axes
        if unknown:
            bad_axes.append({"rule": r["id"], "axes": sorted(unknown)})

    dead_rules = [r["id"] for r in rules
                  if used_count.get(r["id"], 0) == 0 and r["id"] not in feedback_count]

    graph = {"rules_total": len(rules),
             "used_in_solved": len(used_count),
             "unused_rules": dead_rules,
             "bad_axes": bad_axes,
             "nodes": nodes}
    print(json.dumps(graph, ensure_ascii=False, indent=2))

    print(f"\nитого: правил {len(rules)}, выпадало в ответах {len(used_count)}, "
          f"не использовано {len(dead_rules)}", file=sys.stderr)
    if bad_axes:
        print(f"оси вне конфига: {bad_axes}", file=sys.stderr)
    if dead_rules:
        print(f"не использовано {len(dead_rules)} из {len(rules)} — телеметрия, не ошибка",
              file=sys.stderr)
    if bad_axes:
        return 1
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
