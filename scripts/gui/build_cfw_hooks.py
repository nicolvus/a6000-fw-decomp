"""G27 — gancho de arranque de `pp_ram.sh` en `s_start_android.sh` (el mismo texto que el CFW 3.56–3.59, G18).
G127 — gancho de arranque del vigilante del de-squeeze (`LUT/desqueeze_watch.sh` de la SD), con el mismo ancla.
FILM-16 — gancho del vigilante del grano (`LUT/grano_watch.sh`), pegado al del de-squeeze."""

ANCLA = "insmod /usr/kmod/usbg_adb.ko"
GANCHO = ("# G18: gammas de Picture Profile en la RAM del núcleo (comprueba los bytes originales antes de escribir)\n"
          "( /usr/bin/pp_ram.sh > /android/data/pp_ram.log 2>&1 ) &\n\n")

# G127: una línea. El `trap '' HUP` del subshell es la pieza medida en el emulador (G29: un `( … ) &` pelado muere
# al salir el shell de arranque) y el busybox de la cámara no trae `setsid` ni `nohup` (91 applets). Si no hay SD,
# `/bin/sh` no encuentra el script, se queja en el log y ya está: el arranque de Android no depende de esta línea.
GANCHO_WATCH = ("# G127: de-squeeze de los clips OpenGate en cuanto la SD aparezca (el vigilante espera; no bloquea)\n"
                "( trap '' HUP; exec /bin/sh /android/mnt/sdcard/LUT/desqueeze_watch.sh ) >/tmp/desqueeze_watch.log 2>&1 &\n\n")


# FILM-16: la misma forma que el del de-squeeze (subshell con `trap '' HUP` y `exec`), una línea más. Sin SD,
# `/bin/sh` no encuentra el script y se queja en su log: el arranque de Android no depende de esto.
GANCHO_GRANO = ("# FILM-16: grano de las fotos nuevas en cuanto la SD aparezca (el vigilante espera; no bloquea)\n"
                "( trap '' HUP; exec /bin/sh /android/mnt/sdcard/LUT/grano_watch.sh ) >/tmp/grano_watch.log 2>&1 &\n\n")


def con_gancho_ram(script: str) -> str:
    assert script.count(ANCLA) == 1 and "pp_ram.sh" not in script, "s_start_android.sh inesperado"
    return script.replace(ANCLA, GANCHO + ANCLA)


def con_gancho_desqueeze(script: str) -> str:
    assert script.count(ANCLA) == 1 and "desqueeze_watch" not in script, "s_start_android.sh inesperado"
    return script.replace(ANCLA, GANCHO_WATCH + ANCLA)


def con_gancho_grano(script: str) -> str:
    """El del grano se ancla en el del de-squeeze (que a su vez se ancla en `ANCLA`), así que va **pegado**."""
    assert script.count(GANCHO_WATCH) == 1 and "grano_watch" not in script, "sin el gancho del de-squeeze"
    return script.replace(GANCHO_WATCH, GANCHO_WATCH + GANCHO_GRANO)


def con_vigilantes(script: str) -> str:
    """Los dos vigilantes de la SD, en orden (de-squeeze y grano): lo que llama la build."""
    return con_gancho_grano(con_gancho_desqueeze(script))
