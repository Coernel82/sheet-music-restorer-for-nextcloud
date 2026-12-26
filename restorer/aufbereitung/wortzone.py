"""Woerter ausserhalb der Notensysteme: dort gibt es keine Boegen. Ein Wort wird in halber Hoehe von vielen Buchstabenstrichen gekreuzt,
ein Bogen oder eine Verlaengerungslinie nur von einem oder zwei."""
import cv2,numpy as np
def finde(O,q,linien,noten):
    """O: Tinte 0..1, noten: Maske der Koepfe und Haelse -> Maske der Woerter"""
    H,W=O.shape;zone=np.ones((H,W),bool);aus=np.zeros((H,W),bool)
    for a,z,ys,_ in linien:zone[max(0,int(ys[0]-.5*q)):int(ys[-1]+.5*q)+1,max(0,int(a-q)):int(z+q)]=False
    m=((O>.3)&zone&~cv2.dilate(noten.astype(np.uint8),np.ones((3,3),np.uint8)).astype(bool)).astype(np.uint8)
    lang=cv2.dilate(cv2.morphologyEx(m,cv2.MORPH_OPEN,np.ones((1,int(1.8*q)),np.uint8)),np.ones((3,3),np.uint8));k=m&(1-lang)      # Verlaengerungslinien und Balken zaehlen nicht zum Wort
    n,l,st,_=cv2.connectedComponentsWithStats(cv2.morphologyEx(k,cv2.MORPH_CLOSE,np.ones((int(.35*q)|1,int(.55*q)|1),np.uint8)),connectivity=8);gut=[];kurz=[]
    for i in range(1,n):
        a,b,w,h=st[i,:4]
        if not(.55*q<h<2.4*q and .4*q<w<25*q):continue
        r=int(.4*q)
        if noten[max(0,b-r):b+h+r,max(0,a-r):a+w+r].any():continue      # an Notenkoepfen und Haelsen: Hilfslinien, Boegen im Akkord
        t=k[b:b+h,a:a+w]*(l[b:b+h,a:a+w]==i);f=t[int(.3*h):max(int(.3*h)+1,int(.8*h))];z=(np.diff(np.pad(f,((0,0),(1,1))).astype(np.int8),axis=1)==1).sum(1)
        if w>.8*q and np.quantile(z,.7)>=max(3,1.1*w/h):aus[b:b+h,a:a+w]=True;gut.append((a,b,w,h))
        elif w>.4*q and h>.8*q:kurz.append((a,b,w,h))
    for a,b,w,h in kurz:      # kurze Woerter ("it", "by") stehen mit sicheren Woertern in einer Zeile
        if sum(abs((b+h/2)-(c+g/2))<.6*q and .6<h/g<1.7 and max(a-(e+f),e-(a+w))<12*q for e,c,f,g in gut)>=2:aus[b:b+h,a:a+w]=True
    return aus
def nachlegen(x,m,O,q,zone,kaesten):
    """blasse, zerrissene Woerter: wo die Umrisse (m, doppelte Groesse) mehr als ein Achtel der gedruckten Tinte verloeren,
    bleibt das ganze Wort als Grauton stehen. kaesten: neu gesetzter Text -> (x ohne diese Woerter, Grauton, Anzahl)"""
    G=np.zeros(x.shape,np.float32)
    if zone.shape!=x.shape or not zone.any():return x,G,0
    O=np.clip(O,0,1).astype(np.float32);S=cv2.GaussianBlur(O,(0,0),max(.6,.03*q));mm=cv2.resize(m,(x.shape[1],x.shape[0]),interpolation=cv2.INTER_AREA)>0;da=cv2.dilate(mm.astype(np.uint8),np.ones((3,3),np.uint8))>0
    neu=np.zeros(x.shape,bool)
    for a,b,w,h in kaesten:neu[max(0,int(b-.2*h)):int(b+1.2*h),max(0,int(a-.2*h)):int(a+w+.2*h)]=True
    grund=float(np.quantile(S[~zone][::97],.6)) if (~zone).any() else 0.;t=max(.16,grund+.1);n,l,st,_=cv2.connectedComponentsWithStats(zone.astype(np.uint8));z=0;x=x.copy();r=int(.25*q);W=[]
    for i in range(1,n):
        a,b,w,h=st[i,:4];s=(slice(max(0,b-r),b+h+r),slice(max(0,a-r),a+w+r));f=~neu[s]&((l[s]==i)|(l[s]==0));d=(S[s]>t)&f&(l[s]==i);g=float(S[s][d].sum())
        if int(d.sum())>=.05*q*q:W.append((a,b,w,h,s,f,float(S[s][d&~da[s]].sum())>=.12*g))
    for a,b,w,h,s,f,riss in W:
        zeile=[v[6] for v in W if abs((v[1]+v[3]/2)-(b+h/2))<.7*q]      # eine Zeile sieht einheitlich aus
        if not riss and sum(zeile)<max(1,.15*len(zeile)):continue
        G[s]=np.where(f&(S[s]>t),np.clip(O[s]*1.35,0,1),G[s]);x[s]=np.where(f,0,x[s]);z+=1
    return x,G,z
