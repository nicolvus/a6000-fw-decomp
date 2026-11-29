# E26-R93 — Auditoría de `andrewjfiore/omicron-emulator`: menú, toggle Silent Shutter y libcfw (29-11-2026)

**Estado:** CERRADO (revisión documental). **Cámara:** no usada. **Ejecución:** ninguna; no se
lanzó ningún script, emulador ni contenedor del repo auditado. Solo se leyeron documentos y fuentes.
Único cálculo propio: tres `sha256sum` de ficheros stock 3.21 nuestros (§2).

**Fuente externa:** repo privado `andrewjfiore/omicron-emulator` (Andrew Fiore), leído con la cuenta
gh `nicolvus`. Clon local en `/home/nicolas/Documents/omicron-emulator`, commit `b4ce3e5`
(4 commits, 29-11-2026; 3 925 ficheros, 54 MB). No está dentro de `references/external/`.
**Fuentes propias contrastadas:** E24/E25/E26 (Darwin, EFCS, recuperación), G22 (arnés), D12, PENDIENTES.

## 1. Qué es

Emulador del menú a6000 (Docker + QEMU) que usa nuestro `nicolvus/a6000-fw-decomp` fijado en
`413414519fb278a0f62195d583a64358546a63bd`, más 64 parches JSON de bytes sobre el firmware 3.21, un
árbol `cfw/` con fuentes y notas, y 13 APK con su código. Sin firmware de Sony dentro: los parches
llevan solo sus bytes y el SHA-256 del fichero stock.

**Es un derivado de nuestro trabajo.** Su parche `silent-shutter` (9 bytes) coincide con los rangos de
E25 (`[0x1bc6a,0x1bc6c)`, `[0x1ca78,0x1ca7c)`, `[0x1ca7d,0x1ca80)`; `darwin.sum` bytes `[2,3)` y `[4,10)`;
ver [e25-06](e25-06-auditoria-independiente-paquetes.md)), y lo que llama «notas de la comunidad»
(E25-24b, E26-R52/R54/R57/R63/R64/R65) son informes nuestros.

## 2. Comprobaciones propias (únicas re-verificaciones)

| Dato del repo | Nuestro fichero | Resultado |
|---|---|---|
| stock `viewUnified2.so` `7fbfa853…5588` | `firmware/extracted/fw321/…/nflasha15_unpacked_unpacked/lib/viewUnified2.so` | **Coincide** (`7fbfa8539717ba3d…`) |
| stock `darwin_core.bin` `5f2be06d…0bf4` | `firmware/extracted/fw321/…/0640_darwin/darwin_core.bin` | **Coincide** |
| stock `darwin.sum` `b9d68768…9731` | `firmware/extracted/fw321/…/0641_darwin_sum/darwin.sum` | **Coincide** |

Sus parches parten, por tanto, de la misma base 3.21 que la nuestra. Direcciones, offsets, bytes de
parche y conclusiones **no** se re-verificaron: siguen sin re-verificar en este informe.

## 3. Lo nuevo frente a nuestro repo

Cruce con nuestra base: `getFuncEvent` (1 doc), `ViewSettingMenu` (1), `LeakTracer` (2),
`FRONT_E_SHUTTER_MODE` (1); `moveHighlight`, `cfwload` y `RK-17` (0). Ya muy cubiertos:
`requestModelExecute` (20), `STILL_REC` (18), `string_english.uxc` (27), `swap_prepare` (6).

| Tema | Dónde (en el clon) | Qué aporta | Basis del autor |
|---|---|---|---|
| Estructura del menú | `cfw/menu-a7rv/README.md` | `viewUnified2.so` construye 15 conjuntos de menú en `.init_array[70]=0x165fb9`; el conjunto 13 (24 páginas, 130 ranuras) casa 0,984 con el menú impreso. Reordenar = cambiar 2 B por entrada de `.rel.dyn` (`R_ARM_ABS32`). Pestañas y páginas son `R_ARM_RELATIVE`. Conteos por página = inmediatos de código. Añadir un string id causó la pantalla negra de la 3.39 | MEDIDO (bytes), C (que la cámara dibuje ese set: RK-17) |
| `nav3` | `cfw/a7rv-menu/nav3/NOTES.md` | Navegación en 3 columnas con hooks en `0x307f98`, `0x3080da`, `0x164b78`, `0x307aa8` y cueva en la función muerta `0x32dc54`; máquina de teclas de `ViewSettingMenu` (eventos 1–6, códigos de tecla del arnés) | SIMULADO; rueda de control solo estático |
| Agrupación a7R V | `cfw/release-1/combined/menu-buckets/MAP.md` | Niveles A y B que reubican ítems entre pestañas (130 ranuras intactas) | SIMULADO |
| Toggle «Silent Shutter» | `cfw/silent-shutter/MENU-TOGGLE-SPIKE.md` | Renombra la fila EFCS (`string_english.uxc` registro `0xf04e`, offset `0x22744`; alternativa sin uso `0xf290`) y cueva Darwin en los huecos `0x4318`/`0x4330` filtrando `pkt[1]==0x02` (24 B). Simulación Unicorn: 0 diferencias en 256 valores de `pkt[1]`. Pierde el modo «EFCS con cortina mecánica» | LEÍDO (nuestro E25) + SIMULADO; sin cámara |
| `libcfw` / tecla personalizada | `cfw/silent-shutter/libcfw/README.md`, `menu-toggle/CUSTOM-KEY.md` | Hook en `getFuncEvent` (`0x182400`, sitio `0x182490`); sacrifica el evento In-Camera Guide (`0x150a02d2`); carga `/usr/tool/LeakTracer.so` como portador; cambia EFCS con `requestModelExecute("model/STILL_REC", 0x54)` (clave `0x246` = 1/2). Los ids de teclas `CUSTOM_ASSIGN1..6` solo los lee la cápsula de `libScalarDaemon.so` | SIMULADO |
| Escritura de Darwin | `cfw/release-1/combined/darwin/DARWIN-WRITE-PATH.md`, `silent-shutter/README-CORRECTIONS-2026-11-18.md` | Un fallo del script Darwin se atrapa en su hilo y no detiene las particiones; CRC malo de `darwin_core.bin` corta al ~4,5 % (LED `0x82`); un paquete sin los dos miembros Darwin sería aceptado («CLEAN SKIP», no probado); cada paquete con el par Darwin lo reescribe | MEDIDO (decompilación de `libupdaterbody.so`) |
| Recuperación | `cfw/recovery/README.md`, `first-flash/tools/pack_firstflash.py:195` | Bandera `\updater\mode` en `nflasha2` sobrevive a un corte; imagen completa pero mala solo por SWD; «`nflasha15` sin `--no-wbi` brickeó 6/6» — coincide con nuestra regla de WBI | MEDIDO / LEÍDO |
| Datos de cámara real | `cfw/release-1/install/card-logs-2026-11-22/FINDINGS.md` | Diag v0.2.10 en cámara 3.21 (`ScalarA`): lecturas OSAL OK, `libdiagbk` no carga, scans 516 (media pulsación), 528/529 (rueda/dial) | MEDIDO (su cámara) |
| Otras funciones | `README.md`, `cfw/normal-shooting/` | Grid Line nuevo (almacén `0x010706db`), página Level (`libdig_level.so` ya está en stock), zebras 30–100+, bitrate 60M (8 B en `av-cam.bin`; la fila de frame rate gana a la de calidad), 15 curvas de tono de 2 048 entradas, sondas EF/ISO mínimo | SIMULADO / sin probar |

## 4. Valoración y límites

- **Evidencia:** todo es SIMULADO o LEÍDO. La cámara de Andrew está brickeada y no hay prueba física
  posterior; no encontré la causa del brick en lo leído. `silent-shutter` figura «alto riesgo» y los
  `scope-*` «NOT SAFE».
- **Higiene:** sin secretos ni claves (el único acierto del patrón es el propio `leakcheck.py`); serial
  de cámara redactado; APK firmados con claves de desarrollo no incluidas. Los datos del modelo AF
  (`afdet.bin`, `afeye.bin`) dependen de DanceTrack (solo evaluación): revisar antes de publicar.
- **Incoherencias menores del repo:** `nav3` dice 278 B y 238 B; `release-1/STATUS.md` es del 20-11 y está
  desfasado frente a los docs del 25–26-11.
- **Cuidado con la cueva Darwin:** su filtro `pkt[1]==0x02` difiere de nuestro selector E25-24b
  (`pkt[0x0e]`). No son intercambiables sin análisis; y cualquier paquete con el par Darwin reescribe el
  chip (riesgo ya documentado en E24/E26-R49).
- **LeakTracer como portador:** coincide con el vector de D12 (`/usr/tool/[LeakTracer].[so]` en
  `LD_PRELOAD` por `dmode`; H3 DESCARTADO en frío). No reutilizar la idea sin releer D12.
- No leí los 306 `.md` ni los 937 `.java`; no abrí los APK; no verifiqué direcciones ni bytes de parche.

## 5. Pendientes que genera

Ver sección E26-R93 de [PENDIENTES](../PENDIENTES.md): menú `nav3`, reorden/RK-17, toggle Silent
Shutter frente a E25-24b, tecla personalizada `libcfw`, y «CLEAN SKIP» de Darwin.
