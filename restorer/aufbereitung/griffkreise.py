"""Leersaiten-Kreise ueber Griffbildern: was im Druck ein geschlossener Ring ist, muss auch in der Fassung einer sein.
griffmarken erkennt nur freistehende, eindeutige Marken; die uebrigen Ringe (auf dem Sattel sitzend, klein, koernig) liefen durch das
allgemeine Nachzeichnen und kamen angeschnitten oder aufgerissen heraus. Beweis fuer den Ring ist allein das eingeschlossene Loch im Druck:
ein x hat keines, ein schon im Scan offener Ring bleibt, wie er ist, erfunden wird nichts. Alle Masse in q (Notenlinienabstand)."""
import cv2,numpy as np
SCHWELLE=.4      # Tinte ab hier (wie beim Ansehen: halbes Grau)
LOCH=(.18,.95)   # Breite und Hoehe des Lochs: kleiner ist Korn, groesser ein Notenkopf oder der Bogenraum eines Barres
STRICH=.42       # so dick ist der Ring hoechstens; dickere Tinte ringsum ist Block, Balken oder Buchstabe mit Stamm
UEBER=.65       # die Lochmitte liegt hoechstens so weit ueber dem Sattel (gemessen an 692 Funden: Ringe 0,19 bis 0,41, Buchstabenbaeuche ab 0,88)
def _gitter(m,kasten,q):
    """-> (Oberkante, Saiten-x) eines Gitters aus der Tinte selbst (auch fuer unsichere Gitter ohne Formen), sonst None"""
    x0,y0,x1,y1=[max(0,int(v)) for v in kasten];H,W=m.shape;a,b=max(0,int(y0-.3*q)),min(H,int(y0+1.6*q))
    innen=m[a:b,x0+int(.4*q):x1-int(.4*q)]
    if not innen.size:return None
    z=np.flatnonzero(innen.mean(1)>.7)
    if not len(z):return None
    top=a+int(z[0])
    sp=m[top:min(H,top+int(1.8*q)),x0:x1].mean(0);r=np.flatnonzero(np.diff(np.r_[0,(sp>.8).astype(np.int8),0]))
    S=[x0+(i+j-1)/2 for i,j in zip(r[::2],r[1::2]) if j-i<.6*q]
    if not 4<=len(S)<=7:return None
    d=np.diff(S)
    if d.max()>1.35*d.min():return None                              # Saiten stehen gleichmaessig
    return top,np.array(S)
def _strich(m,cx,cy,dx,dy,q):
    """vom Lochmittelpunkt nach aussen: Dicke der Tinte bis zum naechsten Weiss; None = kein duenner freier Rand in dieser Richtung"""
    H,W=m.shape;n=np.hypot(dx,dy);dx,dy=dx/n,dy/n;erst=None
    for t in range(int(1.4*q)+1):
        x,y=int(round(cx+dx*t)),int(round(cy+dy*t))
        if not(0<=x<W and 0<=y<H):return None
        if erst is None:
            if m[y,x]:erst=t
        elif not m[y,x]:return t-erst if t-erst<=STRICH*q else None
    return None
def ringe(g,q,gb):
    """g: Tinte 0..1, gb: Eintraege aus griff.finde -> Ringe [dict(x,y,rx,ry,s,oben,q)] ueber diesen Gittern"""
    m=(g>SCHWELLE).astype(np.uint8);H,W=m.shape;aus=[]
    for gr in gb:
        lage=_gitter(m,gr['kasten'],q)
        if lage is None:continue
        top,S=lage;ds=float(np.mean(np.diff(S)));X0,X1=max(0,int(S[0]-ds)),min(W,int(S[-1]+ds)+1);Y0=max(0,int(top-(UEBER+.9)*q))
        if X1<=X0 or top-Y0<.5*q:continue
        a=m[Y0:top+1,X0:X1];K=[];L=[]                                    # L: alle Loecher, K: runde am richtigen Platz
        n,l,st,c=cv2.connectedComponentsWithStats(1-a,connectivity=4)
        for j in range(1,n):
            x,y,w,h,fl=st[j];cx,cy=X0+c[j][0],Y0+c[j][1]
            if x==0 or y==0 or x+w>=a.shape[1] or y+h>=a.shape[0]:continue                 # nicht eingeschlossen
            if w<.15*q or h<.15*q:continue
            L.append((cx,cy,w,h))
            if not(LOCH[0]*q<=w<=LOCH[1]*q and LOCH[0]*q<=h<=LOCH[1]*q and .6<w/h<1.7 and .55*w*h<fl<.95*w*h):continue    # rundes Loch
            if not(top-UEBER*q<cy<top) or np.min(np.abs(S-cx))>.35*ds:continue             # sitzt auf einer Saite dicht ueber dem Sattel
            oben=[_strich(m,cx,cy,dx,-1,q) for dx in(-1,0,1)]                             # nach oben frei: ein b oder A haette Stamm oder Schraege
            seit=[v for v in(_strich(m,cx,cy,-1,0,q),_strich(m,cx,cy,1,0,q)) if v]        # seitlich darf eine Nachbarmarke anstossen
            s=float(np.clip(np.median([v for v in oben if v]+seit or [.18*q]),.14*q,.3*q));rx,ry=w/2+s,h/2+s
            hoch=int(round(cy-ry-.35*q));sp=m[max(0,hoch):int(cy),max(0,int(cx-rx)):int(cx+rx)+1]
            stamm=hoch>=0 and sp.size and sp.all(0).any()                                  # Stamm nach oben: b-Vorzeichen, Buchstabe
            if stamm:continue
            K.append(dict(x=float(cx),y=float(cy),rx=float(rx),ry=float(ry),s=s,oben=top,q=float(q),ok=bool(all(oben) and seit)))
        dazu=True
        while dazu:                                                  # aneinanderstossende Ringe einer Reihe: gleich hoch und gross wie ein bewiesener
            dazu=False
            for r in K:
                if not r['ok'] and any(o['ok'] and abs(o['y']-r['y'])<.15*q and abs(o['x']-r['x'])<2.6*o['rx'] and abs((r['rx']-r['s'])/(o['rx']-o['s'])-1)<.3 for o in K):r['ok']=dazu=True
        OK=[r for r in K if r['ok']]
        # daneben in gleicher Hoehe ein Loch, das nicht mit neu gezeichnet wird: es wuerde angefressen, dann bleibt alles wie gedruckt
        stoert=lambda r:any(abs(cx-r['x'])<2*r['rx']+.35*q and abs(cy-r['y'])<.2*q and min(w,h)>=LOCH[0]*q and not any(abs(o['x']-cx)<2 and abs(o['y']-cy)<2 for o in OK) for cx,cy,w,h in L)
        while any(map(stoert,OK)):OK=[r for r in OK if not stoert(r)]        # wer ausscheidet, schuetzt seine Nachbarn mit
        for r in OK:
            if not any(np.hypot(r['x']-p['x'],r['y']-p['y'])<.5*q for p in aus):aus.append({k:v for k,v in r.items() if k!='ok'})
    return aus
def finde(g,q,gb,marken=()):
    """Ringe der Seite, die griffmarken nicht schon neu zeichnet; aehnlich grosse bekommen eine gemeinsame Groesse"""
    if g is None or not gb:return []
    R=[r for r in ringe(g,q,gb) if not any(abs(k['x']-r['x'])<r['rx'] and abs(k['y']-r['y'])<r['ry'] for k in marken)]
    if len(R)>2:
        med={k:float(np.median([r[k] for r in R])) for k in('rx','ry','s')}
        for r in R:
            if all(abs(r[k]/med[k]-1)<.15 for k in('rx','ry')):r.update(med)
    return R
def maske(r,shape):
    """alte Tinte des Rings; nur ueber dem Sattel, das Gitter bleibt"""
    m=np.zeros(shape,np.uint8);p=.08*r['q']
    cv2.ellipse(m,(int(round(r['x']*16)),int(round(r['y']*16))),(int((r['rx']+p)*16),int((r['ry']+p)*16)),0,0,360,1,-1,cv2.LINE_8,4)
    m[int(r['oben']):]=0;return m>0
def raeumen(R,*bilder):
    """Ringe aus den Arbeitsbildern nehmen (b, roh, vorlage, schutz, dick); gibt Kopien zurueck, None bleibt None"""
    if not R or all(a is None for a in bilder):return bilder
    aus=[None if a is None else a.copy() for a in bilder];da=next(a for a in aus if a is not None)
    for r in R:
        m=maske(r,da.shape)
        for a in aus:
            if a is not None:a[m]=0
    return tuple(aus)
def formen(R):
    """wie griffmarken.formen: je Ring [aussen, innen gegenlaeufig]"""
    t=np.linspace(0,2*np.pi,40,endpoint=False)
    e=lambda r,a,b:np.stack([r['x']+a*np.cos(t),r['y']+b*np.sin(t)],1)
    return [[e(r,r['rx'],r['ry']),e(r,r['rx']-r['s'],r['ry']-r['s'])[::-1]] for r in R]
