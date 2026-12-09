# Focus Bracket: la propiedad `0x109`, la puerta del portón y el arreglo del CFW

9 de diciembre de 2026, sesión N. Sin cámara física. Máquina completa
(`work/auditoria-427-codex/scripts/emu/{completa,api}.py`, motor `emu-fidelidad` con los parches `199`
y `207`). Continúa [focus-bracket-palanca-caliente-20261209.md](focus-bracket-palanca-caliente-20261209.md)
y [cfw-435-focus-bracket-serie-20261209.md](cfw-435-focus-bracket-serie-20261209.md). Corrige y amplía
D-43ac; añade **D-43ad** y **D-43ae** a `docs/emu/DIVERGENCIAS.md`.

## 0. La respuesta, en cuatro líneas

1. **Quién escribe `0x109 = 1`: nadie por inmediato.** Los 981 `movw #0x109` de **todo** el firmware
   están barridos y los cinco publicadores de `libScalarDaemon` escriben **0**
   (`scripts/g57/propiedad_109.py --todo`). Lo nuevo de hoy: **tampoco viene del arranque** — la copia
   cálida que LIRO restaura (1 416 487 B, volcada **antes** del `memcpy`) no contiene ni un `0x109`
   (§2) — así que el 1 lo escribe el invitado **en tiempo de ejecución**, y como ningún `movw` lo puede
   hacer, el camino que queda es un **publicador por mensaje** (`{id: 0x109, valor: 1}`), no un inmediato.
2. **¿Es divergencia del emulador o cosa de la cámara?** Lo decidible por bytes: en la cámara el portón
   **tiene que pasar** para que salga cualquier foto pedida desde la UI, porque el único productor
   inmediato de `0x3100:0x750a` (`libObj` `0x67B4B0`, siete llamantes) está **debajo** de la puerta y el
   autodisparador de fábrica arranca por la misma función (el usuario lo ve funcionar en la cámara). Con
   `0x109 = 1` el disparo se queda mudo **sin diagnóstico**. El valor en la cámara al pulsar sigue
   `NO_VERIFICADO`: no hay ningún volcado de la `ParamList` (§5).
3. **Arreglo (CFW 4.35):** la puerta deja de depender del estado: `0x67DC7E` `cbz r2,0x67dc90` → `b
   #0x67dc90` (**dos bytes**). El caso 0 pasa igual y el ≥2 sigue siendo «estado inválido» (`0x16F`, lo
   corta el `bls` de `0x67DC5C`). La prueba que falla sin el parche y pasa con él ejecuta los **bytes
   reales** de `0x67DBF0` en Unicorn con `0x109 = 1`
   (`tests/g57/test_focus_bracket_puerta.py::test_el_parche_de_la_puerta_hace_disparar_con_0x109_igual_a_1`).
   La 4.35 se reconstruyó (`build/cfw435/final/package-4.35/firmware_packed.dat`, sha256 `a89b9983…`),
   el verificador sigue en verde (`todo_ok: true`, 49 booleanas verdaderas y 0 falsas,
   `build/cfw435/verifica-435.json`) y se instaló por USB sobre la NAND de la 4.34 **y selló**
   (`build/emu435/ruta109c/instala.json`: `usb: true`, `sellado: true`, `SSBI Create Completed!` en
   `klog.txt:1570`).
4. **La serie de N tomas sigue sin demostrarse en QEMU**, y el motivo **no es la `0x109`**: en la corrida
   con la 4.35 parcheada la cámara se quedó en la **pantalla negra** de D-43x (`vivo.negra: true`) y el
   pulso **no ejecutó ni el portón** — seis ventanas armadas con una copia residente cada una y **cero**
   búsquedas de instrucción, 0 JPEG, 0 `S2REQ`, 0 `EXP_READY` (`build/emu435/ruta110/serie.json`). Es la
   lección de la corrida no válida de la sesión M: **sin pantalla de disparo no hay medida**. La NAND que
   sí llega a la pantalla de disparo es la del asistente ya aceptado (`build/emu435/serie-usb2/camara.nand`),
   y esa no lleva el parche.

## 1. `0x109` (`PARAMID_STS_SPINAL`): anatomía del nodo, contra bytes

Desensamblado de `build/cfw435/stage/files/lib/libObj.so` (Capstone; desplazamiento = VA):

| Qué | Bytes / instrucción | Consecuencia |
|---|---|---|
| `ParamBase::ParamBase(unsigned long)` `0xE50B4` | `str r1,[r0,#4]` y `str r3,[r0]` | el **id** vive en `nodo+4` y el puntero de tabla en `nodo+0` |
| getter del portón `0x42AC00` | `ldr r0,[r0,#4]` · `bl 0xE5B20` · `bl 0xE5B18` · `str r0,[r4]` | devuelve **`[nodo+0xC]`**, que es lo que el portón compara |
| `0xE5B20` (envoltorio) | `movs r2,#1` · `b.w 0xE2890` | llama al **PLT** de `_ZNK9ParamList3getEmm` (GOT `0x102F0C8`) con `(lista, 0x109, tipo=1)` |
| `PrmNumber::GET` `0xECCFC`, `PrmSet::GET` `0x7EFAF0` | `movs r2,#0xA` / `#7` | la segunda clave de `get` es el **tipo**, no un «crear» |
| rama del portón `0x67DC58`-`0x67DC80` | `ldr r2,[r7,#0x3c]` · `cmp r2,#1` · `bls` · `cbz r2,…` · (`0x174`) | `1` → rechazo «CapStart»; `0` → sigue a `0x265`; `≥2` → `0x16F` |

Productores, barrido de bytes de todo el firmware (`python3 scripts/g57/propiedad_109.py --todo`):
981 `movw rX,#0x109`; en `libScalarDaemon.so` nueve y **todos** publican 0 (`0xE35F4`, `0xE3636`,
`0xE3676`, `0xE36FE` = `captureStart`, `0xF2348`) o leen/despachan. **Ningún escritor de 1 por inmediato.**

## 2. Lo que trae el arranque: la copia cálida, en bytes (nuevo)

La palanca `A6K_COPIA_CALIDA` (parche `199`) volca la copia cálida de LIRO **antes** del `memcpy`
(`build/emu435/ruta109-mala/calida-origen.bin`, 1 416 487 B, PA `0x82FFF000`; la misma palanca deja el
destino, `calida-destino.bin`). Barrido del volcado:

```
python3 - <<'EOF'
d = open('build/emu435/ruta109-mala/calida-origen.bin','rb').read()
d.find(b'\x09\x01\x00\x00')      # → -1
EOF
```

**Ni una aparición del dword `0x109`**: el valor no se hereda del arranque en caliente. Y el nodo tampoco
está en la imagen restaurada, así que se crea o se escribe después.

## 3. La búsqueda de la celda en la DDR del invitado (nuevo)

`scripts/g57/param_109.py` (con `tests/g57/test_param_109.py`) busca nodos `ParamBase` por la anatomía del
§1: id en `+4`, puntero de tabla en `+0`, valor en `+0xC`. La corrida `build/emu435/ruta109b` barrió
**512 MiB** (PA `0x80000000`-`0xA0000000`, 1,1 s) en la pantalla de disparo, antes del pulso:

* 794 coincidencias brutas de `0x109` con puntero delante; **0** con `+0xC == +0x10 == 1` (la firma del
  constructor `0xE5B30`, que escribe el valor en los dos campos).
* Los 794 son tablas de descriptores (`[+0x14] = 0x40068`, `[+0x18] = 1`, código en `+0x8`), no nodos de
  la `ParamList`.

Conclusión medida: **en la pantalla de disparo no hay nodo de `0x109`**; aparece en el disparo. El
programa queda listo para vigilar la celda en cuanto se conozca su PA (`orden_vigila()` arma la ventana
del `207` sobre `+0xC` con la aguja de 16 B del propio nodo).

## 4. El arreglo del CFW: dos bytes y su prueba

```
0x67DC7E  de fábrica: 3a b1   cbz r2, 0x67dc90      (r2 = valor leído de 0x109)
0x67DC7E  parcheado : 07 e0   b   #0x67dc90         (Keystone, misma VA; el caso 1 ya no rechaza)
```

* `scripts/g57/focus_bracket_serie.py`: `PUERTA_109 = (0x67DC7E, "3ab1")`, `PUERTA_109_SALTO = "07e0"`;
  `apply_bytes` comprueba los bytes de fábrica y escribe el salto; `puerta(..., sin_puerta_109=True)`
  replica el comportamiento parcheado.
* Pruebas: la de la puerta ejecuta los bytes reales en Unicorn
  (`emular_puerta`), exige que **sin** parche `0x109 = 1` no dispare y **con** parche dispare por
  `0x67DD50`/`0x67DD58`; que `≥2` siga dando `0x16F`; y que en `0x67DC00`-`0x67DD00` el parche cambie
  **solo esos dos bytes** (`tests/g57/test_focus_bracket_puerta.py`, 4 casos nuevos).
* Verificador: `todo_ok: true`, 49 booleanas verdaderas, 0 falsas (`build/cfw435/verifica-435.json`).
* Instalación: `python3 scripts/g57/instala_435_sobre_434.py build/emu435/ruta109c` → USB 100 %,
  `sellado: true`, `SSBI Create Completed!` (`build/emu435/ruta109c/{instala.json,klog.txt}`).

## 5. La corrida de la serie (y por qué no cierra)

`build/emu435/ruta110` (4.35 parcheada y sellada, `lens=ekit`, ajustes leídos de vuelta
`0x107020E = 01`, `0x107020F = 02`, una pulsación de 1500 ms):

| Qué | Medido |
|---|---|
| Ventanas armadas | **6/6**, una copia residente cada una (`serie.json` → `arma`) |
| Búsquedas de instrucción en el portón, la rama, los sitios, la cueva y el emisor | **0 / 0 / 0 / 0 / 0 / 0** |
| JPEG nuevos | **0** |
| `S2REQ high` / `EXP_READY high` | **0 / 0** |
| Tramas `0x1D` | **0** |
| Pantalla al pulsar | **negra** (`vivo.negra: true`, `serie.json`) |

Es una corrida **no válida** para la serie por la pantalla, no por la `0x109`: el portón **no llegó a
ejecutarse**, así que no hay veredicto sobre la puerta parcheada. La causa es D-43x: tras aceptar el
asistente de primera vez el invitado queda con el userland vivo y la pantalla negra, y la palanca `o`
solo la enciende un instante (5 intentos de 900 ms, `serie.jsonl` → `fase=palanca`, todos `negra: true`).
La NAND que sí llega a la pantalla de disparo en 35 s es la del asistente ya aceptado
(`build/emu435/serie-usb2/camara.nand`, sesión M) y **no** lleva este arreglo.

## 6. Lo que falta, exacto

1. **El dato de cámara que cierra la `0x109`**: leer la `ParamList` `0x109` (o volcar la
   `ParameterStorage` de `ScalarDaemon`) **en el instante de pulsar S2**, con autodisparador y sin él.
   No hay ningún volcado en `analysis/camera-dumps/` que la contenga (los `.bin` de RAM de esa carpeta no
   están en el repo: solo `README.md`/`SHA256SUMS`, y las WBI1 de la cámara no llevan el nodo — §3).
2. **La serie en QEMU**: instalar el paquete que ahora está en
   `build/cfw435/final/package-4.35/` sobre la NAND **del asistente ya aceptado**
   (`build/emu435/serie-usb2/camara.nand`) con `scripts/g57/instala_435_sobre_434.py --base …` y repetir
   `serie_435.py --arma --ventanas puerta_0x67dbf0,rama109_0x67dc30,rama265_0x67dc70,sitios_0x67dd50,cueva_0x264ed8,emisor_0x67b4b0`
   (seis ventanas: con diez el modelo aborta, D-43ad). El coste medido del ciclo es ~40 min de USB + 6 min
   de corrida.
3. **Las tramas `0x1D`** siguen dependiendo de `Stage_EncodeJpeg_MainYC`, y esa página **no está residente**
   en el invitado (D-43ae): el modelo no codifica, el JPEG lo sirve el dispositivo `cxd90014-sa`.

## 7. Evidencia

| Qué | Ruta |
|---|---|
| Copia cálida prístina (antes del `memcpy` de LIRO) y su destino | `build/emu435/ruta109-mala/calida-{origen,destino}.bin`, `vm/qemu.log` (líneas `199 …`) |
| Barrido de 512 MiB en la pantalla de disparo (794 candidatos, 0 nodos con valor 1) | `build/emu435/ruta109b/serie.json` (`param109`) |
| Palanca de la celda (`+0xC`) armable con la aguja del nodo | `scripts/g57/param_109.py`, `tests/g57/test_param_109.py` |
| Parche de la puerta y su prueba en Unicorn | `scripts/g57/focus_bracket_serie.py` (`PUERTA_109`), `tests/g57/test_focus_bracket_puerta.py` |
| Paquete 4.35 con el parche y verificador | `build/cfw435/final/package-4.35/firmware_packed.dat` (sha256 `a89b9983…`), `build/cfw435/verifica-435.json` |
| Instalación por USB y sellado | `build/emu435/ruta109c/{instala.json,instala.jsonl,klog.txt,usb-1.log}` |
| Corrida de la serie (pantalla negra, 0 ejecuciones) | `build/emu435/ruta110/{serie.json,serie.jsonl,watch-caliente.txt,vivo.png}` |
| Aborto del modelo con diez ventanas (D-43ad) | `build/emu435/ruta109b/vm/qemu.log` |
| Firma de `Stage_EncodeJpeg` ausente de la DDR (D-43ae) | `build/emu435/ruta109b/serie.jsonl` (`fase=arma`, `codifica_0x438c6f68`) |
| Diez ventanas + filtro por etiqueta | `scripts/g57/serie_435.py` (`ventanas_arma`, `filtra_ventanas`), `tests/g57/test_serie_435.py` |
