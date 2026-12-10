# CURRENT — bloques de sesión archivados (09-12-2026)

Movidos tal cual desde `knowledge/CURRENT.md` para devolverlo al límite de ~150 líneas. Nada se borró; el más reciente sigue en CURRENT.

> **Focus Bracket: la serie de 3 no la bloquea la `0x109` sino el CMP que rearma el tick (09-12-2026, sesión Q).**
> La `0x109` no tiene productor de 1 en bytes (981 `movw`, cinco publicadores a 0, `captureStart` `0xE36DE`) y el modelo
> **no toca `ParamList`** (`grep -c` = 0): no es divergencia suya; el valor en la cámara sigue NO_VERIFICADO (no hay
> volcado de `ParameterStorage` en `analysis/camera-dumps/`). La palanca **209** (`209-captura-orden-encadena-tras-la-toma.patch`,
> apagada por omisión) hace que la **208** solo encadene **después** de una toma terminada: con ella el pulso sube
> `S2REQ`/`EXP_READY` 1 y el invitado entra en el emisor `0x67B4B0` **una vez** (`build/emu435/serie435v`). La segunda
> entrada la da el **CMP** (`libObj` `0x66DE44`: campo `0x9502` = `0xF000` → `0x131F28` en `0x66DF4E`), que nadie manda
> (D-43aj). Las `0x1D`: 0, con el bus vivo (36 tramas) y la página de `Stage_EncodeJpeg_MainYC` **fuera de la DDR**
> (`serie435z`). Divergencia nueva **D-43an**: handshake completo y ningún JPEG, con y sin palanca.
> [Informe](reports/cfw-432-emulador-20261208.md) · PENDIENTES FOCUS-BRACKET-ORDEN-750A · DIVERGENCIAS D-43aj/D-43am/D-43an.

> **Focus Bracket: el pedido `0x3100:0x750a` tiene palanca en el modelo, la serie de 3 sigue sin demostrarse
> (09-12-2026, sesión P).** El emisor es `libObj` `0x67B4B0` y manda un **paquete** (`0x132374`→`0x131bcc`/`0x13228c`→`0xde480`);
> la **clase** `0x3100` la despacha `libScalarDaemon` (`0xF9B6E`), **no** `av-cam` (que no compara `0x3100`) ni el CMP, y el id
> `0x750a` no se compara en ningún binario ⇒ el receptor no se lee de los bytes (corrige la sesión N). La `0x109`: 981
> `movw #0x109` y **cero** con 1; sin volcado de `ParameterStorage` el valor de la cámara sigue NO_VERIFICADO, y el 1 no es del
> modelo. Palanca nueva **208** `qom-set /machine captura-orden FICHERO:OFF:TAM[:LECTURAS]` (**apagada** por omisión): una captura
> CAIF por entrada en el emisor, ignorada si hay una toma en vuelo. QEMU: `serie435r/s/t` = 0 `S2REQ` con la pantalla de disparo
> delante (D-43ak) y `serie435q` run A = 1 JPEG sin instrumentación ⇒ falta una corrida con la captura base disparando, o la
> traza de mensajes de la cámara. `0x1D` sigue en 0 (el gancho vive en `Stage_EncodeJpeg_MainYC`, D-43ae).
> [Informe](reports/cfw-432-emulador-20261208.md) · PENDIENTES FOCUS-BRACKET-ORDEN-750A · DIVERGENCIAS D-43aj/D-43ak/D-43al.

> **Focus Bracket: la cueva se salía del mapa del proceso (09-12-2026, sesión O).** El bloqueo de la serie no era la
> `0x109`: con las seis ventanas armadas, el getter **no encontró** el id (`cbz r0` tomado, `0x67DC80` sin ejecutar) y el
> valor fue 0 — el 1 de la sesión M es estado del invitado, no del modelo. Lo que fallaba es que las cuevas de
> `focus_bracket_serie` direccionaban su celda con el **desplazamiento de fichero** (`0x10E2C20`) en vez de
> `base + 0x10E2C20`: con `libObj` en `0x0590F000` la cueva se corta en `0x264EE4`, `S2REQ` 1 y `EXP_READY` 0, cero JPEG.
> Arreglado con `mov r6, pc` (base del módulo) y probado en Unicorn con base real; 4.35 reconstruida (`todo_ok: true`,
> 40/0, sha256 `1aafcfbf…`), instalada por USB sobre la 4.34 y sellada (`build/emu435/usb5`). **Con ella un pulso
> completa la captura** (1 JPEG, `EXP_READY` 1, `build/emu435/serie435q`). La serie de 3 sigue **sin demostrarse** porque
> el modelo no consume `0x3100:0x750a` (el emisor `0x67B4B0` no se ejecuta: D-43ai) y no codifica (`0x1D`, D-43ae).
> Humo: Min.SS idéntico a la 4.34 en los seis puntos y sin salto A→P en 120 s.
> [Informe](../reports/focus-bracket-serie-435-cueva-20261209.md) · PENDIENTES FOCUS-BRACKET-CUEVA-BASE · DIVERGENCIAS D-43af..D-43ai.

> **La `0x109` y la puerta del portón (09-12-2026, sesión N).** El nodo está desensamblado (`ParamBase` guarda el id en
> `+4`; el getter `0x42AC00` devuelve `[nodo+0xC]`) y el **1 no tiene productor**: 981 `movw #0x109` barridos, cinco
> publicadores con 0, la copia cálida que LIHA restaura no contiene el id (`build/emu435/ruta109-mala/calida-origen.bin`)
> y en la pantalla de disparo no hay nodo (794 coincidencias brutas, 0 con valor: `build/emu435/ruta109b/serie.json`) ⇒
> lo escribe el invitado después, por mensaje o estado (NO_VERIFICADO cuál). **El CFW abre la puerta**: `0x67DC7E`
> `cbz`→`b` (dos bytes, ≥2 sigue en `0x16F`) con prueba de Unicorn que falla sin el parche; 4.35 reconstruida
> (`todo_ok: true`, 49/0) e instalada por USB y sellada (`build/emu435/ruta109c`). **La serie sigue sin demostrarse**:
> la corrida con la 4.35 parcheada (`build/emu435/ruta110`) quedó no válida por la pantalla negra de D-43x (0 ejecuciones
> del portón, 0 JPEG, 0 `S2REQ`); falta reinstalar sobre la NAND del asistente ya aceptado (`build/emu435/serie-usb2`)
> y repetir con seis ventanas (con diez el modelo aborta: D-43ad). `0x1D`: la página de `Stage_EncodeJpeg` no está
> residente (D-43ae). [Informe](../reports/focus-bracket-0x109-puerta-y-ruta-20261209.md) · PENDIENTES FOCUS-BRACKET-PUERTA-109.

> **4.35 en QEMU (12-12-2026, sesión K): verificador en verde, pantalla de disparo y la ruta real del disparo.** El
> `--reconstruye` que daba 29/33 era estado global de `build_files`: en proceso aparte `todo_ok: true`, 0 distintos
> (`build/cfw435/verifica-435.json`); la cueva vuelve a `0x264ED8` y el alcance se vigila por la cuenta del segmento
> (`PT_LOAD` con `vaddr == offset`). La 4.35 se instaló **por USB sobre la NAND de la 4.34** (`instala_435_sobre_434.py`)
> y selló; D-43y no se reproduce con la copia vigente del arnés. La «pantalla negra» de D-43x era `completa.negra()`
> (media <8) sobre una UI oscura: la pantalla de disparo tiene media 7,4 y 4 % de píxeles >40, y con `serie_435.viva()`
> la 4.35 dispara (1 JPEG). La captura sale por **sub-micro → CAIF → `av-cam`** (S2REQ, (3,0), EXP_READY, (3,5)); el S2
> físico del modelo no llega a `libObj`, así que `pvt_ActionExeCaptureStart` (`0x67DD50/58`) no se ejecuta y la serie no
> encadena. Falta el dato de cámara (¿el S2 físico llama a esa función?) o mover la serie a la tarea de captura de
> `av-cam`. `0x1D`: `lens=ekit` da 20 tramas de arranque y ninguna de paso (D-43g).
> [Informe](../reports/cfw-432-emulador-20261208.md) · PENDIENTES FOCUS-BRACKET-EMU/EMU-FID-S2-LIBOB · DIVERGENCIAS D-43aa.

> **La AE mide la escena en la máquina completa (09-12-2026, sesión G).** Con la ventana del 206 y **sin** el poke de
> las cotas (el guardián de reentrada de QEMU lo descartaba: `Blocked re-entrant IO on cxd90014-opd.ae-pl`), el par
> publicado por la decisión en A con la escena clara (`L`=0,5276, `k`=113) es `Tv=0x15E1` (1/60), `Sv=0x0000` ⇒
> **Ev100 9,494**, a **0,026 EV** del ancla `1_60_r0.ARW` (9,52; margen escrito ±1/3 EV). `Min. SS A` con ISO AUTO
> manda: Off / 1-125 / 1-1000 ⇒ `0x15E1` / `0x16F7` / `0x19F7`. La captura da **una sola toma por arranque** (D-43q),
> así que la serie se mide con un arranque por punto (`ae_serie_arranques.py`). Sigue sin dato de cámara la escala
> absoluta (≥1 EV de incertidumbre: las dos anclas distan 1 EV) y el ISO fijo 25 600. [Informe](../reports/ae-m3-medida-escena-20261209.md).

> **Film: el look es la LUT, no la receta (02-12-2026).** Con un look activo la receta nativa sumaba balance (AWB/kelvin, A-B/G-M), estilo,
> contraste, saturación y DRO encima de una LUT ajustada sobre el JPEG Estándar, y el hardware no lo absorbe (la LUT solo mueve ±0,1875 de croma).
> `receta_gui` deja color y tono neutros (nitidez de RecipeLab; copia del usuario devuelta en Off) y `build_cfw_film` ya no pisa el booleano `pp`
> (el build «film sin PP» daba `KeyError: 'sel'`). Medido con `scripts/lut/film_fidelidad.py`: entrega 0 en los 38 looks y cadena de cámara
> 0,48–1,61 ΔE frente a la película sobre píxeles reales. **Auditoría 1:1 de los 38 looks** (mismo informe §5, `scripts/lut/film_reajuste.py`):
> foto 0,795→0,764 ΔE y p95 1,822→1,702, 10 looks mejoran y 0 empeoran; 32/38 quedan en ≤1,0 ΔE. El reparto curva/LUT está agotado (6 tandas con esfuerzo
> alto dieron 1 mejora): el residuo es del hardware, rail s7 y malla 5×9×9 de croma. **FILM-12 cerrado**: la matriz 3×3 M medida con el
> mismo juez empeora (1,16→6,68 en Reala Ace; 1,14→8,03 en Bleach Bypass) y la rejilla es fija: no queda etapa. **Los 9 Fujifilm Sim ya vienen de los LUT
> oficiales de Fujifilm GFX adaptados a V-Log** (`luts/vlog-alchemy/Fujifilm`, no versionado): 1,08→**0,45** ΔE y los 38 quedan en **0,616** con **37 de 38**
> en ≤1,0; el rail de astia cae 327→12. [G119](../docs/gui/g119-film-look-color-premisa.md).
> **E5 medido contra las fotos reales (08-12-2026).** La foto real = receta ⊕ cadena del núcleo en cuadratura (RMS 0,40, r 0,95 sobre los 38 looks del
> 01-12). La receta neutra de G119 ya está en los bytes del paquete 4.34 (`viewUnified2.so` offset `0x7D7FA0`, 41 filas, 0 diferencias) y el ΔE predicho baja
> de **8,09 a 5,54** de media, en los **38/38** looks (peor 15,9 → 7,1). Lo que queda (4,3–7,3) es un sesgo común (b\* −1,92; C\* −3,0) que la receta no
> explica ni se distingue del adaptador: **NO_VERIFICADO**, `looks.npz` sin tocar. Cierre en cámara: 5 tomas, §6 del [informe](../reports/film-looks-vs-referencia-20261208.md).

> **Arnés con máquina completa (29-11-2026).** `scripts/emu/completa.py` (y la pestaña «Máquina completa» del lanzador)
> ejecuta el kernel, Loader3 (sustituto) y el userland de Sony en QEMU. Sobre a6k-emulator añade: escalera BIS, WBI,
> compresor `ssboot.bin`, instalación por USB con PMCA y Darwin FM3, `mknand_synth`.
> - **Hornea y sella la WBI en el PC.** La 4.11 sellada así es igual a la de la cámara en `audita_wbi` (0 fallos).
> - **Reproduce el negro del 4.13 con iconos.**
> - **Instala `.dat` por USB como la cámara** (100 % `Done`) y la escalera se sella sola.
> - `ARNES-COMPLETA` y `ARNES-FECHA` cerrados (30-11): la WBI sellada en el PC es igual a la de la cámara en
>   `audita_wbi` (4.11) con `rtc-lost=on` y vigilancia armada. `prof` con `RMEM#0` se cuelga como en la cámara.
> - **09-12: E1 reproducido** (la escalera se repite en cada arranque): un corte de batería a **45 s** del `Done`
>   deja `nflasha5` en `prof` y los **3 de 3** fríos vuelven a entrar con la RAM perdida (el interruptor no apaga);
>   a 20 s el corte cae antes de la escalera y sella. Receta `invl` (la de `reinicia_escalera.py`) validada en el
>   emulador sobre esa misma NAND: sella en 110 s. [Informe](../reports/emu434-e1-escalera-repite-20261208.md).
> - **30-11: el 4.16 (`081bb470…`) es DEFECTUOSO**: instalado en cámara, se cuelga tras `Kernel Jump[MODE#11]`
>   porque QEMU sellaba `ACTLR` = 0 (sin SMP). Arreglado el A5 del arnés (`ACTLR`, NOS RAZ/WI; `ARNES-A5`).
>   **CFW 4.18** (`build/wbi_propio/cfw-418-sellada-pc-a5`, DAT `56901a68…`): mismo contexto de CPU que la cámara,
>   0 fallos; en el emulador instala por USB, reanuda la WBI1 y hace OFF→ON en caliente. `ARNES-HOT` cerrado
>   (WDT apagado, `MODE#2` en el Backup, LDEC sin coste cuadrático). La cámara real reanuda su WBI (4.19), pero se apagaba con `SUS_ERROR`: el PC sellaba una batería inventada en `upm.data`; corregido en el candidato **4.20** (`cfw-420-sellada-pc-a5`, `a2da0f0f…`, `injerta_bateria.py`), sin probar en cámara (`CAM-418`).
>   `audita_wbi` falla ya un contexto de CPU sin SMP/NOS.
> - CAM-394 en el PC: la 4.13 da `assert ResourceManager.cpp(954)` (firma de la 3.39 en cámara); la bisección
>   `--iconos-nativos` pinta la interfaz → la causa es el `image_cmn_169.uxc` reescrito, no los nodos.
>   Informe: `reports/film-pb-1-wbi-escalera-emulada-20261129.md`.

> **Escalera WBI cerrada en estático (29-11-2026).** El intento 1 del 4.13 **sí selló**. Su `WBI1` muere siempre en la
> primera vista (`PIN_NOTIFY`→`Vd 040`, `BUG wdt.c:182`) por el `image_cmn_169.uxc` de `--iconos` (CAM-394), así que el
> 4.13/4.14 entraría en bucle aunque la escalera saliera perfecta. Paquete vigente: **BIS 4.15** = 4.13 sin iconos
> (`build/wbi_propio/candidato-bis-415`, DAT `e578d9f4…`, verificado). Una `prof` nunca se reanuda tras un corte, y la
> causa no está en Loader3 ni en el kernel. Hornear en el PC solo es posible con `--lista` sobre una `WBI1` sellada.
> Procedimiento: sin SWD, USB ni manos hasta ver la imagen en vivo; si no aparece,
> `reinicia_escalera.py --solo-leer`. Informe: `reports/film-pb-1-wbi-escalera-100-20261129.md`.

> **Horneado de la WBI auditado (29-11-2026, estático).** El paquete BIS solo escribe `0x40000` B (`invl`, idéntico en 4.11/4.13/4.14); la cámara hace `prof`→perfil→`WBI0`→`WBI1` y entre peldaños queda en reposo con la RAM retenida. `RMEM#` va en hex: `RMEM#27` = retenida tras `OFF_BY_BIS`. Una `prof` con `RMEM#0` se cuelga siempre: ningún corte entre el paso 0 y el sellado; si ocurre, reescribir `invl`. [Informe](../reports/film-pb-1-wbi-horneado-auditoria-20261129.md).

> **Descenso de versión (29-11-2026, auditoría offline).** Un paquete USER con versión menor se rechaza:
> `libupdaterufp` (lee `dat4` en `udtr_ufp_init`) y `sauu` (`isVersionOK`) exigen versión mayor; medido
> 3.20/3.21 rechazadas y emulado 4.12→3.21 con el `sauu` real (0). **La vía directa:** `pmca-console
> firmware --reflash` (1.12.0) sube la declarada y restaura la genuina por modo servicio (medido 3.93↔3.94;
> claves FDAT/servicio presentes). **También** bajando antes
> `/setting/updater/dat4` (2 B, nflasha2 rw) con `up.sh modver 0320` (Sony; `ud_datcnv`: `0320`↔`20 03`),
> reiniciando, e instalando el paquete menor en USER; `CompleteUpdate` deja `dat4` en la versión menor.
> Sin root ni claves: FDAT `modeType='O'` (VERSKIP), que acepta cualquier versión pero reescribe particiones y
> formatea completo (no probado). Techo 9.99. [Informe](../docs/capture/e26-r92-bajar-version-cfw.md) ·
> [evidencia](../analysis/e26-r92/).

> **CFW con WBI lista en una pasada (28-11-2026, noche).** `build_package_wbi_propio.py --lista TAR|- SALIDA VERSION` adapta la `WBI1` sellada del 4.11 (base de los CFW) a un tar derivado (páginas por contenido, delta en páginas mapeadas, TOC TPZL), empaqueta y audita contra la base; sin volcar ni otra escalera. Se niega con kernel, módulos o cambios de tamaño. 4.12 = 4.11 + WBI, 0 fallos y **probado en cámara**: arranca en `MODE#11` sin escalera, con imagen, menú y Silent, y el volcado es byte a byte la WBI del paquete. [Informe](../reports/film-pb-1-wbi-lista-20261128.md).
> **[28-11-2026, estático]** CFW 4.11 construido y auditado en el PC. Cabecera `invl` + `im.elf` de Sony.
> El auditor exige modo 12 / AppBootBis 2 en la WBI y descarta el 4.10 (1 / 1). Último estado físico registrado: 4.10 en negro.
> El apagado BIS sale de ViewSnapShotBoot vía ModelRoot y está conservado en 4.11; su inicializador registra `@M001` en `EventFilter` y `@M0DC` como model prepare (`AttachModelPrepareAndTreeComp`). **Causa del negro:** la WBI del 4.10 guarda `0/1/0/0/0` (stat/img/op/res/state) y es la foto del paso 0 con 5 B promovidos; la de Sony `2/3/0/2/2`. El 4.11 instala `invl` y fuerza BIS 1st. [Traspaso](../reports/film-pb-1-traspaso-cfw411-bis-20261128.md).
> **WBI propia del CFW: diagnóstico y herramientas (28-11-2026, estático).** La WBI es una escalera de 4 arranques
> (`prof` → perfilado → optimiza y escribe `WBI0` → sella `WBI1`, vectores `0x800523a4/ac/b4/bc`). La captura del 27-11
> guarda en `upm.ko` el apagado `{7,0x1b,0x1f}` (`OFF_TYPE_SUSPEND` para `libObj` `GetInactiveFactor`) y la de Sony
> `{0x27,0x1c,0x20}` (`COLDOFF`): el SWD del 27-11 solo cambió `im.elf`. El 4.07 además reanudaba con el vector
> `_profile`. Nuevo `scripts/cam/swd_upm_coldoff_0x27.cfg` (reescribe el mensaje en `upm.ko` `.text+0xefec`) y pasos de
> cámara en [escalera SSBI §4](../reports/film-pb-1-wbi-escalera-ssbi-20261128.md). La captura del 27-11 no sirve.
> Segunda diferencia: el frío de fábrica borró las regiones `wbimem=` (`wbi_memclr`=1) y ningún frío nuestro lo hace (fondo
> `0xFF`, también en las del codec); paquete 4.09 sin WBI con `kemco.txt` corregido (`build/wbi_propio/memclr`), base de la
> escalera y prueba de vídeo en frío. El empaquetador `build_package_wbi_propio.py` solo acepta `WBI1`+`_ssboot`. Pendiente `FILM-PB-1-WBI-ESCALERA`.
> **CFW 4.11 en cámara (28-11-2026, noche): WBI sana.** Escalera BIS autónoma, `WBI1` sellada por la cámara, arranque desde la WBI con imagen, menú y Silent; apagado sin cuelgue. Vídeo: `DMM Memory shortage` → `PB_DATA_ERROR` (`FILM-PB-1-VIDEO-DMM`). [Informe](../reports/film-pb-1-cfw411-camara-20261128.md).
> **DMM (28-11-2026):** el mapa 2013 de la cámara deja `0x92045` en `0x70800` bytes por instancia. Zima exige `0xAF000`, tamaño de Sony en 2014. Corrección probada en PC sobre el mapa externo. Falta validar carga y reproducción física. [Informe](../reports/film-pb-1-video-dmm-20261128.md).
> **WBI + Silent: REABIERTO (27-11-2026, prueba física fallida).** Con `build/wbi_silent/pkg405` instalado (menú Silent visible) la receta
> «apagar con el interruptor → encender → reproducir» **no reproduce vídeo**: la cámara no regenera el WBI. Lo dicho abajo como «RESUELTO»,
> «garantizada» o «automática» queda **superado**; vale el análisis de `film-pb-1-warm-abort-20261126.md`: el interruptor da factor `0x7` → modo 0 →
> `"mem"`, el parche `0x9F44` es inerte y `echo warm` aborta (en `umount /android/data` EBUSY o en `sleep.S:99`). Parchear en el PC el WBI de Sony con el
> `/usr` del CFW **no es viable** (ext2 con otro tamaño; la instantánea guarda TOC, inodos y memoria de procesos de Sony). Queda: medir quién retiene
> `/android/data` y hacer que la cámara fabrique el WBI con el ritual tipo 8. No repetir `echo warm` (llena `/setting`, CAM-SETTING-1).
> Histórico (superado) a continuación:
> **WBI + Silent RESUELTO en estático (28-11-2026).** Silent son dos capas y solo una choca con el WBI: el
> comportamiento y la bandera `+0x238` van en `av-cam.bin` (`nflasha3`, 0 de 24 432 páginas del WBI; su
> constructor deja la bandera a 0 en cada encendido) y el menú/emisor del `0x40e3` en `/usr` (998 de 4 254
> páginas de `libObj.so` restauradas). El eslabón que faltaba: la cámara **ya no fabrica su WBI** porque
> `im.elf` (`0x9F44`) compara un contador persistente de Backup (`0x940004`) con un límite y escribe `"mem"`.
> Solución construida y auditada 23/23: paquete 4.05 = `/usr` del CFW Silent + `im.elf` con 4 B parcheados +
> `--sin-wbi`; instalar → frío → apagar con el interruptor → WBI nuevo → caliente con reproducción **y** Silent.
> La regeneración es **automática y está garantizada** (informe §8): el actualizador invalida la cabecera de
> `nflasha5` en toda instalación (`ud_wbi_drop.elf`), el kernel registra el dispositivo en cada arranque
> (62 MB > 42 MB), `warm` = `PM_SUSPEND_DISK` con `warm.mode=2`, nada aborta (`chk_opened=`/`warm.errmode`
> ausentes) y la compuerta `0x9F44` es pura con una sola llamada. No hace falta ningún ajuste de fábrica.
> **[26-11-2026, causa de la ruta `warm` localizada]** El tipo de apagado gobierna todo: `im.elf` reduce el
> factor de `0x920143` a tipo (8 si `0x27`, 4 si `msg[8]==0x1b`, si no 1) y lo pasa como `r0` a los 34 `Is *_sus`;
> **sólo `SyncAndroid_sus` ramifica con el tipo**. Ruta B (tipo 8): `unlink bk2.bak` → `make_init_bk.sh 8` (26 s)
> → **`umount("/android/data")` = EBUSY (errno 16) ×11 → `abort()` en `libSyncAndroid.so@0x209a`** ⇒ no hay
> imagen. Ruta A (tipo 1): la imagen se crea (SWD 3→4) pero al reanudar `mount_ad: skipping` y `mount_fs`
> (`/dev/ram8`→`data/data`, `/dev/ram9`→`data/system`, ext2) devuelve −1 → `abort@0x1dc8` → `em_reboot(0)` →
> `BUG at wdt.c:182`. Corregidos dos hechos previos: la marca `155 B make` **sí** sale (errata `$des_init_bk`) y
> `osal_wait_thread_exit` **volvió**. Prueba pendiente: quién retiene `/android/data` (`fuser`, `/proc/*/fd`).
> [Informe](../reports/film-pb-1-ssbi-wbi-20261126.md)
> **[CORREGIDO 26-11-2026] La regeneración del WBI en cámara NO funciona:** el interruptor entra con **modo 0**
> en `im.elf` (escribe `"mem"` sin pasar por `0x9F44`), `echo warm` sí llega pero la fabricación corre en
> `sleep.S:99` tras suspender dispositivos y `warm.errmode=0` **devuelve 0 aunque falle**, y un frío escribe
> **`prof`**, no `WBI1`. [Informe](../reports/film-pb-1-warm-abort-20261126.md).
> **Sin inferencias abiertas:** la bandera Silent vive en `av-cam.bin` (base `0x43541000`), no entra en la
> imagen (0 de 2 200 páginas) y `av-cam` se recarga en cada encendido ⇒ Silent se reactiva en cada sesión;
> el resto de dudas del hilo quedaron cerradas (informe §8.1 y §9).
> [Informe](../reports/film-pb-1-wbi-silent-20261128.md). **Falta la prueba física.**

> **FILM-PB-1, entorno medido.** `0x1600F101` es un estado traducido del fin de arranque del decodificador. DMM activo y microcódigo H.264 de disco igual al de fábrica. El AV-CAM medido solo difiere en los 233 bytes catalogados de captura, y el 3.94 limpio cambia también `libObj.so` respecto a esta sesión. [Diagnóstico y control](../reports/film-pb-1-sector31-resultado-20261126.md#10-respuesta-de-inicio-del-decodificador-y-estado-del-bloque-av).
> La lectura de `nflasha15` identifica 4.02 sin ISO como base del control. Se verificó en memoria el cambio aislado al AV de fábrica, con `/usr` idéntico. [Control aislado](../reports/film-pb-1-sector31-resultado-20261126.md#11-base-de-la-cámara-y-control-que-conserva-usr).

> **FILM-PB-1, nueva prueba física del 26-11.** `MAH04204` tiene miniatura, se decodifica en el PC y falla en la cámara. En el mismo PID, `0x31` quedó con handle y `fn` a cero. El nuevo log de PLAY empieza con `0xB051000B` en `ff4PlayIf.cpp(1084)`, seguido del fallo de arranque del decodificador y `MPR::ER_FAILED`. El primer código no identifica la pista y admite tabla ausente o tiempo fuera de límite. El error posterior de vídeo pasa por `SetPlayStart`; faltan `startOffsetVT` y el límite cargado. [Resultado auditado](../reports/film-pb-1-sector31-resultado-20261126.md#8-relectura-física-del-arranque-posterior-26-11-2026-1633-clst).

**FILM-PB-1 (26-11), HIPÓTESIS FBM — la tabla de sectores del backup FBM está vacía y nada la recrea:** `0xA3699C` (30 entradas × 0x14, `+4` = handle de sector de `FlashLib`) tiene solo **4 entradas con handle** en el volcado de RAM del 20-10 (`0x30`, `0x62`, `0xA0`, `0xB2`); foto (`0x90/0x91/0x92`) y vídeo (idx 24…29) están a 0. `ReadFirstPackData` (`0x2B3948`) produce **`0x10100001` en `0x2B3A28`** cuando `[entrada+4]==0`; de ahí `Err RcsBackupTblData` → `0xB0800001` (mp4Ifo 1749, por el fallback de `0x6F0D4C`) → IFO sin cargar. La guarda A puede producir `0x1A` en `0x437C0A`; falta demostrar que produjo el de esa sesión. `FBM::Init` (`0x2B4820`) solo registra lo que ya existe (`CheckExistSector == 0x45`) y **no crea nada**, y el anillo de `nflasha4` nunca tuvo más de cinco `fileType` en ninguno de los tres volcados (20-10, 05-11, 05-11-total). **Correcciones:** `FlashLib::Init` **sí** tiene llamante (`0x7126E2`) y el `[DFB] partition start sector = 100864` del log demuestra que el flash se inicializa; `ExecMprUtility(1)` no interviene en el arranque. **Arreglo:** `BackupMgr::InitBackupData(OM, mediaID)` (`0x2B43F0`) o su consola `InitB [OM] [MediaID]` (`0x2B5B5A`) + reiniciar MPR. **Medido 26-11-2026 en el arnés (`NFLASH4=1`): la consola sola no basta** — `0x2B3000` salta las filas de `0x9D23FC` con `fn==0` (las 37 lo están) y `fn` sólo lo escribe `BackupMgr::EntryWriteBaseDataFunction` (`0x2B1DEC`), expuesto como `FBM EWBDFD`/`CWBDF` y como el test de fábrica **`LTC 1`**: `FBM EWBDFD 4 3 0` (escritor dummy, válido en producción; `LTC 1` es un test de fábrica que escribe un texto de prueba) + `FBM InitB 6 3` deja idx 10 = `0x31`/handle/`+8=1`, `BkRead(0x04,3)` = `0` (`0x10100003` con el dummy) y persiste al reiniciar (1 300 B en `nflasha4`). [Informe causal](../reports/film-pb-1-causa-fbm-20261126.md) · [consola/0x31](../reports/film-pb-1-sub-consola-sector31-20261126.md).

**Arreglo identificado y verificado en el arnés (26-11-2026).** El sector que falta es **uno solo**:
`0x31`, idx **10** de `0xA3699C`, compartido por `userID 0x04` y `0x21` (**OM 6 = M2PS**) con
**mediaID 3 (MS1, la tarjeta)**. Tabla de pares `0x9D23FC` volcada del propio ELF
(`reports/evidence/film-pb-1-causa-fbm-20261126/tabla_pares_om.txt`): los otros tres pares del media 3
ya tienen handle (`0x10` OM 4 → `0x30`, `0x20` OM 7 → `0x62`, `0x23` OM 10 → `0xB2`), y `0x90/0x91/0x92`
son de **media 7 (USB)**, no de la tarjeta. El cerrojo es `0x2B3000` (`0x2B301A cbz r2`): salta las 37
filas de `0x9D23FC` con `fn == 0`, y las 37 lo están; el único escritor de `fn` es
`BackupMgr::EntryWriteBaseDataFunction` (`0x2B1DEC`), expuesto en consola como `EWBDFD` y como test de
fábrica **`LTC`**.
**Parche C persistente (medido 26-11-2026):** `build/cfw_fbm_sector31_c/libmpr.so` (`831142ae…378e`) hace eso mismo en cada arranque tras `FBM::Init` (guarda por `0xA3699C[10].handle`): `0x2B1DEC` para `(4,3)`/`(0x21,3)` con stub propio + `InitBackupData(6,3)`; la imagen que escribe es idéntica a la de la consola (`6d2ab43a…`) y **persiste** con el `libmpr` de fábrica (`CheckExistSector=0x45`, `BkRead(0x04,3)=0x10100003`, 0 B escritos). Ojo: `0x2B3F7C` **sí llama** al `fn` registrado ⇒ el dummy `0x2B5185` aborta. [Informe del parche C](../reports/fbm-sector31-c-persistente-20261126.md).
**Vía de consola, sin flashear y persistente (1 300 B en `nflasha4`):** `FBM EWBDFD 4 3 0`
y después **`FBM InitB 6 3`** (no usar `LTC 1`: sus escritores son de fábrica y meten un texto de prueba) → idx 10 = `0x31 / h3 / +8=1 / om6` y `BkRead(0x04,3)` pasa de
`0x10100001` a `0`; persiste tras reiniciar porque `FBM::Init` la reabre. El monitor se alimenta por un
anillo en memoria (`X = u32 en libmpr+0xA4FD88`, cabecera `[X]`=lectura `[X+4]`=escritura, datos en
`X+0x10`, 0x400 B, terminador CR), y desde la cámara se deposita con `tools/camera-ptrace/ptcall`
(`sh tools/camera-ptrace/fbm_ring.sh "FBM InitB 6 3"`). La vía `EWBDFD`/`ChgSec`/`CRFB`/`WBI` por sí
solas no crean nada. [Informe](film-pb-1-sub-consola-sector31-20261126.md) · [anillo](film-pb-1-sub-consola-fbm-anillo-20261127.md).
**Vía CFW (alternativa, sin depender del telnet):** parche de 68 B en `libmpr.so` (gancho en `0x7126E6`
→ cueva en `0x93B000`: `FBM::Init` + `CreateSector32(0x31)` + alta manual de la entrada) medido en el
arnés (`idx10 h2 válido1`, `BkRead` `0x10100003`, que el llamante tolera). Paquete **3.95**
`build/cfw_fbm31_pkg395/pkg-3.95/package-3.95/firmware_packed.dat`
(sha256 `61bfcb79…b442a`, auditoría `todo_ok` 22/22, solo cambia `/lib/libmpr.so` de 715 ficheros) y
vuelta atrás **3.96** (`f5283bf9…6c47`). No persiste entre arranques con `libmpr` de fábrica y rota una
página de control de 1 KiB por arranque. [Informe](film-pb-1-sub-fbm-sector31-20261126.md) ·
[paquete](film-pb-1-sub-paquete-cfw395-fbm31-20261126.md).
**Aviso:** crear el sector **no rellena** la base de datos; después hay que dejar que la cámara la
reconstruya (grabar un clip nuevo o el menú de recuperación) y solo entonces probar la reproducción.



**FILM-PB-1 (26-11), «MODO CON MOVIE=0» DESCARTADO para vídeo:** `MemInfo::Type2Mode` (`0x5F699C`) decide el modo solo con `(type, subType)` y `m_systemType` (constante de compilación = 1, escrita una única vez en `0x5F755C`); **no** lee HDMI, tarjeta, batería ni ajustes. Los cinco modos con movie = 0 (0x03, 0x06, 0x12, 0x13, 0x20) son trabajos de **foto** (`Still Rec`, `Still Pb`, `Still Dubbing`, `Still Pb RAW`; 0x13 no se alcanza con `m_systemType=1`) y la entrada en reproducción de vídeo (`0x437A40`–`0x437AC4`, `EnterMoviePbStillRec`) pide `Movie Pb` (`type` de la tabla `0x85AA54`) con reparto nuevo y cambia a **0x0E con 20 MiB**; si el reparto falla aborta antes de montar el reproductor (`0x437AA8`), pero `areaTblMode` ya se escribe antes (`0x5F7C7C`). **No hay ajuste de cámara que fuerce movie = 0.** Corregidos los nombres de modo del informe de la tabla (base real `0x9DF094` `{id,ptr}`, `id 0 = Movie Pb`). Pendiente en cámara: leer `0x9DECAC` / `0xA4F478` / `0xA4F4A8` al pulsar play. [Informe](../reports/film-pb-1-sub-modo-camara-20261126.md).

**FILM-PB-1 (26-11), LOG REAL DE LA CÁMARA — prevalece sobre todo lo anterior:** el dump `analysis/camera-dumps/ram-servicio-20261020/ram_0x80000000.bin`, **anterior al CFW**, guarda el anillo de log del proceso MPR (VA `0x82DF9300`–`0x82DFC400`, 130 líneas). Prueba directa: `SetLoadInfo : TvSystem is NTSC, frameRate 3` ⇒ la cámara es **NTSC** y los clips son 29,97 (el diagnóstico PAL era falso); **ningún IFO se carga** (`MountCmd : Flash Mount Error`, `mp4Ifo faild … 0xB0800001` (=genérico de mp4Ifo), `LoadSub : MP4 Load Error`, `CreateAndLoad Error` `0x31000006` (=`ER_CMD_CONFLICT`, rama por defecto del traductor MMGR; `0x31000007`=`ER_INTERNAL`, `0xA0100003`=comando HD-AVC `0x4E` fallido, `0x32400001`=`ER_FAILED`; `Err RcsBackupTblData` es un fallo de la capa `BkRead`/pack (`0x10100001` = entrada sin reader), **no** de un fichero de `AVF_INFO`, [montaje/IFO](../reports/film-pb-1-sub-mount-ifo-20261126.md) y [sub-rcsbackup](../reports/film-pb-1-sub-rcsbackup-20261126.md)), `LoadExec : Flash Load Error` en AVCHD/XAVC/MP4); y falla también en foto (`[CACHE]BUFFER SIZE TOO SMALL : 00000000`, `Failed to dfs::seek offset=0x0049CE00 errcode=0x0E100001`, `Failed to read errcd=0xC3000101`). El intento de reproducción deja `[AVI][PLAY] AviSeqPlay.cpp Error=[ER_BADARG]`. El `0:02` lo explica `[MprCnv] Warning ResumeInfo Structure Size is different! 64 vs 60`. **Causa material: el IFO no se carga del volumen**; la guarda A falla por lo mismo que la B (`GetInhInfo` con el `mp4Ifo_If` sin *loaded*) y el mutex es el eslabón visible, no la causa. Antes de flashear: miniaturas de foto, otra tarjeta formateada y reproducir sin tarjeta. [Informe del log](../reports/film-pb-1-log-real-20261126.md).

**FILM-PB-1 (26-11), REENCUADRE — prevalece sobre todo lo anterior:** la cadencia no es la causa. Un clip grabado por la propia cámara tampoco se reproduce, «Recuperar BD imág.» no cambia el síntoma, la miniatura no aparece y el vídeo sí se lista. De las dos guardas que pueden producir el `0x1A`, la A (`0x437C0A`) queda descartada con clip propio (comprueba capacidades por bits sobre `[core+0xDB8]` y el desacuerdo `TvSystem` cae en `info[0]`, que no se lee), así que falla la B (`0x437C3C`) en `Mp4IfoIf::GetPlayThumbnailInfo` (`0x6E8430`): esa función no decodifica ni abre el fichero, toma el mutex del `mp4Ifo_If` (`0x5BAD00`, `ifoFramework_Semaphore.cpp`) y si falla devuelve `0xB0100002` sin tocar el MP4. El mutex es try-lock no recursivo y solo puede estar tomado o con handle colgante; un único fallo explica `0x1A` + sin miniatura + duración del índice (`0:02`). Descartados: decodificador H.264 (fuera de Linux, en `av-cam`, fallo posterior a `PbStart`), `av-cam` del paquete (es el de 3.21 + 40 B + tablas de curvas; `vmlinux`/`initrd` idénticos a 3.21), BD/catálogo, NVRAM y parches de la ruta de reproducción. Artefactos: `build/cfw_bypass_guardas/libmpr.so` (dos guardas anuladas), paquete con WBI (un flag) y el 3.21 oficial verificado. [Reencuadre](../reports/film-pb-1-fallo-global-pb-20261126.md) · [ifoFramework](../reports/film-pb-1-sub-ifoframework-20261126.md).
**LUTs propios (26-11) — G116 cierra el bloqueo offline:** el ajuste «LUT» es **solo desde la SD** (`LUT/LUT<n>.cube` o `.LUT`); cueva, máquina de estados y curva viven en la cola libre de G18 (`ZONA_L18` `0x43FB8800…0x43FB8EE0`, curva en `ZONA_T18`) y **ya no se escribe en `ZONA_A`/`ZONA_B`** (T1/BOKS vivas, G107). `LUT-C` cerrado en estático con `scripts/lut/zonas.py` (encuentra las referencias de T1/BOKS y ninguna de las zonas nuevas) y emulación Unicorn byte a byte. Sin tarjeta, fábrica. App web `site/lut/` (GitHub Pages): `.cube` → `LUT1.LUT`…`LUT6.LUT` idéntico al del firmware y previsualización de una foto con la cadena modelada. Siguen: `LUT-A` (M), `LUT-OPT-1` (fotos), `LUT-DE-1` (métrica), `LUT-2C-1` y las pruebas de cámara `LUT-SD-2`/`LUT-T-2` con un build nuevo (**no usar el CFW 3.86 instalado**, que lleva la cueva vieja en T1/BOKS). [G114](../docs/gui/g114-lut-propios-especificacion.md) · [G116](../docs/gui/g116-lut-solo-sd-y-app-web.md).

**FILM-PB-1 (26-11), mecanismo cerrado:** `PlayMovieCmp: MPR::ER_FAILED(0x1A)` sale del manejador de la orden `0x4000001D`, `FUN_00437BC0` (despachador `FUN_00429C38`), por tres caminos: guarda de capacidades (`0x437C0A`, «Pb Disable … dsm get»), contenido no soportado (`0x437C3C`) o traducción del error de `MoviePlayerIf::PbStart` (`FUN_007211B0`). No es timeout, RAM ni demux. Falta discriminar (log de MPR o breakpoints de un solo uso) y cerrar el `0:02` (**corregido 27-11**: `PbTimeInfo` en modelo+0x534; duración 0x5AC, posición 0x594; el catálogo queda descartado y gana la hipótesis del punto de reanudación). [Informe](../reports/film-pb-1-productor-mpr-20261126.md) · [traspaso](../reports/film-pb-1-traspaso-20261125.md).

**FILM-PB-1 (27-11), auditoría del CFW:** el paquete 3.93 `pp` no incluye `libmpr.so` y los 506 B distintos de `libObj` son Picture Profile/Silent (26 rangos en `.text` en los puntos de `patch_libobj_pp*.py`/`patch_libobj_eco.py`, cabecera ELF, seis entradas de descriptores PP en `.data.rel.ro` y `DT_REL`). Ninguna de las doce direcciones de la ruta de reproducción cambia y el mapa de errores `0xFD9248` (`0x1A→7`) es idéntico ⇒ **la causa no es un parche de código**. Quedan estado de arranque (sin `nflasha5`/WBI) y contenido/catálogo. [Informe](../reports/film-pb-1-auditoria-cfw-20261127.md).

**FILM-PB-1 (27-11), nueve investigaciones en paralelo:** quedan **dos guardas reales** (A `GetPlayMovieStatus` `0x60945C`/`dsm`; B `isSupportContent` `0x61A8F0` → `vtable+0x58`) y el motor `AviMMgr::MovieReadStart` `0x608698`; el traductor es ELF `0x7111B0` (6 de 65 536 entradas dan `0x1A`) y `PbStart` `0x307F54` devuelve 0 siempre (la rama `0x437CFC` sería muerta). Índice de películas en la raíz del volumen: `AVF_INFO\AVIN0001.INP` (`.BNP`, `.INT`), `nDuration` en ms; `M4ROOT\MEDIAPRO.XML` es la BD XAVC. El MP4 es conforme al grabador. WBI pierde fuerza (no cubre `av-cam`; el manejador no consulta el modo). Logs: 4 líneas a stdout de `im.elf` (búfer `0x83400000`). Kit probado en seco: `scripts/camera_filmpb1_trace.py`. [Camino final y plan P0–P3](../reports/film-pb-1-camino-final-20261127.md).

**FILM-PB-1 (27-11), causa probable:** el ajuste «Selector PAL/NTSC» no casa con la cadencia de los clips. `AviMMgr::isSupportContent` (`0x61A8F0`) compara `TvSystem()` (`0x1EEFDC`) con `frameRate` (`[msg+0x124]`): con `TvSystem==1` (**PAL**) acepta 24p y 25/50/100/200, con `!=1` (**NTSC**) acepta 24p y 29,97/59,94/119,88/239,76 (enum verificado: 0=24000/1001, 1=24, 2=25, 3=30000/1001…); el resto devuelve 0 → «Invalid TvSystem detect» → `0x437C3C` → `0x1A`. Los clips son 30p y la cámara muestra `1-1-2014` (ajustes reseteados). El ajuste no se expone en el menú de esta cámara (el firmware trae `viewNtscPalSEL_D.uxc` y `global.xdb`, pero el modelo no lo muestra) y el remux con `ffmpeg -r 25 -c copy` borra las cajas `uuid`/`MSNV`: pero `scripts/mp4_set_framerate.py` cambia solo el `mdhd.timescale` conservando las cajas; el clip de prueba `prueba-MAH04198-25p.mp4` (25p, 2 bytes distintos) copiado a la tarjeta distingue PAL de NTSC en un solo clip. [Informe](../reports/film-pb-1-causa-sistema-tv-20261127.md).

**FILM-PB-1 (27-11), NVRAM:** 16 102 propiedades en 64 volcados (20-10 a 22-11); los cuatro valores con forma N/P (`0x115002b`='N', `0x10706b1`='P\x01', `0x3c0412`='P', `0x69007c`='P') son **idénticos en todos**, y ninguna de las 176 propiedades que cambian entre el primer y el último volcado es un selector N/P; `CustomNTSCPALSelection` no tiene id de respaldo. No hay rastro de cambio de sistema de TV: es fijo por firmware/región. [Informe](../reports/film-pb-1-nvram-pal-ntsc-20261127.md).

**FILM-PB-1 (27-11), diagnóstico cerrado — SUPERADO por el reencuadre del 26-11 (la cadencia no es la causa):** cámara PAL con clips NTSC. Enum de cadencia verificado (0=24000/1001, 1=24, 2=25, 3=30000/1001, 4=50, 5=60000/1001, 6=100, 7=120000/1001, 8=200, 9=240000/1001; `0x686A34` y `tbb` de `0x77AF2C`); `TvSystem==1` es PAL. Los siete clips son enum 3 y ninguno se reproduce: solo una cámara PAL lo explica, y una PAL no puede grabarlos. Ambas guardas comparan TvSystem (A `0x437BFA`/`GetInhInfo` `0x67B6E0`; B `0x437C2C`/`isSupportContent` `0x61A8F0`). Cambio de sistema cerrado: `0x01070148`=00 en 62 volcados y el ítem de menú es un stub ⇒ V2 descartada. Arreglo: `scripts/mp4_set_framerate.py` (2 bytes, cajas intactas, fps 25,000000). [Diagnóstico cerrado](../reports/film-pb-1-diagnostico-cerrado-20261127.md).

