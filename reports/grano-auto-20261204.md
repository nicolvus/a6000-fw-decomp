# El grano, sin PC: la cámara aplica sola el grano a las fotos nuevas (04-12-2026)

**Lo que faltaba:** `LUT/lutdcim.sh` solo se lanzaba por telnet. Ahora lo lanza la propia cámara al arrancar,
con el mismo patrón que el vigilante del de-squeeze (G127): una línea más en `s_start_android.sh`, un vigilante
en la SD y el estado en `/tmp`. La copia con grano aparece sola en `LUT_OUT/<lut>/g<intensidad>/` y el original
no se toca.

## 1. Las dos líneas del firmware

`scripts/gui/build_cfw_hooks.py` gana `GANCHO_GRANO` y dos funciones: `con_gancho_grano()` (se ancla en el
bloque del de-squeeze y comprueba que no esté ya) y `con_vigilantes()`, que es lo que llama la build
(`build_cfw_film.build_files`). Idempotente y con `assert`: aplicar dos veces revienta.

```diff
@@ -47,6 +47,9 @@
 fi
 cd -
 
 # G127: de-squeeze de los clips OpenGate en cuanto la SD aparezca (el vigilante espera; no bloquea)
 ( trap '' HUP; exec /bin/sh /android/mnt/sdcard/LUT/desqueeze_watch.sh ) >/tmp/desqueeze_watch.log 2>&1 &
 
+# FILM-16: grano de las fotos nuevas en cuanto la SD aparezca (el vigilante espera; no bloquea)
+( trap '' HUP; exec /bin/sh /android/mnt/sdcard/LUT/grano_watch.sh ) >/tmp/grano_watch.log 2>&1 &
+
 insmod /usr/kmod/usbg_adb.ko
```

Las **dos** líneas nuevas son la del grano (comentario + llamada, 195 B). El resto del fichero queda idéntico
byte a byte al de Sony: `con_vigilantes(original).replace(GANCHO_WATCH, "").replace(GANCHO_GRANO, "") == original`
y el delta de tamaño es exactamente `len(GANCHO_WATCH) + len(GANCHO_GRANO)` (prueba
`test_los_dos_ganchos_dejan_el_resto_identico_byte_a_byte`).

## 2. El vigilante (`LUT/grano_watch.sh`)

```sh
SD=${GRANO_SD:-/android/mnt/sdcard}
GRANO=${FILM_GRANO:-/tmp/film_grano}      # lo escribe el menú Film → Grano; sin fichero = intensidad 0
trap '' HUP
visto() { ... }                            # igual que el del de-squeeze: `read`, sin `grep -x`
while :; do
  g=$(cat "$GRANO" 2>/dev/null | sed 's/[^0-9]//g')
  if [ "$g" -ge 1 ] 2>/dev/null && [ -f "$SD/LUT/lutdcim.sh" ] && [ -w /tmp ]; then
    f=$(ls -t "$SD"/DCIM/*/*.JPG 2>/dev/null | sed -n '1p')    # solo la más reciente (`ultima`)
    t=$(date -r "$f" +%s) || ...                               # ≥10 s quieta: la que se escribe cambia de fecha
    visto "$t" "$f" || { /bin/sh "$SD/LUT/lutdcim.sh" LUT/LUT1.cube 98 ultima; echo "$t $f" >>"$EST"; }
  fi
  sleep "$CADA"                            # 20 s por defecto
done
```

* Espera a la SD (`$SD/LUT/lutdcim.sh`) y a que la foto más reciente lleve **≥10 s** sin cambiar de fecha.
* **Sin `/tmp/film_grano` no hace nada** (intensidad 0 = sin grano), y con `0` escrito tampoco.
* Estado `fecha ruta` en `/tmp/grano_watch.estado`, nunca en la tarjeta; una pasada por foto.
* `sd_textura.py` mete ahora `LUT/grano_watch.sh` en el equipo de la SD (`--lista` lo documenta).

## 3. Bug que encontró la prueba: la cámara no tiene `head` ni `tr`

El busybox de la cámara (1.13.4) trae **91 applets** y entre ellos **no están `head` ni `tr`**; en `/usr/bin` del
paquete 4.28 tampoco hay binarios sueltos con esos nombres (medido: `ls build/cmp/t428/bin` y `busybox` del
rootfs). Y `lutdcim.sh` usaba los dos:

| Uso | En la cámara | Arreglo |
|---|---|---|
| `G=$(cat /tmp/film_grano \| tr -dc 0-9)` | `tr` no existe → `G` vacío → **sin grano nunca** | `sed 's/[^0-9]//g'` |
| `LIBRE=$(sed … \| tr -dc 0-9)` | igual → el control de memoria no se hacía | `sed 's/[^0-9]//g'` |
| `lista=$(ls -t … \| head -n 1)` | `head` no existe → **`ultima` no procesaba nada** | `sed -n '1p'` |

Los tests de host no lo veían porque usan las órdenes de GNU. Queda un guardián estático
(`test_los_scripts_de_la_sd_no_usan_ordenes_que_la_camara_no_tiene`) sobre `lutdcim.sh` y `grano_watch.sh` con la
lista `head, tr, awk, find, setsid, nohup`.

## 4. El paquete 4.28 reconstruido

Misma receta (documentada en el informe del de-squeeze, §3), y esta vez solo cambia el script de arranque:

| Dato | Valor |
|---|---|
| `firmware_packed.dat` | sha256 **`7a63f6974873507112622f7a9c0abab1401c669da7b1a2213849ef0f2c1b6118`** |
| Miembros que cambian (de 106) | `0700_part_image/dev/nflasha15` y `0701_part_image_sum/part_image.sum` — nada más |
| `nflasha15` | 85 999 104 B → **85 995 008 B** (comprimido; el ext2 de dentro crece **solo** +195 B, verificado fichero a fichero: 715 ficheros, el único distinto es `bin/s_start_android.sh`) |
| Línea de `part_image.sum` | `0,3b9126ec,05202e00,000001a4,00000000,000003e8,root,root,-1,-1,dev/nflasha15,` |
| `verifica_cfw428.py --reconstruye --dat` | `todo_ok: true`, `dat.igual_al_tar: true`, `reconstruye.iguales: true` |

El `cfw428-final` entregado (`b49045a6…ea01`) **no se ha tocado**.

## 5. Prueba de punta a punta, sin órdenes externas

`scripts/lut/prueba_grano_arranque.py` reutiliza el arnés del de-squeeze (`unshare -r -m` + `binfmt_misc` privado
+ `chroot` + `qemu-arm`) y monta: el `/usr/bin/s_start_android.sh` **del `.dat`**, el `/bin/busybox` real de la
cámara, `LUT/{lutjpg,LUT1.cube (identidad 17³),lutdcim.sh,grano_watch.sh}`, una foto de verdad
(`DCIM/100MSDCF/FOTO.JPG`, 600×400, 10 891 B) y `/tmp/film_grano` con `7`.

```bash
$P scripts/lut/prueba_grano_arranque.py --verboso
# evidencia: reports/evidence/film-grano-auto-20261204/grano-chroot.{txt,json}
```

| Comprobación | Medida |
|---|---|
| el script del `.dat` lleva los dos ganchos y arranca el vigilante solo | `/tmp/grano_watch.log`: `grano: inicio … pid 586450` |
| el padre termina | `s_start_android.sh` devuelve 0 y sale |
| el vigilante **sobrevive** al padre y a un `SIGHUP` | vivo con `kill -0` después de ambos |
| la copia aparece sola | `LUT_OUT/LUT1/g7/100MSDCF_FOTO.JPG`, 47 369 B |
| lleva grano | σ(copia − original) **1,039** LSB; σ del paso alto 0,323 → 0,649 |
| **es la de grano 7, byte a byte** | sha256 igual al control del mismo binario en el host con `-t 7,0,0,0` (`02bd26ea…`); sin `-t` el control da 28 043 B, σ 0,0 |
| el original no se toca | sha256 `a950ed35…` antes y después |
| la foto recién escrita no se toca | `FOTO2.JPG` con fecha de ahora: sin copia a los 4 s y sha intacto |
| no repite | una vuelta más: la carpeta `g7` no gana ficheros y el estado sigue con 1 línea |
| sin `/tmp/film_grano` no hace nada | `--sin-grano`: ni copia, ni `LUT_OUT`, ni estado |

## 6. Pruebas

```
$ pytest tests/lut/test_grano_arranque.py -q
....                                                     [100%]
4 passed in 128.74s
```

`tests/gui/test_cfw_boot_hook.py` cubre los dos ganchos (una vez cada uno, pegados, resto idéntico byte a byte,
sin SD no rompen el arranque, y lo que viaja en el `.dat` es ese texto).

## 7. Qué queda para cámara real

1. **`ps` del vigilante en la cámara** a los 30 s y a los 5 min (`/bin/ps | grep grano_watch`) y
   `cat /tmp/grano_watch.log`. En el emulador no hay `ps`: el proceso se comprueba por PID desde el host.
2. Que `/tmp` de la cámara (vfat) deje ejecutar `/tmp/lutjpg` y que el grano se vea como se espera en una foto
   de 24 MP (aquí 600×400 y qemu-arm: ~0,3 s; en la Cortex-A5, medido antes con 24 MP, eran ~8 s por foto).
3. Que el menú Film → Grano escriba `/tmp/film_grano` **antes** de que el vigilante mire (si se cambia el grano
   después de guardar la foto, la copia se queda con el valor anterior: el vigilante no rehace).
4. Que el lote no estorbe mientras la cámara guarda la siguiente foto (aquí la ventana de 10 s lo cubre).
5. El grano en vídeo/LV sigue fuera de esta vía (solo procesa `DCIM/*/*.JPG`), como en FILM-16-GRANO.
