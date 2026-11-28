# FILM-PB-1-WBI-ESCALERA — Traspaso del CFW 4.11 y la captura BIS

**Fecha:** 28-11-2026. **Estado:** CIERRE ESTÁTICO; prueba física pendiente.

**Punto de partida:** [traspaso BIS en `35b9b2bb`](film-pb-1-traspaso-wbi-bis-20261128.md).  
**Evidencia técnica:** [informe del 4.11](film-pb-1-cfw411-bis-20261128.md) y [verificador del paquete](../analysis/wbi-bis-20261128/verifica_411.py).
**Informe detallado:** [traspaso final ultra detallado](film-pb-1-traspaso-final-detallado-20261128.md).

## Estado para retomar

El **CFW 4.11 está construido y verificado en estático**. Su cabecera activa el camino BIS de fábrica bajo las condiciones que comprueba Loader3. El propio firmware conserva el código que pide el apagado BIS sin recurrir al interruptor. El auditor ya distingue una captura tomada realmente en BIS de otra en la que se forzó el factor de apagado. La causa del negro del 4.10 está aislada: su WBI sellada es la foto `20261128-paso0-prof` con solo 5 B de cabecera cambiados y guarda `stat=0/imgmode=1/opmode=0/resmode=0/state=0`; la de Sony guarda `2/3/0/2/2`. El 4.11 instala `invl` y fuerza la escalera que produce el estado 2.

La cámara quedó intacta durante esta sesión. Su último estado físico documentado es el 4.10 en negro tras reanudar. Sigue abierta la validación de extremo a extremo del 4.11 en la A6000.

## Resultado de la sesión

| Hito | Evidencia |
| --- | --- |
| **4.11 construido** | Base 4.10. En `nflasha5`, bloque de `0x40000` B con cabecera `invl` de 44 B, relleno a cero y CRC-32 `192f7dae`. En `/usr/bin/im.elf`, restaurados los cuatro bytes de Sony en VA `0x9f44` (offset ELF `0x1f44`). El resto del ext2 coincide con el 4.10. Se conservan el menú Silent y `memclr`, y se recalculó `part_image.sum`. Dos construcciones fueron idénticas. El tar extraído del DAT coincidió con el tar auditado. |
| **Escritura del bloque corto** | El actualizador (`libupdaterbody.so`, `0x10cc0` → `0x12ca4`) usa el tamaño declarado del miembro. `uc_crc32sum.elf -s -c` (`0x8b0c` → `0x8a94`) verifica esa longitud. Está comprobado en binario. Falta observar la aceptación real del paquete. |
| **Entrada BIS y retorno normal** | Loader3 elige modo 12 si Backup `0x510027` es distinto de cero, el control de PMIC devuelve 0 y lee `invl` o `prof`. Con `invl` va en frío. Con `prof` reanuda la imagen. Sony y 31 volcados históricos contienen Backup `0x510027=1`. Al reanudar en modo 10, `k_upm_resume` actualiza el estado y pone `AppBootBis=1`. En modo 12 es 2 y `SendEventInitData` omite el reenvío inicial del estado de las teclas. |
| **Emisor nativo de `0x27` localizado** | La acción 4 de `ViewSnapShotBoot` (`viewUnified2.so+0x16bbb4`) solicita a `@M001` la orden 2 con `0x105/0x106/0x107 = 0x21/3/1`. El framework la empaqueta como `0x11004003`, comando `0x12001002`. `ModelRoot::ActionReqPowerOff` (`libObj.so+0x63dd90`) traduce esos parámetros y envía `{0x920141, 0x27, 0x1c, 0x20}` a UPM. La vista fija el identificador de layout `0x7bbe3eef`, registra `@M001` (evento 1, valor 1) en `EventFilter` y llama a `AttachModelPrepareAndTreeComp("@M0DC", 2)` (no es un evento) en su inicializador; `ViewBaseProduct::ProductAction` despacha al slot virtual `+0xF0`, que apunta a `0x16bc65`. Los tramos verificados y el despachador coinciden en Sony y el 4.11. La tupla coincide con la guardada en Sony. |
| **Causa del negro en la WBI del 4.10** | La WBI sellada del 4.10 guarda `stat=0`, `imgmode=1`, `opmode=0`, `resmode=0`, `state=0` en `0x400523a0/0x4037e3b8/0x4037e3bc/0x4037e3c0/0x4037e3c4`; la de Sony `2/3/0/2/2`. El volcado del 4.10 y `20261128-paso0-prof` solo difieren en 5 B (`prof`→`WBI1` y vector `0xa4`→`0xbc`): es la foto del paso 0 con la cabecera promovida, sin payload del peldaño 2. El 4.11 instala `invl` y fuerza BIS 1st; la escalera debe escribir `WBI1` con `2/3/0/2/2`. `verifica_no_inicio.py` lo comprueba byte a byte. |
| **Auditor con control positivo y negativo** | Sony 3.21 da salida 0 con modo 12, `AppBootBis=2`, `OFF_BY_BIS` a 31,023893 s, sin encendido previo visible y SD cerrada. El 4.10 da salida 1 pese a contener el mismo factor de apagado. Guarda modo 1, `AppBootBis=1`, encendido desde 19,400869 s y sesión SD abierta. También se rechaza al cotejarlo con el DAT 4.11, aunque supera los controles de TOC, código y módulos. |

El control negativo explica por qué sellar `WBI1` o convertir el factor a `0x27` no basta. El 4.10 ya había entrado en vista de disparo antes de congelarse. En los intentos históricos, la reanudación llega a `Tc 100` y queda sin transición de disparo. Al apagar se observó la espera de `ObjCamera::onSuspending` en `0x6301ae6`. [Diagnóstico de origen](film-pb-1-traspaso-wbi-bis-20261128.md).

## Cierre estático (28-11-2026)

1. **Causa del no inicio cerrada con bytes.** La WBI sellada del 4.10 y la foto `20261128-paso0-prof` son idénticas salvo 5 B: `prof`→`WBI1` en `0x0–0x3` y el vector `0xa4`→`0xbc` en `0xc`. El payload SSBI es el mismo `0/1/0/0/0`; la de Sony es `2/3/0/2/2`. Es decir, el 4.10 solo promovió la cabecera de la foto `prof`; nunca recapturó el payload del peldaño OPTSSBI. `SSBI Create Completed!` prueba el peldaño 3 (`pm_finish`), no el 2. `verifica_no_inicio.py` lo comprueba con asserts.

   **Cadena de usuario.** La traza del 4.10 solo llega a `Tc 100`; no hay `Tc 0E3` ni `Tc 0CE`, y no se crea ningún modelo `F00_*` (0 líneas frente a 76 en el arranque en frío sano del CFW (`MODE#1`, 26-11, `boottime-mode12-reset.txt` desde la línea 202)). Falta la activación `Vo 00000002` → `000_viewUnified8.so` + `088_viewUnified2.so` → `Vo 00000006`, previa a `Tc 0E3`. `Tc` no es una constante estática: el binario imprime `[mm+0x34]`, fijado por el parámetro `0x18` del evento `0x11004002` (literal único en `libObj+0x7f2648`); en las dos fotos `[mm+0x34] = -1`. Al apagar, `ObjCamera::onSuspending` (`0x987ae2`) espera con `-1`; `CamManager` (`0xae7e4a`) solo atiende con `0xb1`; `SeqBase::Begin/End` (`0xa15ea4/0xa15f3c`) fijan `0xb0/0xb1`.
2. **Premisa de `@M0DC` corregida.** La llamada de `0x16b8c8` no es `attachEventId("@M0DC", 2, 1)`: es `ViewBase::AttachModelPrepareAndTreeComp("@M0DC", 2)`. El `2` es un parámetro de preparación de modelo, no un subtipo `Mi/Ma/Md/Mt`. El `2` del `.uxc` es la versión menor `0.2.9`; la acción 4 está en el código (`0x16bc64`, tabla `0x16bc72`). La única llamada de evento es `EventFilter::attachEventId("@M001", 1, 1)`. La afirmación anterior sobre “evento 2 de @M0DC” queda retirada.
3. **4.11 reauditado.** Una tercera construcción independiente da el mismo DAT `e71115c5…`; solo cambian `nflasha5`, `nflasha15` y `part_image.sum`; el ext2 solo difiere en los 4 B de `im.elf` (`0x1f44`: `01 20 70 47`→`06 4b 80 b5`). `audita_cfw` no tiene ningún FALLO nuevo y `audita_wbi` con la WBI del 4.10 da el mismo resultado. `viewUnified2.so` no es idéntico a Sony (54 B distintos), pero los tramos verificados del enganche, el despachador y `ProductAction` sí coinciden.
4. **Lo que queda.** La prueba física del 4.11 (R48, sin SD, `MODE#12`, `OFF_BY_BIS`, sellado, volcado y arranque caliente con menú) El disparo de la acción 4 quedó resuelto en la auditoría (traspaso final, §0): es automático. La cámara no se ha tocado. Los informes de los subagentes están en `analysis/wbi-bis-20261128/subagente-*.md`.

## Artefactos y reproducción en PC

- DAT local `build/wbi_propio/candidato-bis-411/package-4.11/firmware_packed.dat`. SHA-256 `e71115c5ba3a5ac3e0681ce2773d8c10e30c53e6d603f3594179d885022d2e98`.
- En `build/wbi_propio/candidato-bis-411/` quedan `firmware.tar`, `control-negativo-410.bin`, `auditoria-sony.json` y `auditoria-control-negativo.json`. La WBI de Sony está en la extracción local de 3.21, miembro `0700_part_image/dev/nflasha5`. Los binarios de firmware y los volcados permanecen locales.
- `analysis/wbi-bis-20261128/verifica_no_inicio.py` compara la WBI del 4.10 con la de Sony y verifica `stat/imgmode/opmode/resmode/state` en `0x400523a0/0x4037e3b8/0x4037e3bc/0x4037e3c0/0x4037e3c4`: `0/1/0/0/0` frente a `2/3/0/2/2`. También demuestra que el volcado sellado del 4.10 es la foto `20261128-paso0-prof` con solo 5 B cambiados (`prof`→`WBI1` y vector `0xa4`→`0xbc`) y que el `nflasha5` del 4.11 es `invl` de `0x40000` B.
- `analysis/wbi-bis-20261128/subagente-eventos.md`, `subagente-kernel.md`, `subagente-411.md`, `subagente-ssbi.md` y `subagente-negro.md` recogen las auditorías independientes: layout UXC 0.2.9, escalera SSBI del kernel, reproducibilidad del DAT, cadena Loader3/actualizador y cadena de usuario (`Tc`, `F00_*`, `onSuspending`).
- `9e165907` incorpora el empaquetador BIS y el auditor de sesión. `a4cea0b1` añade los campos de modo fotografiado y refresco en reanudación. `a1671758` verifica el emisor nativo y sus bytes en el paquete. `5026ec68` verifica el `EventFilter` de `@M001` y el `AttachModelPrepareAndTreeComp("@M0DC", 2)`, además del despacho `ProductAction` → slot `+0xF0`. Los cuatro están publicados en `origin/main`.

Desde la raíz del repo, reconstruir en otra carpeta si hace falta y comparar el DAT con el candidato.

```sh
.venv/bin/python scripts/gui/build_package_wbi_propio.py --bis \
  build/wbi_propio/candidato-sellada-410/firmware.tar \
  build/wbi_propio/repite-bis-411 4.11
cmp build/wbi_propio/repite-bis-411/package-4.11/firmware_packed.dat \
  build/wbi_propio/candidato-bis-411/package-4.11/firmware_packed.dat
.venv/bin/python analysis/wbi-bis-20261128/verifica_411.py
```

En la última validación de la investigación hubo **37 pruebas relevantes aprobadas y una omitida**. Ruff y mypy pasaron para el verificador. Persistieron dos fallos previos de `tests/knowledge/test_open_questions_triage.py` sobre el índice y las huellas de evidencia.

## Secuencia al reanudar

1. **Estático.** La vista ya está enganchada: identificador de layout `0x7bbe3eef`, `@M001` evento 1 en `EventFilter` y `AttachModelPrepareAndTreeComp("@M0DC", 2)` en el inicializador (`0x16b894`), y `ProductAction` (`0x198444`) despacha al slot `+0xF0` → `0x16bc65`. Falta identificar qué evento o preparación dispara la acción 4 en el primer BIS; el camino hasta UPM ya está verificado byte a byte en el 4.11. La sesión quedó en pausa al abrir el objeto vivo de la WBI, que no permitió aislar el evento con los datos disponibles.
2. **Primer inicio físico, con autorización específica.** Recuperar por R48 e instalar el DAT sin SD. Registrar `BOM:-chk BIS 1st` y `MODE#12`, esperar el apagado y conservar el registro que confirme `OFF_BY_BIS` sin `POWER_ON` previo. Si falta alguna señal o aparece `POWER_ON`, conservar la evidencia y volver a recuperación.
3. **Captura y sellado.** Comprobar `prof`, perfilado, optimización y `WBI0` hasta `SSBI Create Completed!`. Volcar `nflasha5` por la shell del actualizador. Auditar la WBI sellada y exigir código 0.

   ```sh
   .venv/bin/python scripts/wbi/audita_wbi.py \
     build/wbi_propio/candidato-bis-411/package-4.11/firmware_packed.dat \
     --volcado /ruta/nflasha5.bin --json build/wbi_propio/candidato-bis-411/auditoria-411.json
   ```

4. **Criterio de cierre en cámara.** Observar `MODE#10`, `Tc 0E3` o `Tc 0CE`, imagen en directo y menú operativo. Repetir apagado y encendido y comprobar que no se repite la escalera ni vuelve la espera de `ObjCamera`. La reproducción de vídeo se comprueba aparte para el cierre de FILM-PB-1.

## Límites

El código estático permite verificar la estructura del DAT, las ramas del cargador, la preparación de la vista, la causa SSBI (`0/1/0/0/0` frente a `2/3/0/2/2`) y la ruta que produce el apagado. Quedan por observar qué evento o preparación dispara la acción 4 en el primer BIS del 4.11, la activación de la vista raíz (`Vo 00000002` → `000_viewUnified8` + `088_viewUnified2` → `Vo 00000006`) y el emisor exacto de `requestModel(0x0E3)`, el valor del control del PMIC en ese inicio, el efecto de pulsar el interruptor durante BIS, el sellado de una nueva WBI 4.11 y la estabilidad tras reanudar.

Guías operativas y evidencia adicional en el [informe 4.11](film-pb-1-cfw411-bis-20261128.md), [control del 4.10](film-pb-1-auditoria-estatica-wbi-20261128.md), [R48](../scripts/cam/r48_instalar.sh) y [lectura de partición](../scripts/cam/ushell_pull_part.py).
