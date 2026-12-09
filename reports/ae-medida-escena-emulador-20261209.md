# La medida de la AE en la máquina completa: de dónde sale la luz y qué deja hoy QEMU

9 de diciembre de 2026. Rama `cfw/422-integrado`. Máquina completa con el motor de la auditoría
(`~/.cache/a6000-emu/maq-ae`, recién compilado desde `~/.cache/a6000-emu/emu-fidelidad/a6000-qemu`,
parche `202-medida-ae-escena.patch`), NAND sellada de la 4.34 (`build/emu434/usb/escalera.nand`,
copiada) y `SENSOR=` con escenas sintéticas. Sin cámara física, sin flasheo, sin SWD.

## 0. Resumen

| Pregunta | Respuesta medida |
|---|---|
| ¿Se ejecuta la decisión de la AE (`0x437B061C`) en la vista en vivo? | **No**: 0 llamadas en ~65 s de vista en vivo (dos sesiones, gdb sobre los tres sitios de llamada `0x4383FF8E`, `0x437B2702`, `0x437B473E`). Confirma y amplía `reports/cfw-432-emulador-20261208.md` § Min.SS |
| ¿Qué deja hoy QEMU en el bloque que lee la cadena de medida? | **Nada**: el modelo solo escribía la rejilla con las **cuatro** unidades del OPD habilitadas, y la vista en vivo corre el pase con habilitadores **0b** (unidades 0, 1 y 3; la 2 —la del IDT— va apagada). Medido: 724 `cxd_opd_done` y **0** escrituras de rejilla. El buffer tiene el relleno que dejó el firmware (`0x8000` en `0x96581114`, ceros en `0x952DEF30`) |
| ¿Se puede modelar lo verificado y que se pueda apagar? | **Sí**: parche `202`, palanca `-global cxd90014-opd.medida=file:RUTA` (por defecto **vacía** = comportamiento de antes). Con la palanca, cada pase de detección deposita la rejilla 9×11 en `R(0x17D4)+0x1EC` con la luma de la escena |
| ¿La rejilla sale de la escena? | **Sí, exacto**: escena 190/240/130 (gris/franja clara/franja oscura) → `suma/cuenta` = 3040/3840/2080 = `luma × 16` en las 99 zonas útiles. Leído del invitado por `memoria` en `0x96580F28+0x1EC` |
| ¿Responde la AE? | **NO_VERIFICADO / bloqueado**: en el emulador la AE no corre en la vista en vivo, y en **A** la captura no termina (`S2REQ high` llega, no hay JPEG en ~4 min, el OSD queda en `30" F-- ... 6400`). La causa que se ve en el OSD es **`F--`: no hay apertura publicada**, así que la exposición no se puede resolver |
| Min.SS (Off / 1/125 / 1/1000 en A; ISO 25600; vuelta a AUTO) | **NO MEDIDO** por el bloqueo anterior. Lo que sí queda medido es que en A el emulador ya de partida no cierra la toma, con Min.SS `00` (`0x1070205` = `00` en el Backup: `c.py estado`) |

## 1. La cadena de medida, en bytes

Todo contra `analysis/rea-independent/input/av-cam.bin` (3.21, `b60c845c…`). El `av-cam` que corre
en la 4.34 del emulador es **idéntico en estos tres sitios** (comparado byte a byte con el extraído
de `analysis/gui/g22/base-380.tar` → `nflasha3` → FAT16: 12 427 236 B, 126 B distintos en total,
ninguno en `0x437B061C`, `0x4383FE10`, `0x43855C84`).

1. **Quién produce la medida.** El bloque de detección OPD (`PA 0xF3030000`) deposita **fotometría
   por zonas**: 9 filas × 11 columnas de entradas de 12 B en `ctx+0x1EC`, fila a `0x84` B,
   `u16 count` en `+0x00`, `u32 sum` en `+0x04`, `u32` en `+0x08`.
   - El destino lo publica el firmware en `+0x17D4` del bloque (`439739F0`); medido en marcha:
     `R(0x17D4) = 0x96580F28`.
2. **El formato exacto lo fija el consumidor**, `0x43855C84` (REA, `procedure_pseudo_code`):
   `local_40 = param_1 + fila*0x84 + 0x1EC` (filas 0..8), `local_40 += 6` (u16 → 12 B por columna),
   11 columnas, y por zona `FUN_4355faf0(sum@+0x1F0, count@+0x1EC)`: **división sin comprobar el
   divisor** (count = 0 ⇒ manejador de división por cero del invitado; el oops de la captura,
   `docs/reference/RE_CAPTURE_COMPLETION.md` §Gate 3).
   Salida: `param_3 + fila*0x84 + 0x4CC` (parámetros de develop).
3. **Quién consume.** `Stage_OPD` `0x4385B90C` → `0x43A7B9A6` → `0x43855C84`, con
   `ctx = rec+0x3658` (el contexto del KickFOPD).
4. **Primer valor de luminancia que sí llega a la AE.** La decisión `0x437B061C` no recibe una
   imagen: recibe un **presupuesto en unidades de Tv** (`Q8.8`, `0x100` = 1 EV, `0x1000` = 1 s).
   Su llamante, el control de exposición `0x4383FE10`, la llama así (REA, `0x4383FF8E`):
   `FUN_437b061c(1, uVar24 − FUN_4382fefc([AE+0x15E]), iVar7+8, iVar8, …)` con
   `uVar24 = [AE+0x164]` (o `[param_1+0x1664]`, copia de `[AE+0x154]`). `G104`
   (`docs/gui/g104-iso-409600-nativo.md` §3) documenta `[AE+0x164]` como el **Sv** (código ISO);
   lo que la decisión devuelve son `[iVar7+0x74]` (Tv), `+0x76`, `+0xec`, `+0xde`.
   ⇒ El eslabón que falta para "medir la escena" es **quién escribe la propuesta de Tv/Ev que la
   decisión recibe en `[r2+8+0x1a]`** (objeto de la AE, `.bss` `0x43ea5b4c` / `0x43eee770`).
   **NO_VERIFICADO**: candidatos por el camino de datos son los mapas del IDT/IDT_OPD
   (`histmap` `+0x40`, `summap` `+0x44`, `out_opd_cc` `+0x48`, `out_opd_ec` `+0x4c` del bloque MAP,
   `analysis/s120_idt_opd/idt_opd.md` §6.2), que el emulador no produce (IDT: *"no image data is
   moved"*). No se ha podido cerrar con bytes dentro del presupuesto de esta sesión.

## 2. Qué deja hoy QEMU en esos sitios

| Sitio | Hoy | Evidencia |
|---|---|---|
| Rejilla `ctx+0x1EC` (99 × 12 B) | **sin escribir** por el modelo; queda el relleno del invitado | `build/emu434/s3/vm/qemu.log`: 724 `cxd_opd_done ... units 0xb`, 0 `cxd_opd_medida`; `build/emu434/s2` lectura por `memoria`: `0x96581114` = `8000 8000 …`, `0x952DEF30` = ceros |
| Habilitadores del OPD (`+0x108/+0x148/+0x208/+0x308`) | vista en vivo: `0x100` y `0x300` = `0xff`, **`0x200` = 0** (unidad 2 = pase de sincronía del IDT) | `build/emu434/s2` (`memoria` sobre `0xF3030000`) |
| `R(0x17D4)` (destino) | `0x96580F28` con la cámara en la pantalla de disparo | idem |
| Decisión de la AE `0x437B061C` | **0 llamadas en vista en vivo**; en la toma de A la captura no termina | `/tmp`→`reports` … ver §4: `build/emu434/s3/osd-30s-6400.png` (OSD `30" F-- … 6400`), gdb 0 hits |
| MMIO `cxd90014-aif` / `-sa` | sin cambio: el `-sa` pinta el JPEG de `still-source`, el `-aif` escribe el cuadro de luma de `lv-source`; ninguno produce medida (D-06/D-08 siguen como estaban) | `hw/dma/cxd90014_aif.c` (`lv_inject`), `hw/misc/cxd90014_sa.c` |

## 3. El modelo (parche `202`)

`hw/misc/cxd90014_opd.c`, palanca **apagada por defecto**:

```
-global cxd90014-opd.medida=file:RUTA      # PGM/P6 de la misma escena que ve el sensor
-global cxd90014-opd.medida-escala=N       # luma 0..255 → unidad de píxel del OPD (def. 16)
-global cxd90014-opd.medida-cuenta=N       # píxeles por zona (def. 0x400; nunca 0)
```

- Con `medida` vacía, el código hace **exactamente** lo de antes (relleno plano 0x400 × 0x200, y solo
  con las cuatro unidades habilitadas).
- Con `medida` puesta, **cada** pase de detección deposita la rejilla derivada de la escena. Se
  escribe solo si la dirección de `+0x17D4` cae en DRAM y está alineada: sin esa guarda la máquina
  se colgaba a los 16 pases (`build/emu434/s4/vm/qemu.log`, §5).
- Lo que **no** se modela (y queda escrito en la cabecera del fichero y en la tabla de §6):
  la escala absoluta, la ventana de detección y el tercer `u32` de la zona.

Comprobación numérica (escena `clara.png`: fondo 190, franja 240, franja 130; `escala=16`):

```
R(0x17D4) = 0x96580f28                                   (build/emu434/s5)
fila 2 cuenta 1024 suma/cuenta [3152, 3840, 3840, 3408, 3040, 3040, …]
fila 6 cuenta 1024 suma/cuenta [3040, …, 2592, 2080, 2080, 2720]
```

`3040 = 190×16`, `3840 = 240×16`, `2080 = 130×16`: la rejilla es la luma de la escena, zona a zona.
**Aviso medido**: la **fila 0** de la rejilla en `ctx+0x1EC` está pisada por otro escritor del
invitado (`cuenta 128`, `suma/cuenta 65537`): lo que deposita el modelo en esa fila no sobrevive.
Entra en DIVERGENCIAS como D-43(b).

## 4. Por qué la AE no se puede medir todavía en A

1. En la vista en vivo la AE **no decide** (0 llamadas, §0). El OSD muestra `30"` y `ISO 6400`
   porque es el estado que dejó la última decisión, no una medida viva.
2. En **A** la toma no cierra: llega `S2REQ high` (`build/emu434/s3/vm/qemu.log:5095`) y en ~4 min
   no aparece JPEG (`c.py sd` sin `DSC*.JPG`). El OSD de la misma sesión
   (`build/emu434/s3/osd-30s-6400.png`, OCR) dice `… Av Ev G'éFF 30" F-- E+05 150 6400`: **`F--`**,
   es decir sin apertura publicada — el mismo límite que anotó `reports/shutter-f5-par-437b061c-20261204.md`
   §5 ("el emulador no ejecuta la AE, OSD F--").
3. La calibración con un ARW real **no se puede cerrar con los volcados que hay**: los 156 `.ARW` de
   `sony-a6000-electronic-shutter/analysis/camera-dumps/**` están todos en **Manual**
   (`exiv2 -pt … Exif.Photo.ExposureProgram = Manual`), así que su `Tv/ISO/F` es una decisión del
   operador, no de la AE. Lo que sí dan es el número de referencia
   `Ev100 = log2(F²/t) − log2(ISO/100)`: p. ej. `1_60_r0.ARW` = F3.5, 1/60, ISO 100 ⇒ **Ev100 9,51**;
   `1_30_r0.ARW` ⇒ **8,51**. La calibración de `medida-escala` queda pendiente de **un ARW tomado en
   A con ISO AUTO** (ver §7).

## 5. Cosas que se rompieron por el camino (y quedan escritas)

- `build/emu434/s4`: con la palanca puesta y **sin** la guarda de DRAM, la máquina se colgó a los 16
  pases de OPD (el `+0x17D4` del arranque temprano todavía no es una dirección de DRAM). Arreglado en
  el mismo parche; `build/emu434/s5` arranca, llega a la pantalla de disparo y acumula 1410 medidas.
- `build/emu434/s3`: el ahorro de energía inactivo (factor 8, caliente) duerme la cámara a los ~40 s
  sin teclas y **no** vuelve con `o` ni con `system_wakeup` (`sub-micro power off (factor 7 …)`);
  hay que mantenerla viva con medio disparo cada pocos segundos (`/tmp/ae1/vivo.py` en esta sesión).

## 6. NO_VERIFICADO (explícito)

| Dato | Por qué no se puede cerrar aquí | Cómo se cerraría |
|---|---|---|
| Escala absoluta `luma → píxel OPD` | no hay ARW con decisión de AE en el repo (los 156 son Manual) | un ARW en **A + ISO AUTO** con su escena, o el valor de `sum/count` en un volcado de la cámara |
| Ventana de detección (`count` por zona) | no medida; hoy `0x400` fijo, solo importa el cociente | ídem, o leer la geometría que el firmware programa en el OPD |
| Tercer `u32` de la zona | significado desconocido; se escribe igual que `sum` | REA sobre los consumidores de `param_3+0x4CC+8` |
| Que la AE **lea** esta rejilla | la AE no corre en vista en vivo y A no cierra la toma | cerrar `F--` (apertura) y volver a mirar el OSD/EXIF con la palanca puesta y quitada |
| Fila 0 de la rejilla | la pisa otro escritor del invitado | identificar el escritor con watchpoint sobre `ctx+0x1EC` |

## 7. Para seguir (lo que hace falta)

1. **Cerrar `F--`**: es el bloqueo de todo lo demás. O el objetivo emulado publica apertura en A
   (el `ekit` la contesta en las tramas 0x1D, pero av-cam no la da por buena), o la AE nunca podrá
   resolver la exposición en A. Sin eso, "Min.SS con luz real" no se puede medir en el emulador.
2. Con `F--` cerrado: dos corridas con la palanca puesta (escena clara y tenue) y el mismo par
   `Min.SS` (Off / 1/125 / 1/1000), leyendo EXIF de la SD.
3. Un ARW real en **A, ISO AUTO**, con la escena fotografiada, para calibrar `medida-escala`:
   ajustar la escala hasta que la exposición elegida caiga dentro de ±1/3 EV del `Ev100` del EXIF.

## 8. Reproducción

```bash
cd /home/nicolas/Documents/a6000/work/camara-integrado
sh scripts/emu_pruebas/prepara_maq.sh
# motor con el parche 202 (ya compilado en ~/.cache/a6000-emu/emu-fidelidad/a6000-qemu)
A6000_COMPLETO=$HOME/.cache/a6000-emu/maq-ae SENSOR=/tmp/ae1/escenas/clara.png \
MODE_DIAL=,mode-dial=5 \
EXTRA='-global cxd90014-opd.medida=file:'$PWD'/build/emu434/s5/vm/sensor.pgm -global cxd90014-opd.medida-escala=16 -trace enable=cxd_opd_medida' \
  sh scripts/emu_pruebas/reinicia.sh s5
# la rejilla que ve el invitado
.venv/bin/python /tmp/ae1/leerejilla.py       # R(0x17D4)+0x1EC, 9 filas de 11 entradas
```

Evidencia en disco: `build/emu434/s3/{vm/qemu.log,osd-30s-6400.png}`, `build/emu434/s4/vm/qemu.log`
(el cuelgue), `build/emu434/s5/{vm/qemu.log,pantalla-*.png}`.

## 9. Validación corrida al cierre

| Qué | Resultado |
|---|---|
| `pytest tests/gui/test_min_ss_patch.py tests/gui/test_ae_pair_437b061c.py -q` | 19 pasan, 1 saltado (el del paquete, no construido) |
| `pytest tests/emu/test_copia_calida_escritor.py tests/emu/test_devinfo_camara.py -q` (auditoría) | 12 pasan: la lista `orden.txt` y el parche nuevo cuadran |
| `patch -p1 -N --dry-run` del parche `202` sobre el árbol con las 201 anteriores | "Reversed (or previously applied)" en los 6 + 1 hunks: el diff es exactamente el del árbol |
| `ruff check scripts/emu_pruebas/srv.py` | 4 avisos **previos** (I001 del bloque de imports); con y sin este cambio, los mismos 4 |
| QEMU al terminar | 0 procesos `qemu-a6000*`; 4,6 GB disponibles (E4 y E3 pueden usarlo) |
