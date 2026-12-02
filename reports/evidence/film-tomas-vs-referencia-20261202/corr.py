import re,sys,numpy as np
sys.path.insert(0,"scripts/lut")
import film_userland as FU
txt=[l for l in open(sys.argv[1]).read().split("\n")]
# unir líneas partidas
rows=[]
for l in txt:
    m=re.search(r"L r/t/h\s*([\d.]+)/\s*([\d.]+)/\s*([\d.]+)\s+C\s*([\d.-]+)/\s*([\d.-]+)/\s*([\d.-]+)\s+a\*\s*([\d.-]+)/\s*([\d.-]+)/\s*([\d.-]+)\s+b\*\s*([\d.-]+)/\s*([\d.-]+)/\s*([\d.-]+)",l)
    if m: rows.append([float(v) for v in m.groups()])
rows=rows[:38]; print(len(rows))
ids=FU.orden(); out=[]
for k,(i,r) in enumerate(zip(ids,rows)):
    rec=FU.RECIPELAB[FU.RECETA_DE[i]]; est,sat,con,nit,wb,kk,ab,gm,ev,dro=rec
    out.append((k,i[:22],ab,gm,sat,con,dro,wb,r[0]-r[1],r[3]-r[4],r[9]-r[10],r[6]-r[7]))
a=np.array([[o[2],o[3],o[4],o[5],o[6],o[7]==14,1] for o in out],float); 
for nm,j in (("dL",8),("dC",9),("db*",10),("da*",11)):
    y=np.array([o[j] for o in out]); c=np.linalg.lstsq(a,y,rcond=None)[0]; print(nm,"coef ab,gm,sat,con,dro,kelvin,1:",np.round(c,2),"R2 %.2f"%(1-((y-a@c)**2).sum()/((y-y.mean())**2).sum()))
print("dro dL medio:",{d:round(float(np.mean([o[8] for o in out if o[6]==d])),1) for d in (3,6)}, "n",{d:sum(o[6]==d for o in out) for d in (3,6)})
print("db* medio",round(float(np.mean([o[10] for o in out])),1),"dC medio",round(float(np.mean([o[9] for o in out])),1))
for o in out[:6]+out[10:12]: print(o)
