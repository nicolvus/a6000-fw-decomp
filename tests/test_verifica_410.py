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
    assert v.evaluar(dat, tmp_path, anillo=ring)[1] == 0
    ring.write_bytes(b"[00091.450330] Mia CallForceOut(OFF) OK! (0)\n"
                     b"[00151.534872] setCautionOffFactor() OffFactor : OFF_BY_APO1\n")
    informe, rc = v.evaluar(dat, tmp_path, anillo=ring)
    assert rc == 1 and informe["lcd_apo"]["intervalo_s"] == 60.085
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
