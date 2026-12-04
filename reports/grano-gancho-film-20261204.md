# G125 — contrato del gancho de grano por píxel en la cueva de Film (para SA-13)

Regla del usuario que manda sobre el resto: **todo tiene que vivir dentro de la cámara** (nada de SD, PC ni
telnet). Este contrato deja el grano interno donde ya vive Film: en la cueva de `ZONA_G18` del `av-cam`,
sin ficheros nuevos ni procesos externos.

## Lo que hay ya en `scripts/lut/film_patch.py`

| pieza | qué es |
|---|---|
| `grano_paso(regs, px)` | **la función del contrato**: un paso del grano sobre un píxel; devuelve `(R+d, G+d, B+d)` con la **misma** `d` en los tres canales |
| `grano_intensidad(blob)` | intensidad del grano = `blob[10]` recortada a 0…100 (`0x107021A`, la fila «Grano») |
| `codigo(grano=True)` | ensambla la rutina Thumb `grano` **al final** de la cueva y la publica en `ent["grano"]` |
| `apply_bytes(data, grano=True)` | escribe la cueva con la rutina dentro |

`grano_paso` y la rutina comparten aritmética entera, sin coma flotante y sin tablas:

```
Y   = (77R + 150G + 29B) >> 8          luma del píxel
m   = (4·Y·(255−Y)) >> 8               0…254, máxima en medios tonos
amp = (i·266 + 512) >> 10              i = intensidad 0…100 → amp 0…26 LSB
d   = ±((amp·m) >> 8)                  signo = (x·7 + y·13 + (x>>1)) & 1  (0 → +, 1 → −)
```

## Convenio de llamada (Thumb, lo que ve SA-13)

| registro | contenido |
|---|---|
| `r0` | puntero a los **3 u8** del píxel `[R, G, B]`; se modifica **en su sitio** y se devuelve el mismo puntero |
| `r1` | `x` del píxel en el fotograma (semilla del patrón) |
| `r2` | `y` del píxel en el fotograma |
| `r3` | intensidad 0…100 (se recorta a 100) |

No toca `r4-r11` (guarda y restaura `r4-r7`); sí puede tocar `r12` y los flags. **Entrada:** `ent["grano"]`
de `codigo(grano=True)`; en la build de hoy queda en `0x43FB8090` (la cueva pasa de 704 a 876 B; las
entradas `lut0`, `lut1`, `maquina` y `curva` **no se mueven** porque la rutina va detrás).

La intensidad se saca del blob que ya rellena el userland (`films.c`):

```asm
    ldr r12, [CELDA+4]        @ puntero al blob «FILM» del Backup (16 KB)
    ldrb r3, [r12, #10]       @ blob[10] = intensidad 0…100 (0 = Off)
    bl  grano                 @ r0 = puntero al píxel, r1 = x, r2 = y
```

Los cuatro sitios del bucle que dio la coordinación son `film_patch.SITIOS_T = (0x438548B0, 0x43854C46,
0x43854FF6, 0x43B098CC)`; la rutina es posición-independiente y cabe en el mismo `ZONA_G18`, así que se
puede enganchar ahí sin tocar la cueva de Film.

## Pruebas (`tests/lut/test_grano_paso.py`, 7 casos, Unicorn incluido)

* **El binario de siempre no cambia**: `sha256(codigo()[0])` = `39979e80…8ce0b3d3`, idéntico al de `HEAD`
  (comprobado también cargando la versión de `HEAD` y comparando). El paquete del 4.28 y su
  `verificacion.json` siguen valiendo.
* **Se añade detrás**: `codigo(True)[0].startswith(codigo(False)[0])`, las cuatro entradas viejas con la
  misma dirección y `ent["grano"] < ZONA_G18[1]`.
* **Intensidad 0 = no-op exacto**: 4 000 píxeles por `grano_paso` y un fotograma de 64×32 ejecutado píxel a
  píxel en Unicorn dan el **mismo sha256** que la entrada.
* **Misma delta en R, G y B** (croma intacto: `R−G` y `G−B` no cambian) y `|d| ≤ 26`.
* **Máquina = modelo**: la rutina compilada y `grano_paso` coinciden en 100 casos (5 píxeles × 5
  coordenadas × 4 intensidades).

## Lo que le toca a SA-13

1. Enganchar la llamada en el bucle de tono (los cuatro sitios) pasando `r0/r1/r2/r3` como arriba.
2. Si su cueva necesita el grano con otra firma, **llamar** a `ent["grano"]` en vez de duplicar la
   aritmética: así hay un solo sitio que mantener y la regresión sigue midiendo lo mismo.

## Aviso de estado del área (no es de este cambio)

Al cerrar esto, `scripts/cfw_ajustes.py` tiene cambios sin commitear de otro agente (id `0x1070205` que no
está en `ID_LIBRES`, y un `scripts/lut/grano_avcam_patch.py` nuevo) y eso rompe
`tests/test_cfw_ajustes.py::test_tabla_ajustes` y la importación de `scripts/gui/verifica_cfw428.py`
(`AttributeError: module 'avcam_dinamico' has no attribute 'BASE'`, ciclo `avcam_dinamico` ↔
`min_ss_patch`). Mis pruebas y `film_patch` no dependen de eso: se importan con `cfw_ajustes` primero.
