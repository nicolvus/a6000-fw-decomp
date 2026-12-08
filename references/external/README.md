# Repositorios externos de consulta

Clones de terceros usados para contrastar el arnés, el CFW, los módulos y el
revelado. **No se versionan** (tamaño y licencias); este índice sí. Para
crearlos o actualizarlos:

```sh
sh scripts/agent/pull_external_repos.sh
```

Auditoría completa, con evidencia y límites:
[`docs/capture/e26-r90-repos-externos.md`](../../docs/capture/e26-r90-repos-externos.md).
Delta del 07-12-2026 y repos nuevos:
[`docs/capture/e26-r94-repos-estrella-delta.md`](../../docs/capture/e26-r94-repos-estrella-delta.md).
Segunda lectura, comparando qué es nuevo frente a nuestros informes:
[`docs/capture/e26-r91-comparativa-informes-externos.md`](../../docs/capture/e26-r91-comparativa-informes-externos.md).

| Repo | Commit auditado | Licencia | Papel | Veredicto |
|---|---|---|---|---|
| [RafalB82/sony-a6000-re](https://github.com/RafalB82/sony-a6000-re) | `c5b3687` (2026-11-25) | MIT | Notas A6000, DFE/REGULUS, manual de servicio, validación externa del obturador | **Aprovechable**: importar los 83 nombres DFE y contrastar el mapa de bloques; el resto es síntesis de nuestros informes |
| [voxivoid/a6000-qemu](https://github.com/voxivoid/a6000-qemu) | `62cf3bc` (2026-11-27) | GPL-2.0 | Emulador completo A6000 (QEMU 10.1), ISP gamma/matriz, menú y look RAM-only | **Alto valor**: el gamma ISP `0xF3215300` y la matriz `0xF321550C` están verificados en hardware; no copiar código al repo MIT |
| [Kagander/a6k-emulator](https://github.com/Kagander/a6k-emulator) | `28455f9` (2026-11-29) | GPL-2.0 | Emulador A6000 con captura real, JPEG, reproducción, audio y port web | **Alto valor para el arnés**: compila, provisiona con nuestro volcado y captura un JPEG 6000×4000; usar como herramienta externa |
| [ivica00/bionz-x-research](https://github.com/ivica00/bionz-x-research) | `0e71269` (2026-11-29) | MIT | Emuladores A6000/A6400/a6700, NAND sintética sin cámara, catálogo ISP, LUT/film sims, corpus `avcam-map` A6400 | **Alto valor**: `emulators/a6000` arranca 3.21 sin volcado; 2947 tests con un solo error (`tkinter` ausente) y 357 skipped |
| [Oein/a5000-cfw](https://github.com/Oein/a5000-cfw) | `3154442` (2026-11-22) | sin licencia | CFW A5000, inyección ptrace en `im.elf`, RE de display/SDCom/WBI/recuperación | **Alto valor estratégico, solo ideas**: host compilado/ejecutado y emulador QEMU 10.1 compilado (`sony-a5000`); `__libc_dlopen_mode` coincide con nuestra libc; no se puede copiar |
| [NCWU2017/sony-a6000-film-studio](https://github.com/NCWU2017/sony-a6000-film-studio) | `8f31965` (2026-09-19) | PolyForm NC | Pipeline de una app PMCA de 15 looks para A6000 | **Referencia, no código**: build local reproducible (FIT=0, BUILD=0, 684 firmadas), pero NC y sin fuente de la app |
| [bonyback1/sony-pmca-ricoh-mod](https://github.com/bonyback1/sony-pmca-ricoh-mod) | `f3b6645` (2026-11-28) | Apache-2.0 | App PMCA que usa `CameraEx` (gamma/matriz/WB) con 5 looks Ricoh | **Aprovechable con cuidado**: API presente en la 3.21, testbench tier 5 9/9; reemplaza la app de Sony y el APK es derivado |
| [masterflai/pmca-re-reloaded](https://github.com/masterflai/pmca-re-reloaded) | `cd0830e` (2026-12-07) | MIT | Toolkit Rust: `Backup.bin`, nombres `BKID_`, WBI1, KikiLog, sonda senser | **Alto en herramientas** (R94 §2.3) |
| [hyxieshi/a6100-pp](https://github.com/hyxieshi/a6100-pp) | `fe13f08` (2026-11-20) | MIT | PP en A6100: `st_value` de `CautionConfig.so` + `poke` en `/proc/PID/mem` | **Solo método y lección de ladrillo** (R94 §2.4) |
| [CliffVale/sony-a6000-firmware-research](https://github.com/CliffVale/sony-a6000-firmware-research) | `d400f91` (2026-09-16) | MIT | Volcado `nflasha` por updatershell y mapa de regiones | **Bajo**: ya lo tenemos |

## Límites

- Los clones son **copias locales de lectura**; no se distribuyen en Git.
- `scripts/knowledge/index_docs.py` excluye `references/external/` del índice de conocimiento:
  son consulta, no conocimiento propio, y tienen licencias distintas.
- `a6k-emulator` y `a6000-qemu` son GPL-2.0; `a5000-cfw` no declara licencia.
  No se copia código de ellos a este repositorio MIT.
- Los APK de Ricoh/Film Studio no se guardan aquí; se verificaron por SHA-256
  y firma V1, pero no se instalaron en la cámara.
- Los commits son los auditados el 28-11-2026; el script actualiza a HEAD.
