# Medida dinámica: no ejecutada (coordinación de máquina)

Bloque de arranque en frío con perfil `est2ic` y puerto `8691` (los dos propios), shim reconstruido en
`/home/nicolas/hv/harness` con `scripts/gui/harness/setup.sh` (md5 `42ffccf3bf2d15f7fe750b45ab9d7444`, **mismo conjunto de
símbolos indefinidos** que el de `main`: 69).

| intento | qué pasó |
|---|---|
| 1 | primera pantalla a los 173 s con **2 listas** y `opacos 0,0046`: el cuelgue conocido de §9.3/`G22-CUELGUE` |
| 2 | el supervisor cortó y reintentó solo (borró el estado colgado); el reintento arrancó a las 10:16 |
| — | se paró la sesión por coordinación con el otro agente (dos `qemu-system-arm` en la máquina cuelgan los arranques en frío). `pgrep -c qemu-system-arm` quedó en 1 (el suyo) y **no se arrancó ninguna otra** |

No hay, por tanto, tabla de píxeles que declarar: la medida sigue pendiente y el guion exacto está en
[docs/gui/g22-estado-camara.md §10.6](../../../docs/gui/g22-estado-camara.md) (arranque + `E POWEREMU=1`,
`E POWERICOLOG=1`, `E POWERICO=1`, `O view/STLREC` y `osd_diff.py` sobre los PNG).
