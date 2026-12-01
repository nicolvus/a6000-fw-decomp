# Tema 59 — T56-2: la subregión RAM no alineada a página dentro de la región IO del PL310

| | |
|---|---|
| Caso | EMU-WBI-100 / CAM-418 · **estático sobre el árbol QEMU 10.1 de `a6000-qemu/`**, sin cámara |
| Fecha | 02-12-2026 |
| Estado | **CERRADO con corrección de premisa**: el modelo de memoria **no** rompe el arranque por esa desalineación (no hay assert activo ni fallo silencioso en esa geometría) y la variante «correcta» de §5 **produce el mismo despacho**, así que tampoco puede quitar los ~90 ms. Se dan la regla que sí hay que respetar y un test que la fija |
| Encargo | T56-2 (`tema-56-temporizacion.md` §7): «la variante con subregión RAM no alineada rompe el arranque sin mensaje; averiguar por qué» |
| Ficheros | este informe · `arnes/tests/test_emu_wbi_59_alineacion_ram.py` (12 casos, sin QEMU) · **no** se toca el parche `158` (es de T56-1) ni `orden.txt` |
| Evidencia | `a6000-qemu/qemu` (QEMU 10.1.0, pila de 24 parches aplicada) leído línea a línea; simulador del modelo de memoria portado en el test |
| Cámara | **no se ha tocado**; **no se ha lanzado QEMU ni compilado** (regla de la sesión) |

Etiquetas: **VERIFICADO EN CÓDIGO** (leído literalmente en `fichero:línea` de este árbol) ·
**MEDIDO EN EL MODELO** (el test de Python reproduce la decisión y pasa) · **MEDIDO** (de otro informe) ·
**INFERIDO** · **HIPÓTESIS**.

Aviso de ruta: en QEMU 10.1 `softmmu/memory.c` ya no existe; el fichero es **`system/memory.c`**
(renombrado en 9.2) y comparte el modelo con **`system/physmem.c`**. Las citas van con el nombre actual.

---

## 0. Respuesta corta

1. **No hay ningún assert activo en esa geometría y no hay fallo silencioso.** Una RAM de 0xD0 B en
   `0x730` dentro de una región IO de `0x1000` en `0xF8002000` es *legal*: la página se degrada a
   **subpágina** (`subpage_t`) y todos los accesos quedan bien servidos (§2, §3). **VERIFICADO EN CÓDIGO.**
2. **La variante revirada y la «correcta» de §5 dan exactamente el mismo despacho**: página 0xF8002000
   partida en registro / RAM / registro, servida por `subpage_t`. La única diferencia es *qué* MR queda
   en el trozo RAM y *de quién* es el `ram_block`; el trato que recibe el invitado es idéntico, y el
   coste también: **una salida MMIO por acceso, en las dos**. **MEDIDO EN EL MODELO** (§3).
3. Consecuencia dura para T56-1: **el parche 158 no puede bajar `entry_resume` a ≤20 ms** (salvo que el
   coste dominante del tramo no sea la salida MMIO, cosa que sólo la corrida dirime — §3). El camino
   rápido de TCG exige la **página entera** de RAM y alineada en su base (`cputlb.c:1047-1053`,
   `1066-1075`); mientras el registro del PL310 (`0x000-0x730`) comparta la página de 4 KiB con la
   ventana (`0x730-0x800`), la página es subpágina y **todo** acceso a ella paga la salida. Que la RAM
   vaya en el offset 0 no cambia ese hecho. **INFERIDO del código + MEDIDO EN EL MODELO** (§3, §5).
4. **Dónde sí hay un fallo duro por alineación**: una RAM desalineada **que llegue a cubrir una página
   entera** (p. ej. `0x3000` en `0xF8002730`) hace que `offset_within_region` de la sección de página no
   caiga en base de página y QEMU aborta en **`accel/tcg/cputlb.c:1080`** —
   `assert(!(iotlb & ~TARGET_PAGE_MASK))`— con mensaje. Con 0xD0 no se llega ahí. **VERIFICADO EN CÓDIGO**
   (§4; caso 8 del test).
5. Y el arranque roto de las tres corridas, entonces, **no lo explica el modelo de memoria**. El
   `qemu.log` del arnés recoge stderr (`completa.py:94-96`), de modo que un assert habría quedado escrito;
   los candidatos reales y cómo distinguirlos en una corrida están en §6. **HIPÓTESIS** hasta que se mida.

---

## 1. El mapa que hay hoy

| qué | valor | fuente |
|---|---|---|
| base del PL310 | `0xF8002000` | `hw/arm/sony_a6000.c:87` (`A6K_L2C_BASE`), mapeado en `:4429` |
| región del modelo | IO `0x1000` llamada `l2x0_cc`, registrada en el bus | `hw/misc/arm_l2x0.c:215-217` |
| ventana de mantenimiento | `0x730-0x800`: se lee 0, la escritura se ignora | `hw/misc/arm_l2x0.c:71-73` y `119-122` |
| página del destino | `0xF8002000`, la ventana cae en el **offset `0x730` de esa misma página** | `0xF8002730 & 0xFFF = 0x730` |
| tamaño de página | **4 KiB** (`TARGET_PAGE_BITS = 12`) | `target/arm/cpu-param.h:31-32` (`TARGET_PAGE_BITS_VARY`) + `target/arm/cpu.c:2273-2288` (`pagebits = 12` para v7VMSA) |
| vecinos de la página | MPCore `0xF8000000` (`sony_a6000.c:4417`); regfile `io-f8` `0xF8000000+0x100000` **con prioridad −1000** (`:4912`, `:742`) | — |

Que la página sea de 4 KiB no es un detalle: se decide **en tiempo de ejecución** según la CPU, y con
ella el troceado del modelo de memoria. **VERIFICADO EN CÓDIGO.**

---

## 2. La cadena de código, paso a paso

### 2.1 Añadir la subregión no mira la alineación — `system/memory.c:2641-2671`

`memory_region_add_subregion_overlap()` fija `subregion->priority` y llama a
`memory_region_add_subregion_common()`, que hace tres cosas (`:2647-2653`): `assert(!subregion->container)`,
`subregion->container = mr` y **`subregion->addr = offset`**. No hay ninguna comprobación de alineación,
ni de que la hija sea RAM, ni de que el padre sea IO. Una subregión RAM desalineada dentro de una IO
**se acepta sin rechistar**. **VERIFICADO EN CÓDIGO.**

### 2.2 `render_memory_region`: los FlatRange y `offset_within_region` — `system/memory.c:594-684`

* `base += mr->addr` (`:614`): la dirección absoluta de la región es la del padre más su offset.
* recorte contra el `clip` del padre (`:619-625`).
* **las subregiones se dibujan primero** (`:636-639`); el cuerpo de la región sólo rellena los huecos que
  queden (`:657-683`). Por eso «lo superpuesto con prioridad» gana: no es un solape, es orden de dibujado.
* sólo las regiones que **terminan** (RAM e IO, `mr->terminates`, `:641-643`) generan rango.
* **`offset_in_region = clip.start - base`** (`:645`), y cada trozo insertado se lleva su
  `fr.offset_in_region` (`:664`, `:680`) y su `fr.addr` (`:665`, `:681`). Es el dato que después será
  `MemoryRegionSection::offset_within_region` (`section_from_flat_range`, `:235-248`) y, en el TLB, el
  `xlat` del acceso ( `physmem.c:374-377`).
* un alias se resuelve aquí (`:627-633`): el FlatRange que sale apunta al **MR real**, no al alias.

**Clave para T56-2**: `render_memory_region` **no** exige que `fr.offset_in_region` sea múltiplo de
página. Puede perfectamente ser 0 en un rango que empieza en `…730`. Eso es legítimo y es lo que pasa en
las dos variantes. **VERIFICADO EN CÓDIGO.**

### 2.3 Fusión de rangos (el «coalescing» de rangos) — `system/memory.c:321-356`

`can_merge` (`:321-333`) sólo une rangos **contiguos, del mismo MR**, con `offset_in_region` continuo y
mismos atributos. En las dos variantes los tres rangos son de MR distintos (registro / RAM / registro),
así que `flatview_simplify` no toca nada y quedan tres. El «coalescing» de MMIO (el de los
`CoalescedMemoryRange`) es otra cosa y **aquí no puede ayudar**: `flat_range_coalesced_io_add`
(`:923-935`) sólo notifica a un listener que implemente `coalesced_io_add` (`:957`), y el único que lo
implementa es **KVM** (`accel/kvm/kvm-all.c:1998` y `:2796`; declarado en `include/system/memory.h:1109`).
Con TCG no hay listener y el aviso se descarta. **VERIFICADO EN CÓDIGO.**

### 2.4 El troceado en páginas: `flatview_add_to_dispatch` — `system/physmem.c:1129-1165`

Para cada FlatRange, en orden de dirección (`generate_memory_topology`, `system/memory.c:761-765`):

1. si empieza **desalineado**, el trozo hasta el final de página va como **subpágina** (`:1135-1148`);
2. si lo que queda es **≥ 1 página**, las páginas enteras van como **sección de página**
   (`register_multipage`, `:1109-1120`), con `size` truncado a múltiplo de página;
3. el resto (la cola) va como **subpágina** (`:1164`).

De aquí sale el reparto que lo decide todo:

| forma del rango | entrada en el despacho |
|---|---|
| arranca en base de página y mide ≥ 0x1000 | **sección de página** (`phys_page_set`, `:1119`) |
| cualquier trozo interior a una página | **subpágina** (`subpage_t`) |

### 2.5 `register_subpage`: aquí están los assert — `system/physmem.c:1078-1106`

```
1082  hwaddr base = section->offset_within_address_space & TARGET_PAGE_MASK;
1084  MemoryRegionSection *existing = phys_page_find(d, base);
1091  assert(existing->mr->subpage || existing->mr == &io_mem_unassigned);
1094  subpage = subpage_init(fv, base);   /* MR de 0x1000 con mr->subpage = true */
1102  start = section->offset_within_address_space & ~TARGET_PAGE_MASK;   /* offset en la página */
1103  end   = start + int128_get64(section->size) - 1;
1104  subpage_register(subpage, start, end, phys_section_add(&d->map, section));
```

`subpage_init` (`:2683-2700`) crea una `MemoryRegion` de E/S de una página con una tabla de `uint16_t`
por byte (`g_malloc0(sizeof(subpage_t) + TARGET_PAGE_SIZE * sizeof(uint16_t))`, `:2688`) y marca
`mmio->iomem.subpage = true` (`:2693`). `subpage_register` (`:2663-2681`) rellena esa tabla de índices de
sección, y **devuelve −1 sin decir nada si `start`/`end` se salen de la página** (`:2668-2669`) — y el
valor de retorno **se ignora** en `:1104`.

Y en tiempo de ejecución, `address_space_lookup_region` (`:344-361`) resuelve la subpágina
(`:356-359`) y los accesos entran por `subpage_read`/`subpage_write` (`:2604-2636`), que **vuelven a
llamar a `flatview_read`/`flatview_write`** (`:2615`, `:2635`): el acceso se traduce **dos veces**.

### 2.6 Cambio de topología: `address_space_update_topology` — `system/memory.c:1080-1134`

`address_space_update_topology` (`:1125-1134`) saca el FlatView del *hash* de vistas
(`memory_region_get_flatview_root` + `generate_memory_topology`, `:701-743`, `:746-770`) y
`address_space_set_flatview` (`:1080-1123`) hace tres cosas: `assert(new_view)`, avisar a los listeners
con el conjunto diferencia (`address_space_update_topology_pass`, `:969-1036`) y **publicar la vista con
`qatomic_rcu_set(&as->current_map, new_view)`** (`:1109`). **Ahí no hay ninguna comprobación de
alineación**: la corrección depende enteramente de que `generate_memory_topology` haya troceado bien. Es
decir, todo lo que puede salir mal por una subregión desalineada sale antes, en `render_memory_region`
(§2.2) o en `flatview_add_to_dispatch` (§2.4); a partir de aquí sólo hay avisos a listeners (KVM, TCG,
dirty-tracking).

### 2.7 Lo que decide TCG — `accel/tcg/cputlb.c:1025-1185`

```
1047  addr_page  = addr & TARGET_PAGE_MASK;
1048  paddr_page = full->phys_addr & TARGET_PAGE_MASK;
1052  section = address_space_translate_for_iotlb(cpu, asidx, paddr_page, &xlat, &sz, ...);
1066  is_ram  = memory_region_is_ram(section->mr);
1069  if (is_ram || is_romd) addend = memory_region_get_ram_ptr(section->mr) + xlat;
1078  if (is_ram) { iotlb = memory_region_get_ram_addr(section->mr) + xlat;
1080              assert(!(iotlb & ~TARGET_PAGE_MASK)); }
1092  else { /* E/S o ROMD */ iotlb = memory_region_section_get_iotlb(cpu, section) + xlat;
1100         write_flags |= TLB_MMIO; ... }
```

Dos hechos que cierran el asunto:

* **la traducción es por página y se hace una sola vez** (`paddr_page`, `:1048`), y
  `address_space_translate_for_iotlb` la hace con `resolve_subpage = false` (`physmem.c:696`): TCG ve
  **la entrada de página**, no el trozo. Si la página es una `subpage_t`, su `mr` es una región de E/S
  (`memory_region_init_io` en `subpage_init`), luego `is_ram` es falso y **la página entera se marca
  `TLB_MMIO`** (`:1100-1102`): cada acceso —también a los bytes RAM— sale del camino rápido y va a
  `int_st_mmio_leN` → `memory_region_dispatch_write` (`:2503`) → `subpage_write` → `flatview_write`.
* el camino directo de RAM (`addend = host + xlat`, `:1071`) **sólo se toma si la sección de página es del
  MR de RAM**, es decir si la RAM cubre la página entera.

---

## 3. Las dos variantes, trazadas

Salida del simulador del test (`test_emu_wbi_59_alineacion_ram.py`, topologías `variante_intentada()`,
`parche_158()`, `diff_s5_sin_alias()` y `ram_entera()`). **MEDIDO EN EL MODELO**; los FlatRange son
consecuencia directa de `render_memory_region` (§2.2). **VERIFICADO EN CÓDIGO** para las dos variantes
reales.

| topología | FlatRange | entrada de la página `0xF8002000` | `0xF8002730` |
|---|---|---|---|
| **hoy** (IO `0x1000`) | `0xF8002000+0x1000 l2x0_cc` (off 0) | **página entera** de `l2x0_cc` | `mmio` — 1 salida |
| **revirada** (RAM `0xD0` en `0x730` dentro del IO) | `+0x730 l2x0_cc` (0) · `0xF8002730+0xD0 cc_op` (**0**) · `0xF8002800+0x800 l2x0_cc` (0x800) | **subpágina**: `0x000-0x72F` l2x0_cc, `0x730-0x7FF` cc_op, `0x800-0xFFF` l2x0_cc | `mmio+subpágina→ram` — **1 salida** |
| **parche 158** (RAM base + alias) | `+0x730 l2x0_cc` (0) · `0xF8002730+0xD0 l2x0.ventana` (**0x730**) · `0xF8002800+0x800 l2x0_cc` (0x800) | **subpágina**, mismo reparto (cambia el dueño del trozo RAM) | `mmio+subpágina→ram` — **1 salida** |
| **§5 literal** (RAM `0x1000` + IO `0x730`) | `+0x730 l2x0_cc` (0) · `0xF8002730+0x8D0 l2x0.ventana` (0x730) | **subpágina**: `0x000-0x72F` IO, `0x730-0xFFF` RAM | `mmio+subpágina→ram` — 1 salida, **pero pierde 0xC00/0xC04 y 0xF40/0xF60/0xF80** |
| **página entera de RAM** | `+0x1000 l2x0.ventana` (0) | **página entera** de RAM | **`ram_directa` — 0 salidas** |

Lo que se deduce, y es el centro del informe:

* **la alineación no es lo que cambia el trato**: la variante revirada no comete ninguna ilegalidad —
  `offset_in_region = 0` en un rango que empieza en `…730` es correcto, `flatview_add_to_dispatch` lo
  recorta y lo mete en la subpágina (§2.4-2.5). El caso 3 del test lo comprueba byte a byte: `0x000-0x72F`
  registro, `0x730-0x7FF` RAM, `0x800-0xFFF` registro, y **`d.silencios == []`**.
* **poner la RAM en el offset 0 no da el camino rápido**: para eso la RAM tendría que ser *toda* la
  página, y entonces se come `CACHE_ID` (`0x000`), `AUX_CTRL` (`0x104`), el filtro de direcciones
  (`0xC00/0xC04`) y los contadores (`0x200-0x21C`) del PL310. El invitado los lee al arrancar y en cada
  `l2x0_info()`; con la página entera de RAM leería 0 (caso 6 del test: `quien_sirve(d, 0xF8002000) ==
  "ram_directa"`, es decir **el registro desaparece**). **VERIFICADO EN CÓDIGO.**

Coste, por tanto: **1 → 1 salidas MMIO**. Y el camino nuevo hace *más* trabajo por acceso
(`io_writex` → `dispatch` → `subpage_write` → `flatview_write` → segunda traducción + `memcpy` +
`invalidate_and_set_dirty`, `physmem.c:2979-2988`) que el de hoy (`io_writex` → `l2x0_priv_write`, que
retorna en la primera línea). **INFERIDO**: con la salida MMIO como coste dominante (~1,2 µs, tema 56 §3),
el 158 no debe mejorar `entry_resume`; puede empeorarlo un poco.

**Predicción falsable, y es la que hay que mirar en la corrida del 158**: en `qemu.log` los ~254 k accesos
a `0xF8002770` **no desaparecen**, cambian de evento: pasan de `memory_region_ops_write` (que es lo que
cuenta la sonda 157, `memory.c:485-489`) a **`memory_region_subpage_write`** (`memory.c:483-484`), que no
lleva nombre de región ni dirección absoluta (`system/trace-events:22`). Si el conteo de
`memory_region_ops_write` a `0xf8002770` cae a 0 **y** `entry_resume` baja a ≤20 ms, este informe se
equivoca y habrá que buscar el mecanismo; si cae a 0 y el tiempo sigue en ~90 ms, es exactamente lo que
dice §3.

---

## 4. ¿Assert activo o fallo silencioso?

Los cinco puntos del camino donde esto puede terminar mal, con su condición exacta:

| # | sitio | condición para dispararse | ¿aplica a la variante revirada? |
|---|---|---|---|
| 1 | `physmem.c:1091` `assert(existing->mr->subpage \|\| == &io_mem_unassigned)` | que la página **ya** la ocupe una sección de página de **otro** MR | **No**: el PL310 cubre la página entera, nadie más se dibuja en ella. Alcanzable sólo con secciones solapadas a mano (`Despacho.add` directo; caso 10 del test) |
| 2 | `physmem.c:1043` `assert(map->sections_nb < TARGET_PAGE_SIZE)` | >4096 secciones en el despacho | No (unas decenas) |
| 3 | `cputlb.c:1080` `assert(!(iotlb & ~TARGET_PAGE_MASK))` | sección de página **de RAM** con `offset_within_region` no alineado, es decir **RAM desalineada que cubre una página entera** | **No con 0xD0** (la cabeza la absorbe la subpágina). **Sí** con `0x3000` en `0x730` (caso 8 del test) |
| 4 | `cputlb.c:1054` `assert(sz >= TARGET_PAGE_SIZE)` | sección de RAM menor que una página en una entrada de página | No: las menores van a subpágina |
| 5 | `physmem.c:744` `assert((orig_addr & ~TARGET_PAGE_MASK) == 0)` | sólo IOMMU, y TCG pasa direcciones alineadas | No |

Y la única vía **silenciosa** del mecanismo:

* `subpage_register` devuelve **−1** si el tramo se sale de la página (`physmem.c:2668-2669`) y
  `register_subpage` **no mira el valor** (`:1104`): esos bytes se quedan en `PHYS_SECTION_UNASSIGNED`
  (índice 0, `:156`), o sea **se leen 0 y las escrituras se tiran, sin un solo mensaje**. Caso 11 del
  test. Pero **no es alcanzable por la vía normal**: `flatview_add_to_dispatch` recorta cada tramo al
  final de página antes de llamar (`:1136-1141`), así que `start/end` siempre caen dentro.

**Conclusión de §4: en esta geometría no hay assert ni fallo silencioso.** Y como el arnés manda stderr
al mismo `qemu.log` (`completa.py:94-96`), un assert habría dejado rastro escrito. Que las tres corridas
no lo tengan es coherente con esto: **lo que rompió el arranque no fue el modelo de memoria**.

---

## 5. Límite del modelo frente a defecto

* **Límite conocido (no es un bug)**: la memoria de QEMU se despacha a **granularidad de página**; no hay
  camino rápido «parcial». Un reparto dentro de una página obliga a `subpage_t` y a `TLB_MMIO` para toda
  la página (§2.4-2.7). Es el precio del diseño — y la razón de que los modelos de QEMU alineen a página
  sus regiones de E/S cuando pueden: en cuanto un registro comparte página con RAM, la página entera pasa
  a despacharse por E/S. Aquí **no se puede**, porque el registro y la ventana caen en la misma página de
  4 KiB por mapa del SoC.
* **Límite conocido (2)**: el «coalescing» de MMIO es de KVM; con TCG no existe (§2.3). No es una salida.
* **`ram_device` tampoco sirve**: `memory_region_init_ram_device_ptr` (`memory.c:1704-1721`) pone
  `mr->ram = true`, y en TCG la decisión es `memory_region_is_ram()` (`cputlb.c:1066`), que también es
  cierto ahí: el acceso seguiría yendo a memoria del anfitrión, sin intercepción. Sólo las rutas
  `address_space_*` lo tratan como E/S (`include/system/memory.h:3095-3110`). **VERIFICADO EN CÓDIGO.**
* **Defecto real (y mudo sólo en apariencia)**: el retorno de `subpage_register` sin comprobar
  (`physmem.c:1104` vs `:2668`). Es un agujero de diagnóstico de QEMU, no la causa de nada nuestro.
* **Defecto documental, nuestro**: el §5 del tema 56 dice que «la alineación sí se respeta si la RAM va
  en el offset 0 y lo que se superpone es el registro IO». Se respeta en las dos variantes; lo que no se
  consigue en ninguna es el camino rápido. La frase llevaba a esperar de §5 un arreglo de tiempo que el
  modelo no puede dar.

---

## 6. Regla práctica para el parche 158 (y qué no esperar de él)

**La regla, en una línea:** *RAM base alineada a página en el offset 0, con **todos** los registros
superpuestos encima (prioridad ≥ 1) y **nada** del registro fuera de esa superposición; y aun así, si el
registro comparte página con la ventana, el acceso no será rápido.*

Lo que el 158 hace bien y hay que conservar:

1. **La RAM es la región base y está alineada a página** (`memory_region_init_ram(&s->ventana, …, 0x1000)`
   en el offset 0). Correcto y obligatorio si algún día la RAM cubre páginas enteras: con RAM desalineada
   de página entera, `cputlb.c:1080` aborta (§4; caso 8 del test).
2. **El IO va superpuesto, nunca al revés.** Una subregión RAM dentro de una IO es legal pero deja al
   contenedor siendo IO terminal, y el que manda en la página es el contenedor: siempre subpágina.
3. **Superponer los dos extremos, no sólo `[0x000,0x730)`.** Los registros del modelo que viven por encima
   de la ventana son `0xC00/0xC04` (filtro de direcciones, con estado real: `0x80000001`/`0xD0000000`,
   `arm_l2x0.c:200-201`) y `0xF40/0xF60/0xF80`. El 158 los cubre con el alias `l2x0.altos`
   `[0x800,0x1000)`. El **diff literal de §5 no**, y entonces `0xC00/0xC04` se leen como RAM (0) y la
   línea `Address Filter:` del `l2x0_info()` cambia: sería una diferencia de la tabla del criterio 3 (y
   una pérdida de fidelidad). Caso 7 del test, que falla a propósito con el diff literal y pasa con el
   158.
4. **`mr->align` no hace falta**: `qemu_ram_alloc` redondea el bloque a página de todas formas
   (`physmem.c:2248-2251`), así que una RAM de 0xD0 ya ocupa 0x1000 de anfitrión. No es el problema.
5. **Que el `sysbus_init_mmio` sea el de la región base** (`&s->ventana`), no el del registro: si se
   registra en el bus el MR de 0xD0 (o el IO suelto) el invitado deja de ver la página del PL310. Es el
   candidato nº 1 del §7.

Lo que **no** hay que esperar: que baje `entry_resume`. Para bajar de verdad el coste haría falta que el
invitado no escribiera 254 k veces (no se puede sin tocar la WBI) o que la página fuese RAM entera (se
come los registros). **Si el criterio de cierre de T56-1 exige ≤20 ms, este camino no lo va a dar.**

---

## 7. El arranque roto de las tres corridas: candidatos y cómo distinguirlos en una corrida

Descartado el modelo de memoria (§4), quedan dos familias, y se distinguen **sin arrancar del todo**:

1. **HIPÓTESIS A (la más probable): el intento no mapeó lo que creía.** Si el `sysbus_init_mmio` quedó
   apuntando al MR de la RAM (o a la RAM sola), la página del PL310 desaparece: el invitado lee
   `CACHE_ID` en `0xF8002000` y recibe 0 (o el regfile `io-f8` de debajo, que devuelve lo último escrito),
   con lo que el arranque se queda sin L2 y **no imprime nada** — exactamente el síntoma.
   *Cómo se ve en 10 segundos*: `info mtree -f` por el socket HMP del arnés (se arranca con `-monitor`,
   `completa.py:94`). Tiene que salir `l2x0_cc` en `0xF8002000-0xF800272F`, `l2x0.ventana` en
   `0xF8002730-0xF80027FF` y `l2x0_cc` otra vez en `0xF8002800-0xF8002FFF`; si sale una sola línea `ram`
   de `0x1000`, es A.
2. **HIPÓTESIS B: artefacto de la pila.** Las tres corridas fueron en `ag56` con 151+155+157 encima;
   `montar.sh` compilaba antes de refrescar `a6kcopy` (trampa que arregló el parche `146`) y la memoria
   del anfitrión iba justa. *Cómo se ve*: `qemu.log` de esas corridas (ya no existe: `ag56` se limpió) o
   repetir con la pila limpia de `orden.txt`.

Ninguna de las dos es «la subregión no alineada». **La prueba limpia es la corrida del 158**: si con 158
el invitado arranca y con la variante revirada no, lo que cambió no fue la alineación (el despacho es el
mismo, §3) sino el resto del parche.

---

## 8. Límites de este informe

1. **No se ha lanzado QEMU ni compilado** (regla de la sesión): todo lo de §2 y §4 es lectura de código y
   lo de §3 es el modelo portado en el test. Falta la corrida.
2. Los `qemu.log` de las tres corridas rotas **se perdieron** con el árbol `ag56`: no se puede comprobar
   si hubo o no línea de assert; §4 lo deduce del código y del hecho de que el arnés recoge stderr.
3. La cuantificación del coste por salida MMIO (≈1,2 µs) sigue siendo **INFERIDA** del ritmo medido en el
   tema 56, no cronometrada acceso a acceso.
4. El número de accesos a la ventana (254 385) es **MEDIDO** en el tema 56 §3 con la sonda 157.
5. Lo que diga la corrida del 158 manda sobre §3 y §6.

---

## 9. Test que fija la regla (sin QEMU)

`arnes/tests/test_emu_wbi_59_alineacion_ram.py` — 12 casos, `pytest`, sin QEMU ni firmware. Porta
`render_memory_region`, `can_merge`/`flatview_simplify`, `flatview_add_to_dispatch`, `register_subpage`,
`register_multipage`, `subpage_register` y la decisión de `tlb_set_page_full` (§2), y fija:

| caso | qué fija |
|---|---|
| 1 | la página del SoC es de 4 KiB y la ventana cae en el offset 0x730 de la misma página (lee `target/arm/cpu*.c`, se salta sin árbol) |
| 2 | hoy la región IO de 0x1000 es sección de página: 1 salida MMIO |
| 3 | la variante revirada **no dispara ningún assert**, se sirve byte a byte bien y cuesta 1 salida MMIO |
| 4 | **el 158 también es subpágina**: no puede quitar la salida MMIO |
| 5 | el 158 y la variante revirada dan **el mismo despacho** de la página |
| 6 | sólo la página entera de RAM da `ram_directa` — y entonces el registro desaparece |
| 7 | el diff literal de §5 pierde el filtro de direcciones `0xC00/0xC04` (el 158 no) |
| 8 | una RAM desalineada **de página entera** sí aborta: `cputlb.c:1080` |
| 9 | una RAM desalineada menor que página nunca llega a sección de página |
| 10 | el `assert` de `physmem.c:1091` existe y su condición es la documentada |
| 11 | `subpage_register` se traga el desbordamiento (`−1` ignorado): bytes sin dueño y sin aviso |
| 12 | el parche 158 tiene la forma de la regla (RAM 0x1000 en el offset 0, IO superpuesto en `0x000` y `0x800`, `sysbus` sobre la RAM) |

```
cd arnes && PATH=/home/nicolas/.venvs/a6000/bin:$PATH python -m pytest \
    tests/test_emu_wbi_59_alineacion_ram.py -q      # 12 passed
```

## 10. Pendientes que abre este informe (los anota el orquestador)

* **T56-1** sigue en pie pero **con la expectativa corregida**: el 158 es más fiel que el diff de §5
  (conserva `0xC00/0xC04`) y hay que aplicarlo, pero **no** se puede prometer `entry_resume ≤20 ms` por
  esta vía (§3, §5). Cierre honesto: o se acepta la diferencia de tiempo y se ataca la fase del LC por
  otro lado (temas 54/55), o se mide y se comprueba la predicción del evento de traza.
* **T56-3 (nuevo)**: si el criterio de cierre exige ≤20 ms, hace falta otra palanca; las candidatas
  (medir cuántas de las 254 k escrituras son realmente necesarias por parte del invitado, o modelar la
  ventana con una región de E/S que no pague el camino completo) no están probadas y **no** se sostienen
  con el mapa actual sin perder registros.
