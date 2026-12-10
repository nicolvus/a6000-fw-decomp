"""corte_escalera.py DAT CARPETA --cortes 20,45 --arranques 3 [--espera 240]

La secuencia de E1 en la cámara —instalar, **sacar la batería** mientras la escalera BIS va por un
peldaño y volver a encender— con **una sola instalación por USB** (cada corrida son ~30 min de cable).

`corte_bateria.py` corta una vez y repite el encendido; aquí el corte se mide igual (segundos desde el
`Done` del cable) pero la NAND del corte se copia **con los vCPU parados** (`stop` → `cp` → `cont`), que
deja en el fichero el mismo estado que la batería fuera; y como la máquina puede seguir, se pueden sacar
**varios cortes de la misma instalación**: el segundo punto cae más adelante en la misma escalera en vez
de costar otros 30 min de cable. La pausa de la copia se descuenta del reloj, así que «45 s» son 45 s de
cámara en marcha.

Por cada corte, en `CARPETA`:

* `corteNN-corte.nand` — la NAND tal como quedó al cortar (se conserva intacta).
* `corteNN-estado.json` — el sector 0 de `nflasha5` por el invitado (`lee_estado_nand.py`).
* `corteNN-vmK/` y `corteNN-arranques.json` — `--arranques` encendidos en frío, apagando con el
  interruptor entre medias sobre la NAND que deja el anterior (lo que hace la cámara).
* `corteNN-tras-arranques.nand` + `corteNN-estado-final.json` — cómo quedó después.

Y en la raíz de `CARPETA`, `cronologia.json` (cada marca de Loader3 con su instante **desde el `Done`**,
que es lo que dice en qué peldaño cayó cada corte) y `corte.json` con todo junto.

Un corte a `C` segundos que caiga *antes* de que la escalera escriba el primer peldaño deja la NAND en
`invl` y el encendido en frío hace la escalera entera; uno que caiga con `prof` en la NAND reproduce el
bucle de la 4.34 (`LD3: prof image with RMEM#0: … CPUs parked`). Eso lo dice `arranques.json`, no el
guion.
"""
import hashlib
import json
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
R = Path('/home/nicolas/Documents/a6000/work/auditoria-427-codex')
sys.path[:0] = [str(AQUI), str(R / 'scripts'), str(R / 'scripts/emu')]
import barrido_escalera as BV  # `eventos()` y `peldano()`: la misma tabla de peldaños
import completa as K

MARCAS = ('LD3:', 'OFF_BY_BIS', 'power-on', 'parked', 'SSBI Create Completed', 'stage 1', 'stage 2')
APARCADO = 'CPUs parked'


class Cronologia(threading.Thread):
    """Cada marca del log de QEMU con su instante, para saber en qué peldaño cayó cada corte.

    Se cuenta por líneas ya leídas y no por contenido: `power-on` y las `pmic: status` se repiten
    idénticas y con un `set` se perderían las repeticiones.
    """

    def __init__(self, sesion: 'K.Sesion', t0: float) -> None:
        super().__init__(daemon=True)
        self.s, self.t0, self.lineas, self.fin, self.leidas = sesion, t0, [], False, 0

    def run(self) -> None:
        while not self.fin:
            try:
                todas = self.s.qemu_log().splitlines()
            except OSError:
                todas = []
            for ln in todas[self.leidas:]:
                if any(m in ln for m in MARCAS):
                    self.lineas.append({'t': round(time.time() - self.t0, 1),
                                        'linea': ln.split('info: ')[-1][:170]})
            self.leidas = len(todas)
            time.sleep(1)


def arranca_y_apaga(nand: Path, carpeta: Path, espera: float) -> dict:
    """Un encendido en frío: espera a que selle o a que se aparque, apaga con el interruptor.

    El aparcado se corta antes del tope: `LD3: prof image with RMEM#0 … CPUs parked` es el estado en el
    que el invitado no tiene a quién devolverle la vida, así que esperar los 240 s solo gasta reloj.
    """
    s = K.Sesion(nand, carpeta)
    fila: dict = {}
    t0, lineas = time.time(), []
    try:
        while time.time() - t0 < espera and s.vivo():
            lineas = s.klog()
            if APARCADO in s.qemu_log():
                fila['aparcado'] = True
                time.sleep(30)          # margen: un aparcado no tiene quien lo despierte
                lineas = s.klog()
                break
            if any(K.SELLADO.decode() in ln for ln in lineas):
                fila['sellada'] = True
                time.sleep(20)          # que termine pm_finish
                lineas = s.klog()
                break
            time.sleep(10)
        fila.setdefault('sellada', any(K.SELLADO.decode() in ln for ln in lineas))
        fila.setdefault('aparcado', False)
        fila['segundos'] = round(time.time() - t0, 1)
        fila['pantalla'] = str(s.captura(carpeta / 'pantalla.png'))
        fila['klog'] = len(lineas)
        fila['ultima_klog'] = lineas[-1][:160] if lineas else ''
    finally:
        fila['eventos'] = BV.eventos(s.qemu_log())
        fila['peldano'] = BV.peldano(s.qemu_log())
        fila['apaga'] = s.apaga(intentos=1)
        time.sleep(5)
        fila['tras_apagar'] = [ln for ln in BV.eventos(s.qemu_log()) if 'off' in ln.lower()][-3:]
        s.para()
    return fila


def estado_nand(nand: Path, carpeta: Path, etiqueta: str) -> dict:
    """`lee_estado_nand.py` sobre una copia: el sector 0 de `nflasha5` sin tocar la NAND que se mide."""
    copia = carpeta / f'{etiqueta}-medida.nand'
    shutil.copyfile(nand, copia)
    salida = carpeta / f'{etiqueta}-nflasha5.bin'
    r = subprocess.run([sys.executable, str(AQUI / 'lee_estado_nand.py'), str(copia),
                        '--nflasha5', str(salida)], capture_output=True, text=True, check=False)
    texto = r.stdout or r.stderr
    (carpeta / f'{etiqueta}-estado.log').write_text(texto)
    try:
        estado = json.loads(texto)
    except json.JSONDecodeError:
        estado = {'error': 'lee_estado_nand no devolvió JSON', 'salida': texto[-800:]}
    copia.unlink(missing_ok=True)          # 539 MB por copia y ya está el volcado de nflasha5
    return estado


def main() -> int:
    args = sys.argv[1:]
    if len(args) < 2:
        raise SystemExit(__doc__)
    dat, carpeta = Path(args[0]), Path(args[1])
    opc = {'--cortes': '20,45', '--arranques': '3', '--espera': '240'}
    i = 2
    while i < len(args):
        if args[i] in opc and i + 1 < len(args):
            opc[args[i]] = args[i + 1]
            i += 2
        else:
            raise SystemExit(f'argumento desconocido: {args[i]}')
    cortes = [float(x) for x in opc['--cortes'].split(',')]
    arranques, espera = int(opc['--arranques']), float(opc['--espera'])

    carpeta.mkdir(parents=True, exist_ok=True)
    res: dict = {'dat': str(dat), 'dat_sha256': hashlib.sha256(dat.read_bytes()).hexdigest(),
                 'cortes_s': cortes, 'arranques': arranques, 'cortes': []}
    t_ini = time.time()
    n = K.nand(None, carpeta / 'camara.nand', modo_actualizador=True)
    puerto = K.puerto_libre()
    s = K.Sesion(n, carpeta / 'vm0', ('-M', f'sony-a6000,usb-socket=127.0.0.1:{puerto}'))
    crono = Cronologia(s, t_ini)
    crono.start()
    try:
        time.sleep(60)
        res['instalado'] = K.instala_usb_reintentos(s, dat, puerto, carpeta)
        t_done, desfase = time.time(), 0.0
        res['t_done_desde_inicio_s'] = round(t_done - t_ini, 1)
        res['instalacion_s'] = round(t_done - t_ini - 60, 1)
        for c in cortes:
            while time.time() - t_done < c + desfase:
                time.sleep(1)
            pantalla = s.captura(carpeta / f'corte{int(c)}-al-cortar.png')
            t0 = time.time()
            s.hmp('stop')                     # los vCPU parados: la NAND no se mueve mientras se copia
            copia = carpeta / f'corte{int(c)}.nand'
            shutil.copyfile(n, copia)
            pausa = time.time() - t0
            desfase += pausa
            s.hmp('cont')
            fila = {'corte_s': c, 'nand': str(copia), 'pausa_copia_s': round(pausa, 1),
                    'desfase_s': round(desfase, 1), 'pantalla_al_cortar': str(pantalla),
                    't_desde_done_s': round(time.time() - pausa - t_done, 1)}
            res['cortes'].append(fila)
            print(f'corte {c:g} s: {copia} (copia {pausa:.1f} s)', flush=True)
        res['antes_de_apagar'] = BV.eventos(s.qemu_log())[-6:]
    finally:
        s.para()                              # batería fuera
        crono.fin = True
        time.sleep(2)
    t_done_rel = res['t_done_desde_inicio_s']
    cronologia = [{'t_desde_done': round(f['t'] - t_done_rel, 1), **f} for f in crono.lineas]
    (carpeta / 'cronologia.json').write_text(json.dumps(cronologia, indent=1, ensure_ascii=False))
    res['cronologia_tras_done'] = [f for f in cronologia if f['t_desde_done'] >= -2]

    for fila in res['cortes']:
        c = int(fila['corte_s'])
        cortada = carpeta / f'corte{c}-corte.nand'
        shutil.copyfile(Path(fila['nand']), cortada)
        fila['estado_al_cortar'] = estado_nand(cortada, carpeta, f'corte{c}')
        fila['sector0_al_cortar'] = fila['estado_al_cortar'].get('nflasha5', {})
        viva = carpeta / f'corte{c}-arranques.nand'
        shutil.copyfile(cortada, viva)
        fila['arranques'] = []
        for k in range(1, arranques + 1):
            b = arranca_y_apaga(viva, carpeta / f'corte{c}-vm{k}', espera)
            b['n'] = k
            fila['arranques'].append(b)
            (carpeta / 'corte.json').write_text(json.dumps(res, indent=1, ensure_ascii=False))
            print(f'corte {c} s, arranque {k}: sellada={b["sellada"]} '
                  f'aparcado={b["aparcado"]} peldano={b["peldano"]["peldano"]}', flush=True)
        shutil.copyfile(viva, carpeta / f'corte{c}-tras-arranques.nand')
        fila['estado_tras_arranques'] = estado_nand(viva, carpeta, f'corte{c}-final')
        fila['sector0_tras_arranques'] = fila['estado_tras_arranques'].get('nflasha5', {})
        (carpeta / 'corte.json').write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print(json.dumps({k: v for k, v in res.items() if k != 'cronologia_tras_done'},
                     indent=1, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
