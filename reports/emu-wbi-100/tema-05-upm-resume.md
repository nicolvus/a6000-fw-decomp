# Tema 05 — Reanudación de `upm`: por qué la app queda inactiva y de dónde sale el `0x1d`

EMU-WBI-100 · rama del agente de tema 5 · 30-11-2026 · **sin cámara, sin flasheo, sin tocar la SD**.
Todo lo de aquí sale de los bytes de `upm.ko` / `libObj.so`, de las capturas ya volcadas y de dos
ejecuciones del emulador (MEDIDO). Etiquetas: **MEDIDO** (ejecutado en el emulador o leído en una captura,
con ruta), **VERIFICADO EN BYTES** (offset/fichero citados), **INFERENCIA** (deducido del código),
**HIPÓTESIS** (a probar, con el criterio dicho).

---

## 0. Respuesta corta

1. `k_upm_resume` (`upm.ko@0x126b8`) es una lista de 8 llamadas; la cuarta es
   `k_upm_setup_boot_factor(4)` (`0xc1d0`) y la séptima `k_upm_Backup_read_off_factor()` (`0xe5fc`), que es
   la que llena el registro de apagado `g_off_factor` desde el **Backup** (`0x920020`→`+0x44`,
   `0xfa007f`→`+0x4c`, `0x510023`→`+0x50`). **VERIFICADO EN BYTES**
2. `k_upm_setup_boot_factor` hace **14 lecturas de Backup** (tabla §3) y **una escritura**; su única salida
   registra un mensaje `ON:<motivo>`. De ahí sale el `ON:NODATE` que la cámara imprime al reanudar una WBI
   sin reloj (`analysis/camera-dumps/20261128-reanudacion-normal/boottime.txt:74`). **MEDIDO**
3. `add_off_factor` (`0xe930`) imprime `add_off_factor: 0x<factor>` (`[msg+4]`) y **fuerza el motivo a
   `0x1c` (COLDOFF) si el flag `g_off_factor+0x44` != 0**; si no, fuerza a `0x1b`. Ese flag lo lee
   `k_upm_Backup_read_off_factor` de la propiedad **`0x920020`**. **VERIFICADO EN BYTES**
4. `k_upm_set_sus_error` (`0xf390`) solo lo llaman los cuatro manejadores de apagado, y solo cuando el
   factor recibido es **más fuerte** que `g+0x18` **y** el motivo copiado en `g+0x1c` es `0x1c`
   (§6). Escribe `1` en IRAM (`0xC0000000 | [g+0x4c]`), es decir, el `sus_error` que hace que el
   arranque siguiente sea frío. **VERIFICADO EN BYTES**
5. El `0x1d` (29) **no lo elige un cliente**: lo inyecta `k_upm_off_factor_handler_res` (`0xf6e0:
   mov r2,#0x1d`) en el mensaje `{0x92015a, g[+8], 29, 31}` que manda a **`0x920168`** cuando recibe
   `0x92015b` de `im.elf`. Quien devuelve ese `29` como `UPM_CMD_OFF_FACTOR` es el dueño de `0x920168`
   (§8), que **no está identificado**: `upm.ko` no lo registra. **VERIFICADO EN BYTES** / **NO VERIFICADO**
   el dueño.
6. El `go inact_app(active) by check: 0x1` imprime **`g_off_factor+8`**, que debería ser el factor del
   nodo ganador (`0x13` en esa captura). Imprime `1` porque `get_max_off_factor` tiene un **defecto de
   índice**: con **un solo** nodo devuelve la cabecera de la lista (`&g_off_factor[0x24]`) y el copiado
   lee el mutex (`g+0x2c..`), donde `g+8` = `[g+0x30]` = `1`. §7. **VERIFICADO EN BYTES** el mecanismo,
   **INFERENCIA** que sea el caso de la cámara (criterio de cierre en §7.3).
7. Emulador: **MEDIDO** que no es un problema de `upm`. El anillo de boottime del invitado
   (`0x834C0000`) sale con **una sola línea** (`1:   29 E  EV PIN_NOTIFY`) mientras la cámara tiene
   cientos de seis módulos distintos: el anillo se **vacía** (lo consume alguien) o el servicio de log no
   llega. Se cierra con la traza del parche `15-upm-boot-factor.patch` (§11).

---

## 1. Método

* Binarios: `analysis/camera-extract/usr/kmod/upm.ko` (**md5 `95ae9fce0e382606af0e33ac8f96c4f6`**, 125 096 B,
  con `.symtab`: 263 `FUNC`), `analysis/camera-extract/usr/lib/libObj.so`.
  `.text` VA 0, fichero `0x34`, tamaño `0x130e8`; `.data` VA 0, `0x8c8`; `.rodata.str1.1` VA 0, fichero `0x136e0`.
* **REA (MCP `rea`) no está disponible en esta sesión** (los conectores ofrecidos son solo `file_system`,
  `self` y `process`), así que la ingeniería inversa se ha hecho sobre bytes con `capstone` 5.0.7 +
  `.symtab`/`.rel.text` del propio `.ko` (las llamadas externas salen de `R_ARM_CALL`). El árbol tampoco
  trae `ghidra` aquí. Por eso **cada** afirmación de código va con dirección e instrucción.
* Capturas usadas (solo lectura):
  `analysis/camera-dumps/20261130-419-reflash/lectura/*/bt.txt` (4.19 en cámara, el caso CAM-418),
  `analysis/camera-dumps/20261128-reanudacion-normal/boottime.txt` (4.11 genuina, reanudación sana),
  `analysis/camera-dumps/20261128-411-wbi1/part*.bin` (WBI1 de la cámara) y
  `build/wbi_propio/cfw-420-sellada-pc-a5/firmware.tar → 0700_part_image/dev/nflasha5` (WBI 4.20 sellada).
* Emulador: dos arranques sobre una copia `--reflink=always` de la NAND 4.20 del orquestador
  (`~/.cache/a6000-emu/ag05/arnes/bt420/e.nand`) con `scripts/emu/completa.py` (ver §10). Sin cámara.
* Direcciones de ejecución: la WBI guarda `upm.ko` con `.text` en **`0x3f326000`** tanto en la 4.11 de la
  cámara como en la 4.20 sellada en el PC (medido con `scripts/wbi/upm_modulo.py`), luego
  `g_off_factor` = `0x3f326000+0x14f48` = **`0x3f33af48`** — el mismo valor que ya usaba
  `scripts/wbi/upm_modulo.py` (`TEXT_A_GOFF`). **MEDIDO**

---

## 2. Grafo de llamadas

### 2.1 `k_upm_resume` y `k_upm_suspend` (los callbacks que registra `udif_driver_register`)

`k_upm_resume` = `upm.ko@0x126b8`, 68 B (**VERIFICADO EN BYTES**, instrucciones de 0x126b8 a 0x126f8):

| # | sitio | llamada | qué hace |
|---|-------|---------|----------|
| 1 | `0x126c4` | `k_upm_kikilog_A_E1_pon_count()` (`0x12e70`) | cuenta de encendidos en kikilog |
| 2 | `0x126c8` | `k_upm_kikilog_A_E2_pon_ruiseki_start()` (`0x12ed8`) | arranque del acumulado |
| 3 | `0x126cc` | `k_upm_kikilog_T_C1_pon_time_stamp()` (`0x13080`) | sello de hora |
| 4 | `0x126d0/0x126d4` | **`k_upm_setup_boot_factor(4)`** (`0xc1d0`) | decide el factor de arranque y **escribe el boottime** `ON:*` |
| 5 | `0x126d8` | `k_upm_res_dfs2010()` (`0x11734`) | reanuda DFS |
| 6 | `0x126dc` | `k_upm_res_battery()` (`0x3a30`) | reanuda batería |
| 7 | `0x126e0` | `k_upm_Backup_read_mss()` (`0x94f8`) | MSS desde Backup |
| 8 | `0x126e4` | `k_upm_Backup_read_power_status()` | estado de alimentación desde Backup |
| 9 | `0x126e8` | **`k_upm_Backup_read_off_factor()`** (`0xe5fc`) | **registro de apagado desde Backup** |
| 10 | `0x126ec` | `k_upm_Backup_read_off_seq_timeout()` (`0xebf8`) | `g+0x54` (segundos de la secuencia de apagado) |
| 11 | `0x126f0` | `k_upm_Backup_read_dfs()` | DFS desde Backup |
| 12 | `0x126f8` | `return 0` | |

`k_upm_suspend` (`0x126fc`, 28 B): `k_upm_sus_battery()` (`0x36a0`) + **`k_upm_sus_off_factor()`**
(`0xef54`, 28 B) y `return 0`. Es lo que deja el registro de apagado en el Backup al suspender.

**Ninguna otra función llama a `k_upm_setup_boot_factor`** (barrido de `R_ARM_CALL` de todo `.text`: una
sola referencia, `0x126d4`). Luego el `ON:*` de una reanudación **solo** puede salir de aquí.
**VERIFICADO EN BYTES**

### 2.2 Consumidores del registro `g_off_factor` (`upm.ko:.data+0x608`)

| campo | offset | lo escribe | lo lee |
|-------|--------|------------|--------|
| copia 1 del mensaje | `+0x04..+0x13` | `handler_active` `0xf01c-0xf03c` (2 `ldm/stm` de 16 B) | `handler_res` `0xf5b0-0xf5f8`, `handler_*` |
| `id` | `+0x04` | idem | `is_same_off_factor` |
| `factor` | `+0x08` | idem | `k_upm_off_seq_set_timeout`, `handler_inacting_app` `0x10aec`, `is_warm` (usa `+0x18`) |
| `motivo` | `+0x0c` | idem | `handler_res` → mensaje a `0x920168` |
| `código` | `+0x10` | idem | idem |
| copia 2 del mensaje | `+0x14..+0x23` | `handler_active` `0xf034-0xf038`, `handler_inacting_app` `0x10a9c-0x10aa0` | `is_warm` (`+0x18`, `+0x1c`) |
| cabecera de lista | `+0x24`/`+0x28` | `add_off_factor` `0xea40-0xea54` | `get_max_off_factor` `0xe7b8` |
| mutex | `+0x2c` | `_mutex_lock`/`_mutex_unlock` | — |
| flag de motivo forzado | `+0x44` | `k_upm_Backup_read_off_factor` ← **Backup `0x920020`** | `add_off_factor` `0xe944` |
| `sus_error` IRAM | `+0x4c` | `k_upm_Backup_read_off_factor` ← **Backup `0x00fa007f`** | `k_upm_set_sus_error` `0xf3c4` |
| flag de `is_warm` | `+0x50` | `k_upm_Backup_read_off_factor` ← **Backup `0x510023`** | `is_warm` `0xe33c` |
| timeout (s) | `+0x54` | `k_upm_off_seq_*` / `k_upm_Backup_read_off_seq_timeout` | `k_upm_off_seq_set_timeout` `0xee14` |

`k_upm_Backup_read_off_factor` (`0xe5fc`, 224 B) = exactamente **3 lecturas**:
`Backup_read(0x920020, &g[+0x44])` @`0xe610`, `Backup_read(0xfa007f, &g[+0x4c])` @`0xe64c`,
`Backup_read(0x510023, &g[+0x50])` @`0xe688`, cada una con su par `osal_wai_sem_tmo`/`osal_sig_sem` de
`0x9200bb` y su rama de error (`cmp r0,#0; bge`). **VERIFICADO EN BYTES**

`is_warm` (`0xe32c`, 92 B, sin símbolo): `flag g+0x50 != 0` **y** `motivo g+0x1c == 0x1b` **y**
`factor g+0x18 ∈ {≤ 10, 23, 31}`. **VERIFICADO EN BYTES** (coincide con `A5.md` §2.8).

---

## 3. `k_upm_setup_boot_factor` (`0xc1d0`, 4420 B): las 14 lecturas de Backup

Patrón: `Backup_read(id, destino)` con `osal_wai_sem_tmo(0x9200bb,-1)` + `osal_sig_sem(0x9200bb)` en cada
error (id `0x9200bb` = semáforo de upm). **Una sola salida** (`0xd2f8 ldm sp,…,pc`): la función **siempre**
llega al final, así que siempre intenta su mensaje `ON:*`. **VERIFICADO EN BYTES**

| # | llamada | propiedad | destino | sentido (INFERENCIA) | valor esperado |
|---|---------|-----------|---------|----------------------|----------------|
| 1 | `0xc220` | **`0x00fa0029`** | pila `fp-0x24` → `arch_phys_to_noncache` → `ldr r5,[r0]` | el valor es una **dirección física** y se lee de allí (bloque del cargador) | ≠ 0 |
| 2 | `0xc270` | **`0x00510013`** | `fp-0x3c` | propiedad del cargador/Loader3 | — |
| 3 | `0xc298` | **`0x00510014`** | `fp-0x40` | idem | — |
| 4 | `0xc2c0` | **`0x0051000f`** | **`.bss+0xa4`** | **modo de arranque del cargador** (`LDR_BOOT_MODE_*`); es el literal reubicado `0xD0C4` que cita `upm_modulo.py` | `0x0B` = MODE#11 (WBI) en la reanudación |
| 5 | `0xc324` | `0x00920025` | `fp-0x34` | propiedad de upm | — |
| 6 | `0xc360` | `0x00920028` | `fp-0x38` | idem | — |
| 7 | `0xc39c` | **`0x00fa0018`** | `fp-0x4c` | idem que 1 (espacio `0xfa`) | — |
| 8 | `0xc3c4` | `0x00920036` | **`.bss+0xa8`** (`&g_mss.mtx`) | — | — |
| 9 | `0xc400` | `0x00920039` | `fp-0x1e` (**1 B**) | bandera | — |
| 10 | `0xc43c` | `0x00920038` | `fp-0x1d` (**1 B**) | bandera | — |
| 11 | `0xc478` | `0x00920037` | `fp-0x1f` (**1 B**) | bandera | — |
| 12 | `0xc4b4` | `0x0092003a` | **`.data+0x604`** | bloque de 4 palabras que después se **vuelve a escribir** | — |
| 13 | `0xca20` | `0x0092001b` | `fp-0x28` | — | — |
| 14 | `0xcb70` | `0x0092001a` | `fp-0x30` | — | — |
| — | `0xcb34` | (**escritura**) | `Backup_write`, cola de la función (código en `0xd258`: `mov r0,#0x92` …) | id con mitad alta `0x92` ⇒ propiedad propia de upm (probablemente `0x92001a`) | se lee en el arranque siguiente |

`k_upm_setup_boot_factor` **no toca** ninguna propiedad del grupo batería/térmico: su decisión
(`ON:NODATE`, `ON:fast EE(Hot)`, … `ON:Unknown`, `no_EE_key_level`; cadenas en
`.rodata.str1.1+0x5f4..0x6e0`) sale de las 12 primeras lecturas + `k_upm_setup_hold_data` (`0xc4f8`, ver
`k_upm_is_misettei_noee_dsc` `0xc014` y `k_upm_get_ldr_mode` `0xbc18`). **VERIFICADO EN BYTES**

> Para la tabla `ON:*` completa y cada condición de salto (offset de comparación por mensaje) está el
> volcado reproducible en `scripts/wbi/upm_modulo.py` y en el anexo §12.1.

---

## 4. `add_off_factor` (`0xe930`, 368 B), paso a paso

```
int add_off_factor(msg16 *m)                                   // m[0]=id, m[4]=factor, m[8]=motivo, m[12]=código
  g = .data+0x608
  if (g[0x44] != 0) { sem(0x9200bb); m[8] = 0x1c; sem; }       // 0xe944..0xe968  ⇒ fuerza COLDOFF
  if ((m[8] - 0x1b) > 1) { sem; m[8] = 0x1b; sem; }            // 0xe96c..0xe994  ⇒ motivo ∈ {0x1b,0x1c}
  upm_off_timetag_num("add_off_factor: ", m[4])                // 0xe99c ⇒ imprime el FACTOR
  _mutex_lock(g+0x2c)
  for (nodo = lista; nodo != &lista; nodo = nodo->next)         // 0xe9b0..0xe9dc
      if (nodo[0xc] == m[4]) goto fin;                          //   dedup por factor
  nodo = kmalloc(0x18); nodo[8..0x17] = m[0..0xf];              // 0xea34  ⇒ el mensaje va en +8
  insertar al principio;                                         // 0xea40..0xea54
fin: _mutex_unlock
```
**VERIFICADO EN BYTES.** Consecuencias que importan al caso CAM-418:

* El número de `EV OFF add_off_factor: 0xN` es **`msg[4]`** y solo aparece **una vez por factor**
  (hay dedup): dos `0x13` seguidos en el boottime de la cámara (líneas 229 y 432) corresponden a **dos
  arranques distintos**, no a dos llamadas seguidas.
* El **motivo** con el que acaba el registro es `0x1c` **si y solo si** el Backup `0x920020` != 0
  (o si el cliente manda `0x1c` y `g[0x44] == 0`). Esto es lo que convierte un apagado normal en
  `SUS_ERROR` (§6). **VERIFICADO EN BYTES**

---

## 5. La tabla de estados (`k_upm_off_factor_handler_*`) y el autómata

`g_upm[0]` (`.data+0x000`) guarda el estado: `0x11` = 17 = «inact_app pedido», `0x13` = 19,
`0x51` = 81 = «active/res», `0x32` = 50 = «cancelando». Cada handler empieza comparando `msg[0]`
(**VERIFICADO EN BYTES**):

| handler | VA | mensajes que atiende | acciones |
|---------|----|----------------------|----------|
| `..._res` | `0xf560` | `0x920153` (IM_RESUME_CMP), `0x92015b` (ON_CMP, con `msg[8]==0x920169`), `0x920141` (OFF_FACTOR), `0x920142` (OFF_FACTOR_CANCEL) | `IM_RES_CMP`: log `EV OFF IM_RES_CMP -> ACT_ALL` + reenvía `{0x92015a,f,g,+8,+0xc,+0x10}` a `0x920169`. `ON_CMP` de `im.elf`: `k_upm_off_seq_unset_timeout`, `g_upm[0]=0x51`, log `ON_CMP -> APP_ON, go active(res)`, y a `0x920168`: **`{0x92015a, g[+8], 0x1d, 0x1f}`** (§8). `OFF_FACTOR`: `add_off_factor`. `CANCEL`: `del_off_factor` |
| `..._sus` | `0xf8a8` | `0x920153`, `0x920141`, `0x920142` | log `KERNEL_SUS_CMP go res(sus)`; `add_off_factor`; `del_off_factor` |
| `..._inactive` | `0xfa18` | `0x920143` (OFF), `0x920141`, `0x920142` | `EV OFF Warm boot` si `is_warm()`; `k_upm_off_factor_handler_inactive`→`inacting_im`; `add_off_factor`; **`k_upm_set_sus_error`** `0xfcb8` |
| `..._inacting_im` | `0xfd7c` | `0x920144` (OFF_CMP), `0x920141`, `0x920142` | `OFF_CMP do liro_sus/im_gi_sus/dmm_pre_suspend`, `go sus(inact)`; `add_off_factor`; **`k_upm_set_sus_error`** `0xfed4` |
| `..._inacting_app2` | `0xff74` | `0x92014a` (I_INV_CMP), `0x920141`, `0x920142` | reenvía `0x920143` a `0x920169` y `0x920021`; `add_off_factor`; **`k_upm_set_sus_error`** `0x100d0` |
| `..._inacting_app` | `0x109b4` | `0x92014a`, `0x920141`, `0x920142` | `k_upm_snd_hcrn_ura()` + `g_upm[0]=0x13` + log `I_INV_CMP go inact_app2(inact_app)`; `OFF_FACTOR`: `add_off_factor`, copia a `g+0x14` **si el factor es mayor que `g+0x18`** y **`g+0x1c == 0x1c` ⇒ `k_upm_set_sus_error`** (`0x10ab0`); `CANCEL`: `go acting_app(...)`, `0x920145` a `0x920168` |
| `..._active` | `0xefb4` | `0x920141`, `0x92016d` (CHECK_OFF_FACTOR) | `0x920141`: `add_off_factor`, copia el mensaje a `g+4` y `g+0x14`, `g_upm[0]=0x11`, log `go inact_app(active) by off: <factor>`, `0x920143`+`0x92015c` a `0x920168`/`0x94016a`. `0x92016d`: `get_max_off_factor`, copia **el nodo** a `g+4`/`g+0x14`, log `go inact_app(active) by check: <g[+8]>`, e igual |
| `..._init` | `0x10174` | `0x92016d`, `0x920141`, `0x920142` | `go active(init)`, `CANCEL NG/OK` |
| `..._acting_app` | `0x106dc` | `0x92016d`, `0x920141`, `0x920142` | manda el `OFF_CANCEL` (`0x920145`) a la app |

`k_upm_set_sus_error` (`0xf390`, 80 B): `sem(0x9200bb)`; log `EV OFF setting SUS_ERROR` (llamada directa
a `0xe42c`, el escritor de boottime); `r2 = [g+0x4c]`; `r3 = 0xC0000000`; `str 1,[r2,r3]` ⇒ deja
`sus_error = 1` en la **IRAM** (16 MiB en `0xC0000000`, `hw/arm/sony_a6000.c:2692`). Efecto en el arranque
siguiente: `a6k_hot_resume_ok()` rechaza la reanudación (`... HOT resume refused`). **VERIFICADO EN BYTES**

---

## 6. La cadena exacta `0x1d` → `SUS_ERROR` (condiciones)

De la captura de la cámara (`20261130-419-reflash/lectura/*/bt.txt`, **MEDIDO**):

```
214: 1:   92 M  EV OFF IM_RES_CMP -> ACT_ALL              ← handler_res, cmd 0x920153
229: 2:   92 M  EV OFF add_off_factor: 0x13               ← alguien manda 0x920141 con factor 19
232: 2:   92 M  EV OFF ON_CMP -> APP_ON, go active(res)    ← handler_res, cmd 0x92015b de im.elf
234: 2:   92 M  EV OFF go inact_app(active) by check: 0x1  ← handler_active, cmd 0x92016d
334: 3:   92 M  EV OFF add_off_factor: 0x1d               ← 0x920141 con factor 29
335: 3:   92 M  EV OFF setting SUS_ERROR                   ← k_upm_set_sus_error
```

Condiciones encadenadas (todas en bytes):

1. El `0x13` (19) del paso 229 pone un nodo de factor 19 en la lista; el motivo lo decide `add_off_factor`
   §4 (con `Backup 0x920020 != 0` ⇒ `0x1c`).
2. `ON_CMP -> APP_ON` (232) manda a `0x920168` `{0x92015a, g[+8] = 19, 29, 31}` (¡el 29 aparece aquí
   **antes** de que se vea el `0x1d`!).
3. El `by check` (234) pone `g_upm[0] = 0x11` y manda `0x920143 (UPM_CMD_OFF)` a `0x920168`.
4. Llega `0x920141` con factor **29** mientras el estado es `inact_app` ⇒ `handler_inacting_app`:
   `add_off_factor` (imprime `add_off_factor: 0x1d`), y como `29 > g[+8] = 19` copia el mensaje a `g+0x14`
   (`g+0x18 = 29`, `g+0x1c = motivo`) y, **si el motivo es `0x1c`**, llama a `k_upm_set_sus_error`
   ⇒ `setting SUS_ERROR` y apagado frío.
5. Para que el motivo sea `0x1c` hace falta **`Backup 0x920020 != 0`** (§4). Si valiera `0` el motivo sería
   `0x1b` y el apagado sería **suspendido (warm)** sin `SUS_ERROR`.

⇒ **Lo único que falta en la cadena es quién manda `0x920141` con factor 29 después del `by check`.** Ese
es el eslabón que hay que cerrar (§8). **NO VERIFICADO**

---

## 7. `go inact_app(active) by check: 0x1`

### 7.1 Qué imprime

`handler_active` `0xf208`: `ldr r0,[..] = "go inact_app(active) by check: "` y `0xf210-0xf214`:
`ldr r3,[..] = .data+0x608; ldr r1,[r3,#8]` ⇒ el número es **`g_off_factor+8`**, que tras el copiado
`0xf184-0xf19c` es el **`msg[4]` del nodo ganador** (el factor). **VERIFICADO EN BYTES**

### 7.2 Por qué puede salir `1`: el defecto de `get_max_off_factor`

`get_max_off_factor` (`0xe7a0`, 136 B) recorre la lista con dos punteros (`r5` actual, `r6` siguiente) y
un candidato `r4`:

```
r5 = g[0x24]; r3 = &g[0x24]; r6 = [r5]        // 0xe7b8-0xe7c8
si lista vacía ⇒ unlock, return 0             // 0xe7d0
bucle: cmp r4,#0 ; r0 = [r5+0xc] ; moveq r4,r6 ; r1 = [r4+0xc] ; a_is_stronger(r0,r1) → movne r4,r5
       r5 = r6 ; r6 = [r6] ; hasta r5 == &g[0x24]
```
Con **un solo** nodo, la primera (y única) vuelta hace `r4 = r6 = &lista`, compara el factor del nodo con
`[&lista+0xc] = [g+0x30]` (¡el mutex!) y solo se queda con el nodo si `factor > [g+0x30]`; con un factor
pequeño **devuelve la cabecera**. Entonces el copiado `ldm (r7+8)` lee `g+0x2c..`, o sea:
`g+4 = [g+0x2c]` (contador del mutex), **`g+8 = [g+0x30]`**, `g+0xc = [g+0x34]`, `g+0x10 = [g+0x38]`.
Un `1` en `g+8` es exactamente lo que se ve si `[g+0x30]` vale 1. **VERIFICADO EN BYTES** (el mecanismo)

**INFERENCIA**: en la cámara había **un solo** nodo (el `0x13`) cuando llegó el `0x92016d`, y por eso el
`by check` imprime basura (`1`) y el `UPM_CMD_OFF` a `0x920168` sale con un factor que no es el `0x13`.
Encaja con que después el `0x1d` sea «más fuerte» que `g+0x18` (que quedaría con lo copiado de la
cabecera) y con que el apagado acabe en `SUS_ERROR`.

### 7.3 Criterio de cierre (sin cámara)

Sonda `k_upm_off_factor_handler_active` con `a6ktrace` (§11) y leer en el mismo hit `g_off_factor+0x24`
(cabecera), `+0x2c..+0x38` y `+0x08`: si `g+0x24` apunta a sí mismo (`&g+0x24`) la lista está vacía; si
apunta a un nodo y `g+8` = `[g+0x30]`, queda confirmado el defecto. En el emulador se puede hacer ya.

---

## 8. El `29` (0x1d) entra por `handler_res`

`k_upm_off_factor_handler_res` `0xf6c0-0xf6f4` (**VERIFICADO EN BYTES**), rama `msg[0] == 0x92015b` con
`msg[8] == 0x920169` (es decir, cuando el `ON_CMP` viene de `im.elf`):

```
f6a0: r3 = .data+0x608 ; r5 = [r3+8]          // factor vigente
f6d0: msg[0] = 0x92015a ; msg[4] = r5
f6e0: mov r2, #0x1d ; str r2,[msg+8]          // 29
f6e8: add r2, r2, #2 ; str r2,[msg+0xc]       // 31
f6f0: osal_snd_sync_msg(0x920168, msg)        // origen 0x920021
```
Así que **el 29 nace en `upm`** y va a `0x920168` con el factor vigente al lado. Si el dueño de `0x920168`
usa esos campos como `(cmd=OFF_FACTOR, factor, motivo, código)` al devolver el mensaje a `0x920021`,
salen exactamente `add_off_factor: 0x1d` con `msg[8] = 29`… ojo: **`msg[8]` sería el motivo**, y `29` no
es `0x1b`/`0x1c`, de modo que `add_off_factor` lo reescribiría a `0x1b` salvo que el flag `g[0x44]` lo
fuerce a `0x1c`. Las dos piezas encajan: **si `Backup 0x920020 != 0`**, el resultado es
`factor 29 / motivo 0x1c` y de ahí el `SUS_ERROR` del paso 5 del §6. **INFERENCIA** encadenada.

Dueño de `0x920168`: **NO VERIFICADO**. `upm.ko` **no lo registra** (sus registros están en
`k_upm_init_upm` `0x274/0x29c/0x2b4`, `k_upm_init_off_factor` `0xed90`, `k_upm_init_boot_factor` `0xd3c8`,
`k_upm_init_power_status` `0x10e94`, `k_upm_init_mss`, `k_upm_init_dfs2010`, `k_upm_init_senser`), y el
literal `0x920168` aparece **solo como destino** en los cuatro handlers `active`, `res`, `inacting_app2`,
`inacting_app`. Emisores del `0x92016d` (`CHECK_OFF_FACTOR`) en el árbol: `libmpr.so` (7 sitios),
`libmintx.so` (1), `libInfraCacheMgr.so` (1); **no** en `libObj.so` en sección mapeada.
**VERIFICADO EN BYTES** el inventario / **INFERENCIA** que el `CHECK` lo manda `libmpr`.

---

## 9. Lo que el sello guarda (y lo que no)

`python3 scripts/wbi/upm_modulo.py` sobre la WBI1 genuina de la cámara y sobre la 4.20 sellada en el PC
(**MEDIDO**, mismo resultado en ambas):

```
upm .text 0x3f326000 ; .text+0xefec = 0xe5943004 (ldr r3,[r4,#4] OK)
  último apagado (+4): id 0x920141 factor 0x27 motivo 0x1c código 0x20
  copia (+2ª)        : factor 0x27 motivo 0x1c código 0x20     ⇒ libObj verá OFF_TYPE_COLDOFF
```

⇒ **El estado de `upm` que viaja en la WBI es idéntico** en la 4.11 de la cámara y en la 4.20 sellada en el
PC (`factor 0x27, motivo 0x1c, código 0x20`). Por tanto el apagado del 4.19/4.20 **no** se explica por el
`g_off_factor` sellado: se decide en vivo (§6). Con `motivo 0x1c` y `factor 0x27`, `is_warm()` = 0
(`0x27` no está en `{≤10,23,31}`) ⇒ el apagado es «mem»/frío, coherente con la captura.

Además: **el Backup no va en la WBI** (`wbimem` de la cmdline: `0x80021000`, `0x82D90000`, `0x82EAE000`,
`0x82FC0000`, `0x9334F000`, `0x93383000`, `0x933AD000`, `0x96083000`, `0x96600000`, `0x9A000000`,
`0x9B000000`, `0x9C000000`; **ninguna** cubre `0x82EC0000`). Se restaura del NAND (`/setting/Backup.bin`)
en cada arranque ⇒ **cámara y emulador parten del mismo Backup** si la NAND emulada es el volcado de la
cámara. **MEDIDO** (lectura de `Ram(...).secs` de los dos ficheros).

---

## 10. El emulador, hoy (MEDIDO)

Dos arranques sobre una copia de la NAND 4.20 del orquestador (`completa.py`, `Sesion`), 150 s y 120 s:

| magnitud | emulador | cámara (4.19, `bt.txt`) |
|---|---|---|
| klog del kernel | `UDIF: resume start: UPM` / `resume end: UPM` a 7,63 s | igual |
| `LD3: Load Image WBI1 MODE#11 (RMEM lost)` | sí | sí |
| anillo boottime `0x834C0000` | **1 línea**: `1:   29 E  EV PIN_NOTIFY` (cabecera `WCUN`, datos 0x18 B) | **cientos** de 6 módulos (`0x92`, `0x155`, `0x83`, `0x87`, `0x31`, `0x29`) |
| `EV OFF add_off_factor` | **0** | `0x13` y `0x1d` |
| `ON:NODATE` | **0** | línea 74 |
| `sub-micro off data: factor 0, next 0x1f (off), cold` | sí (estado de reposo) | — |

### 10.1 Diagnóstico

* **No es específico de `upm`**: en el emulador **casi ningún** módulo deja línea, y el servicio de log
  funciona (la línea de `0x29` la escribió él). La cámara, en el mismo punto, tiene seis módulos
  escribiendo. ⇒ El «hueco de modelo» está en el **transporte/consumo del anillo de boottime**
  (`owner 0x8f013a`), no en el autómata de `upm`. **MEDIDO** (el hecho) / **HIPÓTESIS** (la causa).
  Contraste de bytes: `upm` escribe el boottime con
  `0xe42c: osal_valloc_msg_wait(0x8f013a,&p,0x34,1)` + `snprintf(p+2,0x32,"%4X %s %s",0x92,"M ",txt)` +
  `osal_snd_sync_msg(0x8f013a,p)`; y `upm_off_timetag_num` (`0xe8d8`) forma antes
  `"EV OFF %s0x%x"`. **VERIFICADO EN BYTES**
* Dos explicaciones compatibles, y se distinguen con una medida: **(a)** alguien **vacía** el anillo
  (el proceso que lo consume corre en el emulador y en la cámara estaba parado cuando se leyó por SWD);
  **(b)** el `osal_snd_sync_msg` a `0x8f013a` falla para `upm` (pool de mensajes del destino).
  **HIPÓTESIS**

### 10.2 Lo que falta para que se dispare el `EV OFF` (respuesta pedida)

1. **Ver** el `EV OFF` (instrumentación): el anillo se drena entre muestreos ⇒ hay que leerlo **en vivo**.
   Es lo que hace el parche `15-upm-boot-factor.patch` (§11) — con él se ve la línea en el log de QEMU en
   el instante en que se escribe, sin tocar al invitado.
2. **Dato de modelo que falta, en orden de sospecha** (criterio de cierre de cada uno entre paréntesis):
   * el **registro de apagado del Backup** `0x920020` (flag que fuerza el motivo a `0x1c`) y `0xfa007f`
     (offset del `sus_error` en IRAM). Si `0x920020` vale 0 en la NAND emulada, **nunca** habrá
     `SUS_ERROR` aunque llegue el `29` (se comprueba leyendo el Backup de la NAND con el parser del §12.2);
   * **quién manda el `OFF_FACTOR` 29** (`0x920168`). Si en el emulador ese emisor no reenvía el `29`, no
     hay `add_off_factor: 0x1d` (se cierra con la sonda `osal_snd_msg` filtrada por `r0 == 0x920021` del §11);
   * el **factor 19** previo (`BATT_THERMAL`/`BOX_THERMAL`), que llega por
     `k_upm_apicb_heat_alert_self_get` (`0x520`) y depende de las temperaturas del sub-micro
     (`Box_Temperature_Snd 0x93`): es el tema 3. Sin él la lista arranca vacía y el `by check` toma el
     camino del defecto del §7.2 desde el principio.
3. **Nada de esto hace falta inventarlo**: los tres datos salen del Backup de la NAND y de los mensajes del
   invitado; el parche no modela ningún valor nuevo.

---

## 11. Instrumentación (sin tocar la lógica)

### 11.1 Traza por PC con el plugin TCG del emulador

`a6000-qemu/tools/a6ktrace.c` es un plugin de QEMU hecho para esto (`-plugin`), invisible al invitado y
sin perder eventos con 4 vCPU. **No compila en Linux tal cual** (usa `st_mtimespec`, de macOS): se
compila con una equivalencia y sin tocar el fichero (**MEDIDO**, compilado y cargado en esta sesión):

```bash
gcc -shared -fPIC -O2 -Dst_mtimespec=st_mtim -o /tmp/liba6ktrace.so tools/a6ktrace.c \
    $(pkg-config --cflags glib-2.0) -Iqemu/include/qemu -Iqemu/include $(pkg-config --libs glib-2.0)
# A6K_QEMU=... ./run.sh -display none -plugin /tmp/liba6ktrace.so,fn=/tmp/sondas.txt -D /tmp/traza.log
```

VA de las sondas (`.text` `0x3f326000`, medido en la WBI; `fn=<hex> <etiqueta>`, con `fnwords=4`):

| sonda | VA | para qué |
|---|---|---|
| `k_upm_resume` | `0x3f3386b8` | ¿se llama al reanudar? |
| `k_upm_setup_boot_factor` | `0x3f3321d0` | entra (r0 = 4) y sale |
| `Backup_read` (externa) | VA del módulo que la exporta; filtrar por `lr` en `0x3f3322xx..` | las 14 lecturas: `r0` = propiedad, `r1` = destino |
| `add_off_factor` | `0x3f334930` | `r0` = mensaje: `[r0]`, `[r0+4]` factor, `[r0+8]` motivo (`fnwords=4`) |
| `get_max_off_factor` | `0x3f3347a0` | valor devuelto ⇒ §7 |
| `k_upm_off_factor_handler_active` | `0x3f335fb4` | `by off` / `by check` |
| `..._res/_sus/_inactive/_inacting_im/_inacting_app2/_inacting_app` | `0x3f336560`, `0x3f3368a8`, `0x3f336a18`, `0x3f336d7c`, `0x3f336f74`, `0x3f3379b4` | qué mensaje recibe cada estado |
| `k_upm_set_sus_error` | `0x3f336390` | el `SUS_ERROR` |
| `osal_snd_msg` / `osal_snd_sync_msg` (externas) | VA de su módulo | filtrar `r0` = `0x920021` (cola de `upm`), `0x920168`, `0x8f013a` (boottime) |

Además, el plugin ya soporta `comm=` (nombre de tarea) y `#m TEXTO` (marcas), y `ts=1` (reloj del
anfitrión) para ordenar todo con el log de QEMU.

### 11.2 El parche `15-upm-boot-factor.patch`

Añade a la máquina `sony-a6000` la variable de entorno **`A6K_BOOTTIME_LOG=1`** (se lee en
`a6k_init`): un temporizador de 200 ms del
anfitrión lee el anillo del invitado (`0x20000@0x834C0000`, cabecera `WCUN` de 0x20 B) y saca por el log
de QEMU cada línea imprimible nueva (`info_report("sony-a6000: boottime: %s")`). **Solo lectura**
(`address_space_read`), sin estado en el invitado, y no cambia ninguna decisión de `upm`. Uso:

```bash
A6K_BOOTTIME_LOG=1 A6K_NAND=... ./run.sh -display none -D /tmp/qemu.log   # líneas "sony-a6000: boottime: ..."
# con el arnés: export A6K_BOOTTIME_LOG=1 antes de python3 scripts/emu/completa.py arrancar ...
```

Compila (`ninja -C qemu/build libsystem_arm.a.p/hw_arm_sony_a6000.c.o`, **MEDIDO**) y aplica limpio
(`patch -p1 --dry-run` en `$A6000_COMPLETO/a6000-qemu`, **MEDIDO**; test
`tests/test_emu_wbi_05_boottime_log.py`).

---

## 12. Cambios propuestos fuera de mi ámbito (diffs para el orquestador)

### 12.1 `scripts/wbi/upm_modulo.py` — leer también el registro de apagado en vivo

Para que el orquestador compruebe en el emulador lo mismo que aquí (§9) sin escribir código nuevo:
añadir al final del `__main__` la impresión de `g+0x44`, `g+0x4c`, `g+0x50` y `g_upm[0]` (los tres flags
del Backup y el estado del autómata), que es información que ya está en la imagen:

```diff
-        reg = struct.unpack('<9I', lee_va(r, pr, base + TEXT_A_GOFF, 36))
+        reg = struct.unpack('<9I', lee_va(r, pr, base + TEXT_A_GOFF, 36))
+        flags = struct.unpack('<3I', lee_va(r, pr, base + TEXT_A_GOFF + 0x44, 12))  # +0x44, +0x48, +0x4c
+        estado = struct.unpack('<I', lee_va(r, pr, base, 4))[0]                     # g_upm[0]
```

### 12.2 Parser del Backup (herramienta nueva, útil a varios temas)

He usado un lector de 40 líneas (cabecera `BK` a `0x82EC0000`, tabla de sub-tablas en `0x100`, tabla de
propiedades de 5/6 B, puntero `(1<<24)|offset`) para comparar la cámara con el PC. Propongo dejarlo como
`scripts/wbi/backup_ram.py` con una función `props(imagen_bytes) -> {(sub<<16)|idx: bytes}` y un CLI
`backup_ram.py IMAGEN [ID]`; así el `0x920020`/`0xfa007f`/`0x510023` de la NAND emulada se comprueban sin
depender de la WBI (que no los lleva, §9). No lo he añadido porque `scripts/wbi/` no es mi ámbito.

### 12.3 `tools/a6ktrace.c` (árbol del emulador)

Una línea para Linux: `st.st_mtimespec.tv_nsec` → `st.st_mtim.tv_nsec` (o `#ifdef __APPLE__`). Sin eso el
plugin no se puede construir fuera de macOS y esta traza queda fuera del alcance de todos.

---

## 13. Lo que queda abierto

| # | pregunta | criterio de cierre |
|---|----------|--------------------|
| 1 | Dueño de `0x920168` y si reenvía `(0x92015a, factor, 29, 31)` como `0x920141 factor 29` | sonda `osal_snd_msg` con `r0 == 0x920021` y `words=4`: quien mande `[0]=0x920141, [4]=0x1d` es el emisor; su `lr` da el módulo |
| 2 | Si el `by check: 0x1` es el defecto del §7.2 con un solo nodo | sonda en `handler_active`: leer `g+0x24`, `g+0x2c..+0x38`, `g+8` en el hit |
| 3 | Si el anillo se vacía (a) o el envío falla (b) | con `boottime-log=on`: si en QEMU sale `EV OFF add_off_factor` y luego el `pmemsave` sale vacío ⇒ (a); si no sale nunca ⇒ (b) |
| 4 | Valor de `Backup 0x920020` (`flag` del motivo forzado) en la NAND emulada y en la cámara | `backup_ram.py` (§12.2) sobre el volcado de la NAND; en la cámara, la misma propiedad por SWD (no autorizado aquí) |
| 5 | Qué propiedad escribe el `Backup_write` de la cola de `k_upm_setup_boot_factor` (`0xcb34`) | sonda en `Backup_write`, `lr` en `0x3f332xxx`, leer `r0` (id) y las 4 palabras de `r1` |

## 14. Riesgos

* El §7.2 es un **defecto real de Sony** en `get_max_off_factor`: si se «arregla» en un CFW, el
  comportamiento dejaría de ser el de la cámara. **No** proponerlo.
* El parche `15` es observación pura; aun así añade un temporizador de 200 ms con `QEMU_CLOCK_REALTIME`:
  coste despreciable (128 KiB de copia cada 200 ms) pero conviene dejarlo apagado por defecto (lo está).
* Las VA del §11 son las de **esta** WBI (`.text = 0x3f326000`). Si un paquete mueve `upm.ko`, hay que
  recalcular con `scripts/wbi/upm_modulo.py` antes de sondear.
* Todo lo «cámara» de este informe es lectura de capturas ya volcadas: ni SWD, ni R48, ni USB, ni flasheo.
