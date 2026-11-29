# DFE CXD90027GF — nombres y verificación (E26-R90-DFE)

Los 83 nombres de `dfe-names.txt` vienen de
[`RafalB82/sony-a6000-re`](https://github.com/RafalB82/sony-a6000-re)
(MIT, `docs/en/05-dfe.md` y `data/dfe-names.txt`). Se copian aquí solo los
identificadores y el mapa de bloques, no código del repositorio externo.

## Cargar y aplicar en Ghidra

`dfe.bin` es un blob ARM little-endian v7 sin cabecera, cargado en
`0x01000000` (el literal de `0x20` vale `0x01005870`).

```sh
export JAVA_HOME=/home/nicolas/.local/opt/jdk
export PATH="$JAVA_HOME/bin:$PATH"
tools/providers/ghidra_12.1.4_PUBLIC/support/analyzeHeadless \
  analysis/ghidra a6000-dfe \
  -import firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev/nflasha15_unpacked_unpacked/dfe/dfe.bin \
  -processor ARM:LE:32:v7 -loader BinaryLoader -loader-baseAddr 0x01000000 \
  -scriptPath analysis/ghidra \
  -postScript ApplyDfeNames.java analysis/dfe/dfe-names.txt \
  reports/evidence/e26-r90-dfe/ghidra-names.json
```

Resultado medido el 28-11-2026:

```json
{"sha256":"fc4e314db24a72d584bd8795bd8f1144b003c97c390cb143d09b840b38bf9fcd","applied":83,"created":1,"missing":0}
```

El `.rep` de Ghidra está ignorado por Git; el `.gpr` se recrea con el comando
anterior. La verificación reproducible sin Ghidra está en
`tests/test_e26_r90_dfe.py`.

## Mapa contrastado

- Carga: `0x01000000`; vector 0 `LDR PC,[PC,#0x18]`; literal `0x20` = `0x01005870`.
- ZPD `0x01010000`, SSG `0x01080020`, DFECAM0–5 `0x010A0108`…`0x010CF000`,
  DFELINK `0x010F0000`, búfer de log `0x0102D000` (literal en `0x01005CE4`).
- Cadenas de diagnóstico presentes: `Hello Regulus: apl_zpd_af_det`, `>>> ICache`,
  `>>> DCache`, `Simulation Finished`, `ZPD`, `DFECAM`, `DFELINK`.
- La copia embebida en `av-cam.bin` en `0xA67F00` es byte a byte idéntica al
  `dfe.bin` suelto; cuál de las dos carga el SoC sigue sin establecerse.
