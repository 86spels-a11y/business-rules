#!/bin/bash
if [ "$#" -lt 1 ]; then
  echo "Использование: ./scripts/search.sh \"<ключевое слово>\""
  exit 1
fi
echo "🔍 Поиск: $1"
rg -i --color=always "$1" rules/ || grep -i -n "$1" rules/*.md
