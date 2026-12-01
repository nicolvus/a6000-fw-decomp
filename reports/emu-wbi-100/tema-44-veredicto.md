# TEMA 44 — Criterio 3 cerrado: `--veredicto` en 0 y la pila de `orden.txt`

EMU-WBI-100 · 01-12-2026 · sin cámara.

```sh
.venv/bin/python scripts/wbi/audita_wbi.py --veredicto --json /tmp/v.json
#  0 = nada pendiente · 1 = queda casilla DIF o la pila no aplica · 2 = no se pudo auditar
```

Integra el diff del tema 35 (`gic_save` → `GIC (enable[5])`, matriz alineada, 4.16 en una entrada, `cp_backup` =
sesión, BIS sin ocultar capturas). `pila_maquina()` lee `maquina/orden.txt` y aplica con
`--fuzz=0`; un parche no listado, sin fichero o con hunk rechazado tumba el veredicto, como `montar.sh`.

## Matriz (MEDIDO)

```
comprobación                        4.11            4.13            4.16            4.19            4.20
estático                              OK        SIN-WBI1        ESPERADA              OK              OK
boottime (cámara)                     OK              OK              OK              OK              OK
klog (cámara)                         OK              OK       SIN-DATOS              OK              OK
emulador                 SIN-CONTRAPARTE SIN-CONTRAPARTE SIN-CONTRAPARTE SIN-CONTRAPARTE SIN-CONTRAPARTE

SIN DIFERENCIAS NO EXPLICADAS: 0 diferencias sin explicar de 20 casillas
parches de máquina sobre a6k-emulator 28455f9: aplican limpios (orden de orden.txt, 22 parches)
```

Contraparte 4.20 (`--emulador …/ag20/verificacion-t20/emu`): 0 de 5.

## Casillas explicadas

| casilla | diferencia | evidencia |
|---|---|---|
| 4.16 estático | ACTLR 0x0, PRRR 0xff0a81a8, TTBR0/1 NOS | DEFECTUOSO: `fallos_cpu`, §5b |
| 4.20 boottime (emulador) | cadena CAM-418 0/5 | `bt.bin`: 0 `EV OFF`; cámara 39 |
| 4.20 klog | 5× `UDIF: resume start/end: b-252` | no es el fallo: 2 reanudaciones vs 1 |

Salida **0**. Un parche fuera de `orden.txt` tumba el veredicto (medido con el `138`, ya ausente). `klog (cámara)`
4.16 = SIN-DATOS. Pruebas 12+6+7 verdes.
