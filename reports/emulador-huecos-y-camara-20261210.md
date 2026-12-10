# Qué le falta al emulador, qué exige la cámara y cómo no volver a extraer (10-12-2026)

**Estado:** análisis cerrado (lectura de `docs/emu/DIVERGENCIAS.md`, la matriz de fidelidad, el pedido de datos a la cámara, los volcados reales
y los repos de terceros). **No se tocó ninguna cámara.** Lo marcado «verificado hoy» se ejecutó en este turno.

## 1. Dónde estamos

- `DIVERGENCIAS.md`: **98 filas** = 43 CERRADA, 26 ACOTADA, 24 ABIERTA, 5 NO_DIVERGENCIA.
- Matriz de fidelidad (`fidelidad-emulador-cfw-20261212.md`): 12 IDÉNTICO, 6 EXPLICADO, 2 NO_VERIFICADO (serie de Focus Bracket y carga USB), 0 DIFIERE.
- Las 50 filas abiertas o acotadas se reparten en cinco causas. **Solo una necesita la cámara de verdad.**

| Causa | Filas (ejemplos) | Qué falta para ser fiel | ¿Cámara? |
|---|---|---|---|
| **A. Hardware sin modelo** | D-38 color/Film, D-08 PP, D-09 vídeo, D-07/D-43z lente, D-05 térmica, cargador OZ8072 (fila 19) | Un modelo del bloque (ISP de color, codificador, objetivo con errores, térmica, cargador). No hay hojas de datos | **Para validar un modelo, sí**; para escribirlo, no |
| **B. Cadena de la AE servida, no calculada** | D-43, D-43d/e/k/m/n/s/aw | Las palancas 202–206/210 *sirven* la fotometría, las cotas de Tv y el eje ISO. El firmware no las calcula porque el emulador no ejecuta sensor→OPD→AE | Escala absoluta (D-43s) y 8 B de campos de la AE: **sí** |
| **C. Ruta de la captura sin respondedor** | D-43g, aa, ac, ai, aj, al, am, an, ao | Nadie contesta `(0x3100,0x750a)`; la serie de 3 depende del estado de la `ParamList` | Estado de la `ParamList` en ejecución: **sí** |
| **D. Instrumentos y herramienta** | D-43q/r/u/ab/ad/af/ap/au/ax | No es fidelidad: son límites de la sonda (ventanas, watchpoints, QEMU que aborta) | **No**, es ingeniería |
| **E. Arranque, tiempos y estado de NAND** | D-37, D-39, D-40, D-41, D-42, D-43j/av/ay/bc | `/setting` más lleno, Loader3 con su log completo, arranque en frío fiable | **No** en su mayoría: hay volcados |

## 2. Lo que ya está en lo que tenemos (verificado hoy)

El «pedido a la cámara» del 12-12 decía de dos ajustes que no existían fuera de ella. **Sí existen**, en los volcados reales:

- `analysis/camera-dumps/nand-20261020/` y `nand-20261105-total/` traen **`dev_nflasha2.bin`**, la partición `/setting` de la A6000 real (FAT12 desde
  el offset 0, 24 entradas), con su **`Backup.bin` de 852 647 B**. Con `scripts/emu_pruebas/backup_real.py` (nuevo, y `tests/emu/test_backup_real.py`, 4 pruebas):

  | Id de Backup | Valor real | Qué cierra |
  |---|---|---|
  | `0x0107010E` modo del autodisparador | **`02`** en los dos volcados (sin autodisparador) | `pedido` §7: el valor guardado en la cámara. El `00` = 10 s sale de las constantes de `0x67DFF8` |
  | `0x01070900` repetición | `00` | `pedido` §7 |
  | `0x010708FF` periodo del tick | `00c8f291` (20-10) y `00000000` (05-11) | varía entre volcados: no es una constante |
  | `0x00920020` | **`00`** | `pedido` §3 (`k_upm_Backup_read_off_factor`) |
  | `0x00280000` | 20 B `01000101f4071d0703…` | `pedido` §3 (familia `0x28000x`) |
  | `0x01070205`, `0x0107020E/F` | `00` | Min.SS y Focus Bracket del CFW a cero en una cámara de fábrica |

- La instantánea de hibernación de la cámara (`dev_nflasha5.bin`, 1164 secciones, 173 MB) **no** cubre la RAM de `av-cam` (`0x43540000…0x44100000`:
  comprobado, cero rangos): el objeto de la AE, el código ISO y la línea de programa **no se pueden leer offline**. Sí trae páginas de usuario
  (montón, pilas); si la `ParamList` está en ellas, el estado en reposo sería legible. **No se ha investigado.**
- Hay **155 `.ARW` y 295 `.JPG` reales** (69 pares RAW+JPEG con el mismo nombre) y 146 sesiones en `camera-dumps/`. Son de modo M: dan el `Ev100` de la
  escena, no la decisión de la AE.

## 3. Lo que sigue exigiendo la cámara (y por qué)

| Pedido | ¿Offline? | Qué queda |
|---|---|---|
| §1 estado de la `ParamList` (serie de 3) | Quizá parcial: páginas de usuario de la WBI de la cámara | el estado **tras S2** es de ejecución |
| §2 `0x109` al pulsar S2 | No | lectura en ejecución |
| §3 `0x920020` y `0x28000x` | **Sí, hecho** | solo el escritor y el LED `0x63` (traza) |
| §4 escala `luma→Tv` | No | una foto en A con ISO AUTO + 8 B de la AE |
| §5 dial (E3) | Parcial: la tabla de bandas de `input.ko` está en bytes (no revisado hoy) | la lectura del ADC con la `P` en pantalla |
| §6 código ISO y campos de «ISO fijo» | No (región de `av-cam`) | 3 lecturas de 1–4 B en 2 situaciones |
| §7 autodisparador | **Sí, el valor guardado** | la traza de la cola con 10 s puesto |
| §8 carga USB | No (física) | medidor USB y 3 B de Darwin |

## 4. Cómo evitar más extracciones

1. **Una sola sesión de solo lectura** en vez de pedidos sueltos. Todo lo que queda cabe en: (a) leer por `/dev/mem` (`dd`, solo lectura, PA = VA + `0x40000000`) ~10
   direcciones de `av-cam` en tres estados —A + ISO AUTO en reposo, con S1, y con ISO fijo 25 600—: `*(0x43EAE26C)+0x38/+0x3A`, `0x44000418`,
   `0x43EA6AD4+0x0C/+0x31`, `0x43EA5B4C+0x22/0x24/0x74/0x76/0xEC/0xDE`; (b) **una** foto en A con ISO AUTO a una carta gris, con EXIF; (c) 10 min de
   medidor USB apagada y 10 min encendida; (d) un `dmesg`. Sin escribir nada, sin SWD, sin instalar. **Requiere tu autorización expresa.**
2. **Usar lo que otros midieron en una A6000 real** como oráculo, marcando que es palabra suya: el contexto de la AE (`[ctx+0x51c]` = focal ya ×1,5, `[+0x328]` =
   ISO, `[+0x2bc]` = película) de `vasilylun`; la SRAM del ISP en `0xF3215300` de `voxivoid`/Frame Lab/prism; las constantes de `StillInfo` de PhotonBin
   (curva de 4 nudos `8000, 10400, 12900, 14100`, negro 512, blanco 15360). Sirven para **servir un dato verosímil** (p. ej. dar a `[ctx+0x51c]` la focal
   de la lente emulada) sin pedírselo a la cámara.
3. **Comparar el RAW emulado con los 155 reales**: etiquetas del IFD, tamaños, curva y SR2. Barato, no usa cámara y encuentra diferencias de formato; falta una
   toma emulada a mano (no hay ninguna `.ARW` emulada en `build/` ahora).
4. **Calibrar el color con los 69 pares RAW+JPEG** reales (curva 1D y matriz) en vez de pedir fotos nuevas.
5. **`/setting` (D-41):** el volcado real da la lista de ficheros y el contenido de `appfw_infra` y `updater`; el modelo puede inicializarse con ellos.
6. **Cerrar lo que es de herramienta (causa D)** sin cámara: las ventanas `207`, los watchpoints y las corridas que abortan.

## 5. Qué no se puede obtener de otro modo

El **efecto** de un parche en una A6000 real (Min.SS por focal, PhotonBin, el gamma del ISP, Focus Bracket de 3), el **ISP de color** y el **codificador de vídeo**
como hardware, y el **estado en ejecución** de la `ParamList` tras S2. Esos son los únicos motivos que justifican tocar la cámara, y caben en la sesión única del punto 1
más las pruebas de efecto de cada parche (que son otra cosa: se hacen cuando haya algo que probar).

## 6. Límites

Las cifras de §1 salen de leer las 98 filas con un contador, no de revisarlas una a una; la clasificación en cinco causas es mía. Los valores de §2 son de **dos
volcados** (20-10 y 05-11): reflejan lo que la cámara guardó al apagarse esos días, no el valor que tendría con otro ajuste. No se ha comprobado que la tabla de
bandas del dial esté donde se dice ni que la `ParamList` esté en la WBI.
