import sys,json,numpy as np
from pathlib import Path
R=Path("/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter")
sys.path.insert(0,str(R/"scripts/lut"))
import sosang_a6000 as S, cube_a6000 as C, film_userland as FU
SP=Path(sys.argv[1])
x2=np.load(SP/"x2.npy"); xyz2=np.load(SP/"xyz2.npy"); mk=np.load(SP/"mask.npy").reshape(-1)
cat={l["id"]:l for l in S.catalogo()}; looks=[cat[i] for i in FU.orden()]; npz=np.load(R/"analysis/lut/g97/looks.npz"); ids=list(npz["ids"])
ad=json.loads((R/"analysis/lut/g97/adaptador.json").read_text())
X=x2.reshape(-1,3)[mk]; Z=xyz2.reshape(-1,3)[mk]
def lab(a): return C.a_lab(a)
lb=lab(X); print("base  L %.1f C %.1f"%(lb[:,0].mean(),np.hypot(lb[:,1],lb[:,2]).mean()))
rows=[]
for k,lk in enumerate(looks):
    i=ids.index(lk["id"]); r={"q":npz["q"][i],"T":npz["T"][i]}
    real=np.load(SP/f"warp_{k:02d}.npy").reshape(-1,3)[mk]; ref=S.referencia(lk,Z); hw=S.aplica_hw(r,X)
    L=[lab(a) for a in (real,ref,hw)]
    st=lambda l:(l[:,0].mean(),np.hypot(l[:,1],l[:,2]).mean(),l[:,1].mean(),l[:,2].mean(),l[:,0].std())
    a,b,c=st(L[0]),st(L[1]),st(L[2])
    d=lambda p,q:float(C.de2000(p,q).mean())
    rows.append(dict(k=k,n=lk["nombre"][:18],dRR=d(real,ref),dRH=d(real,hw),dHR=d(hw,ref),real=a,ref=b,hw=c))
    print("%2d %-18s dE real-ref %4.1f real-hw %4.1f hw-ref %4.1f | L r/t/h %4.1f/%4.1f/%4.1f  C %4.1f/%4.1f/%4.1f  a* %5.1f/%5.1f/%5.1f b* %5.1f/%5.1f/%5.1f sdL %4.1f/%4.1f/%4.1f"%(k,lk["nombre"][:18],rows[-1]["dRR"],rows[-1]["dRH"],rows[-1]["dHR"],a[0],b[0],c[0],a[1],b[1],c[1],a[2],b[2],c[2],a[3],b[3],c[3],a[4],b[4],c[4]))
