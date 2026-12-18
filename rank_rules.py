import sys
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rank_rules.py — рейтинг полезности 501 правила по 8 осям + весам."""
import sqlite3, re, json
from datetime import datetime, timezone

DB = "db/sto.db"

CATEGORY_WEIGHT = {
    "01-mindset": 1.0,
    "02-learning": 1.0,
    "03-sales": 1.1,
    "04-business": 1.1,
    "05-finance": 1.0,
    "06-health": 0.9,
    "07-communication": 1.0,
    "08-systems": 1.0,
    "09-risk": 1.1,
    "10-leadership": 1.0,
    "11-niche": 1.0,
    "12-ai-ops": 1.1,
    "13-b2b-owners": 1.1,
    "14-product": 1.1,
    "15-data": 1.0,
    "16-termux": 0.9,
    "17-agents": 1.1,
    "18-finance": 1.0,
    "19-travel": 0.8,
    "20-reading": 0.8,
}

WEIGHTS = {
    "практика":      0.10,
    "применимость":  0.18,
    "глубина":       0.15,
    "достоверность": 0.14,
    "новизна":       0.08,
    "ясность":       0.10,
    "актуальность":  0.05,
    "конкретность":  0.15,
    "вовлечённость": 0.05,
}

def load_feedback(conn):
    """feedback: +1/-1 по rule_id."""
    fb = {}
    try:
        for rid, d in conn.execute(
            "SELECT rule_id, COALESCE(SUM(verdict='+'),0) - COALESCE(SUM(verdict='-'),0) "
            "FROM feedback GROUP BY rule_id"):
            fb[rid] = d or 0
    except Exception:
        pass
    return fb

def score_rule(rule, fb_map, now):
    text = (rule.get("text") or "").strip()
    title = (rule.get("title") or "").strip()
    source = (rule.get("source") or "").strip()
    kind = (rule.get("kind") or "").strip().lower()
    full = f"{title} {text} {source} {kind}"
    low = full.lower()

    scores = {}
    imperative = sum(1 for k in ["сделай", "не ", "если", "используй", "проверь", "считай", "веди", "пиши"] if k in low)
    scores["практика"] = min(1.0, 0.4 * (imperative > 0) + 0.3 * min(imperative / 3, 1.0) + 0.3 * (kind in ("практика", "practice", "правило", "rule")))

    scores["применимость"] = min(1.0, 0.5 * (len(text) < 200) + 0.3 * (len(text) < 100) + 0.2 * (imperative > 0))

    explain = sum(1 for k in ["потому что", "так как", "означает", "принцип", "суть", "смысл"] if k in low)
    scores["глубина"] = min(1.0, 0.3 * (len(text) > 150) + 0.3 * (text.count(".") >= 2) + 0.4 * (explain > 0))

    src_score = 0.0
    if source:
        src_score += 0.4
        if any(k in source.lower() for k in ["книг", "book", "автор", "author"]): src_score += 0.3
        if any(k in source.lower() for k in ["практик", "practice", "опыт", "experience"]): src_score += 0.3
    scores["достоверность"] = min(1.0, src_score + 0.2 * bool(title))

    cat = rule.get("category") or ""
    cat_rarity = 1.0 if cat in ("12-ai-ops", "17-agents", "14-product", "09-risk") else 0.5
    scores["новизна"] = min(1.0, 0.6 * ("[hypothesis]" in text) + 0.4 * cat_rarity)

    scores["ясность"] = min(1.0, 0.4 * (20 <= len(text) <= 300) + 0.3 * (text.count(".") >= 1) + 0.3 * (text.count(",") >= 1))

    scores["актуальность"] = min(1.0, 0.7 * (kind in ("практика", "practice", "правило", "rule")) + 0.3 * (kind in ("принцип", "principle", "цитата", "quote")))

    # конкретность: числа, %, примеры, "если"
    concrete = sum(1 for k in ["₽", "%", "шаг", "пример", "если", "руб"] if k in low)
    scores["конкретность"] = min(1.0, concrete / 3)

    fb = fb_map.get(rule["id"], 0)
    scores["вовлечённость"] = min(1.0, max(0.0, (fb + 5) / 10))

    contrib = {k: scores[k] * WEIGHTS[k] for k in WEIGHTS}
    total = sum(contrib.values())
    cw = CATEGORY_WEIGHT.get(cat, 1.0)
    total = total * cw
    if scores["конкретность"] < 0.3:
        total *= 0.9
    share = {k: round(v / sum(contrib.values()), 3) if sum(contrib.values()) > 0 else 0.0 for k, v in contrib.items()}
    return round(total * 100, 2), scores, share

def main():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    rows = conn.execute("SELECT id, category, title, source, kind, text, axes FROM rules").fetchall()
    fb_map = load_feedback(conn)
    now = datetime.now(tz=timezone.utc)

    ranked = []
    for r in rows:
        doc = dict(r)
        score, axes, share = score_rule(doc, fb_map, now)
        ranked.append((score, r["id"], r["title"] or "", r["category"] or "", axes, share))

    ranked.sort(key=lambda x: (-x[0], x[1]))
    min_score = 0.0
    if "--min-score" in sys.argv:
        i = sys.argv.index("--min-score")
        if i + 1 < len(sys.argv):
            min_score = float(sys.argv[i+1])
    if min_score > 0:
        ranked = [x for x in ranked if x[0] >= min_score]
    print(f"Всего правил: {len(ranked)}" + (f" (min-score={min_score})" if min_score else "") + "\n")
    print("ТОП-20 по полезности:\n")
    for i, (score, rid, title, cat, axes, share) in enumerate(ranked[:20], 1):
        top_share = sorted(share.items(), key=lambda kv: -kv[1])[:4]
        print(f"{i:2}. [#{rid}] [{score:5.1f}] {title[:70]}")
        print(f"     cat={cat}  вклад: " + ", ".join(f"{k}={v*100:.0f}%" for k, v in top_share if v > 0))
        print()

    high = sum(1 for s, *_ in ranked if s >= 60)
    mid = sum(1 for s, *_ in ranked if 40 <= s < 60)
    low = sum(1 for s, *_ in ranked if s < 40)
    print(f"Порог: >=60 — {high}, 40–60 — {mid}, <40 — {low}")

    with open("ranked_rules.json", "w", encoding="utf-8") as f:
        json.dump([{"score": s, "id": i, "title": t, "category": c, "axes": a, "share": sh}
                   for s, i, t, c, a, sh in ranked], f, ensure_ascii=False, indent=2)
    print("→ ranked_rules.json")

if __name__ == "__main__":
    main()
