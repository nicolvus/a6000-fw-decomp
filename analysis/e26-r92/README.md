# E26-R92 — evidencia de la auditoría de descenso de versión

Generado el 29-11-2026 sin cámara. Los binarios de Sony no están versionados; se extraen del
volcado `analysis/camera-dumps/nand-20261020/dev_nflasha1.bin` (initrd → `sauu`) y del árbol
`firmware/extracted/fw321/.../nflasha15_unpacked_unpacked` (`libupdaterufp.so`, `ud_datcnv.elf`).

| Fichero | Qué contiene |
|---|---|
| `guard_matrix.txt` | Matriz de `UpdaterHandler::isVersionOK` de `sauu` ejecutada con Unicorn 2.1.4 |
| `headers.txt` | Cabeceras FDAT del 3.21 oficial y del CFW 4.12 (modo, versión, modelo, región) |
| `ud_datcnv.txt` | Ida y vuelta `0320` ↔ `20 03` con `ud_datcnv.elf` de Sony bajo `qemu-arm` |
| `pmca_reflash.txt` | `pmca-console 1.12.0`: ayuda de `--reflash`/`--restore-version`, estado de claves y extracto del log medido 3.93↔3.94 |

Reproducción:

```sh
python -m pytest -q tests/test_e26_r92_bajar_version.py
```

El test extrae `sauu` del volcado, ejecuta la guarda real, comprueba la lectura de `dat4` y el modo
`'O'` de `libupdaterufp`, y (si hay `qemu-arm` y el arnés G22) la conversión de `ud_datcnv`. No
toca la cámara.
