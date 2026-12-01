# EMU-WBI-100 — brief común de los subagentes

Léelo entero antes de tocar nada. El orquestador (agente principal) reparte, verifica e integra;
tú ejecutas un solo tema. Responde en español, directo.

## Objetivo del programa

Que el emulador de `scripts/emu/` **selle una WBI1 idéntica a la de la cámara real** y la **reanude con el
mismo comportamiento y la misma exigencia**: si la cámara falla (apagado frío, `SUS_ERROR`, LED de error,
`0x1063`…), el emulador falla igual; si la cámara arranca, el emulador arranca igual.

## Caso guía (CAM-418), MEDIDO 30-11-2026 en cámara

El CFW **4.19/4.20 sellado en el PC** reanuda en la cámara (`liro resume complete`, `Restarting tasks`,
interfaz hasta `APP_ON`) y a ~20 s se apaga. Boottime: `EV OFF add_off_factor: 0x13` justo tras
`IM_RES_CMP -> ACT_ALL`, luego `go inact_app(active) by check: 0x1`, `add_off_factor: 0x1d` y
`setting SUS_ERROR` (apagado frío). En pantalla aviso de «calentamiento» con la cámara fría. La WBI 4.11
sellada por la propia cámara (`analysis/camera-dumps/20261128-411-wbi1`, reanudación
`20261128-reanudacion-normal`) no lo hace. **Ya descartado en cámara: la batería inventada de `upm.data`
sola** (el 4.20 con `injerta_bateria.py` falla igual). El emulador **no** reproduce el fallo y **ni siquiera
escribe el boottime `EV OFF`**.

## Dónde está todo

- Repo: `/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter` (raíz de trabajo).
- Emulador: `scripts/emu/completa.py` (`montar`, `nand`, `escalera`, `arrancar`, `dmesg`, `vuelca`,
  `perfil`, `prueba`), parches de máquina en `scripts/emu/maquina/*.patch`, `mknand_synth.py`.
- Auditoría WBI: `scripts/wbi/audita_wbi.py` (+ `snapram.py`, `wbi_parche.py`, `injerta_bateria.py`,
  `upm_modulo.py`, `logs_ram.py`, `escalera.py`, `montajes.py`).
- Paquetes CFW: `scripts/gui/build_package_wbi_propio.py --sellada-pc`.
- Capturas de cámara: `analysis/camera-dumps/` (4.11: `20261128-411-wbi1`, `20261128-reanudacion-normal`;
  4.19/4.20: `20261130-419-reflash`, `20261130-420-instalacion`; 4.16: `20261130-416-instalacion`).
- Informe central: `reports/film-pb-1-wbi-escalera-emulada-20261129.md` §5, §6b–§6d.
- Pendientes: `docs/PENDIENTES.md` (CAM-418, ARNES-*). Estado operativo: `knowledge/CURRENT.md`.
- FIRMWARE/RE: **REA primero** (MCP `rea`), Ghidra `silent-liro.gpr` readOnly de respaldo. `upm.ko` en
  `analysis/camera-extract/usr/kmod/upm.ko`; tabla `testSetCautionOffFactor` en `libObj.so`.

## Reglas duras

1. **Prohibido tocar la cámara**: nada de SWD, R48, flasheo, USB real, telnet a la cámara. Solo lectura del
   PC: capturas ya volcadas y firmware en disco.
2. **No** haces commits ni push: los hace el orquestador. **No** edites `docs/PENDIENTES.md`, `CONTEXT.md`,
   `knowledge/*`, `docs/STATE.md`, `README*`, ni `reports/emu-wbi-100/tablero.md` (los lleva él).
3. **Un escritor por fichero**. Solo puedes crear/editar:
   - `reports/emu-wbi-100/tema-NN-<slug>.md` (tu informe),
   - `scripts/emu/maquina/1N-<slug>.patch`, donde N = número de tu tema sin cero a la izquierda (tema 1 →
     `11-submicro-vivo.patch`, tema 7 → `17-loader3…`, tema 20 → `120-verificacion…`); así no choca con el
     `01-loader3-escalera-wbi.patch` existente, que solo puede tocar el tema 7,
   - `tests/test_emu_wbi_NN_*.py` (tus tests),
   y los ficheros que el orquestador te asigne expresamente como propios.
   Cualquier otro cambio (p. ej. `scripts/emu/completa.py`, `scripts/wbi/*.py`, `montar.sh`) va **como diff
   unificado dentro de tu informe**, con una línea de por qué; el orquestador lo integra.
4. **Nunca más permisivo que la cámara, nunca valores inventados**: todo dato sale de una captura real o del
   código. Si falta un modelo (periférico, sub-micro, batería, térmico, Backup, reloj, PMIC…), constrúyelo
   como parche numerado en `scripts/emu/maquina/`.
5. Etiqueta **cada** afirmación: `MEDIDO` (ejecutado en el emulador o leído en una captura real, con ruta y
   línea), `VERIFICADO EN BYTES` (offset/fichero/hash), `INFERENCIA` (se deduce del código, di de dónde),
   `HIPÓTESIS` (a probar; di cómo se probaría sin cámara).
6. Procesos: **mata por PID**, nunca `pkill -f` ni `pgrep -f` con un patrón que aparezca en tu propio comando.
   Como mucho **un** QEMU tuyo a la vez y no lo dejes huérfano.
7. Recursos (12 núcleos, ~6 GB libres, compartidos con otros agentes): `make -j2` como máximo; antes de
   arrancar QEMU comprueba `free -m` y espera si hay menos de 2500 MB disponibles; `nice -n 10`; NAND y
   copias siempre con `cp --reflink=always`; borra lo efímero al acabar.
8. No leas ni adjuntes imágenes (PNG/JPG): el proveedor rechaza la sesión con >20. Usa `file`, `identify`,
   `tesseract` y los logs; las capturas son evidencia en disco y se citan por ruta.

## Tu árbol de compilación (obligatorio: uno distinto por agente, es COW de btrfs)

```bash
export A6000_COMPLETO=$HOME/.cache/a6000-emu/agNN      # NN = tu número de tema, dos dígitos
cp -a --reflink=always $HOME/.cache/a6000-emu/completo $A6000_COMPLETO   # instantáneo, ~0 B
```
Si ya existe, reutilízalo. No lo borres ni lo recrees a mitad. `scripts/emu/completa.py` y `montar.sh`
respetan `A6000_COMPLETO`; exporta también `A6000_COMPLETO` en cada comando que lance QEMU.

## Cómo se prueba

- Sellar/reanudar en el emulador (MEDIDO): `python3 scripts/emu/completa.py escalera PAQUETE CARPETA` y
  `arrancar NAND CARPETA --segundos N`; el boottime y el klog salen de la RAM por QMP (`dmesg`, `vuelca`).
- La WBI se compara con `python3 scripts/wbi/audita_wbi.py PAQUETE --volcado VOLCADO` (y `--referencia`,
  `--base-411`). Objetivo final: **0 diferencias no explicadas**.
- Paquete de referencia que reproduce el fallo: `build/wbi_propio/cfw-420-sellada-pc-a5/package-4.20`
  (DAT `a2da0f0f…`); WBI genuina que NO falla: `analysis/camera-dumps/20261128-411-wbi1`.

## Entregables

1. Informe `reports/emu-wbi-100/tema-NN-<slug>.md`: qué has medido, con rutas/líneas/offsets; qué modelo o
   parche has creado y por qué es fiel; qué queda abierto con su criterio de cierre; riesgos.
2. Parche(s) de máquina que **apliquen limpios** sobre 28455f9 + `scripts/emu/maquina/*.patch` existentes
   (`git apply --check` dentro del árbol de QEMU o `patch -p1 --dry-run`).
3. Tests: `tests/test_emu_wbi_NN_*.py` con `pytest` en verde, o autocomprobación `assert` si no encaja en la
   suite.
4. Respuesta final al orquestador **≤ 250 palabras**: tema, estado (cerrado/parcial/bloqueado), evidencias
   (comando → resultado), ficheros tocados, y siguiente paso concreto. Si abres un tema nuevo, dilo con una
   línea de alcance y criterio de cierre.

## Presupuesto de contexto

≤ 300k tokens. Al llegar a ~250k escribe en tu informe el traspaso (estado, evidencia, siguiente paso) y
termina el turno. Silencio durante la ejecución: no narres entre herramientas.
