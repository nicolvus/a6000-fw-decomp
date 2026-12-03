import sys,json,numpy as np,cv2,rawpy
from pathlib import Path
from PIL import Image
R=Path("/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter")
sys.path.insert(0,str(R/"scripts/lut"))
import sosang_a6000 as S, cube_a6000 as C
SP=Path(sys.argv[1]); D=Path("/home/nicolas/Documents/a6000/test images/01-12-2026")
def load(f,box):
    im=Image.open(f).convert("RGB"); return np.asarray(im.resize((6000//box,4000//box),Image.BOX),float)/255
x=load(D/"DSC04221.JPG",4)                       # 1500x1000
with rawpy.imread(str(D/"DSC04262.ARW")) as r:
    xyz=r.postprocess(output_color=rawpy.ColorSpace.XYZ,gamma=(1,1),no_auto_bright=True,use_camera_wb=True,output_bps=16,half_size=True,user_flip=0)
xyz=S.registra(xyz.astype(np.float32)/65535,x)
ad=json.loads((R/"analysis/lut/g97/adaptador.json").read_text())
g=S._ganancia(ad,x,xyz); print("ganancia",g); xyz=xyz*g
# a 750x500
b2=lambda a:a.reshape(500,2,750,2,3).mean((1,3))
x2,xyz2=b2(x),b2(xyz)
np.save(SP/"x2.npy",x2); np.save(SP/"xyz2.npy",xyz2)
g1=lambda a:cv2.cvtColor((np.clip(a,0,1)*255).astype(np.uint8),cv2.COLOR_RGB2GRAY).astype(np.float32)
import film_userland as FU
cat={l["id"]:l for l in S.catalogo()}
looks=[cat[i] for i in FU.orden()]; npz=np.load(R/"analysis/lut/g97/looks.npz")
print(len(looks),list(npz["ids"])[:3],[l["id"] for l in looks][:3])
res={}
shift_all=[]
for k,lk in enumerate(looks):
    i=list(npz["ids"]).index(lk["id"]); r={"q":npz["q"][i],"T":npz["T"][i]}
    real=b2(load(D/f"DSC0{4222+k+(1 if 4222+k>=4238 else 0)}.JPG",4))
    sh,_=cv2.phaseCorrelate(g1(x2),g1(real))
    Z=xyz2.reshape(-1,3);X=x2.reshape(-1,3)
    ref=S.referencia(lk,Z);hw=S.aplica_hw(r,X);ideal=S.objetivo(lk,ad)(X);rl=real.reshape(-1,3)
    res[lk["id"]]=dict(nombre=lk["nombre"],file=4222+k+(1 if 4222+k>=4238 else 0),shift=[round(float(s),2) for s in sh],
       de_real_ref=float(C.de2000(rl,ref).mean()),de_real_hw=float(C.de2000(rl,hw).mean()),de_hw_ref=float(C.de2000(hw,ref).mean()),de_real_base=float(C.de2000(rl,X).mean()),
       Lm=[float(a.mean()) for a in (rl,ref,hw)])
    np.savez_compressed(SP/f"look_{k:02d}.npz",real=real.astype(np.float32),ref=ref.reshape(500,750,3).astype(np.float32),hw=hw.reshape(500,750,3).astype(np.float32))
    print(k,lk["nombre"][:22].ljust(22),res[lk["id"]]["file"],"sh",res[lk["id"]]["shift"],"dE real-ref %.1f real-hw %.1f hw-ref %.1f real-base %.1f"%(res[lk["id"]]["de_real_ref"],res[lk["id"]]["de_real_hw"],res[lk["id"]]["de_hw_ref"],res[lk["id"]]["de_real_base"]),"lum real/ref/hw %.2f %.2f %.2f"%tuple(res[lk["id"]]["Lm"]),flush=True)
json.dump(res,open(SP/"res.json","w"),indent=1)
