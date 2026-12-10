# E1 con la build 4.35 — corte de batería **durante la instalación**: ¿bucle o sella sola?

09-12-2026. Rama `cfw/422-integrado`. Máquina completa (`work/auditoria-427-codex/scripts/emu/completa.py`
sobre `~/.cache/a6000-emu/maq-pruebas`), paquete
`build/cfw435/final/package-4.35/firmware_packed.dat` (sha256 `1aafcfbf…1709`, comprobado en la corrida).
**Sin cámara física**: no se ha instalado, flasheado ni tocado nada; ni el modelo del emulador ni Focus
Bracket.

Cierra la mitad que faltaba de §6.3 de
[`focus-bracket-serie-435-cueva-20261209.md`](focus-bracket-serie-435-cueva-20261209.md) y el punto 3 del
§9 (la receta `corte_bateria.py … 20 3`). Origen: E1 de
[`auditoria-434-fallos-final-20261212.md`](auditoria-434-fallos-final-20261212.md) §3, fila
`EMU-434-E1-ESCALERA`. Caso de la 4.34 en [`emu434-e1-escalera-repite-20261208.md`](emu434-e1-escalera-repite-20261208.md).

Etiquetas: **MEDIDO** (QEMU, con su ruta), **VERIFICADO** (bytes citados), **NO_VERIFICADO**.

---

## 0. Resultado (≤10 líneas)

1. **La 4.35 tampoco sella sola si se saca la batería tras el `Done`.** Cortes a **20 s** y a **45 s** del
   `Done`: la NAND queda en **`prof`** las dos veces y los **seis** encendidos en frío siguientes
   (3 + 3, apagando con el interruptor entre medias) **arrancan aparcados** (`prof` + `RMEM#0`,
   `CPUs parked`), **no sellan** (`sellada: false`) y **el interruptor no apaga** (`apaga: false`).
   §3
2. **No es un peldaño concreto: es la familia `prof`.** A 20 s el sector 0 dice
   `prof`/`0x800523a4` (paso 0, 1372 secciones); a 45 s, `prof`/`0x800523ac` (paso 1, 1372 secciones).
   Los dos acaban en el mismo bucle: la cabecera solo avanza al final de cada peldaño y el siguiente
   necesita la RAM retenida, que un corte no deja. §2–§3
3. **A 20 s del `Done` la cabecera `prof` ya está escrita**: cae 0,5 s **antes** del primer rebote de la
   cámara a la escalera (`power-on after OFF_BY_BIS` en +20,5 s) y la NAND ya la trae, así que la
   ventana «sana» después del `Done` es, como mucho, más corta que 20 s. §2.2
4. **La receta `invl` lo sella en las dos NAND**: 262 144 B, md5 `d8ab2402…`, escritos **por el invitado**
   → escalera completa (`prof` → `prof` → `WBI0`) y **`SSBI Create Completed!` en 111,3 s (20 s) y
   111,6 s (45 s)**, con el interruptor ya apagando (`apaga: true`) y el sector 0 final en
   **`WBI1`/`0x800523bc`**. §4

Conclusión de la tarea: **(a)** tras el corte queda `prof` (paso 0 a 20 s, paso 1 a 45 s); **(b)** los
fríos siguientes **no** hacen la escalera: arrancan aparcados en `prof` con `RMEM#0`; **(c)** queda en
bucle y la receta `recupera_escalera_emu.py` **sí lo sella**, en ~111 s.

---

## 1. Cómo se midió sin pagar dos instalaciones

La receta del §9.3 (`corte_bateria.py … 20 3`) gasta una instalación de ~23 min por punto de corte.
`scripts/emu_pruebas/corte_escalera.py` (**nuevo**) hace lo mismo con **una sola**: instala por USB una
vez y, en cada instante pedido, **para los vCPU** (`stop`), copia la NAND y sigue (`cont`). La copia con
la máquina parada es el estado que deja la batería fuera —la DDR se pierde igual en el frío siguiente— y
la pausa de la copia **se descuenta del reloj**, así que «45 s» son 45 s de cámara en marcha. En btrfs la
copia es un reflink (`pausa_copia_s: 0.0`, COW: la de después no toca la de antes).

Corrida: **MEDIDO**, instalación `instalado: true` en **1361,3 s** (22 min 41 s) y `Done` a los 1421,3 s
del proceso (`build/emu435/corte435d/usb-1.log` acaba en `100%` / `Done`).

## 2. (a) El peldaño de `nflasha5` tras el corte

`lee_estado_nand.py` sobre una **copia** de la NAND cortada (el invitado monta `nand.ko` y vuelca
`nflasha5`, D-25):

| Corte desde el `Done` | Firma | Vector `+0x0C` | Peldaño | Secciones | `o_data` | Fichero |
|---|---|---|---|---|---|---|
| **20 s** | `prof` | `0x800523a4` | paso 0 | 1372 | `0x9ba5000` | `build/emu435/corte435d/corte20-estado.log` |
| **45 s** | `prof` | `0x800523ac` | paso 1 (perfil hecho) | 1372 | `0x9ba5000` | `build/emu435/corte435d/corte45-estado.log` |

Sector 0 (32 B): `70 72 6f 66 5c 05 00 00 09 00 00 00 a4 23 05 80 …` a 20 s y `… ac 23 05 80 …` a 45 s
(`build/emu435/corte435d/corte.json` → `cortes[].sector0_al_cortar`). Los 60 MB de `nflasha5` volcados
están en `corte20-nflasha5.bin` y `corte45-nflasha5.bin`.

### 2.1 Cronología de la escalera desde el `Done`

`build/emu435/corte435d/cronologia.json` (cada marca del log de QEMU con su instante desde el `Done`):

| t desde el `Done` | Marca de Loader3 / del modelo |
|---|---|
| −9,5 s | `power-on (DDR and IRAM cleared)` → `stage 1` → `stage 2 — kernel 3478912 B, initrd 4079616 B` → `package wbi_memclr, hand-off page as found` |
| **+20,5 s** | `power-on after OFF_BY_BIS (DDR kept, RMEM#27)` |
| +21,5 s | `stage 1 (loader)` |
| +26,5 s | `LD3: Load Image prof MODE#12 (RMEM kept): 1372 sections, 0x9ba5000 bytes, resume vector 0x800523a4` |
| +37,5 s | `power-on after OFF_BY_BIS (DDR kept, RMEM#27)` |
| +42,5 s | `LD3: Load Image prof MODE#12 (RMEM kept): 1372 sections, resume vector 0x800523ac` |

### 2.2 Lo que dice esa tabla

* El corte de **20 s** cae **0,5 s antes** del primer rebote a la escalera, o sea con el invitado todavía
  en el `wbi_memclr` del actualizador; **la cabecera `prof`/`0x800523a4` ya estaba escrita** (es la que
  lee el `LD3` de +26,5 s). El de **45 s** cae 2,5 s después de que arranque el paso 1.
* La secuencia de peldaños es la misma que la de la 4.35 **sellada** por USB
  (`build/emu435/usb2/qemu.log`: `prof`/`0x800523a4` → `prof`/`0x800523ac` → `WBI0`/`0x800523b4` →
  `SSBI Create Completed!`) y la de la 4.34 (`0x800523a4`, 1370 secciones). **La 4.35 no cambia nada de
  esto**: lo que cambia el desenlace es *cuándo* se corta, no la build.

## 3. (b) Los encendidos en frío siguientes, con el interruptor entre medias

Sobre la NAND cortada que va dejando el arranque anterior (lo que hace la cámara), `--arranques 3` por
corte. **MEDIDO** (`build/emu435/corte435d/corte.json` → `cortes[].arranques`,
`corteNN-vmK/qemu.log`):

| Corte | Frío | `sellada` | Aparcado | `apaga` (ON/OFF) | Pantalla | Peldaño del `LD3` |
|---|---|---|---|---|---|---|
| 20 s | 1 | **false** | **true** | **false** | media 0,0 / max 0 | `prof` RAM perdida → `0x80026800` |
| 20 s | 2 | false | true | false | 0,0 / 0 | ídem |
| 20 s | 3 | false | true | false | 0,0 / 0 | ídem |
| 45 s | 1 | false | true | false | 0,0 / 0 | ídem |
| 45 s | 2 | false | true | false | 0,0 / 0 | ídem |
| 45 s | 3 | false | true | false | 0,0 / 0 | ídem |

Las dos líneas que lo dicen, iguales en los seis (`corte20-vm1/qemu.log`, `corte45-vm3/qemu.log`):

```
qemu-a6000-audit: warning: sony-a6000: LD3: prof image with RMEM#0: the camera hangs resuming drivers; CPUs parked
sony-a6000: LD3: Load Image prof MODE#12 (RMEM lost): 1372 sections, 0x9ba5000 bytes, resume vector 0x80026800
```

* **No hacen la escalera**: ninguno imprime `SSBI Create Completed!` ni avanza la cabecera —el sector 0
  medido **después** de los tres fríos es el mismo (`prof`/`0x800523a4` y `prof`/`0x800523ac`, 1372
  secciones; `corteNN-estado-final.log`). Sin RAM retenida el peldaño no se puede reanudar y `prof`
  vuelve a pedir modo 12 en cada encendido.
* **La pantalla no pinta nada** (media 0,0 en las seis): el modelo aparca las CPUs antes de pintar
  (D-40). El «arranca aparcado en `prof`» de la pregunta es exactamente esto.
* **La tecla ON/OFF no apaga** (`apaga: false`, `tras_apagar: []`): hay que sacar la batería, el síntoma
  que contó el usuario con la 4.34.

## 4. (c) La receta `invl` sobre las NAND en bucle

`recupera_escalera_emu.py` —escribe los 0x40000 B del miembro `0700_part_image/dev/nflasha5` en el
sector 0 **por el invitado** (`nand.ko` + `a6kcopy`) y enciende en frío— sobre una copia de cada NAND
cortada:

| NAND de partida | `invl` | Escalera del encendido en frío | `sellada` | Tiempo hasta sellar | `apaga` | Sector 0 final |
|---|---|---|---|---|---|---|
| corte a 20 s | 262 144 B, md5 `d8ab240226a9cf86205d306f77d0e72c` | `stage 2` (frío, **sin** `Load Image`) → `prof`/`0x800523a4` → `prof`/`0x800523ac` → `WBI0`/`0x800523b4` | **true** | **111,3 s** | **true** | **`WBI1`/`0x800523bc`** |
| corte a 45 s | ídem | ídem | **true** | **111,6 s** | **true** | **`WBI1`/`0x800523bc`** |

Evidencia: `build/emu435/rec20/recuperacion.json` y `build/emu435/rec45/recuperacion.json`
(`segundos_hasta_sellar`), `…/recuperada-vm/qemu.log`, y el sector 0 final por el invitado en
`build/emu435/rec{20,45}/estado.json` → `firma: "WBI1"`, `vector: "0x800523bc"`.

El arranque con `invl` **no imprime `LD3: Load Image`** en el primer encendido (no hay imagen que
reanudar: `stage 2 — kernel 3478912 B, initrd 4079616 B from NAND`), que es la firma de que el `invl`
llegó a la NAND. 111,3/111,6 s frente a los 110,4 s de la 4.34: el mismo orden, con la build nueva.

## 5. Índice de la evidencia

| Qué | Dónde |
|---|---|
| Corrida completa (cortes + 6 fríos) | `build/emu435/corte435d/corte.json` |
| Cronología desde el `Done` | `build/emu435/corte435d/cronologia.json` |
| NAND de los cortes (intactas) | `build/emu435/corte435d/corte{20,45}-corte.nand` (539 MB cada una; las de después de los fríos, `corte{20,45}-tras-arranques.nand`) |
| Sector 0 al cortar / tras los fríos | `corte{20,45}-estado.log`, `corte{20,45}-final-estado.log`, `nflasha5.bin` |
| Fríos, uno por directorio | `build/emu435/corte435d/corte{20,45}-vm{1,2,3}/{qemu.log,pantalla.png}` |
| Recuperación | `build/emu435/rec{20,45}/{recuperacion.json,estado.json,recuperada.png,recuperada-vm/qemu.log}` |
| Log de las corridas | `build/emu435/corte435d.log`, `build/emu435/rec{20,45}.log`, `build/emu435/recupera_ambos2.log` |

## 6. Límites y lo que queda NO_VERIFICADO

* **Cuándo pasa a `prof` la cabecera**: la ventana más temprana medida es 20 s, y **ya** está en `prof`.
  NO_VERIFICADO si un corte a 0–15 s del `Done` (o **durante** la transferencia) deja `invl`, y por tanto
  si queda alguna ventana «sana». Medirlo cuesta otra instalación (los cortes se piden en la misma
  corrida): `corte_escalera.py … --cortes 0,5,10,20`.
* **El peldaño real de la cámara** al sacar la batería sigue sin leerse; es la lectura que cierra
  `EMU-434-E1-ESCALERA` (`scripts/cam/reinicia_escalera.py … --solo-leer`, no escribe).
* **El modelo aparca en `0x80026800`** y la cámara se cuelga reanudando drivers (§3, D-40): el modelo
  reproduce el **síntoma** (no sella, no apaga, pantalla muerta), no la ubicación exacta del cuelgue.
* **Copia con los vCPU parados ≠ tirón de batería con una escritura en vuelo**: en el modelo la NAND
  escribe con el comando del invitado, así que la copia parada captura lo mismo; una página a medio
  programar solo podría diferir en la cámara. NO_VERIFICADO en la cámara.
* `recupera_escalera_emu.py` **fallaba** con la carpeta de salida larga (`OSError: AF_UNIX path too long`
  en el socket del monitor, después de haber escrito `invl`: `build/emu435/corte435d/recupera45.log`).
  Ahora lo comprueba antes de arrancar; las corridas buenas son `build/emu435/rec{20,45}`.
* `tests/knowledge`: **76 pasan y 3 fallan** y los tres son **previos** —los mismos con
  `docs/{PENDIENTES,CORRECTIONS,OPEN-QUESTIONS}.md` restaurados de `HEAD`, comprobado en esta sesión—:
  el triaje manual de `analysis/s400_open_questions_triage/` va por detrás de `docs/OPEN-QUESTIONS.md` y
  `git show 4e41b6e…` del historial de ese triaje no está en este repo. Grafo estable en las dos pasadas
  (1461 entidades y 3744 relaciones).

## 7. Cómo se repite

```
export A6000_COMPLETO=~/.cache/a6000-emu/maq-pruebas
PY=$HOME/Documents/a6000/sony-a6000-electronic-shutter/.venv/bin/python   # pmca-console necesita axmlparserpy

# una instalación, dos cortes, tres fríos por corte (~35 min)
sh scripts/agent/pesado.sh -m 4G $PY scripts/emu_pruebas/corte_escalera.py \
    build/cfw435/final/package-4.35/firmware_packed.dat "$PWD/build/emu435/corte435d" \
    --cortes 20,45 --arranques 3

# el estado en bytes de cada corte
$PY scripts/emu_pruebas/lee_estado_nand.py build/emu435/corte435d/corte20-corte.nand \
    --nflasha5 build/emu435/corte435d/corte20-nflasha5.bin

# la receta, sobre una copia (carpeta CORTA: el socket del monitor es AF_UNIX)
$PY scripts/emu_pruebas/recupera_escalera_emu.py build/emu435/corte435d/corte45-corte.nand \
    build/cfw435/final/package-4.35/firmware_packed.dat --salida "$PWD/build/emu435/rec45/camara.nand"
```

Tabla de peldaños, sin QEMU: `python3 -m pytest tests/emu/test_escalera_peldano.py -q`.
