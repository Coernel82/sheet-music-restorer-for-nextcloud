"""Handschriftlicher Liedtext zwischen den Systemen. Ein Satzprogramm druckt jeden Buchstaben gleich: fast jede gedruckte Glyphe
hat auf der Seite einen Zwilling. Von Hand geschrieben gleicht keine der anderen. Nur ganze Textzeilen zaehlen, und erst mehrere
solche Zeilen auf einer Seite gelten als Handschrift; im Zweifel bleibt die Maske leer und die Stelle wird als unsicher gemeldet."""
import cv2,numpy as np
ZWILLING=.85      # Korrelation, ab der zwei Glyphen als dieselbe Drucktype gelten
def _glyphen(O,q,linien):
    H,W=O.shape;zone=np.ones((H,W),bool)
    for a,e,ys,_ in linien:zone[max(0,int(ys[0]-.4*q)):int(ys[-1]+.4*q)+1,max(0,int(a-q)):int(e+q)]=False
    n,l,st,_=cv2.connectedComponentsWithStats((O>.4).astype(np.uint8))
    w,h=st[:,2],st[:,3];idx=np.flatnonzero((h>.35*q)&(h<2.6*q)&(w>.08*q)&(w<10*q));idx=idx[idx>0];S=st[idx]
    V=np.zeros((len(idx),576),np.float32)
    for k,i in enumerate(idx):
        a,b,cw,ch=st[i,:4];p=(O[b:b+ch,a:a+cw]*(l[b:b+ch,a:a+cw]==i)).astype(np.float32)
        v=np.pad(cv2.resize(p,(20,20),interpolation=cv2.INTER_AREA),2).ravel();v=v-v.mean();V[k]=v/(np.linalg.norm(v)+1e-6)
    tw=np.zeros(len(idx));w,h=S[:,2].astype(np.float32),S[:,3].astype(np.float32)
    o=np.argsort(h,kind='stable');V,w,h=V[o],w[o],h[o]      # nach Hoehe: ein Zwilling ist gleich hoch, also nur ein Ausschnitt zu vergleichen
    for a in range(0,len(idx),500):      # blockweise, der Arbeitsspeicher ist knapp
        hb=h[a:a+500];lo,hi=np.searchsorted(h,hb[0]*.9-2),np.searchsorted(h,hb[-1]*1.12+3,'right')
        C=V[a:a+500]@V[lo:hi].T;C[(np.abs(w[a:a+500,None]-w[lo:hi])>.1*w[a:a+500,None]+2)|(np.abs(hb[:,None]-h[lo:hi])>.08*hb[:,None]+2)]=0
        C[np.arange(len(hb)),a-lo+np.arange(len(hb))]=0;tw[o[a:a+500]]=C.max(1)
    frei=zone[np.minimum(H-1,S[:,1]+S[:,3]//2),np.minimum(W-1,S[:,0]+S[:,2]//2)]
    return l,idx,S,tw,frei,zone
def _zeilen(S,frei,q):
    Z=[];W=[]      # W: (rechtes Ende, Hoehe, Mitte) je Zeile, nur beim Anhaengen neu gerechnet
    for k in sorted(np.flatnonzero(frei),key=lambda k:S[k,0]):
        a,b,w,h=S[k,:4];best=None
        for i,(e,mh,my) in enumerate(W):
            d=a-e
            if d<4*q and abs(b+h/2-my)<.6*max(mh,.7*h) and(best is None or d<best[0]):best=(d,i)
        if best:i=best[1];Z[i].append(k)
        else:i=len(Z);Z.append([k]);W.append(None)
        t=S[Z[i][-6:]];W[i]=(a+w,float(np.median(t[:,3])),float(np.median(t[:,1]+t[:,3]/2)))
    return Z
def _grundlinie(S,G,q):
    """Anteil der Glyphen, die auf einer gemeinsamen Geraden stehen (Satz: fast alle ausser Unterlaengen)"""
    x=S[G,0]+S[G,2]/2;u=(S[G,1]+S[G,3]).astype(float);best=(9e9,0.)
    for i in range(len(G)):
        for j in range(i+1,len(G)):
            if x[j]-x[i]<q:continue
            s=(u[j]-u[i])/(x[j]-x[i])
            if abs(s)>.08:continue
            d=np.abs(u-u[i]-s*(x-x[i]));v=np.minimum(d,.12*q).sum()
            if v<best[0]:best=(v,float((d<=.05*q).mean()))
    return best[1]
def beurteile(tinte,q,linien):
    """-> (bool-Maske sicher handgeschriebener Woerter, Liste unsicherer Kaesten (x0,y0,x1,y1)). Unsicher heisst: koennte Handschrift sein,
    also weder neu setzen noch als Handschrift behandeln, sondern Druckbild lassen und melden."""
    aus=np.zeros(tinte.shape,bool)
    if not len(linien):return aus,[]
    l,idx,S,tw,frei,zone=_glyphen(tinte,q,linien);cx,cy=S[:,0]+S[:,2]/2,S[:,1]+S[:,3]/2
    def tiefe(y,x):      # Abstand unter dem naechsten System darueber; None: Seitenkopf
        d=[(y-ys[-1])/q for x0,x1,ys,_ in linien if y>ys[-1] and x0-q<x<x1+q];return min(d) if d else None
    def kasten(z):return (int(S[z,0].min()),int(S[z,1].min()),int((S[z,0]+S[z,2]).max()),int((S[z,1]+S[z,3]).max()))
    R=[]
    for z in _zeilen(S,frei,q):
        G=[k for k in z if S[k,3]>=.55*q]      # Punkte und Striche sagen ueber die Type nichts
        if len(G)<3 or np.ptp(cx[G])<q:continue
        y=float(np.median(cy[G]));R.append((G,y,kasten(z),float((tw[G]>ZWILLING).mean()),float(np.median(tw[G])),tiefe(y,float(np.mean(cx[G])))))
    def gross(G):return np.quantile(S[G,3],.75)>=.85*q      # Aufdrucke von Papier und Verlag sind winzig und oft einmalig
    fremd=[r for r in R if len(r[0])>=5 and r[3]<=.5 and r[4]<.75]      # weite Grenze: Anlass zum Melden
    # sicher: kaum Zwillinge, unruhige Grundlinie, und unter einem System (Titel und Kopfzeilen sind oft einmalige Schrift)
    fest=[r for r in fremd if r[3]<=.45 and r[4]<.72 and r[5] is not None and r[5]<8 and gross(r[0]) and _grundlinie(S,r[0],q)<=.8]
    # einzelne fremde Zeilen sind meist Kleingedrucktes oder ein schlechter Scan; Liedtext von Hand hat viele
    if len(fest)<4 or sum(len(r[0]) for r in fest)<35:
        melden=len(fremd)>=2 or any(len(r[0])>=10 for r in fremd)
        return aus,[r[2] for r in fremd] if melden else []
    T=[r[5] for r in fest]
    reihen=fest+[r for r in R if len(r[0])>=5 and gross(r[0]) and r[3]<=.4 and r[4]<.82 and r[5] is not None and any(abs(r[5]-u)<1 for u in T)]      # kurze Zeilen gleich tief (Strophen)
    m=np.zeros(len(idx),bool);rest=[]
    for G,y,(a,_,b,_),*_ in reihen:
        r=sorted(np.flatnonzero(frei&(np.abs(cy-y)<.7*q)&(cx>a-6*q)&(cx<b+6*q)),key=lambda k:S[k,0]);W=[]
        for k in r:      # wortweise: ein "l" hat auch von Hand einen Zwilling, ein ganzes gedrucktes Wort aber nur Zwillinge
            if W and S[k,0]-max(S[j,0]+S[j,2] for j in W[-1])<.5*q:W[-1].append(k)
            else:W.append([k])
        for w in W:
            if np.median(tw[w])<=ZWILLING and S[w,3].max()>=.7*q:m[w]=True
    aus=np.isin(l,idx[m])
    # i-Punkte, Umlautpunkte, Trennstriche: kleine Teile dicht an den gefundenen Woertern
    n,lk,st,_=cv2.connectedComponentsWithStats((tinte>.4).astype(np.uint8))
    nah=cv2.dilate(aus.astype(np.uint8),np.ones((int(.8*q)|1,int(1.2*q)|1),np.uint8))>0
    klein=(st[:,2]<1.2*q)&(st[:,3]<.55*q);klein[0]=False;t=np.unique(lk[nah&zone]);aus|=np.isin(lk,t[klein[t]])
    aus=cv2.dilate(aus.astype(np.uint8),np.ones((3,3),np.uint8))>0
    rest=[kasten([k]) for k in np.flatnonzero(frei&~m&(tw<=ZWILLING))]      # auf einer beschrifteten Seite bleibt alles ohne Zwilling offen
    rest+=[r[2] for r in fremd if not aus[r[2][1]:r[2][3],r[2][0]:r[2][2]].any()]
    return aus,rest
def finde(tinte,q,linien):
    """tinte: 0..1, q: Linienabstand, linien: [(x0,x1,[5 y],q)] -> bool-Maske der handgeschriebenen Woerter"""
    return beurteile(tinte,q,linien)[0]
