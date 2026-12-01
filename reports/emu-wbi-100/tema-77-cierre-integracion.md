# Tema 77 — integración de la oleada del 01-12 en el repo principal

| | |
|---|---|
| Caso | EMU-WBI-100 · lo que el enjambre de subagentes dejó en `nicolvus/a6000-emulador` (commits `b1136b6`, `7dae18f`) y su integración en `a6000-fw-decomp` |
| Fecha | 02-12-2026 |
| Estado | **INTEGRADO**: informes `58`–`76`, scripts y pruebas copiados; pruebas afectadas en verde; criterios 1 y 2 **abiertos** |
| Cámara | **no se ha tocado** (ni SWD, ni USB, ni flasheo) |

## 1. Qué se ha integrado aquí

- Informes `tema-58` … `tema-76` en `reports/emu-wbi-100/`.
- `scripts/wbi/guarda_sello.py`, `scripts/wbi/mmio_region.py`, `scripts/wbi/tabla_criterio1.py`.
- Parches `158-l2x0-ventana-cache-ram.patch` y `159-contador-region.patch` en
  `scripts/emu/maquina/experimental/` (fuera de la pila; `orden.txt` sigue con 24).
- Pruebas `59`, `63`, `74`, `76` y `test_wbi_tabla_criterio1.py`.
- `analysis/emu-wbi-100/tema-61/cadena_lc.py` y `.../tema-63/modelo.py` (los usan las pruebas 59/63).

**No se copian** `test_emu_wbi_65_audita_wbi.py` ni `test_emu_wbi_75_bloque_112.py`: dependen de la versión
extendida de `audita_wbi.py`, que se revirtió a HEAD porque su lista de `avisos` rompe `test_20`. Se quedan en el
repo del emulador, donde esa versión sí vive.

## 2. Correcciones a las premisas del cierre anterior

1. `scripts/gui/build_package_wbi_propio.py --sellada-pc` **existe en este repo** (15 948 B). El cierre anterior
   solo miró el repo del emulador, donde no se copió.
2. Las NAND **4.20** y **4.11 real** no están hechas, pero **se fabrican sin cámara** con
   `scripts/emu/completa.py` (`nand`/`escalera`) y `scripts/emu/instala_paquete_nand.py`, usando los paquetes de
   `build/wbi_propio/` (4.19 y 4.20 ya construidos) y los volcados de `analysis/camera-dumps/` (`20261128-411-bis`,
   `20261130-419-reflash`). Buscar solo en `~/.cache/a6000-emu/t561` fue el error: allí únicamente hay la sintética
   3.21.
3. Las «383 pruebas omitidas» eran del árbol del emulador, sin firmware ni volcados. Aquí los datos están: las
   pruebas afectadas dan **88 pasan / 22 omiten** y las omisiones son dependencias o capturas concretas.

## 3. Verificación ejecutada (solo pruebas afectadas)

```
$ PYTHONPATH=scripts .venv/bin/python -m pytest \
    tests/test_emu_wbi_59_alineacion_ram.py tests/test_emu_wbi_63_modelo_temporal.py \
    tests/test_emu_wbi_74_guarda_sello.py tests/test_emu_wbi_76_contador_mmio.py \
    tests/test_wbi_tabla_criterio1.py tests/test_emu_wbi_20_verificacion.py \
    tests/test_emu_wbi_25_integracion.py tests/test_emu_wbi_28_pila_arranque.py \
    tests/test_emu_wbi_01_submicro_vivo.py tests/test_order.py -q
88 passed, 22 skipped in 1.39s

$ .venv/bin/python -m ruff check --select F,E9 <ficheros nuevos>
All checks passed!
```

- `test_emu_wbi_01` **pasa aquí** (3 pasan, 9 omiten por falta del clon de a6k-emulator). La diferencia
  `qemu/hw/arm/sony_a6000.c` ≠ `hw/arm/sony_a6000.c` no se reproduce en HEAD: solo puede salir si el árbol de
  referencia está poblado y el parche que se compara es la copia con prefijo `qemu/` del repo del emulador.
- `audita_wbi --veredicto` (HEAD) sigue sin romper `test_20`.

## 4. Lo que sigue (criterios 1 y 2)

1. **T56-1**: el 158 no sirve (tema 59). Probar `-icount` (reloj virtual) y medir `entry_resume` con la NAND 4.20.
   Escribir antes la prueba que falla; un parche entra en `orden.txt` solo con medida que lo respalde.
2. **Criterio 1**: fabricar las NAND 4.20 y 4.11 real, arrancar, pasar el humo (`A6000_EMU_HUMO=1`) y anotar
   `LC start.` respecto de `ACT_ALL`; tabla del criterio 1 con las dos.
3. **Criterio 2**: causa del escalón de ~2 s (timeout / lectura NAND / CRC) y 4.21 candidato con
   `build_package_wbi_propio.py --sellada-pc`, demostrado en el emulador. Nada se instala en la cámara.
