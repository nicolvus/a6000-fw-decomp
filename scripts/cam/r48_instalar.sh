#!/bin/bash
# R48 (actualizador de fábrica forzado por SWD) + instalación de un DAT con el pmca del repo.
# Uso: scripts/cam/r48_instalar.sh PAQUETE.dat [LOG]
# Tras armarlo: sacar y poner la batería, encender. Si la instalación falla (0x1063, cuelgue), volver a
# sacar y poner la batería: R48 se rearma solo (hasta 4 intentos), como en el 4.09 (traspaso §1).
set -u
R=$(cd "$(dirname "$0")/../.." && pwd)
DAT=$(realpath "$1")
LOG=${2:-$R/analysis/gui/install-r48-$(date +%Y%m%d-%H%M).log}
PY=$R/.venv/bin/python
W=$(mktemp -d)
log() { echo "$(date +%T) $*" | tee -a "$LOG"; }
actualizador() { lsusb | grep -qi 054c:03e2; }

( cd "$(dirname "$DAT")" && grep " $(basename "$DAT")$" SHA256SUMS | sha256sum -c --status ) || { log "el DAT no cuadra con su SHA256SUMS"; exit 1; }
log "DAT $DAT sha256 $(sha256sum "$DAT" | cut -c1-64)"
for intento in 1 2 3 4; do
  if ! actualizador; then
    log "intento $intento: R48 armado; saca y pon la batería y enciende"
    # shortcut: sin USB del actualizador en 12 ciclos se rinde; volver a lanzar el script.
    for n in $(seq 1 12); do
      LOGF=$W/r48.log openocd -f "$R/analysis/e26-recovery/r48_updater_swd.cfg" 2>&1 | tail -c 200000 > "$W/openocd-$n.out"
      log "  R48 ciclo $n: $(tail -1 "$W/r48.log" 2>/dev/null)"
      for _ in $(seq 1 30); do actualizador && break 2; sleep 2; done
    done
    actualizador || { log "sin actualizador"; exit 1; }
  fi
  log "actualizador 054c:03e2 presente; espero 25 s"; sleep 25
  ( cd "$R/references/pmca" && PYTHONPATH=. "$PY" -u pmca-console.py firmware -f "$DAT" ) >> "$LOG" 2>&1
  tail -3 "$LOG" | grep -qx Done && { log "INSTALADO"; exit 0; }
  log "intento $intento sin Done; ciclo de batería para reintentar"
  for _ in $(seq 1 300); do actualizador || break; sleep 2; done  # hasta 10 min para el ciclo de batería
done
log "AGOTADOS"; exit 1
