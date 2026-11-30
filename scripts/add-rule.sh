#!/bin/bash

if [ $# -lt 3 ]; then
  echo "Использование: $0 <файл> <номер> <текст правила>"
  echo "Пример: $0 11-niche.md 101 \"Клиент на всю жизнь (Сьюэлл) — LTV 5–7 визитов\""
  exit 1
fi

FILE=$1
NUM=$2
shift 2
RULE="$*"

if [ ! -f "rules/$FILE" ]; then
  echo "⚠️  Файл rules/$FILE не найден. Доступные:"
  ls rules/
  exit 1
fi

if rg -q "^\s*${NUM}\.\s" "rules/$FILE"; then
  echo "⚠️  Номер $NUM уже есть в rules/$FILE:"
  rg -n "^\s*${NUM}\.\s" "rules/$FILE"
  exit 1
fi

printf '%s. %s\n' "$NUM" "$RULE" >> "rules/$FILE"
echo "✅ Добавлено в rules/$FILE:"
rg -n "^\s*${NUM}\.\s" "rules/$FILE"
