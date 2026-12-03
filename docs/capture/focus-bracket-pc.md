# Focus bracketing con la API remota (03-12-2026)

Sin cámara, sin firmware ejecutado, sin tocar RAM. Código: `tools/eye-af/eyeaf/bracket.py`;
pruebas: `tests/test_eye_af_bracket.py` (9).

## 1. Qué había ya y qué se verificó

La vía **en cámara** está en `docs/gui/g57-focus-bracket.md` (rama `emu-wbi-100`, worktree
`~/Documentos/a6000/a6000-main`; **no** está en este árbol): menú «Focus Bracket» + cueva `fb_paso`
que llama a la primitiva `0x43adb5e6` (comando de lente `0x1D`, paso s16). Estado comprobado el
03-12-2026:

- código presente en las ramas `eye-af-live`, `eye-af-native-2` y `eyeaf-cfw` (commits `e7d04d16`
  y `94127f01`) y en el worktree `~/Documentos/a6000/a6000-main` (`emu-wbi-100`), **no** en `main`;
- su test de Unicorn (`-k "focus or bracket or g57"`) → **1 passed** y el script de la cueva → **OK**
  (ambos dentro de `~/Documentos/a6000/a6000-main`) (bytes de la primitiva idénticos al original, cueva
  a cero, N = 5 con cada paso ⇒ 4 tramas `1D pp pp 00 26` en Unicorn).

Pero la cueva **no tiene invocador**: `FOCUSSHIFT-HOOK` (fin de captura) sigue abierto, y g61 §6
documenta por qué no vale engancharla desde `libObj`. Con eso, la vía en cámara mueve el enfoque
pero no dispara la serie: no completa el bracketing por sí sola.

## 2. Vía PC (esta sesión): punto de AF por toque + disparo

La API remota de la cámara (app *Smart Remote Control*) no expone ningún «mueve el enfoque N
pasos», pero sí `setTouchAFPosition` ([orb_touchaf](../../analysis/eyeaf/orb_touchaf.md)): al mover
el punto de AF, la cámara enfoca a la distancia del objeto que hay en ese punto, así que el plano
de enfoque cambia. El bucle es entonces trivial y no necesita firmware:

1. `setTouchAFPosition(x, y)` en un punto del recorrido (porcentaje 0..100 del encuadre).
2. esperar `--settle` s a que el motor llegue.
3. `actTakePicture` y descargar la imagen que devuelve la URL.

`python -m eyeaf.bracket --host 192.168.1.29 --shots 7 --from 30 --to 70 --axis y --out fotos/`
deja `fb-001.jpg … fb-007.jpg` con el foco recorrido en vertical; `--axis x` lo recorre en
horizontal. `sweep(n, a, b)` reparte los puntos; `run_bracket(...)` es la misma función sin CLI.

## 3. Evidencia (sin cámara)

- `tests/test_eye_af_bracket.py`: barrido (extremos, n=1, rangos imposibles), 3 tomas ⇒ 3
  `setTouchAFPosition` (50,30/50,50/50,70) + 3 disparos + 3 JPEG descargados idénticos al de la
  cámara falsa, eje `x`, sin carpeta no descarga, `AFResult:false` no impide la toma, eje inválido,
  CLI (3 tomas) y `--shots 0` ⇒ código 2.
- Comando real contra `tools/eye-af/fake_camera.py` (puerto 8899): 5 tomas `y=30…70`, `AF:ok`,
  cinco ficheros escritos.
- `pytest tests/test_eye_af_{api,loop,bracket,grids}.py` → 45 passed; `ruff` y `mypy` limpios en lo
  tocado. `fake_camera` gana `af_result`, contador `shots` y `GET /photo.jpg`.

## 4. Límites (NO_VERIFICADO)

- **Los pasos no son equidistantes en dioptrías**: el plano de enfoque depende de la distancia del
  objeto que cae en cada punto, no de un paso de motor. Sirve para apilar una escena con
  profundidad; no es un barrido fijo ni reproducible en metros. El paso de motor de verdad es el
  de g57 (`0x1D`), aún sin invocador.
- **Semántica real del toque** (H2): si la A6000 hace AF puntual, continuo o solo reposiciona el
  marco sigue sin probarse en cámara. Con AF-C y sujeto estático la serie debería salir; con AF
  desactivado no habría cambio de plano.
- No se fija `setFocusMode`: si la cámara está en MF, el punto de AF no mueve el enfoque.
- La imagen descargada es el JPEG de cámara (no RAW) y `actTakePicture` puede tardar: `--settle` y
  el tiempo de disparo no están medidos en la A6000.
