# FILM-PB-1 — Escalera WBI: hipótesis cerradas, horneado en el PC y procedimiento determinista

29-11-2026, estático (sin cámara). Continúa la [auditoría del horneado](film-pb-1-wbi-horneado-auditoria-20261129.md)
y cierra su §5. Etiquetas: **MEDIDO** (registros de la cámara), **VERIFICADO** (bytes, código o desensamblado),
**INFERENCIA**.

## 0. Resultado

1. **Aunque la escalera del 4.13/4.14 saliera perfecta, la WBI sellada entraría en bucle.** El intento 1 sí selló.
   Todos sus arranques, también el primero tras meter la batería, mueren en el mismo punto: la primera vista de la
   interfaz (§1.3). El paquete lleva un `image_cmn_169.uxc` reescrito por `--iconos`. Según G111 §7, cada `.uxc`
   reescrito que se ha instalado ha colgado la cámara: 3.92, 3.93 ×2, 3.94 y 3.99.
2. **Hay paquete nuevo: BIS 4.15 = la 4.13 sin `--iconos`** (§4). El `.uxc` es el de Sony y la maquinaria BIS sigue
   intacta. Frente a la 4.13 solo cambian los 5 ficheros de los iconos, y `nflasha3` es idéntica. Está construido y
   verificado, pero no instalado.
3. **La WBI no se puede hornear en el PC.** Se puede retocar una WBI ya sellada, que es lo que hace `--lista`. En la
   escalera, el PC solo puede imitar los peldaños que reescriben la cabecera; los que crean la imagen necesitan la
   cámara (§2).
4. **El procedimiento «100 %» es determinista** (§3):
   - batería llena o adaptador de red;
   - ni SWD, ni USB, ni manos hasta que aparezca la imagen en vivo;
   - un árbol de decisión cerrado sobre la cabecera, que se lee con `reinicia_escalera.py --solo-leer`.
   Los tres fallos de anoche caen en dos causas evitables: el SWD durante un peldaño y la batería.

## 1. Hipótesis cerradas

### 1.1 «Una `prof` se puede reanudar tras perder la RAM»: REFUTADA

- **Medido con tres fotos `prof` y dos generaciones de CFW. Con `RMEM#0` nunca sale una cámara usable:**
  - **28-11 (4.09/4.10):** pasa los drivers, pero la pantalla queda en negro y `ObjCamera` no suspende
    ([traspaso](film-pb-1-traspaso-escalera-camara-20261128.md) §1, filas 6-8).
  - **4.10 (foto `prof` promovida a `WBI1`):** pantalla en negro.
  - **29-11 (4.14):** se cuelga en los drivers (`fusb_o`, `dmac`, `unified drivers`); al menos 7 arranques, con y sin
    SWD o USB.
  - Con `RMEM#27` la misma foto pasa (4.11 y 4.14 a las 02:05).
- **Lo que hay que retener está fuera de la imagen, y no se debe ni a Loader3 ni al kernel (VERIFICADO):**
  - **Loader3, modo 12 + `prof`** (`0xc01f0b8a`): carga la imagen sin mirar `RMEM` (no llama a `0xc01f16e2`). Usa la
    misma configuración de reanudación `0x4000000` que el modo 11. Carga los mismos `idt_cam.bin` y `av-cam.bin`.
    Comparte el mismo final `0xc01f0bd0…0xc01f0cc2`: `0xc01f5afe` tiene la misma entrada para 11 y 12 en su tabla
    `tbb`.
  - **Omisión de ficheros de RAMCFG por RAM retenida** (`c01f2282`, `CFG:skip`): nunca ocurre, porque Backup
    `0xfa0033` vale `0x80021048` en las 55 copias ([R15](../docs/capture/e26-r15-tpzl-custom-fw325.md)).
  - **Kernel:** la imagen guarda `cxd90014_mem_alive=0`, porque `cxd90014_create_warmbootimage` lo pone a 0 antes de
    `do_make_image`. Así que tras la carga `_cxd90014_pm_enter` siempre toma la rama `WARMBOOT` +
    `ssboot_setmode(stat)`, tanto con `RMEM#0` como con `RMEM#27`.
  - **Contenido de la imagen:** cubre el mismo rango físico que la `WBI1` del 4.11 (`0x80021000-0x96830000`). Las
    páginas que cambian son reasignaciones dinámicas, no regiones que falten.
  - **Lo único que distingue los dos casos es el estado que el reposo BIS (`OFF_BY_BIS` 0x27) conserva y un corte
    borra:** periféricos y dominios de potencia, más la DRAM fuera de la imagen. Qué registro concreto es no se puede
    medir sin la cámara, y no cambia el procedimiento: la escalera de Sony nunca corta entre peldaños.
    `upm.ko` y `sleep.S` pasan del paso 0 al 2 en reposo retenido.

### 1.2 «Intento 1: ¿se selló la `WBI1`?»: SÍ (VERIFICADO con registros y código)

- El primer arranque tras meter la batería (`estado-5-1/bt.txt`, `KEY_L#1 RMEM#0 R_REQ#0`) entra en `MODE#11`.
  `chk_ssboot` solo da 11 con `WBI0` o `WBI1`, y `do_make_image` escribe la firma `WBI0` lo último, así que el paso 2
  terminó entero.
- `stat` 3 y 4 son el mismo arranque: `ssboot_setmode` agrupa `SSBOOT_SSBOOT_PRE` con `SSBOOT_SSBOOT`, y Loader3 usa
  el modo 11 en los dos. La única diferencia es que `cxd90014_pm_finish` reescribe la cabecera
  (`WBI0`→`WBI1`, `SSBI Create Completed!`) tras `udif_driver_resume`, a unos 3,1 s, antes de morir a los 5,4 s. Por
  eso el primer arranque, como muy tarde, la selló. Los arranques siguientes no imprimen esa línea entre
  `unified drivers` y `PM: resume of devices complete` (`sigue2/002-002647/kl.txt`), porque ya era `WBI1`.
- **El apagado tras `em_reboot(1)` del paso 2** coincide con la lectura SWD de las 00:19:51-54. Esa lectura vio
  `Suspending console`, es decir, cayó mientras se escribía `WBI0` o se pedía `XRESET_REQ`
  (`cxd90014_reset(1)`). Se hizo con la cfg antigua, que no soltaba `CDBGPWRUPREQ/CSYSPWRUPREQ`.
  - Es la misma firma que a las 01:25:12→01:25:13: una lectura SWD justo después de `Kernel Jump` y luego «APAGADA».
  - El 4.11 hizo la misma petición de reinicio sin SWD y llegó con `R_REQ#1 RMEM#27`.
  - El mecanismo eléctrico es INFERENCIA. La regla «ningún SWD hasta el final» lo hace irrelevante.

### 1.3 «Por qué la WBI del 4.13 entra en bucle»: el `.uxc` de los iconos (VERIFICADO el punto y los bytes)

- **Mismo punto en los cuatro arranques registrados, el primero incluido:**
  - secuencia `E Tr` → `Tc 100` → `SET_PANEL_OUT` → `PIN_NOTIFY`;
  - a los 5,4 s, `WDT:RSTREQ_STAT=0x0` + `kernel BUG at wdt.c:182`, la firma de un aborto en espacio de usuario
    seguido de `em_reboot(0)`.
- **Qué falta comparado con el 4.11:** en su arranque sin SD (`bt-encendio.txt`) el paso siguiente es
  `B Vd 040_viewUnified6.so` → `Lc Layer` / `Lc Layout`, la primera vista que se pinta. Ese arranque llega a
  `Tc 0E3`.
  - Que el 4.13 no tuviera SD no es la causa: el 4.11 sin SD funciona.
  - La RAM tampoco: la `WBI1` del 4.11 arranca con `RMEM#0` (`bt-bateria.txt`).
- **`image_cmn_169.uxc` en el tar 4.13:** 25 248 512 B, SHA-256 `879daacc…`, frente al de Sony: 25 204 848 B,
  SHA-256 `3eb42cd4…`.
  - G111 §7 lo registra: todas las builds que lo reescriben han fallado en la cámara (3.92 no enciende, 3.93 ×2 en
    bucle al arrancar, 3.94 en bucle al abrir Fn, 3.99 no arranca). Ninguna de las que lo dejan de fábrica ha fallado.
  - Cuál de los registros del `.uxc` revienta el LDEC sigue siendo CAM-394, que no hace falta para la escalera.
- **Qué contiene exactamente el cambio de iconos (VERIFICADO, `uxc_imagenes`):**
  - La cabecera y la tabla de ranuras (7320, `base 0x3940`) son iguales a las de Sony.
  - Los 5 947 registros nativos tienen campos y datos idénticos byte a byte.
  - Solo hay 50 registros nuevos, `0xd0ff`… (LZPT `0xF0` de nuestro codificador, que no reproduce a Sony: G111 §7).
  - Además cambian las propiedades de icono: `viewUnified2` (19 B), `viewUnified4` (20 B), `viewUnified7` (4 B) y
    `CautionConfig` (48 787 B), todas del mismo tamaño.
  - El 4.15 quita **todo** eso a la vez. Sea cual sea la pieza concreta, la escalera del 4.15 no la lleva.

## 2. ¿Se puede hornear en el PC?

| Peldaño | Qué escribe | ¿En el PC? |
|---|---|---|
| 0 `CREATE_MINSSBI` | imagen nueva (`prof`): RAM viva de un arranque en frío BIS, con 402 hilos, drivers suspendidos y `cp_backup` del core AV hecho por LIRO | **No.** Es el estado de la cámara real. En un emulador saldría el estado del periférico emulado, que no reanuda en el hardware. Volcar la RAM por SWD en ese instante es justo lo que cuelga la cámara (§1.2), y en ese instante el kernel ya escribe la imagen solo |
| 1 `PROFILE` | solo cabecera (`0x0C`: `a4`→`ac`) y `/log/ssbi_prof.bin` | La cabecera sí (`escalera.py --paso`), pero reanudar la `prof` sigue pidiendo la RAM retenida (§1.1): no se gana nada |
| 2 `CREATE_OPTSSBI` | imagen nueva (`WBI0`) tras perfilar | **No**, por la misma razón que el peldaño 0 |
| 3 `SSBOOT_PRE` | solo cabecera (`WBI0`→`WBI1`, `0x0C`: `b4`→`bc`) | Sí, pero sobra: la cámara lo hace sola, incluso con `RMEM#0` (28-11 09:38, intento 1) |

La vía PC que existe es **`--lista`** (`scripts/wbi/wbi_parche.py`). Parte de una `WBI1` sellada y auditada y sustituye:
- las páginas por contenido;
- las páginas mapeadas, con sus reubicaciones aditivas;
- el TOC TPZL.

Está probada en el 4.12. Se niega cuando un fichero cambia de tamaño, porque los inodos y los VMA de la foto guardan el
tamaño viejo, o cuando cambian kernel, initrd o módulos. El 4.15 cambia 31 ficheros de `/usr` respecto al 4.11, así que
hace falta **una** escalera. Después, todo cambio del mismo tamaño se hornea en el PC con `--lista -` sobre la base
nueva, sin volver a la escalera.

## 3. Procedimiento determinista

1. **Paquete:** BIS 4.15 (§4), no 4.13/4.14. Antes de instalarlo,
   `.venv/bin/python analysis/wbi-bis-413/verifica_413.py <firmware.tar>` debe terminar en `OK`; ahora rechaza un
   `.uxc` reescrito.
2. **Preparar:**
   - R48 + instalación, o `reinicia_escalera.py` si ya está instalado: escribe `invl` (MD5 `d8ab2402…`, el mismo en
     4.11/4.13/4.14/4.15) y borra `/setting/init_bk.bak`.
   - Batería al 100 %, o adaptador de red con batería ficticia, para quitar la única causa que no depende del
     operador.
   - Sin SD ni apps.
3. **Escalera:** encender y **no tocar nada**: ni SWD (tampoco «solo mirar»), ni el cable USB, ni el interruptor.
   - Los apagados, los reinicios y el LED son normales.
   - Ha terminado cuando la pantalla muestra la imagen en vivo: ese es el arranque `MODE#11` que sella.
4. **Si a los 15 min no hay imagen en vivo:** R48 y `python -u scripts/cam/reinicia_escalera.py <repo> <tar> --solo-leer`.
   Lee el sector 0 y responde:

   | Cabecera | Qué pasó | Qué hacer |
   |---|---|---|
   | `invl` | no empezó o se reinició sola | encender y repetir el paso 3 |
   | `prof` (`a4` o `ac`) | se perdió la RAM entre peldaños | `reinicia_escalera.py` (reescribe `invl`) y repetir 2-3 |
   | `WBI0` | falta el sellado | encender: se sella sola |
   | `WBI1` | sellada | ir al paso 5 |

5. **Comprobación:**
   - volcar `nflasha5` (`ushell_pull_part.py`);
   - `mapa_wbi.py`, añadiendo la fuente: `stat=2`, `2/3/2/2`, `memclr=1`;
   - `audita_wbi` sin fallos;
   - `dmm_en_wbi.py`: `0xA00000` ×7 y `0xAF000` ×2;
   - registrar la nueva base en `wbi_parche.py`.

   Solo después, si hace falta, `--lista -` para cambios del mismo tamaño.

No queda ningún estado de la escalera sin acción definida. El único que obliga a repetir es una `prof` en cabecera, y se
recupera sin reinstalar.

## 4. Artefactos

| Qué | Dónde / huella |
|---|---|
| Build Film/PP sin iconos | `build_cfw_film.py build/cfw_film415 --version 4.15 --funciones pp,film,exfine`; tar `f672fc8b…`, DAT `6abbc174…` |
| Paquete BIS 4.15 | `build_package_wbi_propio.py --bis-cfw build/cfw_film415/pkg-4.15/firmware.tar build/wbi_propio/candidato-bis-415 4.15`; DAT `e578d9f4…` |
| Verificación | `verifica_413.py`: 4.15 `OK` (`.uxc` = Sony, `im.elf` = Sony, modo 12, guarda BIS, `OFF_BY_BIS`); 4.13 falla en el `.uxc` |
| Diferencias 4.13→4.15 | `/usr`: `CautionConfig.so`, `viewUnified2/4/7.so` (propiedades de icono) e `image_cmn_169.uxc`; `nflasha3` idéntica |
| Estado sin escribir | `scripts/cam/reinicia_escalera.py --solo-leer` (tabla `ESTADOS` con autocomprobación) |

## 5. Límites

- Nada se ha ejecutado en la cámara. El 4.15 está construido y verificado en estático, pero no instalado.
- §1.1: el registro o periférico concreto que conserva el reposo BIS no está identificado. Está acotado por exclusión:
  no es Loader3, ni la ruta del kernel, ni el rango de la imagen.
- §1.2: que el SWD provocara el apagado tras `em_reboot(1)` es INFERENCIA por coincidencia temporal (dos casos). La
  regla del paso 3 la vuelve irrelevante.
- §1.3: la causa encaja con 5 builds anteriores y con el punto exacto del fallo. La prueba directa es el 4.15: si la
  `WBI` sellada pasa de `PIN_NOTIFY` a `Vd 040` y a `Tc 0E3`, queda medido.
- Los iconos de Film/PP (ICON-1, CAM-394) quedan fuera hasta que un `.uxc` reescrito arranque en frío como único cambio.
