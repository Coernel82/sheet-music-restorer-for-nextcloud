"""Gefuellte Koepfe im Akkord, die in blassen Rasterscans an der Kopfsuche scheitern (die verlangt 93 % Deckung,
der Raster laesst Loecher). Gesucht wird nur ueber und unter einem sicheren Kopf am selben Hals, genau auf der Stufe
(Linie oder Zwischenraum); verglichen wird mit mittlerer Form und Schwaerze der sicheren Koepfe derselben Seite.
Im Zweifel nichts: der gedruckte Umriss bleibt."""
import cv2,numpy as np
SCHRITTE=(2,3,4,5,6,7)                  # Terz bis Oktave in Stufen; Sekunden stehen versetzt und werden nicht gesucht
FILL,HALB,KORR,VOR=.85,.7,.7,.04        # Deckung, je Haelfte, Aehnlichkeit mit der Seitenform, Vorsprung vor der Nachbarstufe

def _masken(F,g):
    A,C,T=F;yy,xx=np.mgrid[-g:g+1,-g:g+1];u=xx*np.cos(T)+yy*np.sin(T);v=-xx*np.sin(T)+yy*np.cos(T);return xx,yy,np.sqrt((u/A)**2+(v/C)**2)

def _raster(linien,x,y,q):
    """oberste Linie und halber Abstand des naechsten Systems an dieser Stelle"""
    L=[v for a,b,v,_ in linien if a-q<x<b+q]
    if not L:return None
    v=min(L,key=lambda v:max(v[0]-y,y-v[-1],0));return v[0],(v[-1]-v[0])/(len(v)-1)/2

def finde(V,q,d,F,linien,voll,andere=(),werte=None):
    """V: Tinte 0..1 der Seite, F: (Halbachsen, Winkel) der Koepfe, voll: sichere gefuellte Koepfe, andere: hohle u.ae.
    -> neue Mitten [(x,y)]; werte (Liste) bekommt die Kennzahlen dazu"""
    if F is None or len(voll)<6:return []
    H,W=V.shape;A,C,T=F;g=int(1.9*A)+3;xx,yy,R=_masken(F,g)
    band=np.zeros(H,bool)
    for a,b,v,_ in linien:
        for y in v:band[max(0,int(y-.5*d-1)):int(y+.5*d+2)]=True
    def aus_(x,y):
        X,Y=int(round(x)),int(round(y))
        if X<g or Y<g or X+g+1>W or Y+g+1>H:return None
        return V[Y-g:Y+g+1,X-g:X+g+1],~band[Y-g:Y+g+1,None]&np.ones(R.shape,bool)
    P=[w for c in voll if (w:=aus_(*c)) is not None]
    if len(P)<6:return []
    s=float(np.median([np.median(a[R<.8]) for a,_ in P]));th=.5*s
    mittel=np.median(np.stack([a for a,_ in P[:200]]),0)
    def guete(x0,y0):
        """beste Lage dicht um (x0,y0) -> (Aehnlichkeit+Deckung, x, y, Deckung, schwaechste Haelfte, Aehnlichkeit)"""
        best=None;st=max(1.,.05*q)
        for dy in np.arange(-.08*q,.081*q,st):
            for dx in np.arange(-.15*q,.151*q,st):
                w=aus_(x0+dx,y0+dy)
                if w is None:continue
                a,frei=w;m=(R<.85)&frei
                if m.sum()<.4*(R<.85).sum():continue
                fill=float((a[m]>th).mean())
                if best is not None and fill+1<=best[0]:continue
                mm=(R<1.5)&frei;p=a[mm]-a[mm].mean();t=mittel[mm]-mittel[mm].mean()
                k=float((p*t).sum()/max(np.sqrt((p*p).sum()*(t*t).sum()),1e-6))
                if best is None or fill+k>best[0]:best=(fill+k,x0+dx,y0+dy,fill,m,k,a)
        if best is None:return None
        _,x,y,fill,m,k,a=best
        halb=min(float((a[m&h]>th).mean()) if (m&h).sum()>=8 else 1. for h in(xx<0,xx>0,yy<0,yy>0))
        return fill+k,x,y,fill,halb,k
    def tinte(x,ya,yz):
        """Anteil der Zeilen ya..yz mit Tinte bei x (blasse Haelse: halbe Schwelle)"""
        ya,yz=int(ya),int(yz);x=int(round(x))
        if x<2 or x+3>W or ya<0 or yz>H or yz-ya<3:return 0.
        return float((V[ya:yz,x-1:x+2]>.5*th).any(1).mean())
    def hals(ax,ay,x,y):
        """ein Hals verbindet beide Koepfe und laeuft mindestens zwei Linienabstaende ueber sie hinaus -> Seite oder 0"""
        o,u=min(ay,y),max(ay,y)
        for sei in(1,-1):
            for xh in np.arange(.75*A,1.25*A+.5,1.):
                X=ax+sei*xh
                if tinte(X,o,u)>=.85 and max(tinte(X,o-2.2*q,o-.2*q),tinte(X,u+.2*q,u+2.2*q))>=.8:return sei
        return 0
    offen=[tuple(c) for c in voll];aus=[];alle=offen+[tuple(c) for c in andere]
    # Deckung aller Lagen auf einmal: wo sie fehlt, gar nicht erst genau suchen
    r=int(A)+2;kern=(_masken(F,r)[2]<.85).astype(np.float32);frei_=np.repeat((~band).astype(np.float32)[:,None],W,1)
    deck=cv2.filter2D((V>th).astype(np.float32)*frei_,-1,kern);deck/=np.maximum(cv2.filter2D(frei_,-1,kern),1);del frei_
    while offen:
        ax,ay=offen.pop(0);G=_raster(linien,ax,ay,q)
        if G is None:continue
        v0,h=G;w=(ay-v0)/h
        if abs(w-round(w))>.3:continue                                  # Anker selbst nicht klar auf einer Stufe
        for n in SCHRITTE:
            for ri in(-1,1):
                y0=v0+(round(w)+ri*n)*h
                if any(abs(ax-o[0])<1.2*A and abs(y0-o[1])<.75*q for o in alle):continue
                Y,X,e_=int(round(y0)),int(round(ax)),int(.2*q)+1;f_=deck[max(0,Y-e_):Y+e_+1,max(0,X-e_):X+e_+1]
                if not f_.size or f_.max()<FILL-.02:continue
                b_=guete(ax,y0)
                if b_ is None:continue
                _,x,y,fill,halb,korr=b_
                if fill<FILL or halb<HALB or korr<KORR:continue
                nb=[m for m in(guete(x,y0-h),guete(x,y0+h)) if m is not None]
                vor=b_[0]-max((m[0] for m in nb),default=0)
                if vor<VOR:continue                                     # Stufe nicht eindeutig
                sei=hals(ax,ay,x,y)
                if not sei:continue
                # Gegenseite des Halses frei, sonst Balken, Bogen oder Schrift
                a,frei=aus_(x,y);au=(np.abs(yy)<.45*C)&(-sei*xx>1.3*A)&(-sei*xx<1.8*A)&frei
                if au.sum()>4 and (a[au]>th).mean()>.3:continue
                aus.append((x,y));alle.append((x,y));offen.append((x,y))
                if werte is not None:werte.append(dict(x=x,y=y,ax=ax,ay=ay,n=ri*n,fill=fill,halb=halb,korr=korr,vor=vor))
    return aus
