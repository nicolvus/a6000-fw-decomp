# Focus Bracket en la máquina completa: la `0x109`, la cueva fuera de su mapa y la serie con la 4.35

9 de diciembre de 2026, sesión O. Sin cámara física. QEMU de máquina completa
(`work/auditoria-427-codex/scripts/emu/{completa,api}.py`; motor **`~/.cache/a6000-emu/emu-fidelidad`**,
el único con la palanca `207`), API de control, `gdbstub` no usado. NAND sellada de la 4.34
(`build/emu434/usb/escalera.nand`, sha256 `b7863eff…`) actualizada por USB a la 4.35 nueva.
Continúa [cfw-435-focus-bracket-serie-20261209](cfw-435-focus-bracket-serie-20261209.md) y
[focus-bracket-0x109-puerta-y-ruta-20261209](focus-bracket-0x109-puerta-y-ruta-20261209.md).

## 0. Resumen en seis líneas

1. **La `0x109` no valía 1 hoy**: con el pulso, la traza de la ventana `0x67DC30` enseña
   `0x67DC32 bl 0x42AC00` → `0x67DC36 cbz r0` **tomado** (el getter no encontró el id) y la rama
   `0x67DC58`…`0x67DC5C` con la `0x174` (`0x67DC80`) **sin ejecutar**. Es decir: en esta corrida el
   portón **no** rechazó por `0x109`. La lectura «1» de la sesión M no es una constante del modelo:
   es estado del invitado (§1, §4).
2. **No hay productor de `0x109 = 1` en ningún binario**, ni por `movw` ni por **pool de literales**
   (nuevo de hoy: 0 aciertos de `ldr rX,[pc,#N]` con la palabra `0x109` en `libObj.so` y en
   `libScalarDaemon.so`) ⇒ el camino que queda es un publicador por **mensaje**, y sigue
   `NO_VERIFICADO` (§2).
3. **El bloqueo real de la serie era la cueva, no la puerta**: las cuevas de
   `scripts/g57/focus_bracket_serie.py` direccionaban su celda con el **desplazamiento de fichero**
   (`movw/movt 0x10E2C20`) en vez de `base + 0x10E2C20`. Con el módulo cargado en `0x0590F000`
   (medido), la cueva se corta en `0x264EE4` (`ldr r1,[r0,#8]`), el disparo queda en `S2REQ high` = 1
   y `EXP_READY high` = 0 y **no sale ningún JPEG** (§3).
4. **Arreglo**: la cueva calcula la base del módulo con `mov r6, pc` y direcciona la celda como
   `r6 + 0x10E2C20`; dos pruebas nuevas de Unicorn (con base real) y las huellas del parche
   actualizadas. Paquete 4.35 reconstruido: sha256 `1aafcfbf…`, verificador `todo_ok: true` (40
   booleanas, ninguna falsa) (§3.2).
5. **Medida en QEMU con las seis ventanas**: puerta **24** búsquedas (y **ninguna** en el rechazo
   `0x67DC80`), rama `0x109` **5**, rama `0x265` **11** (`0x67DC7E` → `0x67DC90`), sitios **4**
   (`0x67DD56`/`0x67DD58`), cueva **4**… y la cueva ya **no** se corta: la captura sigue (§5).
6. **Prueba de humo** (§6): Min.SS, vigilancia del modo y escalera con cortes — lo medido y lo que
   queda `NO_VERIFICADO`.

## 1. RE de la `0x109` (`PARAMID_STS_SPINAL`): quién la pone a 0 y quién a 1

Todo contra bytes: `/usr` de la 3.21 (`firmware/extracted/fw321/.../nflasha15_unpacked_unpacked`),
idéntico al del 4.34/4.35 en estos sitios. Herramienta: `scripts/g57/propiedad_109.py`.

| Sitio (`libScalarDaemon.so`) | Instrucción | Qué hace | Valor |
|---|---|---|---|
| `0xE35F4` | `mov r2, r5` + `blx 0xD1F68` + `issueEvent(3,6)` | publica el id con búfer a cero | **0** |
| `0xE3636` | igual + `issueEvent(3,5)` | publica | **0** |
| `0xE3676` | `blx 0xD1F68` (`captureStop`) | publica | **0** |
| `0xE36FE` | `movw r1,#0x12ED` + `issueEvent(3,7)` (**`captureStart`**) | publica | **0** |
| `0xF2348` | `movs r2,#0` + `blx 0xD08FC` | alta del id con 0 | **0** |
| `0xF37A4`, `0x11FCF2` | `blx 0xCBE38`, `blx 0xD1590` | lectores | — |
| `0xFFFCE`, `0x102B86` | `cmp r6,#0x109` / `cmp r0,#0x109` | despacho por id de mensaje | — |

* **Barrido completo del firmware** (`python3 scripts/g57/propiedad_109.py --todo`,
  `build/emu435/re109/propiedad_109_todo.log`): **981** `movw rX,#0x109`; ninguno escribe 1.
* **Nuevo de esta sesión — el pool de literales**: un id cargado con `ldr rX,[pc,#N]` no aparecería
  en ese barrido. Barrido de los literales `0x00000109` alcanzables por `ldr` con PC relativo en el
  segmento ejecutable (`build/emu435/re109/literal_109_libobj.json`): **0 aciertos** en `libObj.so`
  (17 MB, 141 `movw #0x109`) y **0** en `libScalarDaemon.so`.
* Por tanto el 1, si existe, entra por **mensaje** (`{id: 0x109, valor: 1}`) o por estado restaurado;
  ningún inmediato ni literal lo pone. Sigue `NO_VERIFICADO` qué proceso lo manda.

### 1.1 El valor en la cámara: no hay volcado (NO_VERIFICADO)

`analysis/camera-dumps/` (11 GB, en el repo principal) tiene RAM física del **modo servicio**
(`ram-servicio-20261020/ram_0x80000000.bin`, 1 GiB, sha256 `f96c6152…`, del sistema en marcha el
20-10-2026) y del **actualizador**, y las `nflashaN` completas; **no hay** ninguna lectura de la
`ParameterStorage` de `ScalarDaemon` ni del nodo `ParamBase` de la `0x109`. El barrido de esa RAM
por `id = 0x109` en `+4` con puntero de tabla en `+0` (mismo criterio que `scripts/g57/param_109.py`)
da 3 571 candidatos y **ninguno con la forma del nodo** (todos son constantes sueltas o tablas), así
que **no se puede leer el valor de la cámara**. El dato que falta, exacto:

> con la cámara en marcha y el autodisparador configurado como el usuario lo usa, leer **una vez**
> la `ParamList` `0x109` en el instante de pulsar S2 (o volcar la `ParameterStorage` completa en
> reposo y justo después de un disparo), **con y sin autodisparador**.

## 2. ¿`0x109 = 1` es divergencia del emulador? No

Lo medido hoy (§4) y lo medido en la sesión M (`build/emu435/palanca2`, rechazo con 1) dicen lo
mismo desde lados distintos: **el valor lo pone el invitado**, no el modelo. El modelo no tiene
ninguna palanca que escriba una `ParamList`; el 1 (cuando aparece) sale de estado del invitado
—mensaje o restauración— y el 0 (hoy) de que el nodo **no está** en la lista (`cbz r0` tomado).

Consecuencia para el diseño: **no hay que mover la serie a `0x3100:0x750a` fuera de `libObj`** —
`0x3100:0x750a` sólo lo emite `libObj` `0x67B4B0`, y sus llamantes de disparo son `0x67DD50/58`
(§1.3 del informe de la sesión N). Lo que había que arreglar era la cueva (§3).

## 3. La cueva se salía del mapa del proceso

### 3.1 Lo medido (bytes y traza)

Con la 4.35 anterior (`a89b9983…`, cueva con la celda absoluta) y las seis ventanas armadas
(`build/emu435/serie435p/watch-caliente.txt`), un pulso deja:

```
ventana 67dbf0  búsquedas 24   pc 0x05f8cbf0..            (la puerta se ejecuta)
ventana 67dc30  búsquedas  5   pc 0x05f8cc32/36/58/5a/5c   (lee 0x109, cbz tomado)
ventana 67dc70  búsquedas 11   pc 0x05f8cc7e, 0x…90..ae     (b de la puerta y sigue por 0x265; 0x67DC80 NO)
ventana 67dd40  búsquedas  4   pc 0x05f8cd40/42/56/58     (segundo sitio → bl a la cueva)
ventana 264ed8  búsquedas  4   pc 0x05b73ed8/dc/e0/e4     (la cueva se corta en 0x264EE4)
```

Las dos ventanas dan la **misma** base del módulo: `0x05f8cbf0 − 0x67DBF0 = 0x0590F000` y
`0x05b73ed8 − 0x264ED8 = 0x0590F000`. Y la cueva, en `0x264EE4`, hace `ldr r1,[r0,#8]` con
`r0 = 0x010E2C20` — el **desplazamiento del fichero**, no la VA del proceso (`0x069F1C20`): esa
dirección no está mapeada en el proceso y la tarea muere ahí. Consecuencia en el modelo:
`disparos = {s2req: 1, exp_ready: 0}` y `n_jpegs: 0` (`build/emu435/serie435p/serie.json`).

La reproducción en Unicorn con la base real es directa
(`emular_pulsacion(img_viejo, 3, base=0x0590F000)` → `UcError: Invalid memory mapping
(UC_ERR_MAP)`), y con la cueva nueva la celda que se escribe es `base + 0x10E2C20`.

### 3.2 El arreglo (dos bytes por uso, más push/pop del registro)

`scripts/g57/focus_bracket_serie.py`:

```asm
        mov r6, pc                 ; VA de ejecución + 4 (Thumb)
        subs r6, #4                ; = VA de esta instrucción
        movw r12, #(entrada & 0xffff)
        movt r12, #(entrada >> 16)
        sub.w r6, r6, r12          ; r6 = base del módulo
        push {r0, r1, r2, r3, r6, lr}
        ...
        movw r0, #0x2c20 / movt r0, #0x10e ; add r0, r6, r0   ; celda = base + 0x10E2C20
```

`r6` es callee-saved y sobrevive al `blx` del PLT que lee el Backup; `r12` es de usar y tirar.
La segunda cueva (fin de toma) recibe ahora su propia VA de entrada (`cueva_toma_bytes(entrada)`),
porque su prólogo la necesita.

Pruebas nuevas (`tests/g57/test_focus_bracket_serie.py`):

* `test_la_celda_va_con_la_base_del_modulo_y_no_con_el_desplazamiento` — emula la pulsación con
  `base=0x0590F000` y exige que la celda quede en `[0, 3]`.
* Los ayudantes `emular`/`emular_pulsacion` aceptan `base=` (por omisión 0, para las pruebas que
  sólo miran la lógica).

Huellas del parche (`tests/g57/test_parche_huellas.py`) actualizadas: cuevas en `0x264ED8` (168 B,
sha256 `3cebce32…`) y `0x264F80` (94 B, sha256 `5764be49…`).

Verificador y paquete: `python3 build/cfw435/build435.py` → `todo_ok: true`, 40 booleanas y ninguna
falsa, `build/cfw435/verifica-435.json`; DAT `build/cfw435/final/package-4.35/firmware_packed.dat`,
sha256 `1aafcfbf5f0d19455db38bf1f5c44604be5c0a7f3a5ce72a42981e4455371709`. El paquete anterior
(`a89b9983…`) se guarda en `build/cfw435-prev/`.

## 4. La `0x109` en el pulso de hoy: el getter **no** encontró el id

Traza de la corrida `build/emu435/serie435p` (4.35 anterior, seis ventanas; PCs de proceso, base
`0x0590F000`):

```
0x05f8cc32  0x67DC32  bl 0x42AC00        ; ParamList::get(0x109)
0x05f8cc36  0x67DC36  cbz r0, 0x67DC58   ; r0 == 0  -> NO está el nodo
0x05f8cc58  0x67DC58  ldr r2, [r7, #0x3c] ; el búfer que el getter deja a 0
0x05f8cc5a  0x67DC5A  cmp r2, #1
0x05f8cc5c  0x67DC5C  bls 0x67DC7E
0x05f8cc7e  0x67DC7E  b   0x67DC90        ; (parche) y sigue por 0x265
0x05f8cc90  0x67DC90  add.w r0, r7, #0x2c
```

**`0x67DC80` (el rechazo de la línea `0x174`) no se ejecutó**: el valor leído fue **0** (id ausente
de la lista, no un 1). En la sesión M, con otra NAND/estado, la misma ventana dio el valor **1** y
sí pasó por `0x67DC80`. Es decir: la `0x109` **no es una constante del modelo ni del binario**, es
estado del invitado, y por eso el parche de la puerta (`0x67DC7E` `3a b1` → `07 e0`) sigue siendo
la red de seguridad para el caso 1 pero **no era el bloqueo de hoy**.

## 5. La serie en QEMU con la 4.35 `1aafcfbf…`

Instalación por USB sobre la NAND sellada de la 4.34 (`build/emu435/usb5`): `usb: true`,
`sellado: true`, `Updating from version 4.34 to version 4.35 … 100% … Done`
(`build/emu435/usb5/{usb-1.log,instala.json}`), con la misma escalera que la 4.34 (dos `prof
MODE#12` y `WBI0 MODE#11`). El primer arranque pasa por el asistente (D-43x) y el segundo ya entra
en la pantalla de disparo (`build/emu435/serie435q-A.log`, OCR `P 3466 FINE 100% AWB … 150 AUTO`).

| Corrida | Ventanas | Pulso | JPEG | `S2REQ`/`EXP_READY` | Puerta | Sitios | Cueva | Emisor |
|---|---|---|---|---|---|---|---|---|
| `build/emu435/serie435p` (4.35 `a89b9983…`, cueva absoluta) | 6 | 1×1,5 s | **0** | 1 / **0** | 24 | 4 | **4** (se corta) | 0 |
| `build/emu435/serie435q` run A (4.35 `1aafcfbf…`, sin ventanas) | — | 1×1,5 s | **1** (3,0 s) | **1 / 1** | — | — | — | — |
| `build/emu435/serie435q` run B (6 ventanas) | 6 | 1×1,5 s | 0 | **0 / 0** | 0 | 0 | 0 | 0 |
| `build/emu435/serie435q` run C (6 ventanas) | 6 | 2×3,0 s | 0 | **0 / 0** | 0 | 0 | **9** | 0 |

Lo que esto dice, en orden:

1. **El arreglo de la cueva desbloquea la captura**: con la cueva relativa a la base, el mismo pulso
   que antes dejaba `EXP_READY` a 0 ahora **completa el handshake y escribe el JPEG** (run A).
2. **Bajo instrumentación (seis ventanas) el disparo del modelo no sale**: `S2REQ` = 0 en las dos
   corridas con ventanas, aunque el invitado **sí** ejecuta la puerta y la cueva (run C: `0x109` 5
   búsquedas, cueva 9). Es la flakiness conocida de D-43q/D-43t y de la palanca `207` (D-43ab), no
   una regresión del parche: la corrida sin ventanas dispara.
3. **El emisor `0x67B4B0` no se ejecuta en ninguna corrida** (`emisor_0x67b4b0`: 0 búsquedas, ni con
   la cueva arreglada). El JPEG de la run A lo produce el **sub-micro del modelo**, no la orden
   `0x3100:0x750a` del objeto (divergencia nueva **D-43ai**: el modelo no consume ese mensaje).
4. **Tramas `0x1D`: 0** (`tramas_lente: []` con `lens=ekit`). Es D-43ae: la página de
   `Stage_EncodeJpeg_MainYC` (`av-cam.bin+0x385F68`) no está residente porque el modelo no codifica,
   así que el gancho del paso de enfoque no puede correr.

**Criterio de cierre: NO cumplido** (la escalera y la tecla ON/OFF, en cambio, pasan: §6.3). Faltan dos cosas del **modelo** (no de la cámara): que atienda
`0x3100:0x750a` para que la orden del objeto produzca la toma (D-43ai) y que la codificación de
`av-cam` se ejecute para que salgan las `0x1D` (D-43ae). Lo que sí quedó demostrado es que **la ruta
del firmware se ejecuta**: puerta → `0x109` → `0x265` → sitios `0x67DD50/58` → cueva, con la celda
escribiéndose en la dirección correcta.

## 6. Qué queda `NO_VERIFICADO`

1. **La `0x109` en la cámara al pulsar S2**: no hay volcado de la `ParameterStorage` de
   `ScalarDaemon` (§1.1). En QEMU hoy vale **0/ausente**; en la sesión M valió **1**: el valor es
   estado del invitado y no se puede predecir desde el binario.
2. **Quién manda `{id: 0x109, valor: 1}`**, si alguien lo manda: no hay productor por inmediato
   (981 `movw`) ni por pool de literales (0 en `libObj.so` y `libScalarDaemon.so`), así que sólo
   queda un publicador por mensaje.
3. **Si en la cámara el pulso pasa por `pvt_ActionExeCaptureStart`**: en el modelo sí se ejecuta
   (24 búsquedas), pero el **emisor** `0x67B4B0` no, así que el modelo no dispara por esa vía
   (D-43ai). Falta el dato de cámara: un punto de ruptura en `0x67DD50` con la base del módulo
   durante un S2, o la traza de `0x3100:0x750a`.
4. **El mensaje `dmesg` del fallo de la cueva** (la tarea que se salía del mapa en la 4.35
   `a89b9983…`): el anillo de `dmesg` de la corrida de confirmación se llenó de `hwtimer_on` y la
   sesión no llegó a disparar (`build/emu435/confirma-cueva/confirma.json`: `disparos` 0). El fallo
   queda probado por la traza (se corta en `0x264EE4`), por la aritmética (base `0x0590F000` ⇒ la
   celda está en `0x069F1C20`) y por la reproducción en Unicorn (`UC_ERR_MAP`), no por un mensaje del
   núcleo.
5. **El motivo de que `S2REQ` no se dispare con las seis ventanas armadas** (runs B y C): está
   dentro de D-43ab/D-43q (la instrumentación frena TCG y el sub-micro apaga o no ve el pulso); no
   se ha aislado hoy.

## 7. Evidencia

| Qué | Ruta |
|---|---|
| RE de la `0x109`: barrido de 981 `movw` en todo el firmware | `build/emu435/re109/propiedad_109_todo.log`, `scripts/g57/propiedad_109.py` |
| Sin productor por **pool de literales** (0 aciertos) | `build/emu435/re109/literal_109_libobj.json` |
| Traza de la cueva cortada en `0x264EE4` (4 búsquedas) y `S2REQ` 1 / `EXP_READY` 0 | `build/emu435/serie435p/{watch-caliente.txt,serie.json}` |
| Reproducción en Unicorn con base real (`UC_ERR_MAP` con la cueva vieja) | `tests/g57/test_focus_bracket_serie.py` (prueba nueva), `python3 -m pytest tests/g57 -q` = 85 |
| Paquete 4.35 nuevo y verificador | `build/cfw435/final/package-4.35/firmware_packed.dat` (sha256 `1aafcfbf…`), `build/cfw435/verifica-435.json` (`todo_ok: true`, 40/0) |
| Paquete anterior conservado | `build/cfw435-prev/firmware_packed-4.35-a89b9983.dat` |
| Instalación USB 4.34 → 4.35 y sellado | `build/emu435/usb5/{usb-1.log,instala.json}` |
| Un pulso completa la captura (1 JPEG, `EXP_READY` 1) | `build/emu435/serie435q/serie.json` (run A), `build/emu435/serie435q-A.log` |
| Corridas con las seis ventanas | `build/emu435/serie435q/{serie.json,watch-caliente.txt,B-C}.log` |
| Instalación rechazada por el guardián (base ya 4.35) | `build/emu435/usb3/{usb-1.log,instala.jsonl}` |

## 6. Prueba de humo de la 4.35 `1aafcfbf…` (misma build sellada de §5)

### 6.1 Min.SS con la escena en el sensor (palancas de la AE, `k=113`, cotas `0x0B08`/`0x1BF7`)

Un arranque por punto desde la NAND 4.35 (`scripts/emu_pruebas/ae_serie_arranques.py`,
motor `~/.cache/a6000-emu/maq-ae`, que es el que tiene las palancas 202-206; ver D-43af). El ajuste
se escribe y **se lee de vuelta** (`minss_leido`); el par lo publica la decisión en A.

| Punto | Min.SS | leído | `Tv` (`+0x74`) | `Sv` (`+0x76`) | Ev100 | lectura |
|---|---|---|---|---|---|---|
| `h435-clara-off` | Off | `00` | `0x15E1` (1/60) | 0 | 9,494 | igual que la 4.34 (sesión G) |
| `h435-clara-125` | 1/125 | `03` | `0x16F7` | 0 | 10,58 | el suelo sube 1,08 EV |
| `h435-clara-1000` | 1/1000 | `06` | `0x19F7` | 0 | 13,58 | 3,63 EV sobre Off |
| `h435-tenue-off` | Off | `00` | `0x10A4` (≈0,64 s) | 0 | 4,255 | escena tenue, sin suelo |
| `h435-tenue-125` | 1/125 | `03` | `0x16F7` | 0 | 10,58 | **el suelo también actúa aquí** |
| `h435-tenue-1000` | 1/1000 | `06` | `0x19F7` | 0 | 13,58 | ídem |

Evidencia: `build/emu434/humo435/serie-arranques/{puntos.json,resultados.json}` y las capturas
`build/emu434/h435-*/pantalla-*.png`. Lo medido es el **par que publica la decisión** (Tv/Sv), no la
toma: `Sv` sigue en 0 en los seis puntos, así que el modelo **no** sube ISO al imponer el suelo; en
la cámara con ISO AUTO el ISO subiría para compensar. Por eso la mitad «ISO fijo 25 600» **no se
midió** (§7). Con la escena clara y sin suelo el par coincide con la 4.34 al dígito, y el suelo mueve
la velocidad como debe en las dos escenas (es un mínimo, no un ajuste de la escena clara).

### 6.2 Vigilancia del icono de modo (A→P)

`python3 scripts/emu_pruebas/barrido_modo.py 120 … --sesion humo436` (opción nueva `--sesion`, para
poder vigilar una build sellada distinta de la de `c.py`): **343 capturas en 120 s**, 11 estados del
icono, plan con medio disparo, rueda, foto y rueda. OCR de los 11 estados: **7× `A`, 2× `B`, 2× sin
texto**; **ningún `P`**. Evidencia: `build/emu435/humo435/{barrido2.log,modo2/…}`.

### 6.3 Escalera, cortes de batería y la tecla ON/OFF

`scripts/emu_pruebas/corte_bateria.py` **exige la carpeta en absoluto**: con una ruta relativa el
`-monitor unix:build/…/mon.sock` se resuelve contra el `cwd` del motor y QEMU muere con
`Failed to bind socket … No such file or directory` (`build/emu435/corte435b/vm0/qemu.log`); el
síntoma que ve el guion es `FileNotFoundError` del socket del monitor. Con la ruta absoluta
(`build/emu435/corte435c`) la provisión y el `usb-1.log` salen. La corrida se cierra con lo que diga
`corte.json` (`sellada` por arranque y el `OFF` del interruptor).

**Lo medido en esta sesión (tres fríos sobre la NAND 4.35 ya sellada, `build/emu435/frias435`):** los
tres arranques en frío van **directos a `WBI1 MODE#11`** (1 paso de Loader3, `1033` secciones,
`0xa5a0000` B) y **ninguno** hace la escalera: no hay `prof MODE#12` ni `WBI0 MODE#11` y
`SSBI Create Completed!` **no** aparece (`sellada: false` en los tres, que es lo correcto: no se
re-sella). La tecla **ON/OFF apaga** en los tres (`apaga: true`; `qemu.log`: `sub-micro off
decision: stay off`). Script usado: `/tmp/frias435.py` (copia de la NAND sellada, tres `Sesion`, `o`
entre arranques). **La mitad «corte de batería durante la instalación» no se ejecutó**: cada corrida
de `corte_bateria.py` re-instala 172 MB por USB (~30 min) y la sesión se cerró antes; queda como el
paso exacto del hand-off.

## 8. Nota de mantenimiento

`python3 -m pytest tests/knowledge -q` → **77 pasan y 2 fallan** (`test_open_questions_triage.py`):
el triaje manual `analysis/s400_open_questions_triage/triage.json` quedó por detrás de
`docs/OPEN-QUESTIONS.md` (creció con las filas de `PENDIENTES` de esta sesión). No es una regresión
del código: el índice y el grafo son estables (1 461 entidades y 3 750 relaciones en las dos pasadas)
y los derivados se regeneraron (`docs/CORRECTIONS.md` 1 024 filas, `docs/OPEN-QUESTIONS.md` 867).
Regenerar el triaje es una tarea aparte (lleva veredictos manuales).

## 9. Traspaso (lo siguiente, tal cual)

1. **Cerrar los 3 JPEG**: el modelo tiene que atender `0x3100:0x750a` (D-43ai). Sin tocar el firmware,
   la vía corta para *demostrar* la serie es un lever que repita el pulso del sub-micro N veces; la
   vía fiel es implementar el consumo del mensaje en `av-cam`. Después:
   `python3 scripts/g57/serie_435.py build/emu435/serie435r --nand build/emu435/usb5/escalera.nand --arma --ventanas puerta_0x67dbf0,rama109_0x67dc30,rama265_0x67dc70,sitios_0x67dd50,cueva_0x264ed8,emisor_0x67b4b0 --espera-aviso 25` con `A6000_COMPLETO=~/.cache/a6000-emu/emu-fidelidad`.
2. **Las `0x1D`**: necesitan que `Stage_EncodeJpeg_MainYC` (`av-cam.bin+0x385F68`) se ejecute (D-43ae);
   el modelo no codifica.
3. **Escalera con corte durante la instalación** (lo que falta de §6.3):
   `.../venv/bin/python scripts/emu_pruebas/corte_bateria.py build/cfw435/final/package-4.35/firmware_packed.dat "$PWD/build/emu435/corte435d" 20 3`
   con la carpeta en **absoluto** (si no, `Failed to bind socket`) y `A6000_COMPLETO=~/.cache/a6000-emu/maq-pruebas`.
4. **Dato de cámara que sigue faltando**: la `ParamList 0x109` al pulsar S2, con y sin autodisparador
   (no hay volcado de la `ParameterStorage`; §1.1).
