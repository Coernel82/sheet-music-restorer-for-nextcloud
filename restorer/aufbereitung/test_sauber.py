"""python test_sauber.py : kuenstliche Seite, scharf (bleibt) und mit Scanfehlern (wird aufbereitet)"""
import numpy as np,cv2,sauber
rng=np.random.default_rng(1);q=25.
def seite(rau=0,welle=0.,korn=0,weich=0.):
    g=np.full((1200,3000),255,np.uint8);L=[]
    for t in range(3):
        ys=[200+t*350+i*q for i in range(5)];L.append((100,2900,ys,q))
        for y in ys:
            for x in range(100,2900):
                m=y+welle*q*np.sin(x/170);h=3+(rng.integers(-rau,rau+1) if rau else 0);g[int(round(m-h/2)):int(round(m-h/2))+max(1,h),x]=0
        for x in range(200,2800,160):cv2.ellipse(g,(x,int(ys[2])),(16,11),-20,0,360,0,-1);g[int(ys[2])-85:int(ys[2]),x+13:x+16]=0
    if weich:g=cv2.GaussianBlur(g,(0,0),weich)
    if korn:g=np.clip(g+rng.normal(0,korn,g.shape),0,255).astype(np.uint8)
    return g,L
for name,k,soll in(('scharf',{},True),('weich gerechnet',dict(weich=.8),True),('ausgefranst',dict(rau=1),False),('wellig',dict(welle=.05),False),('Korn',dict(korn=22),False)):
    g,L=seite(**k);m=sauber.masse(g,L,q);print(name,m,sauber.ist(m));assert sauber.ist(m)==soll,name
print('ok')
