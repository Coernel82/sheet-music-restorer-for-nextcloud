"""Schwarze Scankanten (Balken und Keile von Scannerdeckel oder Buchruecken) mit koernigem Rand am Blattrand.
Zu kurz und zu breit fuer die uebrigen Regeln (schwarzrand > 12 % der Seite, blattkante > 10 q, randrest hoechstens 2 q breit).
Kennzeichen ist die Koernung: eine gedruckte Flaeche, Schrift oder Klammer ist nicht von Dutzenden Koernern gesaeumt.
Masse in mm, Schutz des Notensatzes in q. Ohne Notensysteme (Titelseiten) passiert nichts. Im Zweifel bleibt alles stehen."""
import cv2,numpy as np
TINTE=.3
RAHMEN=14      # so tief vom Blattrand darf der ganze Fleck hoechstens reichen (mm); haengt Tinte weiter nach innen, bleibt alles
NAH=5          # und er beginnt so nah an der Kante (mm)
LANG=6         # kuerzer sind Ziffern und Buchstaben am Rand (mm)
DICK=1.6       # mittlere Breite (mm): Takt-, Klammer- und Rahmenstriche sind unter 1,2 mm
KERN=1.2       # Scheibe (mm), die in die volle Schwaerze passen muss; duennere Tinte zaehlt nicht zum Fleck
KORN=.6        # groesste Ausdehnung eines Korns (mm)
SAUM=1.5       # so weit um den Fleck werden Koerner gezaehlt und mitgenommen (mm)
KOERNER=12     # mindestens so viele ...
JE_CM=8        # ... und je cm Laenge; an Schrift und Klammern lagen 0 bis 1
EIN_STUECK=.6  # Anteil der Querschnitte aus einem Lauf: Balken 0,66 bis 1, Buchstaben mit Bogen und Schleifen ("COPY") 0,43
def _e(d):return cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(int(round(d))|1,)*2)
def finde(V,linien,dpi=400):
    """V: Tinte 0..1 der geraden Seite, linien: [(x0,x1,[5 y],q)] -> (Maske, [[x,y,b,h,'scankante',Koerner]])"""
    H,W=V.shape;mm=dpi/25.4;M=np.zeros((H,W),bool);K=[]
    if len(linien)<2:return M,K
    m=(V>TINTE).astype(np.uint8)
    # gesucht wird nur in der vollen Schwaerze (Koernungsloecher vorher schliessen): Koerner und feine Striche verbinden die Kante sonst mit Klammer und System
    zu=cv2.morphologyEx(cv2.morphologyEx(m,cv2.MORPH_CLOSE,np.ones((int(.45*mm)|1,)*2,np.uint8)),cv2.MORPH_OPEN,_e(KERN*mm),borderType=cv2.BORDER_REPLICATE)
    B=int(RAHMEN*mm);E=int(NAH*mm);kand=[]
    if H<=2*B or W<=2*B:return M,K
    for quer in(False,True):
        # ueber Eck haengt an der Kante oft die Kante der Nachbarseite: fuer die Suche wird deren langer Lauf abgetrennt, nicht geloescht
        z=zu.copy()
        for s in((z[:,:E],z[:,-E:]) if quer else (z[:E],z[-E:])):s[cv2.morphologyEx(s,cv2.MORPH_OPEN,np.ones((B,1) if quer else (1,B),np.uint8),borderType=cv2.BORDER_CONSTANT,borderValue=0)>0]=0
        n,l,st,_=cv2.connectedComponentsWithStats(z)
        innen=np.zeros(n,bool);innen[np.unique(l[B:H-B,B:W-B])]=True
        x,y,w,h,a=st.T;lang=np.maximum(w,h)
        form=(w>=1.8*h)&(np.minimum(y,H-y-h)<=E) if quer else (h>=1.8*w)&(np.minimum(x,W-x-w)<=E)
        i=np.flatnonzero(~innen&form&(lang>=LANG*mm)&(a>=DICK*mm*lang))
        kand+=[(st[j].copy(),l[st[j,1]:st[j,1]+st[j,3],st[j,0]:st[j,0]+st[j,2]]==j) for j in i if j>0]
    if not kand:return M,K
    _,l2,st2,_=cv2.connectedComponentsWithStats(m,connectivity=8)
    korn=np.maximum(st2[:,2],st2[:,3])<KORN*mm;korn[0]=False
    p=int((SAUM+1)*mm)
    for (x,y,w,h,a),fleck in kand:
        x0,y0=max(0,x-p),max(0,y-p);A=(slice(y0,y+h+p),slice(x0,x+w+p))
        # quer durchschnitten ist eine Kante ein Stueck, Schrift (auch dicke handschriftliche mit Koernern darunter) oft zwei
        quer_=cv2.morphologyEx(m[y:y+h,x:x+w],cv2.MORPH_CLOSE,np.ones((int(.45*mm)|1,)*2,np.uint8))
        if w>h:quer_=quer_.T
        quer_=quer_[quer_.any(1)].astype(np.int8)
        if ((np.diff(quer_,axis=1,prepend=0)==1).sum(1)==1).mean()<EIN_STUECK:continue
        kern=np.zeros(m[A].shape,np.uint8);kern[y-y0:y-y0+h,x-x0:x-x0+w]=fleck
        c=(cv2.dilate(kern,_e(1.6*mm))>0).astype(np.uint8)&m[A]      # der ausgefranste Rand gehoert dazu
        saum=cv2.dilate(c,_e(2*SAUM*mm))>0
        k=korn[l2[A]]&saum
        anz=cv2.connectedComponents(k.astype(np.uint8),connectivity=8)[0]-1
        if anz<KOERNER or anz<JE_CM*max(w,h)/(10*mm):continue
        weg=(c>0)|k
        # grauer Hof unter der Tintenschwelle geht mit, fremde Tinte nicht
        weg=(cv2.dilate(weg.astype(np.uint8),np.ones((7,7),np.uint8))>0)&((m[A]==0)|weg)
        ys_,xs_=np.nonzero(weg);ys_=ys_+y0;xs_=xs_+x0
        # in den Bereich eines Notensystems samt Klammern und Hilfslinien wird nie geloescht; laege mehr als die Haelfte darin, bleibt der Fleck ganz
        # Ausnahme: der dicke Kern selbst. Klammern und Schlussstriche sind viel duenner als KERN, neben den Notenlinien ist er also keine
        dick=cv2.dilate(kern,_e(.5*mm))[ys_-y0,xs_-x0]>0;sys_=np.zeros(ys_.shape,bool)
        for a_,b_,v,q in linien:
            d_=np.where(dick,.4*q,2.5*q);sys_|=(xs_>a_-d_)&(xs_<b_+d_)&(ys_>v[0]-3*q)&(ys_<v[-1]+3*q)
        if 2*sys_.sum()>len(sys_):continue
        weg[ys_[sys_]-y0,xs_[sys_]-x0]=False
        M[A]|=weg;K.append([int(x),int(y),int(w),int(h),'scankante',int(anz)])
    return M,K
def anwenden(npz,vor):
    """wie randrest.anwenden: aus der gemerkten Seite und der gesaeuberten Fassung nehmen"""
    import putzen
    z=dict(np.load(npz,allow_pickle=True));li=[tuple(x) for x in z['l']]
    if not li:return vor,0
    M,K=finde(putzen.schwarzrand(putzen.hintergrund(z['orig'])),li)
    if not K:return vor,0
    z['orig']=z['orig'].copy();z['orig'][M]=np.quantile(z['orig'],.9)
    for k in('b','roh','hohl','dick'):
        if z[k].shape==M.shape:z[k]=z[k].copy();z[k][M]=0
    P=[list(p) for p in z['papier']]+[[*k[:4],'rand',1.] for k in K];A=np.empty((len(P),6),object)
    for i,p in enumerate(P):A[i,:]=(list(p)+[1.])[:6]
    z['papier']=A;np.savez(npz,**z)
    vor=vor.copy();vor[cv2.resize(M.astype(np.uint8),vor.shape[::-1],interpolation=cv2.INTER_NEAREST)>0]=255;return vor,len(K)
