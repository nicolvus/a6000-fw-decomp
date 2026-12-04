# G124 — Curva por modo y grano, cerrados para la cámara (03-12-2026)

Cierra los dos eslabones que G123 dejó abiertos: que el look se vea **igual en vídeo y en la vista en vivo que en foto**, y que el **grano elegido en el
menú llegue al JPEG** sin nada fuera de la cámara.

## 1. La corrección de una medición de G123

`tono_post.emula` recibía el índice de la gamma como `bd9` **y** empaquetaba otra vez (`gamma[bd9·2+bd6]`), así que G123 comparó las ranuras 4·modo y
4·modo+2 en vez de `2·modo` y `2·modo+1`. Los números de G123 §2 (45 / 15,8 niveles) eran los de **dos modos de foto**, no foto contra vídeo. Con el
selector bien puesto (`emula(..., foto=bd6)`), la diferencia real de la gamma de fábrica entre foto y vídeo es:

| Modo (`bd9`) | 0 | 1 | 2 | 3 | 4 | 5 | 6 |
|---|---|---|---|---|---|---|---|
| Diferencia foto↔vídeo (máx de 1023 / media) | 142 / 60,4 | 134 / 63,6 | **0 / 0** | 134 / 64,3 | 151 / 58,1 | 174 / 71,1 | 144 / 72,7 |

El modo 2 no tiene tabla de vídeo (las ranuras 4 y 5 de `0x44001404` son nulas): ahí foto y vídeo ya son iguales. En el resto la deriva de fábrica es de
**134 a 174 niveles**, no 45: G123 se quedó corto.

## 2. Lo que va en el parche: en vídeo se usa la gamma de foto

En vez de hornear una curva de vídeo por look y por modo (7 × 41 tablas de 2 KB no caben en el blob de 16 KB), el gancho de la curva fuerza **`bd6 = 0`**
mientras el look está activo: la cadena `T(gamma[bd9·2+0])` es entonces la misma que en foto, así que el look es **idéntico, exacto**, y no hace falta
ningún dato nuevo.

`film_patch.py` (cueva de `curva`, la que ya escribe `c68[8]`):

- lee `obj+0xbd6`; si vale 1, guarda `bd6+1` en `celda+0xa` (0 = «no lo forzamos») y escribe 0;
- al pasar a Off devuelve `bd6` a su valor de fábrica (`celda+0xa − 1`) y `c68[8]` a la identidad, como antes.

**Medido en el arnés con las funciones reales** (`emula_tono`, Unicorn sobre `av-cam.bin` parcheado), look `kodak_ektachrome_100`:

| | rejilla de 96 nodos (`FUN_43853200`, va al HW) | curva de 512 (`FUN_438538e4`) |
|---|---|---|
| Foto (`bd6 = 0`) | igual | `6, 9, 12, 18 …` |
| Vídeo (`bd6 = 1`) con el parche | **idéntica** | **idéntica** |
| Vídeo de fábrica (sin look) | — | difiere hasta **142** niveles (134–174 de gamma) |
| Off con el parche | fábrica | fábrica |

Prueba: `tests/test_g97_films.py::test_g124_video_igual_que_foto_y_off_sin_tocar_bd6`.

Alternativa medida y descartada: compensar con una tabla `T_v = T(g_foto(g_vídeo⁻¹(y)))` cuesta 6 tablas de 2 KB y deja **2–16 niveles** de error en los
modos normales y hasta **289** en el modo 5 (su gamma de vídeo se satura y no hay vuelta). El parche da 0 y no ocupa datos. Las dos medidas —deriva de
fábrica por look y modo (118–291 niveles) y lo que deja la tabla— están en `analysis/lut/g97/curva_por_modo.json`, que genera
`scripts/lut/curva_por_modo.py` con las funciones reales.

## 3. El grano: del menú al JPEG

> **Corregido en [F3](../../reports/grano-f3-cadena-20261203.md) (03-12-2026):** la tabla 0/3/7/12 movía ±3 LSB en «Fuerte», por debajo del
> ruido del recodificado JPEG, así que el grano llegaba al fichero y no se veía. La tabla vigente es **0/20/50/100** (±6,5 / ±13 / ±26 LSB) y
> `lutdcim.sh` rehace la foto cuando cambia el grano (`LUT_OUT/<lut>/g<grano>/`). El resto de este apartado sigue valiendo.

La fila «Grano» (Off/Suave/Medio/Fuerte = 0/20/50/100) guarda el **índice** de la opción en `0x107021A`, como el resto de ajustes del CFW. El JPEG lo
procesa después `lutjpg`, que corre desde el shell y **no puede leer el Backup**, así que el hilo de la GUI hace de puente:

1. `films.c` lee la fila cada 300 ms; si cambió, escribe la intensidad (texto decimal) en `/tmp/film_grano` con `open`/`write`/`close` (por `dlsym`; si
   el proceso no las expone, no hace nada y la cámara queda como estaba).
2. La fila del grano queda **fuera del circuito de looks**: no se sincroniza con el look activo, no cuenta como cambio de película y su ProcessId no
   dispara la receta nativa. Sin esto, elegir grano habría cambiado la película a la vez.
3. `lutdcim.sh` lee `/tmp/film_grano` y pasa `-t <grano>,0,0,0` a `lutjpg` (con 0 o sin fichero, no pasa `-t`: igual que antes).

Prueba: `tests/test_g97_films.py::test_g123_grano_en_fichero_para_lutjpg` (índice 1 → `3`, índice 3 → `12`, y las cuatro filas de película siguen en 0).

## 4. Límites

- **Nada de esto está probado en cámara**: el id `0x107021A` es 1 B con valor 0 de fábrica según el hueco de g56, y el forzado de `bd6` se ha medido
  sobre las funciones reales en Unicorn, no en el sensor. El primer arranque debe comprobar que la fila persiste, que el vídeo se ve como la foto y que
  Off devuelve el vídeo a su tono.
- Forzar la gamma de foto en vídeo cambia el tono de **toda** la imagen de vídeo mientras el look está activo (es lo que se busca); si el vídeo necesita
  su curva de fábrica para otra cosa (rango, recorte de luces), no la tendrá hasta poner el look en Off.
- El grano necesita que `lutjpg` esté en la SD y que `lutdcim.sh` sea el que procesa; si el JPEG se procesa por otra vía, el grano no llega.
- El modo 2 no cambia nada (no tiene gamma de vídeo distinta): el parche no tiene efecto allí.
