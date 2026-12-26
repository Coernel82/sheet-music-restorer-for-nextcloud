"""Grobe Scans (unter rund 115 dpi) werden nur sanft gesaeubert; ihre Notenlinien bleiben gepunktet oder blass.
Hier werden nur die Linien erkannter Systeme durchgezogen und gleich dick gemacht. Lage und Kruemmung kommen aus dem Bild.
Es wird nur Tinte ergaenzt. Nicht ergaenzt wird, wo ueber UND unter der Linie dicht Tinte liegt (hohle Koepfe, Loecher von Vorzeichen),
jenseits der belegten Linienenden und in Systemen, deren Linien nicht sicher zu verfolgen sind. Alle Masse in q (Linienabstand)."""
import cv2,numpy as np
TINTE=.3
def _ungerade(x):return max(1,int(round(x)))|1
def _mittel(a,b):
    """gleitendes Mittel je Zeile ueber b Spalten, ausserhalb zaehlt als leer"""
    return cv2.blur(np.atleast_2d(a).astype(np.float32),(max(1,int(b)),1),borderType=cv2.BORDER_CONSTANT)
def _lage(D,y,off,x,halb):
    """je Versatz: Anteil duenner Tinte auf den Zeilen y+off im Fenster um x -> (Versatz im Schwerpunkt der Besten, Anteil)"""
    a,b=max(0,x-halb),min(D.shape[1],x+halb+1)
    w=np.array([np.mean([D[min(max(int(round(v+e)),0),len(D)-1),a:b].mean() for v in y]) for e in off])
    m=w.max();g=w>=.95*m
    return (float((off[g]*w[g]).sum()/w[g].sum()) if m>0 else 0.),float(m)
def _glaetten(mitten,e,gut,xs):
    """unsichere Fenster aus den Nachbarn, Ausreisser per Median, dann weich auf alle Spalten"""
    e=np.interp(mitten,mitten[gut],e[gut]);p=np.pad(e,3,mode='edge')
    e=np.array([np.median(p[j:j+5]) for j in range(1,len(e)+1)]);p=np.pad(e,1,mode='edge');e=np.convolve(p,[.25,.5,.25],'valid')
    return np.interp(xs,mitten,e)
def verfolgen(D,x0,x1,ys,q,v):
    """D: duenne Tinte (0/1). -> Spalten xs und die fuenf Linienverlaeufe Y[5,len(xs)], oder None"""
    W=D.shape[1];xs=np.arange(max(0,int(x0-2*q)),min(W,int(x1+2*q)+1));mitten=np.arange(int(x0+q),int(x1-q)+1,max(2,int(q)))
    if len(mitten)<8:return None
    halb=int(1.5*q);off=np.arange(-np.floor(.3*q),np.floor(.3*q)+1)
    r=np.array([_lage(D,ys,off,x,halb) for x in mitten]);gut=r[:,1]>=.35
    if gut.mean()<.4:return None
    gemein=np.interp(xs,mitten,_glaetten(mitten,r[:,0],gut,mitten));O=[];G=[];r=int(round(.22*q));o=np.arange(-r,r+1,dtype=np.float32)[:,None]
    weich=lambda a:cv2.GaussianBlur(a.astype(np.float32)[None,:],(0,0),1.5*q)[0]
    for y in ys:                                                     # je Linie auf die Mitte der duennen Tinte, ueber wenige Abstaende gemittelt
        c=y+gemein
        for _ in range(2):
            s=_streifen(D,xs,c,-r,r).astype(np.float32);n=s.sum(0);g=s*_streifen(v,xs,c,-r,r);ok=((n>0)&(n<=.3*q)).astype(np.float32);w=weich(ok)
            e=np.where(w>.02,weich(ok*((g*o).sum(0)/np.maximum(g.sum(0),1e-3)+np.round(c)-y))/np.maximum(w,.02),gemein);c=y+e
        O.append(e);G.append(np.maximum(w,.02))
    O=np.array(O);G=np.array(G);m=(O*G).sum(1)/G.sum(1);R=O-m[:,None];C=(R*G).sum(0)/G.sum(0)
    # fuenf Linien laufen parallel: eine einzelne darf vom gemeinsamen Verlauf kaum abweichen
    return xs,np.array(ys)[:,None]+m[:,None]+C+np.clip(R-C,-.08*q,.08*q)
def _streifen(B,xs,y,von,bis):
    """Zeilen y(x)+von .. y(x)+bis aus B, je Spalte aus xs -> [bis-von+1, len(xs)]"""
    z=np.round(y).astype(int)[None,:]+np.arange(von,bis+1)[:,None]
    return np.where((z>=0)&(z<B.shape[0]),B[np.clip(z,0,B.shape[0]-1),xs[None,:]],0)
def system(v,B,D,S,x0,x1,ys,q):
    """ein System -> (xs, Y, Dicke, Staerke, erlaubt[5,len(xs)]) oder Grund, warum es bleibt, wie es ist"""
    if x1-x0<12*q:return 'kurz'                                       # Griffbilder und Textzeilen sind keine zwoelf Abstaende lang
    t=verfolgen(D,x0,x1,ys,q,v)
    if t is None:return 'Linien nicht zu verfolgen'
    xs,Y=t;in_=(xs>=x0)&(xs<=x1);r=int(round(.3*q))
    nah=lambda y,h:_streifen(D,xs,y,-h,h).any(0)
    h1=max(1,int(round(.08*q)));auf=np.array([nah(y,h1) for y in Y])
    zw=float(np.mean([nah((a+b)/2,h1)[in_].mean() for a,b in zip(Y,Y[1:])]));an=auf[:,in_].mean(1)
    # fuenf Linien und dazwischen Papier: sonst ist es kein sicher erkanntes System
    if (an>=.3).sum()<4 or an.mean()<.45 or zw>.5*an.mean():return 'System unsicher'
    dick=[];ab=[]
    for y in Y:
        s=_streifen(D,xs,y,-r,r)[:,in_];n=s.sum(0);ok=(n>0)&(n<=.3*q)
        if ok.sum()>q:dick.append(n[ok]);ab.append(np.abs((s[:,ok]*np.arange(-r,r+1)[:,None]).sum(0)/n[ok]))
    if not dick or np.median(np.concatenate(ab))>.1*q:return 'Linien liegen nicht auf der Spur'
    d=float(np.clip(np.median(np.concatenate(dick)),.1*q,.22*q));h=int(round(d/2+1))
    da=np.array([_streifen(B,xs,y,-h,h).any(0) for y in Y])
    werte=np.concatenate([_streifen(v,xs,y,-h,h).max(0)[a&in_] for y,a in zip(Y,auf)]);staerke=float(np.clip(np.median(werte),.75,1))
    # Zeilenende: wo mindestens drei Linien auf einem Abstand Laenge belegt sind
    n=int(round(q));voll=(_mittel(da,n)>=.5).sum(0)>=3;ix=np.flatnonzero(voll)
    if not len(ix):return 'keine Zeilenenden'
    a,b=max(0,ix[0]-n//2),min(len(xs)-1,ix[-1]+n//2);innen=np.zeros(len(xs),bool);innen[a:b+1]=True
    innen&=(xs>=x0-2*q)&(xs<=x1+2*q)
    # daneben liegt schon eine duenne dunkle Linie (doppelt gedruckt oder gestuft): kein zweiter Strich; oft: System bleibt ganz
    w=max(h+1,int(round(.28*q)));doppelt=np.array([~_streifen(v>.6,xs,y,-h,h).any(0)&_streifen(S,xs,y,-w,w).any(0) for y in Y])
    if doppelt[:,innen].mean()>.1:return 'Linien doppelt'
    l=int(round(2*q));breit=_mittel(da,2*n+1)>=.5;zahl=breit.sum(0);erlaubt=[]
    for k,y in enumerate(Y):
        # schon durchgehend und dunkel: nichts danebensetzen
        if _streifen(v>.6,xs,y,-h,h).any(0)[innen].mean()>=.97:erlaubt.append(np.zeros(len(xs),bool));continue
        if an[k]<.25:erlaubt.append(np.zeros(len(xs),bool));continue
        c=np.concatenate([[0],np.cumsum(da[k])]);i=np.arange(len(xs))
        links=(c[i+1]-c[np.maximum(i+1-l,0)])/l;rechts=(c[np.minimum(i+l,len(xs))]-c[i])/l
        beleg=((links>=.3)&(rechts>=.3))|(zahl-breit[k]>=3)              # beide Seiten der Luecke oder die uebrigen Linien
        # Loch: ueber und unter der Linie Tinte (hoechstens .65 q weit, die Nachbarlinie liegt bei q)
        i0,i1=int(np.ceil(d/2+.14*q)),int(round(.65*q));k5=np.ones((1,_ungerade(.5*q)),np.uint8)
        seite=lambda von,bis:cv2.morphologyEx(_streifen(B,xs,y,von,bis).any(0).astype(np.uint8)[None,:],cv2.MORPH_CLOSE,k5)[0]
        loch=cv2.dilate((seite(-i1,-i0)&seite(i0,i1))[None,:],np.ones((1,_ungerade(.12*q)),np.uint8))[0]>0
        neben=cv2.dilate(doppelt[k].astype(np.uint8)[None,:],np.ones((1,_ungerade(.5*q)),np.uint8))[0]>0
        erlaubt.append(innen&beleg&~loch&~neben)
    return xs,Y,d,staerke,np.array(erlaubt)
def finde(v,linien):
    """v: Tinte 0..1 der geraden Seite, linien: [(x0,x1,[5 y],q)] -> (Ebene 0..1 mit den Linien, Angaben je System)"""
    E=np.zeros(v.shape,np.float32);info=[]
    if not len(linien):return E,info
    Q=float(np.median([g[3] for g in linien]));B=(v>TINTE).astype(np.uint8)
    D=B&(1-cv2.morphologyEx(B,cv2.MORPH_OPEN,np.ones((int(.35*Q)+1,1),np.uint8)))      # nur was senkrecht duenn ist, kann Linie sein
    S=(v>.6).astype(np.uint8);S&=1-cv2.morphologyEx(S,cv2.MORPH_OPEN,np.ones((int(.35*Q)+1,1),np.uint8))      # duenn und dunkel, fuer sich gemessen
    for x0,x1,ys,q in linien:
        q=float(q);ys=[float(y) for y in ys]
        r='Linienabstand weicht ab' if abs(q/Q-1)>.12 else system(v,B,D,S,x0,x1,ys,q)
        if isinstance(r,str):info.append(r);continue
        xs,Y,d,staerke,erlaubt=r;h=int(d/2+2)
        for y,ok in zip(Y,erlaubt):
            x=xs[ok];m=np.round(y[ok]).astype(int)
            for o in range(-h,h+1):
                z=m+o;g=(z>=0)&(z<v.shape[0])
                a=(np.clip(d/2+.5-np.abs(z-y[ok]),0,1)*staerke).astype(np.float32)
                E[z[g],x[g]]=np.maximum(E[z[g],x[g]],a[g])
        info.append('gezogen')
    return E,info
def ergaenzen(vor,linien):
    """vor: gesaeuberte Seite grau (255 = Papier) -> (Seite mit Linien, Angaben). Kein Bildpunkt wird heller"""
    E,info=finde(1-vor.astype(np.float32)/255,linien)
    return np.minimum(vor,np.round(255*(1-E)).astype(np.uint8)),info
def anwenden(npz,vor):
    """wie randrest.anwenden: Systeme aus der gemerkten Seite, Linien in die gesaeuberte Fassung -> (vor, Zahl gezogener Systeme)"""
    z=np.load(npz,allow_pickle=True);li=[tuple(x) for x in z['l']]
    if not li or z['orig'].shape!=vor.shape:return vor,0
    neu,info=ergaenzen(vor,li);return neu,info.count('gezogen')
