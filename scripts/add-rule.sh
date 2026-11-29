#!/bin/bash
if [ "$#" -lt 3 ]; then
  echo "Использование: ./scripts/add-rule.sh <файл.md> <номер> \"<текст правила>\""
  exit 1
fi
FILE=$1
NUM=$2
shift 2
TEXT="$@"
echo "$NUM. $TEXT" >> "rules/$FILE"
echo "✅ Добавлено правило #$NUM в rules/$FILE"
