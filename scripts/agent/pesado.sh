#!/bin/sh
# pesado.sh [-m MEM] ORDEN… → corre ORDEN en un scope de systemd de usuario con límite de RAM (por omisión 5G, swap
# 0): si se pasa, muere esa orden y no la sesión del escritorio. Medido el 09-12-2026: la suite completa de `tests/`
# con `-n 3` más el entorno (~6,4 GB: 5 procesos de Claude Code, 2 `rea mcp`, Vibe) tumbó la app por RAM dos veces.
# Ejemplos:
#   sh scripts/agent/pesado.sh .venv/bin/python -m pytest -n 3 tests/gui tests/g57 tests/lut tests/emu
#   sh scripts/agent/pesado.sh -m 3G python3 scripts/emu_pruebas/ae_serie_arranques.py --puntos P.json
M=5G
[ "$1" = "-m" ] && { M="$2"; shift 2; }
[ $# -gt 0 ] || { echo "uso: pesado.sh [-m MEM] ORDEN…" >&2; exit 2; }
exec systemd-run --user --scope --quiet -p MemoryMax="$M" -p MemorySwapMax=0 "$@"
