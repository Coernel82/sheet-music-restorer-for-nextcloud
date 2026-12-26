"""Ein nachgezeichneter Strich (Hals, Bogen) laeuft nicht ueber eine laengere Strecke, auf der das Original weiss ist.
Je Strich die Tinte des Originals entlang der Achse abtasten (mit Spiel quer); ohne jede Spur ab .6 q wird am Ende gekuerzt
oder in der Mitte getrennt. Zeilen der Notenlinien sagen nichts: weder Spur noch weiss."""
import numpy as np,cv2
LUECKE=.6;WEISS=.3;HALS=2.5;FREI=3.                           # spurlose Strecke, davon wirklich weiss gesehen, Mindesthals zur Gegenseite (Trennen) und Mindestrest beim Kuerzen ins Leere (in q)
def schwelle(O,linien):
    """ab wann etwas eine Spur ist: ein Bruchteil der Schwaerze, mit der diese Seite ihre Notenlinien druckt; blasse Scans zaehlen so auch schwach"""
    v=[]
    for x0,x1,ys,_ in linien:
        for y in ys:
            y=int(round(y));a=O[max(0,y-1):y+2,max(0,int(x0)):int(x1)+1]
            if a.size:v.append(a.max(0))
    k=float(np.percentile(np.concatenate(v),75)) if v else .6
    return float(np.clip(.08*k,.04,.08))
def band(p,q):
    """Form aus Ober- und Unterkante ueber denselben x (Bogen, Kurve) -> (x, oben, unten) oder None"""
    n=len(p)
    if n<4 or n%2:return None
    o,u=p[:n//2],p[n//2:][::-1]
    if not np.allclose(o[:,0],u[:,0],atol=.01) or np.any(np.diff(o[:,0])<0):return None
    x,a,z=o[:,0],o[:,1],u[:,1];d=z-a
    if x[-1]-x[0]<1.2*q or d.min()<0 or np.median(d)>(.3 if n==4 else .5)*q:return None      # Balken sind dicker
    if np.ptp((a+z)/2)<1.:return None                                                     # waagerecht: Noten- oder Hilfslinie, Textstrich
    return x,a,z
def hals(p,q):
    """schmales, hohes, fast senkrechtes Viereck wie von geometrie.strich -> (x_oben, y0, x_unten, y1, staerke) oder None"""
    if len(p)!=4:return None
    t=((p[1,0]-p[0,0])+(p[2,0]-p[3,0]))/2
    if not(0<t<=max(.3*q,3.5)) or abs(p[0,1]-p[1,1])>.01 or abs(p[2,1]-p[3,1])>.01:return None
    x0,x1=(p[0,0]+p[1,0])/2,(p[2,0]+p[3,0])/2;y0,y1=p[0,1]+.5,p[2,1]-.5
    if y1-y0<1.2*q or abs(x1-x0)>.15*(y1-y0):return None
    return x0,y0,x1,y1,t
def kopf(p,q):
    """gefuellte oder hohle Kopfform: rundlich, etwa ein Linienabstand hoch"""
    if len(p)<12:return None
    (x0,y0),(x1,y1)=p.min(0),p.max(0)
    return p if .7*q<x1-x0<2.3*q and .45*q<y1-y0<1.5*q else None
def abtasten(O,xs,ys,halb,quer,zeilen,d,thr,q):
    """je Punkt der Achse: 1 Spur, 0 weiss, -1 Notenlinie (sagt nichts). quer: Richtung des Spiels, 'x' beim Hals, 'y' beim Bogen"""
    H,W=O.shape;s=np.zeros(len(xs),np.int8);ex=d/2+1.5+.08*q                       # so weit reicht der Saum einer Linie samt Welligkeit
    for i,(x,y,h) in enumerate(zip(xs,ys,halb)):
        xi,yi=int(round(x)),int(round(y));r=int(np.ceil(h));nah=[v for a,z,v in zeilen if a-1<=x<=z+1 and abs(y-v)<ex+(h if quer=='y' else 0)+r]
        # unter der Linie koennte der Strich verdeckt liegen: dort keine Aussage
        if any(abs(y-v)<ex+(.5*h if quer=='y' else 0) for v in nah):s[i]=-1;continue
        if quer=='x':f=O[max(0,yi):yi+1,max(0,xi-r):max(0,xi+r+1)]
        else:
            a=max(0,yi-r);f=O[a:max(0,yi+r+1),max(0,xi):xi+1];frei=np.ones(len(f),bool)
            for v in nah:frei&=np.abs(np.arange(a,a+len(f))-v)>ex           # die Zeilen der Linie selbst sind keine Spur
            f=f[frei]
        s[i]=int(f.size and f.max()>thr)
    # ein Strich hinterlaesst Spur auf einem Stueck seiner Laenge, das Korn des Papiers nur einzelne Punkte
    n=max(2,int(.12*q));k=np.flatnonzero(np.diff(np.r_[0,(s==1).astype(np.int8),0]))
    for a,z in zip(k[::2],k[1::2]):
        if z-a<n and not((a>0 and s[a-1]<0) or (z<len(s) and s[z]<0)):s[a:z]=0
    return s
def luecken(s,q):
    """spurlose Strecken -> [(erster, letzter weisser Punkt)]; Linienzeilen unterbrechen sie nicht, zaehlen aber auch nicht als weiss"""
    aus=[];a=z=None;n=0
    for i,v in enumerate(list(s)+[1]):
        if v==0:
            a=i if a is None else a;z=i;n+=1
        elif v==1:
            if a is not None and z-a+1>=LUECKE*q and n>=WEISS*q:aus.append((a,z))
            a=None;n=0
    return aus
def teile(s,L):
    """Stuecke zwischen den Luecken; ein Ende ohne jede Spur (nur Linienzeilen) faellt mit weg"""
    aus=[];p=0
    for a,z in L+[(len(s),len(s))]:
        if a>p and (s[p:a]==1).any():aus.append((p,a-1))
        p=z+1
    return aus
def kopf_bei(x,y0,y1,K,q):
    """Koepfe seitlich am Halsstueck -> [y des seitlichen Scheitelpunkts, wo der Hals ansetzt]"""
    aus=[]
    for p in K:
        a,z=p[:,0].min(),p[:,0].max();c=(a+z)/2;hw=(z-a)/2
        if not(.4*hw<abs(x-c)<hw+.45*q) or p[:,1].max()<y0-.3*q or p[:,1].min()>y1+.3*q:continue
        i=int(np.argmax(p[:,0]*(1 if x>c else -1)));aus.append(float(p[i,1]))
    return aus
def hals_kuerzen(h,O,q,zeilen,d,thr,K):
    """Striche ohne Notenkopf (Taktstriche) bleiben. -> None (bleibt) oder Liste der bleibenden Stuecke"""
    x0,y0,x1,y1,t=h;ys=np.arange(y0,y1+.5);xs=np.interp(ys,[y0,y1],[x0,x1])
    s=abtasten(O,xs,ys,np.full(len(ys),t/2+.18*q),'x',zeilen,d,thr,q);L=luecken(s,q)
    if not L:return None
    P=[];ganz=False
    mitten={a:bool((s[:a]==1).any() and (s[z+1:]==1).any()) for a,z in L}                  # steht hinter der Luecke noch Tinte?
    for a,z in teile(s,L):
        o,u=float(ys[a]),float(ys[z]);k=kopf_bei(float(xs[(a+z)//2]),o,u,K,q)
        if not k:continue                                              # das Stueck ohne Notenkopf gehoert nicht zu diesem Hals
        for v in k:                                                    # geschnittenes Ende: bis genau an den Kopf
            if a>0 and abs(v-o)<.6*q and y0<=v:o=v
            if z<len(ys)-1 and abs(v-u)<.6*q and v<=y1:u=v
        oben,unten=min(k)-o,u-max(k)
        # geschnitten wird nur, wenn der Kopf sonst schon einen Hals hat: hinter der Luecke noch Tinte (Balken) heisst, der Hals
        # muss zur anderen Seite stehen, sonst ist es der eigene Balken mit Druckluecke; laeuft er ins Leere, reicht seine Laenge
        for la,lz in L:
            if lz+1<a-int(.5*q) or la-1>z+int(.5*q):continue                # nur die angrenzende Luecke
            for daneben,ander in((lz<a,unten),(la>z,oben)):
                if daneben:ganz|=bool(ander>=HALS*q if mitten[la] else max(oben,unten)>=FREI*q)
        if u-o>=1.2*q:P.append((o,u))
    # sonst hat der Scan den duennen Hals oder ein Stueck davon verloren und die Ergaenzung ist richtig
    if not ganz:return None
    return [(float(np.interp(o,[y0,y1],[x0,x1])),o,float(np.interp(u,[y0,y1],[x0,x1])),u,t) for o,u in P]
def vor_kopf(xs,ys,i,j,K,q,ri):
    """ein gekuerztes Bogenende endet vor dem Notenkopf, nicht in oder hinter ihm -> neuer Index des Endes"""
    e=j if ri>0 else i
    for p in K:
        nah,fern=(p[:,0].min(),p[:,0].max()) if ri>0 else (p[:,0].max(),p[:,0].min())
        if not(0<=ri*(xs[e]-nah)<4*q):continue
        k=np.flatnonzero((xs>=p[:,0].min())&(xs<=p[:,0].max())&(ys>=p[:,1].min())&(ys<=p[:,1].max()))
        if len(k):e=min(e,max(i,k[0]-1)) if ri>0 else max(e,min(j,k[-1]+1))
    return e
def bogen_kuerzen(bd,O,q,zeilen,d,thr,K=()):
    x,a,z=bd;xs=np.arange(x[0],x[-1]+.5);o,u=np.interp(xs,x,a),np.interp(xs,x,z)
    s=abtasten(O,xs,(o+u)/2,(u-o)/2+.16*q,'y',zeilen,d,thr,q);L=luecken(s,q)
    if not L:return None
    P=[]
    for i,j in teile(s,L):
        k=i+np.flatnonzero(s[i:j+1]==1)                                # am geschnittenen Ende: letzte Spur plus hoechstens .4 q Linienzeile
        if i>0:i=vor_kopf(xs,(o+u)/2,max(i,int(k[0]-.4*q)),j,K,q,-1)
        if j<len(s)-1:j=vor_kopf(xs,(o+u)/2,i,min(j,int(k[-1]+.4*q)),K,q,1)
        P.append((i,j))
    # Stummel hinter einem gekreuzten Zeichen (Taktstrich, Hals) sind kein eigener Bogen
    lang=max((xs[j]-xs[i] for i,j in P),default=0);aus=[]
    for i,j in P:
        if xs[j]-xs[i]<max(.8*q,.25*lang):continue
        g=(x>xs[i])&(x<xs[j]);X=np.r_[xs[i],x[g],xs[j]];aus.append((X,np.interp(X,x,a),np.interp(X,x,z)))
    return aus
def polygon_hals(h):
    x0,y0,x1,y1,t=h;return np.array([[x0-t/2,y0-.5],[x0+t/2,y0-.5],[x1+t/2,y1+.5],[x1-t/2,y1+.5]])
def polygon_band(b):
    x,a,z=b;return np.concatenate([np.stack([x,a],1),np.stack([x,z],1)[::-1]])
def ketten(H,q):
    """ein Hals liegt oft in mehreren Formen (am Kopf geteilt): aneinanderstossende auf einer Senkrechten als einen Strich ansehen
    -> [(strich, [index])]"""
    aus=[]
    for i,(x0,y0,x1,y1,t) in sorted(H,key=lambda h:h[1][1]):
        for k in aus:
            a,b,c,e,u=k[0]
            if abs(x0-c)<.15*q and y0<=e+.15*q:
                if y1>e:k[0]=(a,b,x1,y1,max(u,t))
                k[1].append(i);break
        else:aus.append([(x0,y0,x1,y1,t),[i]])
    return aus
def anwenden(b,F,O,q,linien,d,protokoll=None):
    """F: Formen der Seite [[polygon, ...]]; b: Tintenbild, aus dem das Entfernte mit verschwindet; O: entzerrtes Original 0..1
    -> (neue Formen, Zahl geaenderter Striche)"""
    zeilen=[(l[0],l[1],v) for l in linien for v in l[2]];thr=schwelle(O,linien)
    K=[p for f in F if len(f)==1 and (p:=kopf(np.asarray(f[0],float),q)) is not None and band(p,q) is None]
    K+=[np.vstack(f) for f in F if len(f)>1 and kopf(np.vstack(f),q) is not None]        # Ringe hohler Koepfe
    H=[];ersatz={};weg=[];bleibt=[];n=0
    def merke(art,alt,neu,idx):
        nonlocal n
        n+=1;weg.extend(alt);bleibt.extend(neu)
        for i in idx:ersatz[i]=[]
        ersatz[idx[0]]=[[s] for s in neu]
        if protokoll is not None:protokoll.append((art,np.vstack(alt),neu))
    for i,f in enumerate(F):
        if len(f)!=1:continue
        p=np.asarray(f[0],float)
        if (h:=hals(p,q)) is not None:H.append((i,h))
        elif (bd:=band(p,q)) is not None and (P:=bogen_kuerzen(bd,O,q,zeilen,d,thr,K)) is not None:
            merke('bogen',[p],[polygon_band(s) for s in P],[i])
    for h,idx in ketten(H,q):
        if (P:=hals_kuerzen(h,O,q,zeilen,d,thr,K)) is not None:
            merke('hals',[np.asarray(F[i][0],float) for i in idx],[polygon_hals(s) for s in P],idx)
    aus=[g for i,f in enumerate(F) for g in ersatz.get(i,[f])]
    if weg and b is not None:                                          # sonst zeichnete der Umriss des Rests das Entfernte wieder
        m=np.zeros(O.shape,np.uint8);cv2.fillPoly(m,[np.round(p).astype(np.int32) for p in weg],1);m=cv2.dilate(m,np.ones((5,5),np.uint8))
        for p in bleibt:cv2.fillPoly(m,[np.round(p).astype(np.int32)],0)
        leer=O<max(thr,.25)
        for x0,x1,v in zeilen:leer[max(0,int(v-d/2-1.5)):int(v+d/2+2.5),max(0,int(x0)):int(x1)+1]=True      # die Linie ist eine eigene Form
        b[(m>0)&leer]=0
    return aus,n
