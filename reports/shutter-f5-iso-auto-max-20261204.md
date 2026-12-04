# F5 — el máximo del rango ISO AUTO **no está** en la AE: el bloque de la decisión, mapeado entero

**Área**: SA-4 · **Worktree**: `work/camara-integrado` · **Base**: `ab7d3816`.
**Sin cámara, sin flasheo, sin SWD, sin paquete construido.** Estático sobre los bytes de `av-cam.bin` 3.21
(`analysis/rea-independent/input/`, `b60c845c…`) con capstone, **emulación Unicorn de la función real**
(`scripts/gui/ae_pair_437b061c.py`) y **una sesión de emulador** (NAND sellada 4.25, `build/emu/SA4/f5iso`)
para leer la RAM del invitado con `Camara.memoria`. Quinta vuelta de F5; continúa
[shutter-f5-par-437b061c-20261204.md](shutter-f5-par-437b061c-20261204.md).

## 0. Resultado en una línea

Se ha mapeado **el juego completo de campos** que la decisión del par (`0x437b061c`) lee del estado de la AE
(`*(0x43eae26c)`): `{+0x38, +0x3a, +0x4c, +0x4e, +0x5a}` más los bytes de anulación `+0x1c8…+0x1ca`. **Ninguno
es el máximo del rango de ISO**: `+0x58` (directo) y `+0x5a` (complementado) son **el mismo mínimo**, y el
único hermano que el firmware escribe y nadie lee es `+0x5c`. El máximo del rango que configura el usuario
**no llega a la AE**: vive en el modelo de `libObj` (`pModel`), que es el único que puede topar el ISO *antes*
de pedírselo a la AE. **No se parchea** (y por tanto no hay `.dat`); F5 sigue cerrada como no entregable, con
la pregunta ahora cerrada en negativo y con el sitio donde sí está el dato acotado.

## 1. La cadena hasta el objeto, resuelta desde los bytes

| paso | bytes | resultado |
|---|---|---|
| base de la GOT de la función | `0x437b063e: ldr r4,[pc,#0x1b4]` (literal `0x86e898` en `0x437b07f4`) + `0x437b0648: add r4, pc` | `r4 = 0x4401eee4` |
| slot del estado de la AE | `0x437b0652: ldr r3,[pc,#0x1a4]` → literal `0x619c` en `0x437b07f8`; `grep` en la imagen: **una sola** ocurrencia del valor `0x43eae26c` (`0x44025080` = `0x4401eee4+0x619c`) | `GOT[0x619c] = 0x43eae26c` |
| el objeto | `0x437b0658: ldr.w sl,[r3]` | **`sl = *(0x43eae26c)`** |
| campos | `campos_leidos()` de `scripts/gui/shutter_limit_iso_max.py` (desensambla `0x437b061c…0x437b07f2` y recoge todo `[sl,#…]`) | `+0x1c8, +0x1c9, +0x1ca, +0x38, +0x3a, +0x4c, +0x4e, +0x5a` |

Ningún `[sl, #0x58]` ni `[sl, #0x5c]` ni `[sl, #0x5e]`: **la decisión no ve el rango de ISO del usuario, sólo
un suelo**.

## 2. `+0x58` y `+0x5a` son el **mínimo**, en dos formas

* **Directo (`+0x58`)**: el control de exposición lo compara con el ISO y emite el error
  `0x4383ff34: ldrh.w r3,[r8,#0x58]` · `cmp r7,r3` · `bhs` → `EC::CapISO Error : ISO %x  MinCap %x`
  (cadena en `0x43cb55dc`). Suelo de ISO.
* **Complementado (`+0x5a`)**: en la decisión, `0x437b0786: ldrh.w r3,[sl,#0x5a]` y luego
  `cmp r2,r3; it hs; movhs r2,r3` con `r2 = 0x1000 − Sv` (porque al final `out[2] = 0x1000 − r8` y `r8 = r2`
  recortado). Es decir `Sv ≥ 0x1000 − [0x5a]`: **otro suelo**.

Medido con Unicorn sobre los bytes reales (`shutter_limit_iso_max.py --sonda`; `a=0x1600`, `r1=0x1000`,
`b=0x1000`; `out[2] =` lado ISO, `0x100` = 1 EV):

| `[AE+0x5a]` | `out[0]` | `out[2]` | `out[3]` | lectura |
|---|---|---|---|---|
| `0x0000` | `0x1600` | `0x0600` | `0x0a00` | sin suelo |
| `0x0400…0x0700` | `0x1600` | `0x07ff` | `0x0801` | suelo por encima del ISO calculado ⇒ lo **sube** al máximo de la ventana |
| `0x0900` | `0x1600` | `0x0700` | `0x0900` | lo sube a ISO 12 800 |
| `0x0c00` | `0x1600` | `0x0600` | `0x0a00` | no muerde (está por debajo) |

`out[0]` no se mueve en ninguna fila: **`+0x5a` no es un tope de velocidad**, es el suelo del eje ISO.

### 2-bis. El suelo de velocidad de fábrica sí está, y es `+0x38`

`0x437b0754: ldrh.w r3,[sl,#0x38]` · `cmp r3,r7` · `it hs; movhs r7,r3` ⇒ `Tv = max(Tv, [+0x38])`. Medido:
con `[+0x38] = 0x1700` sale `out[0] = 0x1700` (en vez de `0x1600`) y `out[2]` sube `0x100` (1 EV de ISO). Es
el «Min.SS» **de fábrica** (el suelo que la cámara aplica en A sin que nadie lo configure). Lo que el mod
necesita es *desactivarlo cuando el ISO esté en el máximo del rango*, y eso pide el máximo — que no está.

## 3. De dónde salen esos campos: empaquetador y desempaquetador (bytes)

| función | traslados | sitios |
|---|---|---|
| `0x437b0810` (**desempaqueta** `blob → estado`; la llaman `0x437b48c0` y `0x438419ac`) | `blob+0xbe4 → +0x58`, `blob+0xc68 → +0x5a`, `blob+0xc6a → +0x5c` | `0x437b0afa` + `0x437b0b0c/b10/b1a` |
| `0x43853ec2` (**empaqueta** `estado → blob`) | `[AE+0x156]` (o `+0x154` si la bandera `blob+0xc66` ≠ 0) → `blob+0xc68` | `0x4385436e…0x43854386` |
| `0x437b0d40…` (otro empaquetador de la misma familia) | `[x+0x15e] → +0x150/+0x152/+0x154` | `0x437b0d86…98` |

`+0x5c` se escribe (`blob+0xc6a`) y **no lo lee ninguna** de las 66 funciones que cargan ese slot (barrido por
arranque de función, `build/f5-iso/`). Es el candidato natural a «el otro extremo del rango»
y está **muerto**: nadie lo consume, así que no puede ser el máximo que busca el mod.

## 4. El volcado de RAM de la NAND sellada (primer volcado del estado de la AE)

`build/f5-iso/probe.py` → `build/emu/SA4/f5iso`, `Camara.memoria(pa, n)`, `pa = va + 0x40000000`:

```
*(0x43eae26c) = 0x43f72502
+0x38 = 0x0a00   +0x3a = 0x1015   +0x4c = 0x0000   +0x4e = 0x0001
+0x58 = 0x1a00   +0x5a = 0x1000   +0x5c = 0x0000   +0x60 = 0x0000
+0x154 = 0x0250  +0x156 = 0x0268  +0x15e = 0x0802  +0x164 = 0x8080
+0x1c8 = 0        +0x1c9 = 0       +0x1ca = 0
```

No hay ningún par que pueda ser un rango ISO 100…25 600 (ni en la forma `0x100/EV` ni en la de código): **el
objeto está sin inicializar porque la AE no corre**. Es la **tercera** confirmación —y la primera con bytes de
la RAM— de lo que midieron `f5-trampa3`/`f5-trampa4` por el OSD. Capturas: `build/emu/SA4/f5iso/00-disparo.png`
y `01-iso.png` (OCR `… 30" F-- 150 AUTO`, `F--` sin apertura); `build/f5-iso/sonda.json`.

Conclusión operativa: **el emulador no puede dar el máximo del rango por esta vía**, ni con NAND sellada.

## 5. La otra vía que pedía el `/goal`: los ids de Backup `0x1070xxx`

`shutter_limit_iso_max.py --barrido` sobre el volcado de la cámara (`build/g57-f2/ajuste/Backup.bin`,
16 102 propiedades) y los `/usr` del 3.21 y del 4.25 + `av-cam.bin`, buscando el id que guarde el máximo:

| filtro | cuántos |
|---|---|
| ids `0x1070000…0x10703ff` con 1–2 B y valor ≠ 0 | **371** |
| de ellos, 1 B (forma de código) | 335 |
| con **valor en el espacio del ISO** (`≤0x2c`, `0x0f…0x2f`, `0x50…0x58`) **y** literal de 32 bits en `/usr`/`av-cam` | **456** |

⇒ **el criterio «valor con forma de ISO + alguien lo nombra» no discrimina**: el espacio de código del ISO
solapa cientos de enumeraciones pequeñas de `libObj` (`WRAPPER_ISO` `0x0f…0x58`, los ids de proceso, los
pasos de EV). El id del máximo hay que fijarlo **por cambio**, no por valor:

1. `Camara.backup(id)` para los 371 ids en un perfil con el rango **AUTO 100–25600**;
2. mover el máximo en la cámara (o en el emulador, si el menú lo escribe) a un valor distinguible (p. ej.
   3200), volver a volcar;
3. el id que cambie es el del máximo; comprobar que el byte es el **código** de ISO de la tabla de `av-cam`
   (`0x43bc48e0`: 10 … 204 800 = `0x00…0x2c`, G104 §5) o el `enum` `WRAPPER_ISO` (`0x20…0x2f` = AUTO_MAX).

Nada de eso se ha hecho aquí: pide cámara (o un emulador que ejecute la AE) y el `/goal` no lo autoriza.

## 6. Por qué no se parchea

El gancho pedido («en A con ISO AUTO, la AE no elige SS < L mientras el ISO no esté en el máximo del rango; al
tocar el máximo, SS libre») necesita **el máximo en la decisión**, y está demostrado por bytes que la decisión
no lo recibe: su bloque sólo tiene el **mínimo** (dos veces) y los suelos de Tv. Usar en su lugar cualquiera de
los dos sustitutos disponibles daría lo contrario de lo pedido en cuanto el usuario configurase un máximo menor
que el de fábrica:

* el techo de hardware de la ventana (`0x1800` ⇒ ISO 25 500) ⇒ la cámara subiría a 25 600 en vez de dejar caer
  la velocidad (justo lo contrario del mod);
* el suelo de ISO `+0x5a` ⇒ no habla del máximo.

Y un «Min.SS» sin la condición del máximo (aplicar L siempre en A) deja sin salida las escenas oscuras: al
llegar al máximo de ISO la cámara subexpondría en vez de bajar la velocidad, que es el camino que ya se cerró
como bucle en G105-B. **Regla del equipo: nada de parches sobre premisas no verificadas.**

## 7. Lo que queda, ya acotado (para quien reabra F5)

1. **El máximo del rango, por cambio** (§5): dump → mover el rango → dump. Es la única medida que falta y no
   necesita REA.
2. Con el id y su código, el consumo en la AE ya no hace falta: el parche puede leer el ajuste del CFW y el
   **máximo del rango** por `Backup_read` en la cueva, junto al suelo de Tv de fábrica `+0x38` — el sitio del
   gancho está medido (`0x437b0754`, 4 B, `ldrh.w r3,[sl,#0x38]`) y la cueva `ZONA_G18+0x2d0…+0x400` sigue
   libre (Film ≤ `+0x2d0`, ISO `+0x400`, NR `+0x500`, OG en `0x43fb8580`/`0x43fb8640`).
3. Falta un **id de Backup libre**: `cfw_ajustes.ID_LIBRES` está agotado (tomados `0x107020E/F`, `0x107021A`
   Grano y `0x107021B` OpenGate) ⇒ repetir el barrido G56 §2 con `scripts/gui/og_backup_id.py` sobre el
   `backup_flash` del 4.28 **antes de diseñar la fila**.

## 8. Entregado en esta vuelta

| Fichero | Qué aporta |
|---|---|
| `scripts/gui/shutter_limit_iso_max.py` | mapa del bloque de la AE desde los bytes (`campos_leidos`, `estado_ae`, `desempaquetador`), sonda de monotonicidad con Unicorn (`--sonda`) y barrido de ids de Backup (`--barrido`) |
| `tests/gui/test_shutter_limit_iso_max.py` | 9 verdes: cadena GOT→objeto, **conjunto exacto de campos leídos** (se rompe si aparece un máximo), `+0x58` comparado por el EC, `+0x5a` como suelo (tabla exacta), `+0x38` como suelo de Tv, desempaquetador, clasificador de ids y el índice de literales |
| `shutter_limit_iso_max.py --ram` (+ `build/emu/SA4/f5iso/*.png`, `build/f5-iso/sonda.json`) | volcado de RAM del estado de la AE en la NAND sellada (evidencia del §4); repetido con el script versionado: mismos valores |

## 9. Reproducción

```bash
P=/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/.venv/bin/python
cd /home/nicolas/Documents/a6000/work/camara-integrado

$P scripts/gui/shutter_limit_iso_max.py            # mapa del bloque y veredicto
$P scripts/gui/shutter_limit_iso_max.py --sonda    # tabla de +0x5a (Unicorn, bytes reales)
$P scripts/gui/shutter_limit_iso_max.py --barrido  # 16 102 propiedades; 371 ids; 456 no discriminan
$P scripts/gui/shutter_limit_iso_max.py --ram      # 1 QEMU (~3 min): el volcado del §4, con el script versionado
$P -m pytest tests/gui/test_shutter_limit_iso_max.py -q
$P -m ruff check scripts/gui/shutter_limit_iso_max.py tests/gui/test_shutter_limit_iso_max.py
```

## 10. Hashes

* `analysis/rea-independent/input/av-cam.bin` (3.21): `b60c845ccb90c0ff86b7f62f1f3f2ecda714aa20c37805959ebee2b429e56bb9`.
* Volcado de Backup: `build/g57-f2/ajuste/Backup.bin` (16 102 propiedades, suma de control válida).
* NAND de la sesión: la sellada del arnés (`NAND_SELLADA`, 4.25), copia en `build/emu/SA4/f5iso/camara.nand`.
* Sin paquete construido: este informe **no produce `.dat` ni `firmware.tar`** (no hay parche).
