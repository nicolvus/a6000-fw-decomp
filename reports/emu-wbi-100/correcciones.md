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

## C-2 (01-12, MEDIDO por el tema 53): la captura «reanudación normal» NO es de la 4.11

`analysis/camera-dumps/20261128-reanudacion-normal/` es la reanudación de las **09:38 del 4.09** (el 4.10 se
instaló a las 10:34 y el 4.11 a las 19:02; la WBI se volcó a las 19:41). Su anillo no trae `LC start.`, pero
**tampoco es la 4.11**. Los anillos de la **4.11 real y de la 4.12** sí traen `LC start.` —a +126,7/+127,7 y
+58,8/+59,1/+105,3 ms de `Kernel Jump`, **antes** de `ACT_ALL`— y **cero** `0x13`/`SUS_ERROR` en 11,0-74,3 s.

Consecuencia para el criterio 1: la inmunidad de la 4.11 **no** consiste en no entrar en LC, sino en que su
LC entra **antes** de `ACT_ALL`; en los sellados del PC (4.19/4.20) `LC start.` ocurre **1 474-1 675 ms
después** de `ACT_ALL`, y 36,0 ms más tarde llega el factor 19. La diferencia a explicar es, por tanto,
**la fase del LC respecto de ACT_ALL**, y el emulador la reproduce hoy al revés (LC antes de ACT_ALL).
Etiquetas de la captura del 4.09 que hay que reetiquetar: temas 05, 08, 10, 16, 19, 29, 33, 34, 41, 42, 49,
51 y 52 (pendiente `T53-2`).
