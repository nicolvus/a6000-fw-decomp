# F3 grano en la cámara — traspaso (04-12-2026)

**Regla nueva del usuario (por encima de lo anterior): toda función vive dentro de la cámara.** Nada de SD, PC ni telnet. El
grano tiene que aplicarse **solo, en cada foto**, con la intensidad de la fila «Grano». Lo que hay hecho de F3 (motor `textura.c`,
tabla 0/20/50/100, `lutjpg -t` + `lutdcim.sh` en la SD) **queda como estaba pero deja de ser la vía**: sirve como referencia de
calidad y como medida del efecto, no como entrega.

## 1. Lo que ya está verificado y sirve tal cual

- Tabla del menú **0/20/50/100** en `scripts/lut/film_userland.py`; `films.c` la escribe como texto decimal («100»).
  Efecto medido sobre foto de la cámara: +5,2 / +25,6 / +79,9 % de alta frecuencia (σ 1,251 → 1,294 / 1,544 / 2,213), media
  \|Δ\| 1,52 / 3,59 / 7,14 LSB. `reports/grano-f3-cadena-20261203.md` §1.2.
- Motor de textura completo y con gemelo exacto C↔numpy: `scripts/lut/userland/textura.c` (`textura_aplica`, `GRANO_MAX` 26,
  hash lowbias32 por (x,y), envolvente `l·(255−l)`, versión de tabla `grano_tile` en modo `rapido`).
- Regresiones: `tests/lut/test_grano_cadena.py` (8) y `tests/test_g120_textura.py`.

## 2. Dónde va el enganche (lo que falta)

El look de Film **no** se aplica en `films.c`: `films.c` solo escribe el blob del Backup (`BK_ID 0x150005`). La imagen la procesa
`av-cam` (`nflasha3`), y ahí es donde hay que añadir el grano. Dos candidatos, en orden de coste/riesgo:

### A. El bucle de tono/LUT del ISP que ya toca Film — RECOMENDADO

`scripts/lut/film_patch.py` engancha cuatro sitios con `bl` a su cueva de `ZONA_G18` (`SITIOS_T = 0x438548B0, 0x43854C46,
0x43854FF6, 0x43B098CC`) y aplica la LUT 5×9×9 + la curva **píxel a píxel**. Es el punto donde la imagen ya está en RGB con el look
puesto: sumar la misma Δ a R, G y B es exactamente añadir ruido a **Y** sin tocar croma.
- Ventaja: no hay que resolver ningún *handle*; los píxeles ya están en registros/ puntero del bucle.
- Trabajo: `film_patch.py` es de SA-1. Opciones: (1) que SA-1 exponga un gancho por píxel (`grano_paso(px, x, y)`), o (2) que mi
  parche **envuelva** el `bl` de Film: mi cueva hace el grano y salta a la cueva de Film (hay que leer su convención de llamada, está
  documentada en `film_patch.codigo()`), o (3) un quinto sitio del mismo bucle con registros propios.
- Coste: una operación por píxel, **sin memoria extra** (in situ). ~10-15 instrucciones/píxel ⇒ 24 MP ≈ 0,3-0,4 G instrucciones ≈
  0,3-0,5 s a 1 GHz. Medida pendiente con Unicorn (contar instrucciones del bucle, como ya hace `film_patch.emula_lut`).

### B. La etapa del JPEG (solo fotos)

`0x438c6f68` (`bl 0x438c6d30`, bytes `fff7e2fe`): el revelado terminó y el **handle del YC está en `r6`**, válido hasta
`0x438c6fae` (g65 §2; ahí engancha Focus Bracket). Separaría el grano de la foto del de la vista en vivo/vídeo.
- Bloqueo real y documentado: el YC **no** llega por puntero, sino por handle; dirección física, paso de línea y formato (YC422)
  están detrás de `FUN_43561604` + método de vtable `+0x308` y **no están verificados** (`docs/gui/g65-live-nd-acumulador-f1.md` §2).
  Haría falta RE de `FUN_437fae50`/`FUN_437fac18` (resolver handle → {dirección, paso, formato}) y comprobarlo en el emulador.
- Ventaja si se resuelve: el grano no aparece en LV ni en vídeo, y el coste cae solo en la foto.

## 3. Canal de la intensidad (sin ficheros)

`av-cam` es una imagen de kernel sin sistema de ficheros: **no puede leer `/tmp/film_grano`**. El canal natural es el mismo blob del
Backup del que ya lee la LUT y la curva: dejar la intensidad en un byte libre (p. ej. `blob[10]`, hoy a cero) y que `films.c` la
escriba al cambiar la fila (índice → 0/20/50/100). `/tmp/film_grano` se queda solo para la vía SD retirada.

## 4. Coste y memoria: por qué esto sí cabe (y la vía SD no hacía falta)

La vía SD pedía 3·w·h + 2·w·h ≈ **120 MB** a 24 MP (buffer RGB + luminancia + máscara) y un binario de 416 KB en la tarjeta. El
grano in situ en el bucle del ISP **no reserva nada** (opera sobre la línea que ya está en el pipeline) y no necesita la LUT ni el
`.cube`: si el look ya lo aplica Film, el grano es solo textura. Queda por medir el tiempo real; la estimación por instrucciones se
hará con Unicorn antes de tocar la cámara.

## 5. Plan mínimo para cerrarlo

1. `scripts/lut/grano_avcam_patch.py` (nuevo, mío): `apply_bytes(d)` que añade el grano sobre lo que produzca `film_patch`, con su
   cueva en `ZONA_G18` y comprobación de solape con Film/NR/PP/fb (`FB_CUEVAS` de `build_cfw_film.py`). Parámetros: intensidad del
   blob y `GRANO_MAX` 26.
2. Unicorn: montar la línea de píxeles con el código real (`film_patch.emula_lut` ya lo hace) y medir (a) que el grano aparece con
   la envolvente correcta, (b) instrucciones por píxel para extrapolar los 24 MP, (c) que con intensidad 0 no cambia ni un byte.
3. `tests/lut/test_grano_avcam.py`: bytes (huella del sitio, cueva a cero y dentro de `ZONA_G18`, sin solapes) + Unicorn.
4. Integración (SA-6): una línea en `bionz_de()` de `build_cfw_film.py` (`d = grano_avcam_patch.apply_bytes(d)`) y ampliar
   `verifica_cfw428.py` (`FUNC`/checks de av-cam) para que el av-cam esperado incluya el grano. Sin eso, `verifica_cfw428` rechaza
   el paquete por «av-cam distinto del comando».
5. Emulador: una sola sesión, **sin SD** (el arnés la pone con `sd=False`): disparo y el JPEG de `/usr`… ojo, sin SD no hay dónde
   escribir la foto: hará falta la SD **como almacenamiento** (no como herramienta) para poder leer el JPEG; se documentará así.
6. Verificación pedida: `verifica_cfw428.py` sobre la build 4.28 con `--funciones film,pp,exfine,nr,fb,og` y base
   `build/cfw425/firmware.tar` (el verificador existe: `scripts/gui/verifica_cfw428.py`, con `--funciones` de G125).

## 6. Estado y lo que queda abierto

- **No implementado**: hoy el grano in-camera no existe; lo entregado en F3 es la vía SD, que la regla nueva retira.
- Bloqueo técnico único: **llegar al búfer de píxeles** (A: convención del bucle de Film, que es de SA-1; B: resolver del handle YC,
  sin verificar). Ninguno de los dos es un límite de memoria ni de tiempo: la memoria es cero y el tiempo estimado < 1 s por foto.
- Sin verificar en cámara: todo (no hay HW en esta tarea), incluido el coste real y si el grano entra en LV/vídeo con la opción A.
