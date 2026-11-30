#!/bin/bash
# check-db.sh — чек-лист базы правил: нумерация, дубли, гипотезы, иероглифы, ссылки
set -uo pipefail

RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; NC='\033[0m'
ok()   { echo -e "${GREEN}✅ $1${NC}"; }
fail() { echo -e "${RED}❌ $1${NC}"; FAIL=1; }
warn() { echo -e "${YELLOW}⚠️  $1${NC}"; }
FAIL=0

TMPD="$HOME/.cache/check-db"
mkdir -p "$TMPD"

echo "═══ ЧЕК-ЛИСТ БАЗЫ ПРАВИЛ ═══"
echo

# 1. Общее количество правил
TOTAL=$(rg -c "^\d+\." rules/ | awk -F: '{s+=$2} END {print s}')
if [ "$TOTAL" -eq 500 ]; then
  ok "Общее число правил: $TOTAL (ожидание 500)"
else
  fail "Общее число правил: $TOTAL (ожидание 500)"
fi

# 2. Сквозная нумерация: дыры и лишние номера
seq 1 500 > "$TMPD/expected.txt"
rg -oNI "^\d+\." rules/ | sed 's/\.//' | sort -n | uniq > "$TMPD/actual.txt"
if diff -q "$TMPD/expected.txt" "$TMPD/actual.txt" > /dev/null; then
  ok "Нумерация 1–500 без дыр и пропусков"
else
  fail "Проблемы с нумерацией:"
  diff "$TMPD/expected.txt" "$TMPD/actual.txt" | grep '^>' | awk '{print "   лишний номер: " $2}'
  diff "$TMPD/expected.txt" "$TMPD/actual.txt" | grep '^<' | awk '{print "   пропуск: " $2}'
fi

# 3. Дубликаты по номеру
DUPES=$(rg -oNI "^\d+\." rules/ | sort | uniq -d)
if [ -z "$DUPES" ]; then
  ok "Дубликатов номеров нет"
else
  fail "Дубликаты номеров: $DUPES"
fi

# 4. Дубли по названию правил
SAME_NAME=$(rg -oNI '^(\d+)\. «([^»]+)»' -r '$2' rules/ | sort | uniq -d)
if [ -z "$SAME_NAME" ]; then
  ok "Дублирующихся названий правил нет"
else
  warn "Одинаковые названия (проверить вручную): $SAME_NAME"
fi

# 5. CJK-символы
CJK=$(rg -n '[\p{Han}\p{Hiragana}\p{Katakana}\p{Hangul}]' rules/ || true)
if [ -z "$CJK" ]; then
  ok "Иероглифов / каны / хангыля нет"
else
  fail "Найдены CJK-символы:"
  echo "$CJK" | sed 's/^/   /'
fi

# 6. Счётчик гипотез (ожидание 25: 3 из 151–250 + 2 из 251–275 + 1 из 276–300 + 2 из 351–400 + 1 из 451–500 + 17 из 101–150... уточнение ниже)
HYPO=$(rg -c "hypothesis" rules/ | awk -F: '{s+=$2} END {print s}')
if [ "$HYPO" -eq 26 ]; then
  ok "Гипотез размечено: $HYPO (ожидание 26)"
else
  warn "Гипотез: $HYPO (ожидание 26)"
fi
rg -c "hypothesis" rules/ | sed 's/^/   /'

# 7. Ссылки «см. #N» ведут на существующие правила
BROKEN_REFS=""
for ref in $(rg -oNI 'см\. #[0-9]+' rules/ | grep -oE '[0-9]+$'); do
  if ! rg -q "^${ref}\. " rules/; then
    BROKEN_REFS="$BROKEN_REFS $ref"
  fi
done
if [ -z "$BROKEN_REFS" ]; then
  ok "Все ссылки «см. #N» ведут на существующие правила"
else
  fail "Битые ссылки: см.$BROKEN_REFS"
fi

# 8. Формат строк: номер + тезис с тире
BAD_FORMAT=$(rg -n '^\d+\. ' rules/ | rg -v '—' | wc -l)
if [ "$BAD_FORMAT" -eq 0 ]; then
  ok "Формат строк выдержан (номер — тезис с тире)"
else
  fail "Строк без тире-разделителя: $BAD_FORMAT"
  rg -n '^\d+\. ' rules/ | rg -v '—' | head -5 | sed 's/^/   /'
fi

# 9. Заголовки разделов
for f in rules/*.md; do
  if ! head -1 "$f" | rg -q '^# '; then
    warn "$f не начинается с заголовка раздела"
  fi
done
ok "Проверка заголовков завершена"

# 10. Git
if git diff --quiet 2>/dev/null; then
  ok "Git: незакоммиченных изменений нет"
else
  warn "Git: есть незакоммиченные изменения — git add -A && git commit"
fi

echo
if [ "$FAIL" -eq 0 ]; then
  echo -e "${GREEN}═══ ИТОГ: все проверки пройдены ═══${NC}"
else
  echo -e "${RED}═══ ИТОГ: есть ошибки — см. ❌ выше ═══${NC}"
fi
exit $FAIL
