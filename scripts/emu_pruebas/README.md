# Herramientas de prueba sobre la máquina completa (QEMU)

> **Intérprete**: los instaladores por USB (`corte_bateria.py`, `barrido_escalera.py`) lanzan
> `pmca-console`, que necesita `axmlparserpy`: hay que ejecutarlos con el venv del repo
> (`/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/.venv/bin/python`), no con el `python3`
> del sistema (`ModuleNotFoundError: No module named 'axmlparserpy'`).

Ayudantes de las sesiones del 08-12-2026 (CFW 4.30–4.34). Usan `completa.py`/`api.py` de `work/auditoria-427-codex/scripts/emu`.

1. `sh prepara_maq.sh` — motor con los dos nombres del binario (`qemu-system-arm` y `qemu-a6000-audit`) en `~/.cache/a6000-emu/maq-pruebas`.
2. `SENSOR=escena.png sh reinicia.sh NOMBRE` — sesión nueva desde `build/emu434/usb/escalera.nand` (NAND sellada) en `build/emu434/NOMBRE`;
   reescribe la ruta de la sesión en `c.py`, `k.py`, `foto.py` y `exif.py`. `SENSOR` es opcional (imagen o ARW que ve el sensor).
3. `c.py '{"cmd":…}'` (API: `estado`, `tecla`, `captura`, `memoria`, `ajuste`, `sd`, `apaga`, `parar`, `hmp`, `listo`, `log`);
   `k.py NOMBRE tecla[:ms]…` (pulsa y guarda la pantalla); `foto.py`/`exif.py` (dispara y lee el EXIF); `ex.py` (EXIF de toda la SD).
4. `luz.sh ETIQUETA PUERTO LUZ` — gdb mide la decisión (SS, ISO) de Min.SS y le suma `LUZ` al presupuesto; se suelta solo antes de la
   exposición. **La luz falsa en una sola función no es una escena fiel**: con salida distinta de la oscura la captura se cuelga también en fábrica.
5. `vigila_modo.py SEGUNDOS tecla@t…` — capturas seguidas y cada cambio del icono de modo (salto A→P).
6. `corte_bateria.py DAT CARPETA CORTE_S N` — instala por USB, corta la batería a `CORTE_S` s del `Done` y enciende en frío `N` veces.
6b. `corte_escalera.py DAT CARPETA --cortes 20,45 --arranques 3` — lo mismo con **varios cortes por
   instalación** (una instalación son ~23 min de cable): en cada instante para los vCPU (`stop`), copia la
   NAND y sigue (`cont`), descontando del reloj la pausa de la copia, así que «45 s» son 45 s de cámara en
   marcha. Por corte deja `corteNN-corte.nand`, `corteNN-estado.log` (`lee_estado_nand.py`),
   `corteNN-arranques.json` y `corteNN-vmK/`; además `cronologia.json` con cada marca de Loader3 **desde
   el `Done`** (dice en qué peldaño cayó cada corte) y `corte.json` con todo. Medido el 09-12-2026 con la
   4.35: 20 s → `prof`/`0x800523a4` y 45 s → `prof`/`0x800523ac`, los seis fríos aparcados
   (`reports/emu435-e1-corte-instalacion-20261209.md`).
7. `diag_escalera.py RAIZ` — en la **cámara real**, por la shell del actualizador y solo lectura: peldaño de `nflasha5`, `/setting` y `/android/data`.

Teclas de HMP: `bracket_left/right` (rueda), `s` (medio disparo), `spc` (disparo), `m` (MENU, tarda ~12 s en abrir), `o` (interruptor).
Esperas: nunca `pgrep -f` con un patrón que aparezca en el propio comando; esperar por PID. Una sola QEMU a la vez (~1,5 GB cada una).
8. `barrido_escalera.py DAT CARPETA --evento REGEX [--ocurrencia N] [--arranques N]` — corta la batería **en un peldaño**
   de la escalera (por evento del log, no por tiempo desde `Done`), vuelca el estado y enciende en frío N veces apagando
   con el interruptor entre medias. Es el que reproduce E1 (la escalera en cada arranque) con `--evento 'LD3: Load Image prof'`.
9. `lee_estado_nand.py NAND [--nflasha5 F] [--setting-carpeta D]` — por el invitado: `nflasha5` entera y su **sector 0**
   (firma + vector, tabla de `scripts/cam/reinicia_escalera.py`) y el volumen de `/setting` con los tamaños que importan
   (`first_ssboot`, `iniok`, `init_bk.bak`).
10. `recupera_escalera_emu.py NAND DAT [--salida N] [--llena-setting B]` — la receta de `reinicia_escalera.py` en el emulador:
    escribe el bloque `invl` del paquete al principio de `/dev/nflasha5` por el invitado y enciende; tiene que sellar.

11. `ae_api.py SESION '{"cmd":…}'` — cliente de la API de una sesión **por nombre** (`c.py` lleva una ruta fija).
    Ojo con los ids: `{"cmd":"ajuste","id":"0x1070205"}` **falla** (`int()` recibe la cadena); el id va como número
    (`id: 17236485`), y `{"cmd":"backup","id":…}` lo lee de vuelta antes de dar nada por escrito.
12. `ae_barrido.py SESION --valores 0x0A00,0x1400` — barre la **entrada** de la decisión de la AE en una sola
    sesión con la palanca 205 (`qom-set /machine ae-fijo N`) y guarda, por punto, la salida de la decisión
    (breakpoints `0x437B061C`, `0x437B06BE`, `0x437B0792`, `0x437B07E2`) y el OCR de la barra inferior.
    Las anclas tienen que caer en **inicio de instrucción** (`tests/emu/test_ae_palancas_205.py`): `0x437B07E0`
    está dentro del `rsb.w` de `0x437B07DE` y el breakpoint no dispara nunca.
13. `-global cxd90014-opd.medida-ae-techo=0x1C00` (con `medida-ae=on`) sirve el **techo de Tv** de la AE
    (`[*(0x43EAE26C)+0x3A]`, medido 0x1015 ≈1/1,06 s). Es palanca de medida, NO_VERIFICADA contra la cámara.
14. `ae_serie.py SESION --plan plan.json` — serie de pasos sobre una sesión ya arrancada: por paso escribe el ajuste
    (`minss`), pulsa teclas (menú ISO), dispara y guarda el **par publicado** por la decisión
    (`[0x43EA5B4C+0x74]`/`[+0x76]`, bytes en `0x4383FFB6`/`0x4383FF9E`), el `Ev100` y el OCR de la barra.
    Lleva un **latido** (`--latido 6`) de medios disparos porque el ahorro de energía del modelo duerme la cámara a
    los ~40 s sin teclas y **no vuelve**. Sin gdb a propósito: con el gdbstub en mal estado la cámara se queda sin
    disparar.
15. `ae_serie_arranques.py --puntos puntos.json` — la misma serie con **un arranque por punto** (ver D-43q: la
    captura sólo da una toma por sesión). Espera a que el servidor escuche antes de `listo` y apaga QEMU al final de
    cada punto.
17. `libobj_sonda.py RAM.bin --pa PA --libobj F --parcheado F` — busca en la RAM del invitado (volcado con
    `pmemsave`) las dos firmas de `libObj` y devuelve el **PA y la base** de cada copia. Medido el 09-12-2026: el
    módulo está cargado **dos veces con bases distintas** (`0x47DCB000` para el texto del portón, `0x493CB000` para el
    de la cueva de la serie), y un punto de ruptura puesto en una sola base no ve el código del otro invitado. Con
    `sitios(base)` salen las VAs de la entrada, la lectura de `0x109`/`0x265`, los dos sitios del disparo y el emisor
    (`reports/focus-bracket-serie-emu-20261209.md` §2).
16. `ae_atasco.py SESION --fotos N` — acota el atasco de la captura: por disparo guarda dos capturas separadas 3 s
    (¿pantalla congelada?), el par publicado y el pase del OPD. La prueba de humo de la 4.35 depende de esto.
18. `qom-set /machine watch-calida FICHERO:DESPLAZAMIENTO:TAMAÑO[:LECTURAS]` — arma **en caliente** el watchpoint
    físico de `199` sobre la copia residente que case con una firma del binario (parche `207` del modelo: busca los
    bytes en la DDR y solapa la ventana). Es la única forma de responder «¿se ejecuta esta función?» cuando la PA
    cambia en cada arranque (D-43aa): el registro va a `$A6K_WATCH_CALIDA_FICHERO-caliente.txt` y una **búsqueda
    de instrucción** llega como lectura de 2 B con `cpu=N` y el PC igual a la **VA** de la instrucción
    (`pa=0x8372a94c valor=0xb510 pc=0x4372a94c`). `scripts/g57/serie_435.py --arma` arma siete ventanas (portón,
    las dos ramas de `0x109`, los sitios del disparo, la cueva, `InfraInput` y la lectura del pin en `av-cam`) y
    deja el análisis en `serie.json` → `watch` (`build/emu435/palanca2`). Ojo: con el solape puesto, QEMU necesita
    `-accel tcg,thread=multi,tb-size=64` (D-43ab) y la espera del arranque **tiene que latir**, o el invitado se
    apaga por inactividad y la corrida no vale (`build/emu435/palanca1`).

14. **Arranque desde snapshot** (medido el 09-12-2026): `sh reinicia.sh A` (frío) → `sh snapshot.sh A BASE` guarda la cámara entera
    (orden `guardar`: `migrate`, 168 MB, 2,5 s) más NAND y SD en `build/emu434/BASE/` y **para** la sesión A →
    `SNAP=BASE sh reinicia.sh B` arranca B con `-incoming` y sin `listo`: **7 s** frente a **94 s** del frío (pantalla de disparo viva,
    0 `watchdog expired`, `build/emu434/snap-rest/`). Vale solo con los mismos `props`, `EXTRA`, `SENSOR` y `MODE_DIAL` que al guardar y
    con la NAND/SD de ese instante (los copia `snapshot.sh`). No sirve para instalar por USB ni para la escalera (es el trabajo en sí).
    Cada `BASE` pesa ~750 MB: bórrala al acabar.
    **Series con sensor y palancas AE** (`ae_serie_arranques.py --snapshot`, `SNAP=… arranca_ae.sh`): válidas, medido el 09-12-2026
    (`maq-ae`, NAND 4.35, escena `clara.png`, 3 puntos): `pl_74` = 5601 / 5879 / 6647, idéntico a la serie en frío, y 2 min 45 s frente a
    ~5 min (el primer punto del grupo paga el arranque en frío; cada uno más cuesta ~30 s en vez de ~100 s). El «fallo» anterior (pantalla
    negra, `pl_74 = 0`) **no era de `vmstate`**: la cámara restaurada llega en `paused (suspended)`, el apagado automático por inactividad con
    el contador de antes de guardar; con `system_wakeup` y esperar el redibujado vuelve viva. La serie lo hace y descarta el punto si no
    vuelve. `corte_bateria.py` no se migra: parte de una instalación por USB y de arranques en frío tras el corte, que son el objeto de la prueba.
15. `SNAP=auto sh reinicia.sh NOMBRE`: crea sola la base «lista» la primera vez (104 s) y la reutiliza (8 s). Clave: NAND + binario de QEMU +
    `MODE_DIAL`/`EXTRA`/`SENSOR`. Borrar bases: `rm -rf build/emu434/auto-*`. Lánzalo con `sh scripts/agent/pesado.sh` para acotar la RAM.
16. `humo.py`: el humo completo de la 4.35 en un comando, **cinco puntos con veredicto** y un JSON con la ruta de evidencia de cada uno:
    (1) `minss` — los seis puntos clara/tenue × Off/1-125/1-1000 con `ae_serie_arranques.py --snapshot` contra `humo-referencia.json`;
    (2) `modo` — `barrido_modo.py` 120 s con dial A: **ningún** estado `P`, con capturas y estados; (3) `focus` — `serie_435.py --pulsos 2`:
    un pulso, una toma, y la serie de 3 **NO_VERIFICADA** (D-43ai/D-43ao) con la orden de solo lectura que falta; (4) `escalera` — `frias.py
    --arranques 3`: los fríos directos a `WBI1`, sin repetir la escalera y con el interruptor apagando; (5) `film` — `scripts/lut/receta_paquete.py`
    (tabla `i16[41][9]`, 0 diferencias) y `scripts/lut/etiquetas_menu.py` (etiquetas del CFW en el `string_english.uxc` del paquete).
    `exit 0` solo si los cinco están en verde; si algo falla, `exit 1` y `fallo_en` dice el punto. `--solo minss,film` acota; `--salida` elige la
    carpeta (por omisión `build/emu435/humo436/<fecha>/`, con `humo.json`). Medido el 13-12-2026: **los cinco en verde, 3/3 corridas**
    (`build/emu435/humo436/{r1b,r2b,r3b}/humo.json`, código 0); el bloque de Min.SS, ~5 min con las dos bases (cada base se **verifica** restaurándola).
    Lánzalo con `sh scripts/agent/pesado.sh -m 4G python3 scripts/emu_pruebas/humo.py`.

16b. `restaura.py` + `diag_restaura.py` — la restauración de snapshot, **por condición**: `restaura.espera` (migración terminada, cabecera
    `BK4` en 0x82EC0000 y pantalla pintada, con `system_wakeup` + latido de medio disparo) es lo que usa `srv.py` **antes** de imprimir
    «escuchando» y lo que espera cada punto de `ae_serie_arranques.py`; `diag_restaura.py CARPETA --base BASE --wake no|tarde --frio` es la
    sonda que mide la ventana (una conexión persistente, ~2 ms por muestra) y saca la línea de tiempo `{t, status, bk4_ok, cab, brillo}` más las
    líneas del `cxd4115-wdt`. Las tres formas de fallar que quita, con sus medidas: `reports/humo-436-20261213.md` §2.
    Una base **guardada dormida** restaura una pantalla negra para siempre (ni `system_wakeup` ni teclas la vuelven: brillo 0,3):
    `prepara_snap` la verifica restaurándola y la rehace si falla. La orden `guardar` **no guarda una base muerta**: exige
    `VM status: running` antes de migrar y que el `.mig` exista y pese (`restaura.mig_ok`), porque `info migrate` conserva el
    `Status: completed` de la migración anterior y devolvía «completado» con el fichero borrado (medido: `build/emu434/humo-snap1/`
    sin `estado.mig` y su `humo-snap1-verifica/vm/qemu.log` con `cat: … estado.mig: No such file`). Un `OSError` de la sonda
    (servidor muerto, socket cortado) se cuenta en `fallos_sonda` y la espera sigue, y `_base_valida`/`un_punto` **paran siempre**
    su sesión aunque el arranque falle: antes se caían con `ConnectionRefusedError` y dejaban la QEMU viva.
17. `poda_sesiones.sh [DIAS] [--aplica]`: lista (dry-run) o borra solo `camara.nand`, `sd.img` y `*.mig` de sesiones viejas; no toca logs, JSON ni capturas.
    Las esperas de `reinicia.sh` y `ae_serie_arranques.py` son por condición (QEMU ausente, par estable, servidor escuchando), no `sleep` fijos.
    **El nombre del proceso importa**: el binario se llama `qemu-system-arm` (`maq-ae`/`maq-pruebas`), así que esperar por
    `pgrep -x qemu-a6000-audi` no esperaba a nada; ahora se miran los tres nombres (`NOMBRES_QEMU`, `reinicia.sh`) y la sesión siguiente no
    arranca con la anterior todavía soltando su ~1,5 GB.

19. `serie_435.py --arma --ventanas ETIQUETAS --arma-tras-pulso` — la palanca `207` **sin** la aceleración que mata el
    disparo (D-43ak; `--acelera` la pide). Ventanas nuevas del consumidor: `daemon_sdcom_0xf9e44`,
    `daemon_despacho_0xf9ae4` y `daemon_audio_0x13a498` de `libScalarDaemon.so`. Las páginas del daemon se pagan por
    demanda: al armar antes del pulso su firma no está en la DDR, y `--arma-tras-pulso` reintenta el armado después del
    pulso (y da un pulso de control). Medido: el pulso ejecuta el portón, el sitio `0x67DD58` y el emisor `0x67B4B0`, y
    la rama de Audio no (`build/emu435/diag750{b,c}`, D-43ao).
