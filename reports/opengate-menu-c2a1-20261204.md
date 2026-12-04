# OpenGate seleccionable en el menú del CFW: la vía medida C2 + A1 (04-12-2026)

**Estado: implementado en el paquete y verificado por bytes; el efecto (modo de lectura del sensor) demostrado en el emulador
escribiendo la RAM de la cámara emulada; la grabación real, el desqueeze y el campo ganado no se han medido y no se pueden medir
sin cámara.** Se entrega la vía que el proyecto externo `nathan-real/sony-a6000-open-gate` **probó en la cámara** (C2 + A1); la
vía «B» (ventana de 1996×1324 en 24p) **no se entrega**: allí congela el live view.

## 1. Qué hace el ajuste

Fila **«OpenGate»** con `Off` / `On` en la carpeta **«CFW»** de Ajustes personalizados. Guarda **1 B** en el Backup, en el id
`0x107021B`. Con `On`, `av-cam`:

| Cambio | Dirección | De fábrica | Con OpenGate | Qué consigue |
|---|---|---|---|---|
| **A1** — rama de aspecto | tabla del `tbb` de `0x4354ab06`, entrada 0 en `0x4354ab0a` | `0x21` (cuerpo `0x4354ab4c`, 16:9) | cuerpo `0x4354ab40` (el del 3:2) | que la salida 16:9 use el recorte 3:2 |
| **C2** — modo de sensor | lectura del byte de anulación de Sony `0x43e95a03` en `0x437937c2` | el byte (0) | **3** | que el sensor lea en el modo `0x03` (`2000×800`, altura 3:2 completa, binning 5) |

Medido **en la cámara** por el proyecto externo (mismo `av-cam.bin` 3.21, SHA-256 `b60c845c…e56bb9`, el de este repo):
A1 sola deja 1996×1122 en 1686×1124; C2 sola da 1727×675; **las dos dan 1727×800, 3:2**, y se grabó un clip de
**1920×1080 a 29,97p** (270/270 cuadros, ~48 Mb/s) que decodifica. La imagen sale **comprimida en horizontal**: en post se
descomprime a **~1620×1080**. El campo ganado (~18 %) y la nitidez **no** se midieron allí, y aquí tampoco.

**No se toca el codificador**: la salida sigue siendo 1920×1080. Eso es lo que hace esta vía barata: no hay raster nuevo, ni
perfil, ni búfer que ajustar (frente a la vía de G113, que pedía `1440×960` y movía el alto de camcore).

## 2. Cómo se hace seleccionable (y en Off queda como de fábrica)

Los dos bytes están en `rodata`/`.text`, así que no se pueden escribir «a veces». Se convierten en **dos ganchos a cuevas de
`ZONA_G18`** que leen el byte del ajuste con `Backup_read` (`0x435613b0`, el mismo que usa av-cam al arrancar para EFCS):

| Gancho | Bytes | Destino | Tamaño |
|---|---|---|---|
| `0x4354ab06` (`tbb [pc, r3]` del aspecto) | `df e8 03 f0` → `b.w 0x43fb8580` | cueva A1 | 164 B |
| `0x437937c2` (`ldrb.w r3,[r5,#0xb3]`) | `95 f8 b3 30` → `bl 0x43fb8640` | cueva C2 | 76 B |

- **Cueva A1** despacha los seis casos del `tbb` a sus cuerpos originales (`0x4354ab4c`, `5c`, `40`, `6a`, `7c`, `8e`) y sólo
  cambia el caso 0: con el ajuste en `On` va al cuerpo del 3:2, con `Off` al de 16:9. Los seis cuerpos fijan ellos mismos
  r0–r3 y lr, así que la cueva puede destruirlos (el `tbb` original tampoco conservaba nada). Los saltos son `movw/movt`+`bx`,
  sin ambigüedad de codificación.
- **Cueva C2** lee el byte de anulación como Sony y, con el ajuste en `On`, devuelve 3 en `r3`; la celda `0x43e95a03` del
  firmware **sigue valiendo 0** (no se escribe nada en ella).
- Las dos cuevas viven en `ZONA_G18` (`0x43fb8580` y `0x43fb8640`), por encima de Film (≤ `0x43fb8150`), ISO (`0x43fb8280`…),
  NR (`0x43fb8380`…`0x43fb8480`) y Focus Bracket (`0x43fb8160`…`0x43fb8240`), y por debajo de la LUT (`0x43fb8800`). Cero
  solapes, comprobado por el verificador (§4).
- **Off = fábrica**: el gancho de A1 despacha al cuerpo original y el de C2 devuelve el byte tal cual. Eso está medido en
  Unicorn sobre los bytes reales (§3), no en la cámara.

## 3. Id de Backup: `0x107021B` (barrido G56 §2)

El hueco de g56 está agotado: `ID_LIBRES` (10), `ID_LIBRES_2` (2) y `0x107021A` (Grano, G123) están tomados. Barrido nuevo con
`scripts/gui/og_backup_id.py` sobre el `Backup.bin` de la cámara (`build/g57-f2/ajuste/Backup.bin`, 852 647 B, 16 102
propiedades) y sobre los dos `/usr` completos (3.21 y 4.25) más `av-cam.bin`:

| id | 1 B = 0 en el volcado | literales de 32 bits | id de PP | ¿sirve? |
|---|---|---|---|---|
| **`0x107021B`** | **sí** | **0** | **no** | **sí** |
| `0x107021C`…`0x107021F` | — | 0 | **sí** | no: son ids de Picture Profile |
| `0x1070220` | — | 4 (tres `.uxc` y `av-cam` `0x2d68a4`) | no | no |
| `0x1070221`…`0x1070225` | — | 1–2 (`av-cam`, iconos) | no | no |
| `0x1070226`+ | — | 0–1 | **sí** | no |

Hallazgo de paso: **el espacio de ids de PP llega hasta `0x107021C`–`0x107021F`**, cosa que no se sabía (G107 sólo había
comprobado los 341 de `analysis/gui/isp/pp_ids.json`, y estos están fuera de esa lista pero siguen siendo de PP).
Segunda comprobación, independiente: en el `Backup` de la **cámara emulada** (NAND sellada, `build/emu/OG125/sellada/`)
`0x107021B` y `0x107021A` devuelven **1 B = `00`**.

## 4. Build y verificación por bytes

```
$P scripts/gui/build_cfw_film.py build/cfw428-og --version 4.28 --funciones film,pp,exfine,nr,fb,og --iconos --serie-fb
$P scripts/gui/reempaqueta_cfw.py build/cfw425/firmware.tar build/cfw428-og/pkg-4.28/firmware.tar build/cfw428-og-final 4.28
$P scripts/gui/verifica_cfw428.py build/cfw428-og-final/firmware.tar --funciones film,pp,exfine,nr,fb,og \
     --reconstruye --dat build/cfw428-og-final/package-4.28/firmware_packed.dat
```

| Pieza | SHA-256 |
|---|---|
| `build/cfw428-og/pkg-4.28/firmware.tar` (base 3.80) | `39b122a263636f14bf95d1cda8937a0db83966f16ec0f1f5f0b467714a95889d` |
| `build/cfw428-og-final/firmware.tar` (reempaquetado sobre el 4.27) | `a63f89975383f0387dfec8570ccc29daa794341540825c653c96f366608542aa` |
| `build/cfw428-og-final/package-4.28/firmware_packed.dat` | `e7e72820d7ffbe8c80de48e4769804409ce95449e6e6cedcbe64fa6a0e03d35a` |

`verifica_cfw428` con `--funciones …,og` y `--reconstruye`: **`todo_ok`, cero fallos**. Lo que comprueba de este cambio:

- `avcam.opengate_sitios` = los dos ganchos `parcheado`; `avcam.opengate_cuevas` = las dos cuevas `escrita`;
  `avcam.opengate_coherente`, `…cuevas_en_zona_g18` y `…sin_solape` (con Film, NR y las dos de Focus Bracket) **true**;
- `avcam.pipeline_igual_al_comando` y `avcam.bytes_en_el_paquete`: el `av-cam` del paquete es exactamente el del comando;
- `avcam.sin_solapes` ahora incluye el conjunto de bytes del OpenGate en la comprobación de solapes (antes no lo miraba);
- `miembros_previstos` = `nflasha3`, `nflasha15` y `part_image.sum`; `sumas_ok`; `libObj.serie`; `uxc.ok`;
  `usr.solo_lo_previsto`; `reconstruye.iguales`; `dat.igual_al_tar`.

La fila del menú sólo entra con `--funciones og` (sin `og`, `menu_film` no la escribe y una prueba lo fija): el 4.28
entregado sigue sin opengate (`avcam.sin_opengate: true`) y sus bytes no cambian.

## 5. Emulador: lo que se ha demostrado y lo que no

### 5.1 Lo que no se pudo: montar el paquete

`completa.py nand` con nuestro `.dat` produce una NAND que **no llega a live view**: el cargador reanuda el WBI del volcado
(`LD3: Load Image WBI1 MODE#11 (RMEM lost): 1164 sections, 0xa4fc000 bytes`) y la pantalla se queda negra; una NAND sellada
para *otro* `/usr` no sirve. Volver a sellar es justo lo que está bloqueado desde las 22:45 (escalera BIS: `"sellada": false`)
y no se ha gastado emulador en ello. Consecuencia: **la fila del menú no se ha visto en el emulador**; se sostiene con los
bytes del paquete (§4), el descriptor «solo respaldo» de g56 (ya medido en el emulador para otros ajustes), el id demostrado
(§3) y la prueba Unicorn del ajuste (§6). El shell del invitado tampoco aparece en esta NAND (al reanudar el WBI la consola
del snapshot no es `ttyAM1`).

### 5.2 Lo que sí: el efecto, en RAM, sobre la cámara que corre

Con la NAND **sellada** (`build/emu425/escalera/escalera.nand`) se leen y escriben direcciones físicas por el **stub de GDB**
de QEMU (`-gdb`, `Qqemu.PhyMemMode:1`, paquetes `m`/`M`), que es el mismo mecanismo (escritura por `/dev/mem`) que el proyecto
externo usó en la cámara real. Guion: `analysis/opengate/sesion_ram.py`; datos: `build/emu/OG125/ram2/sesion-ram.json`.

| Medida | Antes | `On` | `Off` | Tras reinicio |
|---|---|---|---|---|
| imagen de `av-cam` en `0x83541000` | `0a0000ea 4f52494c` (es la del paquete) | — | — | — |
| ganchos `0x4354ab06` / `0x437937c2` | `dfe803f0` / `95f8b330` | `6df23b9d` / `24f01ddf` (los del paquete) | — | `dfe803f0` / `95f8b330` |
| cuevas `0x43fb8580` / `0x43fb8640` | ceros | escritas, releídas iguales | — | ceros |
| byte del ajuste (`0x107021B`, en RAM `0x82f541a5`) | `00` | **`01`** | `00` | `00` |
| **modo de lectura del sensor** (`[0x43e99210]` → `0x43e9baec`, valor en `0x43e9bb30`) | **`0x01`** | **`0x03`** | `0x03` | **`0x01`** |
| rectángulo (`0x43f7bed0`/`0x43f7bce0`) | 1728×570, recorte 1727×570 | igual | igual | igual |

Lectura: con el byte del ajuste a **1** —el que escribirá la fila del menú— el modo de lectura que publica `av-cam` pasa de
`0x01` (Live View de foto) a **`0x03`**, que es *el* modo del OpenGate (`2000×800`, 3:2 completo del sensor): el gancho C2
funciona sobre el código real. Al devolver el byte a 0 la celda sigue en `0x03` **hasta el próximo cálculo del modo** (es
pegajosa: abrir y cerrar el menú no la recalcula) y vuelve a **`0x01`** tras apagar y encender, con los ganchos ya de fábrica.
`dmesg`: cero `assert`/`BUG`/`wdt`/`ResourceManager`. Todo el parche se devolvió a sus bytes originales al final (releído).

**Lo que el emulador no tiene es el camino de vídeo**: la tecla MOVIE (`r`) deja en la SD sólo el andamiaje
`PRIVATE/AVCHD/…` y `PRIVATE/M4ROOT/…`, sin clip; el rectángulo de recorte no se recalcula (1728×570 en los dos estados). Por
eso la geometría efectiva de vídeo (1727×800) es dato **del proyecto externo en la cámara**, no medido aquí.

## 6. Pruebas

`tests/test_opengate_menu.py` (11, Unicorn sobre los bytes reales de `av-cam.bin`):

- idempotencia y que el parche toca **sólo** los dos ganchos y las dos cuevas;
- **Off**: los seis índices del `tbb` van a sus seis cuerpos de fábrica y el byte de Sony se lee tal cual (0 y 7);
- **On**: el índice 0 (16:9) va al cuerpo del 3:2 (`0x4354ab40`), los otros cinco no cambian, y el modo de sensor pasa a **3**
  sin escribir la celda de Sony;
- la imagen sin parchear no tiene cueva (regresión: si alguien revierte el gancho, la prueba cae);
- el id `0x107021B` pasa el barrido y los cinco siguientes **no**; las cuevas llevan `movw/movt` con ese id; la fila sólo
  aparece con `og`, y sus opciones son `Off`/`On` = 0/1.

`tests/test_g113_opengate.py` (8) sigue en verde contra `apply_fijo` —la vía `1440×960`—, que **no se construye**.

## 7. Lo que falta, y el riesgo

1. **En cámara**: que el clip salga 3:2 (1727×800 → 1920×1080), que el desqueeze a ~1620×1080 reconstruya el píxel cuadrado y
   cuánto campo se gana. Requiere instalar el paquete (autorización de flasheo) y un clip de prueba.
2. **Menú en emulador**: hace falta una NAND con nuestro `/usr` **sellada** (escalera BIS, hoy rota) o un arranque en frío que
   el cargador acepte.
3. **Riesgo aceptado**: con el ajuste en `On` y el sensor en modo `0x03`, el Live View y la foto usan ese modo de lectura (Sony
   lo permite: es su propia anulación). No se ha medido si la foto sale igual; en la cámara lo que se probó fue vídeo 30p.
4. **Riesgo de la fila**: es un id **no probado en cámara** (criterio negativo del barrido: sin literal). El primer test físico
   debe comprobar que el byte persiste y no pisa nada, como el resto de ajustes del CFW.

## 8. Límites

- No se ha instalado ni flasheado nada; la cámara no se ha tocado.
- La grabación real, el desqueeze y el campo ganado son datos **del proyecto externo** (una cámara, firmware 3.21, NTSC); este
  informe **no** los ha reproducido.
- El rectángulo 1728×570 del emulador es el del Live View, **no** el de vídeo (no hay pipeline de vídeo en el emulador).
- El barrido de ids es un criterio **negativo**: no descarta que un código alcance `0x107021B` como `base + índice`.
- La vía «B» (altura completa 1996×1324 en 24p) **no se entrega**: el proyecto externo la documenta como congelación del live
  view con sólo +8 líneas.

## 9. Evidencia

- Bytes y cuevas: `scripts/gui/og_avcam_patch.py` (`sitios()`, `cuevas()`, `apply_bytes()`).
- Id: `scripts/gui/og_backup_id.py`, `scripts/cfw_ajustes.py` (`ID_OPEN_GATE`).
- Menú: `scripts/gui/build_cfw_film.py` (`menu_film(..., og=True)`), `tests/test_opengate_menu.py`.
- Verificación: `scripts/gui/verifica_cfw428.py` (`opengate_checks`, `--funciones`), `build/cfw428-og-final/verifica.json`.
- Emulador: `analysis/opengate/{arranque,sesion_ram,gdbmem,ram}.py`,
  `build/emu/OG125/ram2/sesion-ram.json` y capturas `build/emu/OG125/ram2/0*.png`;
  lectura de la NAND sellada en `build/emu/OG125/sellada/arranque.json`.
- Fuente de la vía: `nathan-real/sony-a6000-open-gate` (MIT), `FINDINGS.md` §1–§7 y `SAFETY.md`.
