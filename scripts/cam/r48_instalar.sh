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
# Tras R48 el actualizador puede enumerar como 054c:0994 (almacenamiento) o 054c:03e2: pmca acepta ambos.
camara() { lsusb | grep -qiE '054c:(0994|03e2)'; }

( cd "$(dirname "$DAT")" && grep " $(basename "$DAT")$" SHA256SUMS | sha256sum -c --status ) || { log "el DAT no cuadra con su SHA256SUMS"; exit 1; }
log "DAT $DAT sha256 $(sha256sum "$DAT" | cut -c1-64)"
for intento in 1 2 3 4; do
  rm -f "$W/r48.log"
  log "intento $intento: R48 armado; saca y pon la batería y enciende"
  LOGF=$W/r48.log openocd -f "$R/analysis/e26-recovery/r48_updater_swd.cfg" 2>&1 | tail -c 200000 > "$W/openocd-$intento.out"
  log "  R48: $(tail -1 "$W/r48.log" 2>/dev/null)"
  grep -q "FIN: actualizador en marcha" "$W/r48.log" || continue
  for _ in $(seq 1 60); do camara && break; sleep 1; done
  sleep 10
  # 0x1043 al 95 % = /setting llena: borrar init_bk.bak con la shell del actualizador (LIMPIA_SETTING=1) y
  # comprobar el listado posterior (sin df en el actualizador). Si no queda limpia, no se instala.
  # Una vez verificada no se repite: pmca tras la shell en el mismo arranque se cuelga en "Initializing
  # firmware update" (28-11: 4.09 y dos veces el 4.11); R48 entra directo al actualizador y nada la vuelve a llenar.
  if [ "${LIMPIA_SETTING:-0}" = 1 ]; then
    limpia=0
    for _ in 1 2 3; do
      timeout 300 "$PY" -u "$R/scripts/cam/ushell.py" "$R" "ls -l /setting; rm -f /setting/init_bk.bak; sync; echo __TRAS__; ls -l /setting" > "$W/setting.out" 2>&1
      cat "$W/setting.out" >> "$LOG"
      if "$PY" "$R/scripts/cam/setting_ocupado.py" < "$W/setting.out" | tee -a "$LOG" | grep -q '^OK'; then limpia=1; break; fi
      sleep 15
    done
    [ $limpia = 1 ] || { log "/setting sin limpiar: no instalo (ver runbook-setting-llena.md)"; exit 2; }
    LIMPIA_SETTING=0
    sleep 15
  fi
  # QUITA_APPS=1: antes de un paquete BIS, borra los .apk de /android/data/app (Tweak & co. retienen el montaje y el
  # apagado BIS aborta con EBUSY) y deja el listado completo de /android/data en el log (CAM-SETTING-2).
  if [ "${QUITA_APPS:-0}" = 1 ]; then
    A=/tmp_updater/ad
    timeout 300 "$PY" -u "$R/scripts/cam/ushell.py" "$R" "mkdir -p $A; mount -t vfat /dev/nflasha17 $A && { ls -lR $A; rm -f $A/app/*.apk; sync; echo __TRAS__; ls -l $A/app; umount $A; }" > "$W/apps.out" 2>&1
    cat "$W/apps.out" >> "$LOG"
    # tras la ÚLTIMA marca (la primera es el eco de la orden, seguido del ls -lR con los .apk)
    tras=$(awk '/__TRAS__/{b=""; n=1; next} {b=b $0 "\n"} END{if (n) printf "%s", b; else print "SIN_MARCA.apk"}' "$W/apps.out")
    echo "$tras" | grep -q '\.apk' && { log "no se pudieron quitar las apps: no instalo"; exit 3; }
    log "apps quitadas de /android/data/app"
    QUITA_APPS=0
    sleep 15
  fi
  for _ in 1 2 3 4 5 6; do
    ( cd "$R/references/pmca" && PYTHONPATH=. "$PY" -u pmca-console.py firmware -f "$DAT" ) >> "$LOG" 2>&1
    tail -3 "$LOG" | grep -qx Done && { log "INSTALADO"; exit 0; }
    tail -1 "$LOG" | grep -q "No devices found" || break
    sleep 5
  done
  log "intento $intento sin Done; saca y pon la batería para reintentar"
done
log "AGOTADOS"; exit 1
