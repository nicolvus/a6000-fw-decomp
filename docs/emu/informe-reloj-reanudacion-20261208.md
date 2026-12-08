# `-icount` no arranca esta máquina; la palanca del reloj de la reanudación no mueve el oops

**Fecha:** 08-12-2026 (noche, 4) · **Rama:** `cfw/emu-fidelidad` · **Pila:** `orden.txt` hasta `200`
· **Encargo:** (1) decidir por qué `-icount` no llega a la pantalla de disparo y si es un fallo del
modelo; (2) añadir una palanca que cambie cuánto trabajo del invitado cabe por milisegundo virtual
**solo** en la ventana de la reanudación y medir si eso mueve la carrera que dispara el oops de
`liro-kliro_99` (D-37 / EMU-FID-LIRO-OOPS).

Números crudos: `runs/icount-f1-{s0,s3,auto}/sonda.jsonl`, `runs/icount-fase1-ref/`,
`runs/f2-{f1,f05,f2}-16/perfil.json` y `runs/f2-*-16/b*/{reloj.txt,klog.txt,vm/qemu.log}`.

---

## 1. `-icount`: el invitado muere en la reanudación, con la MMU, no en un dispositivo

### 1.1 Con qué se midió

Sonda `sonda_icount.py` (scratchpad, **fuera del repo**): copia del perfil «cámara en uso»
(`completa.copia_perfil`), `-icount <modo>` + `-s` (gdbstub en 1234) + `-trace
enable=cxd4115_fire,file=…`, consola por `A6K_DEBUG_CONSOLE=1`, y cada 20-30 s:

* anillo klog del invitado (0x834E0000) volcado **por gdb** (`dump binary memory`), no por el
  monitor, para que la medida no dependa de que el monitor conteste;
* `info threads` + `thread apply all info registers` + `thread apply all x/8i $pc` de **las cuatro**
  CPU;
* por el monitor: `info status` y `screendump` **cronometrados** (es la señal de «el monitor no
  responde»), y el PNG con `negra`/`dialogo`/`brillo`;
* tamaño de la consola y número de líneas del `fire.log` (fuegos del bloque `cxd4115`).

Parada por PID y borrado de `*.nand` y `sd.img` al terminar cada corrida.

### 1.2 Resultado

| corrida | `-icount` | consola (última línea) | klog | CPU0 | CPU1-3 | fuegos `cxd4115` | monitor | pantalla |
|---|---|---|---|---|---|---|---|---|
| `runs/icount-f1-s0` | `shift=0` | `[ 0.949532] Restarting system.` y el `LD3: Load Image WBI1 MODE#11 (RMEM lost): 999 sections, 0xa576000 bytes, resume vector 0x800523bc` del modelo | **0 líneas** | `0xffff0010` | `0x8004e738` (halted) | 292, **congelados** | `info status` 0,3-0,5 ms; `screendump` 4-56 ms | negra (PNG 973 B) |
| `runs/icount-f1-s3` | `shift=3` | idem | 0 | idem | idem | 1 879, congelados | 0,3 ms | negra |
| `runs/icount-f1-auto` | `auto` | idem | 0 | idem | idem | 2 574, congelados | 0,3 ms | negra |
| `runs/icount-fase1-ref` | — (control) | arranque completo hasta `init` | 166 líneas | `0x40049e9c` | idem | 664 866 a t=18 s | 0,2-0,4 ms | la de siempre |

Muestreo cada 20-30 s durante 211 s (`shift=0`), 60 s (`shift=3`) y 60 s (`auto`): el PC no cambia
y el klog no crece ni una línea. Tres modos, tres veces el mismo sitio.

### 1.3 Lo que se cae de la nota vieja

**El monitor no deja de responder**: contesta `info status` en 0,3-0,5 ms y el `screendump` en
4-56 ms en las tres corridas. Lo que no hay es imagen, porque el invitado no llega a pintar. La
frase «el monitor deja de responder» de §17.27(f) era una inferencia del PNG congelado.

### 1.4 Dónde se para, exacto

CPU0 está en modo **ABT** en el vector de *data abort* `0xffff0010` (`b 0xffff0280`), con
`sp_abt=0`, `lr=0xffff028c`, `SCTLR_S=0x10c5387d` (MMU encendida), `DFSR_S=0x817` (*translation
fault* **de escritura**, `DFAR_S=0`) e `IFSR_S=0x2d` (*permission fault*, sección) con
`IFAR_S=0x80052484`. El manejador `0xffff0280` empieza con `sub lr,lr,#8` / `stm sp,{r0,lr}`:
escribe en la dirección 0 (porque `sp=0`) → *data abort* dentro del *data abort* → bucle infinito.
Las otras tres CPU siguen en el reposo del núcleo de la **etapa 1** (`0x8004e738`,
`ldr r3,[r2,#12]`): la reanudación nunca las saca de ahí.

**De dónde viene ese vector.** El invitado venía del código de reanudación del núcleo en VA
`0x400523bc` (PA `0x800523bc`, el `resume vector` que imprime el modelo):

```
0x400523d0  bl 0x40049a4c                  ; flush de caché
0x400523e0  mcr p15,0,r0,c8,c7,0           ; invalida TLB
0x400523e4  mrc p15,0,r0,c1,c0,0
0x400523e8  bic r0,r0,#7                   ; MMU y D-cache fuera
0x400523f0  mcr p15,0,r0,c1,c0,0
0x40052404  ldr r0,[pc,#144]               ; contexto salvado
0x40052410  mcr p15,0,r2,c3,c0,0           ; DACR
0x40052414  mcr p15,0,r3,c1,c0,2           ; aux
0x40052420  mcr p15,0,r5,c2,c0,0           ; TTBR0  (0x8db3804a)
0x40052424  mcr p15,0,r6,c2,c0,1           ; TTBR1  (0x8003404a)
...
0x40052440  ldm r0!,{r2,r3,sp}              ; sp salvado
0x4005245c  orr r3,r3,#32
0x40052460  mcr p15,0,r3,c1,c0,1           ; MMU otra vez encendida
0x40052464  b 0x40052480
0x40052484  <-- el fetch falla con permission fault (IFSR 0x2d, IFAR 0x80052484)
```

El primer fallo es del camino MMU/reanudación del propio núcleo, **antes** de que exista una pila
de excepción utilizable (`sp_abt=0`): cualquier fallo ahí es terminal.

### 1.5 Ningún dispositivo en el camino

En el momento de pararse:

* las 16 parejas de registros del bloque `cxd4115` (0xF2403000) leen **0**, y el vigilante
  (0xF2402000) también (`xp /32wx` por el monitor);
* no hay **ningún** `cxd4115_fire` nuevo desde el salto `LD3` (292 / 1 879 / 2 574 = los del primer
  cargador, congelados en las tres corridas);
* el modelo no imprime una línea más: la consola se queda donde la dejó el cargador.

### 1.6 Dictamen

**Límite de `-icount` con esta máquina, no un fallo del modelo.** No hay temporizador, ni IRQ, ni
NAND, ni watchdog en el camino del fallo: es el cambio de MMU de la reanudación con una pila de
excepción que todavía vale 0. No se toca nada por esta vía; el conteo de instrucciones se sigue
haciendo con `A6K_SIN_CADENA=1` (palanca `198`), que no altera el reloj.

---

## 2. La palanca `200`: `A6K_RELOJ_DILATA`

### 2.1 Qué hace

`scripts/emu/maquina/200-palanca-reloj-dilata.patch`, al final de `orden.txt`, **apagado por
omisión**:

* `qemu/hw/timer/cxd4115_timer.c` + `qemu/include/hw/arm/a6k_reloj.h`: la base de tiempo del bloque
  se escala por `num/den` en `chan_count` y `chan_rearm`, con **rebasado** de cada canal al abrir y
  al cerrar la ventana (el contador no salta, solo cambia de pendiente). Se escalan **todas** las
  instancias, también el vigilante: si se dejara en ms virtuales, su umbral dejaría de medir ms del
  invitado y la palanca lo haría más permisivo por la puerta de atrás. Su `cmp`, su IRQ y su
  reinicio no se tocan (medido con factor 2: vence a los **250 ms virtuales**, que son los mismos
  **500,5 ms del invitado**). Con la palanca apagada, los dos conversores devuelven su argumento
  **sin ejecutar la multiplicación**.
* `qemu/hw/arm/sony_a6000.c`: la ventana la **abre un gancho de escritura** sobre el anillo del klog
  (0x834E0000: 128 KiB de DDR servidos por una región de E/S solapada que reenvía a la RAM byte a
  byte, el mismo patrón que `A6K_WATCH_CALIDA` de la `199`) en el instante en que el invitado
  escribe la línea `liro resume`, y la **cierra** un latido de 2 ms **1 s después** de `liro resume
  complete`. Al reiniciarse el SoC se cierra y no se vuelve a abrir en ese proceso.
* `A6K_RELOJ_DILATA=<factor>` (0 < f ≤ 100; **factor 1 = no se crea nada**, ni gancho ni
  aritmética) y `A6K_RELOJ_DILATA_FICHERO=<ruta>` (una línea `t=<ms virtuales> …` por evento).

**Por qué el gancho y no el latido.** Medido en `runs/f2-{f2,f1,f05}-16`: el latido de 2 ms se
retrasa como máximo **607-1 737 ms** por arranque con dos QEMU a la vez (mediana 682-1 145 ms). Con
ese retraso la ventana se abriría **después** de la carrera que se quiere medir. El gancho la abre
en la propia escritura, en el contexto de la vCPU.

### 2.2 Aviso de lectura: el reloj del invitado salta dentro del resume

`runs/f2-humo-hook`: `liro resume` y `liro resume complete` se escriben en el **mismo** ms virtual
(`t=8734`) mientras sus sellos de klog son 3,866709 y 3,969202 → el reloj del invitado salta
**~100 ms en menos de 1 ms virtual**. Por eso la ventana se ancla en el reloj virtual de QEMU y el
tramo `cp_backup` → `liro resume complete` **no es tiempo transcurrido**: sirve para comparar
arranques, no para hablar de milisegundos reales.

### 2.3 La medida

`completa.arranques_perfil(16, …, hilos=2)` sobre copias del perfil «cámara en uso» con la SD de la
cámara. El defecto es la tanda de cierre de D-37 (`runs/liro-wbi-16-limpio-20261208-1305`, misma
pila hasta `199`).

| tanda | `A6K_RELOJ_DILATA` | oops | trampa `0x43a3aa5a` | reinicios del vigilante | sin pantalla | sin foto | tramo del klog (mediana) |
|---|---|---|---|---|---|---|---|
| `runs/liro-wbi-16-limpio-20261208-1305` | — (defecto) | 8/16 | 7/16 | 7/16 | 2 | 4 | — |
| `runs/f2-f1-16` | `1` | 6/16 | 6/16 | 4/16 | 2 | 3 | 141,1 ms |
| `runs/f2-f05-16` | `0,5` | 6/16 | 6/16 | 8/16 | 8 | 12 | 207,5 ms |
| `runs/f2-f2-16` | `2` | 9/16 | 7/16 | 13/16 | 4 | 10 | 152,6 ms |

Con `hilos=2` y n=16, la horquilla del 95 % de una proporción del 50 % es **4-12 de 16**: 6, 9 y 8
son el mismo número. **Ningún factor baja a 0/16.**

Dos cosas más, que son parte del resultado:

* **El factor 1 es el defecto, y se demuestra.** Cada uno de los 16 arranques de `runs/f2-f1-16`
  deja en su `qemu.log` `200 A6K_RELOJ_DILATA=1 es el factor 1: no se enciende ningún gancho y el
  reloj queda como el defecto`; no hay ninguna línea `200 reloj: ventana …`, no hay `reloj.txt` y no
  hay latido (`hueco=None`). Es la misma ruta que sin variable (early return antes de crear la
  región de E/S y el temporizador) y la guardia lo fija: `tests/emu/test_palanca_reloj_dilata.py`
  (11 verdes).
* **La palanca no es gratis para el invitado.** Al cambiar la pendiente del reloj, el núcleo se
  queda con cuentas que no cuadran: los avisos `hwtimer_on: counter(…) has caught up expire(…)`
  pasan de mediana **11,5** por `klog` (defecto) y **12,5** (factor 1) a **18,0** (0,5) y **55,5**
  (2, máx 621), y las líneas de `clocksource`/`timekeeping` de 16 y 10 a 24 y 40. O sea: la
  palanca mueve el reloj **y, de paso, el estado del invitado**, así que tampoco es un instrumento
  limpio para separar «reloj» de «trabajo».
* **Los recuentos que dependen de un tope de reloj de pared se mueven solos.** Con factor 0,5 el
  invitado tarda el doble en su propio tiempo: `sin pantalla` pasa de 2/16 a **8/16** y `sin foto`
  de 4/16 a 12/16, sin que eso diga nada de la carrera (`arranques_perfil` espera 60 s de reloj de
  pared para la pantalla y 3×20 s para la foto).

### 2.4 Veredicto

**La hipótesis cae, con los números:** mover la proporción entre el reloj virtual y el trabajo del
invitado por un factor 2 en cualquiera de los dos sentidos **no cambia el orden de la carrera**. De
16 arranques: 8 (defecto), 6 (0,5), 6 (1) y 9 (2); ni un factor baja a 0, y el que sube (2) sube
también los reinicios (7 → 13) y los avisos de tiempo del propio núcleo. El 0 de 16 no se alcanza
sin inventar conducta: D-37 se queda como está —**carrera del invitado, causa en bytes, modelo sin
tocar**— y lo que se tacha es la última vía del lado del modelo, «límite de TCG demostrado»: el
reloj del invitado no es la variable que decide el orden en [0,5, 2].

**Para repetirlo:**

```
A6K_RELOJ_DILATA=2 A6K_RELOJ_DILATA_FICHERO=$PWD/runs/x/b{i}/reloj.txt \
  python3 -c "import completa; completa.arranques_perfil(16, 'runs/x', hilos=2, env_extra={...})"
```

Los `.nand` y el `sd.img` de cada corrida se borran al terminar; quedan `perfil.json`, `klog.txt` y
`reloj.txt`.

## 3. T-B: cuánto se acercan los tiempos a la cámara con la palanca puesta

La pregunta de T-B no es el oops sino la **fidelidad del tiempo**: la cámara hace el tramo
`cp_backup`→`liro resume complete` en **30,469 ms**
(`analysis/camera-dumps/senser-shell-20261020-180946/shell.txt:27553→27555`) y aquí se hacen 111-279 ms.
¿Algún factor de la palanca lo acerca?

Se midió **intercalado** —una vuelta = un arranque de cada brazo, 4 vueltas, un QEMU a la vez,
`runs/tb-inter/{medidas.jsonl,resumen_tb.json}`— porque la tanda secuencial ya había delatado el
confusor: el **mismo** brazo (factor 1, idéntico al defecto por construcción) dio mediana de tramo
**117 ms** a las 12:10 (`runs/tb--`, 6 arranques) y **224 ms** a las 12:12-12:20 (`runs/tb-1`, 6
arranques) con el otro subagente corriendo dos QEMU.

| brazo | tramo (ms del invitado) | mediana | oops | reinicios | pantalla (s) | foto (s) |
|---|---|---|---|---|---|---|
| sin palanca | 118,7 · 130,8 · 169,5 · 199,8 | **150,2** | 2/4 | 1 | 33,2 · 18,1 · — · 24,1 | — · 3,2 · — · 4,0 |
| factor 1 | 92,5 · 100,0 · 177,4 · 209,2 | **138,7** | 4/4 | 4 | 32,6 · 41,1 · 28,7 · — | — · 3,6 · 3,2 · — |
| factor 0,5 | 95,8 · 149,6 · 270,2 | **149,6** | 1/3 | 2 | — · — · 30,7 | — · — · 4,0 |
| factor 2 | 108,6 · 118,1 · 170,0 · 193,1 | **144,1** | 1/4 | 3 | 30,4 · 42,9 · 26,2 · 20,1 | 2,8 · 3,6 · — · 3,6 |

`tiempos_arranque("perfil", …)` (cotas del test: pantalla ≤ 60 s, foto ≤ 4,0 s): **20,1 / 4,4** sin
palanca (la foto **fuera de cota**), **18,1 / 3,2** con 1, **38,7 / 3,2** con 0,5 y **18,2 / 4,0** con 2
(justo en la cota). Cámara: 45 s a pantalla y 3,2 s de foto (`runs/d33-final`).

**Veredicto.** La palanca no acerca la ventana del invitado: las cuatro medianas están en 4,5-4,9× los
30,469 ms y el brazo que más se acerca (138,7 ms) es el que no hace nada; el rango dentro de un brazo
(92,5-270,2) es más ancho que la diferencia entre brazos. Y no puede acercarla: dentro de un arranque
las dos líneas caen en el **mismo ms virtual** (`runs/f2-humo-hook`, t=8734), o sea que casi todo lo
medido es el **salto del reloj del invitado** al restaurar su base de tiempo, que no depende de la
pendiente (con 0,5 no se reduce a la mitad: 149,6 ms). Con **0,5** sí se acercan los **tiempos de
pared** (38,7 s a pantalla contra los 45 s de la cámara, foto 3,2 s) **sin empeorar el oops** (20
arranques por brazo: 10/20, 10/20, 7/19, 10/20), pero es porque el invitado va la mitad de rápido en su
propio tiempo, no porque el emulador se parezca más a la cámara; el coste es un reloj del invitado más
ruidoso (`hwtimer_on` ×1,6 y `timekeeping` ×1,5).

**«El límite de TCG está demostrado»: NO.** Lo que mueve el tramo es la **carga del anfitrión** (el
mismo brazo da 117 y 224 ms según cuántos QEMU haya, y el tramo de cada arranque sigue su tiempo de
pared: 18,1 s → 118,7 ms, 33,2 s → 169,5 ms), así que haría falta anfitrión descargado, más repeticiones
y una sonda que separe el salto de reloj del tiempo ejecutado (la buena sería `-icount`, que no arranca:
§1). **Decisión:** la palanca `200` se queda en `orden.txt`, **apagada por omisión** —sin variable no
crea nada (ni región de E/S, ni temporizador, ni multiplicación; lo único de más es un `getenv`)— porque
es el único instrumento que mueve la proporción reloj del invitado / reloj virtual y el que ha dejado
medido el confusor de la carga. §17.32(c) de `docs/reports/emu-fidelidad.md`.
