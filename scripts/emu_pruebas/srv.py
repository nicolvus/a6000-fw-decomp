"""Servidor de la API del emulador con las órdenes extra `hmp`, `listo`, `guardar` y `log`.

**Restauración (`RESTAURA=fichero.mig`)**: el servidor no imprime «escuchando» hasta que la
migración `-incoming` ha terminado y la cámara está despierta (`restaura.espera`).  Antes se
anunciaba en cuanto QEMU abría el monitor —`VM status: paused (inmigrate)`, DDR a medio cargar— y
los clientes leían RAM que aún no estaba: es el `no hay cabecera BK4 en 0x82EC0000` intermitente del
humo (medido el 13-12-2026, `reports/humo-436-20261213.md` §2).  Así «escuchando» significa lo que
todos los guiones creían que significaba.
"""
import json
import os
import shlex
import sys
from pathlib import Path

R = Path('/home/nicolas/Documents/a6000/work/auditoria-427-codex')
sys.path[:0] = [str(Path(__file__).resolve().parent), str(R / 'scripts'), str(R / 'scripts/emu')]
import api
import camara as C
import completa as K
import restaura

orig = api.despacha


def despacha(ses, p, *, carpeta=None):
    if p.get('cmd') == 'hmp':
        return {'ok': True, 'salida': ses.hmp(p['orden'])}
    if p.get('cmd') == 'listo':
        dialogos = C.listo(ses, Path(carpeta), tope_s=int(p.get('tope', 240)))
        # `dialogos_incompletos`: `listo` se rindió por reloj de pared y la pantalla puede estar negra.
        # Sin decirlo, el llamante guardaba una base dormida (medido el 13-12-2026).
        return {'ok': True, 'dialogos': dialogos,
                'incompletos': bool(getattr(ses, 'dialogos_incompletos', False))}
    if p.get('cmd') == 'guardar':
        # Deja la cámara entera en MIG (migrate). La sesión queda en postmigrate: es la última orden útil.
        # Antes se guardaba sin mirar el estado: una base guardada con la cámara dormida o ya apagada
        # (`warm off`, `sub-micro power off`) restaura negro para siempre y pierde los puntos de su grupo
        # (medido el 13-12-2026: `build/emu434/humo-snap1-base/vm/qemu.log:3668`).  Se exige `running`
        # **y** que el `.mig` exista y pese: `migrate` sobre una máquina ya migrada deja el `Status:
        # completed` de la vez anterior y devolvía «completado» con un fichero de 0 B.
        status = restaura.estado_maquina(ses.hmp('info status'))
        if not restaura.corriendo(status):
            return {'ok': False, 'completado': False, 'status': status,
                    'motivo': f'la cámara no está ejecutando ({status}): no se guarda una base muerta'}
        mig = Path(p['mig'])
        r = {'ok': True, **K.snapshot_guardar(ses, mig)}
        r['existe'] = mig.is_file()
        if not (r.get('completado') and restaura.mig_ok(mig)):
            r['ok'] = False
            r['motivo'] = 'el .mig no quedó escrito: migrate no arrancó o el fichero se borró'
        return r
    if p.get('cmd') == 'log':
        t = ses.qemu_log(); return {'ok': True, 'n': len(t), 'cola': t[int(p.get('desde', 0)):][-int(p.get('max', 4000)):]}
    return orig(ses, p, carpeta=carpeta)


api.despacha = despacha
nand, sd, carpeta, sock = map(Path, sys.argv[1:5])
carpeta.mkdir(parents=True, exist_ok=True)
if not sd.exists():
    K.sd_crea(sd)
# EXTRA: argumentos sueltos para QEMU (palancas del modelo, `-trace enable=...`).  Se separa con
# shlex para poder pasar rutas y listas sin pelearse con el shell.
extra_args = tuple(shlex.split(os.environ.get('EXTRA', '')))
props = "sony-a6000,lens=ekit,thermal-codes=655,adc-idle=1.11=656"
props += os.environ.get('MODE_DIAL', '')
# RESTAURA=FICHERO.mig: arranca con -incoming desde un estado guardado con la orden `guardar` (~1 s en vez de ~16 s
# de arranque). Vale solo con la misma NAND/SD de ese instante y los mismos props, EXTRA y SENSOR.
if os.environ.get('RESTAURA'):
    extra_args += ('-incoming', f"exec:cat {os.environ['RESTAURA']}")
s = K.Sesion(nand, carpeta / 'vm', sd=sd, extra=('-M', props, *extra_args),
             sensor=Path(os.environ['SENSOR']) if os.environ.get('SENSOR') else None)
try:
    if os.environ.get('RESTAURA'):
        # Por condición, no por reloj: migración terminada, Backup en RAM y pantalla pintada, con
        # `system_wakeup` + medio disparo de latido (el ahorro del modelo no vuelve solo). `RESTAURA_TOPE`
        # da margen a un reinicio del vigilante (~90 s de escalera + userland).
        info = restaura.espera(restaura.SondaSesion(s, carpeta),
                              tope=float(os.environ.get('RESTAURA_TOPE', restaura.TOPE)))
        # La evidencia de la espera queda al lado de la sesión: el arnés la lee para su fila, en vez de
        # volver a esperar (cuando el servidor escucha, la restauración ya está hecha).
        (carpeta / 'restauracion.json').write_text(json.dumps(info, indent=1, ensure_ascii=False))
        print(f"api: restaurada en {info['segundos']} s (migracion {info['t_migracion']} s, "
              f"backup {info['t_backup']} s, pantalla {info['t_pantalla']} s, "
              f"vigilante {len(info['vigilante'])}): "
              f"{'lista' if info['ok'] else 'NO lista: ' + str(info['motivo'])}", flush=True)
    api.sirve(s, sock, carpeta=carpeta)
finally:
    s.para()
