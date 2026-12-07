import json
import sys
from pathlib import Path

import yaml
from brain import ask_json

AXES = ["бизнес", 
    "метрика", "клиент", "время", "процесс",
    "деньги", "команда", "личное", "риск",
]

PROMPT = """Определи, какие оси релевантны вопросу, и распредели вес (сумма = 1.0).
Оси: {axes}
Вопрос: {query}
Ответь только JSON: {{"метрика": 0.6, "клиент": 0.3, ...}} Сначала определи, о какой сфере жизни вопрос, и только потом распределяй веса. Найм, подбор и увольнение сотрудников — ось «команда», а не «деньги»: затраты на найм не суть вопроса. Личные привычки и дисциплина — ось «личное», а не «процесс». Доминирующая ось не выше 0.6, кроме сугубо финансовых вопросов. Осей в ответе — от 1 до 4, только релевантные."""

PROFILE = {
    "привычк": {"личное": 0.6, "процесс": 0.4},
    "подушк": {"деньги": 0.8, "процесс": 0.2},
    "резерв": {"деньги": 0.8, "процесс": 0.2},
    "накоп": {"деньги": 0.8, "процесс": 0.2},
    "откладыва": {"деньги": 0.6, "процесс": 0.4},
    "бюджет": {"бизнес": 0.7, "процесс": 0.3},
    "метрик": {"метрика": 0.7, "процесс": 0.2, "клиент": 0.1},
    "retention": {"метрика": 0.7, "клиент": 0.3},
    "ltv": {"метрика": 0.7, "клиент": 0.3},
    "sql": {"процесс": 0.8, "риск": 0.2},
    "запрос": {"процесс": 0.8, "риск": 0.2},
    "мигр": {"процесс": 0.6, "риск": 0.4},
    "книг": {"личное": 0.7, "процесс": 0.3},
    "чита": {"личное": 0.7, "процесс": 0.3},
    "глубок": {"время": 0.7, "процесс": 0.3},
    "распорядк": {"время": 0.7, "процесс": 0.3},
    "фокус": {"время": 0.6, "процесс": 0.4},    "клиент": {"клиент": 0.6, "метрика": 0.4},
    "делег": {"команда": 0.7, "процесс": 0.3},
    "сотрудник": {"команда": 0.5, "бизнес": 0.2, "риск": 0.3},
    "повыш": {"команда": 0.5, "бизнес": 0.2, "риск": 0.3},
    "риск": {"риск": 0.7, "процесс": 0.3},
    "мотивир": {"команда": 0.6, "личное": 0.4},
    "переговор": {"клиент": 0.5, "бизнес": 0.3, "процесс": 0.2},
    "выгор": {"личное": 0.7, "время": 0.3},
    "инвест": {"деньги": 0.7, "риск": 0.3},
    "старт": {"метрика": 0.5, "риск": 0.3, "бизнес": 0.2},
    "наня": {"команда": 0.7, "процесс": 0.3},
    "наним": {"команда": 0.7, "процесс": 0.2, "риск": 0.1},
    "время": {"время": 0.5, "процесс": 0.2, "метрика": 0.3},
    "эконом": {"время": 0.4, "метрика": 0.3, "клиент": 0.3},

}



def _load_overrides():
    path = Path(__file__).resolve().parent / "profiles.yaml"
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        ko = data.get("keyword_overrides") or {}
        merged = dict(PROFILE)
        merged.update(ko)  # YAML перекрывает встроенные по совпадающему ключу
        return merged
    except Exception as e:
        print(f"keyword_overrides не прочитан ({e}), работаю на встроенном PROFILE", file=sys.stderr)
        return dict(PROFILE)

PROFILE_ALL = _load_overrides()


def local_pick(query):
    q = query.lower()
    hits = [(kw, w) for kw, w in PROFILE_ALL.items() if kw in q]
    if not hits:
        return None
    best = max(len(kw) for kw, _ in hits)
    specific = [w for kw, w in hits if len(kw) == best]
    merged = {}
    for w in specific:
        for axis, val in w.items():
            merged[axis] = max(merged.get(axis, 0.0), val)
    total = sum(merged.values()) or 1.0
    return {a: round(v / total, 3) for a, v in merged.items()}

def get_weights(query):
    lw = local_pick(query)
    if lw is not None:
        return lw
    raw = ask_json(PROMPT.format(axes=", ".join(AXES), query=query))
    if not raw:
        return {a: 1.0 / len(AXES) for a in AXES}
    total = sum(raw.values()) or 1.0
    return {a: round(raw.get(a, 0) / total, 3) for a in AXES}

if __name__ == "__main__":
    import sys
    q = " ".join(sys.argv[1:]) or "как выбрать главную метрику продукта"
    print(json.dumps(get_weights(q), ensure_ascii=False, indent=2))
