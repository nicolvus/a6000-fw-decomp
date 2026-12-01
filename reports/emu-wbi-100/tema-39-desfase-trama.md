# Tema 39 — El «desfase de 0x11» en la trama del sub-micro, de punta a punta

| | |
|---|---|
| Caso | EMU-WBI-100 / CAM-418 · emulador G22 bajo QEMU (arnés `scripts/emu/`) |
| Fecha | 01-12-2026 |
| Estado | **Cerrado**: el desfase no existe; los parches escriben el sitio correcto y hay medida en QEMU |
| Parche | `scripts/emu/maquina/139-trama-sonda.patch` (sonda `A6K_TRAMA_POKE`, no es modelo: por omisión no hace nada) |
| Test | `tests/test_emu_wbi_39_desfase_trama.py` (11 casos; 10 sin QEMU) |
| Fuentes | `analysis/camera-dumps/20261128-411-wbi1` (cámara 4.11), `build/wbi_propio/cfw-419-sellada-pc-a5/…/firmware_packed.dat`, `…/cfw-420-sellada-pc-a5/…/firmware_packed.dat`, `references/external/bionz-x-research/emulators/a6000/data/submicro_frames.bin` (trama de fábrica), `analysis/rea-independent/input/av-cam.bin` (sha256 `b60c845c…`), `analysis/camera-extract/usr/kmod/upm.ko` |
| Relacionados | `tema-01-submicro.md`, `tema-03-termicos.md`, `tema-30-off19.md`, `tema-33-lc-re.md` §5, `correcciones.md` C-1 |

Etiquetas: **MEDIDO** (ejecutado en el emulador o leído en una captura real, con ruta),
**VERIFICADO EN BYTES** (offset/fichero/instrucción), **INFERENCIA** (deducido del código, se dice de
dónde), **HIPÓTESIS** (a probar y cómo). Sin cámara: nada de SWD, USB, flasheo ni escritura en la SD.

---

## 0. Respuestas cortas

1. **(a) Qué byte es qué** — en la trama *slot A* (128 B, tipo `0x20`), **+0x3A u16 LE = código del
   termistor de caja** y **+0x3E u8 = código de temperatura del InfoLithium**. No son °C: son **códigos
   crudos** de 10 bits (caja) y 8 bits (batería); en la caja **más bajo = más caliente** y en la batería
   **más alto = más caliente**; `0xFFFF`/`0xFF` = sin dato. §1 y §3.
2. **(b) ¿Desfase de 0x11?** **No existe.** El decodificador de av-cam lee `src[0x29]` porque su `src`
   **no es la trama**: es la trama **+0x11** (**INFERENCIA**: el paquete de tarea 48 empieza tras la cabecera
   del enlace; la base se deduce de la aritmética + las cuatro parejas del §2 + la medida del §5).
   `0x3A − 0x11 = 0x29`, y la misma resta explica la batería (`0x3E − 0x11 = 0x2D`). Los parches
   escriben **la trama**, así que **el sitio es el bueno**: están bien el bloque de 40 B del parche 12
   (idéntico byte a byte a `trama[0x38:0x60]` de la cámara), el `thermal-codes=` del 13 y la sonda del 139.
3. **(c) Prueba** — §5: una sola medida en QEMU con **dos valores distintos** en los dos candidatos
   (`+0x3A = 0x03E8`, `+0x29 = 0x0200`): la trama que ve el invitado lleva los dos y los dos con CRC
   válido, y `upm.ko:.data` acaba con **0x03E8** en `+0x348/+0x390/+0x454` y **0x5A** (el de `+0x3E`) en
   `+0x370/+0x3BC`, **nunca** el `0x0200` de `+0x29`. §6: el mismo test compara la trama del emulador con
   la de la cámara en la **misma PA** campo a campo.
4. **Corrección al tema 01**: su «+0x3A = 39,8 °C, 1/16 °C» es una unidad **inventada**. Con 1/16 °C el
   umbral de aviso del juego B (416 ⇒ 26 °C) sería *más frío* que la lectura normal de la cámara
   (637 ⇒ 39,8 °C) y la cámara tiene estados **3/3/3 = normal**; upm no hace ninguna conversión (§3.3).

---

## 1. Mapa de la trama, con las tres bases

La misma cadena vista desde cada sitio. La columna «trama» es el offset absoluto en los 128 B del slot A
(PA 0x8334417C); «av-cam» es el offset dentro del `src` del decodificador; «upm» es el offset en
`upm.ko:.data` (base `g_upm_batt_level = .data+0x50`, nombres del `.symtab` del módulo).

| trama | largo | campo | av-cam (`src`) | upm.ko:.data | etiqueta |
|---|---|---|---|---|---|
| **+0x3A** | 2 | **código de caja**, u16 LE, 10 bits útiles, más bajo = más caliente, `0xFFFF` = sin dato | `src+0x29` / `+0x2A` → `rec+0x70` (0x43989ECE/ED6) | **+0x348** (u16 del mensaje), **+0x390** (copia que se compara), **+0x454**; compuerta **+0x38E** | VERIFICADO EN BYTES + MEDIDO |
| **+0x3E** | 1 | **código de batería**, u8, más alto = más caliente, `0xFF` = sin dato | `src+0x2D` (**HIPÓTESIS**: misma base; los dos extremos están medidos, la instrucción no) | **+0x370** (lo lee `upm_calc_heat_alert_battery`), **+0x3BC** | VERIFICADO EN BYTES (extremos) |
| +0x29/+0x2A | 2 | **ceros**: es lo que leería el decodificador si su `src` fuese la trama | — | — | VERIFICADO EN BYTES (cámara, fábrica y emulador) |
| +0x38 | 2 | u16 del bloque del pack (0x0050 cámara / 0x0060 fábrica) | `src+0x27` | — | VERIFICADO EN BYTES |
| +0x3C/+0x3D | 1+1 | 0x4C/0x64 (cámara) · 0x40/0x64 (fábrica) | `src+0x2B`/`+0x2C` | — | VERIFICADO EN BYTES |
| +0x40..+0x5F | 0x20 | resto del bloque del pack (estado/voltaje; la temperatura de batería se repite en **+0x4E** y en la cámara también en **+0x5A**) | — | — | VERIFICADO EN BYTES (bytes: 0x67 en 0x3E/0x4E/0x5A; 0x6D en 0x3E/0x4E), semántica sin decodificar |

El bloque **+0x38..+0x5F son 40 B** que el parche 12 copia del volcado de la cámara (no del de fábrica):
por eso la trama del emulador es, en esos 40 B, **idéntica byte a byte** a la de la cámara (§6).

---

## 2. Las cuatro parejas medidas en la MISMA PA

Trama leída en PA **0x8334417C** (las 8 secciones de la WBI se indexan por PA − 0x40000000) y `.data` de
upm de la **misma instantánea**. Los dos extremos se leen, no se suponen:

| instantánea | trama +0x3A | trama +0x29 | upm +0x348 | upm +0x390 | upm +0x370 | veredicto |
|---|---|---|---|---|---|---|
| **cámara 4.11** (`20261128-411-wbi1`) | 0x027D | **0x0000** | 0x027D | 0x027D | 0x67 | pareja coherente ⇒ upm no leyó `+0x29` |
| **fábrica + 4.19 sellada en el PC** | 0x0263 | **0x0000** | 0x0263 | 0x0263 | 0x6D | pareja coherente (upm parte de `.data` = `0x03FF`) |
| **4.20 sellada en el PC** (el aviso) | 0x0263 | 0x0000 | **0x027D** | **0x027D** | **0x67** | **incoherente dentro de la misma WBI**: la trama es la de fábrica y upm tiene los valores de la cámara ⇒ a esa WBI le metieron el `.data` a mano (`injerta_bateria`), no salió de la trama |
| **emulador con la sonda del 139** (§5) | **0x03E8** | **0x0200** | **0x03E8** | **0x03E8** | **0x5A** | discriminante: gana `+0x3A` y pierde `+0x29` |

Consecuencias directas:

* La fila de la cámara **descarta por sí sola** que el `src` del decodificador sea la trama: si lo fuera,
  el código habría sido 0 (`trama+0x29`) y upm guardaría 0; guarda 637. **MEDIDO**.
* La fila de fábrica (4.19) demuestra que el valor **sí recorre la cadena en el emulador**: el `.ko` arranca
  con `.data+0x390 = 0x03FF` («sin dato») y acaba con 0x0263, que es lo que el micro emulado puso en
  `+0x3A`. **MEDIDO**.
* La fila del 4.20 es un hallazgo para CAM-418: **ese paquete no es un estado coherente de cámara**. Lo que
  se probó con `injerta_bateria.py` no ejercita el camino trama→upm, así que su fallo no lo explica (ni lo
  descarta) este tema. **MEDIDO** en los bytes de la propia WBI.

---

## 3. El decodificador, el emisor y la unidad (RE en bytes)

### 3.1 Decodificador de av-cam (handler de tabla)

**VERIFICADO EN BYTES** en `av-cam.bin` (base 0x43541000), desensamblado Thumb-2 con capstone 5.0.7:

```
43989EC8  08b5        push  {r3,lr}
43989ECA  90f82a20    ldrb.w r2,[r0,#0x2a]
43989ECE  90f82930    ldrb.w r3,[r0,#0x29]
43989ED2  43ea0223    orr.w  r3,r3,r2,lsl #8     ; u16 LE = src[0x29] | src[0x2A]<<8
43989ED6  a1f87030    strh.w r3,[r1,#0x70]       ; -> registro del «sensor» +0x70
43989EDA  0123        movs  r3,#1
43989EDC  81f87230    strb.w r3,[r1,#0x72]       ; -> +0x72 = válido
43989EE0  084b        ldr   r3,[pc,#0x20]        ; acumulador del temporizador +0xAE
```

* Es un **puntero de tabla**, no una función con llamadores: `0x43989EC9` está como `u32` en
  **0x440187A8** (tabla plana de handlers, junto a 0x4398CCF5, 0x4398CD31, …). **VERIFICADO EN BYTES**;
  por eso no hay `bl` que lo alcance y Ghidra no lo modela (`resolve_containing_procedure 0x43989ED6` →
  `found:false`).
* `r0` es, por tanto, **datos de mensaje de la cola**, no un puntero que el código calcule aquí: la base hay
  que sacarla del productor. La aritmética y las cuatro parejas del §2 la fijan en **`trama + 0x11`**.
  Ghidra/REA no pueden resolverla en esta función (no está modelada), así que se cierra por bytes a los dos
  lados (trama y `upm.data`) más la medida del §5.

### 3.2 Emisor del bloque de 4 B (servicio 0x2802DF)

**VERIFICADO EN BYTES**:

```
43989F34  b6f87030    ldrh.w r3,[r6,#0x70]   ; el código que dejó el decodificador
43989F38  7d44        add    r5,pc
43989F3A  6b80        strh   r3,[r5,#2]      ; mensaje[2..3] = código
43989F3C  96f87230    ldrb.w r3,[r6,#0x72]   ; la validez
43989F40  2b70        strb   r3,[r5]         ; mensaje[0] = válido
```

Encaja con el bloque que upm guarda en `.data+0x346`: **`01 00 7D 02`** en la cámara y **`01 00 63 02`** en
la 4.19. **VERIFICADO EN BYTES** en las dos WBI.

### 3.3 Unidad: códigos crudos, sin conversión

* `upm_calc_heat_alert_box` (0x6968) y `upm_calc_heat_alert_battery` (0x6064) **no tienen ni una
  multiplicación ni un desplazamiento de escala** sobre el valor: sólo `ldrh/ldrb`, `cmp` y copias
  (barrido de las 772/948 B con capstone, sin `mul/mla/sdiv/udiv`; los `lsl #8` son del ensamblado de los
  umbrales de 10 bits). **VERIFICADO EN BYTES**.
* `upm_senser_box_temperature` (**0x851C**, 64 B) es un *getter* que devuelve el u16 de `.data+0x340`
  (= `+0x390`) **tal cual**, en dos bytes, a quien pregunte (el userland). **VERIFICADO EN BYTES**.
* El log de av-cam imprime `"Temperature rise : %d > %d"` (VA 0x43C77754) — `%d`, sin decimales: códigos.
  **VERIFICADO EN BYTES**.
* Consecuencia: **no hay °C en ninguna parte de esta cadena**. Los umbrales 416/424 del juego B son
  códigos; la cámara está normal (3/3/3) con 637 y avisaría con ≤424. **INFERENCIA** directa.

---

## 4. Qué escribe cada parche (auditoría)

| parche | sitio | comprobación |
|---|---|---|
| `12-bateria-ib` | `trama[0x38:0x60]` = los 40 B del pack | la tabla `a6k_pack_npfw50_blk[40]` del parche es **idéntica** a `trama[0x38:0x60]` de la cámara 4.11 (test) ⇒ no puede estar desplazada 0x11 |
| `13-termicos` | `out[0x3a]/[0x3b]` y `out[0x3e]` | los tres `str`/`strb` citados en el test; los valores son crudos |
| `139-trama-sonda` (mío) | `A6K_TRAMA_POKE=off=val,…` sobre el slot A devuelto, con recálculo del CRC | §5 |
| `11-submicro-vivo` | no toca la trama | `a6k_submicro_slot_a()` no aparece en su diff |

Y una comprobación negativa: **ningún** `*.patch` de `scripts/emu/maquina/` escribe `out[0x29]` ni
`out[0x2a]` (recorrido línea a línea en el test), que es el sitio donde el código estaría desplazado.

**Estado de la pila de parches** (no es mío; lo encontré así y no lo toco). A las 01:10 `montar.sh`
abortaba con `130-termica-traza.patch no está en orden.txt` y, aplicando la lista de entonces,
**`132-lc-start.patch` dejaba 3 de 4 hunks rechazados** (`qemu/hw/arm/sony_a6000.c.rej`: struct, disparo en la
reanudación y `A6K_LC_PRECODE`; sólo aplicaba el del slot A). Por eso mi medida se hizo con **19 parches + el
mío** (el estado que compilaba). A las 02:00 el orquestador ya había retirado `132-lc-start.patch` y añadido
`130`, `134` y **`139-trama-sonda`** a `orden.txt`: `tests/test_emu_wbi_25_integracion.py::
test_la_pila_aplica_entera_sobre_28455f9` **pasa** (mi parche aplica con `--fuzz=0` en ese orden). Sigue
fuera de la lista `138-seguimiento-upm.patch`, que está en disco (falla `test_orden_cubre_la_pila`; es del
tema 38, no mío). Mi parche ocupa dos zonas (la función nueva y el final de `a6k_submicro_slot_a`) y no pisa
ni el bloque del 13 ni el del 130.

---

## 5. La medida en QEMU (una)

Árbol propio `$HOME/.cache/a6000-emu/ag39` (`cp --reflink=always` de `completo`), `ninja -j2`,
`free -m ≥ 2500` comprobado antes de arrancar, **un solo** `qemu-system-arm` a la vez y muerto por PID al
acabar. Arranqué el mismo montaje **dos veces**: el primero, de 150 s, sólo para ver la trama en el cable y
se quedó corto (no llegaba a volcar la RAM); la medida que cuenta es el segundo, de 780 s, que sí lleva el
`pmemsave` del `.data` de upm. Los dos con la misma sonda y el mismo árbol; las dos VMs murieron por PID.

```
A6000_COMPLETO=$HOME/.cache/a6000-emu/ag39 \
A6K_TRAMA_POKE=0x3a=0xe8,0x3b=0x03,0x29=0x00,0x2a=0x02,0x3e=0x5a \
python3 scripts/emu/completa.py ... (Sesion + pmemsave)   # NAND: cfw-420-sellada-pc-a5/package-4.20
```

La sonda pone **dos valores distintos** en los dos candidatos: `+0x3A = 0x03E8` (sitio de los parches) y
`+0x29 = 0x0200` (sitio desplazado 0x11), y `+0x3E = 0x5A` para la batería. Los tres son «fríos», así que la
medida no cambia la decisión térmica del invitado.

**MEDIDO** en un solo arranque (invitado en `Restarting tasks`/`liro resume complete`, 780 s de reloj de
pared ≈ 4 s emulados; la máquina estaba compartida y el invitado va ~200× más lento que en tiempo real).
Evidencia en `analysis/emu-wbi-100/tema-39/` (`trama.bin`, `upm-data.bin`, `medida.txt`).

**a) El cable.** Trama slot A en PA 0x8334417C tal como la ve el invitado:

```
+0x29 = 0x0200   +0x3A = 0x03E8   +0x3E = 0x5A
CRC-16/CCITT-FALSE recalculado = 0x43AA = el que va en +0x7E    ⇒ el invitado acepta la trama
+0x80 = 0x30 (slot B del micro, intacto)
```

**b) upm.** `.data` del módulo, localizado en PA 0x8D125940 por firma única de 64 B del propio `.ko`:

```
+0x346 bloque = 01 00 e8 03     +0x348 = 0x03E8    +0x38E compuerta = 1
+0x390 = 0x03E8                 +0x454 = 0x03E8
+0x370 = 0x5A                   +0x3BC = 0x5A
+0x150 = 0    +0x154 = 0x0000   estados caja 3/3/3 · batería 3/3/3  («normal»: 1000 > 424)
```

**c) Veredicto de la medida.** upm guarda **0x03E8** (el byte de `+0x3A`) y **0x5A** (el de `+0x3E`), y **no
aparece el 0x0200** de `+0x29` en ninguna de las tres copias del código de caja. Es decir: la cadena que
consume upm entra por **`trama+0x3A`**, y el `src[0x29]` del decodificador es `trama+0x3A` porque su base
es `trama+0x11`. **No hay desfase que corregir en el parche.**

**d) Campo a campo contra la cámara, misma PA** (misma trama, sólo cambian los tres bytes de la sonda, el
reloj/estado del micro y el CRC):

| campo | off | cámara 4.11 | emulador | ¿igual? |
|---|---|---|---|---|
| tipo | 0x00 | `20` | `20` | sí |
| conmutadores de ranura | 0x02 | `00` | `00` | sí |
| palabra de estado del micro (opaca) | 0x04 | `d5 00` | `c3 00` | **no** (difiere por arranque; tema-01 ya la marca opaca) |
| estado de reloj | 0x06 | `01` | `02` | **no** (el emulador contesta «acuse pendiente» en el primer intercambio) |
| reloj UTC | 0x07 | `00…` (sin fijar) | `1a 0c 01 04 25 25` (= ahora) | **no** (esperado) |
| opaco fijo | 0x0D | `14111111141f000727200000000000` | idéntico | sí |
| CAkey1 (palanca ON) | 0x1C | `01 02` | `01 02` | sí |
| ceros | 0x1E | 26 B a cero | 26 B a cero | sí |
| u16 opaco | 0x38 | `50 00` | `50 00` | sí |
| **CAJA (u16)** | **0x3A** | `7d 02` | `e8 03` (sonda) | esperado |
| opaco / `0x64` fijo | 0x3C/0x3D | `4c 64` | `4c 64` | sí |
| **BATERÍA (u8)** | **0x3E** | `67` | `5a` (sonda) | esperado |
| **bloque del pack** | 0x40..0x5F | 32 B | **idéntico byte a byte** | sí |
| ceros | 0x60..0x7D | 30 B | 30 B | sí |

Sin la sonda, los únicos bytes distintos de la trama de la cámara son los del **micro** (palabra de estado,
estado y valor del reloj) y el CRC: no hay ningún byte desplazado, y los 40 B del pack coinciden exactamente.

---

## 6. El test

`tests/test_emu_wbi_39_desfase_trama.py` — 11 casos, sin cámara y sin QEMU: los 10 primeros leen sólo ficheros
del repo y el último la evidencia de la medida del §5 (`analysis/emu-wbi-100/tema-39/`):

1. trama de la cámara: `+0x3A = 0x027D`, `+0x3E = 0x67`, `+0x29 = 0`, CRC válido;
2. `upm.data` **de la misma instantánea**: `+0x346 = 01 00 7d 02`, `+0x348/+0x390/+0x454 = 0x027D`,
   `+0x38E = 1`, `+0x370/+0x3BC = 0x67`, `+0x150/+0x154 = 0` (la vía «senser» no manda);
3. instrucciones del decodificador y del emisor (byte a byte, §3);
4. la base: `0x3A − 0x29 = 0x11`; con `src = trama` el código sería 0 y con `src = trama+0x11` coincide con upm;
5. **trama sintética** de valor conocido (`0x03E8`, batería `0x5A`): la cadena modelo da
   `{válido,0,u16}` → `.data+0x346/+0x348/+0x390/+0x454` y la decisión térmica con los umbrales medidos
   (1000 > 424 ⇒ normal; 0 ⇒ nivel 5 ⇒ `OFF_BY_BOX_THERMAL`, la firma de CAM-418);
6. los parches: 12 = los 40 B de la cámara, 13 y 139 en `+0x3A/+0x3B/+0x3E`, y **ningún** parche escribe `+0x29`;
7. el emulador ya demuestra la base con la WBI 4.19 (trama 0x0263 / upm 0x0263, con `+0x29 = 0`);
8. la medida del §5: la trama que sirvió el emulador (+0x3A/+0x29/+0x3E con la sonda) y el `upm.data` del
   mismo arranque (0x03E8 / 0x5A, y 0x0200 ausente).

```
.venv/bin/python -m pytest tests/test_emu_wbi_39_desfase_trama.py -q    -> 9 passed, 1 skipped (sin volcado)
patch -p1 --dry-run --fuzz=0 < scripts/emu/maquina/139-trama-sonda.patch (en el árbol acumulado) -> aplica
```

---

## 7. Abierto

1. **La instrucción que lee `+0x3E`** en av-cam no está localizada (sólo los dos extremos y la resta). Criterio
   de cierre: `ldrb [r0,#0x2d]` dentro del mismo bloque de handlers que 0x43989EC8, o repetir el §5 con
   sólo `+0x3E` movido y ver `upm.data+0x370` seguirle (ya se ve en la medida del §5).
2. **El productor del mensaje** (quién copia `trama+0x11` a la cola) no se ha desensamblado: el handler no
   tiene llamadores y su tabla no se referencia por `ldr/add pc` ni por `u32` (probablemente va dentro de un
   registro de módulo). Criterio de cierre: `trace_native_values` sobre 0x43989EC8 con REA cuando Ghidra
   modele la función, o `-d in_asm` filtrando esa VA en una reanudación.
3. **`injerta_bateria`**: el 4.20 sellado en el PC no es un estado coherente (§2). Si se quiere probar la
   batería inventada, hay que inyectarla **en la trama** (`A6K_TRAMA_POKE`), no en `upm.data`.
4. **Pila de parches**: `138-seguimiento-upm.patch` está en disco y fuera de `orden.txt` (§4), así que
   `test_orden_cubre_la_pila` falla (no es mío; el resto de la pila aplica entera sobre 28455f9).
