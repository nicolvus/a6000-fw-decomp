# G22-ESTADO-ICONOS — evidencia (26-11-2026)

Rama `harness/g22-estadoic2`. Informe de la fila 10: [docs/gui/g22-estado-camara.md](../../../docs/gui/g22-estado-camara.md) (la sección con esta evidencia se integra al cerrar la medida en QEMU).
`viewUnified2.so` de 3.21, md5 `1adc83954cfad8b17ff2e7199090f923` (el de `stage/cam/usr/lib` del arnés).

| Fichero | Qué es |
|---|---|
| `estatico-viewUnified2.txt` | Desensamblado con bytes de: thunk y cuerpo de `ACT_IconBattery::WidgetUpdateSync`, `cast` y los dos `Check_*`, la fábrica `+0x1e7332` y su cadena de constructores, la vtable de `ACT_IconBatteryConverter` con cada slot resuelto por `.rel.plt`, el envoltorio `+0x1b4b10` que acaba en `LayoutableWidgetBase::getModelInfo`, y el lector del jack USB (`+0x170714` con `0x15040010`). Reproducible (capstone + `.dynsym`/`.rel.*` del propio fichero) |
| `sin-medida-qemu.md` | Estado de la medida dinámica: por qué no hay tabla de píxeles todavía |

## Lo que fijan los bytes

1. **El nivel** sale de `getModelInfo("model/POWER", 1, …, filtro {0x107})` clave **`0x10c`** (`mov.w r1,#0x10c` en
   `+0x2756ec`), tras las puertas de info 0 (`0x100 == 2`, `0x102`/`0x104` ciertos, `0x103 ≤ 3`, `0x105 ≠ 0` que además es la
   **carga**). Umbrales del nivel: `cmp r4,#0x14` / `#0x32` / `#0x50` en `+0x275726`/`+0x27572e`/`+0x275736`; sprites
   `0x0205c01b`…`0x0205c01f` (nivel) y `0x0205c023`/`0x0205c024` (carga).
2. **La puerta** de esas consultas es `LayoutableWidgetBase::getModelInfo`: el icono llama a `+0x1b4b10`, que normaliza el
   nombre y hace `b.w` al stub `.plt` cuyo slot `.got 0x49cb10` resuelve ese símbolo. (No pasa por `ViewBase`.)
3. **`Check_ACT_IconBattery` no es una condición**: `+0x2c91d4` son 12 B que saltan al stub de
   `_ZN15ACT_IconBattery4castEPN2ux6wgtsys6WidgetE`; el `cast` compara `[vptr+0x190]` con el `type_info` del módulo. Lo mismo
   `Check_ACT_IconBatteryLevel_C` con el suyo.
4. **La creación** es del cargador de layouts: fábrica `+0x1e7332` (`movw r0,#0x964`; `malloc`; `bl +0x2c9168` → ctor
   `+0x275804`), que es el 8.º virtual de la vtable de `ACT_IconBatteryConverter` (`+0x453880`, slot `+0x4538a4` con
   `R_ARM_RELATIVE` → `0x1e7333`; `type_info` `+0x4538a8`, nombre `24ACT_IconBatteryConverter`).
5. **El jack USB** se mira con `getInputEventStatus(0x15040010)` (literales `+0x17083c`, `+0x1708cc`, `+0x171a7c`; par
   `{0x07000001, 0x15040010}` en `.data` `0x4a2bd8`/`0x4a2bdc`) y la función `+0x170714` **devuelve un índice** para un
   `execCheck`: decide, no dibuja.
