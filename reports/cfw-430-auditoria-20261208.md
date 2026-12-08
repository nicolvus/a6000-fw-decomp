# CFW 4.30: la 4.29 con el rearme de Focus Bracket corregido

8 de diciembre de 2026. Continúa la auditoría de Codex sobre la 4.27/4.29
(`work/auditoria-427-codex/reports/emu-429-auditoria-20261208.md`). Sin cámara y sin QEMU propio: el agente
Vibe usaba el emulador para medir tiempos y un segundo QEMU altera esas medidas (EMU-FID-DMM-SHORTAGE).

## Qué cambia frente a la 4.29

Solo cambia `lib/libObj.so` dentro de `nflasha15`, con 219 bytes de la serie de Focus Bracket. Los otros 32 ficheros
de `/usr`, `av-cam` (`nflasha3`) y `nflasha5` (cabecera `invl`) coinciden byte a byte con la 4.29. Medido con
`build/cfw430/cmp_usr.py` y con los miembros del tar: solo difieren `nflasha15` y `part_image.sum`.

**El fallo.** La cueva de armado (`cueva_serie`, `0x264ED8`) decidía si había una serie en curso leyendo la N de la
celda `0x10E2C20+4`. Si una serie se cortaba antes de la N-ésima toma, la celda conservaba la N. Eso ocurre cuando el
CMP no es `0xF000` o cuando la fábrica desarma el objeto al cancelar. Desde ese momento cada pulsación hacía una sola foto, y como el objeto
seguía en reposo (`+0x1B4 = 0`), el CMP no llegaba a `cueva_toma`, que es quien vacía la celda. Focus Bracket quedaba
bloqueado hasta apagar la cámara. Codex lo reprodujo en Unicorn (`focus-rearme-negativo.json`).

**El arreglo.** Ahora la cueva arma de nuevo cuando la celda trae una N y el objeto está en reposo (REPEAT `+0x1A4 = 0`).
Si el objeto ya está armado, no arma otra vez, así que una pulsación durante la serie sigue sin reiniciarla.
La cueva de toma pasa a `0x264F64` (antes `0x264F5C`).
Regresiones: `test_serie_antigua_en_la_celda_no_bloquea_la_siguiente` (fallaba antes del cambio) y
`test_pulsacion_durante_la_serie_no_la_reinicia`; las huellas de `test_parche_huellas.py` se actualizaron.
`tests/g57` y `tests/gui`: 100 pasan y 12 se omiten.

## Paquete

| | |
|---|---|
| DAT | `build/cfw430/final/package-4.30/firmware_packed.dat`, SHA-256 `70dace7f5448f0f9a6a9656b6becfa0effd1199f889d23335442eba23e4419e0` |
| tar | SHA-256 `5dffb9414300f68ce225e503d0a0ee4d1e0f7405dbc1e7c8f9cb91294369e861` |
| `libObj.so` | SHA-256 `b8d4ca15bc64aab6127b0d1187acba2fea218ce5235564a03a18fbf83b5444a8` |
| Receta | `build/cfw430/build430.py`: la de `verifica_cfw428.reconstruye()` (iconos, `_reubica_fb`, `pp=False`, 99 opciones), funciones `exfine,fb,film,minss,nr,pp`, `sin_wbi`, Darwin v3 |
| Verificador | `verifica_cfw428.py --reconstruye --dat` en un proceso aparte: **40 de 40** |

Si el verificador corre en el mismo proceso que la build, `reconstruye()` da 29 ficheros distintos. La causa es que
`_reubica_fb()` vuelve a aplicar `ajustes_fb()` sobre un estado global que ya se movió.
El paquete está bien: un proceso limpio da 40/40 y `/usr` coincide con el de la 4.29.

## Funciones, ejecutadas sobre los binarios extraídos del DAT 4.30

Se usó `build/cfw430/binarios.py`, la auditoría de Codex con un caso añadido. El resultado está en `binarios-430.json`.

| Función | Resultado |
|---|---|
| Film / PP | El gancho de gris real de `viewUnified2` deja apagar Film con un look activo (6 filas) y libera PP con Film en Off; los 32 PIDs de PP no incluyen ninguna fila de Film (arreglo `fa84142d`). |
| Focus Bracket | Con 3, 5, 10, 15, 20 y 30 tomas da un disparo, N−1 rearmes y el objeto restaurado. Con una celda antigua `[1,3]` y el objeto en reposo, **arma** (`[0,3]`, REPEAT 1, 600 ms). Durante una serie armada no la reinicia. `av-cam`: 2 órdenes de foco `1d10000026` con N=3. |
| Silent | Igual que la 4.29: campos intactos en Off y temporización electrónica dentro de rango. |
| Min.SS | Igual que la 4.29: Off y el ISO al tope devuelven el Tv de fábrica, y 1/125 sube el suelo. |
| Extra Fine / High ISO NR | Sin cambios frente a la 4.29 (`av-cam` idéntico). |

## Lo que sigue abierto

* **Min.SS fuera del modo A (EMU-429-MINSS-ALCANCE).** El primer argumento de `0x437B061C` no es el modo de exposición. Es
  una constante de cada llamante, medida en bytes: `movs r0,#1` en `0x4383FF8A`, `#0` en `0x437B26FE` y `#1` en
  `0x437B4726`. La cueva sustituye el suelo `[AE+0x38]` en cualquier modo. Si la decisión también se ejecuta en P o en S,
  el límite actúa allí. En S eso podría subir una velocidad lenta elegida por el usuario. Hace falta medirlo con el
  dial en el emulador o en la cámara.
* **Menús en la UI real.** La 4.29 selló la WBI en QEMU y abrió y cerró Fn tres veces. Faltan el cambio de Film/PP en
  la UI y la serie con JPEG reales en el invitado. No se lanzó QEMU para no alterar las medidas de Vibe.
* **Cámara física.** Falta instalar la 4.30 y probarla.

## Aviso térmico en cámara con una WBI sellada en el PC

Es CAM-418 (`reports/emu-wbi-100/TRASPASO.md`). Con una WBI sellada en el PC, av-cam arranca (`LC start.`)
1,47 s **después** de `ACT_ALL`. upm lee entonces la temperatura de caja todavía en 0 (≤ 200 ⇒ nivel 5), emite el
factor `0x13` (`OFF_BY_BOX_THERMAL`), muestra el aviso de calentamiento con la cámara fría y la apaga (`0x1d`,
`SUS_ERROR`). Con una WBI sellada por la propia cámara, av-cam arranca antes y no pasa. La corrección del sellado en el
PC sigue sin verificar.

Medido hoy en los campos térmicos de `upm.data` guardados en cada WBI (`.data` VA `0x3F33A940`):

| WBI | nivel `+0x124` | `+0x346` | batería `+0x370` | caja `+0x390` | `+0x130` |
|---|---|---|---|---|---|
| cámara, 20-10 y 05-11 | 2 | 1 | 109 | 611 | 1 |
| PC 4.24 / 4.25 | 2 | 1 | 109 | 611 | 1 |
| PC 4.29 (pila hasta 201) | 2 | 1 | 103 | 655 | 3 |

En los tres casos la WBI guarda un nivel normal, así que el aviso no sale de un valor caliente sellado: sale de la fase
de arranque de av-cam. **La 4.30, como la 4.29, no lleva WBI**: `nflasha5` es la cabecera `invl` de la 4.27 y la cámara
sella su propia WBI con la escalera BIS. La WBI sellada en QEMU sirve para las pruebas del emulador; no se debe
empaquetar hasta cerrar CAM-418.
