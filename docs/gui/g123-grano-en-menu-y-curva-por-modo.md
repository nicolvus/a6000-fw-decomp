# G123 — Grano en el menú de Film y curva por modo para vídeo (03-12-2026)

Dos peticiones del usuario: poder elegir el grano desde el menú de Film Simulation y que el look no cambie al pasar a vídeo o a la vista en vivo.
Las dos van dentro de la cámara.

## 1. Fila «Grano» en el menú de Film

El menú tiene una fila por marca (Kodak, Fujifilm, Fujifilm Sim, B/N) y una quinta, **Grano**, con `Off` / `Suave` / `Medio` / `Fuerte`.

| Opción | Valor que se escribe |
|---|---|
| Off | 0 |
| Suave | 3 |
| Medio | 7 |
| Fuerte | 12 |

La columna «Valor» es lo que el lector de `av-cam` traduce a la intensidad 0…100 que espera `textura_aplica` (FILM-3); el Backup guarda el **índice** de la
opción (0…3), como el resto de ajustes del CFW (g56 §1).
Va en su propio id del Backup, `ID_GRANO = 0x107021A`, el siguiente del hueco de g56 (`0x1070210…0x1070219`, que ya están todos ocupados por otros
ajustes del CFW). **Ese id no está verificado en cámara**: es 1 B con valor 0 de fábrica según el hueco; el primer test en la cámara debe comprobar que
persiste y que no pisa nada.

**Lo que falta para que el grano llegue al JPEG**: el lector que convierte el índice en intensidad y se la pasa a `lutjpg -t` (`leer_asm` de `cfw_ajustes`
para `av-cam`, más el `-t` en el lanzador) no está escrito: es el mismo eslabón que falta para que el look elegido en el menú llegue a `lutjpg`. La fila
del menú y su id quedan hechos y probados en el arnés; el enganche va con el resto del circuito.

Prueba: `tests/test_g97_films.py` fija las cinco filas, sus tamaños `[16, 15, 10, 4, 4]`, que los cinco backups son distintos y que los valores del
grano son `[0, 3, 7, 12]`.

## 2. Curva por modo: el look en vídeo va sobre otra gamma

> **Corregido en [G124](g124-curva-por-modo-y-grano-en-camara.md) §1:** el arnés empaquetaba dos veces el índice de la gamma, así que la tabla de abajo
> compara dos modos de foto. La diferencia real foto↔vídeo es de **134–174 niveles** (modo 5 el peor; el modo 2 no tiene tabla de vídeo). Los números de
> esta sección se conservan como registro de lo que se midió, no como el dato vigente.

La cadena es `T(gamma(x))`: el firmware elige la gamma de fábrica por modo (`gamma[bd9·2+bd6]`, 7 modos × foto/vídeo) y después va nuestra curva de
1 024 códigos, que hasta ahora era **la misma para los dos**. Y las gammas no son iguales: en el modo Estándar, foto y vídeo difieren **hasta 31 niveles
de 1 023** (media 14,8) medidas sobre la curva de 512 que sale de `FUN_438538e4`.

Consecuencia: el look en vídeo y en la vista en vivo **no es el que se midió** en foto. Medido con la función real del firmware (`tono_post.emula`) y la
curva del look:

| Look | Deriva en vídeo (máx / media) | Con su curva (máx / media) |
|---|---|---|
| Fujifilm Astia | 45 / 15,8 | **3 / 0,1** |
| Classic Chrome | 42 / 15,2 | **3 / 0,1** |
| Classic Neg | 35 / 12,5 | **2 / 0,1** |
| Pro Neg | 43 / 15,8 | **3 / 0,1** |
| Velvia | 44 / 16,6 | **3 / 0,1** |
| Kodak Portra 400 | 56 / 15,7 | **3 / 0,1** |
| Kodak Ektar 100 | 54 / 15,5 | **3 / 0,1** |
| Kodak Vision3 500T | 56 / 18,7 | 8 / 0,4 |

Los siete primeros quedan en el redondeo de la tabla (2–3 niveles de 1 023). Vision3 500T es el peor caso porque su curva **se satura** en los extremos:
donde la curva de foto ya está a tope, la compensación no tiene margen y deja hasta 8 niveles. Los ocho están en `analysis/lut/g97/curva_por_modo.json`.

**Cómo se calcula** (`scripts/lut/curva_por_modo.py`): la curva del modo vídeo es

```
T_v(y) = T( g_foto( g_vídeo⁻¹(y) ) )
```

donde `g_foto` y `g_vídeo` son las curvas que devuelve la función real del firmware con la tabla identidad. Con eso el vídeo queda a **0,1 niveles** de
la foto (máx 3, el redondeo de la tabla de 1 024 códigos), frente a los ~16 de deriva que hay ahora.

**Lo que falta para que se aplique**: el firmware fija `be1 = 8` (la ranura `c68[8]`) en el objeto de tono, que es **único** para foto y vídeo. Para usar
`T_v` en vídeo hay que elegir `be1` por modo: escribir `T_v` en una ranura libre (`c68[9]`, que hoy apunta a la identidad) y parchear el sitio que fija
`be1` para que en modo vídeo valga 9. Ese sitio no está localizado todavía (G92 §3 describe la tabla y el consumidor, no el escritor por modo), así que
la curva queda **calculada y medida**, pero el enganche es el paso siguiente.

## 3. Límites

- El id del grano no está probado en cámara; la fila sí está en el menú y probada en el arnés.
- La curva por modo está calculada y medida con la función real, pero sin enganche: hasta que `be1` sea por modo, el vídeo sigue con la curva de foto.
- El modo usado en la medición es el 0 (Estándar). Para otro modo de imagen hay que rehacer la cuenta con su índice (`--modo N`).
- Nada de esto cambia el 0,61 ΔE de la foto: el techo del ISP sigue siendo el de G122 §4.
