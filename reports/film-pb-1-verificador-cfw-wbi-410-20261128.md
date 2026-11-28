# FILM-PB-1 — verificar un CFW con WBI1 final (estático)

28-11-2026. Por orden del usuario, el verificador es solo estático. Se retiraron la medición óptica del LCD
(`patron_lcd.html`, `--lcd/--zona`), las actas del operador y el anillo `--anillo`.

```bash
.venv/bin/python scripts/wbi/verifica_410.py PAQUETE.dat [--volcado VOLCADO] [--referencia DIR_SONY] [--json SALIDA]
```

1. Con `--volcado`, `audita_cfw.py` comprueba que el miembro `nflasha5` es el volcado (después de recortarlo), su
   `part_image.sum`, Loader3, el vector stat 4 y el estado de fábrica de la instantánea (`verifica_captura`).
2. `audita_wbi.py` audita toda la instantánea frente al propio paquete: kernel, módulos, cada página mapeada con sus
   reubicaciones, hilos, printk y LIRO. También frente a Sony 3.21 (por omisión,
   `firmware/extracted/fw321/firmware.tar_unpacked`).

Sale con 0 si no hay ningún byte distinto del paquete y con 1 en caso contrario. Las diferencias de estado con la
WBI de fábrica van en `diferencias` y se interpretan en
[la auditoría estática](film-pb-1-auditoria-estatica-wbi-20261128.md).

El candidato 4.10 (`3d5d6976…d9e2`) sale con 0, y su DAT se reconstruye idéntico bit a bit con
`build_package_wbi_propio.py --memclr`. En cámara reanudó en negro (`20261128-410-arranque`). El motivo está en
la auditoría estática §3–§4.
