#!/usr/bin/env bash
# Abre un aviso (issue) si algo falló y lo cierra solo cuando se arregla. GitHub le escribe al dueño del repositorio.
# Uso: aviso.sh <ok|falla> <título> <qué hacer>
set -euo pipefail
result=$1 title=$2 help=$3
open=$(gh issue list --state open --limit 100 --json number,title --jq "map(select(.title == \"$title\")) | .[0].number // empty")
if [ "$result" = ok ]; then
  if [ -n "$open" ]; then gh issue close "$open" --comment "Ya funciona de nuevo. Se cierra solo."; fi
elif [ -z "$open" ]; then
  gh issue create --title "$title" --assignee "$OWNER" --body "$help"$'\n\n'"Detalle: $RUN_URL"
fi
