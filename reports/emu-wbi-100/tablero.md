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
| 1 | Sub-micro: protocolo slot A/B y modelo vivo | t01-submicro | lanzado | — | decodificar tramas y modelar respuestas |
| 2 | Batería inteligente IB (NP-FW50) | t02-bateria | lanzado | — | campos de `upm.data` + efecto en `upm` |
| 3 | Térmicos (`box`/`ib`, `heat_alert*`) | t03-termicos | lanzado | — | origen del dato y del factor 19 |
| 4 | Factores de apagado (0x13, 0x1d, aviso «calentamiento») | t04-factores | lanzado | — | tabla completa mensaje→factor→acción |
| 5 | Reanudación de `upm` (`k_upm_resume`, handlers) | t05-upm-resume | lanzado | — | por qué `check 0x1` inactiva la app |
| 6 | Backup (RAM `0x82EC0000`, propiedades, persistencia) | t06-backup | lanzado | — | formato, checksum, viaje al NAND |
| 9 | Diff global de RAM PC vs cámara | t09-diff-ram | lanzado | — | clasificar cada página distinta |
| 10 | Relojes y contadores (RTC, timetags) | t10-relojes | lanzado | — | ¿explica el fallo una diferencia de tiempo? |
| 11 | `.data/.bss` de todos los módulos | t11-modulos | lanzado | — | qué proviene de hardware vivo |
| 12 | Userland (`im.elf`, `libObj`, `av-cam`) | t12-userland | lanzado | — | qué estado de userland inicia el apagado |

## Oleada 2 (10 agentes en paralelo)

| # | Tema | Agente | Estado | Evidencia | Siguiente paso |
|---|------|--------|--------|-----------|----------------|
| 7 | Loader3/Loader2 fieles (LED, `Kernel Jump`) | t07-loader3 | lanzado | — | sustituto idéntico al real |
| 8 | Boottime/klog y diff cámara vs emulador | t08-boottime | lanzado | — | `EV OFF` visible en el emulador |
| 13 | Contexto CPU/periféricos al reanudar (GIC, CP15, VFP) | t13-contexto-cpu | lanzado | — | auditar el resto de registros |
| 14 | NAND, FTL, MuMin, particiones y errores | t14-nand | lanzado | — | fallar igual ante los mismos datos |
| 15 | Escalera BIS, `ssboot`, LDEC/DMAC | t15-escalera | lanzado | — | reproducir la WBI byte a byte |
| 16 | Alimentación y PMIC (p0.10, KEY_L, off data) | t16-pmic | lanzado | — | modelo de micro/PMIC por estado |
| 17 | Entrada y sensores (acelerómetro, SD, objetivo…) | t17-sensores | lanzado | — | qué puede generar factor/caution |
| 18 | USB y Darwin (FM3, `0x1063`) | t18-usb-darwin | lanzado | — | fallar igual en la instalación |
| 19 | Estrictez e instrumentación (`SUS_ERROR`, WDT) | t19-estrictez | lanzado | — | trazas de `add_off_factor` |
| 20 | Verificación y regresión (harness cámara vs emulador) | t20-verificacion | lanzado | — | extender `audita_wbi` + tests |

## Registro de oleadas

- **Oleada 1** (abierta): 20 temas repartidos en dos tandas de 10 por recursos (12 núcleos, ~6 GB).
  Verificación del orquestador pendiente de los informes.
