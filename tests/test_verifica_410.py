from scripts.wbi.verifica_410 import arranque


def test_sellado_y_mezcla_no_acreditan_arranque_final():
    final = b"L: Kernel Jump[MODE#10 NR_RES#0]\n"
    previo = final.replace(b"#10", b"#11")
    warm = b"[    2.641378] WARMBOOT\n"
    assert arranque(previo, warm + b"SSBI Create Completed!") == "sellado"
    assert arranque(previo + final, warm) == "ambiguo"
    assert arranque(final, warm + b"SSBI Create Completed!") == "ambiguo"
    assert arranque(final, b"") == "incompleto"
    assert arranque(final, warm) == "directo"


def test_exige_paquete_sesion_y_observaciones(tmp_path, monkeypatch):
    import hashlib

    from scripts.wbi import verifica_410 as v

    dat = tmp_path / "prueba.dat"
    dat.write_bytes(b"prueba")
    monkeypatch.setattr(v, "DAT", hashlib.sha256(dat.read_bytes()).hexdigest())
    (tmp_path / "boottime.txt").write_text("L: Kernel Jump[MODE#10 NR_RES#0]\n")
    (tmp_path / "klog.txt").write_text("[    2.10] WARMBOOT\n")
    for acta in v.ACTAS:
        (tmp_path / f"{acta}.txt").write_text("OK\nobservación de prueba\n")
    assert v.evaluar(dat, tmp_path)[1] == 2
    (tmp_path / "instalacion.txt").write_text(f"OK\nversión de prueba {v.DAT}\n")
    assert v.evaluar(dat, tmp_path)[1] == 2
    (tmp_path / "imagen.txt").write_text("OK\nLCD_CONTINUO_S=60\nimagen en movimiento\n")
    assert v.evaluar(dat, tmp_path)[1] == 2
    (tmp_path / "imagen.txt").write_text("OK\nLCD_CONTINUO_S=75\nimagen en movimiento\n")
    assert v.evaluar(dat, tmp_path)[1] == 2
    ring = tmp_path / "anillo.bin"
    ring.write_bytes(b"[00003.000000] init\n[00068.000000] evento\n")
    assert v.evaluar(dat, tmp_path, anillo=ring)[1] == 2
    ring.write_bytes(b"[00091.450330] Mia CallForceOut(OFF) OK! (0)\n"
                     b"[00151.534872] setCautionOffFactor() OffFactor : OFF_BY_APO1\n")
    informe, rc = v.evaluar(dat, tmp_path, anillo=ring)
    # APO a 60 s tras pasar al visor: también lo hace una cámara sana; solo informa.
    assert rc == 2 and informe["lcd_apo"]["intervalo_s"] == 60.085
    (tmp_path / "video.txt").write_text("OK\n")
    assert v.evaluar(dat, tmp_path)[1] == 2
    (tmp_path / "video.txt").write_text("FALLO\nclip congelado\n")
    assert v.evaluar(dat, tmp_path)[1] == 1
    dat.write_bytes(b"alterado")
    assert v.evaluar(dat, None)[1] == 1


def test_arnes_admite_410_y_rechaza_bcd_invalido():
    from scripts.gui.harness.audita_cfw import version_bcd

    assert version_bcd(4, 0x10) and version_bcd(3, 0x99)
    assert not version_bcd(0xFA, 0x10) and not version_bcd(4, 0x1A)


def test_apo_aislado_y_salida_reactivada_no_son_la_regresion():
    from scripts.wbi.verifica_410 import ventana_lcd

    off = b"[00090.000000] Mia CallForceOut(OFF) OK! (0)\n"
    on = b"[00095.000000] Mia CallForceOut(ON) OK! (0)\n"
    apo = b"[00150.000000] setCautionOffFactor() OffFactor : OFF_BY_APO1\n"
    assert ventana_lcd(apo) == (None, 0)
    assert ventana_lcd(off + on + apo) == (None, 60)
    assert ventana_lcd(off + b"[00001.000000] inicio\n" + apo)[0] is None


def test_lcd_lee_pixeles_admite_ahorro_a_60s_y_detecta_apagado_antes(tmp_path):
    import subprocess

    from scripts.wbi.verifica_410 import prueba_optica

    escenarios = {"vivo": ("1", "visible"), "ahorro_60s": ("lt(T,60)", "visible"),
                  "apagado_30s": ("lt(T,30)", "patrón perdido"),
                  "negro": ("0", "sin evidencia suficiente"), "congelado": ("1", "patrón perdido")}
    for nombre, (encendido, esperado) in escenarios.items():
        clip = tmp_path / f"{nombre}.mp4"
        reloj = "min(T,60)" if nombre == "congelado" else "T"
        lum = f"16+210*({encendido})*mod(lt(X,W/2)+floor({reloj}/2),2)"
        subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i",
                        f"nullsrc=s=64x32:r=4:d=70,geq=lum='{lum}':cb=128:cr=128",
                        "-c:v", "mpeg4", str(clip)], check=True)
        assert prueba_optica(clip, "60:28:2:2")["resultado"] == esperado

    import hashlib

    from scripts.wbi.verifica_410 import evaluar

    dat = tmp_path / "ensayo.dat"
    dat.write_bytes(b"ensayo")
    sha = hashlib.sha256(dat.read_bytes()).hexdigest()
    (tmp_path / "instalacion.txt").write_text(f"OK\n{sha}\n")
    for nombre in ("silent", "video"):
        (tmp_path / f"{nombre}.txt").write_text("OK\nobservación simulada\n")
    (tmp_path / "boottime.txt").write_text("L: Kernel Jump[MODE#10 NR_RES#0]\n")
    (tmp_path / "klog.txt").write_text("[   2.10] WARMBOOT\n")
    ring = tmp_path / "anillo"
    ring.write_bytes(b"[00003.000000] inicio\n[00073.000000] evento\n")
    for nombre, codigo in (("vivo", 0), ("ahorro_60s", 0), ("apagado_30s", 1), ("negro", 2), ("congelado", 1)):
        assert evaluar(dat, tmp_path, sha, ring, tmp_path / f"{nombre}.mp4", "60:28:2:2")[1] == codigo
