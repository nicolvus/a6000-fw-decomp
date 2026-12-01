# EMU-WBI-100 — correcciones del orquestador

Verificaciones propias sobre los informes de los agentes, con la evidencia.

## C-1 (30-11, VERIFICADO EN BYTES por el orquestador): tabla de factores de `libObj.so`

Los informes de los temas 12 y 17 dan el mapa de ids desplazado (`0x13`=`OFF_BY_IM_THERMAL`,
`0x1d`=`OFF_BY_CEC_STB`). **Es incorrecto.** La tabla `{u32 id, u32 índice, char* nombre}` está dos veces
en `libObj.so` (sha256 `8e8a937a…`), en offsets de fichero `0xfcc1a0` y `0xfcc350` (VA `0xfd41a0`,
`0xfd4350`; el primer `PT_LOAD` tiene VA==offset, el segundo desplaza 0x8000). Leída entrada a entrada:

| id | nombre | id | nombre | id | nombre |
|----|--------|----|--------|----|--------|
| 5 | `OFF_BY_UNKNOWN` | 18 | `OFF_BY_IM_THERMAL` | 30 | `OFF_BY_SYSTEM_ERR` |
| 6 | `OFF_BY_NOTHING` | **19** | **`OFF_BY_BOX_THERMAL`** | 31 | `OFF_BY_BATT_DEAD` |
| 7 | `OFF_BY_KEY` | 20 | `OFF_BY_SALVAGE` | 32 | `OFF_BY_BATT_OVERCURRENT` |
| 8 | `OFF_BY_APO1` | 21 | `OFF_BY_MECH_ERR` | 33 | `OFF_BY_5060_CHANGE` |
| 9 | `OFF_BY_APO2` | 22 | `OFF_BY_FACTORY` | 34 | `OFF_BY_CHARGE_MOTOR_THERMAL` |
| 10 | `OFF_BY_CEC_STB` | 23 | `OFF_BY_BATT_END` | 35 | `OFF_BY_USBJ` |
| 11 | `OFF_BY_LANC` | 24 | `OFF_BY_BATT_END_FAKE` | 36 | `OFF_BY_PCAPP_VIA_JET` |
| 12 | `OFF_BY_SETTING_RESET` | 25 | `OFF_BY_LENS_ERR` | 37 | `OFF_BY_PCAPP_VIA_WIFI` |
| 13 | `OFF_BY_UPDATE` | 26 | `OFF_BY_USBJ_POWER_TACT` | 38 | `OFF_BY_PCAPP_VIA_USB` |
| 15 | `OFF_BY_BATT_THERMAL` | 27 | `OFF_BY_USBJ_POWER_SLIDE` | 39 | `OFF_BY_BIS` |
| 16 | `OFF_BY_BATT_INVALID` | 28 | `OFF_BY_USBJ_PLAY` | 40 | `OFF_BY_UM` |
| 17 | `OFF_BY_AC_INVALID` | **29** | **`OFF_BY_MEDIA_THERMAL`** | 41 | `OFF_BY_DVMODE_CHANGE` |

Sin id 14. Coincide con `analysis/emu-wbi-100/factores_apagado.json` (tema 4) y con el nombre
`OFF_BY_BOX_THERMAL` de `testSetCautionOffFactor`. Por tanto, en CAM-418: **`0x13` = 19 = aviso térmico
de caja** y **`0x1d` = 29 = térmico de media**. Los informes 12 y 17 quedan corregidos por esta nota.

Comando de reproducción: leer los 36×12 B en `0xfcc1a0` y resolver cada `char*` con la tabla de `PT_LOAD`.
