import sys,json,numpy as np
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from scipy.optimize import least_squares
R=Path("/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter")
sys.path.insert(0,str(R/"scripts/lut"))
import sosang_a6000 as S, cube_a6000 as C, film_userland as FU
SP=Path(sys.argv[1]); OUT=Path(sys.argv[2]); OUT.mkdir(parents=True,exist_ok=True)
NOD=np.linspace(0,1,9)
def modelo(p,h):
    M=p[:9].reshape(3,3); d=C.de_lineal(np.clip(C.a_lineal(h)@M.T,0,None)); out=np.empty_like(d)
    for c in range(3): out[:,c]=np.interp(np.clip(d[:,c],0,1),NOD,p[9+9*c:18+9*c])
    return out
def inversa(p,y):
    M=np.linalg.inv(p[:9].reshape(3,3)); d=np.empty_like(y)
    for c in range(3):
        v=np.maximum.accumulate(p[9+9*c:18+9*c])+np.arange(9)*1e-6; d[:,c]=np.interp(np.clip(y[:,c],0,1),v,NOD)
    return np.clip(C.de_lineal(np.clip(C.a_lineal(d)@M.T,0,None)),0,1)
def ajusta(h,t):
    p0=np.concatenate([np.eye(3).ravel(),np.tile(NOD,3)])
    f=lambda q:(modelo(q,h)-t).ravel(); return least_squares(f,p0,max_nfev=60).x
def trabajo(a):
    look,ad,foto,p=a
    f0=S.objetivo(look,ad)
    S.objetivo=lambda l,ad_:(lambda x:inversa(p,f0(x)))
    return look["id"],S.ajusta_look(look,ad,foto)
if __name__=="__main__":
    x2=np.load(SP/"x2.npy"); xyz2=np.load(SP/"xyz2.npy"); m2=np.load(SP/"mask.npy"); mk=m2.reshape(-1)
    cols=np.tile(np.arange(750),500)[mk]; izq=cols<375
    cat={l["id"]:l for l in S.catalogo()}; looks=[cat[i] for i in FU.orden()]; npz=np.load(R/"analysis/lut/g97/looks.npz"); ids=list(npz["ids"])
    ad=json.loads((R/"analysis/lut/g97/adaptador.json").read_text())
    X=x2.reshape(-1,3)[mk]; Z=xyz2.reshape(-1,3)[mk]
    sel=np.random.default_rng(1).permutation(len(X))
    arws=sorted((R.parent/"test images").glob("DSC035*.ARW"))[:4]
    foto=np.concatenate([S.pixeles(arws,3000),X[sel[:3000]]])
    P={};info={}
    for k,lk in enumerate(looks):
        i=ids.index(lk["id"]); r={"q":npz["q"][i],"T":npz["T"][i]}
        hw=S.aplica_hw(r,X); real=np.load(SP/f"warp_{k:02d}.npy").reshape(-1,3)[mk]; ref=S.referencia(lk,Z)
        tr=np.where(izq)[0][::6]; te=np.where(~izq)[0][::6]
        p_i=ajusta(hw[tr],real[tr]); ho=float(C.de2000(real[te],modelo(p_i,hw[te])).mean())
        p=ajusta(hw[sel[:60000]],real[sel[:60000]]); ins=float(C.de2000(real,modelo(p,hw)).mean())
        P[lk["id"]]=p; info[lk["id"]]=dict(nombre=lk["nombre"],k=k,de_real_ref=float(C.de2000(real,ref).mean()),de_real_hw=float(C.de2000(real,hw).mean()),de_G_dentro=ins,de_G_fuera=ho)
        print(k,lk["nombre"][:20],"G dentro %.1f fuera %.1f"%(ins,ho),flush=True)
    with ProcessPoolExecutor(8) as ex: res=dict(ex.map(trabajo,[(lk,ad,foto,P[lk["id"]]) for lk in looks]))
    for k,lk in enumerate(looks):
        r=res[lk["id"]]; p=P[lk["id"]]; Tn=r["T"]
        nuevo=S.aplica_hw(r,X); pred=modelo(p,nuevo); ref=S.referencia(lk,Z)
        info[lk["id"]].update(de_nuevo_pred_ref=float(C.de2000(pred,ref).mean()),de_nuevo_hw_ref=float(C.de2000(nuevo,ref).mean()),curva=r["curva"],de_medio_ajuste=r["de_medio"])
        print(k,lk["nombre"][:20].ljust(20),"real-ref %.1f -> pred-ref %.1f (suelo hw-ref %.1f)"%(info[lk["id"]]["de_real_ref"],info[lk["id"]]["de_nuevo_pred_ref"],info[lk["id"]]["de_nuevo_hw_ref"]),flush=True)
    old=np.load(R/"analysis/lut/g97/looks.npz")
    q=np.stack([res[l["id"]]["q"] for l in looks]);T=np.stack([res[l["id"]]["T"] if res[l["id"]]["T"] is not None else np.arange(1024,dtype=np.uint16) for l in looks])
    np.savez_compressed(OUT/"looks.npz",ids=np.array([l["id"] for l in looks]),nombres=np.array([l["nombre"] for l in looks]),q=q,T=T,curva=np.array([res[l["id"]]["curva"] for l in looks]))
    np.savez_compressed(OUT/"G_receta.npz",ids=np.array([l["id"] for l in looks]),p=np.stack([P[l["id"]] for l in looks]))
    json.dump(info,open(OUT/"informe.json","w"),indent=1,ensure_ascii=False)
