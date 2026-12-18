# business-rules

501 правило для принятия решений: 20 категорий, 9 осей, веса 1.0.

## Компоненты
- `rank_rules.py` — рейтинг полезности: 9 осей, веса = 1.0, штраф за общность ×0.9, feedback 0.05.
- `pipeline.py`, `rules_retriever.py`, `axes.py` — RAG по правилам.
- `db/sto.db` — SQLite: `rules` (501), `feedback` (5), `solved`, `events`.
- `rules/*.md` — исходники (20 файлов).

## Запуск
```bash
python3 rank_rules.py          # рейтинг
python3 rank_rules.py | head   # топ-20
Рейтинг

· Топ-1: #265 Ретеншен-тест — 80.0
· >=70: 11, >=60: 59, >=50: 164
· 9 осей, веса = 1.0, штраф за общность, feedback 0.05

Лицензия

MIT
