# Tema 61 — El mecanismo íntimo: por qué el despacho de la tarea LC (`LC start.`) queda esperando a la activación de app

| | |
|---|---|
| Caso | EMU-WBI-100 / CAM-418 · **RE estática sobre los binarios del invitado** (sin cámara, sin QEMU, sin WBIs) |
| Fecha | 01-12-2026 |
| Estado | **PARCIAL con cambio de premisa**: la cadena Linux→ORIL→`main`→`act_tsk(1)`→cascada está **verificada en bytes**; la cascada de arranque **no incluye la tarea 0x41** (57 sitios de `act_tsk`, ninguno con 0x41), así que la compuerta no puede ser «despacho sí/no» sino el **arranque por objeto** (`sta_tsk(obj+0x14)`) o **una espera μITRON**, y el estado que la decide está en el *checkpoint* (`cp`) que `liro.ko` restaura — no en el `.bss` de av-cam, que no se sella |
| Parche | **ninguno** (solo lectura). Sonda propuesta en §6 (`158-*`, número a asignar por el integrador) |
| Herramienta | `arnes/analysis/emu-wbi-100/tema-61/cadena_lc.py` (regenera todas las anclas de §1) |
| Fuentes | `analysis/rea-independent/input/av-cam.bin` (sha256 `b60c845c…`, 11 427 236 B, el de la cámara), `…/fw321/…/kmod/liro.ko` (`7b108680…`), `…/kmod/upm.ko` (`6072d9e5…`) |
| No usados | WBI 4.11/4.19/4.20 y los `av-cam.bin` de 4.11 (`b8ad482f…`) y 4.20 (`88fb9415…`): **no están en disco** (§7) |

Etiquetas: **VERIFICADO EN BYTES** (leído/desensamblado por mí en esta sesión, con VA y bytes) · **MEDIDO** (medida ajena citada, con informe) · **INFERENCIA** · **HIPÓTESIS**.

---

## 0. Respuesta corta

1. **`entry_resume` (0x43541078) no es una reanudación: es un re-arranque.** Su cuerpo (0x43a3a98c) hace
   `mark(4,0x106)` · **`bl 0x4356082c`** · `mark(0x14,0x11a)`, y **0x4356082c es exactamente el `main` de
   av-cam** (el mismo destino del `blx` de `entry_main`, 0x4354105c). ⇒ **en cada reanudación, av-cam vuelve a
   ejecutar su inicialización entera, sin condición y sin mirar el argumento** (el `(1)` del klog lo ignora).
   **VERIFICADO EN BYTES** (§1.3).
2. `main` termina su cola con **`act_tsk(1)`** (0x43a3aa4e → wrapper 0x43560b94 = `ft[4]`) y la tarea 1 es la
   **secuencia de arranque** (fila `0x43FD144C`, entrada `0x43a3aa77`). Esa secuencia activa ~50 ids más
   (`0x43a467e2…0x43a46ba2`) y **nunca activa el 0x41**. **VERIFICADO EN BYTES** (§1.4-§1.5).
3. La tarea «Liro Start» (**id 0x41**, fila `0x43FD35D0`, entrada `0x43787f79`) solo puede arrancar por
   **`sta_tsk(obj->id)`** (un único sitio genérico, 0x43b2a162, con **28 llamadores**), por **`wup_tsk`**
   (6 sitios) o por la liberación de un objeto de espera. **VERIFICADO EN BYTES** (§1.6).
4. Todo el mundo μITRON (TCB, semáforos, flags, cyc/alm) vive **dentro del `cp` de av-cam**
   `[0x43F430D9, 0x4409CE00)` = 1 416 487 B, que `liro.ko` copia a un `vmalloc` en el suspend y restaura en el
   resume ⇒ **sí viaja en la WBI**, dentro del montón del núcleo, no como sección propia. **VERIFICADO EN
   BYTES** (cierra el hueco que el tema 43 dejó como «no viaja»).
5. Los objetos C++ (`.bss`, p.ej. `0x43E9xxxx`) **no** están en `cp`: se reconstruyen en cada re-arranque. Por
   tanto el estado que puede decidir la compuerta es **tabla μITRON restaurada**, no objeto reconstruido.
   **VERIFICADO EN BYTES** (§1.2, §1.7).
6. Con eso, el «mecanismo íntimo» queda acotado a **una espera/arranque μITRON leído del `cp` sellado** y hay
   tres candidatos con predicciones distintas (§3). El que mejor encaja con la fase medida (la LC entra
   ~100 ms *después* de que el re-arranque retorne, no dentro) es **(C): la LC espera la primera petición de
   la app y esa petición ya estaba pendiente en el sellado de la cámara**. **HIPÓTESIS**.
7. **Corrección de premisa para el arnés**: la «oleada de despacho» que T52-1/T54-1/T55-1 quieren quitar del
   modelo **es código del invitado** (`act_tsk(1)` incondicional en `main`). Acortar `entry_resume` a 13 ms
   (T55-1) **no la quita**; lo que el arnés no reproduce es la **compuerta**, no la oleada. **INFERENCIA**
   directa de §1.3-§1.4.

---

## 1. La cadena, en bytes

Todas las anclas las regenera `analysis/emu-wbi-100/tema-61/cadena_lc.py`.

### 1.1 Cabecera ORIL y tabla de API (`ft`)

`av-cam.bin` se carga en `0x43541000`; sus 4 primeros bytes son `0a 00 00 ea` (`b 0x43541030`) y en `+0x04`
está `"ORIL"` (`4c 49 52 4f`). La cabecera la parsea `tsk_entry` de `liro.ko` (`.init.text` 0x15c, exige
`[+0x04]=="ORIL"` y `[+0x08]==4`) y publica el mapa:

| VA | valor | qué |
|---|---|---|
| `0x4354100c` | `0x43541044` | `entry_pre` |
| `0x43541010` | `0x43541058` | **`entry_main`** (ARM: `f0 5f 2d e9` · `blx` → 0x4356082c) |
| `0x43541014` | `0x435410b4` | **descriptor de regiones** (lo usa `liro.ko`) |
| `0x43541018` | `0x43541068` | `entry_suspend` |
| `0x4354101c` | `0x43541078` | **`entry_resume`** |
| `0x43541020` | `0x43541088` | `entry_exit` |
| `0x43541024..2c` | `0x43541098/9c/a0` | `func1..3` (vacíos: `bx lr`) |

Descriptor (`0x435410b4`, lo copia `liro_suspend` a su `.bss`): `ram=(0x43fa8f00,+0x75fe4)`,
`bss=(0x43cfe37f,+0x244d5a)`, `tail=(0x4409ce00,+4)`, `limit=(0x44140ffc,+4)` y, a partir de `desc+0x24`, la
tabla **`ft`** de 209 punteros (orden = `.init.data` de `liro.ko`, `176` reubicaciones): `ft[0]=CRE_TSK`,
`ft[1]=cre_tsk`, `ft[4]=act_tsk`, `ft[6]=sta_tsk`, `ft[15]=wup_tsk`, `ft[23]=sig_sem`, `ft[63]=CRE_CYC`,
`ft[86]=def_inh` … En el fichero esa tabla está a cero: la rellena `tsk_entry` (memcpy de 836 B desde
`.init.data`, 0x424-0x438 de `.init.text`). **VERIFICADO EN BYTES**.

### 1.2 Qué se salva de verdad: `cp` = 1 416 487 B

`liro_suspend` (0x348) copia `desc[0..0x24)` a su `.bss` (0x390-0x3b0: `ldm lr!,{r0-r3}` · `stm r12!,{r0-r3}`
×2 + 1 palabra) y así `get_cp_start()` (0x30: `[.bss+0x10]+[.bss+0x0c]`) = `0x43cfe37f+0x244d5a` =
**0x43F430D9**, y `get_cp_size()` (0x54: `[.bss+0x14]−start`) = `0x4409ce00−0x43f430d9` = **0x159D27 =
1 416 487 B** — el mismo tamaño del `memcpy` medido en el tema 55 §2.1. Luego:

```
cp = [0x43F430D9, 0x4409CE00)   1 416 487 B   ← se guarda en cp_backup (vmalloc) y se restaura
.bss de av-cam = [0x43CFE37F, 0x43F430D9)     ← NO se guarda (2,38 MB, ceros en el fichero)
```

Consecuencia que corrige el expediente: **el carril no viaja como sección (tema 43 §0.1), pero `cp` sí viaja,
dentro del montón del núcleo** — por eso el tema 52 §2.1 pudo leer las 113 filas de `cp_backup` en las dos
WBI. **VERIFICADO EN BYTES** (aritmética y tamaños) + **MEDIDO** (tema 52/55).

### 1.3 La bisagra: `entry_resume` vuelve a llamar a `main`

```
0x43541078  f0 5f 2d e9   push {r4-r11,lr}          (ARM)
0x4354107c  42 e6 13 fa   blx 0x43a3a98c
0x43541080  f0 5f bd e8   pop  {r4-r11,lr}
0x43541084  1e ff 2f e1   bx   lr

0x43a3a98c  04 20         movs  r0,#4        \
0x43a3a98e  4f f4 83 71   mov.w r1,#0x106     > mark(4,0x106)
0x43a3a992  10 b5         push  {r4,lr}       |
0x43a3a994            bl 0x435605a8           /
0x43a3a998            bl 0x4356082c   ← **main de av-cam** (= destino del blx de entry_main)
0x43a3a99c  14 20         movs  r0,#0x14     \
0x43a3a99e  4f f4 8d 71   mov.w r1,#0x11a     > mark(0x14,0x11a)
0x43a3a9a2  bd e8 10 40   pop.w {r4,lr}       |
0x43a3a9a6            b.w 0x435605a8           /
```

`0x435605a8` es el escritor de marcas (prepara una línea `EV` y la encola) y **`0x4356082c` es el `main`**:
`entry_main` = `0x43541058`: `f0 5f 2d e9` · `f2 7d 00 fa` (`blx 0x4354105c+8+0x1F7C8 = 0x4356082c`).
⇒ El argumento de `entry_resume` (0 = sin recarga / 1 = con recarga, que es lo que imprime el klog
`[LIRO]: entry_resume:%p(%d)`) **se ignora**: el camino es el mismo siempre. **VERIFICADO EN BYTES**.

`liro.ko` lo confirma por el otro lado: `thread_resume` (0x8f4) hace `ldr r0,[r5]` (el flag) y
`blx [[ctrl]+0x1c]` (0x910-0x91c) — es decir, llama a `entry_resume(flag)` — y `liro_resume` (0xe8) imprime
`entry_resume` con el flag en 0x23c-0x240 **después** de restaurar `ft` y `cp` (0x1b8 y 0x1d8) y **antes** de
despertar al kthread `liro-RESUME` (0x2b0) y esperar su completion (0x2d0). **VERIFICADO EN BYTES**.

### 1.4 `main`: cola con `act_tsk(1)`

```
0x4356082c  push {r0-r2,r4-r7,lr}
0x4356082e  movs r0,#2 ; movs r1,#0xc6 ; bl 0x435605a8      ; mark(2,0xc6)
0x43560844  blx 0x435410a8                                  ; (stub ARM de la cabecera)
0x43560848  dos bucles sobre sendas tablas de constructores  ; ctor(1,&a,&b)
0x43560890  str r2,[r3]            ; *global = 0
0x43560892  bl 0x43560a70          ; CRE_CYC(ft[63], tabla) + 88 × def_inh(ft[86])
0x43560896  bl 0x43a3aa4c          ; ↓ act_tsk(1)
0x4356089a  movs r0,#0x12 ; movs r1,#0xe5 ; bl 0x435605a8    ; mark(0x12,0xe5)
0x43a3aa4c  08 b5 01 20 26 f7 …   push {r3,lr} ; movs r0,#1 ; bl 0x43560b94
0x43560b94  08 b5 04 4b 04 4a 7b 44 9b 58 5b 69 5b 6b 98 47 08 bd
            push {r3,lr}; ldr r3,[pc]; ldr r2,[pc]; add r3,pc; ldr r3,[r3,r2];
            ldr r3,[r3,#0x14]; ldr r3,[r3,#0x34]; blx r3      ; = ft[4] = act_tsk
```

El patrón `ldr r3,[pc]·ldr r2,[pc]·add r3,pc·ldr r3,[r3,r2]·ldr r3,[r3,#0x14]·ldr r3,[r3,#OFF]·blx r3` es el
**despachador de la `ft`**: `[base]` → cabecera ORIL, `[+0x14]` → descriptor, `[desc+OFF]` → `ft[(OFF-0x24)/4]`.
Con él se leen los 16 wrappers de la zona: `0x43560b5c`=`CRE_TSK`, `0x43560b78`=`del_tsk`, `0x43560b94`=**`act_tsk`**,
`0x43560bb0`=`sta_tsk`, `0x43560cac`=`wup_tsk`, `0x43560f88`=**`CRE_CYC`**, `0x435610f4`=**`def_inh`**, …
**VERIFICADO EN BYTES**.

### 1.5 Las 113 filas y quién activa a quién

Las TCB de av-cam se reconocen sin ambigüedad por sus dos punteros a sí mismas en `+0x3C/+0x40` (los inicializa
`liro.ko` 0x1dd4): **base `0x43FD144C`, paso `0x9C`, 113 filas** (`0x43FD144C…0x43FD5928`, dentro de `cp`).
Campos: `+0x00` estado, `+0x08` tst (`0x10`), `+0x18` id, `+0x1C` prioridad, `+0x20` cuenta de activación,
`+0x48` argumento, `+0x4C` **entrada**, `+0x54` tamaño de pila, `+0x8C` objeto de espera.

* **Tarea 1** = fila `0x43FD144C`: entrada **`0x43a3aa77`** = la *secuencia de arranque* (0x43a3aa76: marcas
  `(0,0x6d,1)`, `(0,0x7d,2)` … y `act_tsk(0x6e/0x32/0x33/0x34/0x39)` en 0x43a3ab22-0x43a3ab62).
* **Tarea 0x41** = fila **`0x43FD35D0`**: `id=0x41, prio=7, entry=0x43787f79, pila=0x1000`; la cadena
  `"LC start. "` está en `0x43CA7727` (**1** aparición en la imagen).
* **Los 57 sitios de `act_tsk`** con inmediato: 1 (main), 3, 0x6e, 0x32, 0x33, 0x34, 0x39 (arranque) y el bloque
  masa `0x43a467e2…0x43a46ba2` (~50 ids, los `0x02…0x3f`). **El 0x41 no aparece**; tampoco 0x08, 0x31 ni la
  familia `0x42…0x7a` (cuyas entradas son todas el trampolín genérico `0x43b2a14b`).
* **`sta_tsk` genérico** `0x43b2a162`: `mov r1,r0 · ldr r0,[r0,#0x14] · bl 0x43560bb0` — arranca *el objeto que
  le pasan*, con el id guardado en `obj+0x14`. **28 llamadores**, todos con objetos estáticos
  (`0x4378fd24…`, `0x43796526…`, `0x4379e916`, `0x43900d5c`…). Esos objetos están en `.bss`
  (`0x43E9xxxx`, ceros en el fichero) ⇒ **su `+0x14` se escribe en ejecución**.
* **`wup_tsk`**: 6 sitios (`0x4366fd34`, `0x436a10c0/1152/11e4/1414`, `0x4392b146`).

⇒ **NINGÚN camino del re-arranque nombra la tarea 0x41**: la LC solo puede entrar por `sta_tsk(obj)` con un id
que viene de memoria, por `wup_tsk`, o al liberarse el objeto de espera (`sig_sem`/`set_flg`/`snd_mbx`).
**VERIFICADO EN BYTES**.

### 1.6 Por qué eso importa

Si el re-arranque de `main` es incondicional (§1.3) y la cascada no nombra el 0x41 (§1.5), entonces **la única
forma de que `LC start.` salga a los +127 ms del `Kernel Jump`** (cámara con su sello; **MEDIDO**, tema 53 §5)
es que **una tarea de la cascada llegue a un punto donde arranca la LC** y que ese punto **dependa de estado**.
Y en la cámara con el sello del PC ese mismo punto **no** se alcanza (la LC no sale hasta `ACT_ALL`+1 474 ms).
Las dos máquinas ejecutan el mismo código ⇒ la diferencia es de **estado**, no de camino.

---

## 2. Dónde puede vivir ese estado (eliminación, en bytes)

| dónde | ¿se restaura? | ¿puede decidir? |
|---|---|---|
| `.text`/`.rodata` de av-cam | recargado del fichero (idéntico) | **no** (misma imagen en las dos) |
| `.bss` de av-cam (`0x43CFE37F…0x43F430D9`) | **no** (fuera de `cp`) | **no** por sí mismo… salvo por lo que se reconstruya a partir de `cp` |
| `cp` (`0x43F430D9…0x4409CE00`): 113 TCB, semáforos, flags, cyc/alm y **las 16 celdas** | **sí** (`cp_backup`) | **sí** — es el único estado que viaja y que el código lee al despertar |
| `.data/.bss` de `liro.ko` | sí (montón del núcleo) | solo si alguna palabra difiere; el tema 52 midió **18 punteros** (reubicación) |
| GIC `enable[5]` `0x80393F80` | sí | descartado con medida (tema 54 §3, parche `145`) |

⇒ El candidato es **una tabla μITRON dentro de `cp`**. Y el único sitio donde el tema 52 encontró diferencias
«pequeñas» (no punteros) es **`0x43FB0314+0x1020·i` y `0x4402E214+0x1020·i`, `i=0…7`**, con ids `0x14…0x1B` y
cuenta 1 en 4.19/4.20 y **0** en la 4.11 de la cámara. **MEDIDO** (tema 52 §2.3), no re-verificado aquí (las
WBI no están en disco). Nota nueva: `0x1020 = pila de 0x1000 + 0x20`, y las entradas de las tareas `0x14` y
`0x1B` en la tabla de TCB son `0x43638309` y `0x43638b2d` — es decir, **las 16 celdas apuntan a la familia de
trabajo de la LC**, no a la tarea 0x41.

---

## 3. Los tres mecanismos candidatos (y qué predice cada uno)

Todos parten de la cadena probada de §1. Lo que cambia es **qué** lee el punto de arranque de la LC.

### (A) Arranque por objeto con id leído de `cp` — **HIPÓTESIS**
Alguien de la cascada hace `sta_tsk(obj->id)` con un objeto cuyo `+0x14` viene de `cp`; con el sello de la
cámara vale `0x41` y con el del PC vale otra cosa (o 0 ⇒ `sta_tsk(0)` = «la tarea corriente» ⇒ error `E_ID` y
`0x43b2a16c` devuelve 0). Predice: en el sello del PC el id del objeto de la LC está **desplazado/a cero**;
en el de la cámara vale 0x41.

### (B) Espera μITRON (semáforo/flag/buzón) que en un sello ya está satisfecha — **HIPÓTESIS**
La cascada empieza con un `twai_sem`/`twai_flg`/`trcv_mbx`; si el objeto sellado ya tiene la señal/la bandera,
la espera retorna al instante y la LC entra en la reanudación; si no, la tarea se duerme hasta que llegue la
petición de la app. Predice: las 16 celdas (id + cuenta) **son** esos objetos y su cuenta es 1 en el sello que
**sí** arranca. Ojo: el tema 52 mide cuenta 1 en el sello del **PC** y 0 en el de la **cámara** ⇒ con esta
hipótesis la lectura es la contraria (cuenta 1 = «consumido/pendiente de rearme»), y eso **hay que decidirlo
leyendo el lector**, no el valor.

### (C) Compuerta de sesión de app (mi favorita) — **HIPÓTESIS**
La LC espera la primera petición de la app (mensaje `0x0092xxxx`); esa petición ya estaba **pendiente o
registrada** en el instante en que se selló la cámara y no en el sellado del PC (hecho justo después de una
instalación, sin sesión de app abierta). Predice: (i) la LC entra en el resume con el sello de la cámara y no
con el del PC; (ii) el retraso del sello del PC termina exactamente cuando llega esa petición
(`0x00920108` → `upm`), que es lo medido (+1 474 ms tras `ACT_ALL`, +36 ms hasta el 19); (iii) en el emulador,
donde la app *sí* corre durante la reanudación, la LC entra siempre — que es exactamente lo medido
(temas 52/54/55: despacha con las dos WBI). **Es la única de las tres que explica ese punto sin postular una
infidelidad del modelo.**

Predicción diferencial, en una línea: **(A)** el id del objeto cambia; **(B)** la cuenta del objeto cambia y su
lector es una espera al principio de la cascada; **(C)** lo que cambia es la bandera de sesión y su lector está
en el camino de la app, no en el de la cascada.

---

## 4. Qué predice la cadena para 4.11 y para 4.20

| # | Predicción | 4.11 (sello de la cámara) | 4.20 (sello del PC) | cómo se comprueba |
|---|---|---|---|---|
| P1 | El resume **restaura** `ft`+`cp` y llama a `entry_resume(1)` | sí (klog `entry_resume:43541078(1)`) | sí (ídem, 2,90 s) | ya **MEDIDO** (temas 42/49) |
| P2 | El klog lleva las **dos marcas** que enmarcan el re-arranque | `(4,0x106)` antes y `(0x14,0x11a)` después de `main` | ídem | anillo: dos líneas `EV` consecutivas con `main` en medio |
| P3 | `main` **siempre** hace `act_tsk(1)` ⇒ la cascada corre | sí | sí | sonda 158 (§5), contador de activaciones |
| P4 | La cascada **no** nombra 0x41 ⇒ la LC necesita el punto de arranque por objeto | sí | sí | estático (§1.5) |
| P5 | `LC start.` cae **después** de que el re-arranque retorne (es una tarea, no parte de `main`) | +126,7/+127,7 ms tras `Kernel Jump` (13 ms de re-arranque + ~100 ms de cascada) | nunca en el resume; +1 474 ms tras `ACT_ALL` | anillos (tema 53 §5, tema 42 §2) |
| P6 | Lo que cambia entre los dos sellos es **una palabra de `cp`** (A/B/C) | objetos/señal de LC «listos» | ídem «no listos» | diff de `cp_backup` de las dos WBI (§5, M-1) |
| P7 | Consecuencia térmica (fuera de mi alcance, tema 51): la LC arranca con la trama recién rejugada ⇒ código alto ⇒ **sin 19** | 0 `0x13` en 11-74 s | 19 a los 36 ms de la LC | ya **MEDIDO** |

Lo que **tumbaría** la cadena: que en un anillo de la 4.20 falte el par de marcas P2 alrededor de los ~2,9 s
(sería: el re-arranque no ocurrió, y todo el razonamiento de §2 cae), o que en la 4.11 el `LC start.` esté
*dentro* de los 13 ms del re-arranque (sería: la LC la arranca `main` de forma síncrona, y habría que buscar
un `sta_tsk`/`wup_tsk` en su cola, donde no hay ninguno).

---

## 5. La medición que lo confirma o lo tumba (sin cámara)

### M-1 — Emparejar `cp` con su lector (estática pura; **lo que hoy falta**)
1. Rehacer (o recuperar) los paquetes y las WBI: `build/wbi_propio/candidato-bis-411` y
   `cfw-420-sellada-pc-a5` **no están en disco** (§7). Sin ellos no hay diff de `cp_backup`.
2. Con `scripts/wbi/snapram.py` localizar el `cp_backup` en las dos WBI (firma del tema 52: `[.bss+0x04]=0x43fa8f00`,
   `+0x08=0x75fe4`, `+0x2c=0x43541000`) y volcar `cp` entero, no solo las filas.
3. Clasificar las palabras distintas en tres montones: punteros del *allocator* (ya explicados), contadores
   (montón pequeño), y **tablas μITRON** (las 16 celdas + vecinos).
4. Para cada palabra candidata, exigir **lector**: buscar en `av-cam.bin` la instrucción que la carga
   (`ldr`+`add pc` sobre el VA, o base+índice) y comprobar que está en el camino de la cascada/LC. Una palabra
   sin lector no es mecanismo.
   *Nota de método*: hoy ya sé hacer el paso 4 para VAs fijas (lo he usado para `0x43FD144C`, `0x4356082c`,
   `0x43560b94`); aplicado a `0x43FB0314+0x1020·i` **no da lector en la imagen de la cámara** (esa zona es
   ceros allí y la tabla existe solo en el `av-cam.bin` del CFW, que falta) — por eso T54-1 no se cierra con lo
   que hay en disco.

### M-2 — Resolver los 28 objetos de `sta_tsk` (estática + una corrida; cierra (A))
Estático: para cada uno de los 28 sitios, el objeto es `literal + Align(pc,4)`; su `+0x14` está a cero en el
fichero, así que hay que seguir quién lo escribe (`str rX,[rY,#0x14]`) en los constructores llamados desde
`main`. Es mecánico y lo deja a medias esta sesión (§7).
Dinámico (una corrida, sin cámara): sonda de **solo lectura** que, cada 2 ms, lea `0x43FD35D0+0x00/0x20` (fila de
la tarea 0x41) y las 16 celdas, y escriba `EV LC_TASK: est=… act=…` en el anillo `boottime` (mismo reloj que
`LC start.`), más un contador de activaciones por id leyendo `+0x20` de las 113 filas. Sirve para tener la
**fecha exacta del arranque de la LC** — que hoy no existe ni en la cámara ni en el emulador.
Va como `experimental/158-sonda-tarea-lc.patch` (número a asignar por el integrador); **no lo he escrito** por no
tener número asignado, y es ~40 líneas sobre el patrón del `142`.

### M-3 — La prueba de la compuerta (una corrida, decisiva para (C))
Con el modelo tal cual: arrancar con la WBI del PC y (a) sin tocar nada, (b) con el *sin-app* (matar/retener el
primer mensaje `0x0092xxxx` en el modelo UIPC, si el parche `124`/`152` lo permite). Predicción (C): en (b) la
LC **no** sale en toda la ventana; en (a) sí, y en ambos casos `main` corrió y `act_tsk(1)` se ejecutó. Si en
(b) la LC sale igual, (C) queda tumbada y queda (A)/(B).

### M-4 — Refutación barata y ya disponible
`grep` de las marcas `P2` en cualquier anillo de la 4.19/4.20: si están y `LC start.` no, la compuerta es
interna al mundo ORIL (mi cadena). Si no están, el re-arranque no ocurrió y hay que rehacer §1.

---

## 6. Corrección de premisa para el arnés (lo que cambia del encargo)

* **T52-1/T54-1/T55-1** piden «quitar la oleada de despacho del resume». Esa oleada **es `act_tsk(1)` en
  `main` (0x43560896)**, código del invitado que la cámara también ejecuta. Acortar `entry_resume` a 13 ms
  reduce la *ventana*, pero **no** quita el arranque de la cascada: lo que el arnés no reproduce es la
  **compuerta**, y esa no vive en el modelo de la máquina.
* Consecuencia práctica: el criterio 1 (4.20 reproduce / 4.11 no) **no se cierra por temporización**; se cierra
  por **estado sellado** (M-1) o por **compuerta de app** (M-3).
* El «+1,5 s» de la cámara con sello del PC deja de ser un misterio de temporización: es el tiempo que tarda la
  app en mandar su primera petición (tema 49), y la LC la obedece porque es su compuerta.

---

## 7. Límites reales de esta sesión

1. **No están en disco**: la WBI de la 4.11 (`20261128-411-wbi1`), los anillos de 4.11/4.19/4.20, y los
   `av-cam.bin` de 4.11 (`b8ad482f…`) y 4.20 (`88fb9415…`) — solo existe el de la cámara (`b60c845c…`) y el
   `fw321`. Por eso: (a) no he podido leer `cp` ni las 16 celdas, (b) no he podido comprobar si el CFW añade
   lector para su tabla nueva, (c) P2 y P5 se citan de temas 42/53 (**MEDIDO** por ellos, no re-verificado).
2. No he lanzado QEMU ni compilado (regla de mi encargo): M-2/M-3 quedan **diseñadas**, no ejecutadas.
3. El paso 1.5 depende de que la tabla de la línea `0x43FD144C` sea la tabla de TCB **del kernel** y no una copia
   de trabajo; lo que lo sostiene es que `liro.ko` usa exactamente esos campos (`+0x00/+0x08/+0x18/+0x1c/+0x20/
   +0x3c/+0x40/+0x48/+0x4c/+0x8c`) y que la fila 0x41 coincide con la del tema 52 leída en `cp_backup`.
   **INFERENCIA fuerte**.
4. No he resuelto **cuál** de (A)/(B)/(C) es: el discriminante es M-1/M-3 y ambos necesitan ficheros que hoy no
   existen en el árbol. Lo que sí queda cerrado es **dónde** está la compuerta (tabla μITRON restaurada) y
   **dónde no** (el camino de despacho, la imagen del invitado y el `.bss`).

---

## 8. Reproducción

```
/home/nicolas/a6000-arnes/.venv/bin/python \
  arnes/analysis/emu-wbi-100/tema-61/cadena_lc.py            # todas las anclas de §1
# salida esperada (resumen)
#   cp = [0x43f430d9, 0x4409ce00)  tamaño 1416487 B
#   filas TCB: 113  base 0x43fd144c paso 0x9c fin 0x43fd5928  DENTRO de cp
#   activaciones: act_tsk 57 sitios / 57 ids; sta_tsk genérico 28 sitios
#   ids que la cascada NO activa (56): [... '0x41' ...]
#   tarea 0x41: fila=0x43fd35d0 entry=0x43787f79 prio=7  ¿en la cascada? NO
#   entry_resume: stub 0x43541078 -> cuerpo 0x43a3a98c
#     llamadas del cuerpo: ['0x435605a8', '0x4356082c']
```

Desensamblado puntual: `llvm-objdump -d -r --triple=armv7-none-eabi liro.ko` (ARM, **no** Thumb) y `capstone`
en `CS_MODE_THUMB` para av-cam (los stubs de la cabecera ORIL son ARM).

### Pendientes que abre (los anota el orquestador; no edito `docs/PENDIENTES.md`)

* **T61-1** (cierra T54-1 por la vía estática): resolver los 28 objetos de `sta_tsk` y el `+0x14` de cada uno;
  cierre: el objeto cuyo id es 0x41 identificado con VA y escritor.
* **T61-2**: recuperar/regenerar las WBI 4.11 y 4.20 y los dos `av-cam.bin`; cierre: M-1 ejecutada (palabras de
  `cp` distintas, con lector asignado a cada una).
* **T61-3**: sonda `158` (fecha del arranque de la tarea 0x41 en el emulador con las dos WBI); cierre: `EV LC_TASK`
  en el anillo y comparación con `LC start.`/`ACT_ALL`.
* **T61-4**: M-3 (corrida sin app) para tumbar/confirmar (C).
