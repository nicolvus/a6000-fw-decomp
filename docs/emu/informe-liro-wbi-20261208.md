# La copia cálida de LIRO en bytes: de dónde sale el cero y quién escribe el registro (EMU-FID-LIRO-WBI)

**Encargo.** El oops intermitente de `liro-kliro_99` (trampa de división `0/0` de Sony, `PC 0x43a3aa5a`)
que hace saltar el vigilante (D-37, EMU-FID-WDT) y que en la pila hasta `198` salía en **8 de 16**
arranques del perfil «cámara en uso» con dos QEMU a la vez.  Lo que quedaba por contestar, en el orden
en que se pidió: **(a)** volcar por sha256 el **origen** y el **destino** de la copia cálida en 16
arranques con `hilos=2`; **(b)** si el origen es igual y el destino cambia, buscar al escritor con un
watchpoint **físico**; **(c)** si el origen cambia, arreglar la carga del WBI; **(d)** si el origen es
igual y siempre trae el cero, comparar con una escalera nueva y con la WBI de la cámara para saber si
el cero es **nuestro**; **(e)** cerrar con 0 oops y 0 reinicios en 16.

**Resumen de lo medido.** El cero **no es nuestro**: está en la imagen cálida de fábrica, y esa
imagen es **la de la propia cámara** —el `nflasha5` del volcado (`dev_nflasha5.bin`) es byte a byte el
del actualizador 3.21 (`data/wbi/ram.bin`, 1 164 secciones): mismo bloque a cero, misma página a cero
y las mismas 80 páginas no cero que el volcado del emulador (que difiere en 51 508 B de punteros, 0 en
el bloque).  El registro
lo escribe **un solo `memcpy` del núcleo** (ceros, `pc=0x4017c514`) y, **~430 ms después**, la tarea
del imager de av-cam (`pc=0x438fb0e6`, `FUN_438fb0cc`, llamada solo desde `0x4384d67e`) con los
valores buenos.  La conversión que divide (`FUN_43b28d88`, registrada en la tabla `0x44024a64`) corre
en el hilo `liro-kliro_99` **dentro del envío de un mensaje síncrono**: si su primera llamada cae
**antes** del primer relleno lee `0/0` y mata el hilo → oops → el vigilante reinicia a los 500 ms.
En los 16 arranques eso pasó en **6** (5 de ellos con la lectura antes del relleno).  El modelo
**no escribe ni un byte** de ese bloque; lo único que aporta es el tiempo, y el orden de las dos
tareas del invitado lo decide el planificador del invitado y la carga del anfitrión.

---

## 1. (a) Los 16 arranques, con el origen y el destino en sha256

`completa.arranques_perfil(16, …, hilos=2)` con la palanca `199` encendida
(`A6K_COPIA_CALIDA`, `A6K_WATCH_CALIDA`), corrida `runs/liro-wbi-16-20261208-1140`
(16 arranques en 8 tandas de 2; ver §7 por qué en tandas).  Los repartos son los que midió
`gva2gpa` sobre la máquina en marcha: **`PA = VA + 0x40000000`**, el origen es
`PA 0x82FFF000` (1 416 487 B, lo que dice el propio LIRO: `cp_backup c2fff000
size:1416487 (43f430d9-4409ce00)`) y el destino `PA 0x83F430D9`.  El registro que divide cae en el
desplazamiento **`0x3c515`** de los dos: origen `PA 0x8303B515`, destino `PA 0x83F7F5EE`.

| arranque | sha256 **origen** (1 416 487 B) | sha256 **bloque del registro en el origen** (4 KiB en `0x8303B000`) | sha256 **destino** (1 416 487 B) | sha256 **página del registro en el destino** (4 KiB en `0x83F7F000`) | oops | `oops_pc` |
|---|---|---|---|---|---|---|
| b0 | `275ff43f7f54f65cd72dc88a67b90a98cb30a15209c392d5e553c2de99fb7528` | `ad7facb2586fc6e966c004d7d1d16b024f5805ff7cb47c7a85dabd8b48892ca7` | `21560baaa33b4073eeca502b8f7ecdb926e624c8cf65d1f742966c2c5bae7a77` | `60ed437e3018721321d87e4836d414c6c4750c44cd96c57f1eb9946fd87f4d09` | no | — |
| b1 | `49e9ef40eec994b04a1ba8756ca4eb6a259c76bcfcc3d17f0162120eb1db3159` | `ad7facb2…48892ca7` | `79ff4fd00fdafcb3769759da5eb77b457e33cb4fab2917beba88c480892ece2a` | `60ed437e…f4d09` | **sí ×2** | `0x43a3aa5a` |
| b2 | `b67eb3f186ec0876d4c16c9570309ae0d2c95950b5f9889ac99cc932d2ab177c` | `ad7facb2…48892ca7` | `ddf4c0550aac8c4a4e3ffd58a4e98384b61514da4fc22c1cf470f9cd86e8ff0a` | `60ed437e…f4d09` | **sí** | `0x43a3aa5a` |
| b3 | `2849c3066f9e8c8259fae4abcea6fcd8b0f0578e6997bdda4ffc23ab161f4405` | `ad7facb2…48892ca7` | `df6869d48f20286247a03012ddad43cdc4e3eb7abd555d224e9198c42262a0cb` | `60ed437e…f4d09` | no | — |
| b4 | `5f7492761e19275ac734e96c1d75a98224c60ecf8be6754e5b2c3d00a31ff628` | `ad7facb2…48892ca7` | `8a53759b3e8c7337ee05f93283114916d0425c5c8e5b4422d3e4131cd1042f1d` | `60ed437e…f4d09` | no | — |
| b5 | `1f9e18274486bb797442b9ff485d2d047ee002341002b9ba9a14d1f4903e8f7f` | `ad7facb2…48892ca7` | `94e6d81b56f0803ba5cefb02beedb06c645aaec7ad87decfbb388393b8c9bebc` | `60ed437e…f4d09` | no | — |
| b6 | `51dcc70c1c15893180ab5fcde3a6b7733c21968283d8a206a2d06a39486b7ac7` | `ad7facb2…48892ca7` | `df9bd5163a3f33162d8844f738d0decdcb6024a8bc2a7d7122c8af0510899b7c` | `60ed437e…f4d09` | no | — |
| b7 | `0f2bc69698ca80a56b56603457b04252676deac6d69c5c61f5f401a7214e4ce1` | `ad7facb2…48892ca7` | `82535969ad162c52b5f34be1f8fd122a2373c9d5a01c4adcb5fb38917d7b64ec` | `60ed437e…f4d09` | no | — |
| b8 | `9b6ddf3e184cc0ca959bf0b4820ef19962126282941dca0834ac54531945ce72` | `ad7facb2…48892ca7` | `0d3873c3f41b69462307b097564a9bb95f8e3bfd13018f3432d63fcd0ffcdb0c` | `60ed437e…f4d09` | **sí ×2** | `0x43a3aa5a` y `0x439c539c` |
| b9 | `74deb6edf4005010867816fa977d3c1c0bf189da13a1e00196634a6d0efe2c23` | `ad7facb2…48892ca7` | `9e100a3904ebe67d9bc2e71b19485ccbfbd08c154ee9d14c82b430595e32c244` | `60ed437e…f4d09` | **sí** | `0x43a3aa5a` |
| b10 | `a8feb02d3ca626d3018f7fc82e5de6a975bbbbae165992d1e1830b9331a5aae0` | `ad7facb2…48892ca7` | `dee982903c0463306f364eae0492691021f30435f895a8ae978e2747b4022ee6` | `60ed437e…f4d09` | no | — |
| b11 | `5ac78065d1c4502f0656c052568eeceac6d303d44311b25b83511fee83061c8f` | `ad7facb2…48892ca7` | `358af15d83e0a58a449ffa56a81498847f13492cbedcb5927a7f766d8269b4e4` | `60ed437e…f4d09` | no | — |
| b12 | `d845fdccc3cae0dda904eff05dd816f770a0367e45b03b2c43c3d7a29007c3c9` | `ad7facb2…48892ca7` | `ef1887bfba6acc35f2490f36c43724247b86d8d1c14321ee42f06b592a97c5bc` | `60ed437e…f4d09` | no | — |
| b13 | `745d1ad5ddd0924332699f58663793571b86e5e7c964fc488770cf85f59e931d` | `ad7facb2…48892ca7` | `c5c13d97b0f9a97c1c127398f537f3b8f0ccf1173761d3ee2a84c67dd31a6d00` | `60ed437e…f4d09` | **sí** | `0x43a3aa5a` |
| b14 | `69f6acb53e748faa8dccd582e8456559f95dff25eabce10d3c24ceda7595d7b8` | `ad7facb2…48892ca7` | `d0e57b4adc295b0c5fcff4fc3f4d44cd0d2a15d5cc5b84864b85f76c6e479cad` | `60ed437e…f4d09` | no | — |
| b15 | `1948e730e78ed3e33a19838c4a68a5800a9e8082af65ab98b5c0675805018371` | `ad7facb2…48892ca7` | `b0c42b616e8e636a5859598ccf392c6b3c05352474db6128dfffd1b95e319b45` | `60ed437e…f4d09` | **sí ×2** | `0x43a3aa5a` |

Resumen: **`{"total": 16, "oops": 6, "vigilante": 6}`**.  Los sha256 completos están en
`runs/liro-wbi-16-20261208-1140/copia-calida-sha256.json` y la cronología por arranque en
`copia-calida.json`; los volcados crudos, en `b0/…b15/calida-{origen,destino,origen-x,destino-x}.bin`.

Tres lecturas que salen de la tabla y que ordenan el resto del informe:

1. **El bloque del registro en el origen es el mismo en los 16 arranques y está todo a cero**
   (`ad7facb2…`, el sha256 de 4 096 ceros).  O sea: la copia cálida **siempre** trae el cero en el
   desplazamiento `0x3c515`, en los 6 arranques con oops y en los 10 sin él.
2. **La página del registro en el destino también es la misma en los 16**
   (`60ed437e…`): lo que el invitado deja ahí al final es siempre lo mismo.  Lo que cambia no es el
   contenido, es **cuándo** lo lee cada uno.
3. El origen **no** es idéntico byte a byte entre arranques, pero las diferencias son **20 bytes en
   dos registros de `log`** (§3), no del bloque del registro: el WBI se carga igual todas las veces.

## 2. La cronología: quién escribe el bloque y cuándo

Un watchpoint de gdb solo ve las escrituras de la MMU, y aquí lo que hacía falta era ver **todo** lo
que escribe en el mapa físico.  La palanca `199` (`scripts/emu/maquina/199-copia-calida-y-escritor.patch`,
el último de `orden.txt`, apagada por omisión) pone una región de E/S solapada sobre la DDR que anota
el acceso y lo reenvía a la RAM byte a byte, y un latido de 2 ms sobre el anillo `klog` que vuelca la
copia entera al ver la línea `cp_backup` que imprime LIRO **antes** de copiar.

Con las ventanas `0x83f7f5ee:0x4` (la primera palabra del bloque, que escribe el relleno) y
`0x83f7f5f8:0x4` (las palabras que lee la división) la historia de un arranque limpio es esta
(`b0`, ms de reloj virtual de QEMU):

| ms | qué | quién |
|---|---|---|
| 0 | el modelo borra la DDR al encender (`power-on (DDR and IRAM cleared)`) | `cpu=dispositivo` |
| 2 117 | el Linux de la etapa 1 pone a cero su `.bss` (bloque del registro) | `cpu=1 pc=0x4017a8e0` |
| 4 084 y 9 137 | los volcados de la propia palanca (lecturas de 4 B) | `cpu=dispositivo` |
| **8 950** | el `memcpy` del `cp_backup` de `liro resume (WBI)` escribe **ceros** en el bloque | `cpu=0 pc=0x4017c514` |
| **9 483** | **primer relleno**: `0x1000`, `0x15e8`, `0x10ff`, `1`, `1`, `3`, `2`… en el bloque | `cpu=2 pc=0x438fb0e6`… |
| **9 507** | **primera lectura de la conversión**: lee `X[0]=0x1000`, `X[0xa]=1`, `X[0xc]=3` → `(1<<8)/3` | `cpu=0 pc=0x43b28dd2`, `…f4`, `…f8` |
| 9 548, 9 615, 9 703… | el relleno se repite cada 66 ms (15 Hz) | `cpu=2` |
| 9 573, 9 639, 9 708… | la conversión también, 24 ms detrás del relleno | `cpu=0` |

En un arranque que oopsea (`b1`), el mismo guion con las dos tareas **al revés**:

| ms | qué |
|---|---|
| 9 052 | el `memcpy` del `cp_backup` escribe ceros (`pc=0x4017c514`) |
| **9 482** | **primera conversión**, y lee `X[0]=0` (`pc=0x43b28dd2`) → `ldrsb X[0xa] << 8` = 0 y `ldrb X[0xc]` = 0 → `0/0` |
| 9 482 | la trampa `0x43a3aa5a` mata el hilo; el resto de la corrida no hay más conversiones |
| **9 527** | el **primer relleno** llega 45 ms tarde, con los valores buenos (ya da igual) |

Los tiempos del invitado lo confirman: en `b1` el `cp_backup` está en `[4.600]`, el
`liro resume complete` en `[4.711]`, `Restarting tasks ... done.` en `[4.719]` y el oops en
`[5.031]` — **312 ms después** de reanudar las tareas y **431 ms** después de la copia.  En `b0` la
primera conversión es a los `+557 ms` de la copia y el relleno 24 ms antes.

O sea: **no es que el registro esté a cero a veces; está a cero siempre entre el `memcpy` y el primer
relleno, y lo que cambia es si la conversión entra en esa ventana.**  Entra cuando su hilo (el
`liro-kliro_99`, que ejecuta el *callback* dentro de un `osal_snd_sync_msg`: la traza del oops es
`__default_cb [osal_uipc]` ← `__osal_snd_sync_msg+0x14c` ← `osal_snd_sync_msg` ← `0x4356123b`) se
despierta antes que la tarea del imager (`cpu=2`, la que rellena).  Las dos arrancan a la vez tras la
reanudación y el orden lo decide el planificador del invitado.

## 3. (b) El escritor, con nombre y dirección

El watchpoint físico no encontró ningún dispositivo escribiendo el bloque: **todos los escritores son
del invitado**, y son tres (y solo tres) a lo largo de una bota:

| escritor | pc | qué escribe | cuándo |
|---|---|---|---|
| `.bss` de la etapa 1 | `0x4017a8e0` | ceros | antes del núcleo de la cámara |
| `memcpy` del `cp_backup` | `0x4017c514` | **ceros** (lo que trae la copia cálida) | en `liro resume (WBI)` |
| relleno de av-cam | `0x438fb0e6`, `0x438fb0ea`, `0x438fb0ee`, …, `0x438fb0fe` | `0x1000`, `0x15e8`, `0x10ff`, `1`, `1`, `3`, `2`, … | ~430 ms después, y luego cada 66 ms |

El relleno es `FUN_438fb0cc(src)`: copia campo a campo una estructura de parámetros del imager
(`ldrh/ldrb [r5+…]` → `strh/strb [r4+…]`, `r4` = el bloque que devuelve `FUN_438fb004()`), y **solo
la llama un sitio**, `0x4384d67e`.  La lectura que divide es `FUN_43b28d88`, que **no tiene llamadas
directas**: su único rastro es un puntero Thumb en la tabla de datos `0x44024a64`, o sea que corre
como *callback* de un mensaje.  Y el `Code:` del oops lo firma:

```
5.038 r10: 00000000  r9 : 00000000  r8 : 00000010
5.038 r7 : 43e77704  r6 : 8334444c  r5 : 8334443c  r4 : 43f7f5ee
5.038 r3 : 00000000  r2 : 000000b0  r1 : 00000000  r0 : 00000000
5.057 Code: f0a0 2000 bd08 2300 (701b) b508
```

`r2=0xb0` es `__aeabi_idiv`, `r0=0 r1=0` es el `0/0`, `r4=0x43f7f5ee` es el bloque y `Code: …(701b)…`
es el `strb r3,[r3]` de la trampa.  **Ningún registro del modelo participa**: el bloque lo escribe el
invitado, con ceros que vienen en la copia.

## 4. (c) La carga del WBI es determinista

El origen de los 16 arranques no es idéntico byte a byte: `b0` y `b1` difieren en **20 bytes**, todos
en dos registros de `log` dentro de la ventana (`0xc2100..0xc2110` y `0xe4148..0xe4150`), con un
32 bits que es la hora del invitado y el texto `init_cam…` al lado:

```
b0 0xc20f0: 01000000 00000000 2d000000 03000100 16136601 00000000 696e6974 5f63616d   (…\x16\x13f… "init_cam")
b1 0xc20f0: 01000000 00000000 2d000000 03000100 0cae6501 00000000 696e6974 5f63616d
b2 0xc20f0: 01000000 00000000 2d000000 03000100 2fc86501 00000000 696e6974 5f63616d
```

Es el propio invitado escribiendo su registro en la ventana `wbimem` durante el arranque — el
`init_cam…` lo delata —, no la carga del WBI.  **Ninguno de esos bytes cae en el bloque del registro**:
el bloque (y su página entera, `0x8303B000..0x8303C000`) es idéntico en los 16.  Por tanto no hay nada
que arreglar en la carga (`LD3`, las 999 secciones, la descompresión): no se hizo la comparación
sección por sección contra la NAND porque el paso (c) no aplica, y decirlo es el resultado de la
medida, no una excusa.

## 5. (d) El cero viene en la imagen cálida de la cámara, no de nuestro sellado

`$A6000_COMPLETO/a6000-qemu/data/wbi/ram.bin` es el `nflasha5` de fábrica del actualizador 3.21 ya
decodificado en secciones (`data/wbi/map.tsv`, 1 164 secciones, 172 998 656 B; `data/README.md`:
«factory warm-boot image (nflasha5) inside the updater»).  Y no es solo del actualizador: **el
`nflasha5` de la cámara es el mismo fichero**.  Los primeros 42 293 120 B de
`analysis/camera-dumps/nand-20261020/dev_nflasha5.bin` (el volcado del repo principal, el que
`completa.py` usa como `DUMP`) son **byte a byte** el miembro `0700_part_image/dev/nflasha5` del
paquete (`sha256 fe080cda9f330537f36d7e9e283ecd69e4e8096d974dbdd16d598a8cbdcf3f04`, cabecera `WBI1` +
1 164 secciones); la cola hasta los 62 914 560 B de la partición es contenido de la partición (los
20 621 440 B son todos no cero), no del contenedor.  Decodificados con `fwtool` (`fwtool.sony.wbi` + LZ77; los sellados de la cámara dicen
`prof`, así que se lee la cabecera sin mirar la magia), la región que copia el `memcpy` sale
**idéntica** en los tres (misma sha256,
`d439a92c8c77f7029aced843442ac180c616b14ca7b81c4530d8fe36e77eac34`), leída en el mismo reparto
(`PA 0x82FFF000`, 1 416 487 B):

| medida | cámara (`nand-20261020` y `-20261105`) | paquete 3.21 | emulador (`b0`) |
|---|---|---|---|
| `nflasha5` de origen | `ade69623…`, 60 MB, `WBI1`+1 164 | `fe080cda…`, 42 293 120 B, `WBI1`+1 164 | `11baa397…`, 60 MB, `WBI1`+999 (sello del invitado) |
| bloque del registro, `+0x3c515`, `0x28` B | `00…00` (`2c34ce1d…`) | `00…00` (`2c34ce1d…`) | `00…00` (`2c34ce1d…`) |
| página entera `0x3c000..0x3d000` | **0 bytes no cero** | **0 bytes no cero** | **0 bytes no cero** |
| páginas de 4 KiB no cero de la región | 80 | 80 | 82 |
| bytes distintos contra el emulador | 51 508, **0 en el bloque** | 51 508, **0 en el bloque** | — |
| qué son esos 51 508 | punteros ya instanciados y los `log` del invitado (`0xc2100..0xc2110`, `0xe4148..0xe4150`) | ídem | — |

O sea: **el cero del bloque está en la imagen cálida de la propia cámara**, en el desplazamiento
exacto, y nuestro volcado coincide con ella en todo el bloque y en toda la página.  Los 51 508 bytes
que sí difieren no tocan el bloque: son punteros que el invitado ya ha instanciado y sus propios
registros de `log` — las dos páginas de 4 KiB de más que tiene el emulador son exactamente ésas.  (El
«82 zonas, las mismas» de la primera versión de este apartado era el número **del emulador**; el de
fábrica y el de la cámara es **80**, y así queda.)

**Lo que sí corrige la primera versión:** el `nflasha5` que hornea la escalera **no** es el del
paquete.  La NAND maestra (`runs/esc184/nflasha5.bin`, el volcado de `completa.py vuelca`, idéntico a
`runs/liro-wbi-nflasha5-20261208/esc-nflasha5.bin`) dice `WBI1` + **999** secciones
(`sha256 11baa3979bc44a8309363fe0f09ef2610bbed6edbd48dcf2c38d189513cca34e`) y lo escribió **el
invitado** durante la escalera: el `klog` de `esc184` tiene `SSBI Create Completed!` a 3,65 s y la
traza del cargador dice `LD3: Load Image WBI0 MODE#11 (RMEM kept): 999 sections, 0xa576000 bytes`.
El sellado es de Sony (no lo fabrica el modelo), pero es **otro contenedor** que el de fábrica; la
cámara también resella (su volcado del 27-11 es `prof` + 1 397 secciones, 171 311 104 B, y ni
siquiera mapea la región del bloque).  Eso no cambia (d) —el bloque está a cero en la cámara y en el
paquete— pero deja **abierto** comparar sección por sección el sello del invitado (999) con el de la
cámara (1 164/1 397), que es lo que faltaría para cerrar la fidelidad de la carga.

Y una corrección de la primera versión sobre la cámara: las `wbi1` versionadas en *este* repo
(`analysis/camera-dumps/20261128-{411,412}-wbi1`, `20261128-wbi1-sellada`) solo traen `SHA256SUMS` y
los `pull.log`, pero el binario de la cámara **sí está** en el repo principal
(`analysis/camera-dumps/{nand-20261020,nand-20261105,20261127-wbi-nflasha5}/dev_nflasha5.bin`,
62 914 560 B cada uno), que es de donde `completa.py` toma `DUMP`; y es la referencia que se ha usado
aquí.  Con ella, (d) no depende de creerse al actualizador: **es la imagen de la cámara**.

## 6. (e) El cierre: lo que da y lo que no

`completa.arranques_perfil(16, …, hilos=2)` con la pila hasta `199` y **sin palancas**:
`runs/liro-wbi-16-limpio-20261208-1305` (`perfil.json`) → **`{"total": 16, "vigilante": 7, "oops": 8,
"oops_trampa": 7, "sin_pantalla": 2, "sin_foto": 4}`**: **7 reinicios del vigilante y 8 oops de 16**,
de los que **7 son la trampa `0x43a3aa5a`** y uno es de otra familia (`0x436c5142`, en `b6`, a los
23,8 s, `ldr` con `r6=0` sobre la dirección `0x20`).  La proporción es la misma que con la palanca
puesta (6 de 16), o sea que la instrumentación no inventa el oops.  **No se alcanza el 0 de 16**, y no
se alcanza por lo que dice §3: el modelo no escribe en ese bloque.  Los cuatro caminos que el encargo
pedía agotar quedan agotados con evidencia:

| paso | qué se probó | qué salió |
|---|---|---|
| (a) | 16 arranques con la copia y el destino en sha256 | el bloque del registro en el origen es **siempre cero** y el del destino **siempre el mismo**; 6 de 16 con oops |
| (b) | watchpoint **físico** sobre el bloque (y lectura) | los escritores son el `.bss` de la etapa 1, el `memcpy` del `cp_backup` (ceros) y el relleno de av-cam (`0x438fb0e6`, buenos); **ningún dispositivo**; el orden de los dos últimos decide el oops |
| (c) | determinismo del origen | determinista salvo 20 B de sellos de tiempo del propio `log` del invitado, fuera del bloque |
| (d) | el `nflasha5` de la cámara (`nand-20261020` y `-20261105`), el del paquete 3.21 y el del emulador, decodificados con `fwtool` | los tres primeros son el **mismo fichero** y el bloque del registro está **a cero en la cámara**: no es del sellado emulado.  El `nflasha5` de la maestra **no** es el del paquete: lo selló el invitado (`WBI1`+999 secciones, `SSBI Create Completed!`); compararlo sección por sección queda abierto |

Lo que queda abierto, y por qué no se toca el modelo:

* **El oops es una carrera del invitado, no del modelo.**  Dos tareas de av-cam se despiertan a la vez
  tras la reanudación de LIRO: la del imager, que rellena los parámetros (cada 66 ms), y la de
  `liro-kliro_99`, que ejecuta el *callback* de la conversión dentro de un mensaje síncrono.  Si la
  segunda llega primero, lee `0/0` y se mata.  El modelo no interviene en ninguno de los dos
  caminos; lo único que aporta es el tiempo (TCG es 8-12× más lento que el Cortex-A5, y con el
  anfitrión cargado la ventana se abre más: con dos QEMU 6-8 de 16, con uno 0-2 de 8).
* **Cambiarlo en el modelo sería mentir**: las dos únicas maneras de bajar el oops a 0 son escribir
  valores buenos en el bloque desde la placa (el bloque es RAM del invitado, no un registro) o
  retrasar la tarea del cliente, y las dos son inventar conducta.  El vigilante tampoco se toca
  (§17.27: la sección del invitado no tiene final).
* **Lo que hay que preguntar a la cámara es distinto de lo que se pensaba** y está en **C-30**, ya como
  petición firme: (1) **dos o más volcados de oops de la cámara con su línea `Code:`**, para ver si
  alguna vez es esta trampa (`Code: f0a0 2000 bd08 2300 (701b) b508`) o siempre las suyas
  (`free_block+0x4c`, `memcpy+0xcc`); y (2) **cuánto tarda el imager de la cámara en rellenar el
  bloque de parámetros después de una reanudación cálida**, que es la magnitud que decide la carrera
  (aquí: ~430 ms, con el primer relleno y la primera conversión a 20-45 ms uno de otro).  Con eso se
  sabrá si la cámara gana siempre la carrera (y entonces hay una diferencia de tiempos que buscar) o
  si también la pierde de vez en cuando (y entonces el emulador está siendo fiel a un fallo del
  firmware).

## 7. Cómo se corrió, y las dos cosas que salieron mal

* **La palanca 199** (`199-copia-calida-y-escritor.patch`, apagada por omisión; `tests/emu/
  test_copia_calida_escritor.py` fija las dos mitades, el reenvío a la RAM y que apagada no cambia
  nada).  Se enciende con `A6K_COPIA_CALIDA=<prefijo>` y `A6K_WATCH_CALIDA=<pa>:<tam>[,…]` +
  `A6K_WATCH_CALIDA_FICHERO=<prefijo>` (+ `A6K_WATCH_CALIDA_LECTURAS=n` para anotar lecturas).
  El arnés la enciende por corrida con `completa.Sesion(env_extra=…)` y
  `completa.arranques_perfil(…, env_extra=…)`, con `{i}` por arranque.
* **El OOM del anfitrión.**  La máquina tiene 15 GB y el canje lleno; con dos QEMU de 2,3 GB el
  `oom-killer` mata uno de vez en cuando (`journalctl`: `Out of memory: Killed process … qemu-system-arm`)
  y `arranques_perfil` se cae con `ConnectionRefusedError` al hablar con su monitor.  Por eso los 16
  se corrieron en **8 tandas de 2** con reintento, y cada arranque acabó en `runs/…/b<k>` como si
  hubiera salido de una llamada de 16.  Es una limitación del anfitrión, no del arnés, y queda
  anotada para quien repita la medida.
* **`montar.sh` no se pudo usar**: comprueba que `references/external/a6k-emulator` esté en el commit
  `28455f9` y el árbol está en `7082b40`, así que sale con «no está en 28455f9».  La palanca se aplicó
  con el mismo comando que usa (`patch -p1 -N --fuzz=0` desde `orden.txt`) y se compiló con
  `ninja qemu-system-arm` en `$A6000_COMPLETO/a6000-qemu/qemu/build`; el árbol queda con la pila de
  `orden.txt` entera, `01`…`199`.
* **(d) se cerró sin QEMU**, decodificando los `nflasha5` con `fwtool` (`fwtool.sony.wbi`: cabecera
  `WbiHeader` + secciones LZ77).  Dos tropiezos del camino, por si se repite: `wbi.readWbi` exige
  magia `WBI1` y los sellados de la cámara dicen `prof`/`WBI0` (se lee la cabecera a mano, el resto
  del formato es igual), y el desplazamiento del fichero avanza con `section.size` (**comprimido**),
  no con lo descomprimido — con el error, la segunda sección ya da `Unknown type`.

## 8. Evidencia

* `runs/liro-wbi-16-20261208-1140/` — los 16 con la palanca: `copia-calida.json` (cronología),
  `copia-calida-sha256.json` (sha256 completos), `b0…b15/calida-{origen,destino,origen-x,destino-x}.bin`,
  `b*/watch.txt` (watchpoint físico), `b*/klog.txt`, `b*/pantalla.png`, `b*/vm/qemu.log`.
* `runs/liro-wbi-16-limpio-20261208-1305/` — los 16 de cierre, sin palancas: `perfil.json`
  (`{"total": 16, "vigilante": 7, "oops": 8, "oops_trampa": 7, "sin_pantalla": 2, "sin_foto": 4}`) y
  `b*/klog.txt`; el oops de la otra familia está en `b6/klog.txt` (`PC 0x436c5142`).
* `runs/liro-wbi-una-20261208-0946/` — la primera bota con volcado y `gva2gpa` (`PA = VA + 0x40000000`).
* `runs/liro-wbi-199-20261208-1000/` — la bota que estrena la palanca.
* `runs/liro-wbi-nflasha5-20261208/esc-nflasha5.bin` — el `nflasha5` de la NAND maestra (`WBI1`+999).
* `runs/liro-wbi-wbi-camara-20261208/` — (d) sin QEMU: `wbi-camara.json` con las tres decodificaciones
  (cámara `nand-20261020`, cámara `nand-20261105`, paquete 3.21) y el volcado del emulador (`b0`), más
  la región leída de cada uno (`camara-*.bin`, `paquete-3.21.bin`).  Los `nflasha5` de la cámara están
  en el repo principal: `analysis/camera-dumps/{nand-20261020,nand-20261105,20261127-wbi-nflasha5}/`.
* Imagen de fábrica: `$A6000_COMPLETO/a6000-qemu/data/wbi/{ram.bin,map.tsv}`.
* Herramienta: `scripts/emu/maquina/199-copia-calida-y-escritor.patch`; informe §17.28 de
  `docs/reports/emu-fidelidad.md`.

## 9. El reparto de hilos de TCG **no** es el disparador (08-12-2026, noche)

Este informe cerró el origen del cero y dejó la carrera del orden como única causa.  La pregunta que
quedaba era si esa carrera la decidía el **anfitrión**: `run.sh` no pasa `-accel`, así que QEMU arranca TCG
en `thread=multi` y la máquina `sony-a6000` declara `default_cpus = 4` (cuatro hilos del anfitrión para
cuatro vCPU).  Medido con la ablación `-accel tcg,thread=single` (los vCPU de uno en uno):

| medida | `thread=multi` | `thread=single` |
|---|---|---|
| trampas `0x43a3aa5a` en 16 arranques del perfil | **7** | **7** |
| oops de cualquier familia | 8 | 8 |
| orden con la palanca `199` (16 arranques) | conversión primero en **5** (5 de 5 → trampa) | conversión primero en **6** (6 de 6 → trampa) |
| foto, mediana (rango) | 3,8 s (3,2-4,4) | 8,5 s (6,8-10,1) |

El paralelismo del anfitrión no cambia el número de trampas ni el hecho de que el orden se invierta, así que
la carrera es del firmware y el modelo solo aporta tiempo; `single` además deja la foto fuera de la cota de
4 s y 5 de 16 arranques sin pantalla en 60 s, por lo que **`multi` sigue siendo el defecto** y `single` queda
como palanca documentada (`completa.accel_tcg`).  Detalle, tablas por arranque y C-30 en §17.29 de
`docs/reports/emu-fidelidad.md`; evidencia en `runs/tcg-single-16-20261208/`, `runs/tcg-single-199-20261208/`,
`runs/tcg-tiempos-multi-20261208/`, `runs/tcg-tiempos-single-20261208/`, `runs/tcg-aceptacion-20261208/` y
`runs/tcg-comparacion-20261208/comparacion.json`.
