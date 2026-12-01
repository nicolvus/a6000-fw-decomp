# EMU-WBI-100 / tema 15 — Escalera BIS, compresor de `ssboot.bin` y LDEC: por qué la WBI del PC y la de la cámara no son byte a byte

30-11-2026.  Estado: **PARCIAL** (la compresión queda modelada y medida; el byte a byte no se alcanza y ahora se
sabe exactamente por qué).  Pareja auditada: la `WBI1` que la cámara selló con el 4.11
(`analysis/camera-dumps/20261128-411-wbi1`, `R48`) frente a la que el PC selló con **el mismo tar**
(`build/wbi_propio/candidato-bis-411/firmware.tar`, SHA-256 `36e33363…`), volcado de la escalera del emulador
`~/.cache/a6000-emu/completo/arnes/rtc411/nflasha5.bin` (`rtc-lost=on`).

Entregables de este tema: este informe, el parche [`115-escalera-compresor.patch`](../../scripts/emu/maquina/115-escalera-compresor.patch)
y el verificador [`tests/test_emu_wbi_15_escalera.py`](../../tests/test_emu_wbi_15_escalera.py).

## 1. Resumen

1. **El DSP de `ssboot.bin` comprime bloques enteros, no la sección exacta** (`VERIFICADO EN BYTES`): las 970
   secciones de la cámara llevan `ceil(olen / (1<<blkbits)) * (1<<blkbits) / 4096` registros, con `blkbits`
   15/16/17 según el tamaño (`cmpr_deflate_start`, `cmpr.c:277`).  Las páginas que sobran son RAM libre y salen a
   cero; detrás, ceros hasta el sector de 512 B.  **4 272 páginas de relleno** (10,1 % de las 42 496).
2. Con esa regla, la longitud de **las 970 secciones** se reproduce exactamente (`r_data` = 41 991 680 B, el de la
   cámara, sin un byte de diferencia).  Sin ella faltaban 620 544 B.  Parche `115`.
3. La **búsqueda** del compresor de Sony queda fijada a partir de sus propios 42 425 registros: índice de tres
   bytes, **como mucho 10 candidatos** por posición (de más cercano a más lejano), gana el más largo y **corta en
   cuanto uno llega a 8 bytes**; la longitud se cuantiza al mayor código que no pasa de la coincidencia.  El
   modelo del parche 115 reproduce el **70,5 %** de los registros byte a byte y el tamaño total de esas páginas
   dentro del **0,14 %** (el modelo anterior: 47 % y **−3,26 %**, es decir el PC comprimía *mejor* que la cámara).
4. **Lo que impide el byte a byte no es el compresor**: el conjunto de páginas guardadas difiere
   (`count_sections_p2: 970, 42496` en la cámara frente a `1054, 42209` en el PC, leído dentro de la propia WBI en
   PA `0x80395000`).  De 970/1054 secciones, sólo 201 comparten dirección física.  La causa está en
   `saveable()` (`warm.c:786`), que salta las regiones libres del buddy: el conjunto depende del **estado de
   asignación de RAM en el instante del sellado**.
5. Queda un campo del descriptor de sección, `__pad[1]`, que el kernel **no escribe** (`warm.c:1040-1045`) y que
   va dentro del `meta_cksum`: en la cámara lleva basura (`8, 23, 101, 7303982, 1668642147`…), en el PC otros
   valores (0, 24, 17, 44…).  Coincide en 38 de 201 secciones comunes.  Es una diferencia de bytes con causa
   conocida e inalcanzable sin la misma historia del `vmalloc`.

## 2. Formato, verificado en bytes

Cabecera `struct wb_header` (44 B, `warmboot.h:61`) y tabla de `struct wb_section`
(`addr, rlen, cksum, flag, olen, virt, __pad[1], meta_cksum`, `warmboot.h:79`) a `0x40000 + r_data_size`.  Los dos
volcados cumplen: `rlen == RU_SECTOR_SIZE(total)` (`wbi_cmpr.c:1001`, `wbi.h:39`) — **970/970 y 1054/1054 secciones
con `rlen % 512 == 0`** —, `meta_cksum` = XOR desde `0x0F0F0F0F` de las 7 primeras palabras, `flag = 0` en todas, y un registro por página.
`virt` es `addr - 0x40000000` (PAGE_OFFSET) en 878 de las 970 secciones y una dirección del área `vmalloc`
(`0xc3…`) en las 92 restantes, que son las regiones de `wbi_add_region()` que `count_ext_pages()` recorre con
`io_virt` (`warm.c:704-721`); el PC tiene las mismas 92, con sus propias direcciones.

| | cámara 4.11 | PC 4.11 (mismo tar) |
|---|---|---|
| firma / vector | `WBI1` / `0x800523BC` (stat 4) | igual |
| secciones | **970** | **1054** |
| `r_data_size` | **0x0280BE00** = 41 991 680 | 0x0252BE00 = 38 977 024 |
| `o_data_size` | **0x0A600000** = 174 063 616 | 0x0A4E1000 = 172 888 064 |
| páginas guardadas | 42 496 | 42 209 |
| registros `0xF0` / `0x0F` | 42 425 / 71 | 42 167 / 42 |
| relleno por bloque | 4 272 páginas | 0 (el modelo no lo emitía) |
| cola hasta el sector | ceros | ceros |

## 3. Los registros LZPT

`MEDIDO` sobre los 42 496 registros de la cámara:

* **uno por página de 4096 B** de salida; los `0xF0` acaban siempre en el token longitud 0 / distancia 0
  (42 425/42 425); los `0x0F` son `0F 00 <u16 n> datos`;
* longitudes de la tabla `{3…16, 32, 64}` (`cmpr_lens`, y el mismo repertorio en `tpzl.py`), distancia de 12 bits,
  máximo observado **4090** (tope 4095);
* la longitud codificada es **el mayor código que no pasa de la coincidencia real**: 14 224/14 224 tokens
  (`MEDIDO` sobre 50 páginas); cuando hay varias distancias con la misma longitud se elige **la más cercana**
  (100 %);
* la búsqueda **no es exhaustiva**: en el 11 % de las coincidencias había una más cercana con mayor longitud, y
  sólo 29 de 28 172 literales tenían una coincidencia ≥ 3 disponible (0,1 %) — el índice casi nunca pierde una;
* el registro no pasa de **4112 B** por página (`cmpr_demand_wlen`: `(blk/4096)*4112 + 8`, `cmpr.c:196`), por eso
  lo incompresible va almacenado: el modelo 115 guardaría **69 de los 71** registros `0x0F` de la cámara y 0
  falsos positivos en 1500 páginas comprimidas.

## 4. El relleno por bloque (el hallazgo)

`MEDIDO` en la cámara: secciones de 4, 14, 20, 24, 92, 116 y 212 páginas contienen 8, 16, 32, 32, 96, 128 y 224
registros.  Eso es exactamente `ceil(olen / bsz) * bsz / 4096` con el `blkbits` que pide el kernel:

```c
/* cmpr.c:277 — cmpr_deflate_start() */
if (slen > SZ_64K)             parg->blk_bits = CMP_DEFAULT_BLKBITS;   /* 17 → 32 páginas */
else if (slen <= 32*SZ_1K)     parg->blk_bits = 15;                    /* 8 páginas */
else                           parg->blk_bits = 16;                    /* 16 páginas */
```

`VERIFICADO EN BYTES` en las 970 secciones: el número de registros cuadra, **las páginas de relleno decodifican a
páginas a cero** y lo que queda hasta `rlen` son ceros.  El kernel copia `ent->sz` tal cual
(`wbi_cmprfinish` → `wbi_cmprout`, `wbi_cmpr.c:988-1001`), así que el relleno entra en `rlen` y en `r_data_size`.

Consecuencia medida: con los registros de la cámara **más** el relleno a cero, las **970** longitudes salen
exactas y el total es 41 991 680 B; sin relleno, 363 exactas y 41 371 136 B (−620 544 B).  Ése era, en parte, el
motivo de que el `r_data` del PC fuese distinto del de la cámara.  Parche `115` (segundo hunk).

## 5. La búsqueda del compresor: modelo y límite

`MEDIDO` (muestra aleatoria de 200 páginas de la cámara):

| modelo | registros idénticos | bytes frente a la cámara |
|---|---|---|
| cámara (Sony) | — | 222 653 |
| 01 (voraz, 64 candidatos) | 94/200 (47 %) | 215 388 (**−3,26 %**) |
| **115 (10 candidatos, corte en 8)** | **141/200 (70,5 %)** | **222 331 (−0,14 %)** |

El modelo 115 sale de barrer el espacio de reglas sobre los 14 224 tokens medidos: «el primero que llega a 8
gana» (94,5 % de las distancias) y «como mucho 10 candidatos» —el `index_len = 10` que el kernel pasa en
`cmpr_parg` (`cmpr.c:290`, `CMP_DEFAULT_INDEX_LEN`)— reproducen el comportamiento mejor que «el más largo de
todos» (89,6 %) o «el más cercano» (86,4 %).  El 29,5 % restante no se explica con una regla simple: o el índice
real es una tabla de 10 huecos **con colisiones** (probado: 68 % de aciertos y −0,02 % de tamaño, también
razonable) o el DSP mide longitudes de otra forma.  El ISA del DSP (`/system/sabin/ssboot.bin`, 11 280 B, sin
símbolos y ajeno a ARM) no está identificado, así que no se puede bajar más sin él.

## 6. `count_sections` y por qué el PC y la cámara sellan distinto

`MEDIDO` dentro de las dos WBI (el klog del sellado, en claro, PA `0x80395000`):

```
cámara: count_sections_p1:1490, 42526   [ 11.542489]   Suspending console(s) (use no_console_suspend to debug) [11.542599]
        count_sections_p2:970, 42496, 0a607c00(0213af33)
PC    : count_sections_p1:1603, 42269   [  7.691093]   Suspending console(s) (…)
        count_sections_p2:1054, 42209, 0a4e9600(021022cc)
```

El tercer número de `p2` es `calc_o_image_size()` = `RU512(44) + RU512(970·32) + o_data_size` (`VERIFICADO`: cuadra
al byte en las dos), o sea que la línea del klog sirve de comprobación cruzada de la tabla.

* Las secciones son **rachas de páginas contiguas en físico y virtual**, cortadas además cada
  `maxnr_page_per_section = get_max_slen(dlen, wlen)/4096` = **224 páginas** (`warm.c:950`, `warm.c:1377`);
  `INFERENCIA` a partir de que ningún `olen` de los dos volcados pase de 224 páginas (`MEDIDO`).
* El conjunto de páginas lo decide `saveable()` (`warm.c:786`): se salta kernels RO, nodos ≠ 0, áreas reservadas
  externas y **las regiones libres** que devuelve `is_head_of_free_region()`.  Es decir, el reparto del buddy en
  el instante del sellado.  Con 20 agentes y otra máquina de fondo, dos sellados del emulador tampoco coinciden
  entre sí (4.11: 970; 4.15: 1007–1045 según la corrida) — `MEDIDO` en los `escalera.json` del árbol de trabajo.
* Por eso el byte a byte de la WBI completa exige, antes que el compresor, un **estado de RAM idéntico**: 201 PA
  comunes, 769 secciones que sólo tiene la cámara (20 139 páginas) y 853 que sólo tiene el PC (20 145 páginas);
  77 con el mismo PA y otro tamaño; 56 con el mismo PA y tamaño pero páginas distintas.

## 7. «Suspending console»

`kernel/printk.c:1259`: `suspend_console()` imprime `Suspending console(s) (use no_console_suspend to debug)`.
`MEDIDO`: la línea está en el anillo de la propia WBI en las dos versiones, con 11,54 s (cámara) y 7,69 s (PC), y
detrás sólo quedan `CPU1/2/3: shutdown` y los mensajes de `wb_printk` del sellado.  `INFERENCIA`: a partir de ahí
la consola está suspendida, de modo que el acta del sellado (`count_sections_p2`, `tsk_cmpr`, `deflate_finish`,
`SSBI Create Completed!`) sólo sobrevive en el anillo de `printk`, que es justamente lo que la WBI guarda — y es
lo que permite auditar el sellado a posteriori.  Un emulador que no reproduzca ese anillo pierde el `EV OFF` y el
acta; no es el caso (las dos WBI traen la línea y el acta).

## 8. LDEC/DMAC

`VERIFICADO` en el código del emulador (`cxd90014_ldec.c`, `cxd90014_sa.c`, y el cargador de Loader3 del parche 01):

* el decodificador del LDEC y el de Loader3 (`a6k_lzpt_record`) aceptan el mismo repertorio que el de referencia
  (`tpzl._inflate_segment`): `0xF0` con grupos de 8 literales (`flags == 0`), token de fin `bd == 0`, y `0x0F`
  almacenado; el cargador para cuando ha cubierto `olen`, así que el relleno por bloque del parche 115 no lo
  rompe (`01-loader3-escalera-wbi.patch:585-600`);
* el coste cuadrático del LDEC (rehacer el flujo entero en cada escritura de 4 B del DMAC) ya está corregido en
  `01-…` con un *bottom half* por ráfaga (`s->bh = qemu_bh_new_guarded(ldec_bh, …)`), de `ARNES-HOT`;
* una diferencia de estrictez sin tocar: `lz77_stream()` escribe ceros cuando `bd` supera la salida ya producida
  (`out[o - bd] : 0`) donde el decodificador de referencia falla.  Ningún flujo de la cámara lo usa (`MEDIDO`: las
  42 425 distancias caben en la salida), pero el modelo es más permisivo que el de referencia.

## 9. Cómo se comprueba

```
# verificador completo (7 pruebas; 2,5 s si faltan los volcados, ~35 s con ellos)
.venv/bin/python -m pytest tests/test_emu_wbi_15_escalera.py -q
#   -> 7 passed.  Sin los volcados: 2 passed, 5 skipped (los tests que los usan se saltan)
# clasificación completa de diferencias por pantalla
.venv/bin/python tests/test_emu_wbi_15_escalera.py
#   -> cámara 970 secciones / PC 1054; mismo PA 124; mismo contenido 68; registro idéntico 62;
#      853 «sección sólo en el PC», 769 «sólo en la cámara», 77 «mismo PA con otro tamaño»,
#      56 «mismo PA y tamaño, contenido de RAM distinto», 10 «relleno del bloque y cola distintos»,
#      6 «mismo contenido, bytes del compresor distintos», y rd/od en la cabecera.
# el parche aplica sobre 28455f9 + scripts/emu/maquina/01-… y compila
(cd $A6000_COMPLETO/a6000-qemu && patch -p1 --dry-run < <repo>/scripts/emu/maquina/115-escalera-compresor.patch)
(cd $A6000_COMPLETO/a6000-qemu/qemu/build && ninja libsystem.a.p/hw_misc_cxd90014_sa.c.o)
```

Las cifras del §5 salen de recomprimir con el gemelo en Python del parche (`codifica_registro` en el
verificador) las páginas que decodifica la WBI de la cámara; las del §4, de contar registros y comparar
`rlen`.  No se ha vuelto a sellar en QEMU (ver §12).

## 10. Lo que aún NO es byte-idéntico (offset y causa)

Tabla de la `WBI1` de la cámara frente a la del PC, con el desplazamiento exacto de cada diferencia.
`dice el test` = `tests/test_emu_wbi_15_escalera.py` (clasificación completa con `python3 tests/test_emu_wbi_15_escalera.py`).

| offset | diferencia | causa | ¿se puede cerrar? |
|---|---|---|---|
| `0x04` (`sections`) | 970 vs 1054 | conjunto de páginas distinto (§6) | sólo con el mismo estado de RAM |
| `0x18` (`r_data_size`) | 41 991 680 vs 38 977 024 | idem + relleno por bloque (§4) | el relleno ya está en el parche 115 |
| `0x24` (`o_data_size`) | 174 063 616 vs 172 888 064 | 287 páginas menos en el PC | idem |
| `0x40000+rd+32i+24` (`__pad[1]`) | basura del `vmalloc` | `warm.c:1040-1045` no lo escribe | no (historia del allocator); 38/201 coinciden |
| tabla, secciones 769 + 853 | PAs que sólo están en uno | conjunto de páginas | idem |
| tabla, 77 secciones | mismo PA, otro `olen` | idem | idem |
| datos, 56 secciones | mismo PA y tamaño, páginas distintas | contenido de RAM | idem (temas 3/5/9/10/11) |
| datos, 6 secciones | mismo contenido, registros distintos | búsqueda del compresor (§5) | no sin el ISA del DSP; 62/68 ya coinciden |
| datos, relleno y cola | el PC no emitía el relleno | arreglado en 115 | sí, ya |

Orden de magnitud: de los 42 496 registros de la cámara, el modelo 115 reproduce byte a byte ≈ 70 % **y** el
tamaño total dentro del 0,14 %; las diferencias que quedan en una comparación real están dominadas por el
conjunto de páginas, no por los registros.

## 11. Qué queda abierto

* **T15-1 (ABIERTO)** — Identificar el ISA de `/system/sabin/ssboot.bin` (o el esquema exacto de índice) hasta
  reproducir los 42 425 registros al 100 %.  Criterio de cierre: 42 425/42 425 con el modelo en Python del
  verificador.  Sin esto no hay WBI byte a byte aunque el estado de RAM sea idéntico.
* **T15-2 (ABIERTO)** — Reproducir el estado de páginas guardadas (`saveable()`/buddy) del instante del sellado.
  Criterio: `count_sections_p2` igual al de la cámara (970, 42496) en una escalera del emulador con el mismo tar.
* **T15-3 (ABIERTO, depende de T15-2)** — `__pad[1]` de la tabla: averiguar si el firmware del A6000 usa ese campo
  (¿otra versión de `struct wb_section`?) en vez de dejarlo sin escribir.  Criterio: explicar los valores medidos
  (8, 23, 31, 100, 101, 121, 7303982…) o declararlo basura del `vmalloc` con una traza de QEMU.
* **T15-4 (ABIERTO, menor)** — Estrictez del LDEC: registrar `LOG_GUEST_ERROR` cuando `bd` supere la salida ya
  producida, en vez de rellenar ceros.  Criterio: traza en un arranque con una WBI de la cámara sin que aparezca.

## 12. Límites

* Nada de esto se ha probado en la cámara: no se ha tocado (ni SWD, ni R48, ni USB).  Todo sale de capturas ya
  volcadas y del firmware en disco.
* La regla del relleno se deduce de los recuentos de registros y del contenido de las páginas de relleno (ceros);
  **no** se ha observado la escritura del DSP.  Que las páginas de relleno sean «RAM libre» es `INFERENCIA`: lo
  medido es que decodifican a cero.
* El modelo 115 se midió con su gemelo en Python; **no** se ha vuelto a sellar una WBI con el parche aplicado en
  QEMU (sin presupuesto de RAM para arrancar la máquina en esta sesión).  Las cifras de tamaño del modelo salen de
  recomprimir las páginas de la cámara, no de un sellado nuevo.
* `count_sections_p1` no se ha modelado: es la estimación previa al `free_some_memory()`, con margen
  `sect += 64 + sect/2` (`warm.c:911`).
* La comparación con el PC usa el volcado `rtc411` (escalera 4.11 con `rtc-lost=on`); otro sellado del emulador da
  otras cifras de secciones (el estado de RAM cambia), como se ve en §6.

## 13. Enlaces

* Informe central de la escalera: [`reports/film-pb-1-wbi-escalera-emulada-20261129.md`](../film-pb-1-wbi-escalera-emulada-20261129.md) §Límites, §5, §6b–§6d.
* Parche: [`scripts/emu/maquina/115-escalera-compresor.patch`](../../scripts/emu/maquina/115-escalera-compresor.patch). Verificador: [`tests/test_emu_wbi_15_escalera.py`](../../tests/test_emu_wbi_15_escalera.py).
* Fuente de Sony usada (OSS del arnés): `analysis/session18/codex-g/oss-linux/linux/arch/arm/common/wbi_cmpr.c`,
  `wbi.h`, `arch/arm/common/warm.c`, `arch/arm/mach-cxd90014/cmpr.c`,
  `arch/arm/mach-cxd90014/include/mach/cmpr.h`, `arch/arm/include/asm/mach/warmboot.h`, `kernel/printk.c`.
* Capturas: `analysis/camera-dumps/20261128-411-wbi1/` (cámara), `~/.cache/a6000-emu/completo/arnes/rtc411/` (PC).
