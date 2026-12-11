## Film en el emulador: 27 s por paquete, lo que el ISP recibe y la auditoría contra la cámara (11-12-2026)

- `scripts/emu_pruebas/arranca_paquete.py`: del `.dat` a la cámara viva con ese CFW en **26,76 / 26,81 / 26,72 s**
  (imagen lógica de la NAND sellada cacheada + `instala()` 0,35 s + `provision.sh` 15,1 s + espera por condición
  BK4 1,1 s / blob 9,7 s); 167,9 s con `--listo`. Vías descartadas medidas: solo `nflasha15` 25,5 s y snapshot+`poke`
  1,9 s. [informe](../../reports/arranque-paquete-20261211.md)
- Causa del atasco tras instalar: el paquete con OF llevaba `sin_wbi=True` y **sin `nflasha5`**, así que Loader3
  reanudaba la WBI vieja (`LD3: Load Image WBI1 … 1006 sections` + `watchdog expired`); con `wbi="invl"` arranca en
  frío (blob 9,1-11,0 s). `CFW-PKG-WBI-INVL`.
- `lee_isp_film.py`: 8 bancos `0xF3017000…0xF3017800` (0x654 B, 405 palabras) + T en `c68[8]`, **0 B distintos** de
  `empaqueta_hw` en un look propio y uno OF. D-44.
- `foto_film.py`: gamma → T → LUT en el anfitrión; foto por look en 9,37 de ΔE entre dos looks. D-45.
- `audita_camara.py`: ruido de la serie 8,72; **10/41 iguales** (sin curva T) y 31 desviados 22,7-47,4. No es la tabla,
  ni el dominio de T, ni el orden, ni la gamma: la cámara aplica una curva más contrastada que T. `FILM-AUDIT-CAMARA`.
- `film_rapido.py` 135,75 s y punto 6 del humo: **6/6 en 839 s**, `humo-referencia.json` intacta.
  [informe](../../reports/emulador-film-cadena-20261211.md)

## El autodisparador en QEMU: el ajuste no arma la cadena, el campo del objeto no se refresca (13-12-2026)

Medida la corrida que el informe anterior dejó pedida, y **la hipótesis no se sostiene**. Con
`qom-set /machine backup 107010E=00` leído de vuelta (`00` antes y después del pulso) un pulso de `S2` da
`S2REQ` 1, `EXP_READY` 1 y **1 JPEG a los 2,0 s**; la puerta `0x67DBF0` hace **8 búsquedas** y la **rama del
modo 2** `0x67DD3A` **5**, las dos a los **61 398 ms** en la misma página (`pa` `0x88EA1BF0`/`0x88EA1D3A`) y con
una sola base de módulo (`0x05A07000`), y el **armado** `0x67DE2A` **0**; `0x66DE44` y `0x67E2F6` **0**;
`tramas_1d` 0 (también con Focus Bracket ×3 y paso Grueso). Con los bytes de `0x67DD36`/`0x67DD38` eso solo es
posible con `[+0x19c] == 2`: el ajuste no llega al objeto, y su único escritor es
`pvt_ActionSetSelfTimerModefromBackup` `0x688684` (`0x68870A`), que no se ha medido corriendo (0 lecturas, pero
en una copia que no era la viva → ese cero `NO_VERIFICADO`). El ajuste **en el chip** no sirve: `setting_escribe`
dejó `/setting/Backup.bin` con `00` y `000003e8` (`igual: true`) y el invitado siguió leyendo `02` y `00000000`
(D-43az). Divergencias nuevas D-43ax (la ventana `207` se arma sobre copias viejas de `libObj` en arranque en
caliente), D-43ay (`warm-resume=off` no se puede pedir por `-global` y el frío no llega a la UI en 240 s) y
D-43ba (el campo del modo no se refresca). Ocho corridas en `build/emu435/autodisp/`, una QEMU a la vez, apagada
al acabar. Fila 15 de la matriz ⇒ **`DIFIERE`** (causa `emulador`); la 14 sigue `NO_VERIFICADO` y ahora consta
que el CMP del ack tampoco se alcanza por esta ruta. [Informe](../reports/autodisparador-qemu-20261213.md) ·
`scripts/g57/autodisparador.py` · `tests/g57/test_autodisparador.py` (23 pruebas) · PENDIENTES
`EMU-FID-AUTODISPARADOR` y `EMU-BACKUP-ORIGEN`.

Próximo paso exacto: (1) buscar quién escribe `[+0x19c]` además de `0x688684` (barrido de `F8C4/F8C` con
`0x19c` en `libObj`, `scripts/rea_autodisparador/campos.py`) y, si no hay otro, averiguar por qué esa acción no
corre: es una acción del despachador, así que la pregunta es qué mensaje la dispara; (2) con eso, repetir
`scripts/g57/autodisparador.py build/emu435/autodisp/a8 --modo ram --rtc-vivo --reloj
build/emu435/autodisp/serie-n/reloj.bin --ventanas puerta_0x67dbf0,directo_0x67dd3a,arma_0x67de2a` y exigir
`bases._unica.una_sola = true`; (3) el intervalo del tick (`0x10708FF`, 4 B) sigue sin palanca: o se amplía el
parche `181` a 4 B (recompilar el motor) o se pone desde el menú de la cámara.

## El autodisparador: del pedido de captura a `pvt_ActionSelfTimer`, y por qué no dispara en QEMU (13-12-2026)

Cadena entera en `libObj`, **76/76 eslabones** verificados por bytes con `scripts/rea_autodisparador/cadena.py`
(`reports/evidence/autodisparador-20261213/cadena.json`): `0x67DBF0` (pedido de captura; ya medido en QEMU con un
pulso) pone `[+0x1b4]=1` y envía `(0x3100,0x753e)` con el modo en `0x9572` (`0x67DA78`); el consumidor es
`SeqSelfTimerReq` `0xAF3C30` (capa CamUser/CamMgr, que lo reenvía por `[obj+0xc]`); el CMP `0x66DE44` arma cuando
`0x9502 = 0xF000` **y** `[+0x1b4] == 1`: pone `[+0x1b8]=0` y programa el `TimerEvent` de `[+0x268]`
(`TimerEvent::schedule` `0x7F01B4` → `timeGetNow`+`timeAddMS`, `TimerManager::add`); al vencer, el callback
**`0x7F00CC`** (ranura `.got` `0x10343E0` = `0x007f00cd`) copia el `Event` y lo encola (`0x7F0102 bl 0x7F4A60`) para
`AppSystem::dispatch` `0x7EED0C`. El tick es la **acción 0x25** del `tbh` de 151 casos de `0x69C608`
(`cmp r1,#0x96` en `0x69C60E`, tabla `0x69C618`, entrada `0x25` en `0x69C662` = `2b 01` → `0x69C86E`), cuyo cuerpo
hace `b.w 0x69A82C` y ese thunk `b.w 0x67E234`; la función suma `[+0x1b8] += [+0x1a0]`, rearma mientras
`[+0x1bc] > [+0x1b8]` (`0x67E2D8 bl 0x131F28`) y al llegar llama a `0x67B4B0`, que emite `(0x3100, 0x750a)`.
**La rama depende del ajuste de Backup `0x0107010E`** (`0x67DD32`/`0x67DD36` `cmp r3,#2`; `00`/`01`/`04` =
10/2/3 s) y **la NAND del emulador lo tiene en `02`** (leído de vuelta en tres corridas) ⇒ no es un fallo de
código. Correcciones: los «llamantes» `0x67E2F6/0x67E320` son dos `bl 0x67b4b0` dentro de la función (el llamante
real es `0x69A834`); el id es `0x107010E`, no `0x1070107` (High ISO NR); las constantes de modo son 10/2/**3** s.
Sesión REA única sobre `libObj` (314,6 s): aportó el «sin llamantes directos» y «sin xref a la ranura de vtable
`0x101417C`», pero sus fronteras de función no coinciden con `.ARM.exidx` (`0x66DE44`, `0x67DFF8` y `0x6899DC`
no son procedimiento para Ghidra). [Informe](../reports/rea-autodisparador-20261213.md).

Próximo paso exacto: (1) en QEMU, una corrida con `qom-set /machine backup 107010E=00` **antes** de que el invitado
lo lea y `TRACEFN=67dbf0,67da78,66de44,67e234` con `TRACEREP=1` y `TRACEDEREF=r0:19c:1,r0:1b4:1` (hace falta montar
el arnés G22: `sh scripts/gui/harness/setup.sh analysis/gui/g22/harness`, hoy sin `vmlinuz`/`base.cpio.gz`); (2) en
la cámara y solo lectura, los ids de Backup `0x0107010E`, `0x010708FF` y `0x01070900` con el autodisparador en 10 s
y en Off (`pedido-datos-camara-20261212.md` §7).

## El disparador del ack del `0x753f`: el volcado de estado y su «primer id ausente» (13-12-2026)

Cerrada por bytes la última pregunta del 12-12: el bloque `0x6922A8` no contesta a un mensaje entrante. `libObj
0x69A204` (volcado de estado: `(FocusState, FocusType, FocusWindow)`, `(CapSS, CapF, CapISO)`, `PantiltInfo`) recorre
los ids `0x1200F001..0x1200F03E` de la `ParamList`, se queda con el **primero que no está** y lo despacha en `0x691A10`,
que indexa con `id − 0x1200F001` (`tbh` de 62 casos, tabla en `0x691A2A`): el caso **22 = `0x1200F017`** es el que emite
`(0x3100,0x753f)` + `0x9502 = 0xF000`. Quién llama al volcado: `0x69C3B0`@`0x69C4A6` (caso `r0 == 0xC` de su `switch`) y
el thunk virtual `0x69C81A`, hermano del `0x69C86A` del filtro del CMP. `scripts/rea_753f/ack_753f.py` (nuevo) lo
comprueba entero (`ok: true`, `reports/evidence/ack753f-20261213/cadena.json`).

En QEMU se añadieron las 6 ventanas del eslabón y se corrieron **seis** configuraciones: **ninguna llegó a un pulso
válido**. Tres causas medidas, no supuestas: (a) la NAND sellada 4.35 deja al invitado en el **menú de cuadrícula** tras
el asistente (D-43av); (b) `completa.negra()` llamaba negra a la pantalla de disparo y el lazo de la palanca apagaba el
monitor (D-43x, corregido a `viva()`); (c) con las ventanas armadas vence el `cxd4115-wdt` y el invitado reinicia.
Además **D-43au**: la PA de la ventana `207` cambia de dueño dentro de la corrida (los 0x40 B de `0x6922A8` reescritos a
los 112 s y 142 s) y las «búsquedas» con un `delta` imposible para `libObj` son falsos positivos ⇒ `analiza_watch` exige
`delta_unico` y ni el cero ni el sí valen sin él. 3 JPEG y `0x1D` siguen **NO_VERIFICADOS**.
[Informe](../reports/ack-753f-disparador-20261213.md).

Próximo paso exacto: en la cámara y **solo lectura**, con Focus Bracket = 3 (`0x107020E = 01`) y paso Grueso
(`0x107020F = 02`), una pulsación de S2 y en la misma ventana (1) los ids `0x1200F001..0x1200F03E` de la `ParamList` con
cuál es el **primero que falta** y (2) contador de impactos (no punto de ruptura) en `libObj` `0x69A204`, `0x691A10` y
`0x6922A8`; sin escribir RAM/MMIO/NVRAM. En QEMU, antes de repetir: (a) no armar ventanas `207` sin exigir `delta_unico` y
comprobar que los 0x40 B siguen siendo los del fichero al leer el registro (D-43au); (b) salir del menú de cuadrícula con
`m`/`ret` tras el asistente y exigir `FINE`/`AUTO`/`100%` en el OCR antes de pulsar (D-43av); (c) mirar `0x10708FF` (el
periodo del tick se leyó `00000000`, el 10-12 era `0x00c8b2d3`) porque sin periodo no hay serie aunque haya ack.

## El CMP del rearme de Focus Bracket y el que contesta `0x9502` (10-12-2026)

Con la tanda de bytes del 12-12 (§1: `0x66DE94` espera `(0x3100,0x753f)`; `0x989a54` consume `0x750a`; `0x9502` lo escribe `MWF::ObjMsg`), medido en QEMU con la palanca `207` y firmas de la **imagen instalada** (`firma_avcam.ventana_codifica()`, `0x385F6C`): (1) **el consumidor del `0x750a` corre** —385 búsquedas, PA `0x89156a54`/PC `0x06390a54`— pero **sólo en el arranque**: el mensaje del pulso se va por `0x132374`→`0x131BCC`→`0x13228C`→`setBlogData` (`0xde480`), no vuelve a `0x989DCC`; (2) **el emisor de `(0x3100,0x753f)` no se ejecuta nunca** (0 búsquedas en `0x66DF90`) ni el manejador (`0x66DE74`, con el CMP `0x66DE94` dentro) ni su llamador (`0x69A7F0`, al que sólo llega el thunk virtual `0x69C86A`); (3) **el que contesta `0x9502=0xF000` no está en la imagen**: `0x753f` son 3 sitios en `libObj` y ninguno construye la respuesta. La serie de 3 depende de `0x66DF4E` (dentro de la rama de éxito), así que un HLE inventaría el respondedor: se para y se deja la orden de solo lectura (sha256+copia de `/usr/lib/{libObj,libsdcom,libScalarDaemon}.so` y una pulsación con Focus Bracket=3 trazando el mensaje que recibe `0x66DE74` y quién publica `0x753f`). De paso, tres artefactos medidos y arreglados en el arnés: la ventana sobre código caliente mata el pulso (`0x132374`, 961 `bl` → `S2REQ` 0, D-43ap), la NAND por omisión no traía el CFW (`usb` 982 secciones frente a 1033 de `usb5`, D-43aq) y el tope de lecturas de la ventana se lo comía el `pmemsave` del arnés (D-43ar). [Informe](../reports/focus-bracket-cmp-753f-20261210.md).

## Humo de la 4.35 en un comando, y la restauración de snapshot por condición (13-12-2026)

`scripts/emu_pruebas/humo.py` corre los cinco puntos y devuelve **código 0** solo si todos están en verde: Min.SS 6/6 con
el `pl_74` de la referencia (5601/5879/6647 clara, 4260/5879/6647 tenue, `tandas 1`, `disparo 1`, cero reinicios por
vigilante), modo A→P con 343 capturas y **ninguna** `P`, Focus Bracket **un pulso = una toma** (2 `S2REQ`/2 `EXP_READY`/2
JPEG) con la serie de 3 **NO_VERIFICADA** por D-43ai/D-43ao y la orden de solo lectura en el JSON, escalera 3/3 directos
a `WBI1 MODE#11` con el interruptor apagando, y Film/PP por bytes (tabla `i16[41][9]` con 0 diferencias + las etiquetas
en el `string_english.uxc` del paquete). Tres corridas seguidas en verde: `build/emu435/humo436/{r1d,r2d,r3d}/humo.json`
(622, 834 y 620 s).

El fallo intermitente de `clara-off` del 12-12 eran **seis** cosas, todas medidas: base guardada con la cámara dormida
(restaura negro para siempre), «escuchando» antes del `load` (DDR a medio cargar → `no hay cabecera BK4`), el
`cxd4115-wdt` venciendo 500,5 ms tras el `load`, el fotograma restaurado con el invitado parado, la espera de QEMU por
`qemu-a6000-audi` (que no existe), `guardar` diciendo «completado» sin `.mig` y un `<defunct>` contando como máquina
viva. `scripts/emu_pruebas/restaura.py` (**nuevo**) espera por condición —migración, `BK4`, pantalla, `running` y el
invitado escribiendo en su log, sostenido 1,5 s, con latido y reinicio de la cuenta si vence el vigilante— y lo usan
`srv.py` y cada punto; `guardar` ya no acepta una base muerta; los zombis no cuentan y el servidor colgado se mata por
PID. `humo-referencia.json` **no se tocó** (el arreglo no mueve ningún `pl_74`).
[Informe](../reports/humo-436-20261213.md).

Próximo paso exacto: ninguno en QEMU para este humo. Lo que falta es de la cámara (solo lectura): (1) `sha256sum
/usr/lib/libsdcom.so /usr/lib/libScalarDaemon.so` y copia de los dos, más una toma con Focus Bracket = 3 leyendo la cola
OSAL `0x7A0020` o el mensaje con `0x9502`, para modelar al consumidor de `0x3100:0x750a`; (2) el id de Backup del ISO
(`AE-EMU-ISO`); (3) comprobar si el vigilante reinicia en la cámara en las mismas condiciones.

# Progreso — sistema de conocimiento Sony A6000

## HUMO-435 — el humo completo sobre la NAND sellada, punto por punto (12-12-2026)

Los seis puntos del humo de la 4.35 corridos sobre la NAND sellada que ya existía
(`build/emu435/usb2/escalera.nand`, `ae9e8bb9…`, sin reinstalar): Min.SS 6/6 con el `pl_74` de la
referencia y la tenue explicada como suelo `max(L, Tv)`; A→P con 343 capturas/11 estados y ningún `P`;
Focus Bracket con un pulso = una toma (y la serie de 3 NO_VERIFICADA por D-43ao, con la orden de solo
lectura que falta); Film por bytes con 0 diferencias y la cadena al paquete ya descomprimido (TPZL);
menú y filas del CFW capturadas salvo la etiqueta `Focus Bracket` y sus opciones; y tres fríos sobre la
NAND final directos a `WBI1` con el interruptor apagando. `humo.py` da 5/6 exactos y un punto sin medida
por una restauración de snapshot (repetido en frío: 5601). Quedan NO_VERIFICADO el ISO fijo 25 600 (falta
el id de Backup del ISO), la compensación de ISO de la tenue, la serie de 3 y las tramas `0x1D`.
[Informe](../reports/humo-435-final-20261212.md). Próximo paso exacto: en la cámara y **solo lectura**,
`sha256sum` + copia a la SD de `/usr/lib/libsdcom.so` y `/usr/lib/libScalarDaemon.so` y una toma con Focus
Bracket = 3 leyendo la cola `0x7A0020` o el mensaje con `0x9502`, que es lo que cierra D-43ao; y localizar
el id de Backup del ISO para abrir el brazo «ISO fijo 25 600» de `EMU-434-FALLOS`.
## EMU-FID — `-icount` no arranca por la MMU de la reanudación; la palanca del reloj no mueve el oops (08-12-2026, noche, 4)

Encargo doble: (1) por qué `-icount` no llega a la pantalla de disparo y si es del modelo; (2) una palanca que
cambie cuánto trabajo del invitado cabe por ms virtual **solo** en la ventana de la reanudación, y medir si eso
mueve la carrera del oops de `liro-kliro_99` (D-37 / EMU-FID-LIRO-OOPS).

* **`-icount` no arranca, y no es el monitor.** Sonda con gdbstub (`-s`), klog volcado por gdb, `thread apply all`
  de las 4 CPU y `info status`/`screendump` cronometrados: `shift=0` (211 s de muestreo), `shift=3` (60 s) y
  `auto` (60 s) paran el invitado en el mismo sitio; el monitor contesta en **0,3-0,5 ms** (la nota vieja «deja de
  responder» venía del PNG congelado). CPU0 en modo **ABT** en el vector de *data abort* `0xffff0010`
  (`b 0xffff0280`), `sp_abt=0`, `DFSR_S=0x817` (translation fault de escritura, `DFAR_S=0`), `IFSR_S=0x2d`
  (permission fault) e `IFAR_S=0x80052484`: el *fetch* falla justo después de que el código de reanudación
  (`0x400523bc`) vuelva a encender la MMU en `0x40052460`, y el manejador escribe en la dirección 0 (sp=0) y
  re-entra para siempre. Las otras tres CPU se quedan en el reposo de la etapa 1 (`0x8004e738`), los 16 canales del
  `cxd4115` leen 0 y no hay **ningún** `cxd4115_fire` nuevo tras el `LD3` → no hay dispositivo en el camino.
  **Dictamen: límite de `-icount` con esta máquina**, no se toca el modelo. `runs/icount-f1-{s0,s3,auto}`,
  `runs/icount-fase1-ref`.
* **Palanca `200`** (`scripts/emu/maquina/200-palanca-reloj-dilata.patch`, apagada por omisión):
  `A6K_RELOJ_DILATA=<factor>` escala la base de tiempo del bloque `cxd4115` (reloj del núcleo, `udelay` y
  vigilante — `cmp`/IRQ/reinicio sin tocar; con factor 2 vence a los 250 ms virtuales, los mismos 500,5 ms del
  invitado) solo de la línea `liro resume` del klog a 1 s después de `liro resume complete`, con rebasado del
  contador al abrir y cerrar. La ventana la abre un **gancho de escritura** sobre el anillo del klog (región de E/S
  solapada que reenvía a la RAM byte a byte, el patrón de la `199`), no el latido: medido, el latido de 2 ms se
  retrasa **607-1 737 ms** con dos QEMU. Guardia: `tests/emu/test_palanca_reloj_dilata.py` (11 verdes, 261 en
  `tests/emu`).
* **Medida** (`arranques_perfil(16, …, hilos=2)`, perfil «cámara en uso»): defecto **8 oops / 7 trampas / 7
  reinicios** (`runs/liro-wbi-16-limpio-20261208-1305`); factor 1 **6 / 6 / 4** (`runs/f2-f1-16`, idéntico por
  construcción —cada boot deja `es el factor 1: no se enciende ningún gancho`— y por conducta); 0,5 **6 / 6 / 8**
  (`runs/f2-f05-16`, con `sin pantalla` 8/16 por el tope de 60 s); 2 **9 / 7 / 13** (`runs/f2-f2-16`). Con n=16 la
  horquilla del 95 % de una proporción del 50 % es 4-12 de 16 → **ningún factor mueve la carrera y la hipótesis
  cae**. La palanca no es gratis: `hwtimer_on: … has caught up expire(…)` pasa de mediana 11,5 a 55,5 por klog con
  factor 2. **D-37 se queda como está** (carrera del invitado, modelo sin tocar) y se tacha la vía «límite de TCG
  demostrado».
* **T-B (la otra mitad): cuánto acercan los tiempos a la cámara.** Medido **intercalado** —un arranque de cada
  brazo por vuelta, 4 vueltas, un QEMU a la vez— porque el **mismo** brazo (factor 1) dio mediana de tramo 117 ms a
  las 12:10 (`runs/tb--`) y 224 ms a las 12:12-12:20 (`runs/tb-1`) con el otro subagente ocupando la máquina: tramo
  `cp_backup`→`liro resume complete` **150,2 ms sin palanca · 138,7 con 1 · 149,6 con 0,5 · 144,1 con 2**, o sea
  4,5-4,9× los **30,469 ms** de la cámara (`runs/tb-inter`), y el que más se acerca es el que no hace nada.
  `tiempos_arranque` pantalla/foto **20,1/4,4 · 18,1/3,2 · 38,7/3,2 · 18,2/4,0 s** (el defecto deja la foto en
  4,4 s, fuera de la cota de 4,0). Con **0,5** los tiempos de pared se acercan a los 45 s de la cámara sin empeorar
  el oops, pero es porque el invitado va la mitad de rápido en su propio tiempo: la ventana del invitado no se mueve
  y `hwtimer_on`/`timekeeping` se multiplican por 1,6/1,5. **Veredicto: el límite de TCG no queda demostrado**;
  falta anfitrión descargado, más repeticiones y una sonda que separe el salto de reloj del tiempo ejecutado.
* **Cierre.** Informe §17.32 y `docs/emu/informe-reloj-reanudacion-20261208.md`; D-37 y D-06 de
  `docs/emu/DIVERGENCIAS.md` y `EMU-FID-LIRO-OOPS` de `docs/PENDIENTES.md` al día. Commits
  `feat(emu)…(parche 200)` y `docs(emu)…`.

**Próximo paso exacto:** nada de esta ficha. Lo que sigue abierto es de la cámara: **C-30** (oops reales con su
`Code:`) y la comparación sección por sección del `nflasha5` que sella el invitado (`WBI1`+999) con el de la
cámara; ninguna de las dos se puede hacer con QEMU.

## EMU-FID — D-29 cerrada: la pantalla negra de después de la foto es el autoapagado de la cámara (08-12-2026, noche, 3)

El encargo (T-E) pedía saber si la cámara se queda negra 2 min después de cada foto, medir el emulador con la
pila actual (pantalla + PC de las cuatro vCPU + `klog`/`ulog` cada 5 s durante 150 s) e identificar a quién espera
el invitado.  Respuesta corta: **a nadie; la cámara se apaga sola a los ~60 s y el modelo hace lo mismo, con el
mismo valor.**

* **Cámara, con fichero:línea.** Revisión de la foto de **2 s** por ajuste
  (`cmnViewSettingNodeCustomAutoReviewTwo_Seconds`, `reports/elf-atlas.json:32411`; opciones 2/5/10 s y Off en
  `:32408-32410`; nodo por defecto `:34949`).  Ciclo de disparo medido **1,446 s** a 1/1000 y **5,633 s** a 4 s
  (`docs/capture/e25-22-protocolo-transporte-fisico.md:35-38`) y `lastMs=3362` en la serie de color
  (`analysis/camera-dumps/20261206-serie-color/serie.log:1`).  Admite la toma siguiente en **≤ 1 s**: dos fotos de
  6000×4000 a 1/250 con el mismo `DateTimeOriginal` (`analysis/camera-dumps/20261206-sd-usb/DCIM/DSC04305.JPG` y
  `DSC04306.JPG`).  **Autoapagado: APO1 a 59,7 s** en una 3.21 sana (`knowledge/PROGRESS.md:1515`), coherente con
  la opción de 1 minuto del firmware (`cmnViewSettingNodeSetupStartPowerSaveOne_Minutes`,
  `reports/elf-atlas.json:34584`).
* **Emulador** (`scripts/emu/mide_segundo_disparo.py`, nuevo; copia de `perfil-camara` + SD de la cámara):
  `runs/d29-tras-foto-20261208` — foto **3,6 s**, pantalla de disparo (45 colores) de **+5 a +56 s**, negro de
  **+61,2 s** a +154,9 s sin volver; `klog` 114 → 220 con `PM: Syncing filesystems ... done`,
  `Freezing user space processes ... done`, `Suspending console(s)`.  `runs/d29-apagado-20261208` (con
  `--despierta`) — negro a **+61,0 s**, `system_wakeup` a 61,0 y 66,2, `power-on, HOT resume (DDR kept) ->
  0x800523cc` y `LD3: Kernel Jump MODE#2`, pantalla otra vez a **+71,4 s** y viva hasta +122 s.
* **A quién espera: a nadie.** Pila por el gdbstub (`-gdb tcp::`, `gdb` 18.1): a +61,0 s las cuatro CPU `halted`
  en `0x40049e9c` (el reposo del núcleo de la cámara, el mismo PC de
  `analysis/camera-dumps/20261107-swd-339-pantalla-negra/estado-cpu.txt`); a +66,2 s CPU0 en `0xc00200dc` (la ruta
  del sub-micro, el `pc ~0xc00200d8` del `power-off line p0.10 low`) y CPU1-3 en `0x40283cf8`.  Ni MMIO sondeado
  ni IRQ que falte: el invitado pide el apagado con el factor 8 (`OFF_BY_APO1`) y el modelo obedece.
* **Sin parche de máquina.** El valor del modelo (59-61 s) es el de la cámara (59,7 s); no se toca
  `scripts/emu/maquina/`.  El arreglo es de lectura y de arnés: después de una foto, o se dispara antes del
  minuto, o se enciende con `system_wakeup`/la palanca (`aceptar.py:despierta()`, que ya lo hacía).
* **Cierre.** `runs/d29-cierre-20261208` y `runs/d29-segundo-disparo-20261208`: segunda toma a los 5 s de la
  primera, **2,0 s**, `DCIM/10140102/DSC03047.JPG` con sha `cb14ce684b1d2aa3` ≠ `d74fac10ee0cf83e` de
  `DSC03046.JPG`, **cero** muestras negras y un solo `power-on`.  Guardia: `tests/emu/test_segundo_disparo.py`
  (opt-in `A6K_SEGUNDO_DISPARO=1`), que además falla si alguien reabre D-29 sin cambiar la causa.

**Próximo paso exacto:** nada pendiente de esta ficha.  Lo que queda abierto y es de la cámara son dos medidas de
LCD que ahora están en `docs/emu/PENDIENTES-CAMARA.md` como **C-31**: (1) el vídeo de 30 s del LCD desde el
disparo hasta la segunda toma, para tener el cronómetro del panel (la ficha se apoya en el ajuste de 2 s y en
EXIF, no en una medida del LCD), y (2) el valor que tiene el menú «Ahorro de energía → Inicio ahorro energía» en
esa cámara, que es el número que fija la ventana de 60 s (medido APO1 59,7 s; el emulador lo toma de la NAND del
perfil).


## EMU-FID — D-37: el disparador del oops no es el reparto de hilos de TCG (08-12-2026, noche, 2)

La pregunta que §17.28 dejó abierta era si la carrera del orden la decidía el **anfitrión**: `run.sh` no pasa
`-accel`, así que QEMU usa `thread=multi` y `sony-a6000` declara `default_cpus = 4` (cuatro hilos para cuatro
vCPU).  La ablación es `-accel tcg,thread=single`.

* **La palanca**: `completa.accel_tcg(reparto)` → `-accel tcg,thread=…`; `Sesion`, `tiempos_arranque` y
  `arranques_perfil` lo aceptan, y **sin `accel` no se pasa `-accel`** (la línea de órdenes de antes no cambia).
  `tests/emu/test_accel_tcg.py` falla antes del cambio; el árbol de QEMU no se toca (la palanca es de línea de
  órdenes, la pila sigue `01`…`199`).
* **Los 16 con `single`** (`runs/tcg-single-16-20261208`, 897,8 s, 8 tandas de 2 con reintento por el
  `oom-killer`): `{"total": 16, "vigilante": 8, "oops": 8, "oops_trampa": 7, "sin_pantalla": 5, "sin_foto": 3}`
  — **los mismos 8 oops y las mismas 7 trampas que los 16 con `multi`** (`runs/liro-wbi-16-limpio-20261208-1305`).
* **El orden con la palanca `199` en los dos repartos**: la conversión primero en **5 de 16** (`multi`) y **6 de
  16** (`single`), y **5 de 5** y **6 de 6** de esos arranques toman la trampa primero (delta −40…−45 ms en
  `multi`, −66…−138 ms en `single`); con el relleno por delante solo 1 de 11 y 1 de 10 oopsea, y con otra familia.
  El signo se invierte igual sin paralelismo → el paralelismo no decide nada y la carrera es del firmware.
* **Lo que cuesta `single`**: foto 6,8-10,1 s contra 3,2-4,4 s (cota 4,0 s), 5 de 16 arranques sin pantalla en
  60 s, y en `tiempos_arranque` 7,2 s de foto y **una corrida sin foto** (`runs/tcg-tiempos-single-20261208`)
  contra 3,2 s y 3,2 s con `multi` (`runs/tcg-tiempos-multi-20261208`).  Además aparecen `0x439c539c` (4 veces) y
  `0x43aeb6b6`.
* **Decisión**: `multi` sigue siendo el defecto (no se pasa `-accel`) y `single` queda como palanca documentada.
  El límite se escribe con las cifras (`multi` sin palancas: 8 oops y 7 trampas de 16; el vigilante no se toca) y
  la aceptación completa sigue con **15 PASS, 0 FAIL** y los dos bloqueos conocidos
  (`runs/tcg-aceptacion-20261208`).  C-30 queda como la única vía de cierre (oops de la cámara con su `Code:` y
  tiempos del imager).  §17.29; `runs/tcg-comparacion-20261208/comparacion.json`.

Próximo paso exacto: con lo que devuelva **C-30** —el `Code:` de dos o más oops de la cámara y, sobre todo,
cuánto tarda su relleno del bloque `0x43f7f5ee` y su primera lectura de la conversión tras `Restarting
tasks ... done.`—, decidir si `EMU-FID-LIRO-OOPS` se cierra como **NO_DIVERGENCIA** (la cámara pierde la misma
carrera) o si falta un tiempo suyo; si la cámara no la pierde nunca, el candidato medido que queda es el
**retraso del relleno del imager** (no el reparto de hilos, ya descartado con número) y habría que medir con
la palanca `199` si su primera iteración llega antes o después que en la cámara.  Sin C-30, no se toca nada
más: el vigilante es fiel (§17.27) y `single` no arregla el oops (§17.29).

## EMU-FID — EMU-FID-LIRO-WBI cerrada: el cero es de la cámara y la carga es determinista (08-12-2026, noche)

Los cuatro pasos del encargo, con evidencia:

* **(a) 16 arranques con la copia en sha256** (palanca `199`, `runs/liro-wbi-16-20261208-1140`, `hilos=2`): el
  bloque del registro (`X = 0x43f7f5ee`, origen `PA 0x8303B515` = `PA 0x82FFF000 + 0x3c515`) es **idéntico y a
  cero en los 16** (`sha256 ad7facb2586fc6e966c004d7d1d16b024f5805ff7cb47c7a85dabd8b48892ca7`, el de 4 096 ceros)
  y la página del registro en el **destino** es idéntica en los 16 (`60ed437e…`).  6 de 16 con oops.
* **(b) el escritor, con watchpoint físico**: `.bss` de la etapa 1 (ceros, `pc=0x4017a8e0`), el `memcpy` del
  `cp_backup` (ceros, `pc=0x4017c514`) y el relleno de av-cam (`pc=0x438fb0e6`, valores `0x1000`, `0x15e8`,
  `0x10ff`…).  **Ningún dispositivo**; el último en escribir es el relleno, 22-24 ms por delante en los limpios.
* **(c) la carga del WBI es determinista**: el origen entero cambia en **20 B** entre arranques, todos en dos
  registros de `log` del propio invitado (`0xc2100..0xc2110`, `0xe4148..0xe4150`), **fuera del bloque**.
* **(d) el cero es de la cámara**, medido sin QEMU: el `nflasha5` de la cámara (repo principal,
  `analysis/camera-dumps/nand-20261020/dev_nflasha5.bin`, `sha256 fe080cda9f330537f36d7e9e283ecd69e4e8096d974dbdd16d598a8cbdcf3f04`)
  es byte a byte el del actualizador 3.21 (`WBI1`+1 164 secciones) y, decodificado con `fwtool`, da el bloque y
  la página entera **a cero** (`runs/liro-wbi-wbi-camara-20261208/wbi-camara.json`).  Contra el volcado del
  emulador: 51 508 B distintos, **0 en el bloque**; 80 páginas de 4 KiB no cero contra 82 (las dos de más son los
  `log` del invitado).  El volcado del 05-11 es idéntico.  Ojo: el `nflasha5` de la maestra **no** es ése — es
  `WBI1`+**999** secciones (`runs/esc184/nflasha5.bin`, `sha256 11baa397…`), lo selló **el invitado** en el
  `SSBI Create Completed!` de la escalera (`LD3: Load Image WBI0 MODE#11 … 999 sections`), y la cámara también
  resella (su volcado del 27-11 es `prof`+1 397, sin la región del bloque).
* **(e) el cierre no llega a 0 y se dice por qué**: `completa.arranques_perfil(16, …, hilos=2)` sin palancas
  (`runs/liro-wbi-16-limpio-20261208-1305`) → **`{"total": 16, "vigilante": 7, "oops": 8, "oops_trampa": 7,
  "sin_pantalla": 2, "sin_foto": 4}`**: es una **carrera del invitado** entre el relleno del imager y el cliente
  de LIRO, y el modelo no escribe en ese bloque, no decide el orden y no puede ordenar hilos del invitado.  El
  octavo oops es de otra familia (`0x436c5142`, `b6`, 23,8 s).

`EMU-FID-LIRO-OOPS` queda **abierta** con la causa y los escritores medidos; `C-30` pasa de provisional a
**petición firme** pidiendo (1) oops de la cámara con su `Code:` y (2) los tiempos del imager tras reanudación
cálida.  Herramienta nueva: palanca `199` (`scripts/emu/maquina/199-copia-calida-y-escritor.patch`, apagada por
omisión) y `env_extra` por arranque en `completa.arranques_perfil`.  Tests `tests/emu`: 240 verdes, 21 saltados;
ruff sin avisos nuevos.  Informe §17.28 y `docs/emu/informe-liro-wbi-20261208.md`.

**Próximo paso exacto:** pedir **C-30** en su forma nueva (oops de la cámara con `Code:` + tiempos del imager) y,
mientras llega, comparar sección por sección el `nflasha5` que sella el invitado (`WBI1`+999) con el de la cámara
(`WBI1`+1 164) decodificando los dos con `fwtool`: si al sello del invitado le faltan secciones que la cámara sí
guarda, la fidelidad de la escalera tiene trabajo ahí.  No volver a mirar el `cxd4115-wdt` (fiel, §17.27) ni el
`memcpy` del `cp_backup` (copia lo que hay, y lo que hay es de la cámara).

## EMU-FID — D-37 cerrada: el vigilante es fiel y la sección del invitado no tiene final (08-12-2026, tarde)

D-37 dejaba escrito un límite sin medir («la sección de `errind` cae alrededor de los 500 ms porque TCG tarda más»).
Parche **`198-vigilante-trabajo-del-invitado`** (en `orden.txt`, apagado por omisión): contador de **instrucciones del
invitado** (`include/hw/arm/a6k_instr.h` + `accel/tcg/cpu-exec.c`), `A6K_SIN_CADENA=1` (apaga `CF_NO_GOTO_TB` y
`CF_NO_GOTO_PTR`, con lo que el contador es exacto), `A6K_WDT_INSTR=1` (el vigilante anota ms virtuales, ms de
anfitrión, instrucciones del hueco, ritmo y lecturas del reloj del SoC) y `A6K_WDT_SIN_RESET=1` (vence sin reiniciar).
Medido sobre el perfil «cámara en uso»: la sección dura **500,5-500,6 ms** y el invitado ejecuta en ella
**21,7-28,7 M de instrucciones exactas** a **43-52 MIPS**, el mismo ritmo que el resto del arranque (50,6-52,6 MIPS) →
el anfitrión no se para; y con la palanca sin reinicio el invitado **no sale de la sección** (ni una alimentación más,
anillo parado en el oops, `[3.60 s]`, CPU0 en `0x40051730` con CPSR.I=1). La cámara hace lo mismo con sus oops
(`WDT:RSTREQ_STAT=0x0` → `BUG at …wdt.c:182` → `WARMBOOT`; volcados cortados a mitad). Conclusión: **el vigilante no se
toca**, la hipótesis «lo alarga TCG» se rechaza en su premisa (su factor 8-12× solo cambia cuánto trabajo cabe en los
500 ms) y los reinicios siguen a los oops: para llegar a 0 en 16 hace falta EMU-FID-LIRO-WBI (**C-30** pide la copia
cálida y los oops de la cámara). `-icount` no sirve aquí (el monitor deja de responder con `shift=0`).
Evidencia: `runs/d37-instr-1138/`, `runs/d37-conteo-exacto-20261208/`, `runs/d37-seccion-entera-20261208/`,
`runs/d37-sin-reset-klog-20261208/`, `runs/d37-instrumentacion-20261208/numeros.json`, `runs/d37-198-arranques-20261208/`;
prueba `tests/emu/test_vigilante_trabajo_invitado.py`; informe §17.27.

**Próximo paso exacto:** pedir **C-30** (copia cálida del WBI de la cámara + oops con su `Code:`). Con esos bytes,
comparar los 0x28 B de `0x43f7f5ee` contra los del emulador: si la cámara tiene datos, el bloque se modela con ellos y
se repiten los 16 arranques de `completa.arranques_perfil(16, …, hilos=2)`; si la cámara también tiene ceros y su oops
es el mismo, EMU-FID-LIRO-WBI pasa a `NO_DIVERGENCIA` y el reinicio se documenta como comportamiento del firmware. No
volver a mirar el `cxd4115-wdt`: está medido como fiel y no se toca.

## EMU-FID — D-37: el vigilante no miente; el reinicio es el camino de error del invitado (08-12-2026)

Se reproduce con la pila que termina en `190`: **8 de 16** arranques del perfil «cámara en uso» con dos QEMU a la vez
(`runs/d37-repro.out`), así que la muestra de 4 arranques era pequeña y no sana. Parche `193` = palanca de depuración
`A6K_WDT_PAUSA=1` (+`A6K_WDT_PAUSA_FICHERO`) que, al vencer, **pausa** la VM y deja en el log las cuatro CPU (con la CPSR
completa: `uncached_cpsr` no lleva I/A/F, viven en `daif`), la cadena de marcos y la pila de la CPU0, el GIC de la IRQ 153
(enable/pendiente/activa/nivel/destino/prioridad/PMR/RPR) y los dos bloques de temporizador, más el anillo klog a fichero
(con la VM parada el monitor HMP no responde). Medido: los disparos llegan a su hora (9 µs el último, 2 454 µs el peor), la
IRQ 153 está habilitada/destino CPU0/nivel alto/sin nada activo y **la CPU0 tiene CPSR.I=1** dentro de `die` →
`em_exception_monitor` → `errind_work` → `errind_delay`/`set_led`; el refresco es `watchdog_tick+0x3c` desde el *timer
wheel* (898 en 10,4 s) y sin él vence a los 500,5 ms. Lo dispara un **oops de `liro-kliro_99`** (`PC 0x43a3aa5a`, `strb
r3,[r3]` con `r3=0` en av-cam por `osal_snd_sync_msg`), ya visto el 07-12 en `runs/d33g1` y presente en 5 de 16 arranques →
ficha nueva **EMU-FID-LIRO-OOPS**. La cámara también reinicia con un oops (`WDT:RSTREQ_STAT=0x0` → `BUG at wdt.c:182` →
`WARMBOOT`), luego el modelo se queda fiel (D-37 = `NO_DIVERGENCIA`) y el límite escrito es la velocidad de TCG (la sección
de `errind` cae alrededor de los 500 ms; con el anfitrión cargado además un disparo llegó 342 ms tarde).
`completa.arranques_perfil` cuenta ahora `oops` y el hueco `peor del arranque` del tic de la CPU0.
Prueba: `tests/emu/test_vigilante_pausa.py`; informe §17.16.

**Próximo paso exacto:** abrir EMU-FID-LIRO-OOPS desensamblando `av-cam.bin` en `0x43a3aa5a` (el `strb r3,[r3]` del
`__default_cb` de `osal_uipc`) y viendo qué puntero de la lista de mensajes queda a cero tras `[LIRO]: liro resume (WBI)`
—comparar con la cámara, que oopsa con otra traza (`free_block`/`drain_array`)—; no volver a tocar el `cxd4115-wdt`, que
ya está medido como fiel.

## EMU-FID — el chip de la cámara en el modelo y el frío del reloj (07-12-2026)

**`184` entra en la pila.** La parada del arranque en frío con el chip de la cámara (D-30) no era de
contenido ni de interrupciones: `pg_de_grupo` repartía una tirada que **arranca en el plano 1** como
`page + i/planos` y se quedaba una página atrás, así que el bloque de 64 KiB de `dnflasha3` descomprimía
1 251 B en vez de 65 536 — el `mount` salía, `av-cam.bin` no, y la etapa 1 moría con `FAILED: image stage`
(1 `ldec` frente a 801-835). La fórmula buena (`page·planos + plano + i`) sale de la REA de
`mumin_map_tulist`/`mumin_ebm_convert_into_pblkgroup` y la confirman los bytes del bloque 0 (65 536 B
idénticos al `dev/nflasha3` oficial). Con el arreglo: etapa 1 completa, `LD3: Load Image WBI1 MODE#11`,
userland (`runs/arr184`), la escalera por USB **sella con el devinfo de la cámara** hasta
`SSBI Create Completed!` (`runs/esc184`) y la aceptación da 12 en verde y 0 rojos (`build-acept184c`).
`184` es la última de `orden.txt` y el defecto; las NAND de antes (4096 B de página) se reprovisionan.
Prueba: `tests/emu/test_nand_grupo_dos_planos.py`. D-30, D-32, EMU-FID-NAND184-LDEC y EMU-FID-DEVINFO-182,
cerradas.

**D-33 en frío: no era divergencia.** El invitado pedía apagarse a los ~90 s por su **autoapagado por
inactividad** (`OFF_BY_APO1`, `factor 8`, `runs/d33g1`) y por eso la captura a 140 s salía negra. Medido a
los 45 s, el frío con `rtc-persist` y `188` deja pantalla de disparo, sin aviso y una foto de 6000×4000 en
3,1 s con la hora puesta (`runs/d33-frio`); la cámara real lo confirma (C-22 respondida por el usuario).
De paso, dos averías del arnés: `aceptar.py` daba el `.dat` al verificador de `firmware.tar`, y el primer
disparo tras una pausa se lo comía el invitado (ahora se reintenta).

[Informe](../docs/reports/emu-fidelidad.md) §17.10 · [divergencias](../docs/emu/DIVERGENCIAS.md)
· [pendientes de cámara](../docs/emu/PENDIENTES-CAMARA.md).

## EMU-FID — el devinfo NAND, por bytes (05-12-2026)

Auditoría de fidelidad del emulador de máquina completa y cierre del conflicto `111`/`112`. Los bytes
de la WBI genuina 4.11 (`analysis/camera-dumps/20261128-411-wbi1`, 8 partes, SHA256 OK, 970 secciones)
tienen el bloque de 13 palabras del `devinfo` en PA `0x4cff9f40` (`lld.ko .bss+0x9f40`) y **son** los
del `111`; los del `112` (valores del emulador) no aparecen en ninguna sección, así que su comentario
era falso y el parche se retira. `151-submicro-reinicio` entra en `orden.txt` (detrás de
`139-trama-sonda`, de quien depende su contexto) y la pila vuelve a aplicar entera sobre `28455f9`.
Medido en QEMU: el arranque en frío de una NAND de fábrica da el **mismo** resultado con los dos juegos
de palabras, y la cadena que acaba en apagado (`add_off_factor: 0x13` → `0x1d` → `SUS_ERROR`) coincide
línea a línea con la de la cámara real con la 4.20, luego es estado de partida, no divergencia. Fase 3:
`scripts/emu/emu.py inject` (paquete sobre NAND en <1 s) con equivalencia probada contra el volcado de
la cámara, `camara.estado()` (estado leído de píxeles y Backup, sin OCR) y `Sesion.espera()` (espera
por evento). [Informe](../docs/reports/emu-fidelidad.md) · [divergencias](../docs/emu/DIVERGENCIAS.md)
· [pendientes de cámara](../docs/emu/PENDIENTES-CAMARA.md).

## G118 — modo monocromo real (02-12-2026)

El B&W del Picture Profile deja de ser un efecto: el tipo 8 pasa a un id propio (`0x1b`) y el `switch` de Color Mode le
da una matriz pancromática de **filas iguales** (`306/601/117`, los coeficientes Y del núcleo ×1024), de modo que el ISP
produce R'=G'=B' y el croma sale **exactamente 0** (BT.601/JPEG tienen coeficientes de croma que suman cero). Sin croma
no hay «desaturación» que valga: el archivo no guarda color. Cambios en `pp_color_patch.py` (tabla de tipos, caso del
`switch`, índice de matriz `0x12`; el conjunto de deltas pasa al `0x18` nativo —24 ceros— y la función de deltas deja de
parchearse), 5 pruebas nuevas en `tests/test_g118_mono_real.py` y las 4 de `test_g27_color_core` actualizadas. Medido
sobre `DSC03085.JPG` real: `max abs(Cb−128) = max abs(Cr−128) = 0`, −45 % de tamaño, luminancia intacta (0,85 códigos
de diferencia media). Queda la prueba en cámara (MONO-1). [Informe](../docs/gui/g118-modo-monocromo-real.md).

## G22 — sincronización del arranque de la vista (27-11-2026)

El hilo de apertura espera el gestor, el gestor de modelos y los símbolos de eventos: dos arranques fríos llegaron a la vista de disparo, uno con opacidad 0,0823. La reproducción abre la capa `0x17` pero queda negra: `model/MEDIA` = 1, `@M010` = 0 incluso tras precrearlo y `model/INDEX_PB` = 1. Próximo paso: identificar por qué no se inicializa `ModelBrowser` y su cadena de contenidos; completar además 3/3 arranques con OSD. [Informe](../reports/g22-arranque-espera-gestor-20261127.md).

## G22-PBMEDIA — colisión de la tarjeta de prueba (27-11-2026)

`SD_MEDIA=1` ya aplica la foto y el índice generados después de copiar la tarjeta anfitriona, solo en la imagen FAT. Una regresión comprueba ambas colisiones y preserva los archivos originales. Con la tarjeta actual, `SD_MEDIA_CAB=0` pasó de un índice de 512 B sobrescrito a uno generado de 128 B. En el invitado el medio llegó a 1, pero el modelo de la galería siguió en 0; el arranque sin OSD impide concluir. Esperar solo la carga de `libObj` causó SIGSEGV al abrir `view/ROOT`: experimento retirado. Próximo paso: sincronizar con el gestor y eventos inicializados (G22-PBARRANQUE-LIBOBJ), y medir G22-PBMODEL con la SD corregida. [Informe](../reports/g22-pbmedia-prioridad-indice-20261127.md).

## FILM-PB-1 — WBI y Silent: causa y solución construida (28-11-2026)

Silent son dos capas y solo una choca con el WBI. El **comportamiento** vive en `av-cam.bin`
(`nflasha3`) y es compatible: 0 de 24 432 páginas no nulas del WBI son suyas y Loader3 la recarga
en ambos modos. La **bandera y el menú** viven en `/usr` (`libObj.so` 998 de 4 254 páginas
restauradas, `viewUnified2.so` 50, `CautionConfig.so` 8, `.uxc`), y el WBI devuelve el `/usr` de Sony
congelado; con `/usr` recompuesto la instantánea queda incoherente (0/6 arranques). **Eslabón que
faltaba:** la cámara ya no fabrica su WBI — `im.elf` escribe `"warm"` en `/sys/power/state` solo si la
compuerta `0x9F44` deja, y compara un contador persistente (Backup `0x940004`) con un límite; pasado,
escribe `"mem"`. **Solución (S1) construida:** paquete 4.05 con el `/usr` del CFW Silent + `im.elf`
parcheado en 4 B (`0x9F44` → `movs r0,#1 ; bx lr`) y `--sin-wbi`: instalar → frío (menú sí, vídeo no) →
apagar con el interruptor → WBI nuevo con el `/usr` del CFW → caliente con reproducción y Silent.
Plan B: disparar Silent desde el ajuste de fábrica EFCS (`+0x210`) sin tocar `/usr`.
[Informe](../reports/film-pb-1-wbi-silent-20261128.md) ·
[evidencia](../reports/evidence/film-pb-1-wbi-silent-20261128/).

## FILM-PB-1 — la rotura es del arranque en frío, no del CFW (28-11-2026)

La revisión posterior midió una discrepancia en el mapa DMM de `/setting` que impide
crear el decodificador en 4.11. [Corrección](../reports/film-pb-1-video-dmm-20261128.md).

Diez investigaciones estáticas (init del initrd, módulos, `av-cam`/`idt_cam`, ruta del decodificador
en `libmpr`, WBI, diff fino A/B, historial de builds, alternativa «con WBI», memoria/DMA y un revisor
adversario) cierran el encuadre: **A y B no difieren en ningún parche** (A es el tar de fábrica 3.21 sin
`0700_part_image/dev/nflasha5`; los otros 71 miembros, idénticos). El fallo se localiza en el core AV —
mensaje `0x2003` «movie decoder start» con estado ≠ 0 → `0x1600F101` → `ER_MOVIE_DECODE_FAILED` — y lo
que cambia en frío es el estado, no el código: Loader3 carga 6 ficheros RAMCFG en vez de 2, no se
restaura la instantánea (estado de MPR + 12 regiones `wbimem=`) e `im.elf` recarga `av-cam.bin`; en
cambio `av-cam.bin` **no** está en el WBI (0/2 200 páginas). Corrección: el `00002003h` del anillo es el
id del mensaje, no un código. Medición nueva: `sa_dfdet.bin` vive íntegro en `0x96600000` (región
`wbimem`) y `0x96800000` —la dirección de RAMCFG— está a cero. Queda una hipótesis triple y un
experimento de 4 bytes que la separa.
[Informe](../reports/film-pb-1-busqueda-decodificador-frio-20261128.md) ·
[evidencia](../reports/evidence/film-pb-1-busqueda-decodificador-frio-20261128/).

## FILM-PB-1-VIDEO-DMM — tamaños AVC restaurados (28-11-2026)

Se midieron los tamaños activos de Sony 2014 y del mapa 2013 del 4.11, se inventariaron
los procesos archivados y los cambios de Silent, y se restauraron nueve palabras en
el mapa externo. Ambos AV-CAM alcanzan la creación de instancia al recibir
`0xAF000` en la réplica nativa. Desde las tablas del 4.11, dos reservas retenidas hacen
que la tercera devuelva `0xFFFFFEFF`. El mapa corregido permite cuatro ciclos de
reserva doble y liberación, con las dos unidades de control simultáneas.
El inicializador nativo también carga ambos archivos completos y deja iguales todos
los datos del mapa salvo los nueve tamaños.
La captura de arranque del 4.12 conserva el mapa antiguo. Añadir el archivo corregido
y su CRC al tar en una prueba estática de `wbi_lista` dejó idéntica la imagen de arranque.
El mapa corregido se instaló y verificó en `/setting` con la cámara encendida. La prueba
del mismo vídeo volvió a producir `Memory shortage` para `0x92045` y `PB_DATA_ERROR`.
La tabla DMM activa después de la instalación no se pudo leer por `/dev/kmem`.
Próximo paso exacto: verificar la persistencia del archivo, determinar una inicialización
que lo cargue y medir los extents activos antes de repetir Play. [Traspaso](../reports/film-pb-1-dmm-traspaso-20261128.md).

## FILM-PB-1 — base del control AV identificada (26-11-2026)

Se verificó en la A6000 el MD5 de `nflasha15` comprimida y de `/system` lógico.
Ambos coinciden con el tar 4.02 sin ISO. El control lógico con AV de fábrica cambia
233 bytes de un único fichero. Su manifiesto conserva `/usr` y 69 archivos más;
solo cambia `nflasha3` y su registro de integridad. Próximo paso en una prueba
autorizada: repetir el mismo MP4, con huellas y estado FBM antes de cada ensayo.
[Contraste](../reports/evidence/film-pb1-sector31-camara-20261126/5-control-av-aislado.txt).

## FILM-PB-1 — respuesta de arranque y entorno AV (26-11-2026)

El manejador recibe un estado de error y normaliza `0xF1000001` y `0xFB050001` a
`0x1600F101`. En el arranque de la prueba, DMM estaba activo y el microcódigo de
disco coincidía con Sony. El núcleo AV de cámara difiere de Sony en 233 bytes de
captura. El 3.94 limpio cambia también `libObj.so` respecto a la cámara. Próximo
paso: conservar la palabra original de fin de arranque o disponer de un control
que cambie el núcleo manteniendo las bibliotecas medidas y la tarjeta.
[Evidencia](../reports/evidence/film-pb1-sector31-camara-20261126/4-arranque-decodificador.txt).

## FILM-PB-1 — contraste del tiempo de muestra de MAH04204 (26-11-2026)

El primer `0xB051000B` no identifica la pista. El ELF comparte el buscador entre audio, vídeo
y metadatos, y distingue retorno por tabla ausente o por límite alcanzado. El error posterior
de vídeo sí pasa por `SetPlayStart` y `GetSyncSampleNoByTime`. En el archivo, el último CTS
sin editar es 180 180 y el último tiempo de presentación corregido es 179 179 (escala 30 000).
Próximo paso: adquirir el ID de pista, `startOffsetVT`, la entrada de tiempos y su límite en
el mismo intento. [Contraste](../reports/film-pb-1-sector31-resultado-20261126.md#9-contraste-del-tiempo-solicitado-y-los-límites-del-mp4).

## FILM-PB-1 — grabación y reproducción físicas del mismo clip (26-11-2026)

`MAH04204` se grabó, tiene miniatura y se decodifica en el PC. La A6000 muestra «No se puede
visualizar». Se conservaron PID y hora de inicio entre las lecturas. En PLAY se añadió primero
`0xB051000B` en `ff4PlayIf.cpp(1084)`, seguido del fallo de arranque del decodificador.
`0x31` y `fn` quedaron sin abrir y sin registrar, respectivamente. El ELF vincula
`0xB051000B` con el retorno interno `0x200` al buscar la muestra por tiempo. Próximo paso:
contrastar, con el mismo MP4, el tiempo solicitado, el límite de la pista y la rama que
produjo el retorno. [Transcripción](../reports/evidence/film-pb1-sector31-camara-20261126/2-graba-reproduce.txt).

## Arnés G22 — cierre de la VM medido en QEMU (26-11-2026)

El cierre dejaba de terminar tras `/salir` (2 ciclos medidos, 180 s agotados) por una fase sin tope
(el drenado de AVQ avanzaba 20 M de instrucciones por mensaje: 0,602 s medidos con el av-cam real) y
cuatro esperas sin plazo (`wait` de QEMU, `join` del consumidor, `puente_listo` y `cierra`). Ahora el
cierre escribe una línea por fase con segundos y `qsize`, pone tope a todas las esperas (guardar 90 s,
QEMU 30 s→SIGKILL, consumidor 8 s, puente 8 s), para el reloj antes de drenar y no avanza por mensaje;
un tope agotado imprime `cierre: FALLO` y sale con rc 1. `lanzador.parar()` ya no lanza: escala a
SIGKILL y devuelve qué pasó. Medido en QEMU con perfiles propios: **5 de 5 ciclos con rc=0 y cierre de
8,0 s (7,4 s en `guardar`)**, estado de ~123 MB íntegro, sin QEMU del perfil ni `core`; ciclo extra por
el lanzador con `parar()` sin excepción. Límites: `qsize=0` en los seis cierres (no se midió el drenado
con backlog AVQ en QEMU) y el `-11`/245 de G22-ARR3 no se reprodujo ni se descartó. Además, el paquete
privado ya transporta el código: `artefactos/codigo-harness.patch` (3c26da40..b5dbe1b8) con su fila en
`SHA256SUMS`, base fijada en `MANIFIESTO.md`, instalación limpia verificada (74 pasan, 7 saltan) y
publicado en `nicolvus/a6000-handoff-context`, rama `harness/arnes-completo`.


## FILM-PB-1 — causa raíz FBM y arreglo identificado (26-11-2026)

### FILM-PB-1 — revisión y corrección del diagnóstico físico (26-11-2026)

El verificador exige los bytes de la tabla, el sector y el OM correctos. El clasificador distingue captura incompleta, traducción de éxito y origen observado. La captura física queda pendiente de correlación por PID y tiempo. Próximo paso en sesión autorizada: verificar `fn`, registrar un clip normal y contrastar sus datos FBM con la reproducción antes de medir persistencia. [Resultado auditado](../reports/film-pb-1-sector31-resultado-20261126.md).

### FILM-PB-1 — arreglo del sector FBM `0x31` (26-11-2026, verificado en arnés)

El sector que falta es el `0x31` (idx 10), de `userID 0x04/0x21` con **OM 6 (M2PS)** y **media 3 (MS1)**.
El cerrojo es `0x2B3000` saltando las filas de `0x9D23FC` con `fn == 0`; lo escribe
`EntryWriteBaseDataFunction` (`0x2B1DEC`, consola `EWBDFD`, test de fábrica `LTC`). Vía de consola
verificada con la imagen real de `nflasha4` en el arnés: `FBM LTC 1` + `FBM InitB 6 3` → idx 10 con
handle y `BkRead(0x04,3)` de `0x10100001` a `0`, persistiendo tras reinicio (1 300 B escritos). El anillo
del monitor está documentado (`libmpr+0xA4FD88`, cabecera lectura/escritura, datos en `X+0x10`, CR como
terminador) y `tools/camera-ptrace/ptcall` + `fbm_ring.sh` lo depositan desde la cámara. Alternativa sin
telnet: parche de 68 B en `libmpr.so` (`0x7126E6` → cueva `0x93B000`) y paquete 3.95 auditado, con vuelta
atrás 3.96.


La tabla de sectores del backup FBM (`0xA3699C`, 30 entradas × 0x14, `+4` = handle) tiene solo 4 entradas
con handle en el volcado de RAM del 20-10; foto y vídeo están a 0. `ReadFirstPackData` (`0x2B3948`)
devuelve `0x10100001` en `0x2B3A28` cuando `[entrada+4]==0`, lo que deja `Err RcsBackupTblData`,
`0xB0800001` en mp4Ifo (1749) y ninguna IFO cargada: la guarda A del reproductor (`0x447810`) produce
`0x1A` en `0x437C0A`. `FBM::Init` (`0x2B4820`) solo registra sectores existentes
(`CheckExistSector == 0x45`) y no crea ninguno; el anillo de `nflasha4` nunca tuvo más de cinco
`fileType`. Corregido el «`FlashLib::Init` sin llamante»: lo llama `0x7126E2` y el log de arranque trae la
geometría DFB. Arreglo: `BackupMgr::InitBackupData(OM, mediaID)` (`0x2B43F0`) o la consola
`InitB [OM] [MediaID]` (`0x2B5B5A`), y reiniciar MPR. Cuatro auditorías independientes:
[mp4ifo-1749](../reports/film-pb-1-sub-mp4ifo-1749-20261126.md),
[tabla-readers](../reports/film-pb-1-sub-tabla-readers-20261126.md),
[nflasha4](../reports/film-pb-1-sub-nflasha4-20261126.md),
[executility](../reports/film-pb-1-sub-executility-20261126.md); síntesis en
[causa-fbm](../reports/film-pb-1-causa-fbm-20261126.md).

**Checkpoint 26-11-2026 — vía de consola que registra el sector `0x31` (arnés, sin cámara).** Hecho/medido:
la consola sola no crea nada porque `GetSectorHandleFromOperatioModeAndMediaID` (`0x2B3000`, único llamante
`0x2B406A` dentro de `WriteBaseData`) **salta las filas de `0x9D23FC` con `fn==0`** (`0x2B301A`) y las 37 están a
0; el único escritor de `fn`/`arg` es `BackupMgr::EntryWriteBaseDataFunction` (`0x2B1DEC`), expuesto como
`FBM EWBDFD [user] [media] [adrs]` y, como test de fábrica, **`LTC 1`** (`0x2B5598`). En el perfil `nf4` con
`NFLASH4=1` sobre copia del volcado: `FBM LTC 1` (o `EWBDFD 4 3 0`) + `FBM InitB 6 3` ⇒ `0x2B3000(6,3)` de
`0x10800010` a 0 e idx 10 = `0x31`/`h3`/`+8=1`/`om6`; `BkRead(0x04,3)` = `0` (`LTC 1`) / `0x10100003`
(`EWBDFD`), antes `0x10100001`. Persiste: `WBI` y reinicio real reconstruyen con `CheckExistSector==0x45`, sin
órdenes. Escribe 1 300 B en `nflasha4` (páginas `0x9D400`, `0xBD780`, `0x380000`; sin la tercera `+8=0`).
Negativos medidos: `ChgSec 6 3`, `ChgSec 4 3`, `CRFB`, `INRFB`, `DRWBI`, `WBI` → 0 B y ningún alta; `ChgSec` no
puede crear (exige handle de origen, `0x10100006`). Bloqueado: falta la cámara. Informe:
[consola/0x31](../reports/film-pb-1-sub-consola-sector31-20261126.md). Próximo paso exacto: en cámara, teclear
`FBM LTC 1` + `FBM InitB 6 3` en el monitor EX-PC, reiniciar MPR y leer `base+0xA3699C` y `BkRead(0x04,3)`.


### FILM-PB-1 — parche C: el sector `0x31` se crea **por la vía de consola** y persiste (26-11-2026)

`build/cfw_fbm_sector31_c/libmpr.so` (sha256 `831142ae…378e`, 88 B previstos: gancho `0x7126E6`→`0x93B000`
+ cueva de 82 B) hace, tras `FBM::Init` y sólo si `0xA3699C[10].handle==0`, lo que la consola:
`EntryWriteBaseDataFunction` `0x2B1DEC` para `(4,3)` y `(0x21,3)` + `InitBackupData(6,3)` `0x2B43F0`
(→ `WriteBaseData` → `CreateSector32` → `TermSectorData` → `Sync`). Medido en el arnés (`NFLASH4=1`, D1):
1.er arranque 1 300 B e **imagen byte a byte igual a la de la consola** (`6d2ab43a…`, página de control
`0x9D400` = `56c0b96d…`); **2.º arranque con el `libmpr` de fábrica** → idx 10 `0x31/h1/+8=1/om6`,
`CheckExistSector=0x45`, `BkRead(0x04,3)=0x10100003` y **0 B** escritos ⇒ **persiste**; con el parche
cargado y el sector ya presente, **0 B** (guarda antes de toda llamada: 0 escrituras por arranque).
Corrección de código: `0x2B3F7C` (llamada por `WriteBaseData` en `0x2B4130`) **sí** ejecuta el `fn`
registrado (`blx r3` en `0x2B3FC8`, `r0=arg`) ⇒ con el dummy de fábrica `0x2B5185` el arranque se cae
(control negativo `runX-control-fn-dummy/`) y el parche registra un stub propio `movs r0,#0; bx lr`.
[Informe](../reports/fbm-sector31-c-persistente-20261126.md) ·
[evidencia](../reports/evidence/fbm-sector31-c-20261126/README.md). Próximo paso exacto: empaquetar ese
`libmpr` en el `.dat` (otro agente; comprobar que el `libmpr` de base del paquete es `9a74a3bb…`) y, con
autorización, probar en cámara que un clip de vídeo se reproduce tras el arranque parcheado.

> **E26 R9 parcial:** [revisión](../docs/capture/e26-r9-bootrom-ram-execution.md) corrige R8: CRC-32, copia por tipos distintos de 0 y 0xffff; parser R8 no válido. Falta emular la ruta, demostrar RAM ejecutable y señal física.

**R6 fase 1, checkpoint:** [BLDR](../docs/capture/e26-r6-recuperacion-bionz.md). PMCA payload local byte a byte igual a upstream 0ce3c7e8, gitlink plataforma 85bcb545. ELF extraído y REA: un safe/cuatro normales, normales die0/plane0, metadatos descartados, error => trama vacía; wrapper rechaza estado 1 de ECC tolerado por Loader2. Mapa condicional de 480 KiB con una trama normal perdida; ID/error desconocidos. Cola INFO6 die0/plane1/block2/pages0–20 sin correspondencia adquirida. Regresión inicial falló por inspector inexistente; implementado, 3 pruebas, ruff/mypy pasan. Sin cámara. Próximo paso exacto: verificar límites del selector en los primeros 43 folios y localizar orientación CN4906 en SIDE A.

## G22-REPRO — la SD emulada trae `AVF_INFO`; el firmware lo consulta y el índice real sigue faltando (26-11-2026)
Arranque en frío del arnés G22 (`live.py`, perfil `repro`, puerto 8650) con `SD_ESTRUCTURA=1` y un
`DSC00001.JPG` real (1536x1024) en `DCIM/100MSDCF`: `sd_image.py` crea `AVF_INFO/{AVIN0001.INP,.BNP,.INT,PRV00001.BIN,STAT0000.BIN}`
a 0 B (contenido no inventado, no hay volcado de tarjeta en el repo) y `MP_ROOT/100ANV01`; 5 tests en
`tests/test_gui_sd_image.py`. MEDIDO: `libmpr` consulta `ms:/AVF_INFO` y sigue con `PRV00001.BIN`, las tres
`AVIN0001.*` y `STAT0000.BIN` (24 disparos de `FindFirst` en `libmpr+0x13e474`, rutas decodificadas);
`Fsys_MountAsync("/dev/mmca") OK 'A'` y el manejador del recuento `libmpr+0x620028` se ejecuta. Estático:
«hay medio» en `libmpr+0x1d1774` ⇔ `FindFirst("ms:/AVF_INFO")==0` (`0x2109` falla). SIGUE FALLANDO: la tecla
Reproducción `0x1f7` no abre ninguna vista (solo cambia AF-S→MF) y el recuento no sale numérico; el volcado
del disco del invitado (`POST /sd-volcado`) es idéntico al de arranque, así que la cámara no crea ni repara el
índice. Informe: `docs/gui/g22-reproduccion-sd.md` (bloque PARA PENDIENTES: fila G22-REPRO). Próximo paso
exacto: arrancar con `TRACEFN2=615928,620246,620262,62059c` (¿llega la fórmula del recuento?) y trazar la acción
de la tecla `0x1f7` en `InputService`→`viewManagerIf::openView`. Sin cámara.

## H3 — Eye AF dentro del CFW: 2 bytes en `av-cam`, sin APK (28-11-2026)
El usuario descartó la app (`ar.eyeaf`) y pidió que el Eye AF «venga directo en el cfw». Se parchea el
selector de fuente del área de AF: en `0x437b7200` el firmware sólo usa los ojos si el modo de área es 2
(y el 1 para el ojo izquierdo); `0x437b723a` `022e` (`cmp r6,#2`) + `0x437b723c` `38d1` (`bne`) desvían
cualquier otro modo al marco de cara. El parche escribe `0x437b723c = 00 bf` (`nop`): todos los modos
caen en la prioridad ojo2→ojo1→ceros, con el aviso `Eye data is invalid…` intacto y sin tocar el detector
(`Camera::FC::Drv::ProcessEdt`), la conversión ojo→rectángulo ni `ReplyForTouchShutter`. Nuevo
`scripts/cfw/eye_af_patch.py` (`apply_bytes`/`restore_bytes`/`allowed_addresses`, CLI `--apply/--check/--revert`,
SHA y tamaño de la 3.21 fijados, aborta si los bytes no son los esperados) y enganche en
`scripts/e25_27/build.py::apply_patches` tras selector y C3-B, con comprobaciones de diff autorizado, sin
solape y reversión exacta; el `nflasha3` del constructor sale ya con Eye AF. Pruebas: 7 en
`tests/test_eye_af_cfw_patch.py` (desensamblado del sitio, sólo 2 B, idempotencia, reversión con SHA
idéntico, CLI, tamaños ajenos) y 27 en `tests/test_e25_27_build.py` (cadena, determinismo, emulación);
el contenedor pasa a cambiar los bloques `{0, 39, 48, 57}`. Límites: sólo cambia **qué** fuente usa el
área de AF, no **cada cuánto** se pide (la continuidad sigue dependiendo de AF-C; cadencia
NO_VERIFICADA), el efecto en cámara es NO_VERIFICADO y no se ha instalado nada.

## FILM-PB-1 — paquete 3.94 con el `av-cam` de fábrica 3.21 (26-11-2026)
Artefacto offline para separar núcleo y userland: `build/cfw_avcam_limpio/pkg-3.94/package-3.94/firmware_packed.dat`,
sha256 `2a6fd62ff4ed0e63af31a73a2dfb0b261700515147c421f8026b9463dd284c1c`, versión **3.94**, Darwin v3 y sin `nflasha5`
(mismo criterio que la 3.93). Base `build/cfw_func393/pp/base-film.tar`; se sustituye `AV-CAM.BIN` en la FAT de `nflasha3`
por el de fábrica (`b60c845c…6bb9` = `build.AVCAM_SHA256`), se recomponen los 369 bloques TPZL y `part_image.sum`
(`0,b5b1ca79,00af4e00,…`); de los 104 miembros del tar solo cambian `nflasha3` (11 504 128 → 11 488 768 B) y su línea de
suma, y de los ficheros de la FAT solo `AV-CAM.BIN` (34 013 B distintos). Atribución: 40 B de los parches del «3.38»
(2 zonas, `0x300472..0x300488` y `0x38F1AA..0x38F1C2`) + 33 992 B de PP del núcleo/Silent r5/S-Log3/B-N/Hi-Light/
películas/ISO (25 zonas de código ≤112 B entre `0x26172C` y `0x7746FE`, 7 de tablas en `0xA6E290..0xA76E6A` — la mayor de 33 084 B — y una de 60 B en `0xAC04A8`; A∩B=19). Verificado byte a byte en el tar y otra vez a través del `.dat`
cifrado; auditoría 27/29 (las dos rojas son las comprobaciones de identidad del núcleo, que solo conocen variantes
parcheadas). NO instalado. Informe: [paquete av-cam limpio](../reports/film-pb-1-sub-paquete-avcam-limpio-20261126.md).

## FILM-PB-1 (sub) — qué tocan exactamente los parches de código del `av-cam` (26-11-2026)
Comparado byte a byte el `AV-CAM.BIN` del paquete `pp` (`build/cfw_func393/pp/base-film.tar`) con el de fábrica
3.21: **34 013 B distintos en 659 tramos exactos** (los «33 rangos» del informe del 26-11 salen de unir huecos
≤16 B). Reparto medido: **233 B integrados** (tres estados G22 + Silent r5, 8 sitios) y **33 780 B del proyecto**
(32 437 de curvas, 1 164 de cuevas, 72 de ganchos en 25 sitios, 107 de tablas); corrige los «40 B + 33 992 B» del
paquete 3.94 y el «~32 084 B» de tablas. Ninguno de los 25 parches de código cae en códec/muxer/decodificador/IFO
(**0 B distintos** en `0x435C–0x4361` y `0x4390–0x4398`): están en color/gamma (`CAMERA_MAIN_CC`, LUT de 96 puntos
`0x43853200/0x438538e4/0x43853c70`, `Camera::YC::job_apc_{gain,coring}_stl`), S-Log3, S-Gamut3 y en el transporte de
ajustes de captura (constructor del paquete `0x0c`, envío a Darwin, copiador de `cap+0x41c/0x41d`). Curvas y cuevas
viven en un hueco de **40 020 B** (`0x43FAF28C..0x43FB8EDF`) a cero y sin referencias válidas en 3.21. **Conclusión:
ningún parche del `av-cam` puede romper la reproducción («NO»)**; lo único abierto es que ese hueco sea RAM viva del
decodificador (medida: leer `0x43FAF290` y `0x43FB7528` al arrancar y tras intentar reproducir).
[Informe](../reports/film-pb-1-sub-avcam-parches-20261126.md) · [evidencia](../reports/evidence/film-pb-1-sub-avcam-parches-20261126/).

## FILM-PB-1 (sub) — «modo con movie=0»: descartado como causa de la reproducción de vídeo (26-11-2026)
`MemInfo::Type2Mode` (`0x5F699C`) solo depende de `(type, subType)` y de **`m_systemType`**, constante de compilación escrita una única vez en `MemInfo::Init` (`0x5F755C`, `str` del literal 1); no lee HDMI, flash, tarjeta, batería ni menús. La cadena es única: `GetMemoryInformation` (`0x4284AC`, 33 llamadas) → `StreamAreaAllocate` (`0x5F7BE8`, Type2Mode en `0x5F7C40`) o `ChangeAllocate` (`0x5F7F1C`, en `0x5F7F44`) → `DistributeBufInfo`. Los cinco modos con movie=0 son **trabajos de foto**: `Still Rec`(3,8)→0x03, `Still Pb`(1,8)→0x06, `Still Dubbing`(0x0B,8)→0x12, `Still Pb RAW`(0x1B,8)→0x20, y 0x13 no lo pide nadie con `m_systemType=1`. La entrada en reproducción de vídeo (`0x437A40`–`0x437AC4`, `EnterMoviePbStillRec`, `feaCorePbCaptureApi.cpp`) toma `type` de la tabla `0x85AA54` = {`Movie Pb`, `Movie Pb 3D`}, pide reparto **nuevo** (`r2=1`) y cambia a **0x0E con 20 MiB**; si el reparto falla aborta antes de `SetUpPlayerInstance` (`0x437AA8` `cbz`), pero `areaTblMode` ya se había escrito (`0x5F7C7C`). Corregido además el nombre de los modos: la tabla real es `0x9DF094` `{id,ptr}` con `id 0 = Movie Pb` (el informe anterior la leía desplazada). Queda como medida en cámara: `0x9DECAC` / `0xA4F478` / `0xA4F4A8` y las cinco líneas de `libmpr`. [Informe](../reports/film-pb-1-sub-modo-camara-20261126.md) · [evidencia](../reports/evidence/film-pb-1-sub-modo-camara-20261126/).

## FILM-PB-1 — el log real de la cámara: NTSC, IFO sin cargar y lectura del volumen rota (26-11-2026)
El dump `analysis/camera-dumps/ram-servicio-20261020/ram_0x80000000.bin` (1 GiB, por SWD, **anterior al CFW 3.93 del 24-11**) conserva el anillo de log del proceso MPR en VA `0x82DF9300`–`0x82DFC400` (130 líneas, extraídas y reproducibles con `reports/evidence/film-pb-1-log-real-20261126/extraer_anillo.py`, SHA-256 del dump `f96c6152…fdbf`). Tres pruebas directas: (1) **la cámara es NTSC** — `[AVIMMGR][MS1]SetLoadInfo : TvSystem is NTSC, frameRate 3`, con frameRate 3 = 30000/1001, el de los siete clips: la premisa PAL del «diagnóstico cerrado» es falsa; (2) **ningún IFO se carga** — `MountCmd : Flash Mount Error` en `/dev/mmca`, `GetDeviceInfo : ER_SEQUENCE DEVICE Unmounted`, `[MP4IFO] ### mp4Ifo faild at IF/mp4Ifo_General.cpp(1749|1340) ErrCd: 0xB0800001`, `LoadSub : MP4 Load Error` (AVCHD `0xA0100003`, XAVC `0xB0800005`, MP4 `0xB0800001`), `CreateAndLoad Error` (`0x31000006` → `0x32400001`) y `LoadExec : Flash Load Error`; (3) **no es solo vídeo** — en reproducción de imagen: `[CACHE]BUFFER SIZE TOO SMALL : 00000000`, `Failed to dfs::seek offset=0x0049CE00 errcode=0x0E100001` y `Failed to read errcd=0xC3000101`. El intento de reproducción deja `[AVI]CS_AviAcsr::Unknown Function[0x20]` + `[AVI][PLAY] sources/avi_if/AviSeqPlay.cpp Error=[ER_BADARG] Line:10332`, y la BD de respaldo falla en las tres capas (`CheckSalvageStatus() 0xA0100003`, `Err RcsBackupTblData`), que es justo lo que consulta «Recuperar BD imág.». El `0:02` queda explicado por `[MprCnv] Warning ResumeInfo Structure Size is different! sizeof(MPR::RSMPoint): 64, sizeof(PubResume::ResumeInfo): 60`. **Causa material: el IFO no se carga del volumen**; la guarda A falla por el mismo motivo que la B (`GetInhInfo` devuelve error con el `mp4Ifo_If` sin *loaded*) y el mutex del `mp4Ifo_If` es el eslabón que lo hace visible, no la causa. Antes de flashear nada: miniaturas de foto, otra tarjeta formateada en la cámara y reproducir sin tarjeta. [Informe](../reports/film-pb-1-log-real-20261126.md).

## FILM-PB-1 — REENCUADRE: la cadencia no es la causa; falla el mutex del mp4Ifo_If (26-11-2026)
Dos pruebas de la cámara en mano refutan la línea de la cadencia: el clip convertido a 25p da «No se puede visualizar» y **un clip grabado por la propia cámara tampoco**. «Recuperar BD imág.» no cambia el síntoma, la miniatura no aparece y el vídeo sí se lista. Del árbol de salidas de `FUN_00437BC0` solo dos filas producen el mensaje de la cámara (guarda A `0x437C0A`, guarda B `0x437C3C`). **A queda descartada con clip propio**: es una comprobación de capacidades por bits sobre `[core+0xDB8]` (con máscara 0 devuelve 1, `0x447AC8`→`0x447AE0`) y el único desacuerdo `TvSystem` cae en `info[0]`, mientras la guarda de vídeo lee `info[1]` (máscara 6 ⇒ dos `AviMMgr::GetPlayMovieStatus`); no hay camino que deje basura (memset + `0x018000FF`/`0x80000000`). **Falla B, y falla antes de mirar el formato**: `isSupportContent` (`0x61A8F0`) llama primero (`0x61A9E4`) a `Mp4IfoIf::GetPlayThumbnailInfo` (`0x6E8430`), que no decodifica ni abre el fichero: en `0x6E845A` toma el mutex del `mp4Ifo_If` (`0x5BAD00`, `ifoFramework_Semaphore.cpp`) y, si falla, devuelve el literal `0xB0100002` (`mp4Ifo_If.cpp(0x1AF)`) sin tocar el MP4. Ese mutex es un try-lock no recursivo: `[obj+4]` solo lo escriben ctor (`0x5BACE0`), release (`0x5BACC6`) y acquire (`0x5BADC2`), y solo puede quedar a 0 si otro hilo lo retiene (fuga de release) o si el handle quedó colgante (el destructor `0x6E81BC` libera el semáforo y no limpia el puntero). Un solo fallo ahí explica el `0x1A`, la ausencia de miniatura de vídeo y que la duración se tome del índice (`0:02`). Descartados además: decodificador H.264 (está fuera de Linux, en `av-cam` con microcódigo `ZM_AVCD*` de `/usr/sabin`; su fallo sería posterior a `PbStart` y las miniaturas JPEG seguirían saliendo), versión del `av-cam` del paquete (es el de 3.21 + 40 B integrados + 34 KB de tablas de curvas; `vmlinux.bin` e `initrd.img` son byte a byte los de 3.21), BD/catálogo, NVRAM y parches de la ruta de reproducción. Artefactos listos: `build/cfw_bypass_guardas/libmpr.so` (guardas anuladas en `0x437BFA`/`0x437C2C`, 8 B, sin relocaciones), paquete con WBI (`build_package_nflasha15.py` sin `--sin-wbi`, dry-run 20/20) y el 3.21 oficial verificado. Prueba gratis en cámara: encender y pulsar reproducción antes de que se generen miniaturas; si así va y luego no, es fuga del mutex. [Reencuadre](../reports/film-pb-1-fallo-global-pb-20261126.md) · [ifoFramework](../reports/film-pb-1-sub-ifoframework-20261126.md) · [guarda A por bits](../reports/film-pb-1-sub-guardaa-bits-20261126.md) · [decodificador](../reports/film-pb-1-sub-decodificador-20261128.md) · [arranque/WBI](../reports/film-pb-1-sub-arranque-wbi-20261128.md) · [bypass](../reports/film-pb-1-sub-bypass-guardas-20261126.md).

## FILM-PB-1 — diagnóstico cerrado (SUPERADO): cámara PAL con clips NTSC (27-11-2026)
Enum de cadencia verificado por dos tablas (`0x686A34`, `tbb` de `0x77AF2C`) y por el mapeo 1..10→0..9 de `0x6E0CD6`: 0=24000/1001, 1=24, 2=25, 3=30000/1001, 4=50, 5=60000/1001, 6=100, 7=120000/1001, 8=200, 9=240000/1001. `TvSystem==1` es PAL (acepta 24p y 25/50/100/200) y `!=1` NTSC (24p y 29,97/59,94/119,88/239,76). Los siete clips son enum 3 y ninguno se reproduce: solo una cámara PAL lo explica, y una PAL no puede haberlos grabado. La cadencia entra por `GetPlayThumbnailInfo` (`0x6E8430`) desde `mp4Ifo_AVISequence` (`0x6E0AB8` → `0x1D7022` → `0x21F1F4`) y se escribe en `+0x124` desde `+0x100`; no está en `uuid`, `avc1` ni `AVIN0001.INP`, y `mdhd.timescale`/`stts` dan 25,000000 en el fichero convertido. Bypass evaluado: un solo consumidor (`0x447F52` desde `0x437C2C`), parche mínimo de 2 bytes (`0x61AA04`, `0x61AA30`) que conserva el rechazo por miniatura, pero la guarda A (``GetInhInfo`` `0x67B6E0`) también compara TvSystem. V2 (exponer el menú) descartada por inútil: `getValue`/`setValue` son `return 0` y `ActionNtscCaution::execute` exige `0x01070148==1`, que vale 00 en los 62 volcados. [Diagnóstico cerrado](../reports/film-pb-1-diagnostico-cerrado-20261127.md).

## FILM-PB-1 — NVRAM sin rastro de cambio PAL/NTSC (27-11-2026)
Leídas las 16 102 propiedades de los 64 volcados de NVRAM (`pmca.backup.BackupFile`; 32 parejas `backup_flash`/`backup_mem`, del 20-10-2026 al 22-11-2026): los cuatro únicos valores con forma de sistema de TV (`0x115002b`='N', `0x10706b1`='P\x01', `0x3c0412`='P', `0x69007c`='P') son idénticos en todos los volcados, y de las 176 propiedades que cambian entre el primero y el último (ajustes de las sesiones de pruebas: subsistemas 0x58 81, 0x107 49, 0x59 13, 0x3 7, 0x3c 6) ninguna es un selector N/P. `analysis/gui/process-bindings-a6000.json` lista `CustomNTSCPALSelection` como elemento sin id de respaldo. Conclusión: el sistema de TV no vive en la NVRAM y no ha cambiado; es fijo por firmware/región. Límite: no hay volcado posterior al CFW 3.93 (24-11). [Informe](../reports/film-pb-1-nvram-pal-ntsc-20261127.md).

## FILM-PB-1 — causa probable: sistema de TV frente a cadencia (27-11-2026)
Segunda tanda de subagentes (guarda B, motor, resume, AVIN, guarda A) y comprobación directa: `AviMMgr::isSupportContent` (ELF `0x61A8F0`, vtable `0x8E6E58`) devuelve 0 —y por tanto `0x437C3C` pone `0x1A`— cuando `TvSystem()` (`0x1EEFDC`) no casa con el `frameRate` del contenido (`[msg+0x124]`, 0..9): con `TvSystem==1` (PAL) valen 24p y 25/50/100/200 (enum 2/4/6/8); con `TvSystem!=1` (NTSC) valen 24p y 29,97/59,94/119,88/239,76 (enum 3/5/7/9; tabla en 0x686A34 y tbb de 0x77AF2C); >9 es «Unknown frameRate»; y hay un segundo rechazo si `GetPlayThumbnailInfo` (`0x6E8430`, selector `0x1F`) falla. Los clips son 30p (par, NTSC) y la cámara muestra `1-1-2014`, señal de ajustes reseteados; el firmware lo dice en `string_spanish.uxc` («Selector PAL/NTSC», «Imposible funcionar ya que el formato de película actual (PAL/NTSC) y el formato de película del soporte no coinciden»). Arreglo propuesto sin flashear: copiar los vídeos al PC, cambiar «Selector PAL/NTSC» al sistema contrario (NTSC para 30p) y reproducir; refutación: si el ajuste ya estaba en NTSC o el cambio no arregla, seguir con la traza del kit. [Informe](../reports/film-pb-1-causa-sistema-tv-20261127.md).

## FILM-PB-1 — nueve investigaciones en paralelo (27-11-2026)
Reparto: wbi, catálogo, kit de captura, restauración, motor, tarjeta, logs, clip y arnés. Resultados que cambian el estado: (1) `FUN_007211B0` es ELF `0x7111B0` y solo 6 de 65 536 entradas dan `0x1A`; los dos `bl` del manejador son `0x437C7E` (tras `0x447DA8`, hacia `vtable+0xB4` = `AviMMgr::MovieReadStart` `0x608698`) y `0x437CFC` (tras `PbStart` `0x307F54`, que devuelve 0 siempre según el motor, luego sería muerto). (2) Corrección de offsets: bloque `PbTimeInfo` en modelo+0x534, duración en 0x5AC/0x5B0/0x5B4, posición en 0x594/0x598/0x59C, cuadros en 0x5CC; 0x90…0x108 era `PbStatus`. (3) El catálogo queda descartado como fuente del `0:02`; gana la hipótesis del punto de reanudación (`Get/SetContentResumePoint` `0x8CAE60`/`0x8CB4B2`). (4) El índice de películas es `AVF_INFO\AVIN0001.INP` en la raíz del volumen (`nDuration` ms, `Duration90kHz`), no `M4ROOT\MEDIAPRO.XML`. (5) El MP4 es conforme al grabador. (6) El WBI no cubre `av-cam` ni `idt_cam` y el manejador no consulta el modo de arranque. (7) Logs: 4 líneas incondicionales a stdout de `im.elf`, búfer `0x83400000`. (8) `scripts/camera_filmpb1_trace.py` probado en seco (`--dry-run` EXIT 3, `--autotest` OK). (9) El arnés reproduce el mecanismo en Unicorn (`mpr_pb.py`, 8 pruebas verdes) pero no con un MP4 real. Plan P0–P3 en [camino final](../reports/film-pb-1-camino-final-20261127.md).

## FILM-PB-1 — auditoría del CFW instalado (27-11-2026)
Comparado byte a byte `build/cfw_func393/pp/files` contra el `/usr` de Sony 3.21: 32 ficheros distintos (5 `.so` parcheados, 22 `string_*.uxc`, `MANIFEST.json`, `SHA256SUMS`) y **`libmpr.so` ausente**, así que el productor del `0x1A` es código de fábrica. En `libObj` cambian 41 rangos / 506 B: 26 en `.text` en los puntos de `patch_libobj_pp.py`, `patch_libobj_ppeco.py` y `patch_libobj_eco.py`; fuera de `.text`, cabecera ELF (`e_shoff`/`e_shnum`), seis entradas de la tabla de descriptores PP en `.data.rel.ro` (marca 8→12 elementos, puntero a tabla de la cola) y `DT_REL`, que pasa a una copia byte a byte de `.rel.dyn` en un `PT_LOAD` añadido. Ninguna de las doce direcciones conocidas de la ruta de reproducción (`0x8C9BAE`, `0x8CC958`, `0x8CCDE0`, `0x8E95B0`, `0x42D5DC`, `0x42F7EC`, `0x41C964`, `0x4310BC`, `0x7258F8`, `0x942156`, `0x94A8A4`, `0xFD9248`) cae en un rango modificado y el mapa de errores es idéntico. Cámara no accesible (sin ping, sin USB, sin adb): la discriminación física queda pendiente. [Informe](../reports/film-pb-1-auditoria-cfw-20261127.md).

## FILM-PB-1 — productor de 0x1A cerrado estáticamente (26-11-2026)
Localizado el despachador del hilo FeaCore (`FUN_00429C38`, VA ELF `0x429C38`) y su `case 0x4000001D`, que llama al manejador real de PlayMovie (`FUN_00437BC0`, `0x437BC0`). Ese manejador produce el estado `0x1A` en tres puntos: guarda de capacidades sobre `[core+0xDB8]` («Pb Disable!! ref) dsm get»), guarda de contenido soportado por `vtable+0x58` («Detect UnSupported Content ») y traducción del último error cuando falla `MoviePlayerIf::PbStart` (`0x307F54`; `FUN_007211B0` tiene seis sitios que devuelven `0x1A`, p. ej. `0x1C00001A`). `0x1A` no es timeout, RAM ni demux: con una guarda fallida no se llama al motor. Falta discriminar el camino (log de MPR o breakpoints de un solo uso en `0x437C0A`/`0x437C3C`/`0x437CFC`). Del `0:02` se localizaron los campos del modelo (`M_SinglePbBase_Utils` en modelo+0x90: `m_durationOfContent` en +0x108, `m_pbTimeInContent` en +0xF0, h/m/s) y el camino de catálogo `MprIf::GetMovieContentProperty` (API `0x41000067`, `contentsDuration`), sin demostrar el enlace. [Informe](../reports/film-pb-1-productor-mpr-20261126.md).

## FILM-PB-1 — traspaso de traza física (25-11-2026)
La captura enlazó retornos inmediatos 0 de EnterMoviePb/PlayMovie con una finalización asíncrona `PlayMovieCmp: MPR::ER_FAILED=0x1A`, traducción a ObjPlayer 7 y caution 0x135. Causa raíz abierta. El usuario aportó MAH04198: 9,5095 s, 285 cuadros, vídeo decodificado completo sin errores; pantalla 0:02. Se archivaron las trazas válidas y se señalaron como inválidas las direcciones mal sumadas, el watchpoint derivado y los dos intentos repetitivos del callback MPR. Al entregar no quedan trazas físicas activas. [Informe y siguiente tarea concreta](../reports/film-pb-1-traspaso-20261125.md).

## FILM-PB-1 — control de arranque y descriptores (25-11-2026)

Verificados el tar/DAT 4.04, las tablas ELEM/D de 4.02 y las cadenas de configuración DMM del WBI de Sony. La 4.02 no tiene descriptores nuevos activos. El WBI contiene ambas rutas del mapa principal, sin demostrar qué mapa queda activo ni una reserva fallida. [G111 §14.1](../docs/gui/g111-film-receta-gui-iconos.md#141-verificación-de-los-dos-pendientes-offline).

La auditoría posterior trazó Play AVC → `AllocWorkMemory` → AllocNew DMM y contrastó el init del módulo con la reanudación de los extents. Se validó la salida de error en Unicorn con los bytes originales y respuestas sintéticas. [G111 §14.2](../docs/gui/g111-film-receta-gui-iconos.md#142-conexión-entre-arranque-dmm-y-decodificación-avc).

Réplica integrada posterior: 12 ejecuciones sobre Sony y los binarios extraídos de los tar 4.01/4.02. Las respuestas controladas suficientes llegan a la apertura y las tres clases de error devuelven 0xffff0001 en las tres builds. El fallo físico aún requiere sus entradas reales. Script y trazas en G111 §14.3.

Auditoría del protocolo: comando 1 = AllocNew, comando 5 = Open. Corregidos G111 §14.2–14.3. El mapa integrado carece de los cinco tipos auxiliares AVC; el asignador ARM original devuelve −3 para todos (6 tests). Se desconoce la tabla externa efectiva en el fallo. G111 §14.4.

Recuperados mapas externos de dos volcados FAT históricos, idénticos y con los cinco tipos AVC presentes. La rama 0 usa otros tipos (0x92043/0x92044), con tamaños declarados suficientes; la réplica forzaba rama 1. G111 §14.5 corrige el límite anterior y retira la ausencia de tipos del mapa histórico como explicación.


### 09-12-2026 (4.ª sesión) — la AE ya recibe la escena; el tope de ≈1 s sigue sin localizar

El modelo 203 escribía el Tv medido en el objeto de la AE con `address_space_write` y el invitado lo
pisaba. El **204** (`scripts/emu_pruebas/parches/204-medida-ae-ventana.patch`, en `orden.txt`) lo sirve
como **ventana de memoria** de 2 B por campo con prioridad sobre la DDR: cualquier lectura de
`[AE+0x154]` / `[AE+0x164]` / `[AE+0x1C]` devuelve la medida y las escrituras del invitado se descartan.
Medido con la escena clara (`k=300`): `DEC r1=174e` y `OUT out0=1015 out2=0000` (antes `0x0A00`/`6`).
La decisión **satura en ≈1 s** y no es `[AE+0x1C]` (con `0x1C00` no cambia). El objeto de la AE no tiene
escritura externa (13 xrefs, todas en el módulo). `arranca_ae.sh` arreglado (`setsid` y un comentario
que cortaba la continuación y dejaba el motor en P sin palancas) y `despierta.py` nuevo (el invitado se
apaga solo a ~1 min sin teclas). `k` calibrada con `1_60_r0.ARW` (Ev100 9,52) y `1_30_r0.ARW` (8,52) ⇒
**333**. Prueba: `tests/emu/test_ae_medida_ventana.py`. Informe:
[ae-escena-ventana-20261209](../reports/ae-escena-ventana-20261209.md); pendiente `AE-EMU-VENTANA`;
divergencias D-43k y D-43l.

**Próximo paso exacto:** seguir estáticamente las reglas y solapamientos de 0x92043/0x92044, y los campos del analizador que seleccionan el tipo AVC. La causa del incidente sigue abierta.

## E26-RECOVERY — 29-10-2026: incidente abierto

**R8 completo offline:** [informe](../docs/capture/e26-r8-bootrom-uart-boss.md). Receptor serie BootROM reconstruido: `FUN_ffff1062` → `FUN_ffff0fa0` → `FUN_ffff0876` → `FUN_ffff0634`; MMIO `0xf2915010` bit 1; tipos 0/0xFFFF; checksum XOR+CRC8; parser offline `r8-uart-parser.py` (6/6 tests). Pines físicos UART no identificados (candidato GPIO(4,RDATA)=`0xf2910410`, CN4906 pin 9 vía R4003 XX sin continuidad verificada). No hay lectura de NAND vía protocolo. Escrituras NAND solo en Linux. INFO6 sin cambios desde R7. Seis preguntas de cierre: 1=SÍ, 2=NO DEMOSTRADO, 3=NO DEMOSTRADO, 4=NO DEMOSTRADO, 5=NO DEMOSTRADO, 6=NO. No existe ruta de recuperación sin Linux.

**R9 completo (29-10-2026):** [informe](../docs/capture/e26-r9-bootrom-ram-execution.md). Cadena BootROM→UART→RAM→salto a RAM demostrada estáticamente y en emulación Unicorn: tipo 0 hace `str(valor,[dirección])` sin validación de rango (`0xffff0bb8`, escritura RAM arbitraria); tipo 0xFFFF almacena dirección de salto de 32 bits en `0xc000500C` y `FUN_ffff0144` (`0xffff0144`: `ldr r1,[0xc0005000]; ldr r0,[r1,#0xc]; bx r0`) transfiere el control a eSRAM. eSRAM `0xc0000000–0xc0100000` (16 MiB) demostrada usable y ejecutable en tiempo de BootROM. Sin firmas ni Linux. CRC8 corregido: polinomio `0xEDB88320` (`0xffff0c04`), iterativo por byte, no placeholder `0x07`. Scripts: `analysis/e26-recovery/r9-uart-protocol.py` (parser + constructor) y `r9-unicorn-ramjump.py` (Unicorn; PC transfiere a eSRAM). Tests: `tests/test_e26_r9_*.py` (19/19 pasan). Pines físicos UART no identificados (NO DEMOSTRADO; requiere autorización física separada). Q1–Q10: Q1=SÍ, Q2=SÍ, Q3=SÍ, Q4=NO, Q5=SÍ, Q6=SÍ (emulado), Q7=SÍ, Q8=NO DEMOSTRADO, Q9=viable estática+emulada / no demostrada en hardware, Q10=identificación eléctrica del contacto UART. Sin escritura NAND, sin flasheo, sin payload en hardware físico.

**R7 completo offline (29-10-2026):** [informe](../docs/capture/e26-r7-recuperacion-estatica.md). Grafo de rutas de arranque verificado en binario: `FUN_c01f11ec` init completo (Sync,Power,UDIF,BOSS,DDR,DGU,BlkDev,FAT,Backup,Pwr2nd); modo 3=`FUN_c01f1378` carga vmlinux+initrd desde dev1 vía `FUN_c01f068a()` y salta al kernel vía `FUN_c01f04b6()`, sin entorno de recuperación independiente; modo 0xc (COLD)=`FUN_c01f09e4` carga desde dev3, fallo→`FUN_c01f3b74` bucle LED infinito sin retorno ni fallback; escrituras/borrados MuMin/LLD→ARM7 solo en entorno Linux; `boss_hw_nandc_recovery_check` 0x17b8c maneja errores NAND, no es UPDATER; no hay productor pre-Linux de `updater/mode`; INFO6 (21 páginas) sin fuente; residuo TPZL 256 sin rechazo demostrado por ARM7; escritura selectiva de `nflasha3` preservando metadatos no demostrada. Receptor serie BootROM sin red física identificada ni cadena de escritura NAND. Conclusión: no existe ruta de restauración utilizable antes de `nflasha3` con evidencia actual.

**R6 fases 2/3, checkpoint:** prefijo de 43 páginas sin cambios, REA/Capstone confirman las cinco rutinas del selector, sin reconstruir cola INFO6 ni certificar runtime. Nueva condición de log: Backup510015 debe valer1; histórico00, de modo que silencio UART no prueba falta de ejecución. Puerto0/1 y registros compatibles PL011; reloj y mux no certificados. 73 tests knowledge pasan excluyendo seis de servidor MCP (espera sin respuesta en entorno), 12 triage pasan; no cambios al servidor. Próximo paso exacto: usar dibujo SIDE A6-38 para orientación CN4906 y documentar niveles/SWD/NAND, sin conexiones.

**R6 fases 4–8, checkpoint:** manual SIDE A6-38 fija CN4906 con pin1 arriba/pin16 abajo y entorno fotografiable; se publicó mapa SVG documental. SWD BIONZ sigue opcional por R4911/R4912 XX, sin puerto, tensión, protección ni acceso NAND demostrado. BLDR/MuMin no autorizan NAND cruda; las vías restantes son Loader3 condicionado, servicio BIONZ demostrado o diagnóstico profesional que obtenga lectura repetible. Se redactó matriz conservadora: foto identificada → UART pasiva → clasificación de etapa; sin conexión, energía, escritura ni imagen firmware. Próximo paso exacto: esperar autorización física y fotografías; no hacer más inferencia de recuperación ni activar SWD.

**R5, checkpoint vigente:** [Loader3 y servicio](../docs/capture/e26-r5-loader3-servicio.md). REA + bytes amplían selector, inicialización y dependencia Backup; el recorte contiguo NO queda íntegramente validado (suma32 05c12355 frente a INFO eda2f689, tabla/runtime final incoherentes). Bandera mode sin contenido → 3; recepción alternativa SIO REIO condicionada, deshabilitada con Backup histórico 51001c=01. CN4906 A contiene UART0 BIONZ 4/5 y SWD opcional 11/12 por R4911/12 XX, además de Darwin. CompleteUpdate crea comp/borra mode; HasError y landing pads setError comprobados, éxito FIFO2=2; UI Done y ciclo uincomp pendientes. Inspector reforzado tras regresión fallida; 3 tests E26, ruff y mypy explícito sin errores. Sin fotografía local, conexión ni medición física; sin imagen instalable. Evidencia derivada en `analysis/e26-recovery/r5-rea.json`; respaldos originales privados intactos.

**Próximo paso exacto R5:** localizar la implementación de `bootloader_get_blocks`/`bootloader_read_block` en la revisión de OpenMemories-Platform usada por BLDR y reconstruir el mapa INFO 5→6; no repetir búsqueda de Loader3 ni interpretar su cola incoherente. En paralelo documental, falta manual de flash MB9AF004B y especificación física NAND. Cualquier captura propuesta espera foto, continuidad/nivel y autorización separada; el trabajo sigue offline. Pendientes E26-R5-* en el índice maestro.

Fase A: REA sobre `nand.ko` (`muminlzp_register` 0x12520, `muminlzp_request` 0x11d50) y `lld.ko` (0x11048/0x10e0c) identifica TOC, advertencia de offset y entrega ARM7; falta implementación ARM7 y nexo con lectura inicial. Tablas binarias comparadas y tres imágenes descomprimidas, tercera solo en memoria; 17 pruebas, ruff y mypy sin errores. Siguiente paso exacto: Fase B, analizar llamadores reales de `SenserUpdaterIF::setResult` en `libupdaterbody.so` y registrar argumentos y conversiones; no volver a atribuir el LED sin evidencia.

Fase B parcial: `libsenupdater.so` de initrd `nflasha1` y `mf` trazados con REA; `setResult` convierte nibbles hex y `mf` transmite por FIFO2 el valor de excepciones `0x3000c`; `BuildInPlugin::execute` acepta un resultado de shell 50 como valor 0x32. Pendiente identificar script real y conexión de excepciones, y trazar Done. Los binarios extraídos están solo en `/tmp/e26-updater/root`, no se publican.

Fase C iniciada: `config.xml`, `us_crc32sum.sh`, `us_darwin_firm.sh` y `endupdate.sh` delimitan comprobaciones, hilo Darwin y operaciones de cierre; sin orden demostrado respecto a Done. REA: `ThreadPlugin::Join` 0x23d88 ejecuta `pthread_join`; `XmlConfigHandler::Join` 0x23768 usa una llamada virtual. Próxima operación: resolver llamador del thunk 0x1db8c, destino virtual y mensaje de éxito al host; Fase B mantiene pendiente el script real del byte 0x32. El usuario informa una cara de la placa expuesta, sin acceso físico autorizado.

R3: `UpdaterBody::Execute` 0x1f4c8 → thunk 0x1db8c → `XmlConfigHandler::Join` → `ThreadPlugin::Join` 0x23d88 (objeto construido en 0x23964, vtable 0x30fa0 +0x10); después `HasError`, `EndUpdate`, `CompleteUpdate` 0x2516c y retorno. `CompleteUpdate` borra clases de banderas de modo y crea la de completo. Enlace al Done del PC pendiente. Próxima tarea: Loader2 0xc0030000 y localización de Loader3, sin repetir BootROM.

R3 Loader3: `bootloader.bin` INFO 0x18000, entradas 5→6 y candidato continuo 0x22800–0x427ff (SHA 8fd98a41…); Loader2 carga índice 5 en 0xc01f0000. REA del candidato: comprobación `\\updater\\mode` 0xc01f159a, selector 0xc01f1de6, modo 3 0xc01f1312, carga de kernel/initrd de dispositivo 1 0xc01f068a. Pendientes integridad/geométrica, modo físico y condiciones previas. Próximo paso: diagrama SIDE A/B de SY-1028 y accesibilidad de servicio.

R3 placa: manual PDF páginas 50/51 verifica CN4906 e IC6000 lado A e IC5700 y CL5701/CL701/CL703–707 lado B; esquema PDF 23 determina señales de islas. Sin foto de la cara visible ni identificación física de NAND, no se puede concluir acceso. Matriz de recuperación y siguiente diagnóstico documental en E26. Próxima operación: resolver indicador `mode`/`uincomp` y origen `Done`; validar geometría del candidato Loader3 sin escribir hardware.

El usuario informa instalación 3.25, Done y bloqueo. Comprobados hashes FDAT, Darwin y `nflasha3` locales y anomalía de alineación en el manifiesto; aún no se verifica causalidad ni lector real. Ver [informe](../docs/capture/e26-recovery.md). Siguiente paso exacto: inspeccionar con REA `uc_portctl.elf` y `SenserUpdaterIF::setResult`, y contrastar las tablas TPZL directamente con los binarios. Sin acceso físico.


## E25-24 — Selector EFCS / Electronic, auditoría parcial — 28-10-2026

Se actualizó la base a `1edcf13a` y se contrastó el informe de referencia con
E020 y E25-18–23. La opción binaria es candidata, sin implementación: B1a es
global y no hay conmutación demostrada que restaure el EFCS original. Se
registraron contradicciones sobre `r5`, C3 y el mecanismo, y los pendientes
E25-24/E25-25. Sin cámara ni pruebas físicas. Próximo paso: censar consumidores
y persistencia del selector con REA y bytes y buscar un canal por captura hacia
Darwin, antes de preparar código o solicitar pruebas físicas.

## E25-16 — Cálculo autónomo de `r5` en BIONZ — 28-10-2026

Sesión 100 % offline (bytes, REA y emulación Unicorn; sin cámara). Hallado el productor nativo de
`r5`: `0x4383fa40(record, settings)`. Lee el Tv de `record+0xf6`, el período de línea de
`record+0xc`, el VTS de `record+0x20`, el suelo de `record+0x1c` y el multiplicador de
`settings+0x4b8`; escribe `r5` en `record+0x64` y ShutMode 0 en `+0x6d`. Lo llaman el constructor
normal (`0x437b46d0`, compuerta `[cap+0x11b0]`) y el EFCS (`0x438417c0`). La foto medida no lo usa
(r5=1); `0x4383fd6c` copia `record+0x64..0x73` a `cap+0x64c` y `0x438c828c` llega a `SetExposure`
(`0x436d6320` → vtable +0x28 → `0x436d6f6c`). La emulación con VTS 4219 reproduce T047 (±1 línea:
4203/4154/3956/3122); con 4266 se desvía 47 líneas (0,71 ms). 1/15 y mayores saturan a 0 (negro), no
son compatibles; >1 cuadro, bulb y 30 s siguen sin mecanismo. No se hardcodea 4219: el diseño usa el
campo del registro; su valor real no se verificó (T052 fase A). C3 (tras `0x437f8a50`, antes de
`0x436d6320`, copia a scratch + `0x4383fa40`) es la vía lógica recomendada; no hay parche instalable.
29 pruebas nuevas; 59 con E25-14/E25-15. Informe:
[E25-16](../docs/capture/e25-16-r5-autonomo-fotografia.md).

## T052-A — VTS real y preparación de C3 — 28-10-2026

**No ejecutada físicamente:** la cámara no era accesible (PC en `192.168.0.0/24`, sin ruta a
`192.168.1.29`, sin `adb`/`pmca`; barrido sin shell). Sin escrituras. Se completó A0 y la emulación, y
se usó el volcado real del 20-10 (1 GiB, reposo, sin foto) para confirmar el mapa: GOT
`0x4401eee4`; registro A `0x43ea5b4c`, B `0x43eee770`, ajustes `0x43f79f94`, imager `0x43ea976c`,
gate B `0x43f6e5c2`, predicado `0x43deb360`. **VTS:** `record+0x20 ← cap+0x5e0 ← [descriptor+6]`
(`0x43846e12`; descriptor en `[param+0x3c]` de `0x43844e80`); 4219 no es constante y 4266 solo lo
produce la vista en directo (`0x4385de94`); el valor de foto sigue **N**. **Compuerta:** `0x437b3b08`
la deriva de `[imager+0x504]==3` o `[gate B+0x8c]==1` (2 fuerza 0); en reposo 2/0 → 0. **Correcciones:**
el 2.º argumento del productor es el imager (`+0x4b8`), no `settings`; el productor escribe también
`+0xd8/+0xda/+0xdc`; el predicado `0x43a12ca8` lee `[0x43deb360+0x10]` y en reposo devuelve 1 → suma
un cuadro (r5 8422/8175/7341, inválido). C3 **no autorizada**; T052-B0 de solo lectura primero.
22 pruebas nuevas; 81 con E25-14/15/16. Informe:
[T052-A](../docs/capture/t052-a-parametros-reales.md).

## E25-14 — Temporización IMX235/IMX210 — 28-10-2026

Sesión 100 % offline (solo bytes; sin cámara ni emulación de sensor). Reconstruida la cadena Silent del
IMX235: `cap+0x648` → `SetExposure` (`0x436f4168`; `param+0`=SHR/líneas, `param+9`=ShutMode) y
`cap+0x6b0` → método de velocidad (`0x436f4a94`, `vtable+0x30`) → bloque de comandos. La A6000 tiene el
mismo contrato (`0x436d6f6c`/`0x436d7e08`), la misma tabla de tiempos (30 filas idénticas) y **ya llama
al método `+0x30` en la foto** (`0x438c831e`); lo que no usa es ShutMode 0. El armado de exposición
larga del A7S (`0x436f43c0`, `obj+0x3dc=2`, `0x43b73044(0xe)`, tercer argumento `r3`) no tiene
equivalente en el método del IMX210. El límite de ~65 ms es también del firmware (clamp a un cuadro);
no se demostró ningún modo de sensor con cuadro más largo ni acumulación multicuadro. **A=SÍ, B=NO,
C=NO, D=NO, E=NO, F=PARCIAL, G=NO, H=NO, I=NO, J=NO, K=SÍ, L=NO, M=NO.** 13 pruebas en
`tests/test_e25_14_exposicion.py`. Informe:
[E25-14](../docs/capture/e25-14-imx235-imx210-exposicion-electronica.md).

## E25-06 — Auditoría independiente de los paquetes 3.23 (B1a) y 3.24 — 27-10-2026

Auditoría 100 % offline del commit `88ce09ef` (paquetes de DeepSeek). Parsers propios de `.dat`, FDAT y
tar; descifrador AES propio validado contra el `.dat` original de Sony; `uc_crc32sum` reproducido sobre
los 7 `*.sum`; B1a emulado con Unicorn frente al tipo 0 y al original (retorno 0 en 259 entradas, sin
`0x1b080`, L0 en los tres arrancadores, escritores P4D/P4E filtrados con control positivo, comprobación
de leva suprimida, operación 5 sin cambios). **145 comprobaciones, 0 fallos; 21 pruebas (15
negativas).** A–K = SÍ, L = NO (sin defecto binario), M = NO (las pruebas de E25-05 pasan sin paquetes:
2 passed / 9 skipped; el manifiesto no puede registrar FAIL; hay comprobaciones de constantes), N = SÍ,
O/P/Q/R = NO por evidencia insuficiente. 3.24 vs 3.23: rangos del `.dat` predichos desde el formato =
reales. Riesgos comprobados: R4, R5, R6, R7 (dos 3.23 con `config-323.yaml` idéntico) y R8 (el
inventario R1 no tiene los paquetes nuevos). Nuevo pendiente E25-07. Informe:
[E25-06](../docs/capture/e25-06-auditoria-independiente-paquetes.md).

## E25-05 — Paquetes offline 3.23 (B1a) y 3.24 (recuperación) — 27-10-2026

Sesión 100 % offline sobre `81fab68e`; no se conectó la cámara ni se flasheó nada. **Plan de versiones
corregido**: con 3.22 instalada, `3.22 < 3.23 < 3.24`; la prueba pasa a 3.23 (tipo 0 + B1a) y la
recuperación a 3.24 (Darwin oficial). El antiguo `recuperacion-323` queda superado (misma versión que la
prueba) y se conserva intacto. Paquetes en directorios separados: `experimental-323` (`.dat`
`4c21353d…`, `.fdat` `268621fb…`; tar oficial + B1a + `darwin.sum` `cf930ac9`) y `recuperacion-324`
(`.dat` `e1345aff…`, `.fdat` `24ee9b42…`; payload oficial extraído del 3.23 verificado). **69
comprobaciones, 0 fallos**: DEND, CRC de cabecera FDAT, sumas por bloque, hashes, modelo `0x41030035`,
región 0, versiones BCD `0x23`/`0x24`, `fwtool unpack`. B1a vs tipo 0 = **exactamente 2 bytes**
(`0x1fe6a: 28 46 → 0a e0`); tar experimental solo cambia los dos ficheros Darwin; el 3.24 vs 3.23 solo
difiere en cabecera (`[8,12)`, `[32,33)` en `.fdat`; dos bloques AES + CRC DEND en `.dat`). **Rollback
limitado**: el 3.24 solo funciona si la cámara conserva acceso al actualizador; no es recuperación
independiente del MCU y no está demostrado que recupere un Darwin defectuoso. B1a sigue sin ser
instalable (E25-04 G=NO). Script `scripts/e25_05/build_packages.py`, 11 pruebas, manifiestos en
`analysis/e25-05/`. Informe: [E25-05](../docs/capture/e25-05-preparacion-paquetes-323-324.md).

## E25-04 — Recuperabilidad de Darwin y decisión sobre B1a — 27-10-2026

Auditoría 100 % offline (base `9d85cae9`). **A=NO, B=NO, C=NO, D=NO, E=SÍ, F=NO, G=NO.** No hay
recuperación independiente de la aplicación Darwin demostrada: el USB depende de `DD_ON1/2/3` de
`darwin_core`, el acceso al bootloader sin la aplicación no está demostrado y el puerto físico
(`MD0_DWN`, `XDWN_RESET`, UART, SWD, `CN4906` no montado) está documentado pero no verificado. El plan
3.24/3.25 es formalmente correcto, pero el 3.23 no recupera un Darwin defectuoso y, si se instala 3.24,
la recuperación debe ser ≥3.25. R1: procedimiento `scripts/recovery/r1_manifest.py` + inventario;
manifiesto local 62/62, 0 requeridos ausentes, `verify` OK contra el origen; **la copia externa no está
hecha ni verificada**, así que R1 sigue abierto. F = NO: L0 no tiene contradicción estática con BIONZ
(estado 9 libera el bit 24, el 10 es terminal, los mensajes obligatorios salen de la máquina de captura,
el estado 31 no cambia); P29, `pkt[2..3]` y el lector BIONZ del fin siguen abiertos. Pruebas nuevas:
`tests/test_e25_04_recuperabilidad.py` (2) y `tests/test_r1_manifest.py` (6); 239 pruebas E24/E25 verdes.
No se generó FDAT, no se tocó B1a y no se abrió la cámara. Informe:
[E25-04](../docs/capture/e25-04-recuperabilidad-y-decision.md).

## E26-R10 — USB Charger `054c:0994` como ruta de recuperación (29-10-2026)

- **Objetivo:** investigar si el único dispositivo USB que enumera en la a6000 bloqueada (054c:0994, cámara apagada) permite una ruta de recuperación que evite la intervención física UART.
- **Componente identificado con evidencia de binario:** **Darwin** (FM3). `darwin_core.bin` contiene el descriptor USB completo con VID `0x054c`, PID `0x0994`, clase HID, EP1 IN interrupt de 8 bytes y cadenas "Sony"/"USB Charger". Validación offline contra `lsusb -v`: **todos los campos coinciden** (script `analysis/e26-recovery/r10-usb-descriptor-parse.py` + 4 tests `tests/test_e26_r10_usb_charger.py`, 4/4 pasan). `bootrom.bin` **no** contiene `0x0994`/`0x054c` (búsqueda negativa).
- **Tres modos USB confirmados:** normal `054c:07c4` (MSC/PTP, cámara encendida), updater `054c:03e2`, charging `054c:0994` (Darwin, cámara apagada). `CMD_SWITCH_MODE = 0x30` (PMCA) pertenece a las interfaces `07c4`/`03e2`, **no** a `0994`; no hay relación demostrada.
- **Hallazgos clave:** la interfaz HID declara **solo un informe Input de 1 byte** (sin Output ni Feature, sin canal host → dispositivo). No se localizó el manejador de solicitudes de control (SETEP) ni peticiones vendor-specific de Sony en `darwin_core.bin`. El módulo DWN de Darwin (`DWN_VER0.78` + tabla de salto de 20 punteros en `0x021950`) es **pista futura no demostrada** (no demostrado USB-accesible ni capaz de cambiar modo). No existe cadena demostrada desde USB Charger hasta escritura de RAM, salto a ejecución o activación de Updater Mode.
- **Decisión de cierre: Opción B** — abandonar provisionalmente la ruta USB Charger y concentrar la recuperación en BootROM UART de R9. Respuestas Q1–Q10: Q1=SÍ, Q2=SÍ(binario)/NO(físico), Q3=NO, Q4=NO, Q5=PARCIAL, Q6=NO, Q7=NO, Q8=NO DEMOSTRADO/NO, Q9=módulo DWN no demostrado, Q10=priorizar BootROM UART.
- **Entregables:** `docs/capture/e26-r10-usb-charger-recovery.md`, `analysis/e26-recovery/r10-usb-descriptor-parse.py`, `tests/test_e26_r10_usb_charger.py`. Sin cámara, sin escritura, sin flasheo, sin intervención física.

## E26-R11 — Acceso físico al BootROM UART (29-10-2026)

- **Hallazgo:** esquema pág. 38: `BOOT_SERIAL_IN` → `MULTI pin 9 UART_RX/BOOT_IN` (CN4001) vía R4003/R4002, ambas `XX`. CN4906 pin 4 = `DEBUG_UART0_RXD` (montaje no verificado). CN4906 pin 9 ≠ Multi Terminal pin 9.
- **Selector BootROM:** `0xf2915010` bit 1 es estado externo leído; condición de activación, niveles y baudios no determinados.
- **Auditoría R9:** eSRAM 1 MiB (`0xc0000000–0xc0100000`), `0xEDB88320` = CRC-32 reflejado, salto indirecto compatible con la carga de prueba; válida offline, sin hardware.
- **Decisión C.** Q1–Q8=NO, Q9=PARCIAL, Q10=SÍ, Q12=CN4906. Pendiente `E26-R12-UART-FISICO`.
- **Entregables:** `docs/capture/e26-r11-bootrom-uart-physical-access.md`, `analysis/e26-recovery/r11-pinout-reconstruction.py`, `tests/test_e26_r11_pinout.py`. Sin cámara, sin UART, sin intervención física.

## E26-R12 — Auditoría estática del arranque (30-10-2026)

- **Selector:** MODEREG `0xf2915010` bit0 (`ffff1094..109e`); 1 → serie, 0 → almacenamiento. Registro externo.
- **LED:** BootROM ≤ 2 lentos; Loader2 −302 → 0/3/2 (hipótesis para el patrón 3+2). Corrección R7 `0xfffffed1`→`0xfffffed2`.
- **Darwin:** `PwrCtrl` Fase1..4, watchdog virtual, SIO `mss` (hipótesis hacia BIONZ).
- **Entregables:** `docs/capture/e26-r12-bootrom-static-audit.md`, `analysis/e26-recovery/r12-loader2-led-codes.py`, `r12-selector-emulation.py`, `tests/test_e26_r12_led_codes.py`.

## E26-R13 — Procedencia del error LED (30-10-2026)

- **Identidad:** `FUN_c01f3b74` = Loader3 (corrige R12); gemela Loader2 `c0030c7c` con `err−1000`.
- **−302:** 7 funciones, 9 cargas; 3 devuelven −306. Propagan al LED: BOS `c01f2c98` y CFG `c01f2f24`.
- **Tiempos:** `d`=2,0 s (timer DIV2, entrada 4 MHz según cabeceras Sony; sin medir). Ciclo de −302 = 8,0 s.
- **Entregables:** `docs/capture/e26-r13-led-error-provenance.md`, `analysis/e26-recovery/r13_loader3.py`, `r13-led-provenance.py`, `tests/test_e26_r13_led_provenance.py`. Pendientes `E26-R14-RAMCFG`, `E26-R14-LED-MEDIDA`.

## E26-R14 — RAMCFG, BOS y FAT de Loader3 (30-10-2026)

- **RAMCFG:** Backup BK4 `0xfa0080`, 64 entradas de `0x90` B (6 usadas); idéntico en 55 BK4 (volcados, `nflasha2`, paquetes 3.21/3.25).
- **Particiones:** 2 = FAT12 (`\Backup.bin`, `\kemco.txt`); 3 = TPZL→FAT12 (resto). BOS sector 0 = `8246`.
- **−302:** `c01f4690` convierte todo fallo de sector en −302; BOS: lectura −1, firma −302; Backup no en estado 1 → −303.
- **Entregables:** `docs/capture/e26-r14-ramcfg-bos-analysis.md`, `analysis/e26-recovery/r14_backup.py`, `r14-ramcfg-bos-fat.py`, `tests/test_e26_r14_ramcfg_bos.py`. Pendientes `E26-R15-*`.

## E26-R15 — TPZL de Loader3, firmware 3.25 propio y c01f2282 (30-10-2026)

- **Procedencia:** 3.25 = paquete propio (E25-27) sobre 3.21 oficial; 4 de 73 miembros del tar difieren; `updater.img` oficial; Loader/Backup/kernel intactos. Sin logs de instalación.
- **Lector TPZL:** registro `c01fe4ec`, petición `c01fdd8e`; residuo ≠ 0 solo avisa; sectores `(res+tam+0x1ff)>>9`. Las 3 imágenes pasan.
- **`c01f2282`:** omite solo si Backup `0xfa0033` ∈ {1,2}; vale `0x80021048` en 55 BK4 → nunca.
- **Entregables:** `docs/capture/e26-r15-tpzl-custom-fw325.md`, `analysis/e26-recovery/r15_tpzl_loader3.py`, `r15-mode-table.py`, `tests/test_e26_r15_tpzl.py`. Pendientes `E26-R16-*`.

## E26-R16 — Ruta LDEC/BOSS/ARM7 del TPZL 3.25 (30-10-2026)

- **Ruta:** Loader3 `c01fdd8e`→`c01fce8c`→MuMin→SRAM ARM7 `+0x3f40`→BossFirm `0x1338`→LDEC `0xf2903000`; sin descompresor software en Loader3. `0x2800` (NAND/firmware) excluido del grafo.
- **Diferencia nueva (decisión C):** 100 % del corpus Sony = 16 segmentos × 4096 B por bloque (`size>>12`=16 va al registro `+0x0c`); bloques 0/48/57 del 3.25 = 1 × 65 536 B. Sin rechazo demostrado.
- **Límites:** 129 sectores funcionan (Sony `nflasha15/16`); ARM7 trocea en lotes de 0x80; residuo copiado y no leído en lo analizado.
- **Conciliado:** 89 B BIONZ + 22 B Darwin = 111; `c01f7752` no carga archivos ni da −302; fallos `tests/knowledge` desde R7 (`a8a182c9`).
- **Entregables:** `docs/capture/e26-r16-ldec-hardware-audit.md`, `analysis/e26-recovery/r16_*.py`, `tests/test_e26_r16_ldec.py`. Pendientes `E26-R17-*`.

## E26-R17 — BossFirm ARM7 y semántica LDEC (30-10-2026)

- **ARM7:** todo ARM; despachador `0xec8` (`bx r1`) sobre 18 punteros `0x379c`; op 0 = `0x1338`. LDEC (`0xf2903000`) solo en `0x3f4` (config), `0x43c` (ISR, errores `0x28–0x2d`), `0x4d8` (arranque).
- **Hallazgos:** `+0xc` se escribe una vez desde `trabajo+0xc` y no se lee ni compara; `trabajo+8` sin lector en la op 0; tulist síncrono por tanda de 0x80 (`0x5f8` sondea `[0x378c]`).
- **Decisión C.** No ejecutado: corpus Sony externo (`E26-R17-TPZL-1SEG` abierto), trazado de otras ops (`E26-R18-ARM7-RESTO`).
- **Entregables:** `docs/capture/e26-r17-arm7-ldec-segment-analysis.md`, `analysis/e26-recovery/r17_arm7_full.py`, `tests/test_e26_r17_arm7.py`.

## E26-R19 — capa USB de Darwin y esquema de arranque (30-10-2026)

- **Pedido:** avanzar hacia una vía de arranque/actualización; USB Charger, Multi, CN4906 por código; luego resolver el callback USB de clase/vendor.
- **Hallazgos:** mapeo dirección = archivo + `0x4200` (primera pasada lo ignoró y dio rutinas desalineadas; corregido). EP0 `0xc90a`; callback `0xc59c`: GET_DESCRIPTOR HID, GET_REPORT, SET_IDLE; vendor parado; sin OUT; Darwin sin flash/MFS en código; DWN (`0x2f50–0x4ba8`) sin referencias. Esquema: `CM4002/CM4003` en paralelo a R4002/R4003 XX (patrón de montado) → Multi pin 9 ↔ `BOOT_SERIAL_IN` probable (corrige R11); `BOOT_MAIN`→CL1000 candidato a bit 0 de `MODEREG`; CN4906 no llega a `BOOT_SERIAL_IN`.
- **Decisión:** USB Charger cerrado (límite documentado); resto C. REA no reconoce el Thumb de `darwin_core.bin`; desensamblado con Capstone y emulación Unicorn.
- **Entregables:** `docs/capture/e26-r19-darwin-usb-static.md`, `analysis/e26-recovery/r19_darwin_usb.py`, `r19_darwin_usb_emu.py`, `tests/test_e26_r19_darwin_usb*.py`.

## E26-R20 — selector del BootROM (30-10-2026)

- **Pedido:** reconstruir `ffff1062–109e`.
- **Hallazgos:** el BootROM es `Musashi Loader1 Ver.01.00` (2011). Selector = `MODEREG` bit 0 (0 → Loader2; 1 → ruta de servicio). GPIO(4,RDATA) bit 21 = juego de temporización, bit 22 = salto directo a la recepción serie. Con bit0=1 y GPIO4.22=0: fallo de almacenamiento/cabecera o tabla de claves vacía → serie; clave presente → hay que enviarla (4 B + CRC-32 `0xEDB88320`), sin datos → payload alternativo. Bit 0 = `BOOT_MAIN` (CL1000) por exclusión y por el registro hermano CXD4132; por defecto 0 en uso normal.
- **Verificación:** REA (descompilación de `main`), Capstone y emulación Unicorn con auxiliares sustituidas (9 escenarios, 4 pruebas).
- **Pendientes:** `E26-R20-BOOTMAIN-NIVEL` (físico), `E26-R20-KEYTABLE`, `E26-R20-GPIO4`.
- **Entregables:** `docs/capture/e26-r20-bootrom-selector.md`, `analysis/e26-recovery/r20_bootrom_selector.py`, `tests/test_e26_r20_bootrom_selector.py`.

## E26-R20-KEYTABLE — mecanismo de la tabla de clave (30-10-2026)

- **Pedido:** resolver `E26-R20-KEYTABLE`.
- **Hallazgos:** `0xffff1352` (llamada desde `0x150/0x332`) es un lector real de sectores de `0x600` B desde un controlador de bloque en `0x20000` (FIFO `0x10000010`), con reintentos; solo pone a 0xFF un array de estado por sector (`memset` vía `0xffff1814`), no el buffer de datos. El sector que correspondería a `0xc0001200` vive en la partición `nflasha0` (área de boot/loader1), que según `analysis/camera-dumps/nand-20261020/README.md` **no tiene nodo de dispositivo Linux y nunca se volcó**; `bootloader.bin` (paquete `EXBL`) es una etapa posterior sin relación con esa zona.
- **Decisión:** C — mecanismo cerrado estáticamente; contenido («vacía»/«con clave») no determinable sin volcado físico/JTAG del área de boot.
- **Entregables:** `docs/capture/e26-r20-keytable.md`, `tests/test_e26_r20_keytable.py`.

## E26-R19/R20 — cierre estático de pendientes restantes (30-10-2026)

- **Pedido:** cerrar de forma estática `E26-R19-USB-EVT13`, `E26-R19-CM-MONTAJE`, `E26-R20-BOOTMAIN-NIVEL` y `E26-R20-GPIO4`.
- **Hallazgos:** `post(0x13)` = registro de traza; EP1 IN único; `CM4002/3` montados por convención; `BOOT_MAIN` sin pull externo; GPIO4 bit21 elige entre dos tablas de muestreo serie por software (250/84 ticks por bit), bit22 salta a serie.
- **Límites:** baudios absolutos, pines de GPIO(4) y nivel de `BOOT_MAIN` no determinables sin hoja de datos del IC6000 o medición.
- **Entregables:** `docs/capture/e26-r19-r20-cierre-estatico.md`, `tests/test_e26_r19_r20_cierre.py`.

## E26-R21 — receptor serie del BootROM (30-10-2026)

- **Pedido:** seguir con lo hallable sin mediciones físicas.
- **Hallazgos:** código Sony del SoC (`mach-cxd90014`) confirma `MODEREG` bit 1 = `BOOT_SERIAL_IN`; `0x634` es un receptor serie por software (8 datos + paridad impar + parada); tablas de 250/84 ticks por bit ≈ 16 000/47 600 baudios con reloj base 4 MHz.
- **Límite:** reloj del temporizador inferido de Linux; pin de GPIO(4) bit 21 desconocido.
- **Entregables:** `docs/capture/e26-r21-bootrom-rx-serie.md`, ampliación de `tests/test_e26_r19_r20_cierre.py`.

- **R21 ampliación:** descubierto el tren de sincronismo de 60 flancos previo a los bytes (corrige «sin sincronización» de R8/R9) y validado con `analysis/e26-recovery/r21_rx_emulation.py` (Unicorn, ROM real; ambos perfiles aceptan 8O1, rechazan periodo/paridad/flancos erróneos).

## E26-R22 — mapa completo del BootROM (30-10-2026)

- **Pedido:** identificar todo el BootROM de principio a fin.
- **Hallazgos:** 57 rutinas (0xffff0000–0xffff1a80) nombradas; capa de carga de bloques, claves, consola/traza, CRC, `printf`; reloj de 4 MHz verificado por las dos variantes del parpadeo de error.
- **Límite:** nombres propios; `0x2001–0x2005` y pasos de traza sin asociar a condiciones concretas.
- **Entregables:** `docs/capture/e26-r22-bootrom-mapa-completo.md`, `analysis/e26-recovery/r22_bootrom_map.py`, `tests/test_e26_r22_bootrom_map.py`.

## E26-R23 — flujo completo de main/serial_entry, cierre total del BootROM (30-10-2026)

- **Pedido:** no detenerse hasta obtener todo el BootROM.
- **Hallazgos:** pseudocódigo línea a línea de `main` y `serial_entry`; 109 pasos de traza y 25 códigos de error resueltos a su sitio emisor exacto; corrige R12 §3 (cabecera dañada desvía a `serial_entry`, no es éxito aparente).
- **Cierre:** el BootROM queda completo en estático; lo que falta es físico (`E26-FISICO-BOOT`).
- **Entregables:** `docs/capture/e26-r23-bootrom-flujo-completo.md`, `analysis/e26-recovery/r22-trace-steps.json`, `analysis/e26-recovery/r22-error-codes.json`, `tests/test_e26_r23_bootrom_flujo_completo.py`.

## E26-R24 — mapa completo de Loader2 (30-10-2026)

- **Pedido:** seguir con Loader2 (`bootloader.bin`), completo.
- **Hallazgos:** 247/247 funciones localizadas y con rol; secuencia de arranque `loader2_main` completa por cadenas `LDR:`/`BOS:`/`INS_E:`; entrada ARM→Thumb verificada por bytes; handoff a Loader3 (`0xc01f0000`); confirma −306→1/3/6 (R13) y el temporizador de 4 MHz (R22) de forma independiente.
- **Límite:** 153 funciones de soporte (RTOS interno) solo inventariadas por dirección/grafo, no narradas una a una.
- **Entregables:** `docs/capture/e26-r24-loader2-completo.md`, `analysis/e26-recovery/r24_loader2_map.py`, `r24-loader2-functions.json`, `r24-boot-sequence.json`, `tests/test_e26_r24_loader2_map.py`.

## E26-R25 — mapa completo de Loader3 (30-10-2026)

- **Pedido:** seguir con Loader3, completo si falta algo.
- **Hallazgos:** 674/674 funciones localizadas y con rol; vectores de excepción (toda excepción -> LED directo, sin boot_dispatch); `log`/consola con la misma forma que Loader2; capas BOS/CFG/FAT/TPZL de R13/R15/R16 ahora con dirección fija en el mapa; candidato `LD3:<< KEY E… >>` para E26-R20-KEYTABLE, no explorado.
- **Límite:** INFO 6 (21 páginas) no adquirida; 256 funciones de soporte solo inventariadas.
- **Entregables:** `docs/capture/e26-r25-loader3-completo.md`, `analysis/e26-recovery/r25_loader3_map.py`, `r25-loader3-functions.json`, `r25-boot-sequence.json`, `tests/test_e26_r25_loader3_map.py`.

## E26-R26 — updater\mode (gate verificado) y descarte de la clave PwrIC (30-10-2026)

- **Pedido:** continuar con los 4 pendientes estáticos restantes.
- **Hallazgos:** `boot_dispatch` indexa un valor 0-14 persistido en Backup; `\updater\mode` (dispositivo 2 = nflasha2) es condición necesaria verificada por bytes (su ausencia fuerza modo 3, cadena normal); la cadena `LD3:<<KEY E/L/D>>` es de autenticación de batería, no de arranque — descartada para E26-R20-KEYTABLE.
- **Cierre:** E26-R7-C-UPDATER-MODE CERRADO PARCIAL (mecanismo de lectura resuelto, sin productor pre-Linux); nueva fila E26-R20-KEYTABLE-PWRIC DESCARTADA.
- **Entregables:** `docs/capture/e26-r26-updater-mode-y-clave-pwric.md`, `tests/test_e26_r26_updater_mode.py`.

## E26-R27 — ARM7: ISR NAND y geometría (30-10-2026)

- **Hallazgos:** ISR `0xd24` traduce bits de estado del controlador NAND a códigos propios (0xc/0xd/0x20/0x21/0x23/0x24); `0x1a80-0x1ae4` implementan capacidad y traducción de direcciones con entrelazado multi-plano; las 17 operaciones restantes del despachador comparten la base SRAM `0x3f40` de op 0.
- **Límite:** sin clasificar el comando NAND de cada una de las 17 operaciones.
- **Cierre:** E26-R18-ARM7-RESTO CERRADO PARCIAL.
- **Entregables:** `docs/capture/e26-r27-arm7-isr-geometria.md`, `tests/test_e26_r27_arm7_isr_geometria.py`.

## E26-R28 — búsqueda externa de TPZL (30-10-2026, resultado negativo)

- **Pedido:** continuar con el último de los 4 pendientes estáticos (Prioridad E de R17, no ejecutada).
- **Hallazgos:** sin mención pública de «TPZL» en GitHub ni en la web; Sony-PMCA-RE y fwtool solo cubren el actualizador (FDAT), no el BootROM/Loader2/Loader3.
- **Cierre:** E26-R17-TPZL-1SEG CERRADO con resultado negativo documentado; no hay muestras externas con las que construir la tabla pedida.
- **Entregables:** `docs/capture/e26-r28-tpzl-busqueda-externa.md`.

## E26-R29 — pinout completo de CN4001/CN4906, dos correcciones a R11 (30-10-2026)

- **Pedido:** mapear todos los pines del PDF a su red correspondiente (alcance acordado: CN4001 y CN4906).
- **Hallazgos:** CN4001 es de 19 pines (1=VBUS, no D-; faltaba pin3=D+); CN4906 es de 18 pines, no 32 (los «31/32» eran de otro conector de la misma hoja); CN4906 combina BIONZ+Darwin: pines 11/12/15 unen SWCLK/SWDIO/VIO_FLD con TCK_DWN/TMS_DWN/XDWN_RESET; pin10=RTCK sin red externa.
- **Método nuevo:** `analysis/e26-recovery/r29_pinout_pixel_trace.py` sigue columnas de píxel sobre el render a 600 dpi para resolver cableado que cruza filas (el agrupador por fila existente no lo distingue).
- **Entregables:** `docs/capture/e26-r29-pinout-cn4001-cn4906-completo.md`, `tests/test_e26_r29_pinout_cn4906.py`, correcciones en `analysis/e26-recovery/r11-pinout-reconstruction.py` y `docs/capture/e26-r11-bootrom-uart-physical-access.md`.

## E26-R20-SERIE-PLAN — síntesis del plan de recuperación por serie (31-10-2026, sin evidencia nueva)

- **Pedido:** evaluar si "llevar `CL1000` a 1 y enviar el bloque de arranque por el pin 9" repara la cámara, recombinando R19/R20 sin abrir la carcasa.
- **Hallazgos:** el árbol de decisión de R20 confirma por bytes que `MODEREG` bit 0=1 (`CL1000`/`BOOT_MAIN`, mapeo por inferencia) es necesario pero no demostrado suficiente; el resultado encadena tres datos físicos ya cerrados por separado (`E26-R20-BOOTMAIN-NIVEL`, `E26-R20-GPIO4`, `E26-R20-KEYTABLE`), ninguno medido.
- **Límite:** solo estático; no resuelve ningún dato físico nuevo, solo documenta por qué no son cerrables sin acceso a la cámara.
- **Cierre:** `E26-R20-SERIE-PLAN` permanece ABIERTO (síntesis, sin nueva evidencia); coincide con el criterio de cierre de `E26-FISICO-BOOT`. Segundo commit reescribe el informe con vocabulario neutro de recuperación de hardware (sin cambiar hechos, direcciones ni conclusión).
- **Entregables:** `docs/capture/e26-r20-serie-plan.md`.

## E26-R31 — cierre estático de `MODEREG` bit 0 = `BOOT_MAIN` (31-10-2026)

- **Pedido:** cerrar estáticamente la inferencia de R20 §1.6 (bit 0 = `BOOT_MAIN`/`CL1000`).
- **Hallazgos:** inventario completo de lectores de `MODEREG`: BootROM (bit 0 selector, bit 1 serie), Loader3 `0xc01f4ef8` (solo lo registra en bruto), `mcmn_drv.ko` («MODEREAD»: bit 16 `MSX_INS_HIZ`, 24–27 CD/WP MMC); `vmlinux`/`av-cam`/Loader2 no lo leen (`av-cam` barrido también por `movw/movt`: 0 `movt #0xf291`, control positivo 216 `movt #0x43bd`). Bloque BOOT del IC6000 = `DDRCKSEL`/`BOOT_SERIAL_IN`/`BOOT_MAIN` (A6000 y A6300). `DDRCKSEL` sin consumidor software (y en bit 24 en CXD4132); `MODEREAD_BM1` = bit 1 en CXD4132 → BM0 = bit 0 = `BOOT_MAIN`.
- **Límite:** deductivo; ninguna fuente Sony nombra el bit 0. Polaridad/pull físico siguen en `E26-FISICO-BOOT`.
- **Cierre:** `E26-R19-BOOTMAIN` → CERRADO (R31, estático).
- **Entregables:** `docs/capture/e26-r31-bootmain-bit0-cierre.md`, `tests/test_e26_r31_bootmain_bit0.py`.

## E26-R32 — valor real de `MODEREG` en la cámara (31-10-2026)

- **Pedido:** confirmar con los datos existentes en qué estado está siempre `CL1000`.
- **Hallazgos:** Loader3 (`0xc01f4ef8`, `LD3:read MISCREG`, llamada incondicional en `0xc01f11e4`) escribe TYPEID, `[0xf2912b10]` y `MODEREG` en el backup (IDs `0x3e0003/9/a`, 2 bytes). En los 23 `backup*.bin`: `0x0500` (= `TYPEID_CXD90014`), `0x0010`, **`0x0003`**; la plantilla `0110_backup` trae `0x00ff/0/0`. → bit 0 = 1 y bit 1 = 1 en reposo. Bytes del BootROM: con bit 0 = 1 y clave presente, la ventana serie (`0x876`) sin sincronismo (`0x3001`) salta a `0x1226` (`load_payload` → salto): ese es el arranque normal.
- **Correcciones:** R20 §1.6 y R23 §1 («bit 0 = 0 en uso normal»). `E26-R20-BOOTMAIN-NIVEL` → CERRADO (dato de cámara); `E26-R20-KEYTABLE` → inferencia fuerte «con clave»; `E26-R20-SERIE-PLAN` → CERRADO (el paso «`CL1000` a 1» sobra; la vía serie exige la clave de `nflasha0`).
- **Límite:** el valor lo lee Loader3, no el BootROM; solo 16 bits; polaridad pin↔bit no probada.
- **Entregables:** `docs/capture/e26-r32-moderreg-valor-real.md`, `tests/test_e26_r32_moderreg_backup.py`.

## E26-R33 — veracidad de la clave de `nflasha0` (31-10-2026)

- **Pedido:** examinar si es cierto que la clave de arranque serie está en `nflasha0`.
- **Hallazgos (bytes del BootROM):** `load_header` lee 3 sectores de `0x600` B del bloque 0 a `0xc0000600`; la tabla `0xc0001200` es el tercero → `nflasha0`. `find_key` (`0x39c`) devuelve 0 si **alguna** de las `0x180` palabras ≠ `0xFFFFFFFF` y copia las dos primeras. Sin clave y sin serie: receptor `0x3002` → `0x3001` → `serial_entry` → LED `0x1001`. Formato válido emulado con `0xc52`: palabra 0 = clave, palabra 1 = `~crc32(clave)`.
- **Correcciones:** R32/`E26-R20-KEYTABLE` precisados («sector no borrado», no «clave válida»); R23 §1 con condiciones invertidas; R12 §3 vigente.
- **Límite:** valor y formato reales solo con lectura del bloque 0 (`E26-R33-BLOQUE0`, nuevo).
- **Entregables:** `docs/capture/e26-r33-veracidad-clave-nflasha0.md`, `tests/test_e26_r33_clave_nflasha0.py`.

## E26-R34 — `serial_entry` emulado con todas las combinaciones de banderas (31-10-2026)

- **Pedido:** emular `serial_entry` con todas las combinaciones de banderas (continuación de R33).
- **Hallazgos (bytes + emulación Unicorn, sustitución de llamadas):** `get_flag1()` se lee hasta 3 veces en puntos distintos: 1.ª lectura ==1 salta la recepción entera (va directo a la sección de salto); 2.ª lectura !=0 (cualquier valor) es error `0x1001` directo; tras aceptar un paquete (`rx_packet()==0`), una 3.ª lectura ==0 es también error `0x1001`, no un reintento. Confirmado por bytes: solo dos saltos llegan a la llamada de recepción (`0xfb8`, `0x1032`); ninguno sale del tramo de error ni del de aceptación. `get_flag0()!=0` es error (sentido opuesto al de la misma bandera en `main`, ya documentado en R23, confirmado aquí).
- **Corrección:** R23 §2 tenía un bucle de reintento inexistente y mezclaba dos tramos bajo una sola etiqueta `REGISTRO_MOTIVO`.
- **Límite:** `serial_receiver`/`rx_packet` sigue tratado como caja sustituible (su lógica interna es de R9/R21); no se emuló la forma de onda real.
- **Entregables:** `docs/capture/e26-r34-serial-entry-flags.md`, `analysis/e26-recovery/r33_serial_entry_flags.py`, `tests/test_e26_r34_serial_entry_flags.py`.

## E26-R35 — `serial_receiver` recibe varios paquetes por llamada (31-10-2026)

- **Pedido:** revisar si `rx_packet`/`serial_receiver` (`0x876`) puede recibir varios paquetes en una sola llamada (seguimiento de R34, donde quedó como caja sustituible sin examinar).
- **Hallazgos (desensamblado completo de la función, 279 instrucciones, dos tramos separados por un pool de literales en `0x944–0x99f`):** tras procesar un paquete, `fp==0` (primer paquete) fuerza siempre otra vuelta a `0x89c` (resincronizar), sea el tipo que sea. Solo con `fp==1` y el tipo del paquete actual igual al del primero (`sl`) se sale del bucle; el chequeo final es `[0xc0010004] OR [0xc0010008]` (= `get_flag0()`/`get_flag1()`, mismas variables que lee `serial_entry`, confirmado por ser la única otra copia del literal `0xc0010004` en todo el ROM). Un paquete tipo 0 pone a 1 `[0xc0010004]`; uno tipo `0xFFFF` guarda el destino de salto y pone a 1 `[0xc0010008]`. Confirmado que solo dos saltos (`0xb90`, `0xb96`) llegan al punto de resincronización.
- **Corrección (propia, dentro de esta sesión, no de un informe publicado):** la hipótesis inicial de que el chequeo final exigía específicamente un paquete de salto era incorrecta; es un OR que acepta cualquier paquete tipo 0 o tipo `0xFFFF` visto en la secuencia, no necesariamente el que cierra el bucle.
- **Límite:** `main` llama a la misma función para la «clave» de R32/R33; no se ha trazado si el valor que usa puede venir de varios paquetes encadenados. No se emuló una secuencia real de varios paquetes (solo control de flujo por bytes).
- **Entregables:** `docs/capture/e26-r35-serial-receiver-multi-paquete.md`, `tests/test_e26_r35_serial_receiver_multipaquete.py`.

## Auditoría integral repo/GitHub (31-10-2026)

Local = `origin/main` (`a4c42e69`) al empezar. **CI «Pruebas» en rojo desde el 30-10 (26 ejecuciones):** Pillow ausente en el flujo y R20/R29
leyendo `bootrom.bin` y el manual de servicio (no versionados); arreglado (C9). **Fugas:** número de serie de la cámara en 16 `info*.txt`
redactado (SHA256SUMS recalculados; queda en el historial, R6); la clave `localtest.me.pem` es el certificado público de PMCA; sin tokens.
Volcados nuevos: se versionan JPEG reducidos, montajes y JSON de T042–T044/E25-22/E25-23; RAW, parciales, audio y la corrida previa de T043
quedan ignorados. **Coherencia:** README y CURRENT decían «funcional» tras el bloqueo del 3.25; STATE afirmaba «no se ha flasheado ninguna
cámara»; PENDIENTES tenía filas EFCS con IDs E26–E30 dentro del registro de cambios (renumeradas E25-EFCS…) y E25-19f duplicado; 61 enlaces
rotos corregidos (0 restantes salvo el ejemplo `old.md`). Tablero: planes P1–P24 (antes P1–P21) y recuento de informes de fase E.
README, CURRENT (≤150 líneas, tabla E26) y cabecera de STATE reescritos.

## Mantenimiento posterior a la auditoría (31-10-2026)

- **D13:** registro T054 (E25-22), T055 (E25-23) y T056 (instalación del 3.25, testimonio); informe [E25-23](../docs/capture/e25-23-interrupcion-captura-larga.md) redactado desde la evidencia (5 s OK, 15→20 s, 30 s→`65535` y `shooting` >90 s; causa sin demostrar).
- **C10:** los 15 fallos/errores de `test_s402_static_closure.py` en la suite completa eran una colisión de módulos `fw` en `sys.modules`; los 2 de `test_subsystem_index` venían del informe nuevo sin indexar.
- **C11:** dependencias de CI fijadas en `knowledge/requirements-ci.txt`; `pyelftools` retirado; `F821` corregido; `repo_audit.py` ignora cifras de copias históricas.
- **R3/R6 (historial):** con orden del usuario («hazlas todas»), `git filter-repo` quitó `libmprctrl.so`, el número de serie y el correo personal de los 727 commits; `main` publicado con `--force-with-lease` y árbol idéntico. SHA citados remapeados. Respaldo previo: `~/a6000-respaldo-historial-20261031.git`. Queda R7 (refs de PR y fork ajeno en GitHub).

## E26-R36 — causa del fallo del 3.25 frente al 3.23 (31-10-2026)

- **Pedido:** verificar de inicio a fin, dos veces, por qué falló el 3.25 si el 3.23 (solo Darwin) se instaló bien.
- **Paquetes:** `.dat` instalados descifrados (auditor E25-06) = FDAT plano; frente al 3.21, el 3.23 cambia `darwin_core.bin`/`darwin.sum` y el 3.25 además `dev/nflasha3`/`part_image.sum`. El `nflasha3` del 3.25 instalado = `bb9ce25a…`.
- **Binario (Capstone, releído):** `c01fdd8e` arma la lista de sectores desde `off>>9` y el residuo solo va al aviso y a `trabajo+8`; `c01fccd2` copia 0x18 B; ARM7 `0x1338`/`0x3f4` leen `+0`, `+4`, `+0xc` (16 registros) y `+0x10` (destino), nunca `+8`. `ldec.ko` (Linux) programa el LDEC igual. El residuo no llega al silicio.
- **Datos:** 16 imágenes Sony, 19 489 bloques, 311 824 registros: siempre residuo 0 y 16 × 4096 B (dos parsers coinciden). Cota de Sony `cmpr.c`: 4112 B por registro de 4 KiB. El 3.25: 359 residuos, bloques 0/48/57 = 1 registro de 73 732 B. Montaje (bloque 0) y primera entrada RAMCFG (bloque 240) caen en bloques defectuosos → −302.
- **Arreglo:** `tpzl.py` alinea a 512, recompone con 16 registros almacenados y `rebuild` rechaza particiones con `hardware_violations`; regresión primero (fallaba), 49 pruebas pasan; construcción completa en temporal cumple el formato de Sony con el mismo contenido FAT. La variante «alinear a 512» del README no bastaba.
- **Límite:** sin confirmación física (UART). El Darwin y el BIONZ nuevos del 3.25 nunca se han ejecutado. Entregables: `docs/capture/e26-r36-causa-fallo-325.md`, `analysis/e26-recovery/r36_ldec_records.py`, `r36-ldec-records.json`.

## E26-R37 — cierre estático de la recuperación (31-10-2026)

- **Pedido:** avanzar letra por letra (a→d) hasta cerrar todo lo estático tras R36.
- **(a)** `c01f1de6` trazado: solo `\updater\mode` en `nflasha2` fija el modo 3 (`c01f1e14 cbz` → `movs r0,#3`; R26 lo había leído al revés). El modo 3 carga el actualizador de `nflasha1` (dispositivo 1, intacto: `\boot\{loadaddr.txt,vmlinux.bin,initrd.img}` de 2013), que con solo `mode` entra en MODE_USER y espera firmware por USB (`UdtrMain.sh`, `execute_ufp.sh`). Teclas (`chk ank` → modo 5, ajuste) y Backup llevan a modos que leen `nflasha3`. `c01f51f4` solo envía el modo.
- **(b)** `scripts/e26_recovery/build_326.py`: 3.26 = 3.24 oficial con versión 3.26 (CRC de cabecera, suma y cifrado del primer bloque, DEND). Verificado con el auditor E25-06 (descifrado completo = FDAT) y con `fwtool`; mismos rangos de diferencia que 3.23→3.24.
- **(c)** Loader2 (`c003126c`) y Loader3 (`c01f4edc`) solo encienden la UART si `Backup[0x510015]==1`; 12/12 BK4 = 0. Una UART pasiva no confirma R36; solo el vídeo del LED.
- **(d)** Darwin 3.25: `0x20003716` está en la zona que `__scatterload_zeroinit` (`0x4494`) pone a 0; los vectores 70–73/76 que pisa la cueva son IRQ 54–57/60 y no hay ningún acceso a `NVIC_ISER1`.
- **Entregables:** `docs/capture/e26-r37-cierre-estatico-recuperacion.md`, `tests/test_e26_r37_cierre_estatico.py` (5), `analysis/e26-recovery/manifest-recuperacion-326.json`; pendiente nuevo `E26-FISICO-UPDATERMODE`.

## E26-R38 — guard del actualizador y entrada mínima `\updater\mode` (31-10-2026)

- **Pedido:** «investiga más a fondo» tras R37; se cierra la suposición abierta (comparación de versión) y se baja la escritura física al byte.
- **`sauu` (initrd cramfs de `nflasha1`):** `isVersionOK` (`0xd3d0`) compara con `updater/dat4` (`getVersion` `0xf6e4`, u16 LE); igual solo si falta `comp` (`IsValid` `0xf0b8`) o con `-m`; `-s` acepta todo (constructor `0xd180`).
- **Cuerpo (`libupdaterbody.so` 3.21):** `StartUpdate` borra `comp`; `CompleteUpdate` hace `setVersion(mayor<<8|menor)` (`0x152a8`), borra `mode1…6`, crea `comp` y borra `mode`. `uincomp` solo con `updater_sum` (ausente en los tar 3.2x).
- **Datos:** `nflasha2` del 20-10: `dat4 = 21 03`, `comp` oculto, par LFN+SFN `mode` borrado en las entradas 4–5 de `\updater`. Loader3 (`c01f44c6`/`c01f3f34`) solo compara el nombre corto en el primer clúster y no lee datos.
- **Entregables:** `docs/capture/e26-r38-guard-y-entrada-updater.md`, `scripts/e26_recovery/updater_mode_entry.py` (réplica de Loader3 + parche mínimo; `fsck.vfat -n` limpio), `tests/test_e26_r38_guard_updater.py` (5).
- **Límite:** nada leído de la NAND actual; la persistencia de `MODE` sin LFN es inferencia sobre `vfat`/busybox.

## E26-R39 — investigación estática a fondo (31-10-2026)

- **Pedido:** «hazlas todas, mientras se pueda avanzar en modo estático» (seis líneas tras R38).
- **Emulación:** `analysis/e26-recovery/r39_tpzl_emu.py` ejecuta en Unicorn Loader3 `c01fe4ec`/`c01fdd8e` y ARM7 `0x3f4` (sustituye solo `c020xxxx` ausentes y E/S); LDEC modelado. 3.25: 361/369 fallos (bloque 0 primero, 359 avisos de residuo); Sony y corregida: 0. Residuo en trabajo+8, nunca en registros LDEC.
- **NAND:** particiones = ventanas lineales de `nflasha` (473 MiB lógicos); `nand.ko` = MuMin (LTU/VBM/PBM, bloques malos, ECC/extra) → sector 132 no traducible; `0xE5→0x4D` necesita 0→1.
- **Actualizador:** `/sbin/init` + `insmod.sh` solo montan `nflasha2`; Darwin 3.25 = Sony + 22 B. Kernel `3.0.27_nl-rt106` = árbol GPL: búsqueda `nls_strnicmp`, `shortname=mixed` lista `MODE`. Guard: modelo/región/versión, sin batería.
- **Clave:** sin paquetes con loader; ningún cargador toca `0xc0001200`; el actualizador ya lee SRAM de arranque → `E26-R39-CLAVE-SRAM`.
- **Entregables:** `docs/capture/e26-r39-estatico-profundo.md`, `tests/test_e26_r39_estatico_profundo.py` (9), `r39-tpzl-emu.json`.

## E26-R40 — JTAG/SWD del BIONZ (31-10-2026)

- **Pedido:** analizar JTAG/SWD como alternativa a lo físico tras R39 (escribir `nflasha2` sin lector externo).
- **DAP CoreSight** (FUENTE, GPL de Sony): `0xf2710000`, 4 CTI, `dap.c` solo lo usa para una IRQ de la PMU; literal de desbloqueo `0xC5ACCE55` único en el kernel.
- **Sin bloqueo de software** (BINARIO): barrido de literales en BootROM/Loader2/Loader3/ARM7 sobre `0xf2710000`–`0xf271ffff`: 0 en los cuatro.
- **Silicio pensado para ICE:** `defconfig` `cxd90014_ice_initrd`/`ice_nfs` arrancan con `initrd`/cmdline fijos, sin `nflasha1`.
- **Ventana sin apagado:** `c01f3bf6: b #0xc01f3bc8` (bytes `e7e7`), bucle de LED tras −302 sin `wfi` ni apagado.
- **Límite real:** población de R4911/R4912 y eFuse de seguridad (junto al bloque JTAG en el manual) no están en ningún binario accesible; mismo límite que la clave de `nflasha0` (R33).
- **Entregables:** `docs/capture/e26-r40-jtag-swd-bionz.md`, `tests/test_e26_r40_jtag_swd.py` (8). Anota R5-SIDEA/R5-BIONZ; no los cierra (siguen físicos).

## E26-R41 — caminos estáticos restantes (31-10-2026)

- **Pedido:** «verifica los caminos estáticos faltantes por descubrir».
- **Consola de Loader3** (BINARIO): `c01f379a` lee la UART, con `\r` compara `beast`/`ldump`; `ldump` (`c01f3708`) solo hace `ldrb/ldrh/ldr`; `beast` (`c01f376e`) sale si `[0xc0060014]=0`. El bucle de LED llama a `c01f5008` (PL011: `IBRD 0x1a`, `FBRD 3`, `LCRH 0x70`, `CR 0x701`). Loader2 trae la misma consola.
- **Muda** (DATOS): `0x510015=0` → nivel UART 0 y `beast` desactivado en los 12 BK4.
- **Wait ICE:** `c01f0cc2: bl c01f48cc`, antes de `c01f0cca`; GPIO de Backup `0xf90449/0xf9044a` = 14/17; espera `[0xc0045804]≠0`.
- **Entregables:** `docs/capture/e26-r41-caminos-estaticos-restantes.md`, `tests/test_e26_r41_consola_loader3.py` (4); pendiente nuevo `E26-R41-ICE-GPIO`. Corrige R13, R37 §4 y R40 §6.
- **§7 (límites completados, «completa esos»):** Loader2 `c0030014: blx c003110c(0)` y `c0030020: blx c00308b8(0,7)` → `[0xc006000c]=0` (UART0); GPL `regs-clk.h`/`uart.S`/`clock.c`: 48 MHz, `IBRD 0x1a`/`FBRD 3` = 115 200; ningún cargador activa `OCTRL(2)+IEN` (sí `uart_init` con `UART_IO_INIT`, solo en `ice_initrd`). GPIO: `gpiopin_to_irq` puerto 0 = `GPIO_S` → bolas `GPIO_n` = puerto 0; el 14.17 no se puede determinar (falta la tabla de pines) → `E26-R41-ICE-GPIO` cerrado con límite. Pruebas: 6.

## E26-R42 — búsqueda externa en GitHub y esquema JTAG/eFuse (31-10-2026)

- **Pedido:** buscar en GitHub información nueva sobre ingeniería inversa/decompilación de la A6000 y verificar qué más da el código fuente (GPL) y el pinout en PDF.
- **Repos externos** (clonados en lectura fuera del repo): tres cubren la A6000 directamente (RafalB82, CliffVale, dhihacker) sin nada nuevo sobre arranque/recuperación; `cokeenet/zve10-qemu` (ZV-E10, CXD90045) y `Erlla/sony-a7m4-custom-firmware` (A7 IV) tienen vías de recuperación probadas en hardware real, pero no transferibles (SoC y arquitectura de arranque distintos: `fastboot`/eMMC vs NAND+Loader2/Loader3 del CXD90014).
- **Esquema (DATOS):** `pdftotext -layout` (el `.txt` versionado) pierde por completo la hoja JTAG/eFuse (pág. 26) y el neto `XRESET_CR` (pág. 24); `pdftotext` sin `-layout` + render de página (`pdftoppm`) sí los recupera. Bolas: TDI=G25/TCK=H25/TMS=F26 (atadas a VDD1), TDO=F25/RTCK=G26, NTRST=H26 (neto `XRESET_CR`); `FUSE_EN`=T12 atado a VDD2, `FUSE_CLK`=R12 sin red; SWCLK=W25/SWDIO=W26 sin atar. `XRESET_CR` = también la entrada `XRESET` del propio IC6000 (bola K6, hoja 1/7, vía `R6000` XX).
- **GPIO:** cobertura exhaustiva (54 páginas): solo existen `GPIO_0..16`/`GPIO_S_0..16` (puerto 0) y `GPIO_SB_0..6` (puerto 1); ningún nombre para el puerto 14. Confirma el límite de `E26-R41-ICE-GPIO`.
- **Entregables:** `docs/capture/e26-r42-busqueda-externa-y-esquema-jtag.md`, `tests/test_e26_r42_esquema_jtag_efuse.py` (3); pendiente nuevo `E26-R42-EXTERNO` (cerrado). No cambia ninguna vía de recuperación.

## E26-R43 — cierre estático de CL1000/BOOT_MAIN (bit0): sin acceso externo (31-10-2026)

Petición del usuario: verificar si la clave de `nflasha0` es realmente imprescindible o hay alternativa, y cerrar de
forma estática si forzar `CL1000` a masa es viable, revisando también el código GPL de Sony.

- **GPL (FUENTE SONY):** `regs-misc.h` de `mach-cxd90014` y `mach-cxd4132` solo nombra el bit 1 (`BOOT_SERIAL_IN`/`BM1`);
  el bit 0 (`BOOT_MAIN`) no tiene definición ni polaridad en ningún archivo del árbol GPL. No hay alternativa en
  software: sigue siendo un strap de hardware puro.
- **Esquema (ESQUEMA, vectorial — `pdftotext -bbox` + `pdftocairo -svg`, sin rasterizar ni OCR):** trazado exhaustivo de
  la hoja CLK BOOT (página 24): `CL1000`/`BOOT_MAIN` (P7) termina en el punto de prueba sin ningún salto hacia la
  columna de exportación global — **no hay atajo por el conector Multi externo (CN4001)**. Sigue siendo intervención
  física interna; polaridad no determinable sin hardware (igual que R31 §3/R32 §5, sin cambios).
- **Efecto lateral (corrección):** al trazar la misma hoja se confirmó que `BOOT_SERIAL_IN` (H21, bit1) sí exporta, y
  llega al **pin 10** de CN4001 (etiqueta de conector `AD_JACK_IN`), no al pin 9 como daban por hecho R11/R19/R20/R29
  (agrupaban por fila de texto, que en esta hoja no coincide en altura con el trazo real — mismo problema que motivó
  el pixel-trace propio de R29 para CN4906, nunca aplicado a CN4001 hasta ahora). El pin 9 solo lleva
  `DEBUG_UART0_RXD`, señal de consola independiente.
- **Entregables:** `docs/capture/e26-r43-cl1000-sin-acceso-externo.md`, `analysis/e26-recovery/r43_cl1000_cn4001_trace.py`,
  `tests/test_e26_r43_cl1000_cn4001.py` (3, en verde). Pendientes: `E26-R43-CL1000-ACCESO` (cerrado), nuevo
  `E26-R43-PIN10-CONTINUIDAD` (físico). No cambia el objetivo de recuperación ni abre vía nueva: confirma que lo que
  falta sigue siendo físico.

## E26-R44 — ¿otra forma de obtener la clave de nflasha0, o forzarla? (31-10-2026)

Petición del usuario, continuando R43: ¿hay alternativa a la clave, o se puede forzar?

- **Desensamblado directo** (Capstone, no pseudocódigo) de la comprobación de clave en `main`: una sola palabra de 32
  bits (la segunda palabra guardada es solo `~crc32`, sin secreto adicional), comparada en una única instrucción
  (`ldrd`+`cmp`) — sin bucle byte a byte, sin canal lateral de tiempos explotable. `error_blink` (`0xffff0d62`) es un
  **bucle infinito que nunca retorna**: cada intento fallido exige apagar y encender la cámara. **Fuerza bruta
  descartada**: 2³² intentos por este interfaz, inviable incluso automatizada (años, no horas).
- **Ninguna alternativa software** para leer/derivar la clave: Loader2 (247/247) y Loader3 (674/674), ya mapeados al
  100 %, no tocan `nflasha0`.
- **Mejor vía que la clave, ya documentada pero no resaltada así antes** (R20/R23, `E26-R20-GPIO4`): si `GPIO4.22`
  lee `!=0` al arrancar, `main` salta a `serial_entry()` sin pasar nunca por la comprobación — no exige conocer ningún
  secreto. El usuario pidió reabrir la búsqueda del pin físico con el método vectorial de R43: único bloque "GPIO SYS"
  en las 54 páginas del esquema, sin dato que confirme que sea el canal 4 del mapa de registros (el GPL de Sony da el
  cálculo de dirección pero no el mapeo canal→bola). Candidato débil por descarte: `GPIO_SB_5` (bola N8) es la única
  del grupo sin red de cámara nombrada. **No cierra.**
- **Entregables:** `docs/capture/e26-r44-gpio4-bit22-busqueda-pin.md`, `tests/test_e26_r44_gpio4_clave.py` (4, verde).
  PENDIENTES: cierra `E26-R44-CLAVE-FUERZA-BRUTA` y `E26-R44-GPIO4-BIT22-BYPASS` (bypass ya conocido, impacto
  precisado); abre `E26-R44-GPIO4-PIN` (sin cierre) y `E26-R44-AVCAM-GPIO4` (binario, rastrear llamadores con banco 4
  de la lectura genérica de GPIO en `av-cam.bin`, no iniciado — requiere sesión REA ~8 min).

## E26-R44 §6 — sesión REA de av-cam.bin: pin de GPIO4.22, bloqueado por el límite de E1 (01-11-2026)

Petición del usuario: iniciar la sesión REA de `av-cam.bin` para `E26-R44-AVCAM-GPIO4`.

- Primitiva de lectura de GPIO por banco (`FUN_4398f990`, `base=0xf2910010+banco*0x100`): **un solo llamador** en todo
  el binario, `FUN_43b5e2bc`, que acota el banco a 0–17 (banco 4 permitido, da exactamente `0xf2910410`) y tiene
  **26 llamadores**. Ninguno pasa banco/bit como constante: todos resuelven contra la base de datos de propiedades de
  Sony mediante IDs opacos (`0x00f902a9`, fuera del rango de direcciones del binario) — **el mismo mecanismo sin
  resolver de `E1`/`ModelScalarPb`**.
- 3/26 llamadores identificados por nombre vía tabla de registro de propiedades (`eosw_port`/`[EO_SW]`,
  `rvport`/`[PanelReverse]`, `esport`/`[EyeSens]`): los tres son funciones normales de cámara, ninguno de arranque.
- **No se identificó el pin de `GPIO4.22`.** Bloqueado por el mismo límite que `E1`: los valores reales de banco/bit
  no están en `av-cam.bin` como datos estáticos — dependen de una base de datos de propiedades no localizada.
- Sesión REA cerrada limpiamente; `exp2-session-log.jsonl` restaurado con `git checkout`.
- **Entregables:** `docs/capture/e26-r44-gpio4-bit22-busqueda-pin.md` §6. PENDIENTES: `E26-R44-AVCAM-GPIO4` pasa de
  ABIERTO a **BLOQUEADO** (mismo origen que `E1`); cruzado en la fila de `E1`.

## R8 — publicación de los binarios 3.23/3.24 como GitHub Release (01-11-2026)

Petición expresa del usuario: subir los dos firmware custom ya construidos en E25-05 (el que apaga las bobinas y el
obturador mecánico completo, y el de recuperación) como release de GitHub, con sección de copyright en el README.

- Verificado que `analysis/darwin-patch/fdat/experimental-323/firmware_packed.dat` (`4c21353d…`) es exactamente el
  hash comprobado antes de flashear en T040, y que `recuperacion-324/firmware_packed.dat` (`e1345aff…`) es su
  recuperación verificada offline (E25-05, 69/69 checks) nunca instalada en cámara real.
- Publicados en el [release `fw-3.23-3.24`](https://github.com/nicolvus/a6000-fw-decomp/releases/tag/fw-3.23-3.24)
  (no en el árbol de git, que sigue sin firmware de Sony) con `SHA256SUMS.txt` y notas: estado real de cada paquete,
  pasos de instalación/verificación y aviso de copyright (investigación/interoperabilidad, sin redistribuir fuente
  de Sony, retirada a petición del titular).
- README: enlace al release en «Instalación del 3.23», nueva sección «Recrear lo mostrado en el hilo de r/a6000»
  (pasos para reproducir la publicación de Reddit: 3.23 + `camera_silent.py`) y «Copyright de los binarios
  publicados».
- **Entregables:** release de GitHub, README actualizado, [R8 en PENDIENTES](../docs/PENDIENTES.md) CERRADO.

## Wiki de réplica, LICENSE y README reducido (01-11-2026)

- Petición del usuario: quitar el copyright del release (queda solo en el README), reducir el README y crear una wiki para replicar todo de principio a fin.
- `wiki/` (11 páginas) y `scripts/replicar/generar_nucleos.py`: reconstruir 3.23/3.24 desde el firmware oficial reproduce exactamente los SHA-256 del release (`4c21353d…`, `e1345aff…`; 69/69 comprobaciones).
- `LICENSE` MIT solo para código y documentación propios.
- Publicada en la wiki de GitHub («Wiki CFW Sony a6000»); auditoría sin incoherencias.

## E26-R45 — firmware 3.25c experimental (01-11-2026)

- Petición del usuario: construir el 3.25 corregido, corregir todo lo que bloqueó la cámara y publicarlo como experimental y teórico con pruebas.
- Corregido además un riesgo que el constructor de R36 introducía: bloques recompuestos de 129 sectores (Sony ≤ 126 en `nflasha3`). `tpzl._splice` conserva los registros de Sony de las páginas no tocadas (regresión primero).
- `scripts/e25_27/verify_325c.py` → `analysis/e25-27/verify-325c.json`: 30/30 sobre el `.dat` final con controles (Sony 3.21 y el 3.25 que bloqueó); emulación Loader3+ARM7: 0/369 fallos frente a 361.
- Release `fw-3.25c-experimental` (*pre-release*): 3.25c, 3.26 de vuelta atrás, SHA256SUMS y la evidencia. Informe [R45](../docs/capture/e26-r45-firmware-325c-experimental.md).
- 01-11-2026 (seguimiento, petición del usuario): README, wiki, tablero y portada actualizados para presentar el 3.25c como alternativa experimental al 3.25 original (que sigue sin publicarse).
- 01-11-2026: `README.en.md` (versión en inglés) enlazado con un botón al inicio del README; copyright cubre también el release 3.25c.
- 01-11-2026: wiki, CONTRIBUTING y notas de releases en inglés; wiki española sincronizada con los mismos datos. Los informes siguen en español.
- 03-11-2026: **CAM-01 cerrado con límite** — familia CAMERA con 0 menciones abiertas por medidas (`analysis/camera_closure/`, `tests/test_camera_closure.py`): callbacks `0x437b8774`/`0x437b7778`/`0x436ea2d0`/`0x43705d64` sí registrados por puntero PC-relativo; seis funciones sin referencia estática; ficheros fuente casi nunca citados. Avance real 24,50 %.
- 03-11-2026: **CAM-02 cerrado con límite** — familia CAM (7 etiquetas) con 0 menciones abiertas por medidas; corrige S600/S601 (sí citan ficheros fuente). `analysis/camera_closure/` ampliado.
- 03-11-2026: `[CAMCORE]` (S107) cerrada por medidas, como CAM-02.
- 03-11-2026: familia IMAGING (S611, S631) cerrada por medidas; el barrido bl de camera_closure pasa a patrón de halfwords (el lineal daba 0 llamadores); corrige S122 (0x438792dc sí tiene bl).
- 03-11-2026: S632 documenta y cierra la familia MODE (`[MODE_SNR_BUS_THROUGH]` hito; `[MODE_CAP*]`, `[MODEFLG]` en el mismo informe). Cobertura 208/372.
- 03-11-2026: familia MODE 6/6 (los cinco [MODE_CAP*] pasan de no-modulo a sub-etiqueta de [IMAGING_CAP]); cobertura 213/372.
- 03-11-2026: S633 cierra la familia STK 6/6 (cinco [STK_*] a sub-etiqueta de [STK]; S501 sin NO VERIFICADO). Cobertura 218/372.
- 03-11-2026: familia MOUNT (S133, S608, S613) sin menciones abiertas, por medidas.
- 03-11-2026: familia OTROS cerrada (S634 + cierres de 49 informes); censo 364/372, 0 pendientes.
- 03-11-2026: S635 documenta [OSD] (última etiqueta cubierta sin informe propio).
- 03-11-2026: S636 documenta [D0]-[D7] como sub-etiquetas de [CAM_UTIL_ADJ]; censo 372/372.
- 03-11-2026: auditoría de pendientes tras S636: review_reports regenerado (762 informes; 1800 abiertas / 2737 verificadas), sin rutas nuevas; ver PENDIENTES. Sesión previa cortada por un `grep -rn` recursivo sobre `analysis/` (sin resultado registrado).
- 03-11-2026: revisión de las 154 líneas sin marca: 23 marcadas NO_VERIFICADO (REV-01), 131 apartadas; añadibles 0.
- 03-11-2026: REV-01 parcial: 12/23 cerradas con medidas (analysis/rev01/); 11 pendientes de sesión REA.
- 03-11-2026: REV-01 14/23 (sesión REA: adjust_cmd_recon 85, clk_ctrl 374); quedan 9.
- 03-11-2026: REV-01 cerrado con límite (23/23); corrige apl (A7S no idéntico) y label_map (solo IDT_OPD renombrado). analysis/rev01/.
- 03-11-2026: R46 — procedimiento físico planeado para SWD al BIONZ sin osciloscopio (fases F1–F9); R4911/R4912/CN4906 confirmados sin montar por el usuario.
- 03-11-2026: R47 — primer contacto SWD real (RP2040 Zero + debugprobe-zero): DPIDR/APs leídos, RAM volcada (hashes fuera del repo), Loader3 en RAM idéntico a Sony; `halt`+registros mide el −302 en LDR2/LNG/SHT; cadena de puntos de parada sobre el arranque real confirma que P2 (`CFG_E:Load file`) falla al cargar `\sabin\idt_cam.bin` de `nflasha3` (§15), confirmando R36 en la cámara.
- 03-11-2026: R48 — plan de entrada al actualizador por SWD sin escribir NAND (forzar `r0=0` en `chk updater`, c01f15c0); Loader3 no puede escribir bloques (`muminblk_request` ignora las escrituras). P0 preparado (pmca, paquete 3.26 verificado). Primer intento de P1 no vio el patrón de doble arranque esperado y se detuvo solo; muestreo posterior corrige la lectura: el doble arranque es meter-batería-luego-interruptor, no cada encendido. El usuario entró al actualizador por su cuenta; primera instalación del 3.26 cortada al 45 % (`0x1063`, NG de Darwin).
- 03-11-2026: R49 — cierre: `r48_updater_swd.cfg` corregido para el arranque único real; P1 ejecutado con éxito (BootMode 3 elegido, entrada al actualizador en 696 ms); diagnóstico por SWD tras el fallo (registros banked `sp_svc`/`lr_svc`, no los alias genéricos) confirma que el kernel seguía sano y nada se había confirmado (versión seguía en 3.25); reintento de instalación completo (`CMD_COMPLETE`). **Cámara recuperada: arranca normal, firmware 3.26 confirmado.**
- 07-11-2026: R65 — rama EFCS de Darwin: `t`=0 en BSS (E26-R64-CORTINA cerrado), µs, `S+0x48 = T − u16[G+0x42]` con EFCS activado (E26-R62-DARWIN-IP cerrado con límite); origen de G no localizado (E26-R65-G42); prueba `0x30102+0x8a` propuesta (E26-R65-8A). Test `tests/test_e26_r65_darwin_efcs_tiempo.py`.
- 07-11-2026: R66 — B/G de Darwin son las propiedades NVRAM `0x1850001`/`0x1850000` (tabla BIONZ `0x43fe8c38`); corrige la asignación a BK4 `0x30102` (R58 §13, R61–R65); `G+0x42 = 3407` µs sin cambios desde el 20-10; la pérdida EFCS no viene de Darwin; propuesta `0x1850001+0x86` (E26-R66-B86). Test `tests/test_e26_r66_bloques_darwin_nvram.py`.
- 07-11-2026: R67 — eventos A/B de Darwin con EFCS = P4C ← 0 (`CA_1ST_CURTAIN_START`) y P4E ← 1 (`2ND_CURTAIN_MG`); la pérdida queda en el retardo flanco→reinicio del BIONZ/sensor o en la cortina; propuesta de lectura pasiva E26-R67-GPIO9; E24-05e parcial. Test `tests/test_e26_r67_eventos_darwin.py`.
- 07-11-2026: triaje de PENDIENTES — 67 filas cerradas (superadas por R49 o por R54–R56, históricas o sin fuente; E11 con la premisa corregida por R67); E25-07 cerrado con procedimiento `sha256sum -c` y `recuperacion-323` obsoleto; quedan 15 abiertas (físicas, autorización, repositorio o carril GUI).
- 07-11-2026: R68 — auditoría de R65–R67: corregidos R65 §3 (la rama `< −150` no explica el negro), R65 §1–2 (`0x30102`), la saturación de E26-R66-B86 (solo T < 3407 − B86) y la tabla global de CURRENT (3.37 oficial, hito 3.30); cuatro afirmaciones pasan a INFERENCIA. Test de saturación en `tests/test_e26_r67_eventos_darwin.py`.
- 07-11-2026: R69 — revisión de R56–R64 con notas de corrección (R58 §3/§13, R61, R62 §3–4, R63 §6, R64); inferencias de R65–R68 cerradas (P4E ← 1 suelta la trasera; A–B independiente de `ip`; `t` = 0 y flujo backup como INFERENCIA fuerte); E26-R66-B86 descartado, E26-R67-GPIO9 fusionado en E26-R66-RESET (procedimiento listo).
- 07-11-2026: R70 — máquinas de secuencias de Darwin; P4C ← 1 en la preparación y en el rearme (A siempre produce flanco); `ip` escribe P4A/P42/P05/P35/P56; lectores de `G+0x42` vía `0x182d8` son plazos de decenas de ms; test `test_e26_r70_secuencias_darwin.py`.
- 07-11-2026: R71 — medida en cámara (solo lectura) de los GPIO del BIONZ; E26-R66-RESET pasa a PARCIAL.
- 07-11-2026: R72 — `0x30087` → `record+0x156` en el planificador EFCS; config. de mecanismo de Darwin fuera de `darwin_core`.
- 07-11-2026: R73 — REA con límite de 1 h: destino de `0x30087` (StillInfo) y ganchos de depuración; E26-R72-30087 cerrado.
- 07-11-2026: R80 — auditoría del parche R76: scripts reparados, cave con límites y validación, gradiente no corregible desde Darwin.
- 07-11-2026: R74 — conclusión final del negro con EFCS: causa física; test `test_e26_r74_efcs_bionz.py`.
- 07-11-2026: R75 — verificación de R74 y de la secuencia A/B de Darwin; la pérdida sigue a `B − t0`, no al flanco A; test `test_e26_r75_verificacion_r74_darwin.py`.
- 07-11-2026: R77 — preparación, P4D y orden temporal (estático): P4D ← 1 solo tras el armado con EFCS, retardos fijos sin T; test `test_e26_r77_preparacion.py`.
- 07-11-2026: R78 — límites de R77 cerrados (semántica del intérprete, acciones 09/0a/13/14 sobre la máquina S, alcance de `0x1fee2`); test `test_e26_r78_limites_r77.py`.
- 07-11-2026: R79 — restos de R78 cerrados (handlers de tabla `0x295c4`/`0x25b70`, acciones 04–06/`0x2f` de S, reejecución de S); test `test_e26_r79_restos_r78.py`.
- 07-11-2026: R81 — auditoría del parche EFCS: el cave `0x13d5a` está en la función viva `0x13d58`; parche bloqueado; test `test_e26_r81_parche_efcs.py`.
- 07-11-2026: R82 — parche EFCS v3: reescritura en sitio de `0x18d6e..0x18e0f` con la tabla integrada (vía A, verificada con 3 métodos), volcados NVRAM listos (D), evidencia de tamaño del core (C), sin hueco ≥ 40 B (B); test `test_e26_r82_parche_efcs_v3.py`.
- 07-11-2026: R83 — informe final de la investigación EFCS (R65–R82).
- 07-11-2026: G2/G4 parcial — formato `string_*.uxc` verificado + editor de ida y vuelta (`scripts/gui/uxc_strings.py`, `test_gui_uxc_strings.py`); ítem de menú `CmnViewMenuItemStruct` verificado con la tabla Creative Style de `viewUnified2.so` (REA); colores `color_cmn` como RGBA de 8 B. Informe: `docs/gui/g04-menus-y-recursos.md`.
- 07-11-2026: G8/G2/G4 (offline) — veredicto de integridad de `/usr` (solo CRC-32, FDAT sin firma), cambio de texto en copia ext2 verificado con debugfs+e2fsck, `scripts/gui/menu_tables.py` (93 carreras de tablas). Propuesta: prueba B (bind-mount reversible) con autorización. `docs/gui/g04-menus-y-recursos.md` §6–9.
- 07-11-2026: G9 — ajuste Silent Shooting/Shutter Type del A6300: 4 capas (CautionConfig nodos, viewUnified elementos, libObj camera-user, av-cam), `scripts/gui/setting_nodes.py`; corrige E007 (nodo SilentShutter de la A6000 = SteadyShot). `docs/gui/g09-silent-a6300-menu.md`.
- 07-11-2026: G9 ampliado — capa de mensajes PARAMID_* (A6000 ya tiene Silent y FrontEShutter; A6300 añade SHUTTER_TYPE), builds no intercambiables (wrappers fundidos en A6300), barrido de ProcessId descartado por ruido.
- 07-11-2026: G9 — las páginas de menú son arrays de punteros a nodos raíz (relocaciones ABS32 en viewUnified2); A6300 inserta SilentShutter antes de EFCS en las mismas 5 páginas que la A6000 usa para EFCS. Plan: sustituir/alargar entradas + reutilizar el nodo stub.
- 07-11-2026: G9 §5c — consumidor de las páginas de menú: _INIT_70 de viewUnified2 (A6000) construye 5 páginas con EFCS (array de hijos + cuenta constante); ruta de menor coste = sustituir símbolo de relocación; insertar exige relocación nueva + cuenta.
- 07-11-2026: G9 §5d — decisión de insertar (no sustituir); viabilidad: sin hueco en .rel.dyn, sin GNU_RELRO, sin cuevas de código; mecanismo = PT_LOAD añadido + copia de .rel.dyn + literal/cuenta por página en _INIT_70 (páginas 1–3 localizadas).
- 07-11-2026: G9 §5e — prototipo add_menu_entry.py (segmento PT_LOAD + relocaciones + literal/cuenta) verificado con qemu-user+gdb: 5 páginas con cuenta+1 y la entrada nueva antes del EFCS; corrige array de la página 3. Herramientas: add_menu_entry.py, qemu_sysroot.py.
- 07-11-2026: G9 §7 — paquete de prueba Silent Shooting (A6300) que reutiliza el ajuste EFCS 0x46 (semántica del CFW): build_silent_menu_test.py, camera_ui_test.py (probe/deploy/revert, dry-run por defecto); carga verificada con qemu-user. Sin cámara.
- 07-11-2026: G9 §7b — prueba en cámara: probe OK (md5 3.21 coinciden), bind OK, pero im.elf ignora SIGTERM, sin supervisor; kill -9 + relanzado manual => la cámara se reinicia sola y se pierden los montajes. Vía temporal descartada; queda flasheo de nflasha15.
- 07-11-2026: G9 §8 — reconstrucción de nflasha15 (TPZL de ext2): build_nflasha15.py + build_package_nflasha15.py; 135/2373 bloques recompuestos, fsck limpio, decodificador independiente coincide; paquetes 3.39 (menú) y 3.40 (vuelta atrás) construidos offline.
- 07-11-2026: G9 §8b — paquete 3.39 rehecho con bloque TPZL 0 = Sony (solo contadores ext2) y Darwin v3 (R82); auditoría independiente 23/23 OK; vuelta atrás 3.40 = 3.38 con /usr de Sony.
- 08-11-2026: G9 §8c — fallo del 3.39 diagnosticado por SWD (assert de ResourceManager por ids de texto sin ranura en el índice del A6000); 3.40 corregido y auditado 22/22; vuelta atrás 3.41.
- 08-11-2026: G9 §8d — 3.40 (menú corregido) deja la cámara en error LED −307 de Loader3; recuperada con 3.41 (paquete base + /usr Sony). Causa sin determinar; la UI sigue sin probarse.
- 08-11-2026: R82 en cámara — 3.43 con Darwin v3 arranca; tabla NVRAM de prueba (c=2000 µs) elimina el negro con EFCS: la NVRAM llega a Darwin. 3.42 (menú sin Darwin) no arranca → culpable `nflasha15`. Nuevo `scripts/senser_efcs_table_write.py`.
- 08-11-2026: cierre de sesión — informes G10 (menú Silent) y R84 (Darwin v3 en cámara); cámara en 3.43 con tabla NVRAM de prueba.
- 08-11-2026: G11 — auditoría del −307 (Loader3 no lee datos de `nflasha15`; −307 = init UDIF/MuMin), paquetes 3.39–3.42 verificados; corregido el modo de los ficheros en `build_nflasha15.py`.
- 08-11-2026: G11 §6 — verificación estática de `viewUnified2.so`/`CautionConfig.so`/`.uxc`; sin defecto estructural; riesgos R1 (nodo `0x26` reutilizado) y R3 (páginas de 7).
- 08-11-2026: G11 §7 — paquete 3.44a (variante a: sin `viewUnified2.so`) construido y auditado 23/23; auditor con comprobación de modo/uid/gid.
- 08-11-2026: G11 §8 — 3.44a no arranca (Loader2 −201; log en la eSRAM: se queda en `Load LDR3`); recuperada con R48 + 3.45; la cámara queda en 3.45 (= 3.43).
- 08-11-2026: G11 §9 — paquetes de aislamiento 3.46 (solo `.uxc`), 3.47 (solo `CautionConfig.so`) y 3.48 (control con contenido de Sony) construidos y auditados 23/23; sin instalar.
- 08-11-2026: G11 §10 — 3.48 (control) y 3.47 (solo `CautionConfig.so`) instalados: ambos fallan; la causa probable es escribir un `nflasha15` recompuesto. Cámara pendiente de recuperar con el 3.49.
- 08-11-2026: G11 §11 — recuperada con 3.51. Causa común: el arranque normal (BootMode 11) reanuda el WBI de Sony (`nflasha5`), que contiene el TOC y la caché del `/usr` de Sony; el actualizador lo reescribe tras `ud_wbi_drop`. Paquete 3.52 (control sin `nflasha5`) construido, 25/25.
- 08-11-2026: G11 §12 — 3.52 arranca en frío (`BootMode: 1`): causa confirmada. 3.53 (menú completo sin `nflasha5`) construido, 25/25.
- 08-11-2026: G11 §13 — 3.53 en cámara: arranca y aparece «Silent Shooting», sin selector. 3.54: listas del nodo con `0xb`/`0xc` del EFCS en segmento nuevo (qemu OK), 25/25.
- 09-11-2026: G22-B — auditoría del arnés de la UI: `setup.sh` reproducible, `im.sh`+`SHIMENV`, shim corregido (buzones con *timeout*, colas dinámicas, señal segura), `tests/test_gui_harness.py`, informe [G22](../docs/gui/g22-arnes-ui-qemu.md) con el plan F1–F5; verificado en QEMU el mismo punto que el avance 17.
- 09-11-2026: G22-B avance 18 — callbacks de cola de `libosal_uipc` (idx 3/8/9/13) modelados; `FULLLOG`/`ACKQ`; bloqueo ahora en el protocolo de pines (`DataflowInfraPin`, tras acusar `0x61003c`). Ver [G22 §5.1](../docs/gui/g22-arnes-ui-qemu.md).
- 09-11-2026: G22-B avance 19 — emuladas `InternalCmd` alloc (`0x61003c`), backup `nread` (op 30), espera de GPU `dmpgles2` y dmm 1/9; `hal_create` pasa; siguiente: formato real de dmm (MemorySpace) y SIGSEGV no determinista. [G22 §5.2](../docs/gui/g22-arnes-ui-qemu.md).
- 09-11-2026: G22-B avance 20 — `grm_ma.ko` identificado como el servicio 0x14c0424 y emulado; GPU (registros + IRQ); el arnés arranca estable hasta el Window System (640×480). Siguiente: pantalla (F3) y entrada (F4). [G22 §5.3](../docs/gui/g22-arnes-ui-qemu.md).
- 09-11-2026: G22-B avance 21 — cargador completo (66 etapas) y reposo; MEMSCAN: sin píxeles (render por GPU DMP); plan F3 revisado. [G22 §5.4](../docs/gui/g22-arnes-ui-qemu.md).
- 09-11-2026: G22-B avance 22 — `bootin.elf` lanza 8 procesos `im.elf` (letras → fases del IMDB); `appFw.so` (hilo de la UI) nunca se ejecuta, ni con `bootall`; nuevos `INJECT`, `IMSPLIT`, `IMARGS`. F3–F5 no realizadas. [G22 §5.5](../docs/gui/g22-arnes-ui-qemu.md).
- 09-11-2026: G22-B avance 23 — la UI arranca (`appFw.so`+`viewUnified2.so`): faltaba señalar el semáforo `0x83037a` (`SEMSIG`). Bitmap de pantalla a cero → F3 depende de la GPU de DMP. [G22 §5.6](../docs/gui/g22-arnes-ui-qemu.md).
- 10-11-2026: G22-B avance 23b — SEMSIG×4, la UI carga recursos y abre /dev/ldec; pantalla aún a cero (GPU). [G22 §5.6](../docs/gui/g22-arnes-ui-qemu.md).
- 10-11-2026: G22-B avance 23c — AREADUMP/DUMPTHR; lista de comandos de la GPU solo con sincronización; Appframework bloqueado en mutex GL. [G22 §5.6](../docs/gui/g22-arnes-ui-qemu.md).
- 10-11-2026: G22-B avance 24 — GPU mínima (GPUEMU) y protocolo vdf; la UI no se bloquea; pantalla aún a cero (falta renderizar listas DMP). [G22 §5.7](../docs/gui/g22-arnes-ui-qemu.md).
- 10-11-2026: G22-B avance 24b — KEYQ/INJECT por buzón para teclas; w0=2 aceptado, sin vista. [G22 §5.7](../docs/gui/g22-arnes-ui-qemu.md).
- 10-11-2026: G22-B avance 25 — bucle de `Appframework`, ruta `openView` → evento `0x11012001`, tabla de vistas vacía, `InputService::activate` desde las vistas; `OPENVIEW`/`HILO`/`DUMPTHR` lista. Sin vista ni píxeles. [G22 §5.8](../docs/gui/g22-arnes-ui-qemu.md).
- 10-11-2026: G22-B avance 26 — la UI abre ViewScalarboot; GRM 2D sin uso; F3 sigue bloqueada por la GPU de DMP. [G22 §5.9](../docs/gui/g22-arnes-ui-qemu.md).
- 10-11-2026: G22-B avance 27 — ViewRoot abierta con OPENVIEW=view/ROOT; teclas llegan a InputService; bitmap a cero. [G22 §5.10](../docs/gui/g22-arnes-ui-qemu.md).
- 10-11-2026: G22-B avance 28 — corrección: la UI no envía dibujo a la GPU (4 trabajos); ViewRootPowerSw Non-Display por la fecha de model/ROOT. [G22 §5.11](../docs/gui/g22-arnes-ui-qemu.md).
- 10-11-2026: G22-B avance 29 — servicio de fecha modelado sin efecto; ViewRootPowerSw sigue Non-Display. [G22 §5.12](../docs/gui/g22-arnes-ui-qemu.md).
- 10-11-2026: G22-B avance 30 — PATCHFN; Non-Display no es error; falta evento de tecla de encendido. [G22 §5.13](../docs/gui/g22-arnes-ui-qemu.md).
- 10-11-2026: G22-B avance 31 — w1 de INJECT = status del interruptor de encendido; ViewRootPowerSw llega a isBootEECapNone. [G22 §5.14](../docs/gui/g22-arnes-ui-qemu.md).
- 10-11-2026: G22-B avance 32 — status del encendido = w2; BOOTINFO; sin avance en dibujo. [G22 §5.15](../docs/gui/g22-arnes-ui-qemu.md).
- 10-11-2026: G22-B avance 33 — comparación con el log real de la cámara. [G22 §5.16](../docs/gui/g22-arnes-ui-qemu.md).
- 10-11-2026: G22-B avance 34 — la UI no recibe eventos de modelo (falta av-cam); F3/F4/F5 abiertas. [G22 §5.17](../docs/gui/g22-arnes-ui-qemu.md).
- 10-11-2026: G22-B avance 35 — paridad con el registro real hasta `getNumber : 1`; nuevas herramientas del shim (`PATCHFN` halfwords, `TRACEDEREF`, `GMILOG`, `KEYONACTIVE`); F3/F4/F5 abiertas. [G22 §5.18](../docs/gui/g22-arnes-ui-qemu.md).
- 10-11-2026: G22-B avance 35i — `libStm.so` desensamblado: ScalarSTM es servidor petición/respuesta (ops 1..0xb), no espera notificaciones de av-cam; hipótesis descartada. [G22 §5.18i](../docs/gui/g22-arnes-ui-qemu.md).
- 10-11-2026: G22-B avance 35j — la cola `0x102021f` (CameraBackground) recibe órdenes de la propia app (emisor `libObj+0x19d664`), no de av-cam; 2 de 6 colas descartadas. [G22 §5.18j](../docs/gui/g22-arnes-ui-qemu.md).
- 10-11-2026: G22-B avance 35k — `CameraBackground_act` (→`0x19d6e0`/`0x19d664`) lo lanza `im.elf` en `act_all` (tabla `libIMDB`), disparado por `upm.ko`; el arnés no alcanza `act_all`. [G22 §5.18k](../docs/gui/g22-arnes-ui-qemu.md).
- 10-11-2026: G22-B avance 35l — `CMD_ON` inyectado a `0x94016a` no se consume: `main` de `im.elf` espera un `join` (`[0x154c4]`, INFRA1; objetivo sin identificar) antes de su bucle de recepción; shim `CBLOG`/`SYNCMBX`. [G22 §5.18l](../docs/gui/g22-arnes-ui-qemu.md).
- 10-11-2026: G22-B avance 35m — `act_all`/`CameraBackground_act` reproducidos en el arnés (`NOJOIN`, `SYNCMBX`, `THRLOG`); falta la respuesta de `upm.ko` (`ON_CMP`). [G22 §5.18m](../docs/gui/g22-arnes-ui-qemu.md).
- 10-11-2026: G22-B avance 35n — `ON_CMP`→`APP_ON` a `0x920168` (registrada por `ObjHandover_Create`, no llamado en el arnés); shim `UPMON`. [G22 §5.18n](../docs/gui/g22-arnes-ui-qemu.md).
- 10-11-2026: G22-B avance 35o — el arnés no ejecuta el arranque de módulos/objetos de `libObj` (`Mi/Ma/Tc/Ts/Md/Ms`, `Os/Or`) que en la cámara precede/sigue a `APP_ON`. [G22 §5.18o](../docs/gui/g22-arnes-ui-qemu.md).
- 10-11-2026: G22-B avance 35p — `Mi/Ma/Ts/Md/Ms/Mr` = ciclo de vida de modelos de `ModelManager` (logger `libObj+0x7efef0`); falta el evento de arranque en bloque. [G22 §5.18p](../docs/gui/g22-arnes-ui-qemu.md).
- 11-11-2026: G22-B avance 38 — acuse *dataflow* de ADF para `ObjMic` (`libBizFw2`: `AdfCh`, `URendezvous`, `osal_msg_size`); `Mi 0ED` cierra y el arnés recorre `Tc`/`Ts`/`Mr` completos. [G22 §5.18v](../docs/gui/g22-arnes-ui-qemu.md).
- 11-11-2026: G22-B avance 39 — `jackStatus` emulado: estado inicial del jack USB en la lista de `InfraInput` (`KEYINIT=7000001:1:177`); `execCheck retVal 0` sin parches. [G22 §5.18w](../docs/gui/g22-arnes-ui-qemu.md).
- 11-11-2026: G22-B avance 40 — la UI presenta fotogramas; listas de GPU tipo PICA de DMP con mapa distinto del de la 3DS; F3 sigue en la GPU. [G22 §5.18x](../docs/gui/g22-arnes-ui-qemu.md).
- 11-11-2026: G22-B avance 41 — menú abierto (`view/GLOBAL_MENU`) y trabajos de GPU decodificados (tipos 2/3/6/7, lista de dibujo de un cuadrilátero texturizado); `TRACEREP`, `gpu_jobs.py`. [G22 §5.18y](../docs/gui/g22-arnes-ui-qemu.md).
- 11-11-2026: G22-B avance 42 — F3 hecha: cola de la GPU corregida (sin reencolar el trabajo 0), relleno y transferencias PICA en el shim, `gpu_raster.py` dibuja el menú principal; iconos pendientes por `/dev/ldec` (G22-C). [G22 §5.18z](../docs/gui/g22-arnes-ui-qemu.md).
- 11-11-2026: G22-C cerrado — `/dev/ldec` es LZPT (como el TPZL); emulado en el shim, el menú principal sale completo (fotos, iconos, texto). [G22 §5.18z](../docs/gui/g22-arnes-ui-qemu.md).
- 12-11-2026: G22-B avance 43 — F4 hecha: teclas inyectadas por la cola del driver abren el submenú «Ajustes personalizados» y se rasteriza; cerrojos de la GPU reales en el shim. [G22 §5.18z′](../docs/gui/g22-arnes-ui-qemu.md).
- 11-11-2026: CFW 3.69–3.73 instalados; parche PP en la imagen (G31); menú PP plano y repintado instantáneo. Actualizados PENDIENTES (G15–G20 revisados, G24-A, G30-C), G29 §6 y CURRENT. [PENDIENTES](../docs/PENDIENTES.md).
- 11-11-2026: G32 auditoría del menú Picture Profile del CFW 3.73: cadena menú→libObj→0x4066→cfg sana (31 casos), pero 15 ajustes (Black Level, Black Gamma, Knee, Detail) sin consumidor en el núcleo, Gamma Movie/Still sin efecto por construcción y S-Log3 con gamma 0x17 sin casos por gamma. [G32](../docs/gui/g32-auditoria-picture-profile-3-73.md), PENDIENTES G32-A…D.
- 11-11-2026: G33 Black Level, Black Gamma, Knee, Detail Level/V-H/Limit/Crispening y Gamma Still aplicados en el núcleo (gancho de curva + ganchos APC, `pp_tone.c`), CFW 3.74 construido offline, sin instalar. [G33](../docs/gui/g33-pp-black-knee-detail-still.md), PENDIENTES G32-A/B, G33-A/B.
- 11-11-2026: E26-R85 auditoría con las fotos DSC03749–03779 (Silent / EFCS on / EFCS off): EFCS on aún con la tabla de prueba (exceso +0,8…+1,0 ms, pérdida real 1,0–1,16 ms) → tabla calibrada R85 y `--tabla` en el escritor NVRAM; Silent del CFW sin la calibración R56 (+3,5…+5,5 EV); `camera_silent.py` pasa a 16,73 µs/97 filas. [R85](../docs/capture/e26-r85-calibracion-fotos-3749-3779.md)
- 11-11-2026: R85 §7, segunda tanda DSC03786–03806: tabla EFCS final R85b; a 1/60–1/125 `c` no actúa; EFCS uniforme solo hasta 1/500; electrónico sigue sin calibrar sin el parche RAM.
- 11-11-2026: E26-R86 CFW 3.76 (3.75 + Silent calibrado en la imagen BIONZ) y tabla EFCS R86 de la segunda tanda; construido, emulado y auditado, sin instalar. [R86](../docs/capture/e26-r86-cfw-376-tres-modos-nivelados.md)
- 11-11-2026: CFW 3.76 instalado (arranca) y tabla EFCS R86 escrita en NVRAM; faltan fotos de comprobación. [R86 §6](../docs/capture/e26-r86-cfw-376-tres-modos-nivelados.md)
- 11-11-2026: E26-R87 disparo remoto de los tres modos; Silent del 3.76 corregido y recalibrado (CFW 3.77, sin instalar); tabla EFCS R87. [R87](../docs/capture/e26-r87-disparo-remoto-y-recalibracion.md)
- 11-11-2026: G36 auditoría del selector PP del 3.77 (no pasa de PP6): la ruta de `libObj`/NVRAM/`CamMsgConv` acepta PP7–PP10; la causa es el tope de 7 opciones por lista de la clase Normal, que afecta a 25 de 34 filas. [G36](../docs/gui/g36-selector-pp-tope-7-opciones.md)
- 11-11-2026: G36 §5 CFW 3.78: filas del menú PP partidas en grupos de ≤ 7 opciones (76 filas, 13 páginas, PID_MAX 0x140); 106 pruebas, auditoría como el 3.76; sin instalar. [G36](../docs/gui/g36-selector-pp-tope-7-opciones.md)
- 11-11-2026: CFW 3.78 instalado; arranca y reporta 3.78; falta la prueba funcional del menú PP. [G36 §6](../docs/gui/g36-selector-pp-tope-7-opciones.md)
- 11-11-2026: el 3.78 se cuelga al entrar en Picture Profile (hipótesis 13 páginas); CFW 3.79 con 35 filas en 6 páginas (numéricos a 7 valores, sin Copy/Reset) construido y auditado, sin instalar. [G36 §7–§8](../docs/gui/g36-selector-pp-tope-7-opciones.md)
- 12-11-2026: G22 F5: el arnés arranca con el `nflasha15` del CFW (`pkg_usr.py`, `OVERLAY2`); 3.79 abre la carpeta Picture Profile; el 3.78 reproduce su cuelgue (`SIGSEGV` `libObj+0x5b6242`). [G22 §5.18z″](../docs/gui/g22-arnes-ui-qemu.md)
- 12-11-2026: G22-D ventana en vivo (`live.py`): GPU en el invitado, virtio-serial, teclado, estado de VM restaurable; ~1 s por tecla. [G22 §5.18z‴](../docs/gui/g22-arnes-ui-qemu.md)
- 12-11-2026: G22-D rendimiento: esperas emuladas que giraban corregidas en el shim; CPU en reposo 598 % → ~75 %, 0,3–0,4 s por tecla. [G22 §5.18z⁗](../docs/gui/g22-arnes-ui-qemu.md)
- 12-11-2026: G22-D: las teclas de 12,5 s eran un reenvío del SSE a los 15 s más una carrera copia/dibujo en la GPU emulada (`gpu_sync`); ninguna tecla > 1,1 s; diagnóstico `WAITLOG`. [G22 §5.18z⁗](../docs/gui/g22-arnes-ui-qemu.md)
- 12-11-2026: G22-D persistencia: estado de RAM restaurado siempre (0,8 s), guardado al salir y atómico, invalidado por huella; hora del anfitrión servida a `osal_get_date` (formato corregido); escrituras `Backup_write` guardadas en `nvram.json`. Límites: la página Fecha/Hora muestra ceros y los cambios de ajustes del menú no se aplican (ruta no emulada). [G22 §5.18z⁵](../docs/gui/g22-arnes-ui-qemu.md)
- 12-11-2026: G22-D cursor: `gpu_draw` descartaba listas de más de 64 vértices (marco naranja y separadores); tope 4095. Cambios de ajustes sin resolver (falta el eslabón diálogo → modelo; no se simula sin verificar). Trabajo pausado por el usuario; resto en PENDIENTES G22-E. [G22 §5.18z⁶](../docs/gui/g22-arnes-ui-qemu.md)
- 12-11-2026: G22-E T3: configurador previo al arranque (`lanzador.py`, puerto 8700: firmware Sony/CFW/`.dat` importado sin instalar, mapa de teclas editable) y acceso directo `A6000-Emulador.desktop`. [Uso](../docs/gui/g22-emulador-uso.md)
- 12-11-2026: G22-E T4: fuente de sensor en caliente (imagen, vídeo en bucle, cámara web), SD emulada de 4 GB con estructura DCF verificada en av-cam (`DCIM/100MSDCF`, `PRIVATE/M4ROOT/CLIP`), disparo a JPEG y grabación a MP4 lanzados por el anfitrión (sin procesar por av-cam). [Uso](../docs/gui/g22-emulador-uso.md)
- 12-11-2026: G22-E T5: red opcional por slirp con la interfaz `ath0` y la MAC de la cámara, telnet con el busybox 1.13.4 de la cámara (127.0.0.1:2323). Wi-Fi de la UI no se activa (módulos de Sony, `/dev/uipc` entre procesos); adb no existe en el firmware. [Uso](../docs/gui/g22-emulador-uso.md)
- 12-11-2026: G22-D MENU abre y cierra siempre con la ruta real `@V00E` (`DefRootView::ActionOpenSettingMenu`); cambios de ajustes: la UI pide `requestModelExecute("model/STILL_REC", 0x54)` y devuelve 0 porque `ModelStillRec` (`@M00F`) no existe en el arnés; nada simulado sin verificar. [G22 §5.18z⁷](../docs/gui/g22-arnes-ui-qemu.md)
- 12-11-2026: G23 ISP emulado (primer pase): 87 curvas de 2048 pt extraídas de `av-cam` (A6000/A7S/A6300), 15 matrices de Backup `0x30001`, 341 ids de Backup de PP1–PP10 (constructor de libObj en Unicorn); modelo CPU = shader WebGL2; S-Log3 = gamma `0x1f` de la A6300 (RMSE 0,001); RAW↔vista previa BIONZ ΔE76 5,6–7,1 (falta DRO y matriz del estilo). [G23](../docs/gui/g23-isp-bionz-emulado.md)
- 12-11-2026: G23 fase 2: SR2Private de los ARW descifrado (negro 512, WB, matriz `0x7800` = Backup `0x30001` índice 0 byte a byte, curva `0x7802`); vista previa con corrección de lente; ΔE76 medio 32 ARW 6,4 → 5,4 (DRO Auto como ganancia MEDIDA), < 3 no alcanzado (saturados +25 % croma); S-Log2 = curva `0x1c` e ITU709(800%) = `0x1d` (cierra G25 §1); shader 23–64 fps. [G23](../docs/gui/g23-isp-bionz-emulado.md)
- 12-11-2026: G22-E T2b-resto: `POSTROOTEV=11004002:e3` crea `ModelStillRec`; EFCS emite la orden `0x75fa` (`IssueCommandAsync` desde `libObj+0x689745`) sin respuesta de `ObjCamera` ni escritura de Backup; «Señales audio» cambia y persiste (`0x1070026` 01→02, NO_VERIFICADO en cámara) (§5.18z⁸).
- 12-11-2026: G22-E cuelgue de redibujado: `ObjRenderer ChangePosition` bloqueado en `MsgRcv` de `0x59000e` sin respuesta (acuse dataflow probado y revertido); `0x90013e` = bloqueo de fecha, no aviso de cambio; Fecha/Hora y T4b siguen abiertos (§5.18z⁸).
- 12-11-2026: G22-A: en el 3.79 Silent ya es independiente de EFCS (pid `0x12` → `+0x238`), verificado por bytes. CFW 3.80 (sin instalar, `.dat` `7a0e8aae…c429`, auditoría 29/29): el copiador hace `cap+0x41c` = EFCS | Silent, así que Silent manda como en el A6300. El primer 3.80 (`4e37a846…`) no llevaba el cambio. El control BIONZ de la auditoría acepta exactamente PP + Silent calibrado. Protocolo de 4 combinaciones en el informe. [g22a](../docs/gui/g22a-tres-estados-obturador.md)
- 12-11-2026: CFW 3.81 (sin instalar, `.dat` `26854785…caf1`, auditoría 29/29): integración de G22-A (Silent manda sobre EFCS), G32-C S-Log3, G32-D B&W en el núcleo (sin `patch_bw` en `libObj`), G33-B Hi-Light y G35-A PP10 (`pvt_SetParamParamPictureProfile` ≤ 10). Pasan las diez suites de PP y las de G22 (88/88). Lista de comprobación en cámara en [g22a §9](../docs/gui/g22a-tres-estados-obturador.md).
- 12-11-2026: G22-E cuelgue de redibujado resuelto (respuesta VDF tipo 2 a `0x59000e` + `stat_msgq` con pendientes, `libBizFw` `freeOsalId`); Fecha/Hora sigue en ceros (la página no usa `0x900141`) (§5.18z⁹).
- 13-11-2026: G22-E EFCS (estático, [g22-respuesta-efcs-objcamera](../docs/gui/g22-respuesta-efcs-objcamera.md)): `0x9776`=`0x2b5`/`0x2b4`; `ObjCamera` `0x95a308` responde sin LIRO con CMP `0x75fb` {`0x9777`,`0x9502`} y EVT `0x85a6` {`0x9777`,`0x9778`}; Backup EFCS = `0x107086e` (1 B, 1/2), `0x1070361` descartado; en el arnés la secuencia no se ejecuta (despacho de `ObjCamera`, NO_VERIFICADO).
- 13-11-2026: G22-E EFCS en el arnés: trampas QEMU: la orden `0x75fa` no llega al despachador de `ObjCamera` (`0xad76f2`/`0x95a308` sin ejecutar); emulación en `sonyshim.c` (ranuras SET/ACT del modelo y Backup `0x107086e`, carga al arrancar desde `0x681eb2`); la fila cambia y persiste en frío. Zoom pendiente ([g22-respuesta-efcs-objcamera §8](../docs/gui/g22-respuesta-efcs-objcamera.md)).
- 13-11-2026: G22-E EFCS §9: `CAMUSER_OBJCAME` bloqueado en el arranque por la petición dataflow a `0x50004` sin respuesta (con `ACKQ0` se despierta, pero el receptor `0xae892c` no recibe `0x75fa`); `WAITINF=1` en el shim; zoom identificado estáticamente (`0x7612`/`0x7614`, `0x85b1`/`0x85b2`), sin Backup.
- 13-11-2026: G22-E av-cam paso 1 cerrado: `liro_vm.py` llega a reposo sin caídas (mbf, pilas por tarea, respuesta DMM +8/+0xc/+6, sleep 0x910041, FIFO 0xf200X018); CamMgr `0x30001` espera mensajes. Abierto: DMM asíncrono (`rcv Invalid Src`) y paso 2 (conexión con `im.elf`). [PENDIENTES](../docs/PENDIENTES.md)
- 13-11-2026: G22-E av-cam paso 2: puente `im.elf` ↔ LIRO VM (`puente.py`, `AVQ=` en el shim): ObjCamera/CAMLIRO recibe respuestas reales de av-cam (0x4049) y las peticiones dataflow a 0x5700f9/0x5a0048/0x56000f las contesta av-cam; sin EE_START no hay iconos nuevos. [g22-avcam-puente](../docs/gui/g22-avcam-puente.md)
- 13-11-2026: G22-E EE_START investigado: ExeEeStart/SetInit (0x68b4bc) los lanza el motor de estados de ModelStillRec; forzado con `F` en el shim ejecuta SetInit (Backup read_multi implementado) y cae por falta de la propiedad 0x14d de ObjCamera. [§5](../docs/gui/g22-avcam-puente.md)
- 14-11-2026: G22-E EE_START: causa medida (§5.6 de g22-avcam-puente): `ViewStlrec` aplaza `setInitForRec` mientras `ModelMedia` (`@M00A`, clave 0x103) vale 0; con el consultor forzado (`PATCHFN=viewUnified2.so:11c978=1`) sale `EEStart` y CamMgr 0x30001 recibe la secuencia con respuestas de av-cam. Falta emular la detección de tarjeta.
- 14-11-2026: G22-E ModelMedia/tarjeta: cadena de detección medida y 4 arreglos del shim (cabecera osal_msg_size en valloc, snd_msg a colas dinámicas, stat_msgq receptor, read_multi devuelve recuento); `ThreadRM` registra `KEY_MEDIA_MS` pero no hay soportes en `InfraMediaConfig` ni evento; sin cerrar (§5.7 de g22-avcam-puente).
- 14-11-2026: G22-E ModelMedia tarea 2: causa del deviceID=0 (read_multi con tabla de punteros), ModelMedia/ObjMedia arrancan con BKMULTIPTR=1 pero ObjCntMgr cae y el arnés se congela; FRONTRM aun sin cerrar (§5.8 de g22-avcam-puente).
- 14-11-2026: G22-E ModelMedia tarea 3: congelamiento de FRONTRM = atoi del shim; Front a tiempo (FRONTRM=3) y MCMND→SD ya funcionan pero ObjMedia arranca en rechazo (§5.9 de g22-avcam-puente); EEStart sin PATCHFN aun no sale.
- 14-11-2026: G22-E ModelMedia tarea 4: MCMND corregido, bucle 0x7a0020 filtrado a 0x0c000003 y atajo INSHORT=1: ActionMediaDetectIns y montaje iniciado; ObjCntMgr cae después (libObj+0x8456b4 / 0x816860); EEStart sin PATCHFN aun no sale (§5.10).
- 14-11-2026: G22-E ModelMedia tarea 5: ActionMediaMount con atajos (SKIPFN getter 0x81685a, aviso de temperatura); montaje FS falla 0x80000050 (/dev/mmca sin FS); EEStart sin PATCHFN aun no sale (§5.11).
- 14-11-2026: G22-E tarea 6: SD FAT32 legible (sd_image.py, SDIMG, ioctl 0x10f/0x110 de /dev/mmca): Fsys mount OK y ActionMediaMount; NULLMWF/SKIPFN como atajos; freeze tras MSGID_OPEN; EEStart sin PATCHFN aun no sale (§5.12).
- 14-11-2026: G22-E tarea 7: el congelamiento tras MSGID_OPEN es un interbloqueo (8 vCPU en WFI, sin pantalla), no un bucle; CPUWATCH en el shim; EEStart sin PATCHFN aun no sale (§5.13).
- 14-11-2026: G22-E tarea 8: el freeze era im.elf muriendo (EXIT=139): SA_RESETHAND + MonCtrl NULL; corregido, EEStart sin PATCHFN y 11 envios a CamMgr 0x30001; nuevo SEGV a 0,4 s en libObj+0x84b042 (tabla this+0x117c) (§5.14).
- 14-11-2026: G22-E tarea 9: arranque estable con EEStart sin PATCHFN, pantalla de grabacion, menu y Fn; SD FAT32 + atajos (TABLE0, SKIPFN 0x829xxx) por defecto en live.py (--sin-sd); respuesta 0x4015e en el monton (§5.15).
- 14-11-2026: G22-E tarea 10: sin avisos 0x9967/EXPOSURE_BIAS/DMM en el arranque por defecto; pantalla de grabacion solo con iconos minimos (av-cam no envia AE ni responde ajustes); ioctl 5 con capacidad SDHC pero INH_IMPOSSIBLE_TYPE_FS_EXFAT persiste; lista de lo que falta para un disparo (§5.16).
- 14-11-2026: G22-E tarea 11: codec de mensajes CamMgr/av-cam (mensajes.py + test) y clasificacion de ordenes; AE de av-cam sin implementar (falta RE del receptor de 0x20002 en libObj; tabla de manejadores 0x438052d8 no coincide) (§5.17).
- 14-11-2026: G22-E tarea 12: RE del receptor 0x20002 de ObjCamera (ids 0x2014/0x2023… con carga y PARAMID), atajo ae.py (escena constante, --sin-ae) cuyos mensajes ObjCamera convierte (trazas), pantalla aun minima: falta la vista fotografica y medir ISO/EV (§5.18).
- 14-11-2026: G22-E tarea 13: la vista de grabacion ya es ViewStlrec; forzar el dial/modo no cambia la pantalla; manejadores 0x66e130/0x671474 son de datos de toma (0x850b), no AE en vivo; falta localizar el modelo que lee la vista para velocidad/f/ISO/EV (§5.19).
- 14-11-2026: G22-E tarea 14: AE corregido (SHUT_SPEED_DEGREE>=1; antes ObjCamera descartaba el evento); DISP cicla 4 pantallas; dial inicial por KEYINIT sin efecto; los getters de exposicion de la vista nunca se llaman: falta quien instancia/notifica los widgets (§5.20).
- 14-11-2026: G22-E tarea 15: modo de exposicion no viene de av-cam (decide el modelo desde el dial); el 0x7fffffff del dial es estado desconocido de InfraInput; /modo+MENU no reevaluan la vista; siguiente: inyectar estado de dial con evento 0x15070050 (§5.21).
- 14-11-2026: G22-E tarea 16: el KEYINIT del dial llega antes del callback de InputService (112040 solo corre con /modo); retraso en el shim congela el arranque (revertido); mapeo P/A/S/M y widgets de exposicion sin resolver (§5.22).
- 14-11-2026: G22-E tarea 17: estado inicial del dial enviado al toActive (KEYINITON vacio) cambia la vista (2 = iAUTO+ rica; EV +0,3 -> ±0,0); congelamiento de §5.22 era por sustituir el KEYINIT del jack; P inicial y getters de exposicion sin resolver (§5.23).
- 14-11-2026: G22-E tarea 18: dial 0-15 al arrancar (solo 2 = iAUTO+ rica; ninguno P); giro automatico a P no fiable; wrapperShutterSpeed.so/wrapperAperture.so/wrapperIso.so son bibliotecas propias aun sin trazar (§5.24).
- 14-11-2026: G22-E tarea 19: 0x7025 = KEY_POS_MODE_DIAL verificado; wrapper*.so no se cargan (corrige §5.24, sin armado diferido); vista rica de iAUTO+ no reproducible en v1; sin cambios de codigo (§5.25).
- 14-11-2026: G22-E tarea 20: la vista rica exige DISPx3 antes de Fn (escaneos previos solo con Fn invalidos); estados 8/9 dan diseno de disparo con ISO AUTO (PASM probable); KEYINITAFTER en el shim; inhibicion del dial documentada (§5.26).
- 14-11-2026: G22-E tarea 21: la vista pide el info 0x35 del modelo 0xb solo 2 veces; 0x4d1984 guarda el AE cada segundo sin notificar a las vistas; 0x53 lo piden los modelos 0x5a/0xa (§5.27).
- 14-11-2026: G22-E tarea 22: estado 8 con DISPx8: 4 disenos que pintan EV (+0,5 por modo), ISO AUTO, 24M FINE 3:2, AWB A2 G1 pero no velocidad/f/icono de modo; falta traza de retorno de getModelInfo y emisor de info cambiado (§5.28).
- 14-11-2026: G22-E tarea 23: causa del modo ausente: ModeToSetInitParam no se ejecuta (modo 0x7fffffff al primer getRecViewFromDial, 0,28 s tras KEYINIT) -> SetInit sin modo -> nunca SET_EXPOSURE_MODE_CMD; LIVE_MODO_TRAS opt-in (§5.29).
- 14-11-2026: G22-E tarea 24: SendEventInitData solo redistribuye estado guardado (sin peticion al driver); ModeToSetInitParam no corre ni con KEYINIT temprano: corrige 5.29; sin cambios de codigo (§5.30).
- 14-11-2026: G22-E tarea 25: CORRIGE 5.29/5.30: la causa era openView("view/STLREC", 0); OPENVIEWARG = modo (3 = P): icono P desde el arranque, getIso corre; velocidad/f pendientes (§5.31).
- 14-11-2026: G22-E tarea 26: EXFAT se decide en libObj+0x942156 por u16(buf+0x28)=3 (!=4) del struct de soporte (buf+2=0x8400); SKIPFN de SetInhStatus no cambia el contador «----» (§5.32).
- 14-11-2026: G22-E tarea 27: el contador «----» nace en ObjCntMgr: GetStillRecInfo (libObj+0x822cf4) devuelve 0 porque this+0x122c (StillSizeInfoValid)=0, que solo pone MSGID_STILL_SIZE_INFO (0x1013) de ObjStillRecorder; prvSetImageSize (+0x6392b0) nunca corre; EXFAT descartado; A/S/M no cambian la OSD; ISO cambia en la Fn sin orden a CamMgr 0x30001 (§5.33). Sin cambios de codigo.
- 14-11-2026: G22-E tarea 28: CORRIGE 5.33: SetRecordingMode del grabador corre; SetStillSizeInfo (libObj+0x911a54) se corta en MprAcsr::SetDcfCompositeConfig (+0x900034) y no emite STILL_SIZE_INFO; saltarlo da SIGSEGV por componentes nulos de ObjCntMgr; ISO sin orden a av-cam (0x4003 solo por /modo) (§5.34). Sin cambios de codigo.
- 14-11-2026: G22-E tarea 29: onStarting de ObjCntMgr abortaba en SendDbCommand (cola 0x37807c de InfraDatabase sin receptor; Ii 0c7 libmprctrl no cierra); con 826ed0=0 se crean 0x4b8/0x4e8/tabla 0x117c por su ruta real y se retiran TABLE0 y 11 SKIPFN, estable >3 min; contador sigue en ---- (MPR no listo) (§5.35).
- 14-11-2026: G22-E tarea 30: Ii 0c7 libmprctrl no cerraba porque el hilo de ordenes del MPR no se creaba (prioridad RT 117-123 > 99); RTCLAMP=1 (opt-in) cierra Ii 0c7 y arranca InfraDatabase, pero llega 20-45 s tras onStarting (826ed0=0 sigue) y destapa SIGSEGV de UpmWrapper (libmprctrl+0x1fcaf); THREADLOG nuevo (§5.36).
- 14-11-2026: G22-E tarea 31: prioridades RT con mapeo monotono por defecto (RTMAP; la camara usa CONFIG_MAX_USER_RT_PRIO=160, libosal_utm no traduce), UpmWrapper corregido (contexto de osal_reg_msg_queue_cb = t[2], no t[0]; REGARG0=1 revierte), atajo 826ed0=0 retirado y sustituido por SYNCWAIT=37807c:300 (InfraDatabase real responde), Ii 0c7 tarda 16 s sin WLALL (60 s era artefacto del reenvio); arranque estable >284 s tras EEStart; SetStillSizeInfo pasa SetDcfCompositeConfig y this+0x122c=1, GetStillRecInfo llega a +0x83b7e8, contador sigue en ---- (§5.37).
- 14-11-2026: G22-E tarea 32: el contador falla en MprIf::GetStillContentsRemain: la orden 0x2300001c del hilo HddDcfMMgr (libmpr+0x620028) rechaza el estado del MMgr (0x64c298: [this+0x140]=8, exige 4=REC) con ErrCd 0xa/0x31000007 porque MprIf::EnterRec no se llama (grabador libObj+0x8fde20 no corre); Fsys_GetFreeSpace/RemainGet nunca se llaman; test test_vdf_59000e arreglado (era del test, stat_msgq palabra 1 = receptor); sin cambios de shim (§5.38).
- 14-11-2026: G22-E tarea 33: causa raiz del estado 8 del MMgr medida y corregida: ioctl 0x104 de /dev/mmca daba a[0x24/4]=0 (es el ultimo LBA) -> PDM de libInfraFsys con particion de 1 sector -> pdm_part_logical_read 0x12 en la FAT -> Fsys_Mount desmonta (PFFAT_CountFreeClusters -1) -> Fsys_GetVolumeLabel FSYS_E_CORRUPTFAT 0x80000086 -> DiscMount 0x0e520001 -> estado 8; con sd_partinfo_fill (test nuevo) DiscMount llega a estado 4 y GetStillContentsRemain no falla; this+0x2c8 = tipo de FS (FAT32=3 real), INH_EXFAT no causa el ERROR; OSD ahora «--E-» + icono ERROR (contador numerico NO conseguido; candidatos orden MPR 0x40 0x31000002, FlashLoadMp4 0x31000006); estable 1690 s (§5.39).
- 14-11-2026: G22-E tarea 34 (§5.40): rutas de gestion que nombra libmpr (M4ROOT/{CLIP,SUB,THMBNL,GENERAL}, MEDIAPRO.XML, STATUS.BIN, AVIN0001.*), FlashLoadMp4 falla en la carga del MediaProfile (libmpr+0x67ca6c); el Formatear de la UI no termina en el arnes (FormatCmd del MPR sin respuesta, RAM sin cambios); clase SDHC 0x8401 ya correcta por codigo (shim identico byte a byte, sd_cardinfo_fill/sd_media_class/sd_fsys_class con test); sd_image completa=True opt-in; orden D del shim + /sd-volcado (verificada en c40w3: con estructura completa sigue el ERROR y la camara no escribe ficheros al montar); arranques en frio colgados del lado del anfitrion (3 de ~25). Contador numerico NO conseguido.
- 15-11-2026: G22-E tarea 35 (§5.41): el arranque en frio intermitente no viene de a16ca930 (cacc7e0f falla igual); dos fallos medidos: (1) cuelgue 4478 B = interbloqueo del cargador (dlsym perezoso de los envoltorios del shim con el hilo principal en dlopen), corregido con nextsym (tabla rellenada en shim_init); (2) SEGV silencioso de im.elf a 30-60 s (EXIT=139, 9485 B) no localizado (no es ASLR, MTTCG, pilas ni contencion), mitigado con supervisor/reintento en live.py (LIVE_REINTENTOS=6; 5 de 6 arranques con 4 intentos, tests test_live_reintento y test_shim_logic). FlashLoadMp4 (libmpr+0x67ca6c) no abre ningun fichero: Fsys_Open nunca se llama, los 13 Fsys_Stat (AVCHD, DCIM, M4ROOT, 100MSDCF) devuelven 0, solo FindFirst/GetFreeSpace; hipotesis MEDIAPRO.XML/STATUS.BIN refutada. Tarea 3 (Formatear) no abordada.
- 15-11-2026: G22-E tarea 36 (§5.42): SEGV del arranque en frio CERRADO: recursion sin fin del envio sincrono a la cola 0x924126 (callback libObj+0x7ddd88 reenvia a su propia cola; el shim lo entrega en el hilo emisor, 240 B por nivel hasta agotar la pila de THREAD_INFRA1/2), guarda sync_nest en shimlogic.h/sonyshim.c (SYNCREENTRY=1 la quita), 6/6 arranques sin reintento (c42a17-c42b19); fake_open sin buffer de 64 KiB en pila; im.sh imexit_diag + SIGLOG/STKSCAN/STKRSS; 0x31000006 de FlashLoadMp4: la tabla de respaldo del MPR (libmpr+0xa3699c) no tiene entradas registradas y la lectura BKUP RcsTbl (0x22,8) falla antes de ReadFirstPackData; falta hallar quien la rellena.
- 15-11-2026: G22-E tarea 37 (§5.43): origen de la tabla RcsTbl de libmpr (+0xa3699c) MEDIDO: la crea FlashLib::Init -> +0x2b4820 leyendo la particion flash /dev/nflasha4 (DFB: CheckExistSector/OpenSector32/ReadFirstPackData), no un Backup_read; el arnes la dejaba como /dev/null (tamano 0). Opt-in LIVE_NFLASH4=nand-20261020/dev_nflasha4.bin (shim: /dev/nflasha4 fichero real, ioctl 0x6e07 de 16 B, /sys/.../nflasha0p4/start=100864; la estructura de 0x20 B daba SIGFPE). Con la imagen BKUP (0x22,8) ya se lee y ReadFirstPackData se ejecuta; falta un sector 0xb2 valido ((0x23,3), borrado en el volcado): FlashLoadMp4 sigue 0x31000006 y la OSD en P sigue --E- + ERROR (contador NO conseguido); efectos laterales 0x323->0x31000003 y 0x30a->0x31000007. Perfiles c43a-c43g.

- 15-11-2026 · G22-E (§5.44 de docs/gui/g22-avcam-puente.md, tarea 38): origen del icono ERROR y del --E- medido por descarte y cadena. NO es FlashLoadMp4 (mp4Ifo_General::FlashLoadForMsv solo devuelve el error del BkRead; la camara real reconstruye el MP4 desde la SD, sin CreateSector), NO es una caution (SetFactor: solo 0x9c ON por Backup 0x1070053=1 del bk.tbl real; con nvram.json 0x1070053=0 el factor desaparece y la OSD sigue igual; SetTrigger/EnableCaution nunca se llaman) y LIVE_NFLASH4 no es necesario (sigue opt-in). Cadena: ObjCntMgr (MSGID_STILL_REMAIN_EVT) llama a MprAcsr::GetStillContentsRemain (libObj+0x83a718, ok, una sola vez) y luego a SetTargetStillSize (+0x83a918 -> libmpr+0x71f154/+0x451138) que no vuelve: no hay 833ed0 posterior ni evento 0x1021, ModelRecRemainInfo (ActionSetStillRemain +0x622a00; params 0x1001 resultado, 0x1010 recuento) no ejecuta ninguna accion (621ef8: 0 aciertos en 534 s) y la OSD queda en "recuento nunca entregado". Sin cambios de codigo. Pendiente: donde espera SetTargetStillSize (virtual [vtbl+0xec], ER_CMD_CONFLICT?). Perfiles c44a-c44o; sin VMs vivas.
- 15-11-2026 · G22-E (§5.45 de docs/gui/g22-avcam-puente.md): refutado §5.44. MprIf::SetTargetStillSize (libmpr+0x71f154 -> thunk +0x451138 -> [vtbl+0xec] de AviMMgrIf, vptr 0x9067a8 -> 66a01c -> 60c0cc) no envia ninguna orden a cola: toma el cerrojo [inner+0x218] (64c564) y rellena tipo/margen; SI vuelve (833ed0 tras cada llamada con TRACEREP=1, c45t2-c45t5; MUTEXWATCH sin esperas de cerrojo). El evento 0x1021 sale: EventSender (libMWF) -> osal_snd_sync_msg qid 0x97e024 ret 0 (cola local, bit 0x8000, sin ioctl del shim; sync_nest no interviene) -> EventReceiver::CallBack -> ObjMsgList::Enqueue ret 0 (SYNCTRACE=1, c45t16-c45t21). ModelRecRemainInfo se crea pero 622a00/621ef8 0 aciertos y la OSD sigue en --E- + ERROR: falta el consumidor de la lista. Shim: SYNCTRACE opt-in (interposicion de MWF::EventSender/EventBase/EventWrapper/MessageSerializer/ObjMsgList), SYNCLOG por WAITLOG; sin cambio de comportamiento. Pendiente G22-E-1.
- 15-11-2026 · G38-D (docs/gui/g40-g38d-tope-de-velocidad-en-la-ui.md): PARCIAL. UI descartada con bytes (wrapperShutterSpeed solo pide pasos ±1 a @M00B 0x2c); el MIN 1/4000 del arnés lo fija ae.py:107; barrido av-cam (inmediatos Tv, diff A6000/A6300/A7S) sin constante de tope. Abiertos G38-E (localizar ModelCamera/AE) y G38-F (arnés modo S). Sin parche, sin captura.
- 15-11-2026 · G22-E (§5.46 de docs/gui/g22-avcam-puente.md): REFUTADA la hipotesis de la ObjMsgList de §5.45. El EventSender de ObjCntMgr es el del ObjectLifeCycle (receptor 0x97e024 sin lista; manejador libObj+0x445cb4 convierte ObjMsg cat 0x3700 en Event 0x3700+id y EventManager::push dest=2, medido con ganchos PLT SYNCTRACE en c46b-c46m). ModelRecRemainInfo filtra 0x37001030/32/33/34 (init +0x621c5c), no 0x37001021; ObjCntMgr nunca emite 0x1030/0x1032; 0x37001033/34 se empujan pero doAction (+0x6245bc, accion 12 = ActionSetStillRemain) solo corre 1 vez (accion 0). Contador NO conseguido; abiertos G22-E-1a/b. Ganchos opt-in nuevos en sonyshim.c y test_diagnostico_5_46_es_opt_in. TRACEFN sobre funciones calientes (+0x445cb4, +0x7ef960) rompe el arranque.
- 15-11-2026 · G22-E (§5.47 de docs/gui/g22-avcam-puente.md): CORRIGE §5.46. 0x37001033/34 SI llegan a ModelRecRemainInfo (modelo 0x7f; mapeador libObj+0x6233c0 ejecutado, c47d/c47e) y se descartan en los predicados +0x6219a4/+0x621934 porque [this+0xb18]/[this+0xb14] = 0 (medido). Esos flags los ponen las acciones 8 y 3, disparadas por eventos propios 0x1207f005/0x1207f003 (0x12000000+(id<<12)+tipo, via 0x11004003 'enviar a modelo'); en el arnes ningun 0x1207f00k llega (otros 14 modelos si). Emisor de 0x1030/0x1032 (G22-E-1a): ObjCntMgr libObj+0x824060/+0x8245fe (movweq, que §5.46 no vio), id = [[ObjCntMgr+0x4c]+0xf8]==1 ? 0x1032 : 0x1021; el campo lo pone REQ_RSRC_APP_GET_STILL_REMAIN (clave 0x10001005), pedida por MSGID_GET_STILL_REMAIN_CMD 0x3700/0x1031, que solo envia ModelRecRemainInfo (+0x623bc8, acciones 9/10). Sin cambios de codigo ni correccion de comportamiento (simular seria inventar). Abre G22-E-1c (emisor de 0x1207f003/5). Perfiles c47a..c47e; VMs cerradas con /salir.
- 18-11-2026 · G22 arnes video (docs/gui/g75-arnes-e2e-objetivos.md, T10/T12c/T15): E2E-10 CERRADO y E2E-12c CERRADO (T51, MEDIDO): la LIRO VM llega sola al estado 2 del secuenciador ([0x43ede338]=2, guion 0->2, posicion 42) y av-cam contesta 0x3003 seq 15; tests test_avcam_ee_start.py en verde. E2E-15 desbloqueada (PARCIAL): el flujo de video llega a REC, pero 0x3000/0x3024 y el clip en PRIVATE/M4ROOT/CLIP requieren el pipeline de codificacion (encoder/muxer/fs) no emulado en la VM y no se fabrican; bloqueo del secuenciador eliminado. Desbloquea VFR-F3, DVR-F3, TCUB-F3, G70-HD120 y Loop Recording. knowledge-maintenance ejecutado (grafo estable: 1461 entidades / 3562 relaciones).
- 18-11-2026 · G22-E CamMgr (0x30001) emulado: ObjCamera está retenida en modo LRM 0x60 y no recibe respuestas de av-cam, por lo que la pantalla de disparo (view/STLREC, 0x88) no puebla iconos (modo, batería, fotos restantes, exposición). Implementado en sonyshim.c (caso snd_msg, idx 4: lee msg_id en m[0], responde msg_id|0x8000 + resultado 0, entrega a la cola de respuesta en m[-4] vía mbx_post_raw) y en liro_vm.py (servicio_kernel: entrega via entrega(vm, rq, m)). El shim intercepta antes de avq_forward, por lo que los mensajes a 0x30001 no llegan al LIRO VM salvo que se fuerce AVQ. Niveles: shim = INFERENCIA (formato y cola de respuesta deducidos de la tabla de despacho 0x43ffe09c de av-cam.bin y camuser_send 0x4379eba0); MSGID_REQ_OPEN = 0x7504 = INFERENCIA (máquina de modos ExcMgr, §5.18z¹¹ de G22). Prueba en live.py pendiente (requiere QEMU). Commit 88ba41df.
- 18-11-2026 · G22-ARR (docs/gui/g22-emulador-uso.md §Arranque más rápido): el arranque en frío no estaba limitado por CPU (vCPU ociosos) sino por ~128 s de esperas fijas del shim (OPENVIEWAT/STARTGAP/OPENVIEWGAP). CALMA=4/CALMA0=10 las termina al callar el registro de etapas (el primer STARTEV conserva 15 s para no perder el 2.º 0x40ec); caché de colas de av-cam (una LIRO VM menos, 6 s → 0,13 s); GUARDA_MIN=190 porque un estado guardado antes no restaura (atajo, G22-ARR2). Primera pantalla 165–169 s → 111 s, restauración 19,3 s → 7,1 s, fotograma final idéntico (5d3713ae). Descartados midiendo: -smp/tb-size, initrd sin comprimir, reescritura Rust/Go/asm.
- 20-11-2026 OSD-ICONOS-1 cerrado: retirados CamMgr inventado (shim y liro_vm.py, que rompía arranque); iconos poblados por av-cam real vía AVQ (g22-arnes-ui-qemu §5.18z¹⁴).
- 20-11-2026 E2E-16 cerrado: asignador con free en liro_vm.py (osal_free_msg/liro_free/rel_mpf); sesión 30 min sin caída; Puente anota heap_mib cada 30 s (G75 T54).
- 20-11-2026 LIRO-VEL-1 cerrado: LIRO VM de 5,6x a ~1x tiempo real (ganchos MEM_READ por pagina mapeada + reg_read_batch); G75 T55.
- 20-11-2026 E2E-17 cerrado: orden EFCS nativa hasta av-cam (0x4099); atajo EFCS opt-in (EFCSEMU); G75 T56.
- 20-11-2026 G75 T57: tipo 0x4e = ajuste «AF c/obturador» (ActionSetS1AF), no S1; gancho DRP movido a 0x67c148 (pulsar S1) y sesgo 0x759e como ParamStd<signed char> (con int: PreTypeCheck ERROR); DRP-F1 PARCIAL.
- 20-11-2026 G75 T58: DRP llega a av-cam (0x4016 DRO, 0x4055 sesgo; tabla libObj→CamMgr decodificada); sesgo en pasos de 1/2 EV en arnés (DRP-F3); S2/RelLock sin avance.
- 20-11-2026 G75 T59: LRM arranque sí estaba (artefacto de grep sin -a); 2.ª S1 funciona (8/8); 0x755b/0x759f = CMP; paso de EV: sin cambio de cueva (DRP-F3 hecho, DRP-F4 abierto); S2 sin id de CamMgr (E2E-3 sigue en T13).
- 20-11-2026 G75 T60: DRP-F4 (paso de EV 1/2 por NVRAM 0x107076c, cueva -2/-4 con test); E2E-15 REC >=20 s virtuales sin respuesta a 0x3000/0x3024 (falta V/VD de modo video).
- 20-11-2026 G86 menú Fn «LUT»: franja Fn = raíz de 38 hijos + `tbh` valor→SRNum (viewUnified4 `0xdd078`); hijo 39 + valor `0x26` parcheados (fn_lut_menu.py, 5 tests); lista de asignación (CautionConfig ×12) y disparo en caliente pendientes (G12-A2, FN-LUT-2).
- 20-11-2026 G86-B menú Fn «LUT» cerrado offline: lista real del A6000 = `…CustomFunctionNType08` (26→27 ×12), valor guardado = `tabla[0xf]` (ids ranura 1 directos, 2…12 +1), LUT usa el id de ShootMode y valor `0x26`; encadenado en `build_cfw_objetivos` (vu4+listas+tabla); FN-LUT-2 (disparo en caliente) sin gancho seguro, documentado.
- 20-11-2026 G86 FN-LUT-2 cerrado offline: gancho `0x437a2502` (cueva `0x43BE4094`) en la máquina `[LUT] Write Cnt` `0x437a24fc`: al cambiar el Backup LUT pone `[cfg+0x94]=1`, `[obj+0x8a0]=1` y la misma pasada ejecuta Copy3DLUT; `tests/test_g86_lut_caliente.py` (25, Unicorn con la máquina real; transparente sin cambio). FN-LUT-6 (cámara) abierto.
- 20-11-2026 G88 LUT desde `.cube`: parser 17/32/33/64, conversión PC a las 3 tablas ISP con nombres de fichero (`sd_lut.py`, `build_fn_lut --cubes`), ΔE 32³ 0,41 / 17³ 0,66; lectura de SD en cámara descartada (solo IPC `0x439005b8` del revelado ARW) → LUT-SD-1; 11 tests.
- 20-11-2026 G75 T61 E2E-15: `/avmem` (+`Puente(escala)`/`AVCAM_ESCALA`), shim sin SIGSEGV en MOVIE en frío (`gpu_exec1`, tiles 8x8 + `mincore`); en vivo el secuenciador llega a [0x43ede338]=2 y al guion 2→8, parado en la barrera `0x817f` por el módulo 0 (`0x43e9bd58`=`0x102`, pide `0x107`, escrito por `0x437916dc`/`0x43796954`); LIRO VM sin tocar (dato de HW por identificar).
- 20-11-2026 G89 LUT-SD-1 cerrado offline: `.cube` leídos de la SD en la cámara (hilo C→Thumb de 3,6 KB en `viewUnified2.so` por `DT_INIT`, `Fsys_Open/Read` por `dlsym`, `X:/LUT/LUT1…6.cube`, muestreo Q16 a 5×9×9) → blob de 16 KB en el id de Backup `0x150005` → cueva de `av-cam` (`sd=True`, `Backup_read`) con respaldo al `.dat`; `build_fn_lut --sd`, `build_cfw_objetivos --sd-lut`; 17 tests (ARM = referencia bit a bit 17/32/33/64, av-cam real, DT_INIT); nombres = ranuras fijas «LUT 1…6». Cámara → LUT-SD-2.
- 21-11-2026 G75 T62 E2E-15: `0x43796954` no calcula 0x107; puerta `[0x43e9bab8]==[0x43e9bcc0]`=2 cerrada porque X=[0x43e991d0]=-1 (singleton de modo 0x43e4a5a4: +8=0, +0xc=2, +0x1c=0xffff0000); el commit (0x4359f7d8→0x435a0734) no corre y la cola 0x57006d de tsk0x2a no recibe nada; herramienta scripts/gui/avcam/replica.py; sin cambios en la VM.
- 21-11-2026 G75 T63 E2E-15: cola 0x57026d = comandos AVBB/sencore de tsk0x2a, en colas_avcam; el invitado no manda nada a 0x570254/5/6d; candidato AVBB_SCN_START_VIDEO (0x570255, 0x8010306) no emitido; sin corrección (contexto).
- 21-11-2026 G90 LUT: (A) interpolación no decidible offline (HW = 8 bancos por paridad, sin campo «Tetra», sin LUT no trivial jamás ejecutada) → `exp_interp.py` + LUT-INT-1/2, defecto `modelo="ambos"`; (B) `lut_opt.py` ajusta en ΔE2000 (GN + enteros, pesos neutros/piel/foto): ΔE medio 17³/32³ suave 0,36→0,28, película 0,77→0,61, teal&orange 0,41→0,24, agresiva 3,87→2,45; atribución: submuestreo domina, recorte ±64 solo en agresivas, cuantización despreciable; T+LUT película 0,28, agresiva 1,10; M no mejora; `lutsd.c` con corrección Δ²/12 (película 1,44→1,09), ARM = referencia; (C) geometría fija (5×9×9 = máximo de los bancos). Informe [g90](../docs/gui/g90-lut-interpolacion-optimizacion-geometria.md); 5 tests.
- 21-11-2026 G75 T64 E2E-15: `AVBB_SCN_START_VIDEO` y la tabla `{cola,código,nombre}` son de la ruta de servicio `testcmd` (`/usr/scenario/*.so`, `testcmd_run_scenario` en `libObj+0x461624`), no de la UI; `IMCMDLOG` en MOVIE/REC (`e2e69`): ninguna orden a `0x57xxxx`, descartes del shim solo a colas de kernel ajenas a av-cam (`colas_avcam`); sin corrección. Siguiente: quién crea `tsk0x2a`/llama a `Kick 0x4359f7b4` (G75 T64).
- 21-11-2026 G75 T65 E2E-15: el commit de modo es el «Master» de `[CLK_CTRL]` (`tsk0x4`, cola `0xc001bd`, etiqueta `0x80c001bd`, rol `[0x43e4a5a4]`=2, `targetVfc` = VFC absoluto 24 bits; X=(targetVfc−[0x43e991cc])&0xffffff); no es `tsk0x2a`/`0x57026d` (corrige T62/T63). Réplica diagnóstica `master_diag.py`: Master con VFC+4 → módulo 0 `0x107`, `[0x43ede338]`=8, av-cam contesta `0x3000`; `0x3024` sin respuesta; DMM órdenes 4/6 sin modelar. Master no implementado (emisor externo, datos fabricados).
- 21-11-2026 G75 T66 E2E-15/E2E-3: emisor real del Master no hallado (solo av-cam; Darwin en claro sin él); modelo opt-in `AVCAM_RELOJ=1` (`reloj.py`, andamio NO_VERIFICADO: Master cada N tramas con módulo 0 en 0x102) → réplica `[0x43ede338]`=8 y `0x3000` contestado; DMM 4/6/0xD/0x14/2/0xC corregidas (comp en +6, VERIFICADO en bytes), `DMM_UNIDAD` 2,5 MiB; siguiente bloqueo REC: `Sequence_Movie SPC_ERR:0x04 SpicaApiExpandParam` + `[RC] request = NULL`; S2 en vivo: modo 0x203 pero sin captura (RelLock). Sin cámara.
- 21-11-2026 G75 T67 E2E-15: `SpicaApiExpandParam`=4 = cola de 2 ranuras (`0x439533bc`) que solo vacía el ISR de fin de Spica (IRQ `0x51/0x52`, estado `base+0x10` bits `0x10/0x1000`); `spica.py` lo modela (latencia NO_VERIFICADO) y deja 0 errores Spica; `[RC] request = NULL` = anillo de 2 peticiones del driver RC (`+0x164` 4→6→0) que solo libera la IRQ del driver (`0x28…0x32`, cableado id→IRQ leído de los literales de los ISR); `rc.py` modela el fin del DMA y el driver 8 (RCH) cicla; queda el driver 9 (RCV) sin arrancar su DMA y `0x3024` sin respuesta. E2E-3 sin avance (lectura de RelMgr pendiente de sesión viva). Tests `tests/test_avcam_spica.py`.

- 21-11-2026 G75 T68 E2E-15: el driver RC vertical (id 9) usa petición «directa»: carga por DMAC PL080 (canal 8, cadena LLI a `0xf388xxxx`) en vez de arrancar los canales `0xf3881300/1380`; `montura.Dmac._cadena` (cadena LLI mem→mem) y `rc.fin_dmac` (IRQ del driver al acabar la cadena, NO_VERIFICADO) dejan `request = NULL` 68→3 en 20 s; `0x3024` sin respuesta porque solo tiene entrada en los pasos 0x52/0x53/0x54/0x5d de la tabla `0x43ffdd28` y el arnés está en el paso 8 (byte `0x43f9ade8`=1 por la 2.ª `0x3003`); E2E-3 no avanzado; tests `test_avcam_dmac.py`.
- 21-11-2026 G75 T69 E2E-15: secuenciador de pasos decodificado (tabla `0x43ffdd28`, manejador → lista de camino de `u16`, cursor `[0x43ede324+0xc]`, destino `0x43b00798`); `0x3024` solo en pasos 0x52–0x54/0x5d; transición sin resolver; E2E-3/G22-ARR2 sin empezar; sin código.

- 21-11-2026 G75 T70 E2E-3: `RelLock::IsAllowed` está en av-cam (`0x4381d088`, obj `0x43ea03e8`); con el Master la máscara llega a `0xfffffffd` (solo factor 1); S2 se rechaza antes por `[0x43f9444a]`=1 (`0x404b` de libObj sin `0x404a`); con `0x404a`+`0xd00d` inyectadas (diagnóstico) IsAllowed devuelve 1 y luego deniega por el factor 1; sin captura. Nuevo `rel_diag.py` y `/avinyecta`. Restaurar estado guardado no reproduce el arranque de av-cam (G22-ARR2). Siguiente: CamUser ReleaseLock en libObj y factor 1.

- 21-11-2026 G75 T71 E2E-3: `0x404b`/`0x404a` = `SetReleaseLock(bool)` de la UI (`0x684a34`, ObjMsg `0x7512`, params `0x9513/0x9514`); la UI sincroniza con `[this+0xa98]` (=1 solo en un hilo y con `Backup 0x107004b==1`); la `0x404a` de T70 tenía mal el cuerpo (`01 0f 01`); factor 1 = FIFO de 0x100 capturas en RAM compartida `0x82d90000` vacía (productor desconocido); `0xd00d` sin emisor en libObj/av-cam/ELF base; nada fabricado; herramienta `libobj_xref.py`; TRACEFN/IMCMDLOG sin líneas en `e2e73`.
- 21-11-2026 G75 T72 E2E-3: `Backup 0x107004b`=1 en los 27 volcados reales (bk.tbl correcto, solo lo lee `0x68d94c`); las trazas funcionaban (`grep -a`, T71 erraba); `[a98]=1` solo en el objeto `A`; `0x404b` sale al terminar `A` su `pvt_CheckDeviceReady` y nunca hay `684c1c(…,0)`: el 2.º objeto `B` no recibe EeStartCmp/topología de medio, de ahí que no haya `0x404a`; FIFO `0x82d90000` = tabla de CapIdTblMgr (shim da `0x8f000000` anónimo): no modelado. Sin cambios de código. Detalle: docs/gui/g75-arnes-e2e-objetivos.md T72.
- 21-11-2026 G75 T73 E2E-3: `A`=hilo model/STILL_REC (`[a98]=1`), `B`=model/STILL_REC_PANORAMA (`[a98]=0`, sin EeStart: panorama); la hipótesis de T72 «B manda la 0x404a» queda débil; sin emulación ni cambios de código. Siguiente: ver si el id de hilo depende del shim, trazar ExeTerminateSpinal/CaptureStartCmp y leer CapIdTableAcsr.
- 21-11-2026 G75 T74 E2E-3: id de hilo no depende del shim; av-cam sin otro limpiador de [0x43f9444a] y RelMgr+0xc7e=0; la liberación real probablemente es CamMgr `0x977c==0x2b9` → ObjMsg 0x7512 (0,0) → 0x404a (0x992a28), evento av-cam→libObj aún sin identificar. Sin código.
- 21-11-2026 G75 T75 E2E-3: `0x977c==0x2b9/0x2ba` es el parámetro de MSGID_CUSTOM_WB_STBY_CMD (ActionExeCustomWbStby), no un mensaje de av-cam: hipótesis de T74 refutada; en el arranque dos 7512 (1,1) del mismo objeto A (a98=(Backup 0x107004b==1)), una 0x404b, ninguna 0x404a; la liberación de factores exige 0x404a; candidato 0x65d3ac (7512 con ParamList 0x200/0x201 por 0x65e17c/0x65ed88) no se ejecuta en el arranque. Sin código. Siguiente: disparador de la vtable 0x65ee0a y SequenceSetReleaseLock.
- 21-11-2026 G75 T76 E2E-3: flag [0x43f9444a]: S1 (ev1) exige 1, S2 (ev2=0x4045) exige 0 -> debe haber 0x404a entre S1 y S2; av-cam notifica a libObj con 0x205a; 3 vias a la 7512 (UI a98, 7513/0x65e17c, conversion 0xa039 con 0x9515/0x9516), emisor del 0 sin localizar; sin trazas reales de 0x404a/b; sin codigo. Siguiente: escritores de 0x9515/0x9516, llamadores de 0x68daa6, vivo S1.
- 21-11-2026 G75 T77 E2E-3: medido en vivo (e2e82): libObj no manda ninguna 7512 tras el arranque; la 0x4044 (no la 0x4045) es la rechazada por flag=1; con 0x404a inyectada av-cam contesta 0x2038 (libObj no consume 0x205a); nuevo emisor de (0,0) 0x68daa4 (DestroyMediaSingle/Double); 0x677324 es receptor de la 7513, no emisor; sin cambios de código; siguiente: hipótesis «objetivo montado» y EeStart del objeto B.
- 21-11-2026 G75 T78 E2E-3: contador [st+0xf8]=0/[st+0x5f4]=1 balanceados (respuesta 0xf000 a la 0x404b); 0x4042/0x4043 sin respuesta por diseño; objetivo y objeto B descartados; siguiente: autodisparo en vivo (ActionSetSelfTimerMode emite (0,0)).
- 21-11-2026 G75 T79 E2E-3: primer emisor medido de 0x404a = autodisparador (Fn>Modo manejo, ActionSetSelfTimerMode (0,0)); disparo unico vuelve a 0x404b; compuerta 0x68e4f0 (pvt_CheckSetSpinalReflex) solo deja salir (1,1) con objeto listo; en la real a98 debe ser 0; S2 en autodisparo sin 0x4044 (cuenta atras no vencida); siguiente: esperar cuenta atras y leer a98/BackupRead.
- 21-11-2026 G75 T80 E2E-3: a98 = m_SetStatusSpinalReflex (Backup 0x107004b leido solo en 0x68d94c; arnes sirve el dato real); con BKSET=107004b=0 libObj emite la 0x404a real sin inyeccion y S2 (0x4044) llega a IsAllowed (0x2038+0x202e), bloqueada por ranura 0xd00d y factor 1; con a98=1 sigue rechazada; ActionSetSpinalReflex 0x687028 = manejador de 0x75a0 param 0x109; otro (0,0): ActionExeTerminateSpinal 0x69c534. Siguiente: emisor 0xd00d/FIFO (docs/gui/g75-arnes-e2e-objetivos.md)
- 21-11-2026 G75 T81 E2E-3: 0xd00d = KEY_LANC_LEFT (eventos de tecla cat 0x500, tabla libObj 0x109ea4a), sin envoltorio ni emisor en av-cam; IsAllowed pasa con byte [0x43e95950+0xd1]!=0, estado this+0x20==7 o ranura; sin cambios de codigo; siguiente: escritores de [ctx+0xd1] y this+0x20
- 21-11-2026 G75 T82 E2E-3: [0x43e95950+0xd1] = Backup 0x30072 (0 en 76 volcados reales, sin escritor en av-cam); this+0x20 = id de tecla mas prioritaria; en replica [this+0x38]=2 y IsAllowed#1 (factor 1 liberado)=1, #2=0: unico bloqueo = factor 1 (anillo 0x82d90000, av-cam solo escribe [hdr]=0x100; falta productor [hdr+8], quiza libObj CapIdTableAcsr); sin cambios de codigo; siguiente T83: productor del anillo en libObj y [this+0x38] en vivo
- 21-11-2026 G75 T83 E2E-3 (parcial): libObj mapea /dev/mem 0x82d90000 (desc de av-cam 0x3040d7..) y produce el anillo: 0x81e6f4 avanza [hdr+8] por cada mensaje de av-cam aceptado con acceso iniciado; falta mensaje/disparador en la real y [this+0x38] en vivo; sin cambios de codigo; siguiente T84
- 21-11-2026 G75 T84 E2E-3: causa raiz del factor 1: shim responde 0x4015e/0x1000 con area anonima 0x8f000000; libObj reinicia SU encabezado a 0xff (0x81e5b8), av-cam lee el suyo ([hdr+8]=0 -> dist 0); [this+0x38]=2 en vivo; P/linea segfaulta (usar TRACEDEREF); sin cambios de codigo; siguiente T85: probar 0xff en 0x82d90004/8/c en la replica y puente del encabezado
- 21-11-2026 G75 T85 E2E-3: puente del encabezado 0x82d90000 implementado (shim: respaldo compartido + mremap alias, hilo AVH/H; puente.py cabecera_desde_invitado; test en rojo->verde); correccion de T84 (el shim reenvia la 0x4015e a av-cam, phys real 0x82d90000; el fallo era mmap anonimos separados); vivo e2e95 puente OK pero factor 1 activo: libObj no avanza [hdr+8]; replica con avance libera factor 1 -> IsAllowed#2=1 y corre 0x4379eba0; siguiente T86: que hace avanzar a libObj (0x81e6f4, [this+0x11b4]/0x123d)
- 21-11-2026 G75 T86 E2E-3 (parcial): this+0x11b4/0x123d (acceso iniciado) solo escritos por los manejadores 0x84a2b4/0x84b594 (ObjMsg 0x1003); en vivo e2e96 nunca corren; falta el emisor; siguiente T87
- 21-11-2026 G75 T87 E2E-3 (parcial): el 0x1003 de los manejadores libObj es la orden 4 de la 0x4015e (0x1000-0x1002 contestadas, 0x1003 sin respuesta de av-cam en e2e95/e2e89); siguiente T88: manejador 0x4015e de av-cam en la replica
- 21-11-2026 G75 T88 E2E-3 (parcial): T87 refutada: av-cam no responde 0x1003 por diseño (CapIdTblMgr 0x4381cd64 -> {5,0,0xd013} a 0x40193) y libObj no espera respuesta; el acceso iniciado (this+0x11b4) lo pone el ObjMsg interno 0x3001 que nadie encola en vivo; siguiente T89: llamador de 0x8643b4/0x86b914/0x855044
- 21-11-2026 G75 T89 E2E-3 (parcial): 0x8643b4/0x86b914/0x855044 son manejadores de comandos de consola, no corren en vivo (e2e99); emisor real del ObjMsg 0x3001 sin localizar; siguiente T90: ruta de encolado (0xdec0c) y origen del 0x3000 del arranque
- 21-11-2026 G75 T90 E2E-3 (parcial): corregido: caso 0x3000 de 0x84a2b4 ya pone this+0x11b4=1; cuello = evento 0x10001010 (0x848e9a -> 0x822e04 -> 0x81e6f4) que apenas se entrega; siguiente T91: escritor de la bandera en this+0x4c y ruta desde av-cam
- 21-11-2026 G75 T91 E2E-3 (parcial): el evento 0x10001010 es el id 0x10001011 (RESERVE_ENTRY_NUMBER_CMD, tbh usa id-0x10001001); solo lo pone la peticion de recurso de arranque (tipo 8) y con S1/S2 no llega ninguna peticion nueva (e2e100); el pin de captura (tipos 20-23) depende de ObjMsg 0x10000073/74 que 0x84b594 (nunca corre) construye; sin entregas de av-cam omitidas; trampas TRACEFN2 en la bomba cuelgan el arranque; siguiente T92: emisor externo del ObjMsg del pin
- 21-11-2026 G75 T92 E2E-3 (parcial): ObjMsg 0x10000073/74/3d sin emisor externo (barrido completo libObj; los construye ObjCntMgr/CapIdTableAcsr/MprIf); tipos 20-23 salen de la ruta de escritura (pin de datos), no S1/S2; sin entrega de av-cam omitida; el arnes no responde 0x920111/APP_ON por defecto (BOOTINFO/UPMON opcionales; corrige T91) asi que ObjHandover_Create/Os 00F_ObjCntMgr no corren; siguiente T93: que alimenta la cola [this+0xa8]/[this+0xb0] de 0x84b594/0x84a2b4
- 21-11-2026 G75 T93 E2E-3 (parcial): 0x920111 = peticion a upm.ko del g_bf (0,8,2,0x170001,1 real en 46 volcados, solo camara ya arrancada); ObjHandover_Create ya corria (T92 artefacto de WLALL); BOOTINFO real por omision recorta 0x30001 (44->0-14) => opt-in BOOTINFO=real; APP_ON exige act_all de im.elf; S1/S2 sin 0x404b/0x3011; siguiente T94: por que BootType=8 quita ordenes y pin de captura 20-23
- 21-11-2026 G75 T94 E2E-3 (parcial, inconclusa): ActionGetAllBootInfo decodificada (b valido {1,2,4,8}, c EeCap 1-4); g_bf en frio NO_VERIFICADO; biseccion en vivo ruidosa (VM cargada; baseline dio 0 en e2e116/119), c=2 candidato; 0x81b0ec no es tibia; Disparo sin tarjeta no aplica; siguiente T95: repetir en VM en reposo sin trazas y hook contador para ReqRsrc
- 21-11-2026 G75 T95 E2E-3 (parcial): matriz BOOTINFO en reposo (base 45/45; c=2 0/3; b=8 0/45; d 0/45), solo EeCap rompe siempre; ReqRsrc contada por tipo: S1/S2 no pide 20-23; receta 5.18m no envia ON_CMP; siguiente T96: SD emulada y im.elf 0x9234
- 21-11-2026 G75 T96 E2E-3 (parcial): SD emulada ya presente en todas las pruebas (hipotesis descartada); ON_CMP = im.elf 0x9234 (llamador unico 0xa1f6, guarda [0x154dc]==0), necesario para APP_ON; siguiente T97: [0x154dc] y aviso de fase que falta
- 21-11-2026 G75 T97 E2E-3 (parcial): receta 5.18m: im.elf activa 102/155/f8 pero solo llegan act_cmp 102 y 155 (act_count=1; [0x154dc]); falta act_cmp f8 de libInfraMediaPwrMgr => sin ON_CMP/APP_ON; siguiente T98: rutina act de libInfraMediaPwrMgr
- 21-11-2026 G75 T98 E2E-3 (parcial): InfraMediaPwrMgr vive en libObj; su FSM exige inact (0x101) antes de act (0x102) (medido: error 2 linea 0x18d), la receta 5.18m no hace inact; 0x920143 da inact_cmp f8 pero 155 sus_android aborta sin almacen Android (opt-in ANDROIDFS=1 parcial); siguiente T99
- 21-11-2026 G75 T99 E2E-3 (parcial): via fiel = inact_all previo (mem-20261020-log), MprIf sleep descartado; sus_android de 155 aborta im.elf desde ioctl uipc del shim (sonyshim+0x274b0); siguiente T100
- 21-11-2026 G75 T100 E2E-3 (parcial): sonyshim+0x274b0 era fopen (falso positivo de pila, T99 corregido); IMLAST en consola.log al morir im.elf; aborto de sus_android sin causa; siguiente T101
- 21-11-2026 G75 T101 E2E-3 (parcial): abort de sus_android era mount_fs (ANDROIDFS mount interpuesto); ahora inact_cmp f8/ON/act_cmp 102,155 llegan; corte: SEGV nulo libmpr+0x2a7254 (DVDFlashBackup); siguiente T102
- 21-11-2026 G75 T102 E2E-3 (parcial): SEGV de DVDFlashBackup = tabla de FlashLib nula (FlashLib_Open falla con nflasha4 inerte); LIVE_NFLASH4 la sirve pero cuelga el demonio tras open(start) y ObjCntMgr cae en libmpr+0x71e00e; NFTRACE=1; siguiente T103
- 21-11-2026 G75 T103 E2E-3 (parcial): el cuelgue con LIVE_NFLASH4 era WLALL=1; sin WLALL la receta llega a act_cmp f8 (0), ON_CMP->APP_ON, sin SEGV de DVDFlashBackup; faltan ObjHandover/Os 00F y S1->S2; STACKALL/STACKEXIT/IMGREP; siguiente T104
- 22-11-2026 G91 LUT-SW-1: LUT .cube completas (2…129³) por software: lutjpg (C + libjpeg-turbo estática, ARM Cortex-A5) sobre los JPEG de /android/mnt/sdcard (FUSE POSIX), salida = referencia tetraédrica salvo recompresión; ISP fijo en 5×9×9 (G90 §C); corregido de2000 (C2→C2', LUT-DE-1 re-medir G71/G88/G90); falta cámara (LUT-SW-2)
- 23-11-2026 G92 auditoría cadena de color: LUT 3D fija; ranura libre c68[8] (0x440013cc) de la cadena de tono FUN_438538e4 admite curva 1D propia tras la gamma (Unicorn: salida = T[gamma]); T+LUT película 0,79→0,19 ΔE; una sola curva para RGB; segunda curva identidad sin consumidor (LUT-2C-1); falta cueva (LUT-T-1) y cámara (LUT-T-2)
- 23-11-2026 G93 ampliar LUT 3D a 17³: imposible en el ISP (17³ = 4913 palabras frente a ≤1024 de la ventana SRAM; banco 0 necesitaría 729 de ≤128; 9³ tampoco cabe); escritor 0x43b67918 y permutación 0x43bef2ac idénticos en A7S/A6300; BlkOfs Cr/Cb = croma de negros, no geometría; LUT completa solo por software (G91) o en postproducción.
- 26-11-2026 G116 LUT solo SD y app web: la cueva (0x43FB8800), la máquina y la curva (`ZONA_T18`) salen de `ZONA_A`/`ZONA_B` (T1/BOKS, G107) y las tablas dejan de ir en el `.dat`; ranura inválida = fábrica (tabla y curva). `zonas.py` (literales + `adr` + `ldr[pc]`/`add pc`) encuentra las referencias de T1 (0x43705A3C) y BOKS (0x438F6FBA/D2) y ninguna de las zonas nuevas; `apply_bytes` confina todo a `ZONA_L18`/`ZONA_T18`. App web `site/lut/` (ES puro): `.cube` 2³…64³ → `LUT1.LUT`…`LUT6.LUT` v1 con CRC32, réplica de `lutsd.c`, preview con la cadena del repo; el `.LUT` de Node es byte a byte el de `lut_sd_userland.referencia` (2³/5³/33³). `LUT-C` cerrado estático; `LUT-T-1` desbloqueado; `LUT-INT-2` cerrado con el modelo «ambos». Cámara: LUT-SD-2/LUT-T-2 con build nuevo.
- 23-11-2026 G94 LUT resolución/entrega/fidelidad: ConvSD (cfg+0xd9, FUN_437a1d14) = croma 709→601 solo en MOV/MON (Unicorn; corrige G71 §1a); misma tabla en todos los modos = vista en vivo ~3 ΔE fuera de la foto con ConvSD; tabla precalculada por modo (lut_modos.tabla_convsd) 0,09–0,43; propuesta de bloque precalculado de 5304 B por LUT; gamma de foto y vídeo distintas (134–437 niveles) por comprobar en cámara.
- 23-11-2026 G94 §3 bis: RAM viva (ram-servicio-20261020): ids de color 0x43f790ba = 00/01/ff (sin bit 4) y 0x43e964ab = 0x40 (bit 1 = 0) ⇒ ConvSD inactivo; la misma tabla ya es exacta en vista en vivo y foto; LUT-MODO-1 en espera.
- 23-11-2026 G95 LUT-PKG-1: paquete LUT/LUTn.LUT (A6LT v1, CRC32, tabla 21 bits ajustada en ΔE en el PC); lutsd.c lo prefiere al .cube y solo valida y copia (lutsd_paquete = lut_pkg.valida en Unicorn); teal 0,40→0,07 y película 1,05→0,79 ΔE frente a la conversión en cámara.
- 23-11-2026 G95 §4 CFW 3.84 (build_cfw_objetivos --sd-lut, sin instalar): .dat c6cbcceb…; incluye el arreglo G89 DLSYM_PLT 0xe72e4 (la 3.83 daba pc=0 en DT_INIT) y el diagnóstico de rutas en el blob 0x2000; imagen nflasha15 descomprimida = files/ byte a byte; DT_INIT emulado arranca lutsd_hilo; av-cam frente a la 3.83 solo cambia en ZONA_B (tablas de fábrica, LUT-DE-1).
- 23-11-2026 CFW 3.86 (= 3.84 renumerado, 3.85 previo en la cámara) instalado por USB con pmca-console; arranca; LUT-SD-2 pendiente de prueba con .LUT en la SD.
- 23-11-2026 G96: 6 películas icónicas (peliculas.py, modelo paramétrico en YCbCr + curva S por canal) ajustadas a 5×9×9 (0,23–0,67 ΔE), LUT1…6.LUT en la SD; Tri-X descartado por ΔC ±18 %.
- 23-11-2026 CFW 3.87 Film flasheado por USB desde 3.86 (2.º intento); arranque sin confirmar: la cámara no reaparece por USB.
- 23-11-2026 G98: 3.87 en cámara: parte de los looks idénticos (curva solo en 512 puntos, no en la rejilla de 96 nodos del HW; LUT perdía el cambio con el blob tardío). CFW 3.88: curva por gamma extendida (c68[8]+bd5/be1 en las 4 llamadas a FUN_43852f7c), reintento de LUT y verificación del blob; JPEGCAM/RecipeLab decompiladas (matriz RGB medida y descartada). Instalado por USB el mismo día (segundo intento).
- 23-11-2026 G99: 3.88 en cámara: no todos los looks se aplican y la mayoría apenas se notan; simulados cambian 3,5–11 ΔE (falla la vía HW, no el diseño). CFW 3.89: receta nativa de RecipeLab por película (16 ids, codificación de `Params.writes`, guardado/devolución en Off) + LUT + curva; LUT fija en av-cam descartada por espacio. Instalado por USB el mismo día.
- 23-11-2026 G100: 3.89 confirmado en cámara. CFW 3.90: «Film» con Off + 38 en una sola lista del menú Fn (franja horizontal, infraestructura G86) y en las 12 ranuras; filas sincronizadas, un solo look activo. Sin instalar; tecla personalizada pendiente (FILM-8).
- 23-11-2026 G101: «Film» en una tecla, estático: C1/AEL abren pantallas fijas por función; la rueda de control abre la franja Wheel en ViewTriDial con el nodo elegido por valor (9/10/12 libres). Plan de parche en FILM-8; sin implementar.
- 23-11-2026 STOCK-391: firmware oficial 3.21 reinstalado como 3.91 (`build_326.py 0x91`, 8/8) por USB desde el CFW 3.89; `pmca-console info` = 3.91. Próximo CFW debe ser > 3.91.
- 23-11-2026 G101: CFW 3.91 = 3.90 + «Film» en la rueda de control (valor 9; lista, descriptor 0xdc y cueva en las tres vistas que abren la franja Wheel). Unicorn y cadena sobre ficheros reales; sin instalar.
- 23-11-2026 G102: PP en el CFW Film. El arnés con el `.dat` muestra que la lista vertical NO tiene tope de 7 (Off–PP10, Gamma y Black Level de 31 se recorren enteras): menú PP de 32 filas, una por ajuste con todas sus opciones; Fn generalizado a 10 nodos (Film + 9 PP) y rueda con Film (9) y PP (10); carpeta «Film Simulation» con una fila por marca (Kodak/Fujifilm/Fujifilm Sim). Tests G102 + regresión; CFW 3.92 sin construir por petición del usuario ([G102](../docs/gui/g102-pp-film-selector.md)).
- 23-11-2026 G102 §5: «Extra fine» (parche G39) añadido al CFW Film 3.92; comprobación teórica en el `/usr` generado (lista Default, Fn por el mismo nodo raíz), `libObj` sin cambios en la orden `0x4036` y av-cam del 3.92 aceptándola en la VM. Sin construir.
- 23-11-2026 G104: ISO 409600 — parche de av-cam hecho (topes 0x2c→0x2f, tabla de EXIF de 48 entradas en ZONA_B, integrado en build_cfw_film; 4 tests Unicorn). Mapa de dominios de código de libObj (0x2a = AUTO/centinela según la función) y de la UI; libObj/UI pendientes (ISO-409-A…C). Sin segundo amplificador conmutable en av-cam (ISO-DUAL-1). Sin construir.
- 23-11-2026: G104 §8 — mapa de la pantalla ISO (ViewManualControlDial_D, filas 0x6–0x12 libres), referencia A7S 3.20 para 409600, envío del ISO a av-cam (0x4e7c30); pruebas x1/x3/x4 sin mover el tope de 25600; setup.sh del arnés con linux-libc-dev 7.3.5.
- 23-11-2026: G104 §8.5 — la pantalla ISO (ViewIsoSensitivity) ocultaba a mano 32000/40000/51200 (0xf0ae0); iso_ui_patch (3 B en viewUnified4) integrado en build_cfw_film; 51200 elegido y mostrado en el arnés.
- 23-11-2026 USB-CARGA: carga USB con la cámara encendida. Cadena verificada offline (OZ8072 ← Darwin I²C MFS1 ← servicio `0x2804d3` de av-cam ← `usb_darwin.ko`); a la A6000 solo le faltan `usb_darwin.ko`/`usb_buspwr.ko` de la A6300 y NVRAM `0x1210001=6`. Kit `scripts/usb_carga/` (GPIO neutralizado con `R_ARM_NONE`, prueba por telnet en tmpfs); prueba en cámara pendiente (USB-CARGA-1).
- 23-11-2026 USB-CARGA corregido: la A6300 no carga encendida (guía de Sony); sus módulos solo dan alimentación USB y `set_charging_enable` de `usb_darwin.ko` es una traza. Darwin controla el OZ8072 (`0xc390` regs 4/5/6, `0xc4e8` única escritora de los bits de carga, «Off exit» `0x8c64` corta al encender); la carga real pasa a USB-CARGA-3 (parche de Darwin).
- 23-11-2026 USB-CARGA-3 estático: la orden de ajuste `USB_CHG_IC_SET` (libsencore/adjstctl, bloque 0x0d20, código 0xa0, OSAL 0x2804be) pasa por av-cam al canal de órdenes de Darwin (`0x1b8cc`→`0x243a4`, caso 0xa0 hallado con Unicorn) y `0xc8bc`/`0xc660` escribe reg4/5/6 del OZ8072 con la cámara encendida. `0xc6f0` traduce reg4 a mA. Herramienta `scripts/usb_carga/chg_ic_set.py` (pmca, simula por defecto).
- 23-11-2026 USB-CARGA-3 en cámara: USB_CHG_IC_SET aceptado por senser y por telnet (`adjstctl.elf 0xd20 0xa0 b:…`); a 900 mA el nivel pasa de 58 a 60 % y se queda fijo 20 min; falta el control `normal` para separarlo de la alimentación USB. `prueba_telnet.py` preparado.
- 23-11-2026 USB-CARGA-3 con cargador de pared por telnet: la orden sola no carga (control 56→49 % en 13 min; carga 1500 mA 48→42 % en 15 min); `adjstctl` da `res 0x88` con el cargador de pared (indicador `[0x20000029]`). Queda la vía del parche de Darwin.
- 23-11-2026 USB-CARGA-3 estático: `res 0x88` es el tiempo agotado de av-cam (`0x43b5d4fe`), no `[0x20000029]` (el despachador ignora el retorno de `0xc8bc`). `adjstctl.elf` fija la secuencia 1 (`0x8d20`) y Darwin descarta la secuencia repetida (`0x1b91a`): la prueba con cargador de pared no envió nada. `prueba_telnet.py` alterna una copia con secuencia = bloque; tabla `cmode`→`0xc4e8` del modo apagado documentada.
- 23-11-2026 USB-CARGA-3 repetida con la orden aplicada (`res 0x01`): `carga` 1500 mA deja el nivel fijo en 53 % 12 min (no sube); a los ~800 s el Linux de la cámara dejó de responder (telnet sin intérprete, adb sin respuesta, ping sí).
- 23-11-2026: G104 §8.6–8.7 — filas ISO 64000…204800 en la pantalla ISO, la pantalla de disparo y libObj (iso_ui_patch.patch_filas/patch_vu2, iso_libobj_patch, iso_ui_recursos, traducción 0x4b…0x50 en iso_avcam_patch), medidas en el arnés e integradas en build_cfw_film (N_CFW=6); 256000+ bloqueado: libObj devuelve el código 0x4d; iconos A7S no se dibujan.
- 23-11-2026 USB-CARGA-3 10 min con la orden aplicada: 48 → 50 % (≈ +0,18 %/min) y `BATT_V` 0xc8→0xc9, frente a ≈ −0,5 %/min en `normal`; sin cuelgue. Primer indicio claro de carga real con la cámara encendida.
- 24-11-2026: CFW Film 3.92 (`--pp`: PP, Film Simulation, Extra fine, Silent, ISO hasta 204800) construido, auditado 29/29, arranca en el arnés e instalado en la cámara (3.91→3.92, `pmca-console info` = 3.92).
- 24-11-2026: INC-392 — con el 3.92 la tecla izquierda («Brillo de monitor») reinició la cámara y no enciende. Auditoría G105 §1: instalado = construido; vista de brillo correcta en el arnés (/usr del 3.92); ningún parche en esa vía; núcleo por capas sin solapes; SWD sin IDR. Causa NO_VERIFICADA. G105-B: `build_cfw_film.py --funciones` y 5 builds 3.93 (base Silent, film, pp, exfine, iso), auditoría 31/31 cada una, para alternarlas con `pmca-console firmware --reflash`.
- 24-11-2026: INC-392/G105 §4 — la cámara volvió a encender sola tras cargar; la actualización normal 3.92→3.93 no entra al actualizador; forzado por SWD (R48 cfg, 2 r0→0, BootMode 3), trabado al primer intento, ciclo de energía y `Done`: build `film` 3.93 instalada y verificada (`pmca-console info`).
- 24-11-2026: G106 — auditoría estática de las builds 3.93. La cámara refuta el tope de 7 (Black Level −15…+15). PP7–PP10 y S-Gamut no se guardan (la ruta de `libObj` está verificada; causa en el envío o la respuesta, abierta). Extra fine: BKID EXFINE = 0 en la NVRAM → `exfine_size_patch` (`libmprctrl`). La capa ISO del núcleo es idéntica a la del 3.92. Ids CFW que pisan Color Depth G de PP1–PP4. Cinco builds nuevas con auditoría OK.
- 24-11-2026: G107 — causa de PP7–PP10/S-Gamut: `PreTypeCheck`/`EnumValueCheck` (`libObj` `0xa3a21c`, definiciones `0xfde034`) solo admite los 8 Color Mode y 12 Gamma nativos; además B&W/S-Gamut usaban `0x504`/`0x505` (centinelas `NO_SET`/`COMP_RESULT_OK` en la A6000). Arreglo `pp_valuecheck_patch` + VALUEID `0x589`/`0x58A`; `pp` reconstruida. `ID_LIBRES[2..5]` eran parámetros PP → `0x107020C…F`. `ZONA_A`/`ZONA_B` son tablas vivas (EIS T1 y BOKS), halladas con barrido de referencias relativas al PC. ISO arranca en el arnés con la NVRAM del 22-11 y el av-cam de la build. `OPCIONES_POR_LISTA` 7 → 99.
- 24-11-2026: G108 — bucle de `iso`: ISO en NVRAM `0x10700c1`; con `0x4d` (204800) `iso`/`iso_ui` no mandan órdenes a av-cam en el arnés (0/5) y sí `iso_nucleo`, `libObj` o vu2 de fábrica, o vu2 sin el gancho `isInhOn` (pid `0x2f` = enum nativo `0x10`); pid `0x20` (51200) → 5/6 (ruido del arnés ≈ 1/3). Validador ISO de `libObj` sin `0x3fd…0x3ff`/`0x50e…0x510` (causa de ISO-409-A) ampliado con `amplia_pids`. Film/ISO del núcleo a `ZONA_G18` (`0x43faf300…`), rechazo con PP; el bloqueo de Film en el arnés resultó ruido (vieja 1/5, reubicada 2/4). Builds `iso` `fee2bc4f…`, `iso_ui` `4d7083c9…`, `iso_nucleo` `103cfaa3…`, `film` `727fb352…`, `film_nucleo` `c8603133…`. [G108](../docs/gui/g108-bucle-iso-y-zonas.md)
- 24-11-2026: G109 — mezcla pp+film+exfine+iso(≤128000): PP llena el hueco G18, Film/ISO pasan a `0x43fb7e80…0x43fb8ee0`; la imagen ext2 de `nflasha15` se quedaba sin sitio (8 320 > 7 164 bloques; `viewUnified4` truncado) por las copias de la tabla de relocaciones de `_anade`, ahora ampliada en el sitio; build `todo` `fd4d853c0527a41fd782010b281808f190464899b1dfed8bce8512297c52c14e` `todo_ok`, 152 tests, sin instalar. Informe docs/gui/g109-mezcla-pp-film-exfine-iso.md.
- 24-11-2026: G110 — Film 3.93 no cambia WB/A-B/G-M: la receta va por `Backup_write` con la app viva y no llega a `libObj` (el WB se aplica por `WrapperWhiteBalance::setWhiteBalance` → `requestModelExecute`); RecipeLab escribe con la app de cámara cerrada + `sync` (orden 0xf). Mejora propuesta: setters de la GUI en el nodo Film (`viewUnified4`/`7` ya los importan). 14/38 looks tienen A-B/G-M = 0. FILM-9.
- 24-11-2026: G110 ampliado — JPEGCAM aplica en vivo con `Camera.setParameters` (PP off, estilo, WB/shift, Color Depth, matriz, curva); PP activo vs look: gamma/Color Mode/Black Gamma/Color Depth rompen el look; regla Film y PP excluyentes y lista de ajustes en gris (FILM-10).
- 25-11-2026: G111 §15 — icono Fn descentrado: el panel dibuja la imagen arriba; los ajustes nativos de icono simple usan 70×60 centrado y solo la propiedad 1 (no 70×35 + propiedad 4 del Estilo creativo). Iconos regenerados a 70×60, nodos solo con propiedad 1; verificado en el arnés (build de prueba 4.90, no instalar). Resumen del funcionamiento de los iconos y siguiente paso (4.01 + --iconos). ICON-1.
- 25-11-2026: G112 — open gate en vídeo (siete frentes en paralelo). El recorte 16:9 nace en el modo de lectura del IMX210 (vídeo 1996×1124; foto 6000×4000 a 14,98 Hz (66,8 ms); Live View `0x03` = 2000×800 = altura completa anamórfica). A 24/25/30p un 3:2 con binning 3 (≈1996×1333) cabe en el barrido; a 59,94 Hz no. Muro real: el codificador, `FUN_436124b8` (coincidencia exacta con 5 rasters) y `FUN_4391c540` (1920 ⇒ alto 1080), así que el único 3:2 que pasa es **1440×960** por la rama «no full HD» del ctor `0x43a7bf56`; 1920×1280 queda bloqueado. Formato de película: orden LIRO `0x4000` (23 B, aspecto en `0x11`) con solo 16:9/4:3/15:9, aunque `libObj` tiene vocabulario 3:2 (`MOVIE_ASPECT_3_2` `0xda6df6`). HDMI topado a 1080 y el sensor cambia a 1996×1124 al grabar; PMCA/SDK no exponen geometría. Añadidos OG-1…OG-5; sin tocar la cámara. [Informe](../docs/gui/g112-opengate-video-3-2.md).
- 25-11-2026: G113 — opengate implementado en estático: alto 3:2 del modo `0x19` (1124→1333 en la fila de 72 B `0x43bc1a30`, período de 48 Hz intacto), codificador que acepta 1440×960 (cueva `0x43fb8480` sustituye el `cmp` de `0x4361255c`, ctor del perfil 1 `0x43a7bfba` a 960) y variante 60p (línea 676 ciclos, cuadro 1333 = 59,99 Hz). Build `og` `daaaf81f…` con auditoría 29/29 y 7 tests Unicorn. Además, el límite de 66,75 ms a 24 MP no se puede mejorar estáticamente (período `a·b/54,054 MHz`, única palanca el blanking: +5,1 %); el 3:2 sí llega a 60p. [Informe](../docs/gui/g113-opengate-video-parche.md).
- 25-11-2026: G113 (cierre estático) — OG-E: el pedido del codificador es un embudo único (`0x4361234e` → `0x43a7c8fa`) y el raster que elige perfil son los u16 `+0x56/+0x58` del bloque de formato (`obj+0x45a/+0x45c`); cueva en `0x43612364` que reescribe 1920×1080 → 1440×960 sin tocar 720p/480p/1440×1080. `apply_bytes` pasa a ser el opengate completo (3:2 a 24p y 60p). Build 3.96 `eb0c0481…`, auditoría 29/29, 8 tests. Barrido: los 12 `movw #1124` son logs y descriptores de UI, no aritmética de buffers. Sólo falta validación física (OG-8).

- 26-11-2026: G114 — LUTs propios: decisión y especificación. `.cube`→`.LUT` v2 (3128 B, tabla + curva; v1 1080 B sin curva) como vía principal; `.cube` en SD de respaldo; `lutjpg` para foto exacta. Rejilla 5×9×9 no ampliable (generador 9×9×5; matiz: 8³ cabría en bancos pero ningún registro lo dirige). Mejoras: T tras gamma (elegir por LUT), ΔE2000, modelo real (LUT-INT-1), paquete precalculado; M no aporta. Validador `scripts/lut/cube_spec.py` y 75 `.cube` medidos: solo las 6 de `luts/peliculas` son aptas; `sosang` = Panasonic S1II (planas, 31–384 nodos recortados), `vlog` = entrada log. Auditoría: `ZONA_A`/`ZONA_B` son T1/BOKS (G107) → LUT-C reabierto, LUT-SD-2/T-2 bloqueados; CFW 3.86 instalado las lleva. `film_a6000.de` convertía a Lab dos veces (corregido). [G114](../docs/gui/g114-lut-propios-especificacion.md)

## H1 — Eye AF en tiempo real por la API remota de touch AF (26-11-2026)

Carril nuevo, independiente del obturador, a petición del usuario. Se descartó la vía interna: la orden
`PARAMID_EYE_START_AF` (`0x4054`) solo copia al espejo y no tiene consumidor localizado (g83), `Camera::FC`
no tiene canal externo y la A6300 tampoco expone API de ojos. La vía real es la **API remota que la cámara ya
tiene**: `setTouchAFPosition` (params `[x, y]` `double` en **porcentaje 0..100**, respuesta
`[0, {"AFResult": bool, "AFType": "Touch"}]`, mensaje `0x192/0x8d`) y `startLiveview` (HTTP `chunked`, un JPEG
por trozo; la app compone la URL con el puerto 8080 y `orb-server` arranca con `-p 10000`). El `orb-server` de
la A7S es idéntico byte a byte y el de la A6300 no añade ninguna API de ojos. Implementado en el PC
`tools/eye-af/` (detector YuNet con degradación Haar, cliente JSON-RPC con autodetección de puerto, parser de
Live View por SOI/EOI, controlador con suavizado + banda muerta + límite de Hz + salto de sujeto +
cancelación, bucle con ventana y grabación, y `fake_camera.py` con el mismo contrato); lanzador
`scripts/eye_af.py`. Verificación sin cámara: 28 pruebas (`tests/test_eye_af_{api,tracker,loop,detector}.py`),
incluido el bucle completo con visión real contra la cámara falsa (19,3 fps, 16–19 ms de detección, orden de
AF en las coordenadas del ojo detectado); `ruff`/`mypy` limpios. Límite: **nada en hardware**; el estático es
de fw3.21 y la cámara está en 3.93. Entregables: [informe](../docs/capture/eye-af-tiempo-real.md),
[orb_touchaf](../analysis/eyeaf/orb_touchaf.md), [orb_liveview](../analysis/eyeaf/orb_liveview.md),
`tools/eye-af/README.md`, `tools/eye-af/BENCH.md`. Pendientes H1–H3 en `docs/PENDIENTES.md`.
Cero escrituras en cámara o firmware.

## 26-11-2026 — paquete reconstruible del arnés (R10)

Publicado en la rama `harness/arnes-completo` del repo privado de handoff (100 MB): rootfs y `/usr`
de Sony 3.21 ya extraídos (53 MB), kernel/initrd de Debian fijados y cabeceras del shim (34 MB),
volcado NVRAM del que sale `bk.tbl`, `AV-CAM.BIN`/`IDT_CAM.BIN`/`liro.ko` (12 MB) y la config del
configurador. Se instala de una vez con `./instalar.sh` (herramientas, clona el código de la punta de
`main`, venv, artefactos, `setup.sh` y tests), que deja el mismo árbol donde se mejora el arnés;
`DESARROLLO.md` mapea cada pieza a su fichero. Verificado desde un clon limpio: instalación en 42 s,
SHA-256 ok, initramfs, shim y `bk.tbl` construidos, 54 tests pasan y 7 saltan, primer arranque 167 s
con pantalla idéntica a la anterior y restauración 3 s; editar `emu_config.py` mueve el test que lo
cubre y revertirlo lo devuelve a verde. Detalle en [PENDIENTES](../docs/PENDIENTES.md) R10 y en
[G22-E](../docs/gui/g22-emulador-uso.md#reconstruirlo-en-otro-equipo-26112026).

## H3/H4 — Eye AF nativo: verificación y finalización estática (26-11-2026)

A raíz de la corrección del usuario («debe ser AF nativo; la A6000 ya tiene Eye AF pero solo mientras se
pulsa el obturador»), se verificó la cadena nativa en `av-cam.bin` fw3.21. **VERIFICADO:** existe un motor
de detección de ojos propio (`Camera::FC::Drv::ProcessEdt`, `FC/Drv/fc_drv_edt.cpp`, cadenas «EyeDetection»
`0x43cf7022`, servicio `idt_edt_start`); el resultado trae los dos ojos con validez por ojo (`+0x5f`/`+0x60`)
y coordenadas (`+0x56..+0x5c`), se copia al contexto de FC (`0x437b6ece`→`ctx+0xde..0xe7`) y `0x437b7598`
lo convierte en los ocho registros de área de AF (`0x437b7200`). **El único camino de entrada es el
manejador de respuesta de una petición de AF** (`0x437b7ea0` `ReplyForTouchShutter` ← thunk `0x43aef72e`),
y hay un temporizador de un disparo que caduca el estado (`0x437b74a4`, período `u16[cfg+6]×1000 ms`): eso
explica que solo actúe mientras se mantiene pulsado. **Diferencial A6300 (fw2.01):** las dos tienen el
detector (`EyeDetection`, `idt_edt_start`, `CPafStateEyeStart`), pero solo la A6300 tiene el estado continuo
`CPafStateEyeFocus` y la capa `CheckSetEyeStartAF`/`SET_EYE_START_AF`; `PARAMID_CAMSETTING_EYE_START_AF` es
**Eye-Start AF** (sensor del visor), no Eye AF, lo que corrige la etiqueta de `g83`. **Finalización
entregada:** (i) app de cámara `tools/eye-af/camera/` (`ar.eyeaf`) que usa el detector propio
(`FaceInfo.leftEye/rightEye`) y manda el punto con el mensaje nativo — compila con JDK 17 + `android.jar`,
se firma (`out/EyeAf.apk`, 16,7 KB) y su núcleo Java puro pasa **32 comprobaciones** sin Android
(`tests/test_eye_af_camera_core.py`, 3 pruebas); (ii) `tests/test_eye_af_native_evidence.py` (6 pruebas) fija
con bytes las afirmaciones del informe. Límite: **nada probado en cámara**; la cadencia de peticiones de AF
en AF-C vive fuera de `av-cam` (NO_VERIFICADO) y el enganche por VD (vía H5) exige parche de código en RAM
de BIONZ. Cero escrituras en cámara o firmware.

## 2026-11-26 — Montaje del volumen y carga del IFO MP4 (libmpr.so, estático)

Se cierra la pregunta «por qué el IFO del MP4 no se carga y qué condición exacta lo impide», sobre `libmpr.so`
(`0700_part_image/dev/nflasha15_unpacked_unpacked/lib/libmpr.so`, ELF32 ARM *stripped*) y el anillo MPR del dump
`ram-servicio-20261020` (VA `0x82DF9300`-`0x82DFC400`, SHA-256 `f96c6152…ff2fdbf`).

- Los cinco literales del anillo tienen emisor único e identificado por VA: `MountCmd : Flash Mount Error` (`0x8EA305`)
  → `AviMMgrCmd::MountCmd` `0x626DB8` (carga en `0x626F18`, gemela con *driveLetter* `0x627020` / `0x627204`);
  `GetDeviceInfo : ER_SEQUENCE  DEVICE Unmounted` (`0x8E9EAA`) → `AviMMgrCmd::GetDeviceInfo` `0x625C4C` (`0x625C7A`);
  `FlashLoadMp4 : CreateAndLoad Error` (`0x8EA6B8`) → `AviMMgrCmd::FlashLoadMp4` `0x627BEC` (`0x627C86`);
  `Err RcsBackupTblData` (`0x823999`) → llamante de `RcsBackupTblData` (`0x35EA1C`) en `0x3AFA94` (impresión `0x3AFB2C`)
  y tres copias más; `CheckSalvageStatus` (`0x90A075`) → `MMgrAvcHdIfoAcsr::CheckSalvageStatus` `0x671DAC` (línea 791).
- **Códigos resueltos con tablas del propio binario**: tabla `{nombre, código}` MMgrGlobal en `0x8F6CA8` →
  `0x31000006 = ER_CMD_CONFLICT` (y es la rama **por defecto** del traductor `0x64E300`, `0x64ECEC`),
  `0x31000007 = ER_INTERNAL`, `0x31000002 = ER_INVALID_PARAM`, `0x31001001 = ER_DIFFERENT_DEVICE_TYPE`,
  `0x3100200C = ER_NOT_MOUNTED`; mapper AVI `0x1DA818` → `0x32400001 = ER_FAILED`; traductor `0x6F0D4C` →
  `0xB0800001` genérico de `mp4Ifo` (rama `0x6F0E40` para `0xXX100000` y default `0x6F0EBC`);
  `0xA0100003` = comando HD-AVC `0x4E` fallido en la capa de comando (`0x520BFC`).
- **Orden obligado**: `GetDeviceInfo`/`MountCmd` (`[this+8]->vtbl[0x140]`) → `FlashMount` `0x62684C` → DFS mount
  `0x3BB220` (éxito ⇒ `[this+0x140]=4` vía `0x64C5DC`, `0x626960`) → `CheckSalvageStatus` (estado AVI ∈ {2,3,4,6},
  `tst #0x5C`) → gate `0x64C298` con `state==4` → `CreateAndLoad` `0x67CA6C` → `CreateSub` `0x67C5C4` → `LoadSub`
  `0x67C8CC` → `Load` `0x67C9C0` → `mp4Ifo_If::Load` `0x6E823C` → `mp4Ifo_General::Load` `0x698FB8` → `FlashLoadForMsv`
  `0x698EC8` → `RcsBackupTblData` `0x35EA1C` (única lectura real del volumen).
- **Conclusión operativa**: `0xB0800001` y `0x31000006` son códigos por defecto y no identifican causa; la huella de
  «volumen ilegible por DFS» es `Err RcsBackupTblData` → `0xB0800001` → `0x31000006`, mientras que un IFO corrupto pero
  legible produciría un código específico (`0xB0400005`, `0xB0510001`, `0xB0F30001`…). Si el gate de estado no da `4`,
  el mensaje es otro: `FlashLoad* : ER_SEQUENCE` + `0x31000007` (IFO no cargado, sin tocar la tarjeta).
- **NO_VERIFICADO**: identidad de las virtuales `vtbl[0x140]`/`[0x60]`/`[0x168]`; cuál de las dos vías de `MountCmd`
  disparó la línea del anillo (el anillo no es transcripción completa: falta `MountCmd : ` y `###GRecMount IN###`);
  semántica nominal de la cabecera `0x10` (solo su uso); que el estado de `vtbl[0xF4]` comparta el enum `AVI_STATE_*`.
- Evidencia reproducible en `reports/evidence/film-pb-1-sub-mount-ifo-20261126/` (21 listados + `extraer_evidencia.py`).
  Cero escrituras en cámara, firmware o tarjeta; solo lectura del binario y del dump.

## 26-11-2026 — reglas de orden: copia de lectura en `a6000-handoff-context` (§12)

`ORDEN.md` queda como fuente única del orden del repositorio y el repo privado
`nicolvus/a6000-handoff-context` guarda una **copia de lectura** en `estado/ORDEN.md` y
`estado/ORDER.md`, para los agentes que no tienen el repositorio a mano (`ORDEN.md` §12). La copia se
comprobó idéntica salvo su nota de cabecera. `scripts/agent/sync_rules.sh` trae las 59 reglas `.md`
del handoff y lista qué difiere de las copias locales: las de `estado/` (que deben coincidir),
`home/` y `workspace/` (que solo cambian al re-ejecutar `pack.sh`). La regla está en los cuatro
`AGENTS.md`/`CLAUDE.md` de los dos niveles y en las preferencias globales de Vibe y Claude, y
`tests/test_agent_rules_handoff.py` falla si una superficie deja de nombrarla o si el script pierde
el manejo de la copia. Manda este repositorio si algo difiere; la copia se actualiza en el mismo
cambio. Detalle en [PENDIENTES](../docs/PENDIENTES.md) R9.

## 26-11-2026 — log del MMgr en los 215 estados del arnés: ningún IFO cargado

Barrido completo de `analysis/gui/g22/harness/live/*/estado.zst` (215 ficheros de 721 perfiles)
con `extraer_log_estado.py`. **165 perfiles llegan al IFO y los 165 fallan** (MP4 153, MP4+XAVC 9,
MP4+XAVC+AVCHD 3: `arnes4`, `arnes6`, `sony`); 49 ni lo intentan; `uilive` sin `estado.zst` al
leerlo. Confirma y amplía la conclusión del 26-11 (antes, 1 perfil). Nuevo en el arnés: XAVC con
`xavcIfo_DbIf(0311)`/`DbSequencer(0579/0587)` `0xB0510010` (12 perfiles), AVCHD `0xA0100003` (3),
`SetLoadInfo 0xB0400005` (3) e `IfoComposer 0x46400001`/`0x46500001`. **Cero `Load OK` y cero
reproducción**: `LoadAvi :  Load OK`, `FlashLoadMp4 : MP4 Load Completed` y `FlashLoadDcf : DCF
Flash Load Success.` son literales de `.rodata` idénticos en los 214 perfiles (conteo en crudo),
no emisiones; `PlayMovie` (156) y `PbStart` (79) también son constantes (símbolos). El único
positivo emitido es `[AVI][MEDIA] sources/avi_if/AviSeqMedia.cpp Error=[ER_OK] Line:2594` en
`arnes4`, `arnes6` y `t45p`. Informe: [film-pb-1-sub-logs-arnes-todos-20261126](../reports/film-pb-1-sub-logs-arnes-todos-20261126.md);
evidencia: `reports/evidence/logs-arnes-todos/` (214 logs + 214 conteos + índice) y
`reports/evidence/claude-sub-logs-arnes-todos-20261126/` (scripts). Solo lectura; el arnés estaba
corriendo (`davf2`), sin tocarlo.

## 26-11-2026 — galería: quién debería llenar la lista de contenidos y por qué no lo hace (arnés)

Estático (`viewUnified3.so`, `libObj.so`, `libmpr.so`, `libInfraScalarMpr.so`, `libIMDB.so`, fw 3.21):
el ctor `ViewIndexPb` (`viewUnified3+0x3A100`) crea las dos `PrmCntInfoList` (`+0x11C`, `+0x1B0`) y activa
`setModelRequest(true)`; **el único que escribe `+0x1B0` es `viewUnified3+0x3F960`** (manejador de *evento de
modelo*) en `0x3FC3E`, y las listas se piden al modelo **`@M015` = `ModelIndexPb`** (`libObj+0x598930`) con
`getModelInfo("@M015", 0xC04)` → clave `0x11FFFD23` (ayudante `0x3F684`) y `0xC03`/`0x11FFFF06` (en `0x3F960`).
`MprIf::GetAVIndexContentInfoList` (`libmpr+0x7203C0`) **no lo importa ningún módulo del UI**: lo emite
`libInfraScalarMpr.so` (`MprCb_GetAVIndexContentInfoList` `0x1B198`, `CnvAviFileInfo_MprToInfra` `0x20D24`,
`Api_GetAviData` `0x1E668`), cargado por `libIMDB.so`; `MprIfMcmd::GetAVIndexContentInfoList` (`0x7352CC`) es
sólo la vía de texto de consola.

Medido (perfil propio corto `lc1`, `estable.sh lc1 live`, tarjeta con `AVF_INFO` completo + 2 MP4 + 3 JPG):
`ModelIndexPbToInstance` = **1** disparo al abrir la galería; `PrmCntInfoList::add` (`libObj+0x11D90E`) = **0**;
`0x3F684`/`0x3F960` = **0**; los cuatro goznes del MPR y `libInfraScalarMpr`/`libIMDB` (ambas mapeadas) = **0**;
control positivo `libObj+0x7EED0C` = 103. Cambio real frente a la sesión de la mañana: `Vo 00000017` + `Lc
Layer`/`Lc Layout` y **`Vn 011` = 0** (antes `Vo FFFFFFFF` + cautela), pero pantalla uniforme ⇒ `Vo` no prueba
contenido. `M @M015` no sirve de forzado (`PRECREATE -> -1`). Informe:
[film-pb-1-sub-arnes-lista-contenidos-20261126](../reports/film-pb-1-sub-arnes-lista-contenidos-20261126.md).

**Próximo paso exacto**: añadir a `scripts/gui/harness/shim/sonyshim.c` un comando `G <off> a0..a3` gemelo de
`F` pero con la base de `libmpr` (o de `TRACELIB`), recompilar el shim (`sh scripts/gui/harness/shim/build.sh`),
arrancar `estable.sh lc2 live` con `TRACELIB=libmpr.so TRACEFN2=7203c0,7202c8,454162,6146a4,7352cc` **al
arranque** y más `TRACELIB=libInfraScalarMpr.so TRACEFN2=1e668,1cf2c,1def4` en un segundo perfil; lanzar
`G 7352cc 0 0` y comprobar `TRACE 7203c0` ≥ 1 y `TRACE 11d90e` ≥ 1 con la galería abierta.

**Checkpoint 26-11-2026 (noche) — ¿reproduce el arnés el fallo de reproducción de vídeo? NO.** Dos perfiles nuevos
(`pbvid1` 8799, `pbvid2` 8801, `estable.sh <perfil> live`, arranque en frío ≈3 min). Medido: la tecla Reproducción
`0x1f7` llega al invitado y **no abre nada**; forzada `O view/INDEX_PLAYBACK` la vista se instancia (id `0x3F`) con
`Vo FFFFFFFF` + cautela `011` y la pantalla no cambia ⇒ **ni miniatura de vídeo ni de foto**. Con
`TRACELIB=libmpr.so` + `TRACEFN2=437bc0,6e8430,7229e0,44ee9c,61a8f0` (`TRACEREP=1`, `TRACEDEREF=d0:0:7`): **0
disparos** en los cinco puntos tras tecla/menú/vista forzada/cursores/Intro; control positivo `TRACE 125104 n=1`.
`0x437C0A`/`0x437C3C` **no son entradas de función** (`chequea_trampas.py`): se instrumenta el manejador `0x437BC0` que
las contiene. Trampa en desplazamiento **impar** (`openView` `0x1251fd`) corrompe una instrucción y deja al invitado
sin procesar líneas: sólo entradas pares. Informe:
[film-pb-1-arnes-repro-video-20261126](../reports/film-pb-1-arnes-repro-video-20261126.md).

**Checkpoint 26-11-2026 (madrugada) — un comando para aplicar y verificar el sector `0x31` en la cámara.** Hecho:
`scripts/film_pb1_sector31.py` (en seco por defecto; `--verifica` sólo lectura, `--aplica --escribe` aplica,
`--restaurar FICHERO --escribe` deshace) y runbook [film-pb-1-sector31-runbook-20261126](../reports/film-pb-1-sector31-runbook-20261126.md)
con precondiciones, paso a paso, comprobación a mano por telnet, rollback y **plan de prueba posterior** (clip nuevo de 5 s →
reproducirlo → antiguos → menú de recuperación), con criterio de éxito por paso. La primera línea es `FBM EWBDFD 4 3 0`
(**no** `FBM LTC 1`, que escribe texto de prueba en la página de datos base: el escritor real de (4,3) es `0x5CA354`,
`0x5C9B06` de `m2psIfo_Backup`, y hoy nadie lo registra; el dummy `0x2B5184` no impide el registro porque la grabación decide
por `fileType`). Verificado **en seco** en el invitado del arnés (perfil `nf4`, `NFLASH4=1`, telnet `127.0.0.1:2323`, sin
`nf4inject`): secuencia de lectura completa (PID por `/proc`, base por `maps`, peek del descriptor, del anillo y de las 30
entradas) y las dos líneas consumidas por el monitor (A 0→17→31) → idx 10 `0x31 h0 v0` → **`0x31 h3 v1 om6`**, veredicto OK.
Evidencia: `reports/evidence/film-pb-1-sector31-runbook-20261126/` (`2-aplica-escribe.out`). Bloqueado: la cámara no está en
red (192.168.1.29/30/18 no responden) ⇒ el arreglo y el plan de prueba siguen sin ejecutarse en ella.

**Checkpoint 26-11-2026 (tarde) — el clip nuevo tras crear el sector `0x31`: la ESCRITURA no funciona sin `fn`.**
Medido en el invitado (QEMU, perfil `nf4`, `NFLASH4=1`, sonda `nf4clip.so` que llama por dirección a `ChangeSector`
`0x2B41B4` y a `WritePackBegin` `0x2B3D24` / `WritePackAdd` `0x2B3C64` / `WritePackEnd` `0x2B3B94` y mide el diff de
`/nflasha4.img` tras cada paso). Antes (prístina): `ChangeSector(4,3)=0x10100006`, `WritePackBegin=0x10100001`, 0 B.
Con el sector `0x31` persistido y `fn=0`: `ChangeSector=0x10800010` (en `0x2B4232`, por `0x2B3000`/`0x2B301A` con
`fn==0` en la fila `0x9D23FC[13]`), `WritePackBegin=0`, `WritePackAdd=0`, `WritePackEnd=0x10800020`
(`FBS_UNCERTAIN_WRITE_POINT` `0x11` en `0x2B260A`; `GetSectorInfo` da `validDataSize=0xffffffff`) y **0 B** en
`nflasha4`. Con `fn` registrado (stub) + sector: `ChangeSector=0`, `WritePackBegin/Add/End=0` y **4 770 B** (payload
`0x5a` en `0x3A0206`). `ChangeSector` **no** crea el sector (con `fn` y sin él sigue `0x10100006`): el `fn` es lo que
deja a `WriteBaseData` asentar el punto de escritura. `0x9D23FC` es `.data` de `libmpr` ⇒ el `fn` que registra
`FBM EWBDFD 4 3 0` **no persiste**; `EWBDFD`+`InitB` y la grabación de prueba tienen que ir en el **mismo** arranque.
Firma real de `WritePackBegin(userID, mediaID, dataID, dataSize, &pack, —, operationMode)`, llamada del clip en
`m2psIfo_Backup.cpp:0x48e` (`0x5CA164`) con `(4, [this+0xC], dataID, len, &pack, 0, 0)`. Informe:
[clip-write-cs-wpb-20261126](../reports/clip-write-cs-wpb-20261126.md) · evidencia:
`reports/evidence/clip-write-cs-wpb-20261126/`.

**Próximo paso exacto:** no volver a pedirle al arnés que discrimine la guarda A/B: para eso hace falta P1–P4
(`MprFileIf`/`FindFirst` con el volumen, `AVF_INFO\AVIN0001.INP` legible por libmpr, `@M015` con lista, capa de la
vista) y, antes, implementar el comando `G <off> a0..a3` del shim (llamar a `libmpr`/`TRACELIB`, hoy `F` sólo alcanza
`libObj`) ya acordado en [sub-arnés-lista-contenidos §4](../reports/film-pb-1-sub-arnes-lista-contenidos-20261126.md).

**Checkpoint 26-11-2026 — G22-ACCION4: el eslabón «evento de ENTRADA → acción de vista» está en `libScalarDaemon.so`
y en 3.21 nadie lo llama (MEDIDO + estático).** El traductor pedido en [g22-reproduccion-dispatch §8](../docs/gui/g22-reproduccion-dispatch.md)
no es de la vista: es `convertViewEventToAB(unsigned int, unsigned int&)` = `libScalarDaemon+0x13a704` (símbolo
exportado `_Z21convertViewEventToABTjRj`, 48 B), con `bic r5,r0,#0xf` sobre el código de entrada, de modo que
`0x150100f2` (pulsación) y `0x150100f1` (suelta) caen en la fila `{0x150100f0 → 4}` de la tabla de 19 pares de
`libScalarDaemon+0x19db0c` ⇒ **acción 4**. La tabla de `viewUnified2+0x3a03d4` es **la misma, byte a byte**, y su único
lector `viewUnified2+0x1906a8` es **código muerto** (0 ramas de 16 y 32 bits, 0 palabras que lo apunten en las ocho
`viewUnified*.so` ni en `libObj`). `ViewBase::transformByTriggerTable` (`libObj+0x1208ec`, compone
`(getView()<<12)+id+0x13000000` ⇒ `0x1306c004` para la acción 4) tampoco tiene llamantes, y `[View+0x20]`
(`View::getTriggerTable`, `libObj+0x7f1a98`) es una **función**, no una tabla. Único puente vista→daemon:
`ScalarView::EventHandler` (`0x116bd0`) → `ScalarDaemonIf::onSystemEventReceived` (`0x116c28`), llamado sólo desde
`viewUnified8+0x15418`. En el invitado (perfiles `acc4a`/`acc4b`, puertos 8697/8698, `DESTKEYV=1`): la tecla `0x1f7`
da **0 disparos** en las cinco trampas (`116bd0`, `1170e8`, `libScalarDaemon+13a704`, `+da20c`, `+d5655`) y con el
interruptor nuevo `PLAYVIEW=1` el propio firmware contesta `convertViewEventToAB(0x150100f2) -> 1 accion=4` y
`openView(view/INDEX_PLAYBACK,0) -> 26358096`. Diff de PNG 0,000 %: el invitado venía restaurado de un arranque
fallido con la OSD a medio componer (1,14 % de píxeles opacos) y en él ninguna vía instancia la vista (sin
`dlopen(viewUnified3.so)`) ⇒ abiertos `G22-ACCION4-FALLA` (validar en arranque con OSD) y `G22-ACCION4-TRIG`
(qué instala `[View+0x20]`). Arreglado de paso un bug del helper de tests: `tests/test_g22_dispatch.py::_bl_target`
no alineaba la base en `blx` (T2). Tests: `tests/test_g22_accion4.py` (11 casos) + 32 en verde con `test_g22_dispatch.py`.
Evidencia: `reports/evidence/g22-accion4-20261126/`.

- 26-11-2026 FILM-PB-1 control A/B: instalado 4.02 sin ISO + AV-CAM de fábrica; el PLAY sigue fallando igual ⇒ AV-CAM descartado. Informe §12.
- 28-11-2026 FILM-PB-1/WBI-SILENT, cierre de la garantía: la regeneración del WBI no necesita ningún ajuste de fábrica. (1) El actualizador invalida la cabecera de `nflasha5` en **toda** instalación: `updater/config/config.xml:25` lanza `us_mkfs.sh` al procesar `partconf_sum/partconf.sum` (va en todo paquete) y `us_mkfs.sh:106` llama a `ud_wbi_drop.elf` sin condición; éste resuelve `/dev/nflasha5` por `type 0x02` de `partinf.conf` (`0x03B40000`, `0x03C00000`). (2) `__wbi_drop()` (`warm.c:359`) escribe 512 B a cero en el sector 0 ⇒ `fVersion`=0 ⇒ el primer arranque es frío por construcción. (3) El kernel registra el dispositivo en cada arranque: `/log` real `wb_default_device: sector_size=0x40000,phys_sector_size=0x200` + `WBI partition[5]: id=2, start_secor=0, num_sectors=121344` = 62 128 128 B > 42 293 120 B. (4) `kernel/power/suspend.c:50-58`: `"warm"` = `PM_SUSPEND_DISK` y `WBI_MODE(state,mode)` sólo con `warm.mode≠0` (cmdline: `warm.mode=2`). (5) Nada aborta: sin `chk_opened=` la compuerta de ficheros abiertos devuelve 0 y sin `warm.errmode` un fallo sólo se registra. (6) La compuerta `0x9F44` de `im.elf` es una función **pura** (lee dos globales, devuelve 0/1) con **una sola** llamada en todo el binario (`0x9FF2`), `cbz r0` → rama `"warm"` en `0xA012` (`"WARM(warm_count=%d)"`) o `"mem"` en `0xA034`; los 4 B del parche no pierden efectos laterales. Evidencia: `reports/evidence/film-pb-1-wbi-silent-20261128/07-garantia-creacion-wbi.txt`; informe §8. Límite nuevo: el parche reescribe ~42 MB en cada apagado por interruptor (desgaste de NAND que Sony limitaba con el contador `0x940004`). Sigue pendiente la prueba física.
- 28-11-2026 FILM-PB-1/WBI-SILENT, cierre de inferencias (todo estático): (I1) la bandera Silent **no** viaja en la instantánea — `0x43EDF684` y su constructor `0x43804610` son de `av-cam.bin` (base `0x43541000`; offset `0x2C3610` = función Thumb que llama a `0x435613b0`, wrapper de `Backup_read` de S64; el bloque cae en `0x99A684`, dentro del fichero de 11 427 236 B, y su física `0x83EDF8BC` = virtual + `0x40000000`), su memoria no entra en la imagen (0 de 2 200 páginas; `0x83541000` está en `memrsv=0x13B1000@0x82D90000` y ningún `wbimem=` la cubre: la más alta acaba en `0x834C0000`) y el RAMCFG `0x4000000` recarga `av-cam.bin` en caliente ⇒ el constructor corre en cada encendido ⇒ Silent se reactiva en cada sesión. (I2) `do_make_image` no lee la cabecera previa ⇒ escribir sobre `nflasha5` a cero es el mismo camino que en stock. (I3) reescritura por apagado = `o_data_size = pages*PAGE_SIZE` comprimido (imagen de Sony 42 293 120 B en 62 128 128 B); el motivo del contador `0x940004` no se afirma. (I4) `/usr` es `ro` ⇒ imagen y disco son el mismo contenido al crearse. (I5) `warm.mem_dst/mem_work` y `wbi_cmpr.*` son `module_param` del kernel (`warm.c:130-149`, `wbi_cmpr.c:54-102,626-627`), no de Loader3. (I6) corrección de dirección: `"mem"` en `0xA034` y `"warm"` en `0xA014` (no `0x9FB4`). Evidencia: `reports/evidence/film-pb-1-wbi-silent-20261128/08-cierre-inferencias.txt`; informe §8.1 y §9.
- 26-11-2026 FILM-PB-1, por qué `echo warm` no deja WBI (10 subagentes + auditoría; informe `reports/film-pb-1-warm-abort-20261126.md`). (1) El interruptor **nunca pide `warm`**: el modo de `im.elf` se calcula en `0xA062-0xA280` (`*(0x153E0)==0x27` → 2; `Backup[0x510023]==1 && [msg+4]!=0` → 1; si no **modo 0**) y el modo 0 escribe `"mem"` sin consultar la compuerta `0x9F44` (`0x9FE8 bne 0xA030`) ⇒ el parche de 4 B es inerte. (2) `echo warm` sí llega, pero la fabricación se ejecuta en `sleep.S:99` **después** de `suspend_console()` (`suspend.c:339`), `dpm_suspend_start/noirq`, CPUs off y `syscore_suspend`, y con `warm.errmode=0` `do_make_image` **devuelve 0 aunque falle** (`warm.c:1195-1202`) ⇒ apagado silencioso sin escribir un solo sector. (3) La primera escritura posible es un bloque de 256 KiB en LBA 0 (`warm.c:1132` → `wbi_cmpr.c:715-745`): que el sector 1 siga idéntico excluye cualquier fallo "a mitad". (4) El log persistente no ve nada tras `Suspending console(s)` porque `klog` es una **consola** (`kernel/klog.c`) y `suspend_console()` corta `console_unlock()`: silencio no es «no se ejecutó». (5) Un arranque frío deja `ssboot_stat=0=SSBOOT_CREATE_MINSSBI` (`resume.S:51`) ⇒ la cabecera sería **`prof`** (`warm.c:1154`), primer peldaño de `MINSSBI→PROFILE→OPTSSBI→SSBOOT_PRE→SSBOOT`; `WBI1` sólo tras la escalera, y el `WBI1` de fábrica lo escribe el actualizador copiando `dev/nflasha5` después de `ud_wbi_drop`. Muertas: capacidad (sólo avisa con SSBOOT; 38,7 MB < 62,1 MB), `cancel` (centinela 0xFFFFFFF, `param_ops_port` escribe 2 B), otro dispositivo (`nand.ko` único, `xmodem` sin `WBI_SILENT_MODE` relevante), `wb_default_device==NULL`. Vivas: P1 `udif_driver_suspend` → `pm_suspend_error` → halt (`pm.c:224-232`), P2 `open`/`write_sector` en `.enter`, P3 timeout (improbable). Receta: control `image_drop`, `errmode=1` + `suserr=1` (¡`FAIL_ACTION_EXCEPTION=0` ⇒ BUG si no!) + `tmo=300000`, y lectura de `WDT:RSTREQ_STAT`. Además se refuta el «sin inferencias abiertas» del 28-11.
- 26-11-2026 FILM-PB-1/WARM-LIRO: la ruta manual `echo warm > /sys/power/state` **no llega a la fabricación del WBI**. Corte verificado en `suspend_ops->prepare`: `cxd90014_pm_prepare` → `udif_driver_suspend` (marca `008E B liro`) → `liro_suspend` imprime `[LIRO]: entry_suspend:43541068(1)` y **no retorna** (no hay `liro suspend (WBI)`, ni `E liro`, ni `E unified drivers`, ni `PM: suspend enter`; el siguiente contenido es `L: BOOT (VER 01.90)` con `R_REQ#1`). Descartadas con bytes: retorno de error del callback (liro recarga `r0` en `+0x3BC`, sólo devuelve 0/-8/-12 de su propio `kthread_create`/`vmalloc`), `pm_suspend_error` (halt WFI, no reset), `dpm_suspend`/congelación (`PM: suspend of devices complete` ⇒ `error==0`), corte de alimentación (`R_REQ#0` en los 4 apagados por interruptor) y el CFW (`liro.ko` md5 `1a67c943…` y `AV-CAM.BIN` `ef2e3003…` son de fábrica). Vivas: cuelgue del callback + `wdt.timeout=500` = 500 ms (`wdt.c:199`) o excepción + `exception.reboot=1`; ambas acaban en `MISC_RSTREQ_SET` y borran el anillo. Clave de encuadre: el apagado normal **no ejecuta** ese callback (liro sale por `+0x364`; 0 `entry_suspend` en los 10 volcados) porque la ruta manual se salta las fases `0x920143`/`sus_all_u`. Callback: `0x43541068` (envoltorio ARM) → `0x435608C0` (Thumb, 9 llamadas: desmontaje RTOS, `malloc_reset`, memset 2,37 MB, memcpy 483 kB, montaje espejo); sin MMIO, rangos íntegros en `memrsv` (cero solape con `wbimem`). Hallazgo colateral: el parche `0x9F44` de `im.elf` es inerte para el interruptor porque el modo calculado es 0 y salta a `"mem"` en `0xA030`/`0xA034` sin consultar la compuerta; el parche útil es `0xA280: 00 20 → 01 20` (modo 1) o `0xA268: 01 d1 → 00 e0` (modo 2). Prueba prioritaria propuesta (sólo lectura tras el intento): repetir `warm` y leer el klog conservado (0x834E0000, 128 KiB) buscando `WDT:RSTREQ_STAT` (⇒ watchdog) frente a `Unable to handle`/`BUG:` (⇒ excepción). Informe `reports/film-pb-1-warm-liro-20261126.md`; evidencia `reports/evidence/film-pb-1-warm-liro-20261126/S1…S10` (2 923 líneas).
- 26-11-2026 FILM-PB-1/SSBI-WBI (10 subagentes A1–A10): la primera operación que falla en `warm` está localizada y depende del tipo de apagado. (1) `im.elf@0xa12a-0xa14a` deriva el tipo del factor de `0x920143` (8 si `0x27`, 4 si `msg[8]==0x1b`, si no 1) y lo pasa como `r0` a los 34 manejadores `Is *_sus` (`im.elf@0xac52`); **solo `SyncAndroid_sus` ramifica** con el tipo (`libSyncAndroid.so@0x232c cmp r4,#8`). (2) **Ruta B (tipo 8)**: `unlink("/android/data/backup/bk2.bak")` → `system("/usr/bin/make_init_bk.sh 8")` (26,1 s medidos) → `umount_android_data()`: `umount("/android/data")` = −1/errno 16 **EBUSY**, 1 intento + 10 reintentos de 1 s, `retry failed.` → **`abort()` en `libSyncAndroid.so@0x209a`**; el proceso muere, no hay `E Is 155_SyncAndroid_sus` y el kernel nunca suspende (no hay imagen). (3) **Ruta A (tipo 1)**: la imagen se crea (conversión SWD `state_store` 3→4) y el loader la acepta (`MODE#12`, `ssboot: basic: start profiling...`), pero al reanudar `mount_ad: skipping` (pestillo `0xc928`) y `mount_fs@0x19f8` —que monta `/dev/ram8`→`data/data` y `/dev/ram9`→`data/system`, ext2, cwd `/android`— devuelve −1 → **`abort@0x1dc8`** → `raise`/`tgkill` → `em_reboot(0)` → `RSTREQ_STAT=0` → `BUG at wdt.c:182` → frío. (4) **Corregidos dos hechos del encargo**: la marca `155 B make` **sí** aparece (`boottime-cuelgue-syncandroid-sus.txt:257-258`; `make_init_bk.sh` usa `$des_init_bk` y define `des_ini_bk`) y `osal_wait_thread_exit` (= `pthread_join`) **volvió** a 109 398 ms. (5) **Escalera SSBI**: una sola palabra `cxd90014_ssboot_stat` (`0x400523A0`) que escribe el vector de reanudación; 0 MINSSBI → 1 PROFILE → 2 OPTSSBI (`WBI0` + `em_reboot(1)`) → 3 SSBOOT_PRE (`WBI1`, `stat=4`) → 4 SSBOOT; `/log/ssbi_prof.bin` queda fuera del camino crítico. (6) `0x920143` es `UPM_CMD_OFF` de `upm.ko`; el factor es el **máximo** de `g_off_factor` y el interruptor emite 7; nadie emite `0x27` en 4.05 (solo se consume). (7) **NO VERIFICADO**: el log embebido que A8 atribuye al WBI de fábrica no es reproducible en el `nflasha5` del paquete (0 apariciones; secciones comprimidas) — queda pendiente descomprimir una sección. Informe `reports/film-pb-1-ssbi-wbi-20261126.md`; evidencia `reports/evidence/film-pb-1-ssbi-20261126/A1…A10.md`.
- 28-11-2026 FILM-PB-1/WBI-ESCALERA (estático, [informe](../reports/film-pb-1-wbi-escalera-ssbi-20261128.md)): la WBI de Sony es el peldaño 2 de la escalera SSBI (`stat` guardado 2) y su `upm.ko` guarda el apagado `{0x27,0x1c,0x20}`; la captura del 27-11 guarda `{7,0x1b,0x1f}` porque el SWD solo cambió `r3` en `im.elf`, y `libObj` `GetInactiveFactor` lo lee como `OFF_TYPE_SUSPEND`. El 4.07 además reanudaba con `_profile` (el empaquetador re-firmaba `prof`→`WBI1` sin tocar el vector; corregido con regresión). Nuevo cfg SWD que reescribe el mensaje en `upm.ko` `.text+0xefec` (VA `0x3f334fec`, igual en Sony y CFW), herramientas `scripts/wbi/` y pasos 0-5 para que la cámara complete la escalera. Tabla FBM de la WBI de Sony: 1/30 con handle (la WBI no aporta sectores de vídeo). Corrige C5 §1.2 (el interruptor no es `7/0x1c`). Detenido un `openocd` huérfano de la sesión anterior que llenaba `/tmp`.
- 28-11-2026 FILM-PB-1/WBI-ESCALERA, segunda diferencia: la WBI de Sony tiene `wbi_memclr`=1 y las 12 regiones `wbimem=` a cero (incluida `0x96800000`, donde Loader3 deja `sa_dfdet`); la captura del CFW, `wbi_memclr`=0 y 1632 páginas enteras a `0xFF`. Ningún klog medido contiene `memclr: 0x`. Paquete 4.09 (`build/wbi_propio/memclr`) = 4.08 + `kemco.txt` `wbi_memclr=0x8029fdc8` (palabra de `vmlinux.bin` que vale 1 en fichero y RAM). `GetInactiveFactor` se usa al apagar: `Inactivate` hace `PowerOff` (COLDOFF) o `Suspend`. Nuevo `scripts/wbi/verifica_captura.py`.
- 28-11-2026 FILM-PB-1/WBI-ESCALERA en cámara: 4.09 instalado al tercer intento (dos `0x1063`); klog con 11 `memclr:`; vídeo en frío sigue fallando. Paso 0: hook SWD convirtió `7/0x1a/0x1f` en `0x27/0x1c/0x20`, foto `prof` de 1277 secciones con las tres condiciones de fábrica. Paso 1: reanudación en perfilado con pantalla negra (`EypieceDetectOn`, APO a 60 s); el hook convirtió el mensaje del APO (`0x8`), `stop profiling` escribió el perfil (157 ficheros, 4392 páginas), pero el apagado tipo 8 se atascó en `B Os 008_ObjCamera` y la cabecera no avanzó. [Traspaso](../reports/film-pb-1-traspaso-escalera-camara-20261128.md).
- 28-11-2026 FILM-PB-1/WBI-ESCALERA, reanudación normal: sector 0 de la foto del paso 0 cambiado a `WBI0`+`_ssboot_pre` por `PUSH`+`dd` (5 B distintos, relectura OK). Arranque: `SSBI Create Completed!` (la cámara sella `WBI1`), panel encendido en negro, `B Os 008_ObjCamera` sin cerrar al apagar ⇒ el negro es propio de reanudar la foto del CFW, no del perfilado. Trampas: `printf` del actualizador no genera `\000`, `dd` 1.13.4 sin `conv=`, segunda sesión se cuelga. Nuevo `scripts/cam/ushell_push_exec.py`.

- 28-11-2026: [Verificación del 4.10](../reports/film-pb-1-verificador-cfw-wbi-410-20261128.md). TOC TPZL del CFW presente en la WBI1; el registro disponible corresponde al sellado. Para aceptar el arranque directo se requieren registros y observaciones de la misma sesión.
- 28-11-2026: [Auditoría del verificador 4.10](../reports/film-pb-1-verificador-cfw-wbi-410-20261128.md#auditoría-claude-28-11). DAT reproducible bit a bit; el APO a 60 s tras `CallForceOut(OFF)` es sensor de ojo + ahorro de energía de fábrica (3.21 sano: APO1 59,7 s), no regresión; prueba óptica rebajada a 45 s; `audita_cfw` exige upm/memclr/wbimem de fábrica.
- 28-11-2026: [Auditoría estática completa de la WBI](../reports/film-pb-1-auditoria-estatica-wbi-20261128.md). `verifica_410.py` pasa a ser solo estático; nuevos `audita_wbi.py`, `elf_wbi.py` y `hilos_wbi.py` (reubicaciones ELF, EHABI, 402 hilos, módulos verificados contra kallsyms, printk de la foto, LIRO). El código de la WBI del 4.10 es idéntico al paquete; difieren el momento de la foto y una sesión de SD abierta.

## FILM-PB-1 — CFW 4.11 construido para modo BIS (28-11-2026)

DAT reproducible byte a byte. El actualizador escribe y verifica los `0x40000` B declarados de `nflasha5`.
Los bytes de Loader3 verifican la selección condicional de BIS 1st. La auditoría estática distingue la WBI de Sony de la del 4.10.
Verificado el `EventFilter` de `@M001` (evento 1), el `AttachModelPrepareAndTreeComp("@M0DC", 2)` (no es un evento) y el despacho de `ProductAction` al slot `+0xF0`. La WBI del 4.10 guarda `0/1/0/0/0` y la de Sony `2/3/0/2/2`; el volcado del 4.10 y `20261128-paso0-prof` solo difieren en 5 B (`prof`→`WBI1` y vector), así que el 4.10 selló la foto del paso 0 con la cabecera promovida, no el peldaño OPTSSBI. El 4.11 instala `invl` y fuerza BIS 1st. Próximo paso estático: aislar cuál de los dos eventos dispara la acción 4. Con autorización física: R48 e instalación sin SD, registrar `MODE#12` y `OFF_BY_BIS`, luego volcar la
`WBI1` y auditarla contra el DAT antes de la prueba de arranque caliente y apagado. El auditor exige modo 12/AppBootBis 2
en RAM y se comprobó que `k_upm_resume` actualiza ambos campos desde el modo del nuevo arranque. La acción 4 de ViewSnapShotBoot
solicita a ModelRoot el apagado BIS. Los tramos hasta UPM del 4.11 coinciden con Sony. [Traspaso de la sesión en pausa](../reports/film-pb-1-traspaso-cfw411-bis-20261128.md).

## FILM-PB-1 — CFW con la WBI lista en una pasada (28-11-2026, noche)

- `scripts/wbi/wbi_parche.py` y modo `--lista` del empaquetador: la WBI1 del 4.11 se adapta al tar derivado con estos pasos:
  - páginas por contenido;
  - delta por palabra en las páginas mapeadas, con reubicaciones aditivas;
  - TOC TPZL;
  - recompresión de las secciones tocadas.
  Después se empaqueta y se audita contra la base (`audita_wbi --base-411`).
- Medido: 970 secciones, registros de 4096 B, LZ77 y almacenados. 4.12 = 4.11 + WBI con 0 fallos y sin diferencias con la base.
  Con un cambio real en `/usr` (libmpr.so TEXTREL + im.elf), el control negativo falla y el resultado da 0 fallos.
- Incidencias:
  - La primera prueba eligió páginas solo de caché, que el auditor no compara.
  - La búsqueda por contenido no encuentra el texto reubicado; por eso se añadió el delta por palabra.
  - `filecmp` trataba como «raros» los enlaces rotos iguales.

## Repos externos — auditoría de siete proyectos (28-11-2026)

- [E26-R90](../docs/capture/e26-r90-repos-externos.md): clonados y auditados `RafalB82/sony-a6000-re`,
  `voxivoid/a6000-qemu`, `Kagander/a6k-emulator`, `ivica00/bionz-x-research`, `Oein/a5000-cfw`,
  `NCWU2017/sony-a6000-film-studio` y `bonyback1/sony-pmca-ricoh-mod`; clones en `references/external/`
  (ignorados) e índice versionado. Evidencia en `reports/evidence/e26-r90-repos-externos/`.
- Aportes: DFE/REGULUS con 83 nombres (RafalB82); gamma `0xF3215300` y matriz `0xF321550C` verificadas en
  hardware (voxivoid); `CameraEx` de la 3.21 con gamma/matriz/WB para apps; `__libc_dlopen_mode` en `0xc37cc`
  (mismo offset que A5000) para inyección RAM en `im.elf`. Pruebas de extremo a extremo: bionz compila QEMU
  11.1.3, arranca 3.21 con NAND sintética hasta pantalla de disparo + MENÚ; a6k compila, provisiona con nuestro
  volcado y captura `DSC03046.JPG` (6000×4000, Exif ILCE-6000); a5000-cfw compila y renderiza su UI en el host;
  Ricoh tier 5 9/9. Sin cambios en obturador/recuperación.
- 28-11 21:08, en cámara: 4.12 instalado por USB tras limpiar `/setting` (`0x1043`, `init_bk.bak` de 6,8 MB). Arranca en `MODE#11` con `WARMBOOT`, sin escalera, con `Tc 0E3` y `CamReady`. El usuario lo confirma. El volcado de `nflasha5` es byte a byte la WBI del paquete. FILM-PB-1-WBI-LISTA cerrado.
- 28-11 22:48, en cámara (CAM-SETTING-2): `/setting` la llena la escalera BIS, no la WBI. Tras el 4.12, al menos dos reanudaciones y un apagado con el interruptor, `init_bk.bak` sigue con 1 346 048 B y quedan 333 clústeres libres. El corte de 6 815 744 B = 333 + 83 clústeres: el tar de `make_init_bk.sh` (tipo 8) se come todo el hueco. La WBI guarda en RAM el directorio lleno pero no lo reescribe (el borrado de `first_ssboot` dejó la entrada nueva). Evidencia: `analysis/camera-dumps/20261128-412-setting/`.
- 28-11/29-11, en cámara (FILM-PB-1-VIDEO-DMM, FILM-PB-1-CFW-413): la tabla DMM viva del 4.12 era la de la WBI (mapa de 2013). Con los 9 tamaños corregidos escritos en la RAM el vídeo se reproduce. `--lista` no admite Film/PP/iconos (31 ficheros de `/usr` cambian de tamaño), así que se construyó el BIS 4.13 (`--bis-cfw`) y se instaló (`Done`). Falta la escalera. Informe: `reports/film-pb-1-cfw413-20261129.md`.
- 29-11 00:14–02:23, en cámara (FILM-PB-1-CFW-413): tres escaleras BIS 4.13/4.14 sin sellar. El paso 0 sale bien; la foto `prof` solo pasa los drivers en el reinicio automático (`RMEM#27`) y se cuelga tras cada ciclo de batería (`RMEM#0`). Las lecturas SWD justo al arrancar también cuelgan. Pendiente: escalera completa sin SWD durante 8 min (informe §3).
- 28-11-2026, verificación propia de los dos aportes externos accionables (E26-R90-ISP-EXT y E26-R90-DFE):
  - ISP: `av-cam.bin` 3.21 (MD5 `ef2e3003…`) escribe gamma en `+0x15300` con `0x43b67414` (0x180 B) y matriz en
    `+0x1550c…+0x1552c` con `0x43b675e0` (9 s16 Q10). Escaneo Capstone: 7 llamadores exactos del envoltorio gamma,
    1 de la hoja, 2 del escritor de matriz y 4 del lector. La tabla gamma es SRAM de ejecución, no está en el binario;
    no se tocó cámara ni MMIO. `tests/test_e26_r90_isp_ext.py` (5).
  - DFE: `dfe.bin` `fc4e314d…` cargado en `0x01000000`; 83 nombres aplicados en Ghidra con
    `analysis/ghidra/ApplyDfeNames.java` (83/83, 1 creada, 0 ausentes); mapa ZPD/SSG/DFECAM0–5/DFELINK y búfer
    `0x0102D000` contrastados con literales/cadenas; copia embebida en `av-cam.bin` `0xA67F00` idéntica.
    `tests/test_e26_r90_dfe.py` (5). Evidencia en `reports/evidence/e26-r90-{isp,dfe}/`.
- 28-11-2026, `bionz-x-research` actualizado de `2dd26d4` a `0e71269`: suite **2947 tests** (85,2 s, 357 skipped, 1 error
  `libtk8.6.so`), structural+avcam **81/81 OK**. Nuevo corpus `docs/AVCAM_RESEARCH_MAP.md`/`docs/avcam-map/` sobre
  `av-cam` del ILCE-6400 (58 144 funciones, 285 comandos, 748 tags) con `avcam_xbuild` (traducción entre builds,
  88,4 %) y `avcam_services` (137 tareas, 94 IRQ, 12 alarmas). Es A6400, no A6000: se adopta el método, no las
  direcciones.
- 28-11-2026, arnés bionz A6000: reproducción de foto medida. Con `run-still.sh`
  (`still-capture=on,lens=ekit`), `state/a6000-real.nand` y `state/sd.img` (DSC00001.JPG 6000×4000), `sendkey p 500`
  abrió la reproducción: log `cxd90014-zima0: JPEG decode 6000x4000 1/2`, pantalla 640×480 con correlación 0,923
  frente al JPEG (brillo 8,87→100,93; OCR `29-11-2026`). Evidencia `reports/evidence/e26-r90-repos-externos/
  bionz-playback.txt` y `bionz-play.png`. No se validó CFW/WBI ni `/usr`; `E26-R90-EMU-FULL` queda PARCIAL.
- 29-11-2026, E26-R91 (revisión documental, sin tests ni cámara): segunda lectura de los siete repos
  externos frente a E24/E25/E26/G22/G23/G92/G98/G114. Informe
  `docs/capture/e26-r91-comparativa-informes-externos.md`. Lo nuevo: etapa ISP de croma
  `0x156ac/0x156b0/0x156bc/0x156c0` (setter `0x43b69312`) y nitidez `0x15c14/18` (setter `0x43b68c88`) que G23/G92 no
  modelan (posible matiz de G23; nuevo `E26-R91-ISP-SAT`); contrato `CameraEx` con gamma 1024, matriz
  Q10, WB LB/CC y `GammaTable.release()`; modelo de captura a6k (CAIF, longitudes/pool, DFE/PRE/PPU/
  ZMA/ZIMA); `avcam-map` A6400 solo como método, no direcciones. También: catálogo `sabin/scenario`
  (44 programas DSP, 35 `.so`, `scenario.elf`) y DFE 2015 de A6300 (mismo chip, MMU y 5 bloques extra)
  como ideas de módulo/experimento, no adoptadas. Duplicados: Darwin/EFCS/exposición, DFE, gamma/matriz
  y recuperación.
- 29-11-2026, E26-R93 (lectura documental del repo privado `andrewjfiore/omicron-emulator`, sin ejecutar
  nada ni cámara): derivado de nuestro trabajo (mismo parche silent de 9 B; sus «notas de la comunidad» son
  E25/E26). Hashes stock 3.21 de `viewUnified2.so`, `darwin_core.bin` y `darwin.sum` coinciden con los
  nuestros. Informe `docs/capture/e26-r93-omicron-emulator-andrew.md`. Lo nuevo: `nav3` (3 columnas),
  15 conjuntos de menú y reorden por `.rel.dyn`, toggle Silent Shutter (rename de fila EFCS + cueva Darwin
  con `pkt[1]==0x02`), hook `libcfw` en `getFuncEvent` con portador `LeakTracer.so`, flujo de errores
  Darwin del actualizador. Todo SIMULADO/LEÍDO; abiertos `E26-R93-NAV3/MENU-SETS/LIBCFW-TECLA/TOGGLE/DARWIN-SKIP`.

## FILM-PB-1 — Auditoría del horneado de la WBI (29-11-2026)

- Cadena completa del paquete al CFW final y mapa byte a byte de `nflasha5` (cabecera de 44 B, cuerpo, tabla de
  secciones, palabras de estado en la RAM), con `analysis/wbi-horneado-20261129/mapa_wbi.py` sobre 10 variantes.
  El bloque `invl` del 4.13/4.14 es idéntico al del 4.11 (CRC `192f7dae`).
- Los campos de `L: check POWER` van en hexadecimal (`KEY_L#a09`): `RMEM#27` = RAM retenida tras `OFF_BY_BIS` 0x27.
  En modo 12 Loader3 no imprime `L: load image` (usa `LD3:Load Image 2nd`) y no consulta `RMEM`. Una `prof` solo
  pasa los drivers con RAM retenida, así que los tres intentos del 29-11 se rompieron por pérdida de RAM a mitad.
  Informe `reports/film-pb-1-wbi-horneado-auditoria-20261129.md`.

## FILM-PB-1 — Escalera WBI: hipótesis cerradas y BIS 4.15 sin iconos (29-11-2026)

- Intento 1 del 4.13: sí selló. El primer arranque con batería da `MODE#11`, y `stat` 3 y 4 son la misma ruta en el
  kernel y en Loader3. Los 4 arranques registrados mueren en la primera vista por el `image_cmn_169.uxc` de `--iconos`;
  G111 §7: todo `.uxc` reescrito ha colgado la cámara.
- `prof` + `RMEM#0`: refutado con 3 fotos. Loader3 (`0xc01f0b8a`, `c01f2282` nunca omite) y el kernel (`mem_alive=0`
  en la imagen) hacen lo mismo que con `RMEM#27`. Lo que falta es estado que solo conserva el reposo BIS.
- El apagado tras `em_reboot(1)` coincide con una lectura SWD (00:19:51) hecha con la cfg antigua.
- Hornear en el PC: solo `--lista` sobre una `WBI1` sellada; los peldaños 0 y 2 son la RAM viva de la cámara.
- Construido y verificado el BIS 4.15. `verifica_413.py` exige el `.uxc` de Sony, y `reinicia_escalera.py --solo-leer`
  da el peldaño y la acción. Informe: `reports/film-pb-1-wbi-escalera-100-20261129.md`.

## FILM-PB-1 — Escalera emulada y máquina completa en el arnés (29-11-2026)

- Sobre a6k-emulator 28455f9: sustituto de Loader3 (modos 12/11/1, carga LZPT de la WBI, `RMEM#27`), compresor de
  `ssboot.bin` en los SA, `kemco.txt` de `/setting`, protocolo de actualización de Darwin (FM3) y UART del actualizador.
  Parche `scripts/emu/maquina/01-loader3-escalera-wbi.patch`.
- `scripts/emu/montar.sh` + `completa.py`: montaje reproducible, NAND real/sintética, escalera, volcado, sesión con
  teclas, capturas y camui, instalación USB con PMCA, y pestaña en `lanzador.py`.
- **MEDIDO:**
  - 4.11 sellada en el PC igual a la de la cámara (`audita_wbi`).
  - CFW 4.16 = 4.15 + WBI sellada en el PC (DMM corregido, 0 fallos).
  - Negro del 4.13 reproducido.
  - H1: `prof` + `RMEM#0` sella en el emulador, luego la dependencia es de hardware.
  - Instalación USB 100 % con Darwin y escalera sellada.

## FILM-PB-1 — Cierre de las carencias de la máquina completa (29-11-2026, noche)

- USB tras reanudar WBI: VBUS en nivel hasta que el controlador lee `OTG +0x10`. De punta a punta desde la WBI1 de la
  cámara: USB → 100 % → escalera sellada, `audita_wbi` 0 fallos. Se quita `wbi_drop`.
- Vigilancia: `MISC_DBGMODE` bit 0 = 1 en `cxd90014-sysctl`. La escalera 4.15 sella sin reinicios y con
  `irq/254-rstreq` (408 tareas, 0 fallos).
- Consola del actualizador: `completa.py dmesg` (log_buf de la DDR).
- Diálogo de fecha: el `udate` sellado es igual en la WBI de la cámara y en la del PC. Nuevos pendientes `ARNES-HOT`
  y `ARNES-FECHA`.
- CAM-394: la 4.13 reproduce en el PC `assert ResourceManager.cpp(954)` + `osd_pin send failed`; la bisección
  `--iconos-nativos` (`.uxc` de Sony) pinta la interfaz: la causa es el `image_cmn_169.uxc` reescrito.
- Parche de la máquina regenerado: incluye `cxd90014_usbhdc.c` y `cxd90014_sysctl.c`.

## FILM-PB-1 — WBI del PC igual a la de la cámara y 4.16 rehecho (30-11-2026)

- `ARNES-FECHA`: causa = sellado con `0x800210E4` = 0 (`rtc-lost=off`). Con `rtc-lost=on` la WBI del PC tiene
  `base_date` y palabra de traspaso idénticas a las de la cámara; tras ajustar la fecha y reanudar en frío se comporta
  como la sellada en cámara (prueba diferencial con 4.11).
- Regla estricta: imagen `prof` sin RAM retenida deja las CPU paradas (como la cámara); la escalera con
  `bis-retain=off` ya no sella. H1 queda corregida.
- Compresor HLE: mismas construcciones que los registros reales (longitudes, distancias, almacenados, fin de registro).
- 4.16 sin iconos: `build/wbi_propio/cfw-416-sellada-pc/package-4.16/firmware_packed.dat`, `081bb470…`, 0 fallos.


## FILM-PB-1 — 4.16 en cámara, CPU A5, HOT tras WBI y CFW 4.18 (30-11-2026)

- Cámara: el 4.16 sellado en el PC se instaló con R48 (`Done`) y se cuelga tras `Kernel Jump[MODE#11]`. Por SWD,
  CPU1-3 en el bucle secundario y CPU0 sin parar (`analysis/camera-dumps/20261130-416-instalacion/`).
- Causa: QEMU tenía el `ACTLR` del A5 constante a 0, así que la WBI se sellaba sin SMP. También `PRRR`/`TTBR` con
  NOS, que la cámara lee a 0. Arreglo en el parche del arnés (`target/arm`). La 4.15 resellada da el mismo contexto
  que la cámara, y con ella se construyó el 4.18 (`56901a68…`).
- `ARNES-HOT` cerrado. Tres defectos: el WDT contaba con la cámara apagada; el Backup `0x51000F` seguía en `MODE#11`
  en el HOT (la cámara pasa por Loader3 → `MODE#2`); el LDEC era cuadrático y retenía el BQL hasta 0,5 s, con lo que
  el WDT vencía en marcha. Medido con el 4.18 por USB en el emulador: WBI1 → interfaz → dos ciclos OFF→ON → interfaz
  y teclas.
- `audita_wbi` comprueba el contexto de CPU guardado: el 4.16 da 4 fallos y el 4.18, 0.
- El parche del commit anterior creaba los ficheros desde cero y no aplicaba sobre 28455f9. Ahora es un diff real,
  comprobado con `patch --dry-run` sobre la referencia.

### 30-11-2026 · a6k 3.21: sensor de foto y rutas de batería

- La misma entrada de sensor se prepara para AIF en PGM y para el JPEG en PPM RGB. La regresión verifica los dos argumentos de a6k y el color del PPM.
- El ISP queda abierto: la vista en vivo pide Y8 en el modo documentado y la foto todavía carece de curvas del firmware.
- Batería queda abierta: las respuestas de `0x280229`/`0x28022a` y las notificaciones UPM son los puntos para correlacionar la trama con nivel y alimentación observables.

**Próximo paso exacto:** localizar el escritor de `param[24]` en el trabajo de vista en vivo y seguir los consumidores de los 26 bytes de `0x28022a` en `upm.ko`.

### 30-11-2026 · a6k 3.21: selector de RC y estado de batería

- **ISP, estático:** las xrefs de `Sync_Kick_RCH` y `job_RCHV_dataset_main` identifican `0x438114d0` y `0x43798490` en la 3.21. En la ruta RC directa, el trabajo recibe el bloque `obj+0x598`; su palabra 24 se escribe en `0x4380f9f6` como `obj[0x188] != 0`. La entrada de tabla `0x4048` (`0x43fff60c`, puntero Thumb `0x438023c9`) copia el byte del mensaje `+8` a `0x43edf684+0x188` (`0x438023d0`). Otra escritura en `0x4380cd96` fuerza 1 condicionada al bit 2 de un byte de configuración. La traza de un plano de la referencia externa corresponde al firmware 1.10. La rama y el valor efectivos en la 3.21 física siguen por medir.
- **Batería, estático:** `upm.ko` (`k_upm_apicb_battery_state`, `.text+0x78b0`) usa 26 B también para la notificación asíncrona `0x28022e`. Antes del cálculo registra el mensaje original por `0x8f013a`, formato 2, clase `0x92`, id 3, longitud 26, datos desde `+0x18` del registro interno. El byte 0 del mensaje elige una de tres baterías (valores 1–3). El firmware puede sustituir el byte 2 por 1 cuando indica ausencia de InfoLITHIUM. La notificación de nivel se emite cuando cambia el bloque de estado. El registro interno ofrece un punto de comparación con las tramas SIO y la lectura de batería, si está habilitado y se conserva su carga binaria.

**Próximo paso exacto:** obtener una traza de referencia de la 3.21 para correlacionar `0x4048`/palabra 24 de RC con el plano C y los registros (2, 0x92, 3) con SIO y UPM. No se ejecutó firmware ni se conectó la cámara en esta revisión.

### 30-11-2026 · a6k 3.21: primera salida revelada desde ARW y emisor de batería

- `--sensor` acepta ARW de la A6000. La preparación usa el RAW lineal de G23, matriz y curva SR2 del archivo para la captura y la curva Movie 0x0a para la luma de referencia. Con el ARW DSC03773 se generaron PPM RGB 1616×1080 y PGM 1024×683. La comparación con su vista previa registró ΔE76 medio 11,13: queda diferencia de revelado y no se midió la salida de QEMU.
- Batería: instrucciones Thumb de `0x4398a288` reservan 26 B para `0x28022e`, copian el argumento y envían la notificación. Su llamador `0x4398a41c` (puntero Thumb en `0x440188d0`) recorre dos ranuras. El mensaje toma el índice desde `0x43b5ccfa` (ranura +1), el byte 1 de la entrada `+0x6e+i`, los bits 3 y 1 de `+0x5c+i` en el byte 2, y el bloque de medidas en `i*0x13`. Estos offsets son del argumento de la función; aún no se ha probado que equivalgan a offsets de la trama SIO sin transformación.

**Próximo paso exacto:** seguir el despacho de `0x440188d0` hacia el armado del bloque de entrada y compararlo con una trama física, y medir el selector `0x4048` y el plano C de la 3.21.

### 30-11-2026 · a6k 3.21: curva de vista medida y prueba de VBUS

- El revelado ARW para la vista toma la matriz Q10 y 96 valores gamma de `std.txt` (CamCore físico, firmware 3.21, estilo Standard, referencia externa `28455f9`). Los 105 valores coinciden con `std2.txt`. La regresión comprueba tres nudos a través de la salida PGM. La interpolación, la escala de exposición y la conversión a luma siguen siendo del modelo.
- Los nueve `*.blocks.txt` de 3.21 coinciden en VPH `0xf3440144=0x01000233` y en los registros de ch51 `+0x24/+0x28/+0x2c=1024/128/683`. El registro `+0x10` varía y cae dentro de la huella del plano en ocho casos; esto no identifica un puntero de croma.
- Jack USB en QTest, máquina `sony-a6000`, `-accel qtest -S` y un archivo de ceros como kernel: una lectura del registro OTG `0xf2920010` dio 3 sin cable virtual, 2 con cliente conectado, 3 tras cerrar el socket. Se verificó VBUS en el controlador de a6k; la notificación de alimentación UPM y las tramas del submicro quedan por correlacionar.

**Próximo paso exacto:** obtener/identificar la ruta de croma de la 3.21 física y correlacionar los registros de estado de batería con una traza SIO y con `0x924126` durante dos transiciones USB.

### 30-11-2026 · a6k 3.21: contraste del estado de batería con RAM física

- En `ram-servicio-20261020` coinciden las instrucciones con el firmware 3.21 y el par SIO de `0x8334417c` tiene CRC válido. Las dos copias del búfer (`0x8401823c` y `0x8401833c`) reproducen exactamente los dos estados de 26 bytes en `0x83f8495a` con la proyección de `0x4398a41c`. El código en `0x4398c8e8` copia 256 bytes de la primera a la segunda a través del puntero de `0x4401843c`. Al usar directamente SIO A se obtienen 14/26 y 9/26 coincidencias. `scripts/emu/compara_bateria.py` reproduce la comparación sin imprimir ni versionar el volcado.
- La WBI de fábrica y el volcado del 20-10 conservan el mismo par SIO; dos sellados posteriores contienen pares distintos con CRC válido. Esas WBI no incluyen las páginas del búfer intermedio ni de los estados calculados, por lo que no sirven para correlacionar por sí solas el nivel ni la alimentación.
- ISP: en la RAM física de servicio, el byte del callback `0x43edf684+0x188` vale 0 y el descriptor global directo de RC (`0x43e9e00c`) está vacío en los campos muestreados. Esa captura de servicio no acredita la ruta usada por el visor cuando está activo.

**Próximo paso exacto:** seguir quién llena la primera copia en `0x4401823c` y cómo correlaciona el bloque con la entrada SIO; para ISP, obtener el descriptor RC durante vista activa con la 3.21.

### 30-11-2026 · a6k 3.21: decodificación de batería desde SIO A

- La ruta `0x4398bb8c` valida los 128 bytes de slot A y pasa el paquete a `0x43b5cd0a`, con destino temporal físico `0x83f84a14`. La proyección de `0x3c..0x3e` y `0x40..0x42` del paquete reproduce 19 B de medidas y dos campos de control por ranura, 21/21 en las dos ranuras del volcado físico 3.21. La regresión también comprueba que se rechaza un CRC alterado.
- El paquete consumido conservado en `0x83381f9c` tiene CRC válido y difiere del de SIO `0x8334417c` solo en el byte `0x5a` más el CRC. Las medidas coinciden desde los dos. El resultado del parser aún no demuestra cómo se mezclan la presencia, alimentación y estado antes de publicar el porcentaje.
- ISP: las cadenas `VphUpdateYuvCall` de la 3.21 no devolvieron referencias en REA. El formato de croma de la vista activa sigue por comprobar.

**Próximo paso exacto:** seguir el paso de los campos del temporal a `0x4401823c` y contrastar dos transiciones USB con `0x924126`; para ISP obtener el descriptor y los búferes de RC/VPH durante vista activa.

## 30-11-2026 — CAM-418: el 4.19 reanuda en cámara y se apaga con SUS_ERROR; corrección 4.20
- Cámara real: el 4.19 (= 4.18 con otra versión) reanuda la WBI horneada (`liro resume complete`, `Restarting tasks`, interfaz hasta `APP_ON`) y se apaga a ~20 s con `add_off_factor: 0x13` + `SUS_ERROR`, también con la cámara fría.
- Causa estática: `upm.ko:.data` de la WBI sellada en el PC lleva una batería inventada (tipo 0x09, id 0xff02, autenticación 0xffff) frente a la real (0x07, 0x0713); la rutina de calor por batería fija el factor 19 → apagado frío. Corrección: `scripts/wbi/injerta_bateria.py` (14 palabras de la WBI genuina), integrada en `--sellada-pc`; candidato 4.20 (`a2da0f0f…`), 0 fallos de auditoría, reanuda en el emulador. Pendiente probar en cámara.

## U1 — Auditoría del vídeo por USB en cámara real (2026-12-02)

Pregunta del usuario: si el «modo de transmisión de vídeo por USB» entregado en el emulador
(`nicolvus/a6000-emulador`, `-M usb-video=`, commit `74d510a`, dispositivo UVC `a6k-usbvideo` sobre el cable
A6KU) funcionaría en una cámara real. Auditoría **estática** sobre el firmware 3.21 del actualizador (175
librerías, 53 módulos), sin cámara.

Resultado: el modo no se despliega (es código de QEMU y habla un cable TCP propio); lo portable es la mitad
de protocolo del cliente. La cámara sí tiene con qué construirlo: gadgetcore de Sony
(`usb_gadgetcore_register_driver` en `usbg_sen/stillimage/storage/buspower`), función vendor de streaming
SENSER (`tty-ldisc-17`, `/dev/usb/sen`, `sen_desc_tbl` con VID:PID 054c:0336), `/dev/stream2` con `mmap` para
búferes de stream, y módulos cargables desde `/usr/kmod` **sin `CONFIG_MODVERSIONS`** (vermagic
`3.0.27_nl-rt106`, GCC 4.5.1 de Sony). No hay UVC ni configfs/functionfs en ningún binario ni módulo.

Dos caminos quedan abiertos: (A) módulo `usbg_uvc.ko` contra el gadgetcore, a prototipar en el emulador con
el kernel real; (B) emisor de userland sobre SENSER con fotogramas de `/dev/stream2`, sin tocar el kernel,
con el protocolo SENSER sin documentar. Entregables: [USB-V1](../docs/analysis/usb-video-camara-real.md),
`tests/test_usb_video_camara_real.py` (6 comprobaciones de los hechos estáticos, `ruff`/`mypy` limpios),
carril U (U1 cerrado con límite, U2 bloqueado por falta de cámara, U3 diferido, U4 abierto) en
`docs/PENDIENTES.md` y fila en `docs/STATE.md`. Cero escrituras en cámara o firmware; el intento de usar el
shell del huésped del emulador no respondió y queda anotado como límite.

## 02-12-2026 — ABI de la función USB SENSER y sonda de solo lectura (carril U)

Objetivo del usuario: «cierra los caminos abiertos» del carril U del vídeo por USB. Sin cámara, se cierra lo
que no la necesita.

Nuevo informe [USB-V2](../docs/analysis/usb-video-abi-senser.md): reconstruye desde `usbg_sen.ko`,
`usbg_cmn.ko` y `libusb.so` (pyelftools + capstone, binarios no *stripped*) la ABI de la función vendor
SENSER. Resultados: `init_module` registra la line discipline **17** (`tty_register_ldisc(0x11, …)`, nombre
`usbgter`), con dos canales `se`/`te` que comparten `fops_ioctl` y su selector `_IO(0xe0, n)`; el driver monta
**dos anillos FIFO** simétricos (`sen_fifo_setup`, mitad y mitad), cuatro descriptores de endpoint de 0xd0 B y
los cerrojos `usbg_ep_se_lock`/`usbg_ep_te_lock`; la tabla `sen_desc_tbl` declara VID:PID **054c:0336**,
`bcdDevice 0x0100`, bulk 512 B IN / 256 B OUT y 4 endpoints. Datos de kernel necesarios para un módulo propio:
`sizeof(struct module)` = **0x12c** y `sizeof(struct tty_ldisc_ops)` = **0x48**. El driver **no** interpreta
fotogramas: el transporte es un flujo de bytes; el formato del cable sigue sin documentarse porque vive en el
software de PC de Sony.

Sonda [scripts/usb_video_probe.py](../scripts/usb_video_probe.py): lectura de sysfs estilo `lsusb -v` que marca
la aparición de 054c:0336 (camino B) y de cualquier interfaz de clase vídeo 0x0e (camino A). Probada offline con
`tests/test_usb_video_probe.py` (3/3) sobre un árbol sysfs sintético, y ejecutada contra el sysfs real del
puesto (11 dispositivos, sin cámara: SENSER=no, UVC=no).

Carril U en `docs/PENDIENTES.md`: U2 y U4 pasan a **PARCIAL** (U2: herramienta y procedimiento listos, falta la
cámara; U4: transporte documentado, falta el formato), U3 sigue **DIFERIDO** pero acotado por la ABI. Cero
escrituras en cámara o firmware.
## 03-12-2026 — Auditoría previa a cámara y aplicación de focus bracketing

[Resultados, candidatos y criterios físicos](../reports/camara-auditoria-funciones-20261203.md). Próximo paso: verificar una serie de tres planos con la aplicación en un cuerpo identificado.

## 04-12-2026 — Arranque en frío del emulador para el vigilante del de-squeeze (G127)

Se buscaba que el vigilante del OpenGate arrancara **solo** en la cámara emulada (que corra `/sbin/init`, y con él
`/usr/bin/s_start_android.sh`). `warm-resume` **no** era la palanca: `sony_a6000.c` solo la usa al apagar (`:2320`)
y al despertar (`:2836`); el arranque de cero lo decide `nflasha5[0:4]` en `provision/loader.sh:56-68`. Se
consiguió el frío por bytes (`nflasha5='invl'` + propiedad `0x510027` del `/setting/Backup.bin` a 0) sobre
`build/emu/frio/frio.nand` (volcado real + `nflasha15` del paquete 4.28): `power-on (DDR and IRAM cleared)`,
`stage 2 — kernel 3478912 B, initrd 4079616 B from NAND`, sin `LD3: Load Image WBI1` ni `HOT resume`, y el klog
llega a 355 líneas con la última de `init (1)`. **Límite del modelo:** a partir de ahí el invitado repite la misma
lectura LZPT (`ldec` de 64 KiB: 259 veces en 100 s con `-trace enable=cxd_nand_op`), `/usr` no se monta y no hay
verdadero userland (ni shell, ni `ps`, ni clip), igual con o sin SD; el cargador sí monta `dnflasha3` comprimido con
`nand.ko boot_mode=1`, y el invitado usa `boot_mode=0` (no inicializa el ARM7, `docs/reference/NAND_PROTOCOL.md` §1). Pantalla
negra 240 s y QEMU al ~15 %. Evidencia y guiones en `reports/evidence/desqueeze-auto-20261204/`; informe en
`reports/desqueeze-camara-auto-20261204.md` §4; fila OG-DESQ-AUTO de `docs/PENDIENTES.md` actualizada. 19 pruebas
`tests/video` + `tests/gui/test_cfw_boot_hook.py` verdes y `ruff` limpio.

## 04-12-2026 — El gancho del de-squeeze, probado con el busybox real de la cámara (G127)

Se cerró lo que faltaba sin máquina completa: `scripts/video/prueba_gancho_arranque.py` ejecuta el
`/usr/bin/s_start_android.sh` **sacado del `.dat`** (nflasha15 → TPZL → ext2 → `debugfs`) con el `/bin/busybox`
real de la cámara (nflasha7 → TPZL, 91 applets) y el `desqueeze` del lote, bajo `qemu-arm` dentro de un `chroot`
sin root (`unshare -r -m` + `binfmt_misc` privado, con `qemu-arm` y `/usr/lib` montados del host y dobles inocuos
para `mount`/`ramdisk.img`/`usbg_adb.ko`/`/dev`). Resultado: el vigilante arranca solo (`watch: inicio …`),
sobrevive a que el padre salga y a un `SIGHUP`, deja el clip del arranque y otro copiado después en SAR 27:32 /
DAR 3:2 con los fotogramas idénticos, no toca el recién escrito y no repite. **La prueba encontró un bug real**:
el `grep` del busybox 1.13.4 no tiene `-x`, `grep -qxF` devolvía 2 y el vigilante reprocesaba todos los clips en
cada vuelta; ahora el estado se consulta con `read` (builtin) y queda un guardián estático en
`tests/video/test_desqueeze_watch.py`. Es un arreglo de la SD: el `.dat` no cambia (`7730fc23…97735`). 21 pruebas
verdes en `tests/video` + `tests/gui/test_cfw_boot_hook.py` y `ruff` limpio.

## 04-12-2026 — El grano deja de depender del PC (FILM-16)

`s_start_android.sh` gana una segunda línea de arranque (`LUT/grano_watch.sh`) con el mismo patrón que el
vigilante del de-squeeze; el generador (`build_cfw_hooks.con_vigilantes`) aplica los dos con `assert` e
idempotencia y deja el resto del fichero idéntico byte a byte (+402 B entre los dos bloques). El vigilante del
grano espera a la SD y a que la foto más reciente de `DCIM/*/*.JPG` lleve ≥10 s quieta, y llama a
`lutdcim.sh LUT/LUT1.cube 98 ultima` una sola vez por foto (estado en `/tmp`, sin `/tmp/film_grano` no hace nada).
Prueba de punta a punta en un `chroot` con `unshare -r -m` + `binfmt_misc` privado + el busybox real de la cámara
(`scripts/lut/prueba_grano_arranque.py`): la copia `LUT_OUT/LUT1/g7/100MSDCF_FOTO.JPG` aparece sola y es **byte a
byte** la del mismo binario en el host con `-t 7,0,0,0` (σ 1,039 LSB frente a 0,0 sin grano), el original no
cambia, una foto recién escrita no se toca y no repite. **Bug real encontrado y corregido:** el busybox de la
cámara no trae `head` ni `tr` (91 applets) y `lutdcim.sh` los usaba — sin `tr` no había grano nunca y sin `head`
la opción `ultima` no procesaba nada; ahora usa `sed`, con guardián estático en `tests/lut/test_grano_arranque.py`.
Paquete reconstruido `7a63f6974873507112622f7a9c0abab1401c669da7b1a2213849ef0f2c1b6118`, cambian solo
`nflasha15` (+195 B de ext2, un solo fichero) y `part_image.sum`; `verifica_cfw428.py --reconstruye --dat` da
`todo_ok`. Sin `ps` del invitado en el emulador: el vigilante se comprueba por PID desde el host.

## 09-12-2026 — La medida de la AE en la máquina completa: la decisión corre una vez por foto y no ve la escena (AE-EMU-MEDIDA)

Continuación de la sesión del mismo día (`reports/ae-medida-escena-emulador-20261209-b.md`). Medido, no
deducido: la decisión `0x437B061C` **no** corre en vista en vivo (0 visitas en 90 s) **ni con medio
disparo** (0 en dos pulsaciones), pero **sí una vez por disparo** (3 disparos → 3 visitas). El sitio
`0x437737D4`, que la sesión anterior llamaba «medida de la AE», es el *YC state 2* del pipeline de
imagen (corpus externo `RE/imaging/0002 §4`), no la AE. El consumidor `0x43855C84` queda verificado
instrucción a instrucción: 9×11 zonas de 12 B en `ctx+0x1EC` (fila a `0x84`, zona a `0xC`), `(sum/count)>>1`
y salida en `param_3+0x4CC`; barrido de `BL` de toda la imagen en `build/emu434/ae-med/re/`.

Con la palanca `202` y escena clara, la rejilla lleva la escena exacta (`3040/3840/2080` = `luma×16`,
`count` 1024, `build/emu434/aev1/rejilla.json`) y **el par de la decisión no cambia**: `out[0]=0x0A00`
(Tv 64 s), `out[2]=6` (ISO ≈100), igual con Min.SS `00`/`03`/`06` en el Backup `0x1070205` (leído de
vuelta) y con el gancho del CFW presente en el invitado (`0x437B0754` = `BL 0x43FB84C0`). Nueva
divergencia **D-43d**; D-43(b) no se reprodujo y D-43(c) queda acotada a «una vez por foto».

Arreglado: `reinicia.sh` reescribe la ruta de la sesión también con nombres con guion. Herramientas:
`scripts/emu_pruebas/ae_medida.py`, `ae_vivo.py`, `tests/emu/test_ae_medida.py` (5 verdes). La escena
tenue quedó **sin medir** (la sesión `aev2` se cayó antes del enganche de gdb). QEMU se deja apagado.

**Próximo paso exacto:** REA sobre el consumidor del YC pin (`43773EA8` → `43672FC4` → `4367F700`) y
sobre la entrada `AE+0x15E` para localizar el **buffer de luminancia** que integra la AE; cuando esté,
modelarlo en `cxd90014_aif.c` con palanca apagable (mismo patrón que `202`) y repetir la serie Min.SS
(Off/1-125/1-1000, ISO 25600 fijo y vuelta a AUTO) en las dos escenas.

## 09-12-2026 — El tope de la AE son dos campos del objeto (`+0x38`/`+0x3A`), no la escala `k` (AE-EMU-TOPE)

Sesión E, informe `reports/ae-tope-y-palancas-20261209.md`. La decisión `0x437B061C` se desensambló entera y
se contrastó contra los registros en ejecución: termina en `r7 = max(r7,[AE+0x38])` y
`r7 = max(r7,min(r6,[AE+0x3A]))` con `sl = *(0x43EAE26C)`. En el invitado `+0x38`=0x0A00, `+0x3A`=**0x1015**
(≈1/1,06 s) y el Tv del tramo de la línea de programa `[arg3+0x1C]`=0x1095: **el par no puede salir de ≈1 s**.
Medido con la palanca **205** (`qom-set /machine ae-fijo N`, `ae-escena RUTA`, `medida-ae-techo`): presupuesto
`0x0A00`→`out0=0x0A00` (pendiente 1 ⇒ **no** es un desplazamiento de escala) y `0x1775`→`out0=0x1015`; con el
techo servido `0x1C00`, `0x1400` y `0x1500` dan los dos `0x1095`. La ventana del 204 servía `+0x1C` de
`0x43F79F94`, que **no** es el objeto de la AE: por eso no movía nada. La serie de Min.SS con `0x1070205=03`
releído dio `0x1095` (no `0x16F8`): **NO_VERIFICADO**, con dos causas acotadas. Herramientas: `ae_api.py`,
`ae_barrido.py`, `tests/emu/test_ae_palancas_205.py` (5 verdes; 84 en `tests/emu`), ruff limpio. QEMU apagado.

**Próximo paso exacto:** lectura de la cámara física en A con objetivo e ISO AUTO —
`*(0x43EAE26C)` → `u16` de `+0x38` y `+0x3A`, y el objeto que devuelve `0x4383FB6C` → `+0x1A`, `+0x1C` (8 B, solo
lectura, sin escribir nada). Con eso se decide si el tope es del emulador o de la cámara, y sólo entonces la
serie de Min.SS dice algo.

## EMU-434 — E3: el salto A→P no aparece porque la corrida anterior estaba en P (09-12-2026)

La medición del 08-12 se hizo con el dial en **P** (`build/emu434/p2/vm/qemu.log:3`, `mode dial P
(position 3)`; el modelo arranca en 3 por omisión), así que «no aparece en 90 s» no decía nada de A.
Barrido nuevo con `mode-dial=5`: 386 capturas en 135 s (2,9 Hz) + 212 en 74 s con Fn, MENU, rueda,
DISP, medio disparo de 3 s, disparo, cambio de ajuste por Fn y Min.SS `0x1070205` `03`/`00` (leído de
vuelta) → **ninguna** lleva el icono a P; el control (`qom-set /machine mode-dial 3`) pinta P en ≤0,4 s
y vuelve a A en ≤0,4 s. Con `SENSOR=` la pantalla **no se repinta** (329 capturas, **1** estado, D-43h):
esa comparación no vale. Por bytes, el CFW no toca la cadena del icono (10 tramos, 0 bytes;
`scripts/emu_pruebas/cadena_icono_modo.py` + `tests/emu/test_cadena_icono_modo.py`, 3 verdes) y todos
los ganchos de `av-cam` sólo llaman a `Backup_read`. Los niveles del dial son del modelo (D-43i): A y P
son bandas contiguas de la misma escalera, así que la hipótesis viva —dial marginal— necesita una
lectura de la cámara (ADC `0x0E`/`0x0F` o la tabla de `input.ko` del `Backup.bin`). Herramientas nuevas:
`barrido_modo.py` (vigilante a 2,9 Hz), `cadena_icono_modo.py`; `reinicia.sh` con `setsid` (sin él la
sesión moría al terminar la herramienta que la lanzaba). La NAND de fábrica 3.21 sin paquete no llega a
la interfaz (D-43j) y la 4.27 no se extrajo: no hay control «sin CFW» por ejecución. Informe:
[emu434-e3-salto-a-p-20261209](../reports/emu434-e3-salto-a-p-20261209.md).

**Próximo paso exacto (AE):** cuarta ventana en `[AE+0x1A]` y en `[sl+0x38]`/`[sl+0x3a]` del modelo 204 y repetir la sonda `0x4383ff92`: el tope de ≈1 s está en uno de los dos (ver §4.1 de `reports/ae-escena-ventana-20261209.md`); con `out0 ≈ 1/60` corre la serie de Min.SS.

**Próximo paso exacto (E3):** pedir al usuario dónde ve la P y si aparece sin tocar nada (§10 del informe) y,
con esa respuesta, leer en la cámara el ADC de los canales del dial con la P en pantalla (o sacar la
tabla de bandas de `input.ko` del `Backup.bin` de la cámara al repo); si la lectura cae en `440..599`
la causa es el dial y el CFW queda descartado, y si cae en `274..439` hay que buscar el productor
software del repintado con la OSD ya viva (D-43h antes: sin escena, que es el único modo en que la OSD
se repinta).

## AE / Min.SS — cotas de Tv y fallo E2 (09-12-2026, sesión F)

- **Cotas de la AE**: quien escribe `[sl+0x38]`/`[sl+0x3A]` es la copia `0x438358F4` desde
  `[obj+0x14c]`/`[+0x14e]`; en el invitado el origen vale 0, la imagen tiene ceros y dos watchpoints de
  hardware no disparan en todo el arranque ⇒ los `0x0A00`/`0x1015` del emulador son **DDR restaurada**
  (D-43n). El tope que manda es `[arg3+0x1C]` (`arg3 = 0x43EA5B54`, objeto `0x43EA5B4C`) y se recalcula
  por disparo (D-43o): el **parche 206** lo sirve como ventana de memoria, con palanca.
- **Min.SS con ISO AUTO (fallo E2) arreglado en el CFW**: el guardián del eje ISO abandonaba `L`; ahora
  `L` manda y el firmware acota el ISO en `0x437b07be` (D-43p, con prueba).
- Informe: [`ae-medida-cotas-20261209.md`](../reports/ae-medida-cotas-20261209.md). Pendiente: `AE-EMU-COTAS`.
- Próximo paso exacto: quitar el poke de las cotas del 206 cuando la ventana está puesta (el kernel avisa
  `Blocked re-entrant IO on cxd90014-opd.ae-pl`), arrancar `sh scripts/emu_pruebas/arranca_ae.sh ae-m3
  build/emu434/ae-med/escenas/clara.png 113 "-global cxd90014-opd.medida-ae-techo=0x1BF7 -global
  cxd90014-opd.medida-ae-suelo=0x0B08 -global cxd90014-opd.medida-ae-pl=on"`, y leer `out0`/`out2` en
  `0x437b07e2` (o el par publicado en `0x43EA5B4C+0x74`/`+0xEC`) para el criterio Ev100 9,52 ± 1/3.

## Sesión G — la AE mide la escena y Min.SS manda con ISO AUTO (09-12-2026)

El bloqueo de la sesión F era el **poke** de las cotas del 206 dentro de la región `cxd90014-opd.ae-pl`: el guardián
de reentrada de QEMU (`system/memory.c:545`) lo descarta y la decisión seguía leyendo `0x0A00`/`0x1095`. Quitado el
poke (queda la ventana de 2 B), la corrida `ae-m3` da el par de la escena clara `0x15E1`/`0x0000` ⇒ Ev100 9,494
(ancla 9,52; margen ±1/3 EV) y la serie de Min.SS con ISO AUTO (Off / 1-125 / 1-1000 ⇒ `0x15E1` / `0x16F7` /
`0x19F7`, un arranque por punto). Prueba que falla sin el arreglo: `tests/emu/test_ae_cotas_sin_poke.py`.
Nuevo y acotado: la captura sólo da **una** toma por arranque (D-43q; kernel en reposo, `ulog` parado) y el evento
de traza `cxd_sa_command` **mata QEMU** (D-43r). NO_VERIFICADO: escala absoluta `k` (D-43s), ISO fijo 25 600
(AE-EMU-ISO) y la escena tenue (AE-EMU-TENUE). [Informe](../reports/ae-m3-medida-escena-20261209.md).

## Sesión H — Focus Bracket: la 0x109 por bytes, `libObj` en dos bases y el «atasco» que era el ahorro de energía (09-12-2026)

Cae el diagnóstico del 4.32: **`0x109` no puede valer 1 en el disparo**. Los cinco sitios que la escriben en
`libScalarDaemon.so` (`0xE35F4`, `0xE3636`, `0xE3676`, `0xE36FE` = `captureStart`, `0xF2348`) lo hacen con **0** y
`captureStart` emite `issueEvent(3,7)` justo después; los otros cuatro son lectores/`cmp`. Barrido de los 375
`movw #0x109` del `/usr`: ningún productor de 1. `movw #0x750a` sólo en `libObj` (`0x67B4B0`): no hay «ruta fuera de
`libObj`». **`libObj` sí es observable con el gdbstub, pero la imagen no es lineal**: en el mismo attach el texto del portón
está en PA `0x88448BF0` → VA `0x48448BF0` (base `0x47DCB000`) y la cueva en PA `0x8962FED8` → VA `0x4962FED8`
(base `0x493CB000`), así que con la base del texto la cueva caería en `0x4802FED8` (rodata) y **la rama relativa
del parche no la alcanza** (D-43v). La base `0x5A84000` de los informes viejos no existe. Con «Focus Bracket» = 3 y Grueso, **cuatro capturas con JPEG y cero
impactos** en la entrada `0x67DBF0`, la lectura de `0x109`, los sitios `0x67DD50/58`, el emisor y el CMP: el pulso
del emulador no pasa por esa función (falta control positivo `0x437B061C` para darlo por medido; D-43u).
**D-43q corregida**: no había atasco de captura, era el ahorro de energía (suspende a los ~94 s, apaga a los ~118 s
y no vuelve con `s`/`o`); con latido, **cuatro pulsos = cuatro JPEG en un arranque**. `Stage_EncodeJpeg` sigue sin
ejecutarse (D-43g), así que la trama `0x1D` no sale. Herramientas: `scripts/emu_pruebas/libobj_sonda.py` +
`tests/emu/test_libobj_sonda.py` (8 verdes; 56 en `tests/g57`+sonda), ruff limpio, QEMU apagada.
[Informe](../reports/focus-bracket-serie-emu-20261209.md).

**Próximo paso exacto:** una corrida en QEMU con dos condiciones a la vez — control positivo en `0x437B061C`
(una vez por foto) y los seis sitios de `libObj` a cero (`0x48448BF0/0x48448C36/0x48448D50` y
`0x49A48BF0/0x49A48C36/0x49A48D50`) — con el latido del §3 del informe para que no suspenda; si el control
impacta y los seis no, D-43u queda medida y la serie deja de tener sentido en QEMU hasta que la cámara diga qué
función recorre el disparo.

## Sesión I — Focus Bracket: `0x109` cerrada por bytes, la cueva junto a los sitios y la 4.35 sellada (09-12-2026)

**Hecho.** (1) RE de `0x109` (`PARAMID_STS_SPINAL`) contra bytes: nueve `movw #0x109` en `libScalarDaemon.so`, cinco
publicadores y **todos con 0** (`0xE35F4`, `0xE3636`, `0xE3676`, `0xE36FE`=`captureStart`, `0xF2348`), 376 en todo el
`/usr` sin ningún productor de 1 (`scripts/g57/propiedad_109.py`, `tests/g57/test_focus_bracket_109.py`). Los dos
sitios de despacho (`0xFFFCE`, `0x102B86`) leen el id de un mensaje: el valor **en la cámara** sigue NO_VERIFICADO.
(2) **D-43w (NO_DIVERGENCIA)**: el `gdbstub` de este QEMU lee por el mapeo plano de la CPU (`VA = PA − 0x40000000`),
no por las tablas del proceso — `0x48448bf0` devuelve los bytes de `0x88448bf0` y `0x47dcb000` son ceros —, así que
la lectura «`0x109` = 1» del 4.32 nunca fue del invitado. **D-43u corregida**: los puntos de ruptura se insertan solo
en la CPU seleccionada (`gdbstub/gdbstub.c:1164`), así que «cero impactos» no probaba ausencia.
(3) **D-43v corregida y el parche endurecido**: `libObj.so` tiene un `PT_LOAD` ejecutable con `p_vaddr == p_offset`
que cubre sitios y cueva, luego la rama relativa llega; aun así la cueva pasa de `0x264ED8` a `0x680BF0` (función
muerta más cercana, `scripts/g57/hueco_libobj.py`), `apply_bytes()` llama a `comprueba_ramas()` y la celda gana dos
contadores monótonos (`+8` impactos, `+12` fines) con `scripts/emu_pruebas/impactos_cueva.py` para leerlos de la RAM.
(4) **Build 4.35** (`a9f1e29e…`) instalada por USB y sellada en QEMU (`build/emu435/usb/escalera.json`: `sellada: true`).

**Bloqueado.** El **primer arranque** de esa NAND se queda en «Ajustar area/fecha/hora» con el userland en reposo
(`R15=0x40049E9C`, firma de pantalla `b08bd624cb2a561a` sin cambiar, `klog` parado) y ninguna tecla (`ret`, `down`,
`m`, `spc`, `bracket_left`) ni el latido lo mueven: fila nueva **D-43x**. La 4.34 llegaba porque su NAND ya tenía el
reloj pasado. La serie de 3 tomas, por tanto, **no se midió** en esta sesión.

**Próximo paso exacto.** Conseguir una NAND 4.35 que arranque a la pantalla de disparo — la vía corta es poner el
reloj: o se acepta el asistente en una corrida con el modelo despierto, o se inyecta un `/setting` con fecha
(`completa.py escalera … --setting …`), o se añade al modelo una palanca de fecha base (cambio de modelo, con su
fila en DIVERGENCIAS) — y después, en esa sesión: `ajuste 0x107020E 01`, `ajuste 0x107020F 02` (leer de vuelta),
un `spc` de 1500 ms con latido y medir JPEG en la SD + `impactos_cueva.py` = `[0,3,1,3]`.

## Sesión J (12-12-2026) — Focus Bracket: la puerta `0x109` cerrada, el arranque de la 4.35 medido

- `0x109` sin productor de 1 en **todo** el firmware (981 `movw #0x109`; `propiedad_109.py --todo`): no hay
  divergencia que corregir (D-43w) ni ruta fuera de `libObj` (`0x67B4B0`). En la cámara sigue NO_VERIFICADO: no existe
  volcado de la `ParameterStorage` de ScalarDaemon.
- D-43x corregida: el aviso sale a los 16,8 s y las teclas funcionan; el asistente se recorre entero, pero tras el
  aviso de PlayMemories la pantalla queda negra con el userland vivo. D-43y: `completa.py setting` no reconoce
  `/setting` de las NAND selladas («init :: non DOS media») → bloqueado sellar encima de una NAND usada. D-43z: sin
  `lens=ekit` el modelo no tiene objetivo ni bus del `0x1D`.
- Arnés nuevo `scripts/g57/serie_435.py` (+ `tests/g57/test_serie_435.py`); 66 verdes en `tests/g57`, ORDEN ok.

## Sesión K (12-12-2026) — 4.35: verificador en verde, pantalla de disparo y la ruta real del disparo

- **Verificador:** `--reconstruye` fallaba por estado global de `build_cfw_film.build_files`, no por bytes. En proceso
  aparte: `todo_ok: true`, `reconstruye.iguales: true`, 0 distintos, `dat.igual_al_tar: true`, 40 booleanas
  (`build/cfw435/verifica-435.json`). La cueva vuelve a `0x264ED8` (cuerpo muerto que exige el verificador) y el
  alcance de la rama se vigila por la cuenta del segmento (`PT_LOAD` con `vaddr == offset`), no por la distancia.
  `build435.py` lanza el verificador con `subprocess`.
- **D-43y no se reproduce:** `completa.py setting lista` funciona en las dos NAND selladas y `setting_escribe` inyecta
  `updater/mode` en una copia del chip por el invitado. El fallo venía de la copia local vieja de `completa.py` (sin el
  subcomando) o de pasar un chip a `--dump`, que espera un volcado lógico.
- **4.35 instalada por USB sobre la 4.34** (`scripts/g57/instala_435_sobre_434.py`): 4.34→4.35, 100 %, sellado completo
  (`build/emu435/usb2/instala.json`).
- **D-43x cerrada:** la «pantalla negra» era `negra()` (media <8) sobre una UI oscura; la pantalla de disparo tiene
  media 7,4, max 221 y 4 % de píxeles >40. Con `serie_435.viva()` la 4.35 dispara (1 JPEG, `build/emu435/serie-usb2`).
- **Ruta del disparo:** sub-micro → CAIF → `av-cam` (S2REQ, (3,0), EXP_READY, (3,5)); el S2 físico del modelo no llega a
  `libObj`, así que `pvt_ActionExeCaptureStart` (`0x67DD50/58`) no se ejecuta. La serie no encadena y no hay `0x1D`.
  Fila nueva **D-43aa** y pendiente **EMU-FID-S2-LIBOB**: falta la traza en la cámara o mover la serie a `av-cam`.

### Sesión O (09-12-2026) — la cueva de la serie de Focus Bracket fuera de su mapa

* **Medido**: con la 4.35 `a89b9983…` y las seis ventanas (`A6000_COMPLETO=~/.cache/a6000-emu/emu-fidelidad`), un pulso
  ejecuta la puerta (24 búsquedas), la rama de la `0x109` (5, **sin** pasar por el rechazo `0x67DC80`: el getter no
  encontró el id), los dos sitios (4) y la cueva **se corta en `0x264EE4`** (`ldr r1,[r0,#8]` con `r0 = 0x010E2C20`);
  `S2REQ` 1, `EXP_READY` 0, cero JPEG. Base del módulo medida en las dos ventanas: `0x0590F000`.
* **Arreglo**: las cuevas calculan la base con `mov r6, pc` y direccionan la celda como `r6 + 0x10E2C20`;
  `cueva_toma_bytes(entrada)`, `emular*` con `base=`, prueba de Unicorn con base real (la vieja da `UC_ERR_MAP`),
  huellas actualizadas. 4.35 nueva `1aafcfbf…` (`todo_ok: true`, 40/0), instalada por USB sobre la 4.34 y sellada.
* **Medido con ella**: un pulso completa la captura (1 JPEG, `EXP_READY` 1). Con las seis ventanas el disparo del modelo
  no sale (`S2REQ` 0) y el emisor `0x67B4B0` no se ejecuta nunca ⇒ D-43ai (el modelo no consume `0x3100:0x750a`) y
  D-43ae (`0x1D`). La serie de 3 sigue sin demostrarse.
* **Humo**: Min.SS idéntico a la 4.34 en los seis puntos (`0x15E1/0x16F7/0x19F7` en clara, `0x10A4` en tenue Off y el
  suelo también en tenue); vigilancia del modo 120 s / 343 capturas sin ningún `P`. Motor: las palancas de la AE sólo
  están en `~/.cache/a6000-emu/maq-ae` y la `207` sólo en `emu-fidelidad` (D-43af).
* **Siguiente paso exacto**: implementar en el modelo el consumo de `0x3100:0x750a` (o un lever que repita el pulso del
  sub-micro N veces) y volver a correr `serie_435.py --arma --ventanas …` para cerrar los 3 JPEG; `corte_bateria.py`
  quedó sin ejecutar (su QEMU muere con SIGTERM en la fase de provisión, ver informe §6.3).

### Sesión P (09-12-2026) — el pedido `0x3100:0x750a`: quién lo consume y la palanca 208

* **RE contra bytes**: el emisor es `libObj` `0x67B4B0` (`0x67B4D0` `4ff44451`, `0x67B4D4` `47f20a52`) y el envío es un
  **paquete** (`0x67B5B6` `bl 0x132374` → `0x131bcc`/`0x13228c` → `0xde480`), no un post interno. La **clase** `0x3100` la
  despacha `libScalarDaemon.so` (`cmp.w r0,#0x3100` en `0xF9B6E`); `av-cam` no la despacha (solo la pasa como argumento en
  `0xB1954`) y el id `0x750a` **no se compara en ningún binario** (0 en `libScalarDaemon`). Corrige la lectura de la sesión N
  («no hay ruta fuera de `libObj`»): la hay, y es el daemon escalar; el receptor concreto no está en los bytes.
* **`0x109`**: barrido nuevo (`build/emu435/re109/propiedad_109_todo.log`): 981 `movw #0x109`, **cero** con 1. Sin volcado de
  la `ParameterStorage` en `analysis/camera-dumps/` ⇒ valor de la cámara **NO_VERIFICADO** y `0x109 = 1` no es del modelo.
* **Modelo**: palanca **208** `qom-set /machine captura-orden FICHERO:OFF:TAM[:LECTURAS]` (`a6k_orden_pide`): una captura CAIF
  por entrada en el emisor, ignorada con una toma en vuelo, **apagada por omisión**. Prueba
  `tests/g57/test_serie_435.py::test_la_palanca_208_existe_en_el_motor` falla con el motor del 08-12 y pasa con el nuevo
  (sha256 `4cdeec0d…`, copia del anterior en `qemu-a6000-audit.prev`). `serie_435.py --orden` reintenta el armado hasta que la
  firma está residente.
* **QEMU**: `serie435r/s/t` = 0 `S2REQ` con la pantalla de disparo delante (D-43ak: la captura base no dispara en esas
  corridas; `serie435q` run A dio 1 JPEG sin instrumentación). La serie de 3 **no** se demuestra; las `0x1D` siguen en 0
  (el gancho vive en `Stage_EncodeJpeg_MainYC`, que no se ejecuta: D-43ae). Falta la traza de mensajes/montura de la cámara.
* Pendiente `FOCUS-BRACKET-ORDEN-750A`; DIVERGENCIAS D-43aj/D-43ak/D-43al. Informe:
  [cfw-432-emulador-20261208](../reports/cfw-432-emulador-20261208.md) § «Focus Bracket — actualización 09-12-2026 (sesión P)».

### Sesión Q (09-12-2026) — Focus Bracket: la `0x109` no es del modelo, la palanca encadena tras la primera toma y el eslabón es el CMP

* **RE de la `0x109` contra bytes**: la puerta (`libObj` `0x67DC2A…0x67DC90`) exige 0 y el CFW 4.35 la salta (`07e0` en
  `0x67DC7E`); los cinco publicadores de `libScalarDaemon.so` (`0xE36DE` `captureStart`, `0xE3676`, `0xE3636`,
  `0xE35F4`, `0xF2348`) escriben 0 y el barrido de 981 `movw #0x109` no tiene ninguno con 1. El modelo no menciona
  `0x109`/`ParamList`. Valor en la cámara: **NO_VERIFICADO** (no hay volcado de `ParameterStorage` en 146 directorios).
* **Modelo**: parche `209-captura-orden-encadena-tras-la-toma.patch` (`a6k_orden_pide` solo encadena con `caif_tomas ≥ 1`;
  ventana de 4 B), apagado por omisión, motor sha256 `80bbf49e…`; tres pruebas que fallan con la 208 sola y el arreglo del
  contador de `0x1D` (leía `qemu.log` y no `qemu-trace.log`). `tests/g57`: 23 verdes.
* **QEMU** (`build/emu435/serie435{v,w,x,y,z}`): con palanca y sin ella `S2REQ`/`EXP_READY` = 1 y **una** entrada en el
  emisor; `CAP_REQ` 0. Los `0x1D` = 0 (36 tramas de montura); la firma de `Stage_EncodeJpeg_MainYC` no está en la DDR.
  Hoy el JPEG no se escribe ni con ni sin palanca (D-43an) y el armado de 5 ventanas aborta por physmap (D-43ad).
* **Próximo paso exacto**: modelar (o medir en la cámara) el consumidor de `0x3100:0x750a` **y** el CMP `0x9502`=`0xF000`
  que consume `libObj` `0x66DE44`, que es lo único que produce la segunda entrada del emisor; sin eso la serie de 3 no
  puede existir. Antes de volver a contar fotos, cerrar D-43an (handshake completo sin JPEG).


### Sesión R (09-12-2026) — `Stage_EncodeJpeg_MainYC`: dónde vive, cuándo se carga y la firma de D-43ae

* **La premisa de D-43ae era falsa**: la firma de 64 B de `av-cam.bin+0x385F68` no estaba en la DDR porque era la del
  fichero de **fábrica** y el paquete instala `focus_bracket_patch`, que reescribe esos 4 B
  (`ff f7 e2 fe` = `bl 0x438C6D30` → `f1 f2 5a f1` = `bl 0x43FB8220`). La página **sí** está residente.
* **Bytes**: `Stage_EncodeJpeg_MainYC` = `av-cam.bin` desplazamiento `0x385E90` (VA `0x438C6E90`, cuerpo
  `0x438C6E90..0x438C6FC2`), sin ningún `bl` que la llame (se despacha por puntero). Loader3 copia el fichero **entero**
  (11 427 236 B) a `0x83541000` en todo arranque que carga la imagen (RAMCFG de la cámara: `\av-cam.bin`, partición 3,
  fin `0x84140FFF`, 12 MB, modos `0x1000000`/`0x4000000`); nunca se pagina al disparar.
* **Cámara**: tres páginas del volcado (`mem-20261020-silent`) confirman el mapa plano (`0x83803000` == fichero
  `0x2C2000`, idénticas).
* **Modelo**: en `build/emu435/palanca2` la ventana de `av-cam+0x1E9948` se armó en `pa=0x8372a948` y el invitado ejecutó
  `pc=0x4372a94c` (literal `0xf90139`): mismo mapa y código corriendo. La ventana `codifica_0x438c6f68` fallaba solo por
  los 4 B del CFW (misma corrida, `build/emu435/ruta109b/serie.json`).
* **Arreglo**: `scripts/g57/firma_avcam.py` (base, desplazamiento ↔ VA, rangos que reescribe el CFW, ventana en
  `0x385F6C` y ventana de la entrada) y `tests/g57/test_firma_avcam.py` (7 pruebas; fallan con la definición vieja). Falta
  cablear `ventana_codifica()` en `serie_435.ventanas_arma` (el fichero lo está editando otra sesión).
* **De paso**: `serie_435.AVCAM_DELTA = 0x43540E10` está `0x1F0` por debajo de la base real (la etiqueta «VA
  `0x4372A758`» es `0x4372A94C`); los bytes vigilados eran los buenos.
* Pendiente `EMU-AVCAM-FIRMA-207`; DIVERGENCIAS D-43ae **cerrada en la herramienta**. Informe:
  [cfw-43ae-stage-encodejpeg-20261209](../reports/cfw-43ae-stage-encodejpeg-20261209.md).

## Focus Bracket — el consumidor del pedido de captura no está en los bytes (12-12-2026)

Medido en QEMU con la palanca `207` y **sin** la aceleración que el arnés ponía sola (D-43ak, cerrada): un pulso de
1500 ms ejecuta el portón `libObj 0x67DBF0` (48 búsquedas de instrucción), el sitio inmediato `0x67DD58` (10) y el emisor
`0x67B4B0` (38); 2 pulsos = 2 `S2REQ`, 2 `EXP_READY` y 2 JPEG (`build/emu435/diag750b`). RE contra bytes: el paquete de
`libObj 0x131BCC` lleva id de cabecera `0x424` y payload `{0x3100, 0x750a, …}`; `libScalarDaemon` despacha
`createProcessor(SDComMsg&)` (`0xF9E44`) → `createProcessor(id)` (`0xF9AE4`, `0xF9B6E` = `cmp #0x3100`) → tabla de rangos
`0x163F04`, donde `0x750a`/`0x424` no están y `0x3100` lleva a `CommandProcessorFactoryAudio` →
`CommandProcessorAudioSetParameters`. La rama de Audio (`0x13A498`) hace 0 búsquedas y la página del despacho no llega a
residente ni con 8 reintentos tras el pulso (`build/emu435/diag750c`) ⇒ nadie contesta el CMP `0x66DE44` (`0x9502 ==
0xF000`) y el tick no rearma: una toma por pulso. La `0x109` sigue sin productor de 1 (`PrmNumber(0)` en los cinco
publicadores; puerta parcheada `0x67DC7E`) y en la cámara `NO_VERIFICADO`. Herramientas: ventanas del daemon, `--acelera`
y `--arma-tras-pulso` en `scripts/g57/serie_435.py` (con pruebas en `tests/g57/test_serie_435.py`, 103 en verde), nota 19
en `scripts/emu_pruebas/README.md`. Divergencia **D-43ao**; pendiente FOCUS-BRACKET-ORDEN-750A.
[Informe](../reports/focus-bracket-consumidor-750a-20261212.md).

Próximo paso exacto: pedir a la cámara (solo lectura) `sha256sum /usr/lib/libsdcom.so /usr/lib/libScalarDaemon.so` y una
traza de la cola OSAL `0x7A0020` (o del mensaje con el campo `0x9502`) durante una toma con Focus Bracket = 3 y paso
Grueso; con ese remitente, modelar el que contesta como palanca apagada por omisión y repetir
`serie_435.py --arma --ventanas emisor_0x67b4b0,puerta_0x67dbf0,cueva_0x264ed8,tick_0x67e2e0 --arma-tras-pulso`.

## E1 cerrado en QEMU para la 4.35 — el corte durante la instalación deja bucle (09-12-2026)

Medido con `scripts/emu_pruebas/corte_escalera.py` (**nuevo**: varios cortes por instalación, `stop` → copia de la NAND →
`cont`, con la pausa descontada del reloj): en la 4.35 (`1aafcfbf…`, instalación de 1361 s) un corte a **20 s** del `Done`
deja `nflasha5` en `prof`/`0x800523a4` y uno a **45 s** en `prof`/`0x800523ac` (1372 secciones); los **6** fríos siguientes
(3 + 3, con el interruptor entre medias) arrancan aparcados (`prof` + `RMEM#0`, `CPUs parked`), **no sellan**
(`sellada: false`), **no apagan** (`apaga: false`) y no mueven el sector 0 — el mismo E1 de la 4.34, sin depender del
peldaño. La receta `invl` (262 144 B, md5 `d8ab2402…`) sella en **111,3 s** (corte de 20 s) y **111,6 s** (45 s) y deja
`WBI1`/`0x800523bc`. La cabecera `prof` ya está escrita a los 20 s, 0,5 s antes del primer `OFF_BY_BIS`. La ventana «sana»
tras el `Done` queda **NO_VERIFICADA** (harían falta cortes a 0–15 s, otra instalación). `recupera_escalera_emu.py` avisa
ahora si la carpeta de `--salida` no cabe en un socket `AF_UNIX` (fallaba **después** de escribir `invl`).
`tests/knowledge`: 76 pasan y 3 rojos **previos** (idénticos con los tres `.md` restaurados de HEAD).
[Informe](../reports/emu435-e1-corte-instalacion-20261209.md).

Próximo paso exacto: leer el **sector 0 de `nflasha5`** de la cámara con `scripts/cam/reinicia_escalera.py <repo>
<firmware.tar|.dat> --solo-leer` (solo lectura, sin SWD) y, si dice `prof`, cerrar `EMU-434-E1-ESCALERA` con
`reinicia_escalera.py` sin `--solo-leer` + no tocar la cámara ≥5 min con la batería llena.

## Sesión L (13-12-2026) — el eje ISO de la AE: del código de índice al `Sv`, y la serie de 12 puntos

**Bytes (sin cámara).** El ISO de `av-cam` es un código 0…0x2C en la tabla `0x43BC48E0` (`0x0B` = 100, `0x23` = 25 600 en
`0x43BC496C` = `00 64 00 00`) y **sólo** la indexa el escritor de EXIF (`0x437B4048  ldr.w r6,[r3,r0,lsl #2]`, base
`0x437B404A + 0x410896`). El código vivo está en el global `0x44000418` (`0x0B` en la imagen) y lo convierte `0x43B074E4` con
`Sv = ((0x3B − c) << 8)/3`; la decisión recibe un ISO fijo por `[0x43EA6AD4+0x31]`/`[+0x0C]` (`0x437B074A`/`0x437B0750`) y su
ventana de ISO es `[0x801,0x1800]` (`0x4383C7A8`/`0x4383C7C4`). **Corrección:** el `Sv` del par es `out[3]` → `[0x43EA5B4C+0xDE]`
y su complemento `out[2]` → `[+0xEC]`; `[+0x76]` es `out[1]` y la decisión lo escribe **siempre 0** (`0x437B07DC`/`0x437B07E4`),
así que el «el modelo deja `Sv = 0`» de la sesión G era el campo equivocado. Extractor:
`scripts/rea_tanda20261212/iso_sv_eje.py` → `build/emu435/aeiso/re/{iso_sv_eje.json,desensamblado.txt}`.

**Modelo.** Parche **210** (`cxd90014-opd.iso-codigo`, apagado por omisión con `0xFFFFFFFF`): escribe el código en `0x44000418`,
pone la rama «ISO fijo» de la decisión y suma `0x1000 − Sv` al presupuesto de luz servido (esta última, **inferencia**
declarada: en `av-cam` no hay código que compense el `Tv` con el ISO fijo). D-43aw.

**Medido.** 12 puntos, un arranque por punto, NAND 4.34 (`build/emu434/aeiso/serie-arranques/`): **12/12 COINCIDE** con
`max(L,Tv)` y el techo de ISO — `tenue 1/125` = `0x16F7` con +6,33 EV de ISO (0x654, ISO 8 034) y `Ev100` de la escena; ISO
fijo 25 600 = `Sv 0x801` (25 530) con `Tv = 0x18A4` en tenue y `0x1BF7` en clara (sobrexpone 1,91 EV, el límite de 1/4000);
`tenue 1/1000` suelta el suelo con la cueva 4.34 (E2). 2 puntos en la NAND 4.35 (`build/emu434/aeiso435/`): el suelo manda y
**subexpone 1,33 EV**. Informe `reports/ae-eje-iso-20261213.md`.

**Validación.** `pytest tests/emu tests/g57` → **258 pasan, 3 saltados** (11 nuevos en `tests/emu/test_ae_iso_eje.py`);
`ruff check` limpio en los cuatro ficheros tocados; `-device cxd90014-opd,help` lista `iso-codigo`; 0 `Blocked re-entrant IO`;
QEMU apagado al terminar. Commits locales `camara-integrado` 8e0268ee · `auditoria-427-codex` b29f1e6a (sin push).

**Próximo paso exacto:** pedir a la cámara (solo lectura) 1 B en la VA `0x44000418` y 3 B en `0x43EA6AD4+0x31/+0x0C` con ISO AUTO
y con ISO fijo 25 600 (`reports/pedido-datos-camara-20261212.md` §6); si coinciden con lo que escribe la palanca 210, quitar la
palanca y dejar el eje como camino del invitado, y cerrar `AE-EMU-ISO`.

## Sesión M (14-12-2026) — el Backup del invitado: la copia sí es el fichero, el corte es el campo `[+0x19c]`

**Hecho.** (a) La pregunta «¿qué lee el invitado: `/setting/Backup.bin` por FAT o una copia que publica el
sub-micro?» queda contestada en bytes: la copia de RAM de `0x82EC0000` la deja **Loader3** (en el modelo,
`stage 1` del invitado, `a6kcopy -backup`) y es **byte a byte el fichero** a los 2,39-2,51 s del arranque en
frío (0 diferencias en 852 647 B, `ck == suma` `0x0575562e`), sin que la WBI la pise (fuera de sus 1 033
secciones, en la lista `keep` del descriptor `A6KW`). (b) El hueco de **D-43az** era otro: la **reanudación
caliente** salta `stage 1` y nadie refresca la copia. (c) **D-43bb** nuevo: `qom-set /machine backup` solo
escribía 1 B y el tick `0x010708FF` mide 4. (d) Parche **`211`** del motor: escritura de 1/2/4/8 B con el
tamaño comprobado contra la tabla, `qom-get /machine backup` que informa `ck`/`suma`/`ok|stale`, y
`-M ...,backup-carga=RUTA` que hace la copia de Loader3 en cada encendido (frío y caliente); las dos palancas
apagadas por omisión. (e) El límite de la fila 15 **no** es la lectura ni la palanca: en `r1` (seis ventanas,
pantalla a los 57,6 s, `107010E=00`) la puerta hace 8 búsquedas, `0x67DD3A` 5, `0x67DE2A` 0, `0x66DE44` 0 y el
tick 0; 1 JPEG a los 2,0 s y `tramas_1d` 0. Las dos funciones que escriben `[+0x19c]` (`0x688684` desde
`0x68b608`, `0x6899dc` desde `0x68a114`) no están en el `tbh` de `0x69C608`.

**Probado.** Siete arranques de la máquina completa (`build/emu435/autodisp/probe/{p1,p2,p3,p4,p6,p7,q4}`) y la
corrida del arnés `build/emu435/autodisp/r1`, una QEMU a la vez con `pesado.sh -m 4G`; `probe/q4`: la escritura
de 1 B sobre el ajuste de 4 B **falla** («el tamaño no es el de la tabla») y la de 4 B se escribe y se lee de
vuelta; con `backup-carga` la copia está a los 0,8 s y sin ella a los 2,4 s. `pytest tests/g57 tests/emu` →
**282 pasan, 3 saltados** con `tests/emu` sola verde (146) y **3 fallos preexistentes** al juntar las dos
carpetas (`test_camara.py::test_listo_*`, contaminación de `sys.modules['camara']`; medido también sin mis
cambios en g57: entonces 4 fallos); `ruff check` limpio. `tests/knowledge` con los 3 fallos ya anotados en
`KNOWLEDGE-S164-HASH`.

**Bloqueado.** La fila 15 sigue **`DIFIERE`** con causa **`ejecución`**: falta la traza de la cámara de
`0x688684`/`[+0x19c]` al pulsar. Y `EMU-PILA-211`: la pila no se puede reconstruir desde `28455f9` (204 llega
ya aplicado, 208 trae `+++ hw/arm/…` sin `b/`).

**Próximo paso exacto:** pedir a la cámara (solo lectura, con `0x107010E` conocido) el valor de `[+0x19c]` del
objeto de `libObj` y si `0x688684` se ejecuta al pulsar (`reports/pedido-datos-camara-20261212.md` §7); con eso,
o se reproduce la condición en QEMU y se mide la serie de 10 s / 2 s / 3 s, o se cierra la fila como `EXPLICADO`.

## Auditoría final del objetivo maestro (15-12-2026; reloj de la máquina, 10-12-2026)

**Hecho.** Auditoría independiente de la matriz de fidelidad de 20 filas, los datos pedidos a la cámara, el paquete
CFW 4.35, el humo y el árbol, sin fiarse de ningún informe: se abrieron las rutas citadas y se repitieron las
medidas decisivas. Informe en `reports/auditoria-final-fidelidad-20261215.md` (tabla por requisito y por fila).

**Probado.** `0 DIFIERE` en 20 filas (12 `IDÉNTICO`, 6 `EXPLICADO`, 2 `NO_VERIFICADO`) **pero 5 filas no se
sostienen**: la 1 cita dos rutas inexistentes (`tests/emu/test_arranque_frio.py`, el volcado `20261130-420-instalacion`,
que solo está en el repo canónico) y omite que su `bt.txt` **sí** trae `add_off_factor: 0x1d`; la 6 atribuye a
`docs/capture-pipeline.md` un handshake que ese documento no contiene; la 13 y la 14 citan `serie435q` y `ack753f-e`,
que dan `n_jpegs 0`/`s2req 0`; la 19 es `NO_VERIFICADO` **sin** orden de lectura en `pedido-datos`. Reejecutado:
`ack_753f.py` `ok` (caso 22, `0x1200F017`), ISO `0x43BC496C` = `00 64 00 00` (25 600), tope de Tv en bytes
(`0x4354468A/8E`, `bhi` en `0x4354469A`), §5 en bytes del `upm.ko` (`0x92015A`/`0x920168`/`0x920150`), cadena del
autodisparador **76/76** con el JSON regenerado idéntico (`git status` limpio). CFW: `1aafcfbf…`, `.dat` = `.tar`,
`verifica_cfw428.py` con `--funciones film,exfine,fb,minss,nr,pp --reconstruye --dat` → **40/40 sin falsas,
`reconstruye.distintos: []`** y el JSON **idéntico** al versionado (0 claves distintas); con la invocación corta da
`avcam.bytes_en_paquete: false` porque el paquete lleva Min.SS (`0x437B0754`). Instalación sellada en
`build/emu435/{usb2,ruta109c}/instala.json`. Los tres arreglos (Min.SS sin guardián, puerta `0x67DC7E`, base de la
cueva) con **la prueba en rojo al revertirlos**, medido en la copia `/tmp/a6000-revert` (2, 2 y 1 fallos). Humo de 5
bloques: dos corridas, `ok: true`, `fallo_en: []`, 805 s la primera; `humo-referencia.json` intacto.

**Bloqueado / abierto.** `AUD-FID-MATRIZ` (corregir las cinco filas y añadir las dos órdenes de lectura que faltan) y
`CFW-435-VERIFICA-FLAGS` (documentar la invocación completa del verificador) en `docs/PENDIENTES.md`. El objetivo
maestro **no** está en `PENDIENTES` ni en `STATE` más que por estas dos filas y la sección nueva.

**Próximo paso exacto:** reescribir las filas 1, 6, 13, 14 y 19 de `reports/fidelidad-emulador-cfw-20261212.md` con
las rutas que esta auditoría verificó (fila 1 → `reports/evidence/desqueeze-auto-20261204/frio-klog.txt:355`; fila 6 →
el bloque `focus` del humo; filas 13 y 14 → `build/emu435/autodisp/a3/serie.json` o el humo), añadir a
`reports/pedido-datos-camara-20261212.md` la lectura de los 62 ids de la `ParamList` con los contadores de
`0x69A204`/`0x691A10`/`0x6922A8` y la orden de solo lectura de la carga USB, y dejar la matriz sin `NO_VERIFICADO`
sin orden.

## Corrección de la matriz de fidelidad contra la auditoría (10-12-2026, reloj de la máquina)

**Hecho.** Las cinco filas que la auditoría tumbó, corregidas con el artefacto que sí las sostiene, y D-1…D-15
atendidas: fila 1 (frío real de la cámara en `analysis/camera-dumps/20261128-409-memclr/klog.txt:182` y del emulador en
`reports/evidence/desqueeze-auto-20261204/frio-klog.txt:355`; el `add_off_factor: 0x1d` de la cadena de la cámara queda
escrito como `OFF_BY_CEC_STB` que el modelo no genera, y se retira la afirmación contraria), fila 6 (handshake de
`docs/capture/e26-r91-comparativa-informes-externos.md:86-89` medido en `build/emu435/serie-usb2/vm/qemu.log:81-94`),
fila 13 (`build/emu435/palanca2/serie.json`: `0x107020E=01`, puerta armada, 1 `S2REQ`, 1 JPEG; se explica por qué
`serie435q` no vale), fila 14 (mismo artefacto para «un pulso = una toma»; `ack753f-e` marcado como no válido y §1 del
pedido reescrito para pedir los **62 ids** de la `ParamList`, cuál es el primero ausente y los contadores de
`0x69A204`/`0x691A10`/`0x6922A8`), fila 19 (§8 nuevo del pedido: corriente con medidor USB, `0x20002af9..ab`, registros
del OZ8072 y `ulog`; la fila sigue `NO_VERIFICADO` citándolo). Ruta de la medida del emulador añadida a las ocho filas
que no la tenían (3, 7, 8, 9, 12, 18, 19, 20). Filas 12 (11 vs 2 estados), 4 (1361,3 s donde están y `instala.jsonl` de
1657 s), 15 (dos pulsos de `m3`) y 18 (se retira la mitad sin artefacto) ajustadas.

**Probado.** Verificador repetido en un proceso aparte: la corta → rc 1, `todo_ok: false`, `avcam.bytes_en_el_paquete:
false`, `parches.fb 158`; la larga (`--funciones film,exfine,fb,minss,nr,pp --reconstruye --dat …`) → rc 0,
**40 booleanas de primer nivel y 0 falsas**, `reconstruye.iguales: true` (33 ficheros), `reconstruye.distintos: []`,
`dat.miembros 106`, `dat.igual_al_tar: true`, y **0 claves distintas** frente a `build/cfw435/verifica-435.json`.
Comprobación de rutas de la matriz: 70 distintas, 68 existen tal cual (las dos restantes son la prueba que se cita como
inexistente y un documento del repo de auditoría). `tests/knowledge`: **3 fallos, 76 pasan**, los mismos tres previos.
`knowledge/CURRENT.md` recortado de 238 a **127 líneas** sin perder el contexto. `export_corrections.py` con desempate
estable (D-15). No se arrancó QEMU, no se tocó la cámara, no hubo push.

**Bloqueado / abierto.** Fila 14 y fila 19 siguen `NO_VERIFICADO` **con orden** (pedido §1 y §8): son datos de
ejecución/hardware que solo se cierran en la cámara, con autorización expresa.

**Próximo paso exacto:** con autorización del usuario, ejecutar en la cámara la orden §1 de
`reports/pedido-datos-camara-20261212.md` (volcado de la `ParamList` para `0x1200F001..0x1200F03E` con `Focus Bracket =
3`: anotar presente/ausente y el primer ausente, más los tres contadores) y la §8 (medidor USB apagada vs encendida y los
3 B de `0x20002af9..ab`). Con el primero ausente de §1 se cierra la fila 14 sin tocar el CFW; con §8, la fila 19 pasa a
`EXPLICADO` o a `DIFIERE`.
### 07-12-2026 — revisión del cierre de emu-fidelidad (D-33, `184`)

Las corridas de D-33 cancelaban el asistente de fecha; las «sin diálogo» eran pantallas negras y el conteo de
`SSBOOT` en la NAND cruda caía dentro de las WBI comprimidas. Con el asistente completo el modelo seguía en
`DATE[1]` tras poner la hora: parche `188-rtc-hora-puesta.patch` (baja `rtc_lost` al escribir la hora y reescribe
`0x800210E4` tras cada restauración); palanca off/on con `DATE[2]` y sin aviso (`runs/d33-fix`, `d33-fix2`). En frío
con `rtc-persist` el invitado pide apagarse → C-22. `184`: `do_ldec` con el reparto de planos; la parada es la etapa 1,
que no abre `av-cam.bin` de `dnflasha3` (1 `ldec` frente a 801-835) → EMU-FID-NAND184-LDEC. §17.9.

### 07-12-2026 — D-33 en frío con la cadena entera, la pila final y una NAND de referencia

La NAND de referencia de las pruebas estaba en `runs/esc-usb/escalera.nand`, la sellada **antes** de `184`:
el modelo ya no la abre y doce scripts la seguían tomando por defecto. La ruta vive ahora en
`completa.SELLADA_NAND` (`runs/esc184/escalera.nand`) con `completa.nand_sellada()`, que falla diciendo qué
falta y cómo regenerarla; `tests/emu/test_nand_sellada_unica.py` impide que vuelva escrita a mano.
`prueba_d33_intro.py` sin `--solo-dos` sobre esa NAND (`runs/d33-final`) hace los cuatro tiempos —aviso,
asistente, apagado limpio (`OFF_BY_KEY`), caliente con `DATE[2]` y segundo apagado— y el frío a 45,1 s sale
sin aviso, sin pantalla negra, `apo []` y foto 6000×4000 con la fecha del arranque 1. Control de CFW nuevo:
`runs/d33-control` (NAND sellada con `184`, sin `rtc-persist`) pide la fecha a los 20,1 s. Dos trampas del
arnés quedaron medidas y arregladas: tras «PlayMemories» el invitado se suspende y la palanca de 300 ms se
pierde (`Sesion.apaga` mantiene 600 ms y reintenta) y el frío tras un ciclo en caliente tarda más de 45 s en
pintar (la espera es adaptativa hasta 80 s). §17.10.

### 07-12-2026 — registro al día, SD de la cámara y el error de temperatura del imager

§17.11. Cinco fichas cerradas con evidencia que ya estaba (D-15, D-16, D-17, D-19, D-28), D-18 acotada y
`113-nand-devinfo-defecto-escalera` fuera de la pila (medido: la pila sin él da el mismo `sony_a6000.c`; el
control `runs/esc-sin113` instaló por USB pero no encadenó la escalera). La SD pasa a ser la de la cámara
(31 374 336 KiB, SDHC, clase 0x8401 por capacidad) con imagen dispersa de 73 MiB y el parche
`189-sd-capacidad-de-la-camara` (QEMU exigía potencia de 2); verificado con arranque, foto 6000×4000 y
aceptación de 12 verdes y 0 rojos (`runs/sd-camara`, `build-acept-sd`). La temperatura del imager queda
medida pero sin causa: 60 errores/min, 0 `unimp` y 0 transferencias P2S (`runs/imp-temp`, `runs/imp-p2s`);
ficha `EMU-FID-TEMP-IMAGER` (`NO_VERIFICADO`) y dato de cámara C-23.

### 07-12-2026 (tarde) — la temperatura del imager: causa medida en vivo y arreglo

§17.11 (c). La implementación de `GetImagerTemperature` es `0x435434A8` (slot `0x6C` de la vtable
`0x43FCC090`) y lee el **ADC de la unidad 1, canal 11** (`u16` de PA `0xF2407040`) para invertir una NTC
con las constantes de su literal pool (3.1 V, 1023 cuentas, 4700 Ω, 10 kΩ, β = 3380 K). Medido con gdb
sobre la máquina en marcha (`runs/temp-gdb3/gdb.txt`): `x = 1023`, `a = 1`, `b = 11` y `0xF2407040 = 0x03FF`;
con 1023 cuentas el divisor `3.1 - x*3.1/1023` se anula y la función devuelve el código 5 con `*out = 0`
— de ahí el error de una vez por segundo. El parche `190-termistor-imager-adc` pone 655 cuentas (0x028F,
el código vivo del termistor en `upm.data` del 06-12, el mismo que usa `186` para la caja) = 29.8 °C:
**0 errores en 120 s** con la pantalla de disparo y foto en **0.51 s** (`runs/temp-verifica`), con
regresión en `tests/emu/test_temperatura_imager.py`. D-34 cerrada; de C-23 solo queda el número exacto,
que solo puede leer la cámara (`u16` en PA `0xF2407040`).

### 07-12-2026 (tarde, 2) — la escalera por USB, dos veces desde cero; D-12 cerrada

§17.11 (d). `runs/esc-h1` y `runs/esc-h2` repiten la escalera por USB desde cero con el binario de HEAD (el
que ya no lleva `113-nand-devinfo-defecto-escalera`): las dos instalan al 100 % y sellan con el devinfo de
la cámara (`sellada: true`, cinco pasos, `SSBI Create Completed!`), con lo que el parche queda fuera de la
pila sin coste y `runs/esc-sin113` pasa a caso aislado: su encendido en frío tras instalar se quedó en
`stage 1 (loader)` sin escribir nada en 5 min (`vm/qemu.log`, `avance.json` con una sola fila y `klog: 0`) y
el arnés lo terminó → **D-35 (ABIERTA)**, 1 de cada 4 encendidos, sin causa medida. El primer intento de
`esc-h1` se cayó con `Device detached` y lo salvó `instala_usb_reintentos`. De paso **D-12 cerrada**: la NAND
del CFW 4.28 provisionada desde el PC arranca con esta pila (`stage 2`, `klog` 1 577, `init: sí`, `ulog` 321
con `[CAMERA_MAIN_SYNC]` a los 109 s, `runs/d12-cfw428/arranque.log`).

### 07-12-2026 (noche) — §17.12: valor provisional, mapa del ADC, aceptación y D-35/D-36

D-34 pasa a «causa cerrada, valor provisional» (655 es el código del termistor de caja; lo sustituirá
`EMU-FID-TEMP-IMAGER-VALOR`) y el test lo exige. Barrido de constantes sobre 63 `.ko`, `vmlinux.bin` y
`av-cam.bin`: solo `av-cam.bin` toca el ADC; unidad 1 canal 11 = temperatura del imager, unidad 0 canales
6-7 = postura, teclas en unidad 1 canales 0-4 y unidad 0 canal 0, dial 1.2/1.3; 655 no cae en banda de
tecla. La aceptación completa con `190` (dos pasadas) sigue en `NO LISTO` por un motivo ajeno al modelo:
el disparador no escribe JPEG ni con ni sin `190`, ni con la tarjeta de la cámara ni con una vacía
(invitado en reposo `0x40049e9c`, `ulog` 250-324) → **D-36 (ABIERTA)**; de paso, dos averías del arnés
(foto por nombre+tamaño y `despierta()` con brillo/PC/klog). D-35: **8 arranques en frío, 0 atascos** con
el detector corregido (LD3, no `stage 2`).

### 07-12-2026 (noche, 2) — D-36 acotada: la tarjeta de la cámara, y dos falsos positivos de la foto

El detector de fotos era falso por dos vías: la tarjeta de la cámara ya trae `DCIM/10040101/DSC04308.JPG` y el
JPEG del invitado la sobrescribe **con el mismo nombre y el mismo tamaño** (relleno a 32 768, D-27). Ahora
`sd_fotos` va por contenido (sha256) y `foto_valida` exige >1 s. Biseo con el detector nuevo sobre copias de
`runs/esc184/escalera.nand`: con tarjeta de **4 GiB** (SDSC) la foto sale en 64-88 s con y sin `190`
(`runs/bis-d-actual-4gb`, `runs/bis-c-sin190-4gb`); con la de la cámara (30 GiB, **CSD v2/SDHC**) no sale y la
traza `sdcard_*` **no registra un solo CMD24/CMD25** (`runs/bis-b-camara-traza`). Descartados `190`, la deriva
de la NAND (la sellada no cambia) y el FAT (BPB sano en las dos). D-36 queda **ACOTADA** con el siguiente paso
(qué campo del CSD/OCR/SCR lee el driver) y las verificaciones de D-04 (`runs/sd-camara`), D-34
(`runs/temp-verifica`) y la aceptación `build-acept-sd` quedan marcadas para repetir (`EMU-FID-RE-VERIF`).

### 07-12-2026 (noche, 3) — D-36 cerrada: el índice de la tarjeta; aceptación sin rojos

La causa del «el disparador no escribe» era el **índice de imágenes de la tarjeta**: con la de la cámara
(CSD v2, 30 GiB) el invitado se pasa más de 180 s construyéndolo y hasta la pantalla de disparo `spc` no
hace nada; con 300 s de espera la foto sale a los 16,0 s de pulsar (`runs/bis-e-camara-largo`). El defecto
de `aceptar.py`/`completa.prueba` pasa a 300 s. Con el detector por contenido (`sd_fotos` sha256) y
`foto_valida` (>1 s), la aceptación completa con la pila actual y la tarjeta de la cámara da **14 pasos en
verde y 0 rojos** (`runs/acept-190d`: `foto` = `DSC04309.JPG`, `cola`, `fn`, `menu`, `apagado`), con solo
tres bloqueados ajenos al modelo (`arranque_frio` opt-in, `verifica` sin la referencia 3.80 y `funcion_pp`
por D-08).

### 07-12-2026 (noche, 4) — D-36 reabierta: la foto tarda 64 s

La aceptación de `runs/acept-190d` se dio por buena con 300 s de espera y eso escondía el rojo. Medido con
copias de la NAND sellada y el detector por contenido: la foto tarda **64,2 s** con la tarjeta de la cámara,
**64,4 s** con 4 GiB y **64,1 s** con la tarjeta sin las fotos del volcado, y la pantalla de disparo no se
estabiliza en 420 s; `runs/d33-final` (pila `86231875`) daba 45 s y **3,2 s**. Descartados el tamaño de la
tarjeta, la foto de la plantilla de C-08 y el parche `190`. La traza `sdcard_*` de una corrida completa solo
tiene 33 CMD18 / 2 CMD17 y ningún CMD24/25 → no es I/O de tarjeta: el tiempo va en CPU del invitado con
`zma0: job #N`. Esperas de vuelta a 180 s/150 s, `sd_crea` sin las fotos del volcado, y
`tests/emu/test_tiempos_camara.py` (≤60 s / ≤3 s, opt-in `A6K_TIEMPOS`) que hoy sale rojo. §17.13.

### 07-12-2026 (noche, 5) — D-36: los 64 s no eran de la foto

Comprobado byte a byte: el `DSC03046.JPG` de `runs/d33-final` está **completo** (EOI en 708 710 de 819 200 B), así que
sus 3,2 s son una foto entera. Los «64 s» de `runs/{t-camara-hoy,t-4gb-hoy,t-camara-sin-foto}` salieron de medir con
`completa.listo`, que pulsa «Intro» y deja la cámara en el **ajuste de fecha** (`t_pantalla_s=None` en las tres;
`runs/causa64c`: `dlg.png` idéntico durante 10 min y QEMU al 53 % de CPU). Con el camino de la aceptación
(`runs/t-ok-camara`): userland 7,4 s, pantalla 86,2 s con los cuatro diálogos de primera vez, y el primer disparo tras
reposo se pierde. La aceptación con la espera original (`runs/acept-190e`) deja foto, cola, menú y apagado en verde.
`completa.tiempos_arranque` mide ya por el camino de la aceptación. Queda de D-36: cuánto de los 86 s son diálogos
(d33-final, sin ellos: 45 s) y la tecla perdida.

**Corrección de la entrada anterior (23:10).** No se puede afirmar que la foto sea rápida: con el camino de la
aceptación (`camara.listo`) la pantalla llega a los 86-96 s con 4 y 2 diálogos, los **mismos dos diálogos vuelven en el
segundo arranque** sobre la misma copia (`runs/d36-dos`: 7,0 s/95,0 s y 8,0 s/95,8 s) y el disparo no deja JPEG ni en
60 s ni en 3×30 s. Lo que sí queda medido es que los «64 s» anteriores no se tomaron sobre una pantalla confirmada. El
único cierre verde de foto es el de la aceptación (`runs/acept-190e`), con sus reintentos de 60 s.

### 07-12-2026 (noche, 6) — D-36: no era tiempo, era el aviso de fecha

Premisas corregidas por el usuario: `runs/d33-final` **sí** usó la misma NAND (`runs/esc184/escalera.nand`, vía
`nand_sellada()` desde `43cdfb67`), así que sus 45 s / 3,2 s son la referencia con 184; y el aviso de
área/fecha/hora en cada arranque **es fiel** (los arneses arrancan sin `rtc-persist` ni `submicro-mem`, como una
cámara recién instalada), y con el aviso el disparador no hace nada (D-28).

Creada la maestra «cámara en uso» `runs/esc184/perfil-camara/` (perfil.nand + reloj.bin, solo lectura) y en
`completa.py` `perfil_camara()` / `copia_perfil()` / `tiempos_arranque("perfil", …)` con `rtc-persist` +
`submicro-mem`. Medido en frío, con `sd_fotos` por sha256 y >1 s: pantalla **18-49 s** y foto **3,5-4,5 s** con
`86231875`, con `189` y con HEAD, y lo mismo con 4 GiB que con la tarjeta de la cámara (`runs/a*`, `runs/e*`,
`runs/d*`, `runs/f-sin190-camara`). No hay regresión de 20×: los «64 s» eran el aviso. Queda una tecla perdida
intermitente: 2 de 7 corridas sin JPEG (`runs/d-head-camara`, `runs/f-sin190-camara`), que es lo único que le
queda a D-36.

### 08-12-2026 — D-36 cerrada; el vigilante (D-37) era lo que se comía los disparos

Bucle de 8 arranques en frío sobre copias de `runs/esc184/perfil-camara` (dos QEMU, tarjeta de la cámara):
8/8 pantalla de disparo en 22-41 s y foto al primer intento en 3,6-4,4 s (`runs/d36-bucle/bucle.json`). Los dos
«sin JPEG» del 07-12 tienen `watchdog expired` en la ventana del disparo; 24 de 222 `qemu.log` de `runs/` lo tienen
→ D-37 / `EMU-FID-WDT`. Aceptación sobre el perfil `runs/acept-perfil`: 14 PASS, 0 FAIL (bloqueados los tres de
siempre). `EMU-FID-RE-VERIF` cerrado con `runs/reverif-perfil` (D-34: 0 errores; D-04: foto 6000×4000 en 4,0 s).


### 08-12-2026 — TAREA 0: la pila vuelve a terminar en 190

Los parches `191-hwtimer-tiempo-de-chip.patch` y `192-tlbi-rango-una-vez.patch` **no sirven**: en
`runs/d37-ablacion` el modelo base, el que lleva el 191 y el que lleva 191+192 reinician igual, unos 3 de
cada 8 arranques. Se han ido a `scripts/emu/maquina/experimental/` con la nota de lo medido, fuera de
`orden.txt`, sin sus marcas `.aplicado-19*`, sin `tests/emu/test_hwtimer_tiempo_de_chip.py` y con
`tests/emu/test_ui_pinta.py` otra vez en «190 el último». El árbol de QEMU se revirtió a mano (los dos
parches en reversa) y se recompiló: `qemu/build/qemu-system-arm` del 08-12 01:25.

Se conserva `completa.arranques_perfil(n, raiz, hilos)`: N arranques del perfil «cámara en uso» con
pantalla confirmada, foto por sha256 (`foto_valida`) y conteo de `watchdog expired`, con test de fuente.
Medido con el binario limpio: `runs/d37-base` (2 arranques con hilos=1) deja 2 sin pantalla, uno de ellos con
3 reinicios del vigilante — es D-37, no la pila.

### 08-12-2026 — el paso `verifica` de la aceptación mide: la base 3.80 se rehace del 3.38

`aceptar.py` bloqueaba `verifica` porque falta `analysis/gui/g22/base-380.tar`. No falta código: falta el tar
(no está en ningún disco; los dos worktrees solo tenían un symlink roto) y su generador ya existía
(`scripts/g22/build_base_tar.py`), pero leía los artefactos del 3.38 solo del árbol y estos viven en
`sony-a6000-electronic-shutter/analysis/e25-27/artifacts-338`. Hecho: `build_base_tar.py --desde DIR`,
`scripts/gui/base_380.py` (resuelve por sha256, rehace en 9 s, comprueba la huella y da la ruta exacta cuando no
puede), `verifica` rehace la base en vez de bloquearse, `aceptar.py --funciones` (G125: el 4.28 lleva `minss`) y
`tests/emu/test_verifica_base_380.py` (4). Medido sin QEMU: `verifica` PASS y `todo_ok: true` sobre
`work/camara-integrado/build/cfw428-listo2/firmware.tar`, y `bionz_de(film,pp,exfine,nr,fb,minss)` sobre la base
rehecha == el `av-cam` del paquete, 0 de 11 427 236 bytes distintos. `tests/emu`: 159 passed, 18 skipped.
Informe §17.15, ficha `EMU-FID-BASE-380`. Próximo paso exacto: que la build escriba su `--funciones` en el
`container.json` y `aceptar.py` lo lea de ahí, para no tener que pasarlo a mano.

### 08-12-2026 (2) — el juego de funciones de `verifica` sale del paquete, no de una bandera

El paso quedaba **rojo por defecto**: `verifica_cfw428` compara el `av-cam` con la pila de `--funciones` y el 4.28
entregado lleva `minss`, así que `avcam.bytes_en_el_paquete` fallaba por 149 B salvo que alguien pasara la bandera.
Hecho: `aceptar._juego_de(paquete)` lo lee del `container.json` de la build (que ahora escriben
`build_package_nflasha15` con `funciones=`; le pasan el suyo `build_cfw_film`, `build_cfw_completo` y
`construye_cfw428_fb`, y solo se acepta si el `tar_sha256` coincide con el paquete) y, si no lo trae, del 4.28
entregado (`FUNCIONES_428` = `film,pp,exfine,nr,fb,minss`); el paso deja `funciones` y `funciones_de` en el JSON y
`--funciones` queda solo para forzar. Medido sin QEMU: `aceptar.py --solo-offline … --paquete
…/cfw428-listo2/package-4.28/firmware_packed.dat --json` **sin banderas** → `verifica` `{"ok": true, "detalle": "36
comprobaciones, todo_ok"}`. Regresión: `tests/emu/test_verifica_funciones.py` (4 + 1 opt-in). Ficha
`EMU-FID-VERIF-FUNCIONES`, informe §17.15(d). Próximo paso exacto: cuando se reconstruya el 4.28, comprobar que su
`container.json` trae `funciones` y que `funciones_de` dice de ahí.



### 08-12-2026 (02:15) — la palanca del vigilante (193) sale de la pila

`193-vigilante-pausa-y-tic-sin-atender.patch` es de depuración («sin subir»): pasa a
`scripts/emu/maquina/experimental/` con la nota de cómo se aplica y qué se midió con ella, `orden.txt` termina otra
vez en 190 y el árbol de QEMU se revirtió (compilado 02:13). D-37 sigue cerrada como NO_DIVERGENCIA con la causa en
`runs/d37-repro.out` (8 de 16 reinicios, 500 ms tras el último, CPSR.I=1 en `errind_delay`) y el disparador en el
oops del invitado (`PC is at 0x43a3aa5a`), que pasa a `EMU-FID-LIRO-OOPS`.

### 08-12-2026 (03:00) — EMU-FID-LIRO-OOPS: la trampa de `0x43a3aa5a` es un `0/0`, no un NULL del modelo

Medido en bytes y con gdb (una sesión REA abierta y cerrada; las conclusiones salen de bytes + gdb):
`0x43a3aa5a` es `strb r3,[r3]` con `r3` recién puesto a cero por `movs r3,#0` en `0x43a3aa58`, fichero
**`0x4F9A58`** con la base buena de LIRO **`0x43541000`** (el `0x4FAA5A` del encargo es una página más
allá). Los 30 bytes son idénticos en el `av-cam` de A6000/A7S/A6300 → rutina de pánico de Sony. Se entra
por el stub `0x43a3aa62` (de ahí el `LR = 0x43a3aa69` de **todos** los oops de la familia) y las únicas
referencias a ese stub son las rutas de divisor cero de `__aeabi_uidiv` (`0x4355faf0`) y `__aeabi_idiv`
(`0x4355fd6e`), que **sólo matan con 0/0**. Dos sitios vivos: `0x43b28e08` (`FUN_43b28d88`) y
`0x4379c1d8` (`FUN_4379bb90`, productor YC/VD). El registro (`X = 0x43f7f5ee`, gemelo `0x43f7f5c6`,
bandera `0x43fa28a6`) está **todo a cero** y un watchpoint de escritura salta **una sola vez**, en el
`memcpy` del `cp_backup` de `liro resume` (`pc=0x4017c518`): el cero viene del WBI, no de un dispositivo.
Cambio de código: `completa.TRAMPA_DIV0`, `oops_pc()` y `arranques_perfil()[oops_pc|oops_trampa]` +
`tests/emu/test_liro_oops_div0.py` (falla antes). Cierre: **8 de 16** reinicios, 6 oops y los 6 de la
trampa, 14 con foto (`runs/liro-oops-16.out`) — el criterio de 0 reinicios **no** se alcanza y el arreglo
pasa a `EMU-FID-LIRO-WBI` con tres medidas exactas escritas. §17.17.

### 08-12-2026 (03:20) — aceptación completa sobre el perfil sin rojos y tres corridas de tiempos seguidas

Rama `cfw/emu-fidelidad`, pila hasta `190`, `A6000_COMPLETO=~/.cache/a6000-emu/emu-fidelidad`. La orden del
encargo entera (offline + máquina + `primera_vez`) sobre `runs/esc184/escalera.nand` y copias de
`runs/esc184/perfil-camara`, con el `.dat` de `cfw428-listo2`: `runs/acept-perfil-20261208` da **15 PASS, 0
FAIL** y los dos bloqueos conocidos (`arranque_frio` opt-in; `funcion_pp`, D-08). `verifica` en verde en esta
ruta (36 comprobaciones, `todo_ok`), `foto` `DSC03046.JPG` 6000×4000 con la cola a ceros y `apagado` limpio;
`runs/liro-oops-…` no se repitió: el reinicio del vigilante salió **2 de 5** arranques de la sesión y no puso
rojo ningún paso. Tres corridas **seguidas** de `A6K_TIEMPOS=1 pytest tests/emu/test_tiempos_camara.py`:
**18,1 / 16,1 / 24,6 s** de pantalla y **3,2 s** de foto, con las cotas intactas (60 s y 4,0 s). Cambio de
código: `A6K_TIEMPOS_JSON` en el test (`8234bbe6`), que escribe la medida antes de juzgarla para que un rojo
también deje números. Trampa medida: `--basetemp` dentro de `runs/` rompe el arranque con `AF_UNIX path too
long` (145 > 108 caracteres). Fichas: `EMU-FID-ACEPTACION` cerrada y `EMU-FID-LIRO-OOPS` con la frecuencia
nueva. §17.18.

### 08-12-2026 (3) — D-23 cerrada: guardar la cámara y volver en 0,92 s, con foto

Rama `cfw/emu-fidelidad`, pila hasta `194` (`194-snapshot-dispositivos.patch`, al final de `orden.txt`),
`A6000_COMPLETO=~/.cache/a6000-emu/emu-fidelidad`. **Lo que no volvía no era la RAM**: medidas siete ventanas
de la DDR (tablas de páginas `0x8DB38000` y framebuffer `0x8F758000` incluidas) y los registros de las cuatro
CPU, todo idéntico tras el load. Faltaban dos cosas. (1) **`DACR` del mundo seguro**: QEMU deja migrable un
solo banco de los registros *banked* y por convención es el non-secure, pero este invitado corre en el mundo
seguro (`cpsr=0x13`, `SCR.NS=0` → EL3) y su DACR es `cp15.dacr_s`; al restaurar volvía 0 = todos los dominios
«sin acceso» → 112 000 abortos de prefetch en el vector `0xFFFF000C` en 700 ms, **0 IRQ** y el vigilante del
invitado reiniciando a los 500 ms (`runs/d23-antes`). La foto que parecía salir era del arranque, no de la
instantánea. (2) **Ningún** dispositivo del modelo declaraba `vmstate`: con el DACR arreglado la cámara
volvía viva y con la pantalla idéntica (2 661 IRQ, restore 0,91 s, `runs/d23-repro`) pero el disparador no
escribía foto, porque las líneas del teclado son GPIO del modelo (`P0.1/P0.11/P1.5/P0.13`). Cambio: parche
`194` (subsección `cpu/secure-dacr` + `VMStateDescription` en 20 dispositivos), `completa.snapshot_guardar`
/`snapshot_restaura`/`snapshot_prueba` con `COTA_RESTAURAR_S = 2,0`, `prueba_snapshot.py` como envoltorio y
`tests/emu/test_snapshot_restaura.py` (opt-in `A6K_SNAPSHOT=1`, falla antes del cambio). Medido
(`runs/snapshot/snapshot.json`): pantalla 16,1 s, guardar 2,5 s (146 MB), **restaurar 0,92 s**, 2 531 IRQ,
brillo 10,1, 0 `watchdog expired`, foto nueva `DCIM/10140102/DSC03046.JPG` en **3,6 s**; repetición con la
prueba opt-in: 0,72 s. `savevm` (qcow2) sigue sin ser posible (NAND `mmap` + SD `raw`): se usa migración a
fichero, que es el mismo código. §17.20.

Próximo paso exacto: `cxd90014_regfile` es el único dispositivo sin `vmstate` (su estado es una `GHashTable`
dispersa); si alguna medida depende de las ventanas `io-f0/f8/fa/38`, escribirle un `VMStateInfo` a mano y
comprobar con `A6K_SNAPSHOT=1 pytest tests/emu/test_snapshot_restaura.py`.

## 08-12-2026 (2) — D-06/D-10, D-05, D-07, D-11 y D-04 con causa medida

`-d unimp` de QEMU 10.1 no imprime los accesos no asignados (`DEBUG_UNASSIGNED`), así que la medida histórica
«0 accesos sin decodificar» no significaba nada; el parche `195` sube la trampa de `estricto` a 512 parejas, el
registro-basura a 4096 direcciones y añade `A6K_REGFILE_VENENO=1` para la prueba de sensibilidad. Con eso, las
tres fases del perfil: arranque 807 324 accesos a 21 336 direcciones, UI 423 972 a 1 461, foto 75 201 a 3 812; de
918 registros leídos, **357 se leen como 0 sin escribirse nunca** (el resto son eco o sólo escritura) y los
lectores salen del desensamblado (`0x43AD06E4` bit 0 de `0xF3003300`, nueve getters de campo en
`0x43B69EE2…`, copia en bloque de 0x100 B en `0x439C5350` sobre `0xF3015700`). El veneno demuestra que el valor
**no es inocuo**: mismo arranque (18,1 s, brillo 10,0) y **ninguna foto en 90 s**, frente a `DSC03046.JPG` en
3,0 s con los registros a 0 (`runs/d04-197`). La térmica se ataca con dos palancas que sólo mueven entradas del
invitado (`thermal-codes` y la nueva `adc-idle`): 300 cuentas (75,2 °C) reproducen `add_off_factor: 0x13`, luego
`0x1d` y el `SUS_ERROR` a los 21 s, línea a línea las de `bt.txt`; el nivel de `upm` no se puede leer en vivo (la
sonda del `142` retrasa el arranque). La lente tiene tres palancas y el cuerpo pide el bloque 7 (`f00a0002…`, t≈9,2 s)
pero no deja rastro en ningún log, así que el efecto queda pendiente de `C-09`. OpenGate: el control sin `og` da el
mismo `av-cam` que el 4.28 entregado, la inyección con `instala()` no arranca (og y sin-og igual) y el perfil sin
tocar arranca en 20,4 s. Tests nuevos: `test_mmio_inventario.py`, `test_palancas_termicas.py`,
`test_palancas_lente.py`; `env -u CI pytest tests/emu` → 220 passed, 21 skipped. §17.21-§17.25.

## 08-12-2026 (3) — D-08 y D-09: la ruta del PP medida hasta el ISP y el techo del vídeo acotado

La ficha D-08 pedía «qué registros lee `av-cam` para aplicar el Picture Profile y por qué los dos JPEG salen con los
mismos píxeles». Las dos respuestas están medidas (§17.26): (a) el PP **no** va del Backup al ISP; el cargador
`0x43817494` lee 54 propiedades de 1 B (la primera, el selector `0x107031C`, único en el binario, en `0x43817724`;
las tablas por PP van 0x1e aparte), las convierte (`0x4381AFBC`…`0x4381B04C`) y **arma el mensaje interno `0x4066`
de 0x36 B** (`movw r1,#0x4066`/`movs r2,#0x36` en `0x43817B72`, envío `0x4381A138`); el que escribe el ISP es el
aplicador `0x4381D4AC` (`bl` a `0x43B67238`, `0x43B675E0` matriz `0xF321550C`, `0x43B69312` saturación
`0xF32156AC..C0`, `0x43B6747C` tono `0xF3215300` 96×u32) y **ninguno de los dos tiene llamadores** (ni `bl` ni
puntero en bytes; REA tampoco los resuelve). (b) En vivo, con el perfil «cámara en uso» y el monitor como registro
vigilado (`xp /96xw 0xf3215300`), el invitado deja una curva real de 96 palabras al arrancar y **no la mueve** con
PP1, PP10 ni Off (cuatro volcados idénticos en 9 bloques), mientras que el dial a Movie cambia 102 palabras de
`0xF3015300`: el instrumento ve los cambios del invitado. (c) El codificador emulado pinta el fotograma desde
`-global cxd90014-sa.still-source` (o barras), no del YC del invitado; de ahí el `sha256` de píxeles
`58e5c175d6a72168` en todas las corridas y la media `[104.5,105.2,104.7]` de las barras al 75 %. **No se modela
el look**: con una sola escena y el ruido de luz en ΔE 7,27 (sólo pp10 16,2 y pp9 16,0 se separan), ajustar una
transformación y validarla contra sí misma no predice nada; lo que sí se hizo es que el paso `funcion_pp` informe
`isp` (volcado antes/después) y que su causa nombre el eslabón (`camara.lee_xp`, `tests/emu/test_pp_ruta.py`).
D-09 pasa a ACOTADA: con el dial en Movie el invitado entra y reescribe su tabla de tono, pero **falla antes del
codificador**, una vez por trama (`job_RCV_dataset_main: RC_ERR:0x07 rcct_DistCorrectionV error!`, 142 en 100 s;
0 en modo P) y no escribe ningún fichero en 16 s de REC. Petición exacta: **C-28** (disparador del cargador +
tablas por PP) y **C-29** (`rcct_DistCorrectionV` y registros del codificador). Tests: `tests/emu` 224 passed, 21
skipped; ruff sin avisos nuevos.

Próximo paso exacto: con lo que devuelva **C-28** (la tabla de 96 palabras de `0xF3215300` por PP), decidir si el
modelo del codificador aplica **la tabla del invitado** —leerla por `address_space_read` en `cxd90014_sa.c` al
pintar el fotograma, sin tocar nada más— y escribir el parche `198` en `scripts/emu/maquina/` + `orden.txt` con su
prueba; si C-28 no llega, no se modela (el paso queda BLOQUEADO con la causa medida).

## 08-12-2026 — Aceptación de 4.27 con NAND identificada

Se reprodujo el error de procedencia de `aceptar.py` y se corrigió la copia de entrada. La 4.27
abrió Fn tres veces en el QEMU anterior. En la pila actual, la inyección directa se detuvo en
`Suspending console(s)` antes del primer reinicio BIS. Se empaquetó la 4.29 de ensayo.
[Informe](../reports/emu-427-aceptacion-20261208.md) y ficha EMU-427-ACEPTACION.

Próximo paso exacto: comprobar `sellada` en `escalera-usb-429/escalera.json` y usar esa NAND en
`aceptacion428.py --nand` con el objetivo `ekit` si la escalera termina. Verificar la reanudación
en cámara cuando esté autorizada, conservando el anillo boottime.
## 07-12-2026 — E26-R94: repos con estrella, delta desde R90 y repos nuevos
- Leídos los 15 repos con estrella que tocan la A6000 (documental, sin ejecutar ni cámara). Informe: `docs/capture/e26-r94-repos-estrella-delta.md`.
- Nuevo extraíble: menú «Mods» RAM-only probado en A6000 3.21 real con nuestros mismos hashes (Setup p. 6, `viewUnified2+0x4c63b0`); mapa de exclusiones Silent en dos capas (A6400); método menú→propiedad de `Backup.bin` y parser WBI1 de `pmca-re-reloaded`; lección de ladrillo de `a6100-pp`.
- Pendientes nuevos: E26-R94-MENU-RAM, -EXC-SILENT, -BKPROP, -WBI-XCHECK, -SENSER. `pull_external_repos.sh` añade tres repos.
- **Próximo paso exacto:** E26-R94-MENU-RAM con REA sobre `viewUnified2` 3.21.

## 07-12-2026 — E26-R94-MENU-RAM: fila EFCS añadida en RAM en el arnés
- Verificadas por bytes la vtable `CmnViewProcessDataMgr` (`viewUnified2+0x452e80`) y la página Setup p. 6 (`+0x4c63b0`); EFCS vivo en `CautionConfig+0x1ca490` (props `+0x1bff7c`, lista `+0x168f54`, ProcId 0x46).
- `scripts/gui/menu_ram/fila_ram.py` añade la fila en la cola libre de la `.bss` de libObj (`+0x10e2c80`) por `/proc/PID/mem`: visible, escribe `0x107086e` por la ruta de serie, `revert` limpio. `memhex.c` suple la falta de `od` en el busybox de la cámara. `setup.sh` del arnés: `linux-libc-dev` 7.3.8-1 (la 7.3.5-1 ya no está en Debian).
- **Próximo paso exacto:** E26-R94-EXC-SILENT (exclusiones de Silent en `libObj`/`libSysDef` 3.21).

## 07-12-2026 — E26-R94-EXC-SILENT: exclusiones y gris de Silent en 3.21
- PARAMID = 0x9500 + índice (`libObj+0xfe4144`), VALUEID = índice (`+0xfe565c`); los mismos números que en la A6400.
- `ExcMgr`: evaluadoras `libObj+0xa783cc` y `+0x9c0d40` barridas con Unicorn (`scripts/gui/exc_silent.py`): Silent ON solo fuerza NR larga OFF; nada fuerza Silent.
- Gris: VALUEID→FactorId en `libObj+0xaf0f24`/`0xe32c30` (Silent ON = `0xa83`); `DefInh::sm_refTbl` es una matriz de bits 0x50f × 420 B; `0xa83` inhibe las FeatureId `0x16`, `0x146`, `0x148` (nombres pendientes: E26-R94-INH-FEAT).
- **Próximo paso exacto:** E26-R94-INH-FEAT o E26-R94-BKPROP.

## 07-12-2026 — E26-R94-INH-FEAT: Silent ON pone la NR larga en gris y OFF (código + arnés)
- `D[pid]` lleva las comprobaciones de inhibición (`+0x14` número, `+0x8` FeatureIds, `+0xc` FactorIds): `0x146` = fila RR exp. larga, `0x148` = su opción Activar, `0x16` = genérica; EFCS no tiene ninguna.
- Arnés (`silentnr`): `Z 768e 9983=451` → RR exp. larga Desactivar y en gris (`0x1070b2c` 01→02); `…=450` → vuelve a Activar (02→01). Evidencia en `reports/evidence/e26-r94-exc-silent/`.
- **Próximo paso exacto:** E26-R94-BKPROP o E26-R94-WBI-XCHECK.
## 08-12-2026 (4) — T-G: el cierre global, medido (16 arranques, aceptación, tres tiempos, suite y disco)

Cierre de la rama `cfw/emu-fidelidad` con la pila que termina en **`202-veneno-por-bloque`** (200, 201 y 202 son
palancas/instrumentos apagados por omisión, con test de que apagados no cambian nada). No se tocó código: esta sesión
sólo mide, documenta y commitea. Informe **§17.38** de `docs/reports/emu-fidelidad.md`.

**(a) Dónde estamos.** `completa.arranques_perfil(16, runs/cierre-20261208, hilos=2)` sobre copias de
`runs/esc184/perfil-camara` y la SD de la cámara: **13 de 16 con pantalla** de disparo (mediana 28,8 s, 24,6-50,1),
**13 de 16 con foto** (mediana 4,0 s, 3,2-4,4), **8 de 16 con reinicio del vigilante** (13 avisos), **7 de 16 con oops**
y **6 de 16 con la trampa `0x43a3aa5a`** (9 avisos; el otro oops es `0x439c539c`, NULL deref 17, en `b0` y `b14`). Los
tres sin pantalla (`b9`, `b11`, `b14`) son los que acumulan reinicios. **D-37 sigue abierta** con la causa ya medida
(§17.28/§17.29) y la cifra de hoy coincide con la de §17.18: 8 de 16.

**(b) Un modo nuevo: 2 de 16 pierden el disparo sin caerse.** `b10` y `b13` tienen la pantalla de disparo (brillo 10,0,
la misma que el `b2` que dispara) y en tres pulsaciones de 20 s no dejan JPEG, **sin oops, sin `watchdog expired` y sin
`power off`**: el `qemu.log` se queda en los `zma0` (`#29` y `#101`) y no llega a `JPEG 125 strips, 665627 bytes`. No se
sabe aún si se pierde la pulsación (arnés) o el invitado no la atiende: entra como **D-38** (`ABIERTA`) y como fila
`EMU-FID-DISPARO-PERDIDO`. La petición a la cámara no cambia.

**(c) Aceptación completa, sin tocar esperas ni cotas.** `scripts/emu/aceptar.py` sobre el perfil «cámara en uso» y
`work/camara-integrado/build/cfw428-listo2/package-4.28/firmware_packed.dat` (`runs/acept-cierre-20261208`):
**15 PASS, 0 FAIL, 2 BLOQ** (`arranque_frio` opt-in y `funcion_pp` por D-08), `veredicto: NO LISTO` por los bloqueos.
Los pasos que admitían duda, con prueba: `ui` deja 18 971 B y brillo 10,0 (no negra), `arranque` deja **254 cadenas** de
`ulog` en `0x83430000` (el `init (1)` no está en el anillo porque el anillo estaba vacío), las dos fotos de la SD se leen
enteras (708 710 B, `ffd9`, 6000×4000) y el apagado es `sub-micro power off (factor 7, warm)`. En este arranque **no hubo
ningún reinicio del vigilante** (0 `watchdog expired`), a diferencia de la aceptación de §17.18.

**(d) Los tiempos: una de tres se cae.** Tres corridas seguidas de `A6K_TIEMPOS=1 pytest
tests/emu/test_tiempos_camara.py` (`runs/tiempos-cierre-20261208/tiempos-{1,2,3}.json`): **1 failed, 2 passed**;
`tiempos-1` no llega a la pantalla en 120 s (17 líneas de `qemu.log`, última `sub-micro: primera medida disponible`,
`pantalla.png` y `final.png` negras, **sin** `watchdog expired`), `tiempos-2` da **20,1 s / 3,6 s** y `tiempos-3`
**18,1 s / 3,2 s**. La corrida 1 arrancó 1 min después de la aceptación (que creó y borró una SD dispersa de ~30 GiB y
una NAND de 539 MB); la carga del anfitrión al terminar las tres era 0,49/1,77/3,95 (1/5/15 min). No se ha demostrado
que la causa sea la carga, así que no se atribuye.

**(e) Suite y estilo.** `env -u CI pytest tests/emu tests/knowledge -q`: **361 passed, 20 skipped, 2 failed** en 46,86 s
antes de regenerar el triaje y **362 passed, 20 skipped, 1 failed** en 44,83 s después. Los dos rojos del primer pase son
de `tests/knowledge/test_open_questions_triage.py` y **preexistentes**: 15 evidencias de `docs/capture/` y
`analysis/s116_sfrs/sfrs.md` con `sha256` distinto al que congeló `41d853fe`, y la fila `EMU-428` de
`docs/PENDIENTES.md:1159` que cita `reports/emu-428-arnes-20261203.md` sin estar en el índice; el segundo lo arregla
`extend_triage.py` (8 candidatas nuevas, `triage.json` 1821 → 1829) y sólo queda el de los `sha256`. `ruff check scripts/emu
tests/emu`: **8 avisos, todos preexistentes** (`mide_foto.py:27,92` de `b7dd10ae`; `mmio_inventario.py:1,55,100` de
`f83aad1f`; `muestrea_pc.py:28` ×2 de `9a018391`; `test_nand_geometria.py:76` de `55f557cc`). Ninguno nuevo: no se tocó
Python.

**(f) Los derivados del conocimiento.** `index_docs.py` (1467 archivos, 13 447 secciones; 4 actualizados y 1 eliminado),
`build_graph.py` (**1461 entidades, 3720 relaciones**, 999 `CORRECTS/SUPERSEDES`), `export_corrections.py`
(`docs/CORRECTIONS.md` 994 filas y `docs/OPEN-QUESTIONS.md` 839) y otra vez `index_docs.py` (2 archivos) y
`build_graph.py`, que da **el mismo total** (1461/3720). Luego `analysis/s400_open_questions_triage/extend_triage.py`,
que añade 8 candidatas y deja `triage.json` en 1829 filas (1252 `VIGENTE`, 408 `FALSO_POSITIVO`, 169
`CORRECCION_APLICADA`).

**(g) Disco y limpieza.** `btrfs filesystem du -s` de la caché: **21,40 GiB / 7,80 exclusivos** antes y **23,47 GiB /
7,84 exclusivos** después; de las corridas sólo queda lo que se guarda (`perfil.json`, `klog.txt`, capturas, `qemu.log`):
`runs/cierre-20261208` 820 KiB, `runs/tiempos-cierre-20261208` 24 KiB; con los `*.nand` y `sd.img` borrados, el `du`
queda en **22,33 GiB / 7,70 exclusivos** y no queda ningún `*.nand` ni `sd.img` en las tres carpetas. `runs/acept-cierre-20261208` (61 GiB aparentes,
161 MiB exclusivos) pierde sus `*.nand` y `sd.img` al cerrar, igual que los dos QEMU sueltos que había de sesiones
anteriores (muertos por PID, no con `pkill -f`). `pgrep -ax qemu-system-arm` = 0. Las maestras
`runs/esc184/{escalera.nand,perfil-camara/}` intactas (sólo se copian).

**Próximo paso exacto.** (1) Cerrar D-38 con instrumento: registrar en el modelo la entrega de la tecla `spc` (o el
evento del sub-micro) y repetir los 16 arranques para saber si la pulsación llega al invitado; si llega,
la carrera es la de D-37 y la petición es C-30. (2) Repetir `A6K_TIEMPOS=1` con el anfitrión en reposo (y anotar la
carga de 1 min antes de cada corrida) para separar la caída de `tiempos-1` de la carga. (3) Los dos bloqueos conocidos
siguen: `arranque_frio` es opt-in y `funcion_pp` espera C-28/D-08.

## 08-12-2026 (5) — T-G, segunda tanda: tres tandas de tiempos, D-38 acotada a «con un QEMU no pasa» y D-39

Se repitieron las dos medidas del cierre porque la máquina no estaba sola: había otra sesión con su propio
`qemu-a6000-audit` (PID 901453, otro árbol) y el OOM killer mató un `qemu-system-arm` mío (`journalctl -k`, PID
902055, swap al 99,6 %). Antes de cada corrida se comprobó que no hubiera **ningún** binario `qemu` vivo (`ps -eo
comm`) y se anotó la memoria disponible.

**(a) El criterio «tres veces seguidas» no se cumple.** Nueve corridas de `A6K_TIEMPOS=1` en tres tandas:
**3 verdes**, **3 sin pantalla y sin disparo** (`pantalla_s` y `foto_s` nulos), **1 con pantalla y sin JPEG** (18,1 s de
pantalla, 3 pulsaciones sin fichero) y **2 muertas por OOM** (`QEMU terminó con código -9`). Las dos muertas son del
anfitrión, no del invitado. La serie A (16:48) quedó **sobrescrita** por la B en la misma carpeta y sus cifras están en
`runs/tiempos-reposo-20261208/NOTA.md`, que lo dice.

**(b) D-39 (ABIERTA): el arranque que no llega a la pantalla.** Las tres que fallaron tienen `S2REQ` = 0 y `CAIF` = 0 en
su `qemu.log` — la conversación con el sub-micro no empieza —, frente a `S2REQ` = 2 y pantalla en **18,1 s** en un
arranque bueno del mismo perfil (`runs/d38-1qemu-20261208/b1/vm/qemu.log`). Tres variantes: corte tras `sub-micro:
primera medida disponible` **sin** reinicio (17 líneas); corte tras `sub-micro off data … cold` con **1** `watchdog
expired` a 8 638 ms (28 líneas); y, tras el reinicio, cargador con `Load Image WBI1 MODE#11 (RMEM kept)` y el vigilante
reiniciando cada ~40 s (5 reinicios). Los tres «sin pantalla» de los 16 arranques con `hilos=2` son el mismo desenlace.
**No está separado «parado» de «lento»**: falta el PC de las cuatro CPU en un arranque que no llegue (el instrumento de
`/tmp/a6k-tg/d38_1qemu_tg.py` ya muestrea el PC dos veces, a 60 y 70 s, y dice si avanza).

**(c) D-38 pasa a ACOTADA.** Seis arranques **de uno en uno** (`runs/d38-1qemu-20261208/medida.json`, carga 3,62-7,95 y
2,7-4,0 GB disponibles anotados en cada uno): **6 de 6 con foto** (3,2-4,0 s, primer intento), **el mismo último `zma0`
= 127 en los seis** y 5 de 6 con pantalla a 18,1 s. El modo «pantalla y sin JPEG» **no se reproduce con un QEMU**
(0 de 6 contra 2 de 16 con dos). El sexto arranque dio la lección: `b0` no confirmó pantalla en 60 s **pero disparó en
4,0 s**, con el PC de la CPU0 avanzando de `0x4005274c` a `0x40049e9c` (el reposo del núcleo) y la imagen de vuelta con
brillo 9,3 → **una captura negra no prueba un invitado parado** (es el monitor apagado de D-24). El mecanismo de D-38
(por qué con dos QEMU el invitado deja de atender el disparo) sigue sin medir: no se ha instrumentado ni la entrega de
la tecla ni su consumo.

**(d) Lo que no cambia.** La aceptación completa del cierre sigue en **15 PASS, 0 FAIL y 2 bloqueos** con 0 reinicios en
su arranque, y las cotas y esperas no se han tocado en ninguna de las nueve corridas.

**Próximo paso exacto.** (1) Instrumentar la entrega de la tecla `spc` en el modelo y repetir 16 arranques con
`hilos=2` para cerrar D-38 por el lado del invitado o del arnés. (2) Repetir un arranque que no llegue a la pantalla
**con el instrumento** (PC de las cuatro CPU a 60 s y 70 s, y el contador de instrucciones del invitado si se puede) para
decidir si D-39 es lentitud del anfitrión o un atasco del invitado; con eso D-39 pasa a ACOTADA o a causa medida. (3) No
medir tiempos con la swap llena: el OOM mata el QEMU y el rojo es del anfitrión.

**26-11-2026 — tanda Codex/Vibe aislada del coordinador activo.** Cinco worktrees: cierre del consumidor del puente y contratos offline de USB a PC, visor, CAM_INFO y MR/panorámica. La integración conserva abiertos los criterios de equivalencia en QEMU; no se usó cámara ni se publicó. Informes: [cierre](../docs/gui/g22-cierre-seguro.md), [USB](../docs/gui/g22-usb-pc-contrato.md), [visor](../docs/gui/g22-visor-contrato.md), [captura](../docs/gui/g22-captura-barrera-contrato.md), [dial](../docs/gui/g22-dial-mr-panoramica-contrato.md). IDs y criterios en PENDIENTES; las comprobaciones estáticas no demuestran captura ni equivalencia física.


26-11-2026: integración HTTP/FIFO revisada para entrega en a6000-handoff-context, harness/arnes-completo. Tres fugas de arranque corregidas y orden/backpressure LIVE probado en C. Las medidas reales detectan bloqueo de cierre después de guardar; no se declara resuelto G22-ARR3. EVF queda pendiente de corrección ABI antes de medir.

## 27-11-2026 — integración del arnés y comprobación de cierre (G22-ARR3)

Integrada la entrega Vibe `48e65505` con el árbol del paquete privado
`37cbda5f`, que ya incluía el cierre acotado de QEMU y del consumidor AVQ.
La autoprueba de `POST /salir` exige HTTP 200, salida 0 sin escalada, puerto
cerrado y un snapshot sustituido y no vacío. La regresión simula fallo HTTP,
salida 245, snapshot anterior y snapshot vacío.

**Próximo paso del arnés:** repetir el arranque, `POST /salir` y la restauración con
av-cam activo y `PYTHONFAULTHANDLER=1`, y registrar el código de salida y si se
reemplazó el snapshot en cada ciclo para evaluar el SIGSEGV intermitente.

## 27-11-2026 — WBI del arnés, Loader3 hasta el vector del kernel

El lector ejecuta las rutinas de Loader3 3.21 sobre `nflasha5` local, con el
LDEC modelado por fwtool. Restauró el WBI Sony (1164 secciones) y alcanzó
`0x800523bc`, cuyos bytes coinciden con el kernel original. Los 11 controles
cubren aceptación, rechazo y salto. Sigue pendiente el ciclo integrado.

**Próximo paso WBI:** conectar el escritor nativo de `cxd_create_warmbootimage`
(`0x4004be04`) a una partición virtual y medir sus escrituras. Seguir desde
`0x800523bc` conservando la RAM cargada. [Informe](../docs/gui/g22-wbi-loader3.md).

## 27-11-2026 — escritor WBI y primera escritura de reanudación en PL310

El despachador y escritor nativos del kernel 3.21 escriben en un `nflasha5`
virtual: `invl`, páginas y tabla, `WBI0`. Loader3 restaura las ocho páginas de
prueba. `pm_finish` aislado cambia el sector 0 a `WBI1` con el mismo contenido.
Los cortes intermedios dejan `invl`. Tanto la imagen creada como la de fábrica
alcanzan en Cortex-A9 la instrucción `0x8004fbfc`, que intenta deshabilitar
PL310 por `0xf8002100`.

**Próximo paso WBI:** modelar el controlador PL310 con el protocolo de
`mach-cxd90014/pl310.S` y continuar la traza desde esa instrucción, comparando
la imagen de fábrica con la producida por el escritor. Falta suspender una
sesión Sony real en el arnés y recuperarla. [Informe](../docs/gui/g22-wbi-loader3.md).

## 27-11-2026 — WBI, retorno nativo del marco de suspensión

El banco ejecuta `cxd90014_cpu_suspend` hasta la llamada al escritor. El WBI
nuevo restaura las 15 páginas de prueba, conserva el SHA-256 del estado y el
kernel retorna al llamador con MMU activa y r0=0. PL310 y SCU tienen un modelo
de registros para este tramo. El WBI de fábrica encuentra una excepción en
la transición MMU con identidad XN. Con el puente experimental de las dos
instrucciones precargadas vuelve a `0x40052234` y se detiene al leer
`0xf240310c` (temporizador 1).

**Próximo paso WBI:** modelar el contador de ese temporizador y continuar
el WBI de fábrica por la reanudación del kernel. Queda integrar una sesión Sony
real en el arnés, capturarla al suspender y verificar el espacio de usuario
restaurado. [Informe](../docs/gui/g22-wbi-loader3.md).

## 27-11-2026 — WBI de fábrica, syscore y solicitud de CPU1

El modelo ejecuta la reanudación del kernel Sony más allá de temporizador 1,
watchdogs, puertas PCIe/AVB, restauración del GIC y reinicio del tick. A las
756 480 instrucciones se observa SGI 1 hacia CPU1 (`0xf8001f00`,
`0x00020001`). El límite ahora es la ejecución secundaria.

**Próximo paso WBI:** ejecutar el arranque de CPU1 al recibir SGI 1, con
RAM compartida, GIC CPU I/F y el acuse nativo de `pen_release`. Verificar que
el núcleo principal sale de `boot_secondary` y que continúa la reanudación.
[Informe](../docs/gui/g22-wbi-loader3.md).

## 27-11-2026 — WBI de fábrica, acuse de CPU1 y máscara online

Dos Cortex-A9 comparten el mismo respaldo de RAM. CPU1 recibe la SGI de
arranque, ejecuta el almacenamiento `pen_release=-1` y CPU0 retorna desde
`boot_secondary` con r0=0. CPU1 ejecuta `set_cpu_online` y la máscara llega
a 3. El banco detiene CPU1 ahí. CPU0 continúa hasta `IPI_RESCHEDULE`
(`0x00020003` a `0xf8001f00`).

**Próximo paso WBI:** continuar CPU1 al estado activo e implementar la
entrega de la SGI 3 al manejador IRQ nativo. Seguir CPU0 hacia la reanudación
del espacio de usuario y mantener la verificación de los casos de cámara.
[Informe](../docs/gui/g22-wbi-loader3.md).

## 27-11-2026 — WBI de fábrica, IRQ de replanificación y espera de CPU0

Dos SGI 3 de CPU0 entran en el vector `0xffff0018` de CPU1, con ACK y
EOI de ID 3 y vuelta nativa a los contextos interrumpidos en `0x40283a08`
y `0x40283a10`. Entre ambas, CPU1 configura el canal 2 del temporizador
compartido con comparación 10000. CPU0 llega a `wfi` en `0x40049e98`
con el canal 0 programado. [Traza](../reports/evidence/g22-wbi-reschedule-20261127/stock-reschedule.json).

**Próximo paso WBI:** desencadenar la IRQ del temporizador según el reloj
modelado y seguir el kernel hacia la recuperación de una sesión Sony.
Aún queda cotejar en cámara las variantes del ciclo completo.
- 25-11-2026: auditoría AI Server de benchmark v2: errores de ejecución y abstenciones con texto adicional ya no cuentan como acierto; salida/tiempo limitados con ERROR explícito. Regresiones focalizadas y límites en docs/tool-evaluation/ai-server-benchmark-v2-audit.md. Las 57 comparaciones individuales siguen pendientes (AI-SERVER-BENCH-1).
- 25-11-2026: mantenimiento aislado del grafo: 1 461 entidades y 3 567 relaciones estables tras las dos pasadas; índice actualizado. Suite knowledge: 84 PASS, 2 FAIL de triaje en la base e1c606cf, sobre entradas sin cambios respecto de esa base; investigación pendiente AI-SERVER-KNOWLEDGE-2. El checkout paralelo no se modificó.
- 25-11-2026: rama de auditoría sincronizada con la instantánea de main incorporada en el merge; conflictos documentales resueltos conservando íntegramente las entradas de main y agregando las dos pendientes AI-SERVER. Mantenimiento aislado: 1 118 documentos y 3 567 relaciones estables; se restauró el orden original de los dos documentos derivados después de comprobar igualdad de filas. Nueve regresiones de benchmark PASS. Suite knowledge: 84 PASS, 2 FAIL del triaje; los 11 archivos con 15 discrepancias de hash y las entradas del otro fallo coinciden con main incorporado, por lo que requieren revisión independiente, no actualizar expectativas a ciegas.

- 25-11-2026: el reporte v2 ahora denomina sus métricas coincidencias de criterios, no Precision@1 factual; la coincidencia textual no prueba respaldo semántico. Regresión de reporte agregada.

- 25-11-2026: comparación de ambos puntuadores sobre las mismas salidas acotadas: 55/57 ejecuciones válidas, anterior 20 y versión intermedia 19 coincidencias. La única diferencia fue una abstención genuina de ask con cabecera de enrutador; se confirmó una salida idéntica por SHA-256 y se añadió su formato exacto sin aceptar afirmaciones adicionales. Diez regresiones PASS. No se afirma una mejora general de recuperación ni se alteran los dos casos incompletos.
