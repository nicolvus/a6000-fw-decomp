from pathlib import Path
import sys, json
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/emu"))
import api
S = Path('/home/nicolas/Documents/a6000/work/camara-integrado/build/emu434/auto-t2/api.sock')
for a in sys.argv[1:]:
    print(json.dumps(api.cliente(S, json.loads(a), tope=900), ensure_ascii=False)[:3000])
