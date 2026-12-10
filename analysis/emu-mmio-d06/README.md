# MMIO sin modelar: inventario y clasificación (D-06, T-C)

Evidencia de la ficha **D-06** (`docs/emu/DIVERGENCIAS.md`) en su segunda parte: qué registros de
periféricos lee el invitado sin que el modelo los sirva, **quién** los lee y **qué cambia** cuando se
les da un valor.

| fichero | qué es |
|---|---|
| `inventario.json` | las tres ventanas (arranque, menú, foto) con accesos, direcciones distintas, valores leídos y lectores (`pc`) por dirección. Lo genera `scripts/emu/mmio_inventario.py` desde la corrida. |
| `clase-c.json` | la clasificación: los bloques medidos con el veneno por bloques, su clase, las cifras de la corrida que lo prueba y la **conjunción** global que sí cambia la conducta. |

## Cómo se genera el inventario

```bash
A6000_COMPLETO=~/.cache/a6000-emu/emu-fidelidad \
  python3 scripts/emu/mmio_inventario.py runs/tc-52-inventario --salida analysis/emu-mmio-d06/inventario.json
```

La corrida tiene que ser una copia del perfil «cámara en uso» (`completa.copia_perfil`) lanzada con
`-M sony-a6000,rtc-persist=…,submicro-mem=…,estricto=trampa,trazas=CARPETA/traza.txt` y `-d unimp`
(`A6K_DEBUG_CONSOLE=1`). Los tres cortes de ventana son los desplazamientos que el arnés apunta en
`resumen.json` (`traza_bytes`), no tiempos.

## Cómo se clasifica

`A6K_REGFILE_VENENO` (parche `195` para «todos», `202` para rangos) devuelve `0xFFFFFFFF` en los
registros **no modelados** que el invitado lee sin haber escrito (o tras dejar un 0). Un bloque es
**clase (b)** si con el bloque envenenado la cámara arranca, abre el menú y **hace foto con el mismo
tiempo y el mismo klog/ulog**; es **clase (c)** si hace otra cosa o se queda esperando.

Las corridas no se versionan (son de 3-6 GB en `$A6000_COMPLETO`): lo que queda aquí son las cifras y
la ruta de cada una. `tests/emu/test_mmio_inventario.py` vigila que esta tabla siga cuadrando con el
inventario y que nada nuevo quede sin clasificar.
