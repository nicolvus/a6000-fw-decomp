# CFW 4.35 — Focus Bracket: la propiedad `0x109`, la cueva del parche y la serie de N tomas en la máquina completa

9 de diciembre de 2026, sesión I. Sin cámara física. QEMU de máquina completa
(`/home/nicolas/Documents/a6000/work/auditoria-427-codex/scripts/emu/{completa,api}.py`), NAND sellada de la
4.34 copiada (`build/emu434/fb435a/camara.nand`), API de control y `gdbstub`. Continúa
[focus-bracket-serie-emu-20261209.md](focus-bracket-serie-emu-20261209.md) y
[focus-bracket-puerta-0x109-20261209.md](focus-bracket-puerta-0x109-20261209.md). Cierra tres preguntas de
[PENDIENTES](../docs/PENDIENTES.md) `FOCUS-BRACKET-EMU` y dos filas de `DIVERGENCIAS` (D-43u, D-43v) y abre D-43w.

## 0. Resumen en cinco líneas

1. **`0x109` no vale 1 en ninguna parte**: los cinco sitios que la escriben en `libScalarDaemon.so` lo hacen con
   **0**, y el barrido de los **376** `movw #0x109` del `/usr` no añade ningún productor de 1 (§1). La lectura «1»
   del informe del 4.32 no era una lectura del invitado: era una dirección **física** leída como si fuese virtual (§2).
2. Por tanto **no hay divergencia del emulador que corregir** en la puerta, y **no hay que mover el gancho** a otra
   ruta: `0x3100:0x750a` solo se emite desde `libObj` (`0x67B4B0`) y sus llamantes de disparo son `0x67DD50/58` (§1.3).
3. **D-43v no era «la imagen no es lineal»**: `libObj.so` tiene **un** `PT_LOAD` ejecutable con `p_vaddr == p_offset`
   que cubre los tres sitios y la cueva, así que la rama relativa llega con cualquier base (§3). Lo que sí había era
   una cueva a 4,3 MB de los sitios y una instrumentación que no podía verla (§2).
4. Aun así el parche se **endurece**: la cueva pasa de `0x264ED8` a `0x680BF0` (la función muerta más cercana, a
   +0x2E98 del disparo y +0x12C9A del rearme), con `comprueba_ramas()` como puerta de calidad y **dos contadores
   monótonos en la celda** para poder contar los impactos desde fuera (§4, §5).
5. La serie de 3 tomas con paso Grueso se mide en QEMU con la build **4.35** instalada por USB (§6).

## 1. RE de `0x109` (`PARAMID_STS_SPINAL`): quién la pone a 1 y quién a 0

Todo contra el `/usr` de la 3.21 (`firmware/extracted/fw321/.../nflasha15_unpacked_unpacked`), que es idéntico al del
4.34/4.35 en estos bytes. La herramienta y la tabla están en `scripts/g57/propiedad_109.py` y las pruebas en
`tests/g57/test_focus_bracket_109.py` (4 casos, bytes clavados).

| Sitio (`libScalarDaemon.so`) | Instrucción clave | Qué hace con `0x109` | Valor |
|---|---|---|---|
| `0xE35F4` | `mov r2, r5` + `blx 0xD1F68` + `issueEvent(3,6)` | publica el id con un búfer a cero | **0** |
| `0xE3636` | igual + `issueEvent(3,5)` | publica | **0** |
| `0xE3676` | `mov r2, r5` + `blx 0xD1F68` (`captureStop`) | publica | **0** |
| `0xE36FE` | igual + `movw r1,#0x12ED` + `issueEvent(3,7)` (**`captureStart`**) | publica | **0** |
| `0xF2348` | `movs r2, #0` + `blx 0xD08FC` | alta del id con valor 0 | **0** |
| `0xF37A4`, `0x11FCF2` | `blx 0xCBE38`, `blx 0xD1590` | lectores | — |
| `0xFFFCE`, `0x102B86` | `cmp r6, 0x109` / `cmp r0, 0x109` | **despacho por id de un mensaje** | — |

Barrido completo del `/usr` (376 `movw #0x109`): `libObj.so` 141, `libmpr.so` 85, `viewUnified2.so` 38 (constantes que
no son `0x109` de la `ParamList`), `libScalarDaemon.so` 9 (las de la tabla) y el resto repartido en ≤7 por fichero
(`scripts/g57/propiedad_109.py`, salida completa en §8). **Ningún fichero del `/usr` escribe `0x109` con 1.**

### 1.1 Lo que este método no descarta (NO_VERIFICADO)

Los dos sitios de **despacho** (`0xFFFCE`, `0x102B86`) leen el id de un mensaje, no de un inmediato: un proceso que
mandara `id = 0x109, valor = 1` por la cola no aparecería en el barrido. Lo mismo vale para un valor persistido que
se copiara al arrancar. Por eso el valor **en la cámara** sigue NO_VERIFICADO: no hay en `analysis/camera-dumps/`
ninguna lectura de la `ParameterStorage` de `ScalarDaemon`, y el dato exacto que falta es

> con la cámara en marcha, leer **una vez** la `ParamList` `0x109` en el instante de pulsar S2 (o volcar la
> `ParameterStorage` completa en reposo y justo después de un disparo), con autodisparador y sin él.

Lo que sí está cerrado por bytes es la **consecuencia**: en la cámara `captureStart` publica 0 e inmediatamente pide
el evento `(3,7)` (`0xE36FE…0xE3708`), así que el portón `bl 0x42AC00(lista, 0x109, &v)` de `pvt_ActionExeCaptureStart`
lee 0 y pasa. Con 0 llega a `0x67DD50/58` (los dos sitios que engancha la serie); con 1 registraría «CapStart»
(línea `0x174`) y volvería, que es exactamente lo que describe el informe del 4.32.

## 2. ¿`0x109 = 1` es divergencia del emulador? No: era una lectura física

El `gdbstub` de este QEMU **no traduce por las tablas del proceso**: las lecturas van por el mapeo plano de la CPU
seleccionada, `VA = PA − 0x40000000`. Medido en `build/emu434/fb435a` (`herramientas/lee.gdb`), en la misma parada:

| VA leída | Bytes | PA 0x884… | Qué es |
|---|---|---|---|
| `0x48448bf0` | `04f1b806 28464ff4 …` | `0x88448bf0` = **los mismos bytes** | la ventana plana coincide |
| `0x47dcb000` | `00000000 …` | `0x87dcb000` | no hay cabecera ELF: **no es la base de ningún módulo** |
| `0x4802fed8` | `00000000 …` | `0x8802fed8` | ahí no hay cueva ni rodata «de otro módulo»: no hay página |
| `0x484c5322` | `pvt_` | `0x884c5322` | la cadena **sí** está (una copia residente) |

Con eso, las dos «bases» de D-43f/D-43v (`0x47DCB000` y `0x493CB000`) no son bases de mapeo: son
`PA − offset` de dos copias residentes distintas, y `VA − 0x40000000` como dirección física **no** es la dirección
virtual del proceso. De ahí salían (a) la lectura «`0x109` = 1», (b) «la cueva cae en rodata» y (c) «el portón no se
ejecuta». Las tres son artefactos de la misma premisa, no medidas del invitado. Fila nueva **D-43w** (NO_DIVERGENCIA)
y corrección de **D-43u** en `docs/emu/DIVERGENCIAS.md`.

La prueba de que el modelo **no** pone 1 en ningún sitio: el valor no aparece en la RAM del invitado como
`ParamList` (no hay escritor en `/usr`) y el portón, ejecutado en Unicorn sobre sus bytes reales, acepta 0 y rechaza 1
y ≥2 (`tests/g57/test_focus_bracket_puerta.py`, 10 casos). No se toca el modelo.

## 3. D-43v: la rama relativa y la cueva (bytes, no suposiciones)

`readelf -lW` del `libObj.so` de la 3.21 (idéntico al del 4.34 en estos bytes):

```
Program Headers:
  Type    Offset   VirtAddr   PhysAddr   FileSiz MemSiz  Flg Align
  LOAD    0x000000 0x00000000 0x00000000 0xfca5a4 0xfca5a4 R E 0x8000   <- .text, .rodata
  LOAD    0xfca5a4 0x00fd25a4 0x00fd25a4 0x0d6304 0x11062c RW  0x8000
```

Los tres sitios (`0x67DD50`, `0x67DD58`, `0x66DF4E`) y la cueva (`0x264ED8` o `0x680BF0`) están **en el mismo
`PT_LOAD`**, y ese segmento tiene `p_vaddr == p_offset`: un `bl` calculado con desplazamientos de fichero vale en
cualquier base, porque `VA(destino) − VA(sitio) = offset(destino) − offset(sitio)`. Es decir, **la premisa «la
imagen no es lineal, así que la rama no llega» no se sostiene**; lo que no era lineal era la relación entre la
dirección virtual y la física (páginas residentes por demanda), que no afecta a la rama.

Comprobación ejecutable de ese criterio, nueva: `hueco_libobj.py` (segmentos `PT_LOAD`, `.ARM.exidx` para los
inicios de función, barrido de ramas y de literales) y `focus_bracket_serie.comprueba_ramas()`, que **rechaza**
entregar una imagen si (a) una rama no decodifica a su cueva, (b) sitio y cueva no están en el mismo segmento o
(c) el segmento no tiene `vaddr == offset`. `apply_bytes()` la llama al final.

### 3.1 El endurecimiento que sí se aplica

Aunque la rama fuese correcta, la cueva estaba a **4,3 MB** de los sitios y eso obliga a que el cargador tenga mapeado
de una pieza un segmento de 16 MB. Se mueve a `0x680BF0`, la función muerta más cercana (`0x680BE8`, 960 B, **sin
ramas entrantes ni literal con su dirección**; `scripts/g57/hueco_libobj.py --cerca 0x67DD50`):

| Distancia | Antes (`0x264ED8`) | Ahora (`0x680BF0`) |
|---|---|---|
| al disparo `0x67DD50` | `0x41AE7C` (4,3 MB) | `0x2E98` (3 páginas) |
| al rearme `0x66DF4E` | `0x42AD8A` | `0x12C9A` (30 páginas) |

Regresión: `test_cueva_en_la_misma_ventana_que_los_dos_sitios` (cota 128 KiB; los dos sitios distan 0xFE02, así que no
cabe pedir menos), `test_cueva_en_el_mismo_segmento_pt_load_que_los_sitios`,
`test_comprueba_ramas_rechaza_una_cueva_en_otro_segmento` y `test_la_cueva_no_pisa_ninguna_funcion_referenciada`.
**Estas cuatro pruebas fallaban con la cueva vieja** (la primera por distancia; las otras dos de `comprueba_ramas`
porque la función no existía y la de la función muerta porque `0x2648D8` no es la más cercana).

## 4. La celda y los contadores de impacto (para poder contarlos desde fuera)

La celda del `.bss` (cola de página, `0x10E2C20`) pasa a tener cuatro palabras:

| Offset | Contenido |
|---|---|
| `+0` | tomas hechas de la serie en curso |
| `+4` | N de la serie (0 = ninguna) |
| `+8` | **impactos en `cueva_serie`** (monótono) |
| `+12` | **fines de toma** (monótono) |

Con eso, un pulso deja en RAM `[0, 3, 1, 3]` al terminar la serie y `[1, 3, 1, 2]` en mitad, y
`scripts/emu_pruebas/impactos_cueva.py` los encuentra barriendo la DDR sin puntos de ruptura (que en este QEMU solo
se insertan en la CPU seleccionada, `gdbstub/gdbstub.c:1164`). Es la medida de «la rama llegó a la cueva».

## 5. Pruebas

```
python3 -m pytest tests/g57 -q        # 55 passed  (incluye las 5 nuevas de D-43v y las 4 de 0x109)
ruff check scripts/g57 tests/g57 scripts/emu_pruebas/{radar_libobj,impactos_cueva,wbi_mapa}.py   # All checks passed
```

## 6. QEMU: la build 4.35 se instala y sella; el primer arranque se queda en el diálogo de fecha

**Lo que sí quedó medido.** El paquete 4.35 (`build/cfw435/final/package-4.35/firmware_packed.dat`, DAT
`a9f1e29e44206fd3e731e2039f33cb62670bad2291c820e5c405f03dc3ecc474`) se instaló **por el cable USB virtual con el
actualizador de Sony** (`3.21 → 4.35`, `Writing firmware` 5…100 %, `Done`) y la escalera BIS lo selló en QEMU:

```
build/emu435/usb/escalera.json
 {"sellada": true, "corte": "sellada", …, "devinfo": "camara", "devinfo_fiel": true}
 pasos: power-on OFF_BY_BIS → prof MODE#12 → OFF_BY_BIS → prof MODE#12 → WBI0 MODE#11
```

Es decir: la cadena de empaquetado (cueva nueva incluida) **no rompe la instalación ni el sellado**.

**Lo que no se pudo medir.** El **primer arranque** de esa NAND recién sellada se queda en el aviso de primera vez
«Ajustar area/fecha/hora. / Cancelar / < Seleccionar @ Intro» y el *userland* se queda en reposo: `R15 = 0x40049E9C`
(la tarea de reposo) con el anillo de `klog` parado en `[18.64] mmca10: p1`, la firma de pantalla **sin cambiar**
(`b08bd624cb2a561a`) y ninguna de las teclas del asistente (`ret`, `down`, `m`, `spc`, `bracket_left`) ni el latido
mueven la pantalla (`build/emu434/fb435b/{pantalla.png,dlg.png,srv.log,vm/qemu.log}`,
`dialogo-primer-arranque-435.png`). Sin pantalla de disparo el modelo no inyecta `S2REQ`, así que **la serie no se
pudo disparar en esta sesión** y no hay serie de 3 tomas que enseñar: queda como el bloqueo de abajo.

Por qué la 4.34 sí llegaba (medido hoy en `build/emu434/fb435a`): su NAND sellada **ya tenía el reloj y el aviso
pasados** (el diálogo se aceptó en el arranque del 08-12 y el `WBI1` guardó ese estado); la 4.35 se selló desde la
NAND de fábrica 3.21, cuyo reloj está en `2014-01-01` (`qemu.log`, `sub-micro RTC set to 2014-01-01`), y el aviso
reaparece en cada arranque. El modelo no toma las teclas en ese estado (fila nueva **D-43x**).

**Siguiente paso exacto (una sola corrida).** Repetir el sellado **encima de una NAND con el reloj ya puesto**
(`build/emu434/usb/escalera.nand`, que arranca a la pantalla de disparo) en vez de la de fábrica:

```sh
completa.py escalera build/cfw435/final/package-4.35/firmware_packed.dat build/emu435/usb2 --usb \
    --dump build/emu434/usb/escalera.nand
```

y con esa NAND: `fb_qemu.py arranca fb435c --nand build/emu435/usb2/escalera.nand`, `ajuste 0x107020E 01`,
`ajuste 0x107020F 02` (leer de vuelta con `backup`), un `spc` de 1500 ms y el latido de 20 s; después
`sd` (contar JPEG) y `impactos_cueva.py fb435c` (buscar `[tomas, N, impactos, fines]`: `[0,3,1,3]` = la rama llegó a
la cueva y la serie terminó). El contador de impactos es lo que distingue «la puerta rechaza» de «la rama no llega»,
que es lo que no se podía distinguir con puntos de ruptura (D-43u/D-43w).

## 7. Lo que queda NO_VERIFICADO

1. **Cámara, `0x109` al disparar** (§1.1): falta la lectura de la `ParamList`.
2. **Cámara, quién recorre el disparo**: con la base de `libObj` del mapa de la cámara, un punto de ruptura en
   `0x67DBF0` durante un S2 dice si `pvt_ActionExeCaptureStart` es la ruta.
3. **`0x1D` en `av-cam`**: el gancho de movimiento de enfoque vive en `Stage_EncodeJpeg_MainYC` (`0x438C6F68`), que en
   el emulador no se ejecuta (D-43g); mientras no se recorra, no puede salir ninguna trama `0x1D`.
4. **Instrumentación**: el `gdbstub` de este QEMU no traduce por las tablas del proceso, así que ninguna conclusión
   sobre valores de `libObj` puede basarse en lecturas de VA sin comprobar antes que el VA es del proceso.

## 8. Evidencia

| Qué | Ruta |
|---|---|
| Barrido de `movw #0x109` en todo el `/usr` (376) y tabla de los nueve sitios | `scripts/g57/propiedad_109.py`, `tests/g57/test_focus_bracket_109.py` |
| gdbstub: lecturas planas (VA = PA − 0x40000000) y cabecera ELF ausente en `0x47dcb000` | `build/emu434/fb435a/herramientas/lee.gdb` |
| Puntos de ruptura del control (la decisión de la AE impacta; portón y cueva no) | `build/emu434/fb435a/herramientas/control.{gdb,log}` |
| Copias residentes de `libObj` en RAM (firmas de 32 B) | `build/emu434/fb435a/radar-libobj.json` |
| Segmentos y función muerta más cercana | `readelf -lW build/cfw434/stage/stage/.../lib/libObj.so`; `scripts/g57/hueco_libobj.py` |
| Huellas nuevas de las dos cuevas | `tests/g57/test_parche_huellas.py` (`serie_0x680bf0`, `serie_0x680c88`) |
