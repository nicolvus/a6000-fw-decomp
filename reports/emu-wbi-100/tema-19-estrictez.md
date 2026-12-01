# Tema 19 — Estrictez y diagnóstico del emulador

**Estado: PARCIAL (mecanismo entregado y medido; el cierre de las permisividades es de otros temas o queda
bloqueado por recursos).** Reparto respetado: la lógica de los handlers de `upm` y la primera reproducción de
`add_off_factor` son del tema 5/8; aquí va el **mecanismo genérico** (traza del modelo en el anfitrión, lectura de
los anillos de RAM por el monitor sin tocar al invitado, detección de WDT/SUS_ERROR, trampa de MMIO sin decodificar
y veredicto de estrictez) más el **inventario de permisividades** con su línea de código y su efecto.

Entregables de este tema:

| Fichero | Qué es |
|---|---|
| `scripts/emu/maquina/119-estrictez.patch` | Traza `-M trazas=FILE`, trampa `-M estricto=no\|trampa\|aborto`, traza de WDT y de reset del SoC, y `tools/traza.py` (761 líneas, 21 hunks, aplica limpio sobre 28455f9 + `01-loader3-escalera-wbi.patch`) |
| `tests/test_emu_wbi_19_estrictez.py` | 10 pruebas: la condición fatal de la cámara también lo es aquí, la cámara sana no, el emulador de hoy no la escribe, lectura por monitor solo con `pmemsave`, y sin las propiedades nuevas el modelo no cambia |
| este informe | Inventario de permisividades medidas, qué cerrar y cómo, diffs de `completa.py`/`montar.sh` para el orquestador |

---

## 1. Qué se ha medido

### 1.1 La condición fatal, en bytes de la cámara (VERIFICADO EN BYTES)

`analysis/camera-dumps/20261130-420-instalacion/lectura/0001-211628/bt.bin` (anillo `boottime` de 0x20000 B,
cabecera `WCUN` en +0 y registros desde +0x20) y su `bt.txt` ya decodificado:

```
214: 2:   92 M  EV OFF IM_RES_CMP -> ACT_ALL
229: 3:   92 M  EV OFF add_off_factor: 0x13
234: 3:   92 M  EV OFF go inact_app(active) by check: 0x1
330: 3:   92 M  EV OFF add_off_factor: 0x1d
332: 3:   92 M  EV OFF setting SUS_ERROR
```

`vigila.out` de la misma captura: `21:16:08 ARRANQUE detectado`, `21:16:54 APAGADA (sin respuesta por SWD)` y así
hasta 21:21:21 — la cámara que se apaga (CAM-418). Contraste sano, `analysis/camera-dumps/20261128-reanudacion-normal/`
(`bt-*.bin`, 0x20000 B cada uno): `boottime.txt:481` `add_off_factor: 0x7` y `:483` `go inact_app(active) by off:
0x7`, **sin** `setting SUS_ERROR`.

### 1.2 El emulador de hoy no escribe esa traza (MEDIDO)

`~/.cache/a6000-emu/completo/arnes/bt420/bt.bin` (volcado del emulador con el paquete 4.20, 131072 B):
cabecera `WCUN` + 38 bytes no nulos = **un solo registro**, `2:   29 E  EV PIN_NOTIFY`. Ninguna herramienta del
arnés lo reportaba: `completa.py:Sesion.klog()` lee solo el anillo `klog` (`0x834E0000`) y `dmesg()` solo líneas
`<n>[ t]`, así que el anillo `boottime` (`0x834C0000`, `cmdline boottime=0x20000@0x834C0000`) nunca se miraba.

### 1.3 El mecanismo, en marcha (MEDIDO)

Sesión propia en `$HOME/.cache/a6000-emu/ag19` (NAND `arnes/bt420/e.nand`, 4.20 ya sellado, reanudación):

```
qemu-system-arm -M sony-a6000,…,trazas=$T/maquina.trazas,estricto=trampa   # 120 s de reloj de pared
$T/maquina.trazas:
  t=0  ev=inicio estricto=trampa
  t=0  ev=reset tipo=power
  t=15 ev=reset_soc peticion=0x11
  t=15 ev=reset tipo=soc
  42 977 × ev=mmio_sin_mapear  (42 940 de ellas rd pa=0xf2a01004 pc=0x43b4a690)
qemu.log:
  sony-a6000: LD3: Load Image WBI1 MODE#11 (RMEM lost): 1007 sections, 0xa5e3000 bytes, resume vector 0x800523bc
```

Con una segunda sesión más larga (t=40 s de reloj virtual) el contador llegó a **3 564 392** accesos: el invitado
sondea `0xF2A01004` en bucle desde el userland (`pc 0x43b4a690`). Eso obligó a limitar la traza (primeros 8
accesos por dirección+pc y después uno de cada 4096, con el total). Una tercera sesión fue **matada por el sistema
(SIGKILL, 137)** a los ~1 s de reloj virtual con la máquina a 1670 MB disponibles y 16 GB de swap ocupados: no hay
presupuesto de memoria para más arranques hoy (regla del brief, ≥2500 MB). Lo que esa tercera sesión debía medir
—`estricto=aborto` en vivo— queda como HIPÓTESIS con su prueba exacta en §4.

### 1.4 El veredicto reproduce la cámara (MEDIDO, `tests/…` en verde)

`tools/traza.py veredicto` sobre los bytes reales:

| Fuente | Resultado |
|---|---|
| `20261130-420-instalacion/…/bt.bin` + `kl.bin` + `sus_error=1` | **FATAL** `sus_error_marca` y `sus_error_ram`; código 1; 176 eventos decodificados; cadena `0x13` → `by check: 0x1` → `0x1d` en orden |
| `20261128-reanudacion-normal/bt-5.bin` (4.11 sana) | sin condiciones fatales; código 0; 114 eventos |
| `arnes/bt420/bt.bin` (emulador) | sin condiciones fatales; código 0; **ningún** `add_off_factor` |

`python3 -m pytest tests/test_emu_wbi_19_estrictez.py -q` → `10 passed in 0.20s`.

### 1.5 El parche aplica limpio (MEDIDO)

Reconstruido `a/` = ficheros de `references/external/a6k-emulator` (28455f9, 141570 B de `sony_a6000.c`) **más los
21 hunks de `01-loader3-escalera-wbi.patch`** que tocan esos tres `.c`; después
`patch -p1 --dry-run -N -s < scripts/emu/maquina/119-estrictez.patch` → `DRY-RUN OK`, `patch -p1` → `APLICADO OK`, y
`cmp` de los 5 ficheros contra el árbol donde se compiló → **idénticos**. Compilado con `ninja -j2 qemu-system-arm`
sin avisos nuevos.

---

## 2. Inventario de permisividades (lo que el emulador tolera y la cámara no)

Etiquetas: **MEDIDO** = ejecutado aquí o leído en una captura, con ruta y línea; **INFERENCIA** = se deduce del
código, se dice de dónde; **HIPÓTESIS** = a probar, se dice cómo.

| # | Permisividad | Dónde | Efecto | Etiqueta |
|---|---|---|---|---|
| P1 | **Acceso MMIO a dirección no decodificada = lectura 0, escritura ignorada.** `unassigned_mem_read()` devuelve 0 sin abortar; el `DEBUG_UNASSIGNED` está compilado fuera, así que ni se registra | `qemu/system/memory.c:1334-1352` (QEMU 8.2 de 28455f9) | Un sondeo del invitado a un bloque que no modelamos se queda en ceros para siempre. Medido: 3,5 M lecturas de `0xF2A01004` en 40 s desde `pc 0x43b4a690` (userland). La cámara, con el mismo firmware, no se queda ahí: **su SoC sí decodifica `0xF2A01000`** o el aborto es tolerado. Es la permisividad más grave para "fallar igual" | MEDIDO (sesión §1.3) / INFERENCIA (semántica del SoC) |
| P2 | **Latch genérico**: cualquier offset no modelado de un bloque lee lo último escrito (o 0) y lo anota solo con `-d unimp` | `qemu/hw/misc/cxd90014_regfile.c:82,100`; ídem `cxd90014_ddrc.c:84,111`, `cxd90014_idt.c:197,231`, `cxd90014_opd.c:166,205`, `cxd90014_p2s.c:116,139`, `cxd90014_pre.c:66,75`, `cxd90014_ppu.c:66,75`, `cxd90014_zma.c:93,102`, `cxd90014_cec.c:214,230` | Ningún driver falla por un registro no modelado: valor inventado con apariencia de hardware | MEDIDO (código) |
| P3 | **Bit de modo del WDT forzado**: `MISC_DBGMODE` se lee como `regs|1` | `qemu/hw/misc/cxd90014_sysctl.c:44-48` | Fija que `wdt_init` arme el watchdog (cuerpo de producción); va en dirección **más estricta**, no permisiva, pero es un valor inventado: si el pin real fuera 0 no habría watchdog | INFERENCIA (comentario del modelo) ; contraste: `wdt.mode=1` en el cmdline cargado |
| P4 | **El modelo es más rápido que la cámara**: un bloque que en la cámara tarda más que el WDT aquí termina antes | `qemu/hw/misc/cxd90014_ldec.c:206-214` (comentario: 0,5 s por página, "long enough for the SoC watchdog (500 ms) to reset") | Timeouts que en la cámara saltarían aquí no saltan; el WDT modelado (`cxd4115_timer.c:122-131`) nunca dispara por esta causa | MEDIDO (código + comentario de una medida previa) |
| P5 | **Descartes silenciosos del LDEC**: escrituras al `win` con `!running` o con el búfer lleno se tiran sin log | `qemu/hw/misc/cxd90014_ldec.c:203-205` (`LDEC_MAX_IN` = 8 MiB, `:40`) | Se pierde entrada de decodificación y el invitado no se entera (ni log ni traza) | MEDIDO (código) |
| P6 | **Chequeos de enlace que solo avisan**: `a6k-lens` con checksum NG, cabecera mala o longitud mala hace `LOG_GUEST_ERROR` y sigue; `a6k-nfc` igual con palabras de modo SIO2 no implementadas | `qemu/hw/misc/cxd90014_lens.c:300-325`, `qemu/hw/misc/a6k_nfc.c:207-247` | Un enlace roto se comporta como bueno: el invitado no reintenta como en la cámara | INFERENCIA |
| P7 | **El sub-micro no reacciona**: reproduce tramas reales de `data/submicro_frames.bin` y devuelve memoria del micro copiada; fuera de las 4 zonas, ceros + `LOG_UNIMP` | `qemu/hw/arm/sony_a6000.c:669-681` (memoria del micro), `patch 01` §§ sub-micro | Ninguna condición de hardware (batería, térmico, tensión) puede nacer del modelo: si la cámara se apaga por eso, el emulador no se enterará. Es exactamente el hueco de los temas 1/2/3/16, y el 4.20 falla en cámara con batería real (`injerta_bateria` no lo arregla) | MEDIDO (código) + MEDIDO (CAM-418) |
| P8 | **Retardo inventado del apagado**: 100 ms entre `p0.10` bajo y el corte del micro | `qemu/hw/arm/sony_a6000.c:1841` (`A6K_POFF_DELAY_MS 100 /* hypothesis */`) | Cambia cuándo se ejecuta el apagado; no debería cambiar el resultado, pero no está medido | HIPÓTESIS |
| P9 | **Loader3 sustituto**: el bootloader real no está en el paquete; sus decisiones (RMEM#, WBI1, `Kernel Jump[MODE#]`, LED) son un modelo | `provision/loader.sh`, `provision/a6kcopy.c` (patch 01) | Si el sustituto acepta una WBI que el real rechazaría, el arnés es más permisivo justo en el punto del caso guía | INFERENCIA (tema 7) |
| P10 | **El arnés no lee el boottime ni clasifica nada**: `klog()` solo `0x834E0000`, `dmesg()` solo `<n>[ t]`, `escalera()` solo busca `SSBI Create Completed!` y `arrancar` no mira ninguna condición fatal | `scripts/emu/completa.py:132-152` (`klog`, `dmesg`), `:444-472` (`escalera`), `:730-742` (`arrancar`) | Es el hueco que explica "el emulador no reproduce el fallo y ni siquiera escribe el boottime": no había con qué verlo. Lo cubre `tools/traza.py` (§3) | MEDIDO (código + volcado §1.2) |
| P11 | **`escalera` fuerza `rtc-lost=on`** y el perfil por omisión no: dos configuraciones distintas de la misma máquina | `scripts/emu/completa.py:452-455` | Documentado y justificado (la WBI de la cámara se sella con `0x800210E4 = 1`), pero es una desviación que hay que declarar en cada comparación | MEDIDO (código) |
| P12 | **`ignore_memory_transaction_failures = false`** (correcto) | `qemu/hw/arm/sony_a6000.c:3876` | Los fallos de transacción **sí** llegan al invitado: sirve de base para `estricto=aborto` | MEDIDO (código) |

### Qué hay que cerrar y con qué criterio

1. **P1 — prioritario.** O se modela el bloque de `0xF2A01000` (identificarlo: el patrón `0xF2A3xxxx`/`0xF280xxxx`
   de los otros accesos de la sesión apunta a un bloque del ISP/imager ya conocido por el repo) o el invitado debe
   recibir el aborto (`estricto=aborto`). **Criterio de cierre:** una reanudación del 4.20 con `estricto=trampa` sin
   ni un `ev=mmio_sin_mapear`, **o** con `estricto=aborto` que llegue a la misma pantalla que hoy (prueba: §4).
2. **P10 — prioritario.** Integrar el diagnóstico en `completa.py` (diff en §5): `Sesion.boottime()` y pasar
   `trazas=`/`estricto=` desde `arrancar`/`escalera`. **Criterio:** `arrancar` devuelve el veredicto y el klog +
   boottime de la sesión en `sesion.json`.
3. **P9 — tema 7.** LED de error y `Kernel Jump` idénticos al Loader3 real.
4. **P5 — barato.** Traza `ev=ldec_descarte` cuando se tira una escritura. **Criterio:** 0 descartes en una
   reanudación completa, o cada descarte con su motivo.
5. **P7 — temas 1/2/3/16.** El micro y la batería tienen que poder **provocar** un `add_off_factor`, no solo
   contestar. **Criterio:** reproducir en el emulador un factor de apagado por hardware medido en cámara.
6. **P4 — no cerrar sin caso.** Solo cuando haya un timeout medido en cámara; entonces modelar el coste del bloque.

---

## 3. El mecanismo entregado

### 3.1 Traza del modelo, opcional y transparente al invitado (`-M sony-a6000,trazas=FILE`)

Sin la propiedad **no se abre nada y todas las llamadas son nop** (`if (!a6k_traza_f) return;`): el invitado ve
exactamente lo mismo que antes, y la garantía está en un test. Con ella, cada modelo escribe
`t=<ms de reloj virtual> ev=<evento> <detalles>` con `fflush` (se puede seguir con `tail` en vivo). Eventos:

| `ev=` | Quién lo escribe | Por qué importa |
|---|---|---|
| `inicio` | `a6k_estrictez_init` | deja el modo de estrictez en el fichero |
| `off_datos` | `a6k_submicro_off_latch` (patch 01) | el micro latchó datos de apagado: **factor, next, warm, wake**, lo mismo que la cámara solo deja ver por `add_off_factor` |
| `decision_off` | `a6k_poff_req` | qué decide el micro con `p0.10` bajo y el `sus_error` que lee |
| `poff` / `pon` / `ciclo` | `a6k_power_off` / `a6k_power_on` / `a6k_poff_cycle` | apagado, encendido y ciclo con su motivo |
| `reset` | `a6k_boot_reset` | tipo de arranque: `power`, `hot`, `retain` (RMEM#27), `soc` |
| `hot` | `a6k_hot_resume_ok` | reanudación aceptada/rechazada con el vector y el `sus_error` |
| `reset_soc` | `cxd90014_sysctl.c` (0x44 = 0x11) | el invitado pide el reset real del SoC (`cxd90014_reset(1)`) |
| `wdt` | `cxd4115_timer.c` | el watchdog del SoC expira y resetea (condición fatal de la cámara) |
| `mmio_sin_mapear` | trampa (§3.2) | acceso a periférico no decodificado: dirección, `pc`, `n`, `total` |

### 3.2 Trampa de MMIO (`-M sony-a6000,estricto=no|trampa|aborto`)

Una `MemoryRegion` de 256 MiB en `0xF0000000..0xFFFFFFFF` con **prioridad −1** (cualquier dispositivo mapeado gana)
que solo se crea si se pide:

* `estricto=no` (por omisión): no se crea. Comportamiento actual de QEMU, byte a byte.
* `estricto=trampa`: anota y devuelve 0 (mismo resultado para el invitado, pero **visible**).
* `estricto=aborto`: devuelve `MEMTX_DECODE_ERROR`, que con `ignore_memory_transaction_failures = false`
  (`sony_a6000.c:3876`) llega al invitado como el **data abort externo** que daría el CXD90014.

### 3.3 `tools/traza.py` — lectura sin tocar al invitado

Lee por el monitor HMP **solo con `pmemsave`** (un test lo comprueba: no se emite ninguna otra orden):

| Zona | Dirección | Tamaño | De dónde sale |
|---|---|---|---|
| `boottime` | `0x834C0000` | `0x20000` | `cmdline boottime=0x20000@0x834C0000` (sony_a6000.c:118) |
| `klog` | `0x834E0000` | `0x20000` | `klog.addr=` / `klog.size=` |
| `alog` | `0x8345FFC0` | `0x60040` | `alog.addr=` / `alog.size=` |
| `pm.sus_error` | `0x80021060` | 4 | `pm.sus_error=`, página de hand-off +0x60 |

y lo cruza con la traza del modelo y con el `qemu.log`. Órdenes: `leer` (línea de tiempo), `veredicto`
(fatales + divergencias; código 0/1/2) y `sondas` (línea `-plugin` del TCG para `osal_snd_msg` con `r0=0x920021`:

```
tools/traza.py sondas --simbolos kallsyms.txt --qid 0x920021
-plugin liba6ktrace.so,pc=0x4021a000,r0=0x920021,str=0 -d plugin
```

regla del repo ya medida: el plugin **necesita `-d plugin`** para volcar (`docs/PENDIENTES.md`, ARNES-CLIP);
`osal_snd_msg` en `0x920021` es la cola de `upm.ko` (`k_upm_off_factor_handler_res`, `0xf638-0xf6fc`), así que
`sondas` es el gancho que falta para ver en el emulador los mensajes que en la cámara solo salen por traza).

Reglas fatales (cada una con su evidencia en el código): `setting SUS_ERROR` (CAM-418), `pm.sus_error != 0`,
`BUG wdt.c:<n>` (4.13, `knowledge/CURRENT.md`), oops/panic del kernel, `cxd4115-wdt: watchdog expired`,
`cxd90014-sysctl: reset request 0x11`.

Divergencias (solo cuando se leyó el canal del modelo, para no inventar): el invitado escribe `add_off_factor` y el
modelo no latcha datos del micro; el modelo apaga y el invitado no escribe `EV OFF`; decisión de apagado sin orden;
N accesos MMIO sin decodificar; y "sin evidencia" cuando no hay ni anillos ni traza (código 2).

---

## 4. Abierto, con criterio de cierre

| Id propuesto | Qué | Cómo se cierra |
|---|---|---|
| `EMU-19-A` | `estricto=aborto` **no medido en vivo** (la sesión murió por SIGKILL con 1670 MB) | `free -m ≥ 2500`; `-M sony-a6000,…,trazas=T,estricto=aborto` y `tools/traza.py veredicto --socket …`; criterio: o llega a la misma pantalla (el aborto es tolerado, como hoy) o el kernel registra el `data abort` en el klog — en los dos casos queda decidido qué hace la cámara |
| `EMU-19-B` | Identificar el bloque de `0xF2A01000` (y `0xF2A30xxx`, `0xF280xxxx`) que el emulador no decodifica | REA/Ghidra sobre los `pc` medidos (`0x43b4a690` userland, `0x401d96dc`, `0x40053568` kernel) y el mapa de periféricos del repo; criterio: bloque modelado o `estricto=trampa` sin accesos |
| `EMU-19-C` | `add_off_factor` sigue sin escribirse en el emulador (tema 5/8) | con `tools/traza.py veredicto` como criterio objetivo: la reanudación del 4.20 debe dar `FATAL sus_error_marca` y la 4.11 genuina no |
| `EMU-19-D` | `chmod +x tools/traza.py` en `montar.sh` | parche de `montar.sh` (§5) |

---

## 5. Diffs para el orquestador (fuera de mi mano)

### 5.1 `scripts/emu/montar.sh` — permiso del ejecutable

```diff
-chmod +x "$E/provision/build-a6kcopy.sh" "$E/escalera.sh" "$E/vuelca_wbi.sh"   # patch no conserva el modo
+chmod +x "$E/provision/build-a6kcopy.sh" "$E/escalera.sh" "$E/vuelca_wbi.sh" \
+         "$E/tools/traza.py"   # patch no conserva el modo
```

### 5.2 `scripts/emu/completa.py` — que el arnés vea el boottime y clasifique

Por qué: P10 del inventario. `Sesion` gana `boottime()` (el mismo `pmemsave` que `klog()`, pero en `0x834C0000`),
la sesión deja su traza y `arrancar` guarda el veredicto en la carpeta.

```diff
 class Sesion:
     def __init__(self, nand: Path, carpeta: Path, extra: tuple[str, ...] = (), sd: Path | None = None,
-                 sensor: Path | None = None) -> None:
+                 sensor: Path | None = None, mirar: str = "") -> None:
         self.dir = carpeta
+        self.mirar = mirar          # "", "trampa" o "aborto": ver -M sony-a6000,estricto=
+        self.trazas = carpeta / "maquina.trazas"
@@
     def klog(self) -> list[str]:
         """Anillo klog de Sony (klog.addr=0x834E0000, 128 KiB): líneas `[ t] texto`."""
         return [m.decode("latin1") for m in re.findall(rb"\[ *\d+\.\d+\] [^\x00\n]*", self.memoria(0x834E0000, 0x20000))]
+
+    def boottime(self) -> list[str]:
+        """Anillo boottime de Sony (`boottime=0x20000@0x834C0000`): `L: …` del bootloader y `n: t …` del kernel.
+        Es donde la cámara escribe `EV OFF add_off_factor:` (reports/emu-wbi-100/tema-19-estrictez.md §1)."""
+        return [m.decode("latin1") for m in re.findall(rb"[\x20-\x7e\t]{4,}", self.memoria(0x834C0000, 0x20000))]
+
+    def estrictez(self) -> dict:
+        """Veredicto de estrictez (tools/traza.py): fatales, divergencias y código 0 (nada) / 1 (fatal) / 2 (sin datos)."""
+        r = subprocess.run([sys.executable, str(E / "tools/traza.py"), "veredicto", "--json",
+                            "--socket", str(self.sock), "--qemu-log", str(self.dir / "qemu.log"),
+                            "--maquina", str(self.trazas)], capture_output=True, text=True, check=False)
+        return json.loads(r.stdout or "{}") | {"codigo": r.returncode}
```

**Nota imprescindible al integrarlo.** `run.sh` ya pasa
`-M sony-a6000,submicro=on,submicro-frames=…,nand=…,loader=…,preload=…` y QEMU **no fusiona** dos `-M`: la última
sustituye a la primera. Las propiedades nuevas hay que añadirlas **a esa misma cadena**, así que lo limpio es que
`Sesion` monte la cadena completa (la de `run.sh`) con `trazas=<carpeta>/maquina.trazas` y
`estricto=<mirar>` al final. El arranque medido de §1.3 se lanzó así, a mano, con la cadena completa; un `-M` extra
por `"$@"` habría borrado `nand=`, `loader=` y `preload=`.

---

## 6. Riesgos

- **`estricto=aborto` puede romper arranques** que hoy pasan: es el objetivo (que falle lo que la cámara falla),
  pero hay que medirlo antes de ponerlo por omisión. Por eso el valor por omisión es `no` y no se crea ni la
  `MemoryRegion`.
- **La traza crece**: sin el tope por dirección+pc, el sondeo en bucle escribió 3,5 M líneas en 40 s de reloj
  virtual (2,4 GB de fichero en el peor caso medido por extrapolación). Con el tope son ~10 líneas por dirección.
- **`pmemsave` bloquea la BQL** mientras copia: los anillos son 128 KiB + 384 KiB, milisegundos; no leer en bucle
  apretado.
- **El WDT de 500 ms** es del cmdline del modelo; si algún día se modela un bloque más lento, el watchdog saltará y
  matará la sesión: el `ev=wdt` de la traza lo dirá sin ambigüedad.
- **Falta el `estricto=aborto` en vivo** (EMU-19-A): lo único que la entrega no demuestra hoy es que el aborto llegue
  al invitado en un arranque real; el camino está en el código (`MEMTX_DECODE_ERROR` +
  `ignore_memory_transaction_failures = false`) y en un test de fuente.
