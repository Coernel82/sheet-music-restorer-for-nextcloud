"""Unabhaengige Nachkontrolle: gibt der Druck jeden gezeichneten Notenkopf (hohl, voll) her?
pruefe(orig_grau, formen_oder_vek, linien, q) -> [[x,y,breite,hoehe,'kopf',mass]], mass 0..1 = wie sicher erfunden.
Kleines Faltnetz (netz.npz, numpy) auf Ausschnitten in Einheiten von q, Schwaerze je Seite gemessen; dazu fuer hohle
Koepfe eine Zweitregel (ringsum Tinte und wenig Ellipsenkante). Braucht aufbereitung/putzen.py, merkmale.py, netz.py."""
import os,sys,cv2,numpy as np
HIER=os.path.dirname(os.path.abspath(__file__))
for p in(HIER,os.path.join(HIER,'..','..','..','restorer','aufbereitung'),os.path.join(HIER,'..','..','..','restorer')):
    if p not in sys.path:sys.path.append(p)
import putzen,merkmale as M,netz
GRENZE=.1                     # Netz: darunter gemeldet
ZWEIT=(.8,.19,.85)            # hohl: Netz unsicher und Tinte ringsum (>) und Kante nur teilweise (<)
_W=[]
def ellipse(p):
    if len(p)!=72:return None
    c=p.mean(0);d=p-c;w,v=np.linalg.eigh(d.T@d/len(p));a,b=np.sqrt(2*w[::-1]);return c,a,b,float(np.arctan2(v[1,1],v[0,1]))
def koepfe(F,q):
    """Koepfe unter den Formen: 72-Eck in Kopfgroesse, hohl als Paar aussen/innen"""
    aus=[]
    for f in F:
        e=ellipse(f[0])
        if e is None or not(.45*q<e[1]<1.1*q and .28*q<e[2]<.75*q and e[2]/e[1]<.93):continue
        i=ellipse(f[1]) if len(f)==2 else None
        if len(f)!=1 and i is None:continue
        art='hohl' if i is not None else 'voll'
        if not any(a==art and np.hypot(*(o[0]-e[0]))<.35*q for a,o,_ in aus):aus.append((art,e,i))
    return aus
def pruefe(orig_grau,formen_oder_vek,linien,q,alle=False):
    """alle=True: jeden Kopf mit Netzwert liefern (zum Nachmessen)"""
    F=formen_oder_vek[2] if isinstance(formen_oder_vek,tuple) else formen_oder_vek;K=koepfe(F,q)
    if not K:return []
    if not _W:
        with np.load(os.path.join(HIER,'netz.npz')) as z:_W.extend(z[n] for n in z.files)
    V=putzen.hintergrund(orig_grau);A=[M.ausschnitt(V,*e[0],q) for _,e,_ in K]
    def schwarz(art,pz):return [np.percentile(a[M.abstand(e,q)[0]<1],pz) for a,(t,e,_) in zip(A,K) if t==art]
    s=float(np.clip(np.median(schwarz('voll',80) or schwarz('hohl',85)),.3,1))
    X=[];Ls=[]
    for a,(_,e,_) in zip(A,K):
        P=(np.clip(a/s,0,1)*255).astype(np.uint8);L=M.linienmaske(linien,*e[0],q);Ls.append(L)
        X.append(np.stack([cv2.resize(P,(40,40),interpolation=cv2.INTER_AREA),cv2.resize(L.astype(np.uint8)*255,(40,40),interpolation=cv2.INTER_AREA)]))
    X=np.array(X)[:,:,4:36,4:36].astype(np.float32)/255;y=np.concatenate([netz.vor(_W,X[i:i+512]) for i in range(0,len(X),512)])
    aus=[]
    for j,(art,e,i) in enumerate(K):
        p=float(1/(1+np.exp(-np.clip(y[j,0 if art=='hohl' else 1],-30,30))));melden=p<GRENZE
        if not melden and art=='hohl' and p<ZWEIT[0]:
            P=(np.clip(A[j]/s,0,1)*255).astype(np.uint8).astype(np.float32)/255          # wie beim Lernen auf 8 Bit
            m=M.merkmale(P*s,Ls[j],art,e,i,q,s)[0];melden=m['aussenda']>ZWEIT[1] and m['kanteda']<ZWEIT[2]
        if melden or alle:
            (cx,cy),a,b,t=e;w=2*np.hypot(a*np.cos(t),b*np.sin(t));h=2*np.hypot(a*np.sin(t),b*np.cos(t))
            aus.append([int(round(cx-w/2)),int(round(cy-h/2)),int(round(w)),int(round(h)),'kopf',round(1-p,2),art,float(cx),float(cy)])
    return aus
