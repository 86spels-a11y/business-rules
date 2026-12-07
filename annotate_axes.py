import json, time
from db import get_conn
from brain import ask_json
from axes import AXES

BATCH = 3

PROMPT = """Ты размечаешь правила для поисковой системы. Для каждого правила выбери 1-3 оси и назначь веса. Сумма весов одного правила = 1.0.
ВНИМАНИЕ: разрешены ТОЛЬКО эти оси, никакие другие придумывать нельзя:
метрика, клиент, время, процесс, деньги, команда, личное, риск
Даже если ни одна ось не подходит идеально — выбери две наиболее близкие по смыслу.
Пример ответа (только JSON, без пояснений):
{"3": {"личное": 0.6, "процесс": 0.4}, "7": {"процесс": 0.7, "риск": 0.3}}
Правила:
{listing}"""

def valid_axes(raw):
    if not isinstance(raw, dict):
        return None
    clean = {a: float(raw[a]) for a in AXES if a in raw and isinstance(raw[a], (int, float))}
    clean = {a: w for a, w in clean.items() if w > 0}
    if not clean:
        return None
    total = sum(clean.values()) or 1.0
    return {a: round(w / total, 2) for a, w in clean.items()}

def main():
    conn = get_conn()
    todo = conn.execute(
        "SELECT id, title FROM rules WHERE axes IS NULL OR axes = '' OR axes = '{}'").fetchall()
    print(f"К разметке: {len(todo)} правил")
    for i in range(0, len(todo), BATCH):
        chunk = todo[i:i + BATCH]
        listing = "\n".join(f"{rid}: {title}" for rid, title in chunk)
        try:
            parsed = ask_json(PROMPT.format(listing=listing), timeout=60, allow_ollama=False)
        except Exception:
            parsed = None
        for rid, title in chunk:
            ax = valid_axes(parsed.get(str(rid))) if parsed else None
            if not ax:
                # предохранитель: абстрактным правилам — дефолт, чтобы не буксовать
                ax = {"личное": 0.5, "процесс": 0.5}
                print(f"  {rid} {title!r} — дефолтные оси (модель не осилила)")
            conn.execute("UPDATE rules SET axes = ? WHERE id = ?",
                         (json.dumps(ax, ensure_ascii=False), rid))
        conn.commit()
        print(f"[{i + len(chunk)}/{len(todo)}] блок закрыт")
        time.sleep(1)
    left = conn.execute(
        "SELECT COUNT(*) FROM rules WHERE axes IS NULL OR axes = '' OR axes = '{}'").fetchone()[0]
    print(f"Осталось без осей: {left}")

if __name__ == "__main__":
    main()
