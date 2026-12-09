import sys, json
sys.path.insert(0, '/home/nicolas/Documents/a6000/work/auditoria-427-codex/scripts/emu')
import api
from pathlib import Path
S = Path('/home/nicolas/Documents/a6000/work/camara-integrado/build/emu434/snap-rest/api.sock')
for a in sys.argv[1:]:
    print(json.dumps(api.cliente(S, json.loads(a), tope=900), ensure_ascii=False)[:3000])
