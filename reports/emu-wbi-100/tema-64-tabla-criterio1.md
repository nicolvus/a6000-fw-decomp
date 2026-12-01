# Tema 64 — La tabla del criterio 1, automatizada: qué sellado reproduce la cadena y por qué hoy la 4.11 también

| | |
|---|---|
| Caso | EMU-WBI-100 / CAM-418 · **estático sobre datos ya en el repo** (sin QEMU, sin compilar, sin cámara) |
| Fecha | 01-12-2026 |
| Encargo | T55-1 (mitad estática): la tabla del criterio 1 y **por qué hoy la 4.11 real también reproduce** en el emulador |
| Estado | **TABLA HECHA Y AUTOMATIZADA**: 5 filas, 60 celdas (30 de tiempos + 30 de cadena), 57 MEDIDAS y 3 PENDIENTES; veredicto **NO CUMPLIDO** con las celdas que deciden **medidas** (no por falta de datos) |
| Runner | `arnes/scripts/wbi/tabla_criterio1.py` (tabla + verificador, 4 modos) |
| Test | `arnes/tests/test_wbi_tabla_criterio1.py` — **12 casos, `12 passed in 0,07 s`**, sin firmware ni QEMU |
| Cámara | **no se ha tocado**. Sin commits, sin `orden.txt`, sin `tablero.md`, sin `docs/PENDIENTES.md` |
| Datos | `analysis/emu-wbi-100/tema-53/{hitos.csv,propias.md}`, `tema-08/diff-camara-411-vs-419.txt`, `tema-21`/`tema-31`/`tema-34` (klog y anillo en texto), `reports/emu-wbi-100/tema-55-despacho.md` §4 |

Etiquetas: **MEDIDO** (leído hoy en un fichero del repo, con ruta) · **MEDIDO (artefacto)** (medido por el tema 53
sobre anillos que **hoy no están en disco**, con su artefacto versionado) · **INFERIDO** · **HIPÓTESIS**.

---

## 0. Respuesta corta

1. **La tabla del criterio 1 está compuesta y se regenera con un comando.** Cinco filas (4.20/4.19/4.11 de la
   cámara y 4.20/4.11 del arnés), doce celdas cada una (seis de tiempos y seis de cadena), y **cada celda
   marcada MEDIDA o PENDIENTE con su
   fichero de origen**. `python3 arnes/scripts/wbi/tabla_criterio1.py`.
2. **La mitad de la cámara se cumple, y está MEDIDA**: 4.20 → `0x13` en 4 962,722 ms, `by check: 0x1` 4 ms
   después, `0x1d` en 5 790,302 y `SUS_ERROR` en 5 790,333 (**cadena sí**); 4.11 real → **ninguna** de las
   cuatro marcas en una ventana que llega a 13 815,5 ms (**cadena no**). 4.19 se comporta como la 4.20.
3. **La mitad del arnés falla**: con 4.20 la cadena sale (esperado) y **con la 4.11 real también** (no
   esperado). `--verifica` sale **1** = criterio NO cumplido, y no es un «no se sabe»: la fila que falla está
   MEDIDA, no PENDIENTE.
4. **Por qué hoy la 4.11 también reproduce: dos cosas, ninguna del sellado.**
   (a) **La fase**: en el arnés el `LC start.` entra **antes** de `ACT_ALL` con las dos WBI (−1 092,2 y
   −1 369,9 ms) mientras que la cámara con sello del PC lo hace **después** (+1 474,0 ms). (b) **La ventana**:
   en el arnés el `0x13` llega **146,4 / 182,9 ms** después del `LC start.`, cuatro o cinco veces la latencia de
   la cámara (36,13 ms), porque la reanudación del arnés dura **87-266 ms** (medido en las tres klogs del repo)
   frente a **13,0-13,2 ms** de la cámara. Con esa ventana abierta, **cualquier** WBI fiel encadena.
5. **El sellado no puede decidir**: la reanudación de la cámara es `RMEM#0` con 4.11 y con 4.19 (MEDIDO en
   `tema-08/diff-camara-411-vs-419.txt`) y el tema 51 §1 lo mide igual en la 4.20 ⇒ el sub-micro arranca sin
   medida en las tres y no hay estado sellado que separe «dispara» de «no dispara».
6. **Lo que falta para cerrar T55-1 no es un dato, es una máquina**: que el `0x13` no llegue dentro de la
   ventana en la 4.11 (reanudación a ~13 ms) **y** que la 4.20 siga encadenando (retardo de ~2 s del sello del
   PC, tema 62). Hoy no se puede medir sin QEMU ni sin los árboles `~/.cache/a6000-emu/ag5x` (borrados).

---

## 1. Qué se considera MEDIDA y qué PENDIENTE (la regla que hace útil la tabla)

Una celda sólo lleva **MEDIDA** si hay una marca fechada, o una **ausencia dentro de una ventana que cubre el
ancla + 500 ms** (la ventana del ciclo de medida del modelo `151`, tema 51 §2). Todo lo demás es **PENDIENTE**,
aunque el volcado exista:

| caso | etiqueta | por qué |
|---|---|---|
| `LC start.` presente con su `t` | MEDIDA | marca fechada en el anillo |
| `LC start.` presente en un volcado de texto (sin `t`) | MEDIDA (presencia) | el orden se mide; el instante no (`PENDIENTE` en las columnas de tiempo) |
| `0x13` ausente y el volcado llega a `LC`+13 815 ms | MEDIDA = no | la ventana cubre de sobra el ciclo de medida |
| `0x13` ausente y el volcado se corta antes de `LC`+500 ms | **PENDIENTE** | «no aparece» ≠ «no llegamos a mirar» |
| anillo del arnés borrado, pero su fila está en una tabla del informe 55 | MEDIDA (informe) | se cita el informe; la fuente lo dice |
| `by check: 0x1` sin columna en el informe 55 | MEDIDA (informe, prosa) | §4 lo afirma para las filas 4-5 con esas palabras |

El runner aplica las seis reglas y **no** rellena huecos con inferencias. La reproducción de la tabla, si
aparecen los volcados, es automática: primero el anillo `.bin`, luego la klog, luego los artefactos del tema 53
y sólo al final la tabla del informe (ver `--fuentes`).

---

## 2. La tabla (salida literal del runner)

`python3 arnes/scripts/wbi/tabla_criterio1.py` — 01-12-2026, en este árbol:

**Tiempos del anillo (ms de invitado)**

| # | sello | máquina | ACT_ALL | LC start. | LC − ACT_ALL | 0x13 | 0x13 − LC | ventana del volcado |
|---|---|---|---|---|---|---|---|---|
| 1 | 4.20 | camara | 3 452,633 MEDIDA | 4 926,595 MEDIDA | 1 473,962 MEDIDA | 4 962,722 MEDIDA | 36,127 MEDIDA | 359,983 → 13 825,225 MEDIDA |
| 2 | 4.19 | camara | 3 451,573 MEDIDA | 4 933,488 MEDIDA | 1 481,915 MEDIDA | 4 969,600 MEDIDA | 36,112 MEDIDA | 367,281 → 13 802,260 MEDIDA |
| 3 | 4.11 | camara | 3 979,902 MEDIDA | 3 053,755 MEDIDA | −926,147 MEDIDA | no MEDIDA | PENDIENTE | 371,500 → 13 815,500 MEDIDA |
| 4 | 4.20 | arnes | 4 392,706 MEDIDA | 3 300,506 MEDIDA | −1 092,200 MEDIDA | sí MEDIDA | 146,400 MEDIDA | PENDIENTE |
| 5 | 4.11 | arnes | 4 565,463 MEDIDA | 3 195,563 MEDIDA | −1 369,900 MEDIDA | sí MEDIDA | 182,900 MEDIDA | PENDIENTE |

**Cadena de CAM-418 y camino de despacho**

| # | sello | máquina | camino del despacho de la fila 0x41 | 0x13 | by check 0x1 | 0x1d | SUS_ERROR | cadena | ¿lo esperado? |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 4.20 | camara | activación de la app MEDIDA | 4 962,722 MEDIDA | sí MEDIDA | sí MEDIDA | sí MEDIDA | sí MEDIDA | sí |
| 2 | 4.19 | camara | activación de la app MEDIDA | 4 969,600 MEDIDA | sí MEDIDA | sí MEDIDA | sí MEDIDA | sí MEDIDA | sí |
| 3 | 4.11 | camara | reanudación de PM MEDIDA | no MEDIDA | no MEDIDA | no MEDIDA | no MEDIDA | no MEDIDA | sí |
| 4 | 4.20 | arnes | reanudación de PM MEDIDA | sí MEDIDA | sí MEDIDA | sí MEDIDA | sí MEDIDA | sí MEDIDA | sí |
| 5 | 4.11 | arnes | reanudación de PM MEDIDA | sí MEDIDA | sí MEDIDA | sí MEDIDA | sí MEDIDA | sí MEDIDA | **NO** |

**Duración de la reanudación** (`entry_resume` → `liro resume complete`)

| de dónde | sello | entrada (ms) | fin (ms) | duración (ms) | fuente |
|---|---|---|---|---|---|
| tema 21 | 4.19 | 6 848,962 | 7 008,633 | **159,671** | `analysis/emu-wbi-100/tema-21/emulador-20261130-419-corregido/klog.txt` |
| tema 31 | 4.19 | 3 298,875 | 3 386,168 | **87,293** | `analysis/emu-wbi-100/tema-31/klog-final.txt` |
| tema 34 | 4.19 | 7 511,014 | 7 777,203 | **266,189** | `analysis/emu-wbi-100/tema-34/klog.txt` |
| cámara | 4.20 (PC) | — | — | **13,2** (informe 55 §2) | PENDIENTE: falta su `kl.txt` |
| cámara | 4.19 (PC) | — | — | **13,2** (informe 55 §2) | PENDIENTE: falta su `kl.txt` |
| cámara | 4.11 real | — | — | **13,0** (informe 55 §2) | PENDIENTE: falta su `kl.txt` |

**Controles (no son el criterio)**

| # | sello | máquina | camino del despacho de la fila 0x41 | 0x13 | by check 0x1 | 0x1d | SUS_ERROR | cadena | ¿lo esperado? |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 4.19 | arnes | reanudación de PM MEDIDA | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | — |
| 2 | 4.19 | arnes | reanudación de PM MEDIDA | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | — |
| 3 | 4.12 | camara | reanudación de PM MEDIDA | no MEDIDA | no MEDIDA | no MEDIDA | no MEDIDA | no MEDIDA | — |

Las **3 PENDIENTES** de la tabla del criterio no son un descuido: (i) `0x13 − LC` de la 4.11 de la cámara no
existe porque no hay `0x13`; (ii)-(iii) la ventana del volcado de las dos corridas del arnés no está en el
informe 55 §4 (los anillos `r420e`/`r411` se borraron con el árbol).

Las celdas de las filas 4-5 salen de `reports/emu-wbi-100/tema-55-despacho.md` §4 (MEDIDO por aquel agente sobre
`$A6000_COMPLETO/t55/{r420e,r411}/bt.bin`, hoy fuera de disco). Con los anillos delante, las mismas celdas se
recalculan solas desde el `.bin` —el registro del runner los busca en `t55/`, `t54/` y `t51/`— y la ventana
pasaría a MEDIDA.

---

## 3. Por qué hoy la 4.11 real también reproduce en el emulador

### 3.1 El hecho, con las dos fuentes que lo dicen

| | cámara 4.20 (sello del PC) | cámara 4.11 (su sello) | arnés 4.20 | arnés 4.11 |
|---|---|---|---|---|
| `LC start.` respecto de `ACT_ALL` | **+1 474,0 ms** | **−926,1 ms** | **−1 092,2 ms** | **−1 369,9 ms** |
| camino del despacho | activación de la app | reanudación de PM | reanudación de PM | reanudación de PM |
| `0x13` − `LC start.` | +36,13 ms | — | **+146,4 ms** | **+182,9 ms** |
| cadena completa | sí | **no** | sí | **sí (no debería)** |

Las columnas del arnés son del informe 55 §4; la de la 4.11 de la cámara, del artefacto del tema 53
(`propias.md`, fila «4.11 bis, frío MODE#11»). **MEDIDO**.

Y hay una prueba **independiente de todo informe**, hoy en el repo: los dos anillos del arnés con la 4.19 que
sobrevivieron en texto (`tema-34/bt.txt` y `tema-21/…/bt.txt`) tienen `LC start.` **antes** de `ACT_ALL` —es lo
único que aportan, sin marcas de tiempo, y basta para ver que la fase invertida **no la trae el sellado**: es
como arranca el arnés con la WBI 4.19 de la propia cámara—. **MEDIDO** (runner, tabla de controles, columna
«camino»).

### 3.2 El mecanismo (INFERIDO de lo medido, sin inventar piezas)

1. El `0x13` **no** es una marca del sellado: lo añade `k_upm_apicb_heat_alert_self_get` cuando
   `upm_calc_heat_alert_box` da nivel 5, y eso exige `0 ≤ caja ≤ 200` (temas 3/4/36, en el traspaso §2).
2. Tras un `RMEM#0` el sub-micro **vuelve sin medir** y su primera trama lleva la caja a 0 ⇒ nivel 5 ⇒ factor
   19. Es lo que modela el parche `151` y lo que hace que la cadena sea posible con **cualquier** WBI fiel,
   incluida la genuina de la cámara (tema 52 §3: el emulador encadena con las celdas de sesión de la 4.11).
   **MEDIDO** por los temas 51/52; aquí se aporta que `RMEM#0` está en la **4.11 y la 4.19** de la cámara
   (`tema-08/diff-camara-411-vs-419.txt:40-50`, las dos partes del diff) y el tema 51 lo cita en la 4.20.
3. Lo que separa a la cámara es **cuándo** entra el LC y **cuánta** ventana hay después. Con sello del PC el LC
   entra 1,47 s **después** de `ACT_ALL` —fuera de la reanudación— y el térmico llega 36 ms más tarde; con el
   sello de la cámara entra **antes** y no hay térmico. En el arnés entra **siempre antes** y la reanudación
   tarda ~7 veces más, así que el térmico tiene sitio en las dos.
4. El exceso de la reanudación está localizado y **no** es espera de un dispositivo: 47,3 ms con las 4 CPU
   dormidas despertadas por el tick propio del invitado, más 42,1 ms de trabajo (sonda `155`, informe 55 §3).
   El tema 63 (en curso) refina ese reparto a `t1` 77,585 + `t2` 11,878 ms y descarta el término fijo de espera
   (B = 15,0 ± 22,5 ms, R² = 0,983); su predicción sin el coste MMIO de `l2x0_cc` es **~11 ms**. **MEDIDO**
   (tema 55) / **INFERIDO** (tema 63, predicción no medida).
5. Corolario: mientras el arnés abra esa ventana, **ningún** sellado puede hacer que la 4.11 deje de encadenar;
   y cerrarla sola **tampoco** cierra el criterio, porque la 4.20 del arnés encadena hoy por el mismo camino
   equivocado (PM) y no por el retardo de ~2 s que usa el sello del PC (tema 62 §0, en curso: `LC start.` a
   `Kernel Jump`+2 124,63 ms con amplitud 0,063 ms en los 4 ciclos del PC). **INFERIDO** de las dos medidas.

### 3.3 Lo que NO se puede decir hoy

* **No** se puede decir que la 4.11 «no despacha» en la cámara: despacha (imprime `LC start.`), sólo que
  antes de `ACT_ALL`. La frase del tema 52 §3 fila 5 («`LC start.`: **no** (0 en `boottime.txt`)») se apoya en
  `20261128-reanudacion-normal`, que **es del 4.09** (corrección C-2); con la captura buena, la 4.11 **sí**
  tiene `LC start.` y sigue sin cadena. Su conclusión (el emulador encadena con la WBI genuina) no cambia.
* **No** se puede decir cuánto vale la caja en la cámara en ese instante: no hay volcado de RAM de ese arranque
  (tema 51 §6). La tabla no lo necesita: usa la marca `0x13`, no el valor.
* **No** hay ventana del volcado del arnés en el informe 55: por eso las filas 4-5 la llevan PENDIENTE.

---

## 4. El verificador

```
python3 arnes/scripts/wbi/tabla_criterio1.py --verifica   # 0 = cumplido · 1 = no cumplido · 3 = indeterminado
```

Salida de hoy (código **1**):

```
CRITERIO 1 (4.20 reproduce, 4.11 real no): NO CUMPLIDO
  CUMPLE  4.20 en camara: cadena=sí (esperado sí) — analysis/emu-wbi-100/tema-53/hitos.csv
  CUMPLE  4.19 en camara: cadena=sí (esperado sí) — analysis/emu-wbi-100/tema-53/hitos.csv
  CUMPLE  4.11 en camara: cadena=no (esperado no) — analysis/emu-wbi-100/tema-53/propias.md
  CUMPLE  4.20 en arnes: cadena=sí (esperado sí) — informe 55 §4 (fila 4)
  FALLA   4.11 en arnes: cadena=sí (esperado no) — informe 55 §4 (fila 5)
```

Reglas del veredicto: sólo las **dos filas del arnés** deciden el criterio (`PAREJAS_CRITERIO`); las de la
cámara son la referencia con la que se compara cada sello, y se informan aparte. Si alguna de las dos del arnés
estuviera PENDIENTE, el código sería **3** (`INDETERMINADO`) y **no** 0: un hueco de datos nunca se lee como
cumplimiento. Los otros modos: `--fuentes` (qué fichero midió cada corrida y cuáles faltan), `--reanudaciones`,
`--json` (celdas con `valor`/`etiqueta`/`fuente`/`nota`) y `--escribe RUTA`.

---

## 5. Cruces y correcciones que salen de hacer la tabla

| # | qué | evidencia | efecto |
|---|---|---|---|
| 1 | El artefacto del tema 53 y la tabla del informe 55 **cuadran** en `LC` y en `ACT_ALL` (calculado al revés desde `LC−ACT_ALL`) | cam-420: 3 452,635 vs 3 452,633; cam-419: 3 451,568 vs 3 451,573 (0,002-0,005 ms) | dos fuentes independientes para las mismas celdas: la fila 1-2 no depende de un solo informe |
| 2 | El informe 55 da **`+36,0`** para la 4.19 y el artefacto da **36,112 ms** | `hitos.csv`: 4 969,600 − 4 933,488 | aviso automático del runner (`--fuentes`), 0,112 ms; no se tapa, no cambia nada |
| 3 | C-2 aplicada: la captura del 4.11 es `20261128-411-bis`, no `20261128-reanudacion-normal` (4.09) | el registro del runner lo lleva en `Corrida.nota` y en la ruta de la evidencia; el test lo comprueba | las filas 1 y 3 de la tabla ya no heredan el error de etiqueta |
| 4 | La 4.12 (CFW de la propia cámara) tampoco encadena y su `LC` va antes de `ACT_ALL` | `propias.md`, fila «4.12, frío MODE#11»: `LC` 2 984,030 / `ACT_ALL` 4 040,935 | control: no es «4.11 sí, 4.20 no», es «sello del PC sí, sello de la cámara no» |
| 5 | La reanudación del arnés es estructural, no del sello: 87,3 / 159,7 / 266,2 ms en tres corridas **4.19** | las tres klogs del repo | refuerza que el exceso no lo decide la WBI |

---

## 6. Qué sobrevive en disco (y por qué media tabla es de artefacto)

| dato | ¿está? | consecuencia |
|---|---|---|
| anillos de la cámara (4.11 bis, 4.19, 4.20, 4.12) | **no** — `analysis/camera-dumps/` no tiene ninguna captura posterior al 28-10 (108 volcados, ninguno de estos) | las celdas de la cámara salen de `tema-53/{hitos.csv,propias.md}`, que los extrajeron con `extrae_hitos.py` (mismo formato de ranura, `t` en ns) |
| árboles del arnés `~/.cache/a6000-emu/ag51`, `ag54`, `ag55` | **no** — el directorio sólo tiene `lanzador.log` | las filas del arnés salen del informe 55 §4; el runner ya sabe leerlas del `.bin` cuando existan |
| klogs del arnés de la 4.19 | **sí** (tema 21, 31, 34) | de ahí salen las duraciones de reanudación de la tabla, medidas hoy |
| anillos del arnés de la 4.19, en texto | **sí** (tema 21, 34) | de ahí sale que el arnés despacha por PM con la WBI 4.19 de la cámara |
| `kl.txt` de la cámara | **no** | la mitad cámara de la tabla de reanudación es PENDIENTE y se cita al informe 55 §2 |
| NAND (4.11 real, 4.20 del PC) y paquetes CFW | **no** en este disco (traspaso) | no se puede re-medir en QEMU; y este turno no lo intenta |

---

## 7. Límites y pendientes

* **No se ha lanzado QEMU ni se ha compilado nada**; el verificador sólo lee ficheros. Las celdas de las filas
  4-5 son tan buenas como el informe 55 §4, y así se marcan (fuente explícita).
* **La tabla no decide el criterio 1 por sí sola**: dice qué está medido. Cerrar T55-1 exige una corrida: con la
  4.11, `entry_resume` ~13 ms, `LC start.` en PM y **sin** `0x13`/`0x1d`/`SUS_ERROR`; y con la 4.20, la cadena.
  Los comandos están en el tema 55 §1; el árbol no está en este disco.
* **`T64-1`** (nuevo, para el orquestador): cuando vuelvan los anillos, una sola pasada del runner rellena la
  ventana de las filas 4-5 y pone en MEDIDA lo que hoy es PENDIENTE; si además aparece `kl.txt` de la cámara,
  la tabla de reanudación se completa sola. Criterio de cierre: `--verifica` da 0 ó 1 **sin** que ninguna de
  las dos filas del arnés sea PENDIENTE (hoy ya se cumple) y con las 3 PENDIENTES a cero.
* **`T64-2`**: el registro de corridas está en el propio módulo (`CORRIDAS`/`CONTROLES`). Si el integrador
  prefiere un fichero de datos aparte, el cambio es de 20 líneas y el test no se toca (`tc.CORRIDAS` sigue
  existiendo). No se ha hecho para no añadir ficheros que el orquestador no ha pedido.
* Los informes de los temas **62 y 63** están **en curso y sin seguimiento en git** cuando se escribió esto
  (`git status` los da como `??`); se citan como contexto, no como evidencia de la tabla.

---

## 8. Ficheros, comandos y comprobaciones

| fichero | qué |
|---|---|
| `arnes/scripts/wbi/tabla_criterio1.py` | runner + verificador: lectores de anillo `WCUN`, de anillo en texto, de klog, de `hitos.csv`, de `propias.md` y de la tabla §4 del informe 55; celdas con etiqueta y fuente; modos por omisión, `--fuentes`, `--reanudaciones`, `--json`, `--escribe`, `--verifica` |
| `arnes/tests/test_wbi_tabla_criterio1.py` | 12 casos: registro y expectativas; los cuatro lectores con sus números ya medidos; el cruce de las dos fuentes de la cámara; la regla de la ventana (anillo sintético `WCUN` de `tmp_path`, incluidas la ventana larga y la corta); el veredicto de hoy y que la fila que falla esté MEDIDA; las duraciones de reanudación; que toda celda publicada lleve MEDIDA o PENDIENTE |
| `arnes/reports/emu-wbi-100/tema-64-tabla-criterio1.md` | este informe |

```
export PATH=/home/nicolas/.venvs/a6000/bin:$PATH
cd arnes
python scripts/wbi/tabla_criterio1.py                 # la tabla de §2 (y los controles y las fuentes)
python scripts/wbi/tabla_criterio1.py --verifica      # veredicto; hoy 1 = NO CUMPLIDO
python scripts/wbi/tabla_criterio1.py --fuentes       # qué fichero mide cada corrida y qué falta
python -m pytest tests/test_wbi_tabla_criterio1.py -q # 12 passed
```

Con `A6000_COMPLETO` apuntando a un árbol con `t55/r420e` y `t55/r411`, el mismo comando toma los anillos del
arnés y las filas 4-5 pasan a MEDIDA desde el `.bin` (misma tabla, otra fuente). Sin esa variable, el runner no
falla: cae a los artefactos versionados y lo dice en `--fuentes`.
