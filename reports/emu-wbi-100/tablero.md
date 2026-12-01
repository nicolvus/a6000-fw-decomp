# EMU-WBI-100 — tablero del orquestador

Objetivo: que el emulador selle una WBI1 idéntica a la de la cámara y la reanude con el mismo
comportamiento y la misma exigencia (caso CAM-418: 4.20 sellado en el PC se apaga a ~20 s con
`add_off_factor: 0x13` → `check 0x1` → `0x1d` → `SUS_ERROR`; la 4.11 genuina no).

Brief de los agentes: `reports/emu-wbi-100/BRIEF.md`. Informes por tema: `reports/emu-wbi-100/tema-NN-*.md`.

## Criterio de éxito (comprobación del orquestador)

1. Emulador: WBI 4.20 sellada en el PC → `add_off_factor: 0x13` tras `ACT_ALL` + `SUS_ERROR`; WBI 4.11
   genuina de la cámara → no.
2. Causa exacta identificada y corregida (sellado o modelo): 4.20' reanuda en el emulador sin ese apagado.
3. `audita_wbi` extendido: 0 diferencias no explicadas (salvo punteros/heap justificados).
4. Cada hueco documentado: informe, `docs/PENDIENTES.md`, tests, commit.

## Oleada 1 (10 agentes en paralelo)

| # | Tema | Agente | Estado | Evidencia | Siguiente paso |
|---|------|--------|--------|-----------|----------------|
| 1 | Sub-micro: protocolo slot A/B y modelo vivo | t01-submicro | CERRADO PARCIAL: tramas decodificadas, modelo vivo (11), 12 tests. Falta medir en QEMU (RAM) | informe 01 | `EMU-WBI-01-MEDIR`: diff de upm.data con el parche |
| 2 | Batería inteligente IB (NP-FW50) | t02-bateria | CERRADO CON LÍMITE: la batería NO es el disparador; el emulador ya entrega el marco de la cámara (medido) | informe 02 + 12 | `EMU-WBI-02-0x0CC` (id de pack 0x0913 vs 0x0713) |
| 3 | Térmicos (`box`/`ib`, `heat_alert*`) | t03-termicos | CERRADO PARCIAL: origen = trama slot A +0x3a/+0x3e; 19 = aviso de caja | informe 03 + 13 | `EMU-WBI-03-A`: escala de códigos y dos temperaturas |
| 4 | Factores de apagado (0x13, 0x1d, aviso «calentamiento») | t04-factores | CERRADO (tabla): 19 BOX_THERMAL y 29 MEDIA_THERMAL, verificados en bytes por el orquestador | informe 04 + `correcciones.md` | interfaz: falta el texto del aviso |
| 5 | Reanudación de `upm` (`k_upm_resume`, handlers) | t05-upm-resume | CERRADO PARCIAL: 14 lecturas de Backup y grafo completos; `check 0x1` = defecto de Sony (nodo único) | informe 05 + 15 | `EMU-WBI-05-A`: dueño de 0x920168 |
| 6 | Backup (RAM `0x82EC0000`, propiedades, persistencia) | t06-backup | CERRADO: NO persiste el factor; 4.11 y 4.20 arrancan con la misma Backup | informe 06 + 16 | `EMU-WBI-06-BK` (ck en fase, bloque 0x28000x) |
| 9 | Diff global de RAM PC vs cámara | t09-diff-ram | CERRADO: 11 082 páginas distintas en 44 clases, 0 sin explicar | informe 09 + `diff_ram.py` | 4 palabras de estado de upm → tema 23 |
| 10 | Relojes y contadores (RTC, timetags) | t10-relojes | CERRADO (negativo): ningún reloj ni timetag dispara el factor | informe 10 | — |
| 11 | `.data/.bss` de todos los módulos | t11-modulos | CERRADO: 1612 palabras en 37 módulos, 0 fuera de las 3 zonas; `nand_devinfo` corregido | informe 11 + 111 | `EMU-WBI-11-UIPC` → tema 24 |
| 12 | Userland (`im.elf`, `libObj`, `av-cam`) | t12-userland | CERRADO PARCIAL: el bloque añadido de la 4.20 viaja (26 páginas) pero no origina el 0x13; parche 112 pendiente de rehacer | informe 12 | rehacer `112-*.patch` (se perdió) |

## Oleada 2 (10 agentes en paralelo)

| # | Tema | Agente | Estado | Evidencia | Siguiente paso |
|---|------|--------|--------|-----------|----------------|
| 7 | Loader3/Loader2 fieles (LED, `Kernel Jump`) | t07-loader3 | CERRADO PARCIAL: anillo WCUN, 7 líneas `L:`, Backup 0x510020 y LED reales (parche 17) | informe 07 | pasada de integración con RAM; `T07-KEY` |
| 8 | Boottime/klog y diff cámara vs emulador | t08-boottime | CERRADO PARCIAL: `diff_boottime.py` (25 tests) y punto exacto de divergencia; el anillo del emulador se borra al saltar de etapa | informe 08 + `analysis/emu-wbi-100/tema-08` | `ARNES-BOOTTIME` → tema 21 |
| 13 | Contexto CPU/periféricos al reanudar (GIC, CP15, VFP) | t13-contexto-cpu | CERRADO PARCIAL: 13 palabras de CP15 idénticas; GIC difiere en enable[5] (LDEC/NANDC) | informe 13 + 113 | `EMU-WBI-13-GIC` → tema 22 |
| 14 | NAND, FTL, MuMin, particiones y errores | t14-nand | CERRADO CON LÍMITE: 30 particiones, 2 BUG(), `/setting` ya con la geometría de la cámara | informe 14 + 114 | `EMU-WBI-14-NAND` → tema 27 |
| 15 | Escalera BIS, `ssboot`, LDEC/DMAC | t15-escalera | CERRADO PARCIAL: compresor de bloques enteros (970 longitudes exactas), 141/200 registros | informe 15 + 115 | `EMU-WBI-15-COMP` |
| 16 | Alimentación y PMIC (p0.10, KEY_L, off data) | t16-pmic | CERRADO PARCIAL: modelo por estado y `L: check POWER[...]` idéntico en frío (11 tests) | informe 16 + 116 | `EMU-WBI-16-TEMPLADO` |
| 17 | Entrada y sensores (acelerómetro, SD, objetivo…) | t17-sensores | CERRADO PARCIAL: inventario completo y CEC modelado (117); su mapa de ids quedó corregido | informe 17 + 117 | `EMU-WBI-17-IDS` CERRADO por `correcciones.md` |
| 18 | USB y Darwin (FM3, `0x1063`) | t18-usb-darwin | CERRADO PARCIAL: causa medida del `0x1063` (Darwin no pasa a Upd) y del `0x1043` (/setting lleno) | informe 18 + 118 | `EMU-WBI-18-USB` |
| 19 | Estrictez e instrumentación (`SUS_ERROR`, WDT) | t19-estrictez | CERRADO PARCIAL: 12 permisividades inventariadas, trazas y veredicto (119, 10 tests) | informe 19 + 119 | `EMU-WBI-19-ESTRICTO` |
| 20 | Verificación y regresión (harness cámara vs emulador) | t20-verificacion | CERRADO: `audita_wbi --veredicto` con matriz de capturas y verificador de la pila (12 tests) | informe 20 | `EMU-WBI-20-CI` |

## Registro de oleadas

- **Oleada 1** (abierta): 20 temas repartidos en dos tandas de 10 por recursos (12 núcleos, ~6 GB).
  Verificación del orquestador pendiente de los informes.

## Oleada 2 (abierta, 30-11 noche)

| # | Tema | Agente | Estado | Evidencia | Siguiente paso |
|---|------|--------|--------|-----------|----------------|
| 21 | Anillo de boottime que sobrevive al salto de etapa | t21-aro-boottime | en curso | `ARNES-BOOTTIME` | parche 121 + comparación normalizada |
| 22 | GIC: LDEC/NANDC enmascaradas al suspender | t22-gic | en curso | `EMU-WBI-13-GIC` | parche 122 + IRQ pendiente tras resume |
| 23 | Las 4 palabras de estado de `upm` (g_bf/g_ps) | t23-gbf-estado | en curso | `EMU-WBI-09-UPM4` | parche 123 + primer encadenado medido |
| 24 | Mapa de memoria: pool `osal_uipc` (0x4d000000 vs 0x40a80000) | t24-mapa-memoria | en curso | `EMU-WBI-11-UIPC` | parche 124 + punteros al sitio |
| 25 | Integración de la pila de parches | t25-integracion | en curso | 119 no aplica sobre la pila | orden determinista + test |
| 26 | Bloque MMIO `0xF2A01000` sin decodificar | t26-bloque-f2a | en curso | `EMU-19-B` | parche 126 |
| 27 | Huecos de NAND (fábrica, PMHOME, −65537) | t27-nand-huecos | en curso | `EMU-WBI-14-NAND` | parche 127 |

## Cierre de la oleada 1

Commit `e3723a33` (subido a `origin/main`): 20 informes, 14 parches de máquina, 20 ficheros de test,
`diff_boottime.py`, `diff_ram.py`, `audita_wbi.py` extendido, filas nuevas en `docs/PENDIENTES.md`.

## Oleada 3 (01-12, cerrada)

La sesión de orquestación murió a las 13:03 con 19 informes (tema-58 … tema-76) y dos parches sin integrar.
Cierre en tema-77-cierre-integracion.md:

- 158-l2x0-ventana-cache-ram.patch queda en maquina/experimental/ (el tema 59 mide que la página compartida pasa
  por subpágina: no quita el coste); la pila sigue en 24 parches.
- Pruebas nuevas (59, 63, 74, 76 y la tabla del criterio 1): en verde en este repo. test_65 y test_75 no se copian:
  dependen de la versión extendida de audita_wbi.py, revertida a HEAD porque su lista de avisos rompe test_20.
- audita_wbi --veredicto (HEAD): 0 diferencias sin explicar; la pila sigue en 24 parches.
- Premisas corregidas: scripts/gui/build_package_wbi_propio.py --sellada-pc existe aquí; las NAND 4.20/4.11 se
  fabrican con completa.py + instala_paquete_nand.py (la búsqueda anterior solo miró t561).
