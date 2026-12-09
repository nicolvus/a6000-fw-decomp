"""corte_bateria.py DAT CARPETA CORTE_S ARRANQUES → la secuencia del usuario en la cámara:
instala por USB, a CORTE_S s del `Done` saca la batería (QEMU fuera, NAND tal cual) y enciende en frío ARRANQUES veces,
apagando con el interruptor entre uno y otro. Anota qué hace Loader3 en cada encendido."""
import json, sys, time
from pathlib import Path
R = Path('/home/nicolas/Documents/a6000/work/auditoria-427-codex')
sys.path[:0] = [str(R / 'scripts'), str(R / 'scripts/emu')]
import completa as K

dat, carpeta, corte, arranques = Path(sys.argv[1]), Path(sys.argv[2]), float(sys.argv[3]), int(sys.argv[4])
carpeta.mkdir(parents=True, exist_ok=True)
n = K.nand(None, carpeta / 'camara.nand', modo_actualizador=True)
puerto = K.puerto_libre()
s = K.Sesion(n, carpeta / 'vm0', ('-M', f'sony-a6000,usb-socket=127.0.0.1:{puerto}'))
res = {'corte_s': corte, 'arranques': []}
try:
    time.sleep(60)
    res['instalado'] = K.instala_usb_reintentos(s, dat, puerto, carpeta)
    time.sleep(corte)
    res['antes_del_corte'] = [l.split('info: ')[-1] for l in s.qemu_log().splitlines() if 'LD3' in l or 'OFF_BY_BIS' in l or 'power-on' in l]
finally:
    s.para()                     # batería fuera
for i in range(1, arranques + 1):
    s = K.Sesion(n, carpeta / f'vm{i}')
    try:
        time.sleep(240)
        log = s.qemu_log().splitlines()
        a = {'ld3': [l.split('info: ')[-1] for l in log if 'LD3' in l or 'OFF_BY_BIS' in l or 'power-on' in l],
             'sellada': any(K.SELLADO.decode() in l for l in s.klog())}
        png = s.captura(carpeta / f'arranque-{i}.png'); a['pantalla'] = str(png)
        a['apaga'] = s.apaga()
        time.sleep(30)
        a['tras_apagar'] = [l.split('info: ')[-1] for l in s.qemu_log().splitlines()[len(log):] if 'off' in l.lower()][-4:]
        res['arranques'].append(a)
    finally:
        s.para()                 # batería fuera de nuevo: el siguiente encendido es en frío
    (carpeta / 'corte.json').write_text(json.dumps(res, indent=1, ensure_ascii=False))
print(json.dumps(res, indent=1, ensure_ascii=False))
