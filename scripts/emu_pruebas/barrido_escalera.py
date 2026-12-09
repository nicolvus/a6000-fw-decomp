"""barrido_escalera.py DAT CARPETA --evento REGEX [--ocurrencia N] [--arranques N] [--espera S]

Corta la batería **en un peldaño concreto de la escalera BIS**, no a un tiempo fijo desde `Done`:
instala el `.dat` por el cable USB virtual como la cámara, deja correr la escalera y, en la N-ésima
aparición de `--evento` en el log de QEMU, apaga QEMU (batería fuera, DDR perdida). Después enciende
en frío `--arranques` veces apagando con el interruptor entre medias y anota, en cada arranque, qué
hace Loader3 (`LD3: Load Image …`, vector de reanudación) y si el invitado sella.

El peldaño se lee de la cabecera que Loader3 imprime en el log (misma tabla que
`scripts/cam/reinicia_escalera.py`: firma de `nflasha5` sector 0 + vector `+0x0C`); con `--vuelca` se
saca además el `nflasha5` de la NAND por el invitado (`vuelca_wbi.sh`) para confirmarlo en bytes.

Uso típico (los cuatro cortes del barrido, uno por corrida — cada corrida es una instalación real):

  barrido_escalera.py …/firmware_packed.dat build/emu434/b1 --evento 'stage 2 — package wbi_memclr'
  barrido_escalera.py …/firmware_packed.dat build/emu434/b2 --evento 'power-on after OFF_BY_BIS' --ocurrencia 1
  barrido_escalera.py …/firmware_packed.dat build/emu434/b3 --evento 'power-on after OFF_BY_BIS' --ocurrencia 2
  barrido_escalera.py …/firmware_packed.dat build/emu434/b4 --evento 'LD3: Load Image WBI0'

Una sola QEMU a la vez: el script no arranca otra hasta que la anterior ha muerto (`Sesion.para`).
"""
import json
import re
import shutil
import sys
import time
from pathlib import Path

R = Path('/home/nicolas/Documents/a6000/work/auditoria-427-codex')
sys.path[:0] = [str(R / 'scripts'), str(R / 'scripts/emu')]
import completa as K

# Firma de `nflasha5` sector 0 → peldaño (tabla de scripts/cam/reinicia_escalera.py, ESTADOS)
PELDANOS = {
    (b'invl', 0x800523A4): 'invl (escalera sin empezar)',
    (b'prof', 0x800523A4): 'prof (paso 0; la RAM retenida se perdió)',
    (b'prof', 0x800523AC): 'prof (perfil hecho; la RAM retenida se perdió)',
    (b'WBI0', 0x800523B4): 'WBI0 (imagen sin sellar)',
    (b'WBI1', 0x800523BC): 'WBI1 (sellada)',
}

LD3 = re.compile(r'LD3: Load Image (\S+) MODE#(\d+) \(RMEM (kept|lost)\): .*resume vector (0x[0-9a-f]+)')


def eventos(log: str) -> list[str]:
    return [ln.split('info: ')[-1] for ln in log.splitlines()
            if 'LD3:' in ln or 'OFF_BY_BIS' in ln or 'power-on' in ln or 'parked' in ln]


def peldano(log: str) -> dict:
    """Último peldaño que Loader3 cargó, con la tabla de `reinicia_escalera.py`.

    Ojo con el vector: con la RAM retenida Loader3 imprime el vector de la **cabecera** (`+0x0C`), que
    es el que identifica el peldaño; con `RMEM lost` y una `prof` imprime el destino del aparcado del
    modelo (`0x80026800`), no el de la cabecera, así que ahí se nombra el peldaño por la firma.
    """
    ult = None
    for m in LD3.finditer(log):
        firma = m.group(1).encode()[:4]
        vector = int(m.group(4), 16)
        rmem = m.group(3)
        if (firma, vector) in PELDANOS:
            nombre = PELDANOS[(firma, vector)]
        elif firma == b'prof' and rmem == 'lost':
            nombre = 'prof (RAM perdida; el modelo aparca en 0x80026800)'
        else:
            nombre = f'desconocido {firma!r} {vector:#x}'
        ult = {'firma': firma.decode('latin1'), 'vector': hex(vector), 'modo': int(m.group(2)),
               'rmem': rmem, 'peldano': nombre}
    return ult or {'firma': None, 'peldano': 'invl (sin LD3: arranque en frío sin imagen)'}


def arranca_y_apaga(nand: Path, carpeta: Path, espera: float) -> dict:
    """Un encendido en frío: espera a que selle o a que venza `espera`, apaga con el interruptor."""
    s = K.Sesion(nand, carpeta)
    fila = {}
    try:
        t0 = time.time()
        lineas: list[str] = []
        while time.time() - t0 < espera and s.vivo():
            klog = s.klog()
            lineas = klog
            if any(K.SELLADO.decode() in ln for ln in klog):
                fila['sellada'] = True
                time.sleep(20)          # que termine pm_finish
                break
            time.sleep(15)
        fila.setdefault('sellada', any(K.SELLADO.decode() in ln for ln in lineas))
        fila['segundos'] = round(time.time() - t0, 1)
        fila['pantalla'] = str(s.captura(carpeta / 'pantalla.png'))
        fila['klog'] = len(lineas)
        fila['ultima_klog'] = lineas[-1][:160] if lineas else ''
    finally:
        fila['eventos'] = eventos(s.qemu_log())
        fila['peldano'] = peldano(s.qemu_log())
        # el interruptor: en el estado «prof con RMEM#0» el invitado está aparcado y no atiende
        fila['apaga'] = s.apaga(intentos=1)
        time.sleep(5)
        fila['tras_apagar'] = [ln for ln in eventos(s.qemu_log()) if 'off' in ln.lower()][-3:]
        s.para()
    return fila


def main() -> int:
    args = sys.argv[1:]
    dat, carpeta = Path(args[0]), Path(args[1])
    opc = {'--evento': None, '--ocurrencia': '1', '--arranques': '3', '--espera': '240', '--vuelca': None}
    i = 2
    while i < len(args):
        if args[i] in opc and i + 1 < len(args):
            opc[args[i]] = args[i + 1]
            i += 2
        else:
            raise SystemExit(f'argumento desconocido: {args[i]}')
    if not opc['--evento']:
        raise SystemExit('falta --evento REGEX (el peldaño donde se corta)')
    ocurrencia, arranques, espera = int(opc['--ocurrencia']), int(opc['--arranques']), float(opc['--espera'])

    carpeta.mkdir(parents=True, exist_ok=True)
    n = K.nand(None, carpeta / 'camara.nand', modo_actualizador=True)
    puerto = K.puerto_libre()
    res = {'evento': opc['--evento'], 'ocurrencia': ocurrencia, 'arranques': []}
    s = K.Sesion(n, carpeta / 'vm0', ('-M', f'sony-a6000,usb-socket=127.0.0.1:{puerto}'))
    try:
        time.sleep(60)
        res['instalado'] = K.instala_usb_reintentos(s, dat, puerto, carpeta)
        res['t_done'] = time.time()
        # espera la N-ésima aparición del evento: ahí se corta la batería
        desde, vistas = 0, 0
        fin = time.time() + 1800
        while time.time() < fin:
            log = s.qemu_log()
            vistas = len(re.findall(opc['--evento'], log[desde:]))
            if vistas >= ocurrencia:
                break
            if not s.vivo():
                break
            time.sleep(1)
        res['evento_visto'] = vistas >= ocurrencia
        res['s_evento_tras_done'] = round(time.time() - res['t_done'], 1)
        res['antes_del_corte'] = eventos(s.qemu_log())[-6:]
        res['peldano_al_cortar'] = peldano(s.qemu_log())
    finally:
        s.para()                     # batería fuera
    # copia de la NAND tal como quedó en el corte (para el volcado en bytes y para repetir)
    corte = carpeta / 'corte.nand'
    if not corte.exists():
        shutil.copyfile(n, corte)
    if opc['--vuelca']:
        res['nflasha5'] = str(K.vuelca(corte, Path(opc['--vuelca'])))
        cab = Path(res['nflasha5']).read_bytes()[:16]
        res['sector0'] = cab.hex(' ')
        res['sector0_peldano'] = PELDANOS.get((cab[:4], int.from_bytes(cab[12:16], 'little')),
                                              f'desconocido {cab[:4]!r} {int.from_bytes(cab[12:16], "little"):#x}')
    for k in range(1, arranques + 1):
        fila = arranca_y_apaga(corte, carpeta / f'vm{k}', espera)
        fila['n'] = k
        res['arranques'].append(fila)
        (carpeta / 'barrido.json').write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print(json.dumps(res, indent=1, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
