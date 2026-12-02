import sys,json,numpy as np,cv2
from pathlib import Path
from PIL import Image
R=Path("/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter")
sys.path.insert(0,str(R/"scripts/lut"))
import sosang_a6000 as S, cube_a6000 as C, film_userland as FU
SP=Path(sys.argv[1]); D=Path("/home/nicolas/Documents/a6000/test images/01-12-2026")
def load(f,box=4):
    return np.asarray(Image.open(f).convert("RGB").resize((6000//box,4000//box),Image.BOX),float)/255
x=load(D/"DSC04221.JPG"); xyz=np.load(SP/"xyz_full.npy") if (SP/"xyz_full.npy").exists() else None
b2=lambda a:a.reshape(500,2,750,2,3).mean((1,3))
x2=np.load(SP/"x2.npy"); xyz2=np.load(SP/"xyz2.npy")
cl=cv2.createCLAHE(3.0,(8,8)); sift=cv2.SIFT_create(6000)
def gray(a): return cl.apply((cv2.cvtColor((np.clip(a,0,1)*255).astype(np.uint8),cv2.COLOR_RGB2GRAY)))
gb=gray(x); kb,db=sift.detectAndCompute(gb,None)
cat={l["id"]:l for l in S.catalogo()}; looks=[cat[i] for i in FU.orden()]; npz=np.load(R/"analysis/lut/g97/looks.npz")
ids=list(npz["ids"]); res={}
mask_all=np.ones((500,750),bool)
for k,lk in enumerate(looks):
    f=4222+k+(1 if 4222+k>=4238 else 0); real=load(D/f"DSC0{f}.JPG")
    ka,da=sift.detectAndCompute(gray(real),None)
    m=[p for p,q in cv2.BFMatcher().knnMatch(da,db,k=2) if p.distance<0.75*q.distance]
    pa=np.float32([ka[p.queryIdx].pt for p in m]);pb=np.float32([kb[p.trainIdx].pt for p in m])
    H,inl=cv2.findHomography(pa,pb,cv2.RANSAC,3.0)
    w=cv2.warpPerspective(real,H,(1500,1000),flags=cv2.INTER_AREA)
    val=cv2.warpPerspective(np.ones((1000,1500),np.float32),H,(1500,1000))>0.99
    val=cv2.erode(val.astype(np.uint8),np.ones((9,9)))>0
    np.save(SP/f"warp_{k:02d}.npy",b2(w).astype(np.float32))
    mk=val.reshape(500,2,750,2).all((1,3)); mask_all&=mk
    res[k]=dict(f=f,inl=int(inl.sum()),n=len(m))
    print(k,f,lk["nombre"][:20],"inliers",int(inl.sum()),"/",len(m),"valid %.2f"%mk.mean(),flush=True)
np.save(SP/"mask.npy",mask_all); print("mask común",mask_all.mean())
