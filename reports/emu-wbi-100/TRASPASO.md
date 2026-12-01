# EMU-WBI-100 — informe de traspaso (cierre de la sesión de orquestación, 01-12-2026)

Para el siguiente agente: lee esto entero antes de tocar nada. Es el estado real, con evidencia y con
lo que falta. Todo lo demás está en `reports/emu-wbi-100/` (tablero, correcciones, un informe por tema)
y en `docs/PENDIENTES.md` (filas `EMU-WBI-*`, `ARNES-*`, `T5x-*`).

## Encargo

Que el emulador de `scripts/emu/` **selle una WBI1 idéntica a la de la cámara y la reanude con el mismo
comportamiento y la misma exigencia**. Caso guía CAM-418: el CFW 4.19/4.20 sellado en el PC reanuda en la
cámara y a ~20 s se apaga con `EV OFF add_off_factor: 0x13` tras `IM_RES_CMP -> ACT_ALL`, luego
`go inact_app(active) by check: 0x1`, `add_off_factor: 0x1d` y `setting SUS_ERROR` (apagado frío).
Prohibido tocar la cámara; nada se instala sin cumplir (1) y (2) y con autorización del usuario.

## Estado de los cuatro criterios

| # | Criterio | Estado | Evidencia |
|---|---|---|---|
| 1 | 4.20 reproduce / 4.11 genuina no | **A MEDIAS** | Con la 4.20 el emulador escribe la cadena completa (`0x13`→`by check: 0x1`→`0x1d`→`SUS_ERROR`, temas 50/51/55). Con la **4.11 real también**, y la cámara con 4.11 no: falta el paso `T55-1` |
| 2 | Causa exacta y 4.20' sin apagado | **PENDIENTE** | La causa está acotada (fase del LC y valor de caja en la ventana), pero no hay 4.21 candidato verificado |
| 3 | `audita_wbi` con 0 no explicadas | **CUMPLIDO** | `audita_wbi.py --veredicto` → `SIN DIFERENCIAS NO EXPLICADAS: 0 de 20 casillas`, 24 parches aplican en orden de `orden.txt`, salida 0 (verificado por el orquestador) |
| 4 | Informe, PENDIENTES, tests, commit+push | **CUMPLIDO Y VIVO** | 10 commits en `origin/main` (último `e1660850`), ~40 ficheros de test, filas de PENDIENTES con criterio de cierre |

## La cadena causal, medida (esto es lo importante)

1. **El factor 19 solo lo emite upm**: `k_upm_apicb_heat_alert_self_get` (.text+0x520; el `mov r2,#0x13`
   está en +0x71c). Ningún binario de userland pasa 19 (inventario de los 32 sitios del literal).
2. **Decide la temperatura de caja** que av-cam publica en `0x2802DF/0x2802E0` ({validez,00,código u16}).
   Publicador: `av-cam 0x4398CA74`; cliente: `upm.ko` fichero `0x81A8` → `.data+0x346`.
   Umbral medido: **nivel 5 (dispara 19) con código en [0,200]; no dispara con 424 ni con 637.**
3. **Los térmicos sellados son idénticos** en la 4.11 de la cámara y en la 4.20 del PC
   (`+0x346=0x027d0001`, `+0x348/+0x390=0x0001027d`, `+0x3bc=0x67`, `+0x130=3`), y el spool
   `g_off_factor` también (`0x27/0x1c/0x20`). Lo único que difiere en el sello es el GIC
   `save[5]` = `0xe0000403` (cámara; LDEC 171 y NANDC 172 enmascaradas) vs `0xe0001c03` (PC).
   El parche `122` corrige el sellado.
4. **La variable real es la fase del LC respecto de `ACT_ALL`**: en la cámara con sello del PC,
   `LC start.` (arranque de av-cam, «Liro Start», 113 kthreads `liro-kliro_N`) ocurre **+1 474 ms
   después** de `ACT_ALL` y 36,0 ms después llega el 19; con sello de cámara (4.11 real, 4.12) ocurre
   **antes** (−926 ms) y no hay 0x13 ni SUS_ERROR.
5. En el emulador el LC entra **siempre antes** de `ACT_ALL` (por la reanudación de PM) y `entry_resume`
   tarda **89,7 ms** (42,1 de trabajo + 47,3 dormido con tick cada 4-6 ms) frente a **13,2 ms** de la
   cámara. Con el modelo del sub-micro reiniciado (`experimental/151`) la 4.20 reproduce… y la 4.11
   también, porque ese margen de tiempo le da ventana.

## Correcciones de premisa (importantes; ya en `correcciones.md`)

- **C-1**: la tabla de factores de `libObj.so` (offsets `0xfcc1a0`/`0xfcc350`, 36×12 B) dice
  **19 = `OFF_BY_BOX_THERMAL`** y **29 = `OFF_BY_MEDIA_THERMAL`** (10 = `OFF_BY_CEC_STB`).
  Los informes 12 y 17 la daban desplazada: quedan corregidos. Se lee con `PT_LOAD` (el segundo
  desplaza 0x8000, por eso VA≠offset).
- **C-2**: `analysis/camera-dumps/20261128-reanudacion-normal` **es del 4.09**, no de la 4.11
  (4.10 instalado 10:34; 4.11 a las 19:02; WBI volcada 19:41). Los anillos de la **4.11 real y de la
  4.12 sí traen `LC start.`** (antes de `ACT_ALL`) y cero `0x13`/`SUS_ERROR` en 11-74 s.
- `upm.ko` es **ARM** (no Thumb): desensamblar en `CS_MODE_ARM` o se lee basura.
- `DmmConfig.bin` de la cámara **no** contiene `0xA00000`×7 ni `0xAF000`×2 (premisa vieja del repo).
- Las «4 palabras de upm» no son térmicas: `bfkey`, máscara de causas, tipo de alimentación y gear DFS.

## Último turno: tema 56 (diagnóstico de T55-1, cerrado sin aplicar)

`reports/emu-wbi-100/tema-56-temporizacion.md`, sonda opt-in `maquina/experimental/157-sonda-orden-temporal.patch`.

- La espera dormida de `thread_resume` **no es de un dispositivo**: cero MMIO a sub-micro/CAIF/PMIC/NAND/DMAC/LDEC;
  las 4 CPU en `halted`, despertadas solo por los ticks de 10 ms (`irq 153/156` y `157`), igual que en la cámara.
- El exceso es **del modelo**: el invitado escribe una vez por línea de 32 B en la ventana de mantenimiento de caché
  del PL310 (`0xf8002730/770/7b0`), ~900 accesos/ms, 254 385 en 320 ms; cada salida MMIO de TCG ≈1,2 µs
  (INFERIDO del ritmo) ⇒ ~90 ms, el exceso medido.
- Intento de corrección (RAM no alineada superpuesta en 0x730) **rompe el arranque** y se revirtió. El diff correcto
  (RAM base alineada + IO superpuesto en 0x000-0x730) está en §5 del tema 56; se aplicó como parche `158` y quedó en
  `maquina/experimental/` porque el tema 59 demuestra que la página compartida pasa por subpágina y no quita el coste.

## El siguiente paso exacto (T56-1 → T55-1, bloqueante)

El diff de §5 se aplicó como parche `158` y **queda archivado en `maquina/experimental/`**: el tema 59
demuestra que la página de 4 KiB compartida con el registro pasa por subpágina y no entra en el camino rápido de
TCG, así que la geometría cambia pero el coste no. No entra en `orden.txt` (la pila sigue en 24 parches) hasta
que una medida lo desmienta.

La medida que cierra T56-1 → T55-1 exige una NAND con la **4.20** y otra con la **4.11 real**. Se fabrican sin cámara
con `scripts/emu/completa.py nand/escalera` + `scripts/emu/instala_paquete_nand.py`, pero **hoy faltan los bytes de
partida**: `build/wbi_propio/*/package-*` solo tiene `SHA256SUMS`, el volcado `nflasha5` de la 4.11 no está y no hay
ninguna NAND 4.20 en el equipo (tema 78 §2). `-icount auto` y `shift=6` se probaron y **el invitado no pasa de
`LD3`**; la ventana con la 3.21 es 199,826 ms, reproducible al µs (tema 78 §1). Criterio de cierre, medido: **4.20
reproduce la cadena y 4.11 real no**. Después, generar el **4.21 candidato** con
`scripts/gui/build_package_wbi_propio.py --sellada-pc` (existe en este repo; sus entradas `TAR_BIS`/`NFLASHA5` son
las que faltan) y demostrar que reanuda sin apagado (criterio 2).

El cierre de la oleada del 01-12 (pruebas, parches archivados y bloqueos) está en
`reports/emu-wbi-100/tema-77-cierre-integracion.md`.

## Repositorio del emulador

Repo privado `nicolvus/a6000-emulador`: a6k-emulator 28455f9 (Kagander, GPLv2) con los 24 parches de
`orden.txt` aplicados como commits, más `arnes/` (scripts/emu, scripts/wbi, tests, informes). Sin firmware,
NAND ni volcados de cámara. Las fuentes de verdad siguen en este repo; aquel es copia para compartir/compilar.

## Herramientas y cómo se trabaja aquí

- Emulador: `python3 scripts/emu/completa.py {montar,nand,escalera,arrancar,registro,dmesg,vuelca}` con
  `A6000_COMPLETO` propio. **Clonar el árbol con `cp -a --reflink=always`** (btrfs, instantáneo) y no
  pisar el de otro agente. `montar.sh` aplica `scripts/emu/maquina/orden.txt` (24 parches) con `--fuzz=0`
  y aborta si un `*.patch` no está listado; los que no aplican van a `maquina/experimental/`.
- Medición: `scripts/wbi/diff_boottime.py` (anillo+klog normalizados; el anillo es `{u64 t, char txt[0x40]}`,
  `t` en ns desde el reset y con varios ciclos), `scripts/wbi/diff_ram.py`, `scripts/wbi/audita_wbi.py
  --veredicto`, `scripts/wbi/upm_modulo.py`, `snapram.py`, `hilos_wbi.py`.
- Prueba de humo: `pytest tests/test_emu_wbi_46_pila_humo.py` con `A6000_EMU_HUMO=1` (exige
  `LD3: Load Image`, `liro resume complete`, `Restarting tasks`, `ACT_ALL` y `EV` en el anillo).
- Sondas opt-in ya hechas: `130` térmica, `139` trama, `142` térmica instantánea, `145` IRQ del LDEC,
  `151` sub-micro reiniciado, `152` despacho ORIL, `155` `entry_resume`, `126` MMIO/trampa.
- Antes de cada commit: `check_order.py`, `pytest tests/test_order.py`, ruff; después de tocar `.md`
  indexado: `scripts/knowledge/{index_docs,build_graph,export_corrections}.py` y
  `analysis/s400_open_questions_triage/extend_triage.py`.
- Trampas aprendidas: `montar.sh` compilaba QEMU antes de rehacer `a6kcopy` (un montaje a medias paraba
  en «stage 1», arreglado por `146`); `-global` no sirve para propiedades de máquina; el plugin `a6ktrace`
  frena ~50×; matar QEMU **por PID** y nunca `pkill -f`; memoria del anfitrión justa (un QEMU por agente,
  `free -m` ≥ 2500).

## Lo que NO está demostrado (no lo presentes como hecho)

- Que la 4.11 real sea inmune **por la fase del LC** es la explicación con más apoyo, pero el mecanismo
  íntimo (por qué el sello del PC retrasa el despacho a la activación de app) sigue abierto (`T54-1/2/3`).
- El código de caja real de la cámara en el instante del 19 no se ha leído: se deduce del umbral
  (0 ≤ código ≤ 200; candidato único 0 = trama aún no medida).
- El patrón de sellado del PC que produce la fase mala no está identificado (`T53-3`), luego **no hay
  todavía una corrección de sellado verificada** para el criterio 2.
