from scipy.optimize import least_squares
import sys,json,numpy as np
from pathlib import Path
R=Path("/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter")
sys.path.insert(0,str(R/"scripts/lut"))
import sosang_a6000 as S, cube_a6000 as C, film_userland as FU
SP=Path(sys.argv[1])
x2=np.load(SP/"x2.npy"); mk=np.load(SP/"mask.npy").reshape(-1)
cat={l["id"]:l for l in S.catalogo()}; looks=[cat[i] for i in FU.orden()]; npz=np.load(R/"analysis/lut/g97/looks.npz"); ids=list(npz["ids"])
X=x2.reshape(-1,3)[mk]
rng=np.random.default_rng(1); sel=rng.permutation(len(X))[:60000]
NOD=np.linspace(0,1,9)
def curva(p,u): # p: 9 valores crecientes (acumulados)
    return np.interp(np.clip(u,0,1),NOD,np.cumsum(np.abs(p)))
def modelo(p,h):
    M=p[:9].reshape(3,3); l=C.a_lineal(h)@M.T
    d=C.de_lineal(np.clip(l,0,None))
    out=np.empty_like(d)
    for c in range(3): out[:,c]=np.interp(np.clip(d[:,c],0,1),NOD,p[9+9*c:18+9*c])
    return out
def ajusta(h,t,tipo):
    p0=np.concatenate([np.eye(3).ravel(),np.tile(NOD,3)])
    if tipo=="diag":
        f=lambda q: modelo(np.concatenate([np.diag(q[:3]).ravel(),np.tile(NOD,3)]),h).ravel()-t.ravel(); r=least_squares(f,[1,1,1]); return np.concatenate([np.diag(r.x).ravel(),np.tile(NOD,3)])
    if tipo=="M":
        f=lambda q: modelo(np.concatenate([q,np.tile(NOD,3)]),h).ravel()-t.ravel(); r=least_squares(f,np.eye(3).ravel()); return np.concatenate([r.x,np.tile(NOD,3)])
    f=lambda q: (modelo(q,h)-t).ravel(); r=least_squares(f,p0,max_nfev=60); return r.x
if __name__=="__main__":
    for k in (2,5,13,20,29,32,37):
        lk=looks[k]; i=ids.index(lk["id"]); r={"q":npz["q"][i],"T":npz["T"][i]}
        hw=S.aplica_hw(r,X)[sel]; real=np.load(SP/f"warp_{k:02d}.npy").reshape(-1,3)[mk][sel]
        out=[lk["nombre"][:16].ljust(16),"sin %.1f"%C.de2000(real,hw).mean()]
        for tipo in ("diag","M","M+curvas"):
            p=ajusta(hw,real,tipo); out.append("%s %.1f"%(tipo,C.de2000(real,modelo(p,hw)).mean()))
            if tipo=="diag": out.append("g=%s"%np.round(np.diag(p[:9].reshape(3,3)),2))
        print(*out,flush=True)
