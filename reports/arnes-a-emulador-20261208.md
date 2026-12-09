# Del arnés a la máquina completa: qué falta para reproducir los fallos de la 4.34 (08-12-2026)

Fallos que el usuario vio en la cámara con la 4.34:

- E1: la escalera BIS se repite en cada arranque y hay que sacar la batería.
- E2: Min.SS no se respeta con ISO AUTO, ni después de volver a ISO 25 600.
- E3: en A, el modo salta a P un segundo y vuelve.
- E4: Focus Bracket no funciona bien.
- E5: los looks de Film no se ven bien.

Hecha sin cámara. Las herramientas están en [`scripts/emu_pruebas/`](../scripts/emu_pruebas/README.md).

## 1. Qué hace hoy el emulador con cada fallo (medido)

| Fallo | En QEMU (4.34 sellada por USB) | Por qué no se reproduce |
|---|---|---|
| E1 escalera | Interruptor off → on: reanudación en caliente (`MODE#2`, DDR conservada). Corte de batería a 20 s del `Done`: el primer arranque en frío hace la escalera entera y sella (`WBI0 MODE#11`). Los dos siguientes reanudan la `WBI1` (`build/emu434/corte20/corte.json`). Corte a 45 s: ver §4. | La secuencia exacta de la cámara (en qué peldaño se sacó la batería) y el estado de `nflasha5` y `/setting` en la cámara no se conocen |
| E2 Min.SS | La vista en vivo pinta la escena del sensor (`SENSOR=…`), pero la AE no la mide: siempre 30 s e ISO 6400 (`build/emu434/s1`). La cueva calcula bien con los valores reales (`r4 = 0x303` < `0x801`, de fábrica). | **No hay modelo del bloque de medida (OPD/IDT_OPD)**: av-cam no recibe luminancia |
| E3 A→P | No aparece en 90 s con medio disparo, foto y rueda (`build/emu434/p2/modo`) | Falta el desencadenante (¿ISO? ¿menú? ¿cambio de luz?); si depende de la AE, cae en E2 |
| E4 Focus Bracket | Un pulso da 1 foto. El manejador `0x67DBF0` (TIMER_REQ) sale por error porque la propiedad `0x109` vale 1, y el autodisparador de fábrica tampoco dispara (`EMU-FID-AUTODISPARADOR`) | Divergencia `0x109` sin explicar; no se sabe qué ruta toma el disparo en la cámara |
| E5 Film | El JPEG es la imagen de `still-source` tal cual: no pasa por ningún proceso de imagen | Los looks viven en el núcleo BIONZ (`film_patch`: LUT + curva tras la gamma), que QEMU no emula |

## 2. Qué del arnés sirve a la máquina completa

| Pieza del arnés | Qué da | Para qué fallo | Cómo se integra | Límite |
|---|---|---|---|---|
| `completa.sensor_pgm` + `scripts/gui/isp/raw_entrada.py` (ya usados) | ARW o imagen → fotograma de vista (`lv-source`) y de foto (`still-source`) | E2, E3, E5 | Ya integrado: `Sesion(sensor=…)`, `SENSOR=` en `reinicia.sh` | Solo imagen; no luminancia para la AE |
| `scripts/gui/avcam/ae.py` | Fórmulas luminancia → EV/Tv/F y el formato de los mensajes `0x2014`/`0x2023` a ObjCamera (`0x20002`) | E2 (referencia) | **No sirve tal cual**: se salta la AE de av-cam, que es justo donde vive Min.SS. Sirve como oráculo de la exposición esperada | Atajo marcado `shortcut` en el propio fichero |
| `analysis/s89_idt/idt_opd_maps.md`, `analysis/s120_idt_opd/idt_opd.md` | Estructuras del bloque IDT/OPD (`out_opd_cc`/`out_opd_ec`, recurso `RESOURCE_IDT_OPD`, `KickFOPD`) | E2 (y E3 si depende de la AE) | Base del RE para modelar en QEMU la salida de la medida a partir de la luminancia del `lv-source` | Falta saber qué lee la AE, en qué formato y cuándo |
| `scripts/gui/isp/modelo.py`, `extrae_tablas.py` (G23) | Gamma (2048 puntos) y matriz de color REALES de `av-cam`; PP (Black Level, Knee…) estimado | PP (D-08), E5 parcial | Revelar el `still-source` con las tablas que av-cam programa en la captura (D-08 da la ruta en bytes) | Saturación, Color Phase y Detail son APROX; no cubre el BIONZ |
| `scripts/lut/sosang_a6000.py` (`aplica_hw`), `film_userland.RECIPELAB` | Simulación de la LUT de cada look tal como la aplica el núcleo, y la receta | **E5** | Fuera de QEMU, contra las tomas reales. En QEMU, como mucho, un revelador APROX del `still-source` según el look del Backup | No es el BIONZ: es el modelo del CFW |
| [`film-tomas-vs-referencia-20261202.md`](film-tomas-vs-referencia-20261202.md) | **E5 ya medido en la cámara**: ΔE2000 de 6 a 16 entre la foto real y la referencia. DRO=3 sale +2,7 L\* más claro, Portra casi gris (C\* 0,5–1,5) y queda un sesgo de −2,7 en b\*. Corregir la LUT invirtiendo la receta no funcionó | **E5** | Es la prueba de aceptación: el arreglo de `RECIPELAB` y la LUT se mide con esas tomas | Faltan tomas nuevas con el arreglo |
| `scripts/gui/avcam/objetivo.py`, `montura.py` | Handshake y UART de la montura en la LIRO VM | E4 (referencia) | La máquina completa ya tiene objetivo (`lens=ekit`, tramas `0x1D` de enfoque): solo sirve de contraste | — |
| `scripts/gui/harness/wbi_apagado.sh`, `gen_bk.py`, ruta B con `HOLD=1` (`FILM-PB-1-WBI-ARNES`) | Apagado tipo 8 y `EBUSY` de `/android/data` reproducidos | E1 | Descartado como causa por el usuario (borró las apps); sigue siendo la otra vía de fallo del sellado | — |
| `sony-a6000-electronic-shutter/scripts/cam/reinicia_escalera.py` (`--solo-leer`) y `scripts/emu_pruebas/diag_escalera.py` | Peldaño real de `nflasha5` (`invl`/`prof`/`WBI0`/`WBI1`) y `/setting` de la cámara, sin escribir | E1 | Una lectura en la cámara fija el estado a reproducir | Pone la cámara en el actualizador; sale con ciclo de batería |
| `scripts/gui/harness/e2e_drv.py`, `scripts/emu_pruebas/vigila_modo.py` | Guiones de teclas y vigilancia de pantalla | E3, E4 | Ya portado (`vigila_modo.py`) | — |

**Datos de la cámara que no tiene ninguno de los dos** y que deciden E1 y E3: el estado de `nflasha5` y de `/setting` tras la
escalera repetida, y el momento exacto del salto A→P. `/setting` antes de instalar la 4.34 ya traía `first_ssboot` y no traía
`iniok` (`build/cfw434/setting.log`). `SyncAndroid_res` (`libSyncAndroid.so@0x1288c`) solo borra `first_ssboot` cuando
encuentra `bk1`/`bk2`; si no los encuentra, formatea `/android/data` y recarga `init_bk.bak` (REA, 3.21).

## 3. Orden propuesto

1. **E1**: los cortes de batería del §4. Si el emulador no lo reproduce, una lectura `diag_escalera.py` en la cámara (solo lectura) y reproducir ese estado.
2. **E2**: modelo de la medida (OPD) en QEMU. Es lo que más divergencias abre (E2 y probablemente E3) y lo que valida de verdad Min.SS.
3. **E4**: explicar la propiedad `0x109` y el autodisparador del emulador; luego la serie.
4. **E5**: fuera de QEMU: corregir `RECIPELAB`/LUT con las tomas reales y el modelo `aplica_hw`.
5. **E3**: cuando se sepa el desencadenante.

## 4. E1: cortes de batería tras instalar (en curso)

| Corte (s desde `Done`) | Antes del corte | Arranque 1 en frío | Arranques 2–3 |
|---|---|---|---|
| 20 | Solo arranques del actualizador; la escalera no había empezado | Escalera completa y sellada (`prof` ×2 → `WBI0 MODE#11`) | `WBI1 MODE#11`, sin escalera |
| 45 | Ya empezada: `OFF_BY_BIS` → `LD3 prof MODE#12` (RMEM conservada) | **Se cuelga**: `prof image with RMEM#0: the camera hangs resuming drivers; CPUs parked`; no apaga con el interruptor | Igual en los dos: `prof` + RMEM perdida en cada arranque, cuelgue y hace falta sacar la batería |

**Lectura.** Sacar la batería después del primer `OFF_BY_BIS` (la cámara parece apagada pero está en la escalera) deja `nflasha5` en `prof`, y desde ahí cada arranque en frío se cuelga y obliga a sacar la batería: es el bucle que vio el usuario (`build/emu434/corte45/corte.json`). Diferencia que queda: la cámara del usuario sí llega a la pantalla de fecha tras repetir la escalera; el emulador se queda colgado. Hay que barrer cortes más tardíos (segundo `prof`, `WBI0` sin sellar) y leer el peldaño real de la cámara (`diag_escalera.py`). Recuperación documentada para `prof` + RMEM perdida: reescribir `invl` con `reinicia_escalera.py` (sin reinstalar) y dejar la escalera entera sin tocar.

## 5. Prompts para los subagentes

Uno por tarea, con un agente nuevo cada vez (Sonnet, esfuerzo medio). Antes de cada prompt va el bloque común.

### 5.0 Bloque común (pegar antes de cada prompt)

```
Proyecto Sony A6000 (CFW por ingeniería inversa). Trabajas en /home/nicolas/Documents/a6000/work/camara-integrado (rama cfw/422-integrado)
y usas el emulador de máquina completa de /home/nicolas/Documents/a6000/work/auditoria-427-codex/scripts/emu (completa.py, api.py).
Lee primero: reports/arnes-a-emulador-20261208.md, scripts/emu_pruebas/README.md, ../auditoria-427-codex/docs/emu/DIVERGENCIAS.md.

Reglas:
- Fidelidad: el emulador solo puede modelar datos verificados de la cámara (volcados, bytes, decompilación). Lo que no se pueda verificar
  se deja sin modelar o se marca NO_VERIFICADO. Toda divergencia nueva entra en DIVERGENCIAS.md con ID, evidencia, riesgo y cómo se detecta.
- Ingeniería inversa: REA primero (MCP `rea`); Ghidra `silent-liro.gpr` (solo lectura) de respaldo. Lo decisivo, contra bytes.
- Nada en la cámara física: ni instalar, ni flashear, ni SWD. Si necesitas un dato de la cámara, para y di exactamente qué lectura hace falta.
- Una sola QEMU a la vez (unos 1,5 GB cada una; la máquina tiene 15 GB). Mata procesos por PID; nunca `pkill -f` ni esperas con `pgrep -f` cuyo
  patrón aparezca en tu propio comando. No pares la CPU con gdb durante la captura (deja «Procesando…»); gdb se suelta antes de la exposición.
- Motor: `sh scripts/emu_pruebas/prepara_maq.sh` y `A6000_COMPLETO=~/.cache/a6000-emu/maq-pruebas`. NAND sellada de la 4.34:
  build/emu434/usb/escalera.nand (se copia, nunca se arranca la maestra). Paquete: build/cfw434/final/package-4.34/firmware_packed.dat.
- Cambios de comportamiento: primero la prueba que falla y luego el arreglo. Ejecuta tests relevantes y ruff.
- Al terminar: informe en reports/, fila en docs/PENDIENTES.md (ID, origen, criterio de cierre) y commit local en Conventional Commits. Sin push.
- Si tu contexto se acerca a 300k tokens, escribe un traspaso (qué está medido, qué falta, rutas) y para.
- Entrega: qué reprodujiste, con qué evidencia (rutas), qué arreglaste y qué queda NO_VERIFICADO.
```

### 5.1 E1 — escalera que se repite

```
Objetivo: que el emulador reproduzca lo que vio el usuario con la 4.34. La cámara no encendió tras el «Done» de la instalación por USB; el usuario
sacó la batería; arrancó la escalera (objetivo abierto ~15 s, apagado ~42 s, encendido ~15 s hasta la pantalla de fecha). Desde entonces cada
encendido repite la escalera y hay que sacar la batería. No son las apps (el usuario las borró).
Ya medido: interruptor off→on = reanudación en caliente; corte a 20 s del Done = la escalera se completa en el primer arranque en frío y sella
(build/emu434/corte20/corte.json). Herramienta: scripts/emu_pruebas/corte_bateria.py.
Corte a 45 s del Done (build/emu434/corte45/corte.json): nflasha5 queda en «prof» y cada arranque en frío se cuelga (RMEM#0, CPUs parked) y no apaga.
Falta lo que la cámara sí hace: tras repetir la escalera llega a la pantalla de fecha. Sigue desde ahí con cortes más tardíos.
Haz: (1) barrido de cortes de batería durante la escalera (antes y después de cada OFF_BY_BIS, durante «prof», tras «WBI0» sin sellar) con 3 arranques
en frío y apagados con el interruptor entre medias; anota el peldaño de nflasha5 tras cada uno (vuélcalo de la NAND, sector 0, tabla de
reinicia_escalera.py). (2) Busca el estado que hace que cada arranque repita la escalera y explica por qué Loader3/im.elf lo repiten (REA sobre Loader3
e im.elf; tema-15-escalera.md, D-17, D-35). (3) Si ningún corte lo reproduce, prueba el estado de /setting de la cámara (build/cfw434/setting.log: first_ssboot
presente, sin iniok, init_bk.bak truncado) y de nflasha17. (4) Da la receta de recuperación para la cámara (p. ej. reinicia_escalera.py, que reescribe
invl sin reinstalar) validada en el emulador, y la condición exacta que la cámara debe cumplir (no tocar durante ≥ X min, batería llena).
Criterio de cierre: una secuencia en QEMU que repita la escalera en cada arranque como la cámara, o la lectura concreta de la cámara que falta para fijarla.
```

### 5.2 E2 — medida de luz (OPD) para Min.SS con ISO AUTO

```
Objetivo: que la AE de av-cam en la máquina completa mida la escena del sensor como en la cámara, para probar Min.SS con luz real.
Hoy: con SENSOR=escena.png la vista en vivo la pinta, pero la AE se queda en 30 s / ISO 6400 (build/emu434/s1). La decisión (SS, ISO) es
0x437B061C; el gancho de Min.SS está en 0x437B0754 (scripts/gui/min_ss_patch.py). Simular luz con gdb dentro de esa sola función no vale: la
captura se cuelga también de fábrica (reports/cfw-432-emulador-20261208.md § Min.SS 4.34).
Haz: (1) RE de la cadena de medida: quién produce lo que lee la AE (IDT/IDT_OPD, KickFOPD, out_opd_cc/out_opd_ec; analysis/s89_idt, analysis/s120_idt_opd,
docs/capture/s120-idt-opd.md) hasta el primer valor de luminancia que consume la AE; direcciones, formato, cuándo se lee. (2) Mira qué deja hoy QEMU en
esos sitios (memoria/MMIO de cxd90014-aif/-sa; DIVERGENCIAS D-06 y D-08). (3) Modela en QEMU solo lo verificado: la salida de la medida a partir de la
luminancia del lv-source, con una palanca que se pueda apagar. Si un dato no se puede verificar (escala, ventanas), márcalo NO_VERIFICADO y calíbralo
con un ARW real de la A6000 cuyo EXIF da Tv/ISO/F (analysis/camera-dumps/**/*.ARW): la exposición elegida por el emulador debe acercarse a la del EXIF.
(4) Con el modelo, en A con ISO AUTO: Min.SS Off / 1/125 / 1/1000 en escena clara y tenue; ISO fijo 25600; volver a ISO AUTO. Compara con lo que contó
el usuario (con 25600 se respetaba; con ISO AUTO no, y no vuelve).
Criterio de cierre: AE que responde a la escena con la exposición del EXIF real dentro de un margen escrito, y las tomas de Min.SS medidas.
```

### 5.3 E3 — salto de A a P

```
Objetivo: reproducir que en modo A la pantalla muestra P un segundo y vuelve a A (CFW 4.34 en la cámara; no se sabe si pasaba con la 4.27).
Hoy: no aparece en QEMU en 90 s con medio disparo, foto y rueda (scripts/emu_pruebas/vigila_modo.py, build/emu434/p2/modo).
Haz: (1) Barre en QEMU los desencadenantes: cambiar ISO (AUTO ↔ fijo, por menú y Fn), cambiar Min.SS, entrar y salir de menús y de la carpeta CFW,
compensación, apagar la pantalla, medio disparo largo, foto. Hazlo con y sin escena en el sensor y, si E2 ya está, con la AE real. (2) Compara con la
4.27 y con fábrica (sin CFW) para saber si es del CFW. (3) Si aparece, localiza quién pinta el icono de modo (viewUnified*, libObj; lectura del dial y
del modo de exposición) y qué lo cambia; si es un gancho del CFW (Min.SS lee Backup en cada llamada; Film/PP/FB tocan libObj/viewUnified), demuéstralo
con bytes y una prueba. Criterio de cierre: desencadenante reproducido y causa con evidencia, o la pregunta concreta para el usuario.
```

### 5.4 E4 — Focus Bracket

```
Objetivo: que Focus Bracket haga N tomas con el enfoque movido con un pulso, demostrado en el emulador, y saber si la cámara toma la misma ruta.
Hoy: un pulso da 1 foto. El manejador 0x67DBF0 de libObj (base 0x5A84000 en im.elf, sacada de la WBI con snapram.py) lee la propiedad 0x109 = 1
y sale por la rama de error de la línea 0x174; no llega a los sitios enganchados 0x67DD50/58 ni a la cueva 0x264ED8. El autodisparador de fábrica
tampoco dispara en el emulador (EMU-FID-AUTODISPARADOR); captureStart (0xF36DE) pone 0x109 = 0 (docs/capture-pipeline.md).
Diseño: scripts/g57/focus_bracket_serie.py; tests tests/g57; informe reports/cfw-432-emulador-20261208.md § Focus Bracket.
Haz: (1) RE de la propiedad 0x109: quién la pone a 1 y a 0, y en qué estado está en la cámara al disparar con y sin autodisparador (volcados de
analysis/camera-dumps si los hay; si no, dilo). (2) Decide con evidencia si 0x109 = 1 es divergencia del emulador (y corrígela en el modelo) o si es
lo que hace la cámara (y entonces la serie debe engancharse en otra ruta del disparo: la que emite 0x3100:0x750a fuera de libObj). (3) Con la ruta
buena, prueba en QEMU N = 3 con paso Grueso: tres JPEG y tramas 0x1D de enfoque entre tomas. Criterio de cierre: serie de N tomas en QEMU con la ruta
que usa la cámara, o el dato de cámara que falta.
```

### 5.5 E5 — looks de Film

```
Objetivo: que los looks de Film se vean como su referencia.
Los looks se aplican en el núcleo BIONZ (film_patch: LUT + curva tras la gamma), que QEMU no emula. Ya hay medida en la cámara:
reports/film-tomas-vs-referencia-20261202.md (38 looks, ΔE2000 6–16 entre la foto real y la referencia; DRO=3 sale +2,7 L* más claro, Portra casi gris,
sesgo −2,7 en b*; invertir la receta en la LUT falló). Modelos: scripts/lut/sosang_a6000.py (aplica_hw), scripts/lut/film_userland.py (RECIPELAB, FILAS),
scripts/gui/isp/modelo.py (gamma y matriz reales). Tomas: test images/01-12-2026 (no versionadas).
Haz: (1) Reproduce offline, con el modelo, la diferencia medida (que aplica_hw + receta prediga la foto real). (2) Separa causas: DRO de la receta,
A-B/G-M, orden LUT/curva/gamma en el núcleo, rango de la LUT 5×9×9. (3) Propón un arreglo de RECIPELAB y/o de la LUT que baje el ΔE predicho de cada
look, con prueba que falle antes y pase después, y una lista corta de tomas para confirmarlo en la cámara (sin hacerlas). (4) Solo si aporta: un revelador
APROX del still-source en el emulador según el look del Backup, marcado como modelo del CFW y no del BIONZ.
Criterio de cierre: ΔE predicho por look antes/después y el plan de tomas de confirmación.
```
