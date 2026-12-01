# Tema 38 — El valor térmico que upm lee en ACT_ALL y quién añade el factor

EMU-WBI-100 · árbol `$HOME/.cache/a6000-emu/ag38` · sin cámara, sin commits.
Etiquetas: **MEDIDO** (ejecutado, con ruta) · **VERIFICADO EN BYTES** · **INFERENCIA** · **HIPÓTESIS**.

Instrumentación nueva: `scripts/emu/maquina/138-seguimiento-upm.patch` (aplica tras 130; `patch -p1 --dry-run` OK
sobre ag30). Localiza el `.data` vivo de upm por su `struct module` (nombre `upm`, `+0xC4` = core en VMALLOC
`0x3f32…` → PA con las tablas del invitado) y, si no, por la tabla estática de `.data+0x174`; lee `.data+0x154`
(lo que enmascara la publicación de av-cam), `+0x228`, `+0x3f4/0x3f5`; y cuenta las IRQ 171/172 que el GIC
entrega, por ventanas desde la reanudación (gancho débil `a6k_gic_ack_hook` en `arm_gic.c`).
Runner propio `/tmp/t38/medir38.py` (una `-M` con todas las propiedades; QEMU muerto por PID).

## Tabla (MEDIDO)

| WBI | base `.data` upm | valor leído en el chequeo | nivel | id | quién llama | veredicto |
|---|---|---|---|---|---|---|
| 4.20 PC-sellada (`cfw-420-sellada-pc-a5`, NAND `t38/n420b.nand`, run5) | `.text` PA `0x8d111000`, `.data` PA `0x8d125940` (+0x14940; `via=tabla`) | caja **637** (`0x027d`), `gate=1`, `msg=0x027d0001`, `senser(+0x154)=0` | **2** | **ninguno** | nadie: el nivel nunca llega a 3 y no hay ningún `add_off_factor`/19 (boottime vacío, klog sin la línea) | **no reproduce** |
| 4.11 sellada en el PC (`candidato-bis-411`, NAND `rtc411`, run7) | `.text` PA `0x8d0ff000`, `.data` PA `0x8d113940` | 611 (`0x0263`) en el primer instante y **637** en el chequeo | **2** | ninguno | nadie | no dispara (coherente con la cámara) |
| cámara 4.11 (`20261128-411-wbi1`, bytes) | — | 637 (tema 30) | 2 | ninguno | nadie | no dispara |
| cámara 4.20 (`analysis/camera-dumps/20261130-420-instalacion/…/bt.txt:226-235`) | — | ≤424 (0 el más probable) | 5 | **19** | `k_upm_apicb_heat_alert_self_get` `0x520` (único `mov r2,#0x13` de todo el firmware, `0x71c`) | dispara |

**Base por `struct module` (VERIFICADO EN BYTES sobre el volcado de run2):** `upm\0` en PA `0x8d126214`,
struct en `0x8d126208` (estado LIVE=0, lista `0x3f345d1c`/`0x3f0f3f50`), `core_layout.base(+0xC4)=0x3f326000`
(VA de módulos) y `size(+0xCC)=0x17b94`; con la rebanada única `.text+0x12000` el `.text` cae en PA `0x8d111000`,
y `.data` = `+0x14940` = `0x8d125940`. La traducción VA→PA **no** funcionó dentro de QEMU
(`cpu_get_phys_page_debug` con las tablas del proceso en curso), por eso la traza dice `via=tabla`: el
localizador por módulo queda en el parche, pero la base se validó a mano.

**El camino no falta: se ejecuta y decide normal.** En run5 upm escribe `kind=0`/`nivel=1` a t=9–13 s
(reanudación) y vuelve a `kind=1`/`nivel=2` a t=14 s — solo `upm_copy_heat_alert_box` (0x7400) pone `kind=1`
⇒ `upm_calc_heat_alert_box` corrió con caja 637 > 424.

## (b) Publicación de 0x2802DF/0x2802E0 tras reanudar

**MEDIDO: no hay ninguna.** `.data+0x346` (donde `k_upm_apicb_box_temperature` copia el bloque
`{validez,00,código u16}`) vale `0x027d0001` desde el sello hasta t=116 s, sin un solo cambio en la 4.20; en la
4.11 pasa de `0x02630001` a `0x027d0001` una vez (la restauración) y no vuelve a moverse. upm lee, por tanto, el
valor **sellado**; av-cam no publica tras reanudar. Instante de la primera publicación: **ninguno observado**
(resolución 200 ms). No puedo alinear `LC start.`/`act_cmp`: la pila completa **borra el anillo de boottime**
(cabecera `fin=0x12a`, `wpos=0xa8` en run1; `0x37c` en run2, frente a `0x1fff8` con `01+121`), pendiente de los
temas 21/28. No duplico el tema 42.

## (a) IRQ 171/172

MEDIDO en las tres ventanas desde `a6k_wbi_boot`:

| WBI | 100 ms | 1 s | 5 s | otras IRQ (5 s) |
|---|---|---|---|---|
| 4.20 | 0 / 0 | 0 / 0 | 171=0, 172=**1** | 6505 |
| 4.11 | 0 / 0 | 0 / 0 | 0 / 0 | 3146 |

**No hay tormenta.** Las líneas 171 (LDEC, `0xF2903000`) y 172 (NANDC) sí están cableadas
(`sony_a6000.c:4847,4945`), pero sus modelos no elevan interrupción en la reanudación (0 y 1 en 5 s), así que la
hipótesis de tormenta **no se puede probar en el emulador**: falta un modelo que genere tráfico LDEC/NANDC tras
el resume. En la cámara el GIC guardado difiere en esa palabra (`0xe0000403` 4.11 vs `0xe0001c03` 4.20), pero con
0 IRQ la diferencia de máscara no cambia nada en el modelo.

## Veredicto

El emulador **no reproduce** porque upm lee el valor **sellado 637** (nivel 2, sin factor): falta la publicación
de av-cam tras reanudar (`0x2802DF/0x2802E0`), que en la cámara llega 36 ms después de `LC start.` con el código
bajo. Dato exacto que falta: **la primera publicación válida de av-cam y su código**; en el emulador no existe.
Cierre: que av-cam reinicie LC y publique (tema 42) y volver a correr run5 con 138.

## Ficheros

- `scripts/emu/maquina/138-seguimiento-upm.patch` (nuevo; fuera de `orden.txt`, lo integra el orquestador).
- `reports/emu-wbi-100/tema-38-termica-medida.md` (este informe).
- Evidencias: `/tmp/t38/run5/trazas.txt` (4.20), `/tmp/t38/run7/trazas.txt` (4.11), `run1`–`run4` (locadores),
  `run5/{bt,klog}.txt`. Sin tests: no hay lógica de repo que probar; el parche se compila con `ninja -j2` y su
  `--dry-run` está arriba.
