"""La palanca mantiene la pulsación y reintenta: si no, el apagado se pierde.

Medido el 07-12-2026 con el chip de la cámara: al aceptar «PlayMemories» el invitado se suspende
(`PM: Syncing filesystems ... done` / `Suspending console(s)`), y una pulsación de palanca de 300 ms se
pierde (0 `sub-micro power off` en `runs/d33-final-1`, con la pantalla negra y el `P` de la transición).
Con 600 ms y reintento el apagado llega y el arranque en caliente siguiente es posible.
"""
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]


def test_apaga_mantiene_la_palanca_y_reintenta():
    texto = (RAIZ / "scripts/emu/completa.py").read_text(encoding="utf-8")
    assert "def apaga(self, espera: int = 30, intentos: int = 3) -> bool:" in texto
    assert 'self.tecla("o", 600)' in texto
    assert "for _ in range(intentos):" in texto
