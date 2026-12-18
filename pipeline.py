import config_check  # валидация профилей при старте
import json
import hashlib, sys, hashlib
import time
from brain import ask_json, ask, last_backend
from datetime import datetime
from config import TOP_K
from db import get_conn
from rules_retriever import get_candidates
from axes import get_weights

def score_rule(rule_axes: dict, query_weights: dict) -> float:
    return sum(query_weights.get(a, 0) * w for a, w in rule_axes.items())

HYPOTHESIS_PENALTY = 0.8

def _is_hypothesis(text: str) -> bool:
    return bool(text) and "[hypothesis]" in text

def feedback_map(conn) -> dict:
    bonus = {}
    try:
        for rid, d in conn.execute(
            "SELECT rule_id, COALESCE(SUM(verdict='+'),0) - COALESCE(SUM(verdict='-'),0) "
            "FROM feedback GROUP BY rule_id"):
            bonus[rid] = 2 * (d or 0)
    except Exception:
        pass
    return bonus

def _ensure_wkey(conn):
    try:
        conn.execute("ALTER TABLE solved ADD COLUMN wkey TEXT")
        conn.commit()
    except Exception:
        pass  # колонка уже есть

def _wkey(weights):
    if not weights:
        return None
    return hashlib.sha1(json.dumps(weights, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

def check_cache(query, weights=None):
    conn = get_conn()
    _ensure_wkey(conn)
    wk = _wkey(weights)
    if wk:
        row = conn.execute("SELECT rule_ids, brain FROM solved WHERE question = ? AND wkey = ?", (query, wk)).fetchone()
    else:
        row = conn.execute("SELECT rule_ids, brain FROM solved WHERE question = ?", (query,)).fetchone()
    if not row:
        return None
    try:
        data = json.loads(row[0])
    except (ValueError, TypeError):
        return None
    return (data, row[1])

def save_solved(query, rule_ids, brain_name, answer="", weights=None):
    conn = get_conn()
    _ensure_wkey(conn)
    wk = _wkey(weights)
    conn.execute("INSERT OR REPLACE INTO solved (question, rule_ids, ts, brain, wkey) VALUES (?, ?, ?, ?, ?)",
        (query, json.dumps({"ids": rule_ids, "answer": answer}, ensure_ascii=False),
         datetime.now().isoformat(), brain_name, wk))
    conn.commit()

def _ph(prompt: str) -> str:
    return hashlib.sha1(prompt.encode()).hexdigest()

def cache_get(prompt):
    try:
        conn = get_conn()
        conn.execute("CREATE TABLE IF NOT EXISTS prompt_cache (prompt_hash TEXT PRIMARY KEY, response TEXT, ts TEXT)")
        row = conn.execute("SELECT response FROM prompt_cache WHERE prompt_hash = ?", (_ph(prompt),)).fetchone()
        return json.loads(row[0]) if row else None
    except Exception:
        return None

def cache_put(prompt, obj):
    try:
        conn = get_conn()
        conn.execute("INSERT OR REPLACE INTO prompt_cache VALUES (?, ?, ?)",
                     (_ph(prompt), json.dumps(obj, ensure_ascii=False), datetime.now().isoformat()))
        conn.commit()
    except Exception:
        pass

def _tokens(s):
    import re
    return {w for w in re.findall(r"[а-яёa-z0-9]{4,}", (s or "").lower())}

def for_model(text):
    """Текст правила, как его видит модель: без служебных меток базы."""
    return (text or '').replace('[hypothesis]', '').replace('[проверить издание]', '')


def _related(a, b):
    n = 0
    for x, y in zip(a, b):
        if x != y:
            break
        n += 1
    return n >= 4 or (n >= 3 and len(a) <= 5 and len(b) <= 5)


def relevance_gate(query, picked, texts):
    """Оставляем правила с общим корнем слов: префикс >= 4 символов,
    для коротких слов (до 5 букв) >= 3. Так «цена»/«цену»/«ценой» совпадают,
    а «клиент»/«климат» — нет."""
    qw = _tokens(query)
    out = []
    for rid in picked:
        rw = _tokens(texts.get(rid) or "")
        if any(_related(a, b) for a in qw for b in rw):
            out.append(rid)
    return out


def model_pick(query, candidates, weights=None):
    wline = json.dumps(weights, ensure_ascii=False) if weights else ''
    conn = get_conn()
    ids = [c[1] for c in candidates]
    qm = ",".join("?" * len(ids))
    texts = {rid: for_model(t) for rid, t in conn.execute(
        f"SELECT id, title || ' ' || text FROM rules WHERE id IN ({qm})", ids)} if ids else {}
    lines = [f"{rid} (позиция {i + 1} из {len(candidates)}, очки {s}): {title} — {(texts.get(rid) or '')[:400]}"
             for i, (s, rid, title, hits, ax) in enumerate(candidates)]

    parsed = ask_json_retry_cached(
        'Вопрос: ' + query + '\nВыбери до 3 правил, которые РЕАЛЬНО отвечают на вопрос.\n'
        'Правило отвечает на вопрос, только если его тема совпадает с сутью вопроса, '
        'а не просто смежна. Например, «как выбрать главную метрику» — это правило о выборе '
        'и о том, какой должна быть главная метрика, а не о способе измерять конкретную метрику.\n'
        'Правила (id: заголовок — текст):\n' + "\n".join(lines) + '\n'
        'Внимание на оси: правило с подходящей осью всё равно НЕ отвечает на вопрос, если его текст про другую сферу жизни (книги, спорт, личный распорядок).\nПравила отсортированы по релевантности retrieval: чем выше позиция, тем вероятнее правило отвечает на вопрос. Оценивай каждое по тексту, но верхние позиции не пропускай без веской причины.\nВыбери от 2 до 3 правил, которые РЕАЛЬНО отвечают на вопрос; лучше меньше, чем нерелевантные. Ответь только JSON: {"ids": [числа]}\n'
        'Если ни одно не отвечает на вопрос — верни пустой список.')

    known = {rid for _, rid, _, _, _ in candidates}
    if parsed and isinstance(parsed.get("ids"), list):
        picked = relevance_gate(query, [x for x in parsed["ids"] if x in known][:3], texts)
        print(f"model_pick: модель предложила {parsed.get('ids')}, после фильтра {picked}", file=sys.stderr)
        if picked:
            print(f"model_pick: модель выбрала {picked}", file=sys.stderr)
            return picked
        print("model_pick: всё отсеял фильтр релевантности — фолбэк", file=sys.stderr)
    print("model_pick: модель не ответила — фолбэк с разнообразием по осям", file=sys.stderr)
    try:
        fb_ax = {rid: ax for rid, ax in conn.execute(f"SELECT id, axes FROM rules WHERE id IN ({qm})", ids)}
    except Exception:
        fb_ax = {}
    fb, used_ax = [], set()
    for s, rid, title, hits, ax in candidates:      # по одному с разных доминирующих осей
        try:
            ra = json.loads(fb_ax.get(rid) or "{}")
            dom = max(ra.items(), key=lambda kv: kv[1])[0] if ra else "?"
        except ValueError:
            dom = "?"
        if dom in used_ax:
            continue
        used_ax.add(dom)
        fb.append(rid)
        if len(fb) == 3:
            break
    for s, rid, title, hits, ax in candidates:      # добор до трёх по скору
        if rid not in fb:
            fb.append(rid)
        if len(fb) == 3:
            break
    return fb

def interpret(query, rule_ids, weights=None):
    wline = json.dumps(weights, ensure_ascii=False) if weights else ''
    conn = get_conn()
    lines = []
    for rid in rule_ids:
        row = conn.execute("SELECT title, text FROM rules WHERE id = ?", (rid,)).fetchone()
        if row:
            lines.append(f"[{rid}] {row[0]}: {for_model(row[1])[:600]}")
    fav = []
    try:
        rows = conn.execute("SELECT rule_id, SUM(verdict='+') up FROM feedback GROUP BY rule_id HAVING up > 0 ORDER BY up DESC LIMIT 5").fetchall()
        fav = [str(r[0]) for r in rows]
    except Exception:
        pass
    fav_line = ('Правила, которые пользователь ранее отмечал полезными: [' + '], ['.join(fav) +
                ']. Если какое-то из них есть в списке правил выше — отдавай ему приоритет. Номера из этого перечня, которых нет в списке правил выше, не цитировать и не упоминать.\n\n') if fav else ''
    prompt = (('Веса осей вопроса: ' + wline + '\n\n' if wline else '') + 'Вопрос пользователя: ' + query + '\n\n'
              'Правила:\n' + '\n'.join(lines) + '\n\n' + fav_line +
              'Дай короткий практический ответ на вопрос пользователя (3-5 предложений). '
              'Ссылайся ТОЛЬКО на номера правил из списка выше, не выдумывай номера. '
              'Опирайся на правила и ссылайся на них номером в квадратных скобках, например [257]. '
              'Если правила не отвечают на вопрос — честно скажи это. '
                                'Не приписывай правилам то, чего в их тексте нет: каждый совет в ответе должен прослеживаться до текста правила. '
                                'Если хочешь добавить мысль сверх правил — явно пометь её как «мой совет вне правил». '
                                        'РАЗРЕШЕНЫ только эти номера: [' + ', '.join(str(i) for i in rule_ids) + ']. Любой другой номер запрещён — не упоминай его даже по памяти.')
    try:
        ans = (ask(prompt, timeout=60, allow_ollama=False) or '').strip()
    except Exception:
        return ''
    # контроль цитат: номера из ответа должны быть среди переданных правил
    import re
    cited = {int(x) for x in re.findall(r'\[(\d+)\]', ans)}
    bogus = cited - set(rule_ids)
    if bogus:
        print(f"цитаты-призраки: {sorted(bogus)} — модель ссылалась на непереданные правила, вычищаю из текста", file=sys.stderr)
        for rid in sorted(bogus):
            ans = re.sub(rf"(?:правило\s*)?№?\s*\[{rid}\]\s*:?", "", ans)
    if not cited or bogus:
        print("interpret: ответ без цитат — верификационный ретрай", file=sys.stderr)
        retry_prompt = prompt + ('\n\nКРИТИЧНО: твой предыдущий ответ не содержал ссылок на правила. '
                                 'Перепиши ответ, опираясь ТОЛЬКО на правила выше, '
                                 'со ссылками вида [123]. Если они не отвечают — скажи это прямо.')
        try:
            ans2 = (ask(retry_prompt, timeout=60, allow_ollama=False) or '').strip()
            cited2 = {int(x) for x in re.findall(r'\[(\d+)\]', ans2)}
            if cited2 and cited2 <= set(rule_ids):
                ans = ans2
        except Exception:
            pass
    return ans

def ask_json_retry(prompt, timeout=30, tries=3, **_):
    for i in range(tries):
        try:
            r = ask_json(prompt, timeout=timeout, allow_ollama=False)
            if r:
                return r
            if i == 0:
                prompt += ('\n\nВНИМАНИЕ: предыдущий ответ не разобрался как JSON. '
                           'Верни ОДИН валидный JSON-объект без markdown и пояснений.')
        except Exception:
            pass
        time.sleep(1)
    return None

def ask_json_retry_cached(prompt, **kw):
    c = cache_get(prompt)
    if c is not None:
        if isinstance(c, dict) and c.get("brain"):  # восстанавливаем имя бэкенда из кэша
            import brain as _brain
            _brain._last = c["brain"]
            c = {k: v for k, v in c.items() if k != "brain"}
        return c
    r = ask_json_retry(prompt, **kw)
    if r:
        if isinstance(r, dict):
            r = dict(r)
            r["brain"] = last_backend()
        cache_put(prompt, r)
    return r

def pipeline(query):
    weights = get_weights(query)
    cached = check_cache(query, weights)
    if cached:
        return {"source": "cache", "rules": (cached[0].get("ids") if isinstance(cached[0], dict) else cached[0]),
        "answer": (cached[0].get("answer", "") if isinstance(cached[0], dict) else ""), "brain": cached[1]}

    rough = get_candidates(query, top_k=32)
    if not rough:
        return {"source": "none", "rules": []}

    for _try in range(3):
        weights = get_weights(query)
        if max(weights.values()) >= 0.3:
            break
        time.sleep(1)
    conn = get_conn()
    bonus = feedback_map(conn)

    if max(weights.values()) < 0.3:
        print("веса равномерные — ранжирование в этот раз слабое", file=sys.stderr)

    seen = {r[1] for r in rough}

    # расширение запроса: модель подбирает синонимы (вызов кэшируется — повторные темы бесплатны)
    kw = ask_json_retry_cached('Вопрос: ' + query + '\nДай 5-8 поисковых ключей к вопросу: синонимы, термины, англ. аббревиатуры и устоявшиеся названия концептов (например, North Star Metric, retention, LTV). Обязательно добавь 1-2 русских ключа с общей темой вопроса. Ответь только JSON: {"keys": ["..."]}', timeout=30)
    if kw and isinstance(kw.get("keys"), list):
        print("ключи:", kw["keys"], file=sys.stderr)
        for k in [str(x) for x in kw["keys"]][:8]:
            try:
                for hit in get_candidates(k, top_k=3):
                    if hit[1] not in seen:
                        rough.append(hit)
                        seen.add(hit[1])
            except Exception:
                pass
    else:
        print("ключи: модель не ответила — идём без расширения", file=sys.stderr)

    # оси-ключи: сильная ось вопроса — это готовый поисковый ключ
    for axis, w in sorted(weights.items(), key=lambda x: -x[1])[:2]:
        try:
            for hit in get_candidates(axis, top_k=5):
                if hit[1] not in seen:
                    rough.append(hit)
                    seen.add(hit[1])
        except Exception:
            pass

    # страховка по осям: топ по score_rule добавляем всегда — модель в model_pick отсеет нерелевантное
    pool = conn.execute("SELECT id, title, axes, text FROM rules WHERE axes IS NOT NULL AND axes NOT IN ('', '{}')").fetchall()
    ranked_pool = []
    for rid, title, ax, txt in pool:
        try:
            ax_obj = json.loads(ax)
        except ValueError:
            ax_obj = {}
        dom = max(ax_obj.items(), key=lambda kv: kv[1])[0] if ax_obj else "?"
        s = score_rule(ax_obj, weights)
        if _is_hypothesis(txt):
            s *= HYPOTHESIS_PENALTY
        ranked_pool.append((s, rid, title, dom))
    ranked_pool.sort(key=lambda x: (-x[0], x[1]))
    extra, axis_quota = [], {}
    for s, rid, title, dom in ranked_pool:
        if len(extra) >= 16:
            break
        if axis_quota.get(dom, 0) >= 6:  # не больше 6 правил с одной доминирующей осью
            continue
        extra.append((s, rid, title))
        axis_quota[dom] = axis_quota.get(dom, 0) + 1
    rough = rough + [(0, rid, title, 0.0) for _, rid, title in extra if rid not in seen]

    # axes всех кандидатов одним запросом вместо N
    ids = [r[1] for r in rough]
    qm = ",".join("?" * len(ids))
    axes_map = {rid: ax for rid, ax in conn.execute(
        f"SELECT id, axes FROM rules WHERE id IN ({qm})", ids)} if ids else {}
    text_map = {rid: (txt or "") for rid, txt in conn.execute(
        f"SELECT id, text FROM rules WHERE id IN ({qm})", ids)} if ids else {}

    scored = []
    for score, rid, title, hits in rough:
        try:
            ra = json.loads(axes_map.get(rid) or "{}")
        except ValueError:
            ra = {}
        axis_s = score_rule(ra, weights)
        if _is_hypothesis(text_map.get(rid, "")):
            axis_s *= HYPOTHESIS_PENALTY
        # ось главнее слов: семантика × 100, история фидбека — очки, ключевые слова — тайбрейк
        final = round(axis_s * 100 + bonus.get(rid, 0) + score, 2)
        scored.append((final, rid, title, hits, round(axis_s, 3)))

    scored.sort(key=lambda c: (-c[0], c[1]))
    top = scored[:TOP_K]

    picked = model_pick(query, top, weights)
    if not picked:
        near_parts, used_ax = [], set()
        for s, rid, t, h, ax in top:
            try:
                ax_obj = json.loads(axes_map.get(rid) or "{}")
                dom = max(ax_obj.items(), key=lambda kv: kv[1])[0] if ax_obj else "?"
            except ValueError:
                dom = "?"
            if dom in used_ax:
                continue
            used_ax.add(dom)
            near_parts.append(f"[{rid}] {t}")
            if len(near_parts) == 3:
                break
        for s, rid, t, h, ax in top:  # добор до трёх, если осей в топе мало
            if f"[{rid}] {t}" not in near_parts:
                near_parts.append(f"[{rid}] {t}")
            if len(near_parts) == 3:
                break
        near = ", ".join(near_parts)
        return {"source": "live", "brain": last_backend(),
                "answer": ("Релевантных правил в базе для этого вопроса не нашлось. "
                           f"Ближайшие по осям — смежные, решения по ним не строю: {near}."),
                "weights": weights, "picked": [],
                "ranked": [(s, rid, t, ax) for s, rid, t, _, ax in top]}
    answer = interpret(query, picked, weights)
    save_solved(query, picked, last_backend(), answer, weights)
    return {"source": "live",
        "brain": last_backend(),
        "answer": answer, "weights": weights, "picked": picked,
            "ranked": [(s, rid, t, ax) for s, rid, t, _, ax in top]}

if __name__ == "__main__":
    q = " ".join(sys.argv[1:]) or "как выбрать главную метрику продукта"
    t0 = time.perf_counter()
    out = pipeline(q)
    latency = round(time.perf_counter() - t0, 3)
    out["latency_s"] = latency
    try:
        from db import get_conn
        conn = get_conn()
        if "latency_s" not in [r[1] for r in conn.execute("PRAGMA table_info(solved)")]:
            conn.execute("ALTER TABLE solved ADD COLUMN latency_s REAL")
            conn.commit()
        conn.execute(
            "UPDATE solved SET latency_s=? WHERE question=? AND ts=(SELECT MAX(ts) FROM solved WHERE question=?)",
            (latency, q, q),
        )
        conn.commit()
    except Exception as e:
        print(f"latency не записана: {e}", file=sys.stderr)
    print(f"латентность: {latency}s", file=sys.stderr)
    print(json.dumps(out, ensure_ascii=False, indent=2))
