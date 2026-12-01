# TEMA 20 — Verificación y regresión: arnés cámara ↔ emulador

30-11-2026. **Estado: PARCIAL.** Programa EMU-WBI-100 (`reports/emu-wbi-100/BRIEF.md`), criterio de éxito 3.
**MEDIDO** = ejecutado hoy en este PC sobre capturas ya volcadas o en el emulador; **VERIFICADO EN BYTES** = fichero,
offset o hash citado; **INFERENCIA** = se deduce del código, con su ruta; **HIPÓTESIS** = pendiente de medir.
No se ha tocado la cámara (ni SWD, ni R48, ni USB, ni flasheo).

## 1. Qué se entrega

1. **Un comando único** con veredicto y código de salida, para el criterio 3 del tablero:

   ```sh
   .venv/bin/python scripts/wbi/audita_wbi.py --veredicto \
       --emulador ~/.cache/a6000-emu/ag20/verificacion-t20/emu \
       --json /tmp/veredicto.json          # 0 = 0 diferencias no explicadas; 1 = quedan; 2 = error
   ```

   El registro de diferencias ya explicadas vive en `ESPERADAS` (`scripts/wbi/audita_wbi.py`) y se amplía sin tocar
   código con `--esperadas FICHERO.json` (lista de `{version, comprobacion, patron, motivo, tema}`), que es la vía para
   que los temas 8/9/11/13 aporten su clasificación.
2. **`audita_wbi.py` extendido** (es del tema 20): compara en una sola pasada boottime, klog, firma de RAM, `.data`/
   `.bss` de módulos y contexto de CPU de dos instantáneas, y comprueba que los parches de máquina aplican en orden.
3. **Contraparte del emulador** con un comando:

   ```sh
   .venv/bin/python scripts/wbi/audita_wbi.py --captura-emulador NAND --json CARPETA --segundos 150
   ```
   Deja `bt.bin` (PA 0x834C0000), `kl.bin` (PA 0x834E0000) y `dmesg.txt` de la DDR del emulador. La WBI del emulador se
   saca con `completa.py vuelca NAND salida.bin`. Para que `--veredicto` la vea: `CARPETA` como `<emulador>/<versión>/`.
4. **`tests/test_emu_wbi_20_verificacion.py`**, 12 pruebas en verde (analizadores, registro, matriz, veredicto con
   auditoría simulada y comprobación acumulada de parches).

## 2. Comprobaciones que añade `audita_wbi`

| comprobación | qué compara | fuente |
|---|---|---|
| `estático` | la existente: cabecera, fábrica, kernel, `.text` de módulos, páginas de solo lectura, contexto de CPU (`fallos_cpu`) | sin cambios |
| `boottime (cámara)` | perfil del registro de arranque contra **lo medido en la cámara** para esa versión (`CAPTURAS[v]["esperado"]`) | 0x834C0000 |
| `boottime (emulador)` | el mismo perfil, del arranque del emulador | 0x834C0000 |
| `klog` | multiconjunto de mensajes sin nivel ni marca de tiempo, cámara ↔ emulador | 0x834E0000 |
| `RAM` | sha1 de cada página de 4 KiB presente; diferencias agrupadas por MiB | volcado / `--volcado` |
| `módulos (.data/.bss)` | sha256 de `[core_text_size, core_size)` de cada `struct module` | zona de módulos |
| `contexto de CPU` | los 13 registros de `sleep_save_sp` cámara ↔ emulador | `sleep_save_sp` |
| `respaldo LIRO` | `ft_backup`/`cp_backup` que LIRO restaura en caliente | punteros de `liro.ko` |

Los registros son **VERIFICADO EN BYTES** en la cámara: `analysis/camera-dumps/20261130-420-instalacion/lectura/0001-211628/`
`bt.openocd` y `kl.openocd` dicen `LEIDO 0x20000 bytes de 0x834C0000` y `… de 0x834E0000`; la línea de comandos del
kernel del propio registro dice `klog: initialize logging buffer: 0x00020000@0x834e0000`.

## 3. Matriz capturas × comprobaciones (resultado de hoy)

Cada fila se ha ejecutado por separado (`--versiones V`) porque el host está a ~1,5–2,5 GB de RAM con 20 agentes y un
`--veredicto` de las cinco versiones seguidas se quedó sin memoria dos veces (el proceso muere antes de escribir el
JSON). Los valores son de esos JSON, no estimaciones.

| versión | paquete | captura de cámara | estático | boottime (cámara) | klog (cámara) | boottime (emulador) | klog | RAM | módulos (.data/.bss) | contexto de CPU | LIRO |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 4.11 | `candidato-bis-411/package-4.11` | `20261128-411-wbi1` + `20261128-reanudacion-normal` | OK (0 fallos) | OK | OK (126) | **INCONCLUSO** | INCONCLUSO | ESPERADA (14 287 pág.) | ESPERADA (36) | ESPERADA (ACTLR=0) | DIF |
| 4.13 | `candidato-bis-413/package-4.13` | `20261129-413-escalera` (`bt-2.txt`, `kl-2.bin`) | SIN-WBI1 (el paquete inicia BIS) | OK | OK (207) | sin contraparte | — | — | — | — | — |
| 4.16 | `cfw-416-sellada-pc-DEFECTUOSA-actlr0/package-4.16` | `20261130-416-instalacion/estado-3` | ESPERADA (ACTLR=0) | OK | SIN-DATOS (se cuelga) | sin contraparte | — | — | — | — | — |
| 4.19 | `cfw-419-sellada-pc-a5/package-4.19` | `20261130-419-reflash/lectura/0001-203730` | OK (0 fallos) | OK | OK (218) | sin contraparte | — | — | — | — | — |
| 4.20 | `cfw-420-sellada-pc-a5/package-4.20` | `20261130-420-instalacion/lectura/0001-211628` | OK (0 fallos) | OK | OK (218) | **DIF (el fallo no se reproduce)** | DIF | — | — | — | — |

**Lo medido, en una línea por hallazgo:**

- **La cadena de CAM-418 está en la captura de la cámara y solo ahí** (MEDIDO): 4.19 y 4.20 traen completos
  `IM_RES_CMP -> ACT_ALL`, `add_off_factor: 0x13`, `go inact_app(active) by check: 0x1`, `add_off_factor: 0x1d`,
  `setting SUS_ERROR` (4.20: `bt.txt` líneas 214, 229, 234, 330, 332 y otra vez 1228–1348 en el segundo arranque).
  4.11 no: su apagado es `add_off_factor: 0x7` + `go inact_app(active) by off: 0x7` (`boottime.txt` 481/483).
  4.13 tampoco, y su `Kernel Jump` es `MODE#12` (escalera BIS). El arnés compara eso solo, sin duplicar el análisis
  del tema 8: la casilla dice OK o dice cuántos pasos faltan.
- **El emulador con la WBI 4.20 sellada en el PC no reproduce el fallo** (MEDIDO hoy): arranca con el 4.20 instalado
  (`completa.py nand`, 537 MB, `LD3: Load Image WBI1 MODE#11 (RMEM lost): 1007 sections`), llega a `Restarting tasks`
  y `done.` a los ~10 s de reloj del invitado y **no escribe ni un `EV OFF`**: sus 128 KiB de 0x834C0000 contienen una
  sola línea (`2:   29 E  EV PIN_NOTIFY`). El `klog` sí está (109 líneas hasta que el anillo da la vuelta).
  Estado: `boottime (emulador)` **DIF** y `klog` **DIF** → el comando sale 1. Es la verdad de hoy, no un fallo del arnés.
- **La WBI 4.11 genuina de la cámara no se ha podido cerrar en el emulador** (MEDIDO, INCONCLUSO): con la WBI de
  `20261128-411-wbi1` escrita en `nflasha5` (offset 0x03B40000, tamaño 0x3C00000, tabla `partinf.conf`) el emulador la
  carga (`LD3: Load Image WBI1 MODE#11 … 970 sections, resume vector 0x800523bc`, idéntico a la auditoría de la cámara)
  pero **el WDT vence a los 35 475 ms** (`cxd4115-wdt: watchdog expired … CPU0 pc 0x4028a248, resetting system`) y el
  proceso muere. Con 1,8–2,5 GB libres y otro QEMU de otro agente en marcha, un vencimiento de 500 ms puede ser
  inanición del host (mismo mecanismo descrito en ARNES-HOT); **no se ha repetido con memoria holgada**. Cierre:
  repetir el 4.11 con ≥2500 MB libres y un solo QEMU:
  `completa.py nand - X.nand` no vale — hay que escribir la WBI en `nflasha5` y `provision.sh`; el comando de captura es
  el de §1.3.
- **La contraparte 4.11 disponible en el árbol no sirve para juzgar el 4.11**: `arnes/rtc411/nflasha5.bin` (sellado en
  el PC el 29-11) guarda **ACTLR=0** y `PRRR=0xff0a81a8`, es decir el defecto del 4.16 (informe escalera-emulada §5b).
  El arnés lo caza solo: casilla `estático (emulador)` … aquí `contexto de CPU` DIF con `ACTLR: emulador 0x0 ≠ cámara
  0x6041`. Es un acierto de la herramienta, no una diferencia del 4.11. Con ese par, RAM da 14 287 páginas distintas
  de 34 749 comunes y los 36 módulos con `.data/.bss` distinto (mismo tamaño, contenido distinto), todo ello esperado
  por el sellado defectuoso; por eso **no se registra nada como explicado para 4.11** salvo las clases de §4.
- **Parches de máquina: la comprobación es acumulada y en orden** (MEDIDO): se extrae `git archive HEAD:a6000-qemu`
  (HEAD = **28455f9**, VERIFICADO con `git -C references/external/a6k-emulator rev-parse --short HEAD`) y se aplican con
  `patch -p1 -N` en orden alfabético, como `montar.sh`. Comprobar cada parche por separado contra el árbol limpio da
  falsos negativos: van apilados. Hoy aplican `01-loader3-escalera-wbi.patch`, `11-submicro-vivo.patch`,
  `116-pmic.patch` y `117-cec-standby.patch`; **`119-estrictez.patch` NO aplica** (1 de 15 hunks en
  `qemu/hw/arm/sony_a6000.c` y 1 de 2 en `qemu/hw/timer/cxd4115_timer.c`, ambos ya tocados por el 01). Es de otro tema y
  hay que rehacerlo sobre la pila, no delante de ella; queda dicho aquí porque `--veredicto` sale 1 mientras siga así.

## 4. Diferencias conocidas que el registro marca como esperadas

| comprobación | patrón | porqué | tema |
|---|---|---|---|
| `RAM` | `bloque 0x…`, `N páginas solo en…` | páginas escribibles (montón y punteros); el criterio 3 las admite y el tema 9 las clasifica bloque a bloque | 9 |
| `módulos (.data/.bss)` | `^<módulo>: {` | datos escribibles del módulo con punteros; `.text` sí se compara byte a byte en `estático` | 11 |
| `contexto de CPU` | `TTBR0`, `TTBR1`, `CONTEXTIDR`, `TPIDRURO`, `TPIDRPRW` | direcciones de tabla de páginas y ASID: dependen de la asignación. **ACTLR, PRRR y los NOS de TTBRn siguen siendo fallo duro** (`fallos_cpu`) | 13 |
| `klog` | `hwtimer_on: counter(…)`, `CPU<n>: Booted secondary processor` | tiempo de silicio y orden del planificador | 10 / 13 |
| `estático` (4.16) | `ACTLR 0x0 sin SMP` | el 4.16 sellado en el PC es defectuoso por diseño | 13 |

Las tres primeras son la política del criterio 3 («salvo punteros/heap justificados»); **no** son un juicio sobre qué
hay en cada bloque: eso es de los temas 9 y 11, y llega por `--esperadas` sin tocar código.

## 5. Límites

- No se ha ejecutado un `--veredicto` único de las cinco versiones de principio a fin: el host no aguantó la memoria
  (dos intentos muertos). Las casillas de §3 salen de ejecuciones por versión; el comando es el mismo.
- El 4.11 en el emulador queda **INCONCLUSO** (§3): WDT vencido con el host cargado. No se ha demostrado hoy que el
  emulador reanude la WBI genuina del 4.11, aunque sí lo estuvo el 29-11 (informe escalera-emulada §Resultado).
- El 4.13 no tiene auditoría estática: su paquete solo inicia BIS (`invl`), no trae WBI1. La captura es de la escalera,
  no de una reanudación.
- Las capturas de 4.16/4.19/4.20 (`bt.bin`, `kl.bin`) **no están versionadas** (binarios de la cámara): en un clon
  limpio esas casillas se quedan sin datos y las pruebas que dependen de ellas se omiten.
- No hay contraparte en el emulador para 4.13, 4.16 ni 4.19: nadie los ha arrancado allí todavía.
- La fila de 4.11 se midió con la versión anterior a la agregación por MiB (14 287 páginas distintas de 34 749
  comunes) y con el par 4.11 ↔ `rtc411`, que guarda ACTLR=0: los estados ESPERADA de esa fila son los que aplica el
  registro actual y quedan comprobados en `tests/test_emu_wbi_20_verificacion.py`, no en una ejecución nueva (el host
  no dio RAM). Rehacer con una WBI 4.11 sellada en el PC después del arreglo del ACTLR.

## 6. Siguiente paso concreto

1. Orquestador: `.venv/bin/python scripts/wbi/audita_wbi.py --veredicto --emulador <dir>` con el host holgado (>3 GB).
   Hoy sale 1 por tres motivos, todos ajenos a la herramienta: `boottime`/`klog` del 4.20 en el emulador (criterio 1),
   `LIRO cp_backup` (2 070 B distintos con el par defectuoso) y `119-estrictez.patch`.
2. Tema 8: `--captura-emulador` sobre la NAND del 4.20 ya hecha; la escritura del `EV OFF` es suya.
3. Temas 9 y 11: clasificar los bloques de RAM y los `.data`/`.bss` de módulo y entregarlos como `--esperadas`.
4. Tema 19: rehacer `119-estrictez.patch` sobre la pila (01 → 11 → 116 → 117 → 119).

## 7. Evidencia y enlaces

- Código: `scripts/wbi/audita_wbi.py` (§ «verificación y regresión»: `eventos_boottime`, `cadena_apagado`,
  `perfil_boottime`, `lineas_klog`, `firma_ram`, `datos_modulos`, `compara_ram`, `compara_verificacion`, `CAPTURAS`,
  `ESPERADAS`, `verificacion`, `matriz`, `parches_maquina`, `captura_emulador`).
- Pruebas: `tests/test_emu_wbi_20_verificacion.py` (12 en verde).
- Artefactos de hoy (fuera del repo, `~/.cache/a6000-emu/ag20/verificacion-t20/`): `e420.nand`, `e411-camara.nand`,
  `emu420/{bt,kl}.bin`, `emu411/`, `emu/{4.11,4.20}/`, `veredicto.json`.
- Informes que se citan: `reports/film-pb-1-wbi-escalera-emulada-20261129.md` (§5b ACTLR, §Resultado 4.11),
  `reports/emu-wbi-100/BRIEF.md`, `reports/emu-wbi-100/tablero.md`.
