"""Lange flache Boegen, die eine Notenlinie streifen oder auf ihr liegen, als eine Kurve schliessen.
Die vorhandenen Stuecke sagen nur, wo gesucht wird; alle Messpunkte kommen neu aus dem Druck. Im Zweifel bleibt alles, wie es ist."""
import numpy as np
SW=.4                                   # Tintenschwelle wie in halte.py
NEU=7.                                  # so lange (in q) darf der Bogen unsichtbar in der Linie laufen
LUECKE=30.                              # groesster Abstand zweier Stuecke (in q), ueber den gemeinsam eingepasst wird
MELD=None                               # Liste: Ablehnungsgruende sammeln

class Seite:
    def __init__(s,O,q,linien,dicke,koepfe,F):
        s.O,s.q,s.d,s.linien=O,float(q),float(dicke),linien;s.koepfe=np.array(koepfe,float).reshape(-1,2)
        s.A,s.C,s.T=F if F else (.68*q,.46*q,-.35)                        # uebliche Kopfellipse, falls die Seite keine liefert
    def nahe(s,x,y):
        """Notenlinie, die bei x in Reichweite eines Strichs um y liegt"""
        c=[v for a,z,ys,_ in s.linien if a<=x<=z for v in ys if abs(v-y)<.6*s.q];return min(c,key=lambda v:abs(v-y)) if c else None
    def imkopf(s,x,y,f=1.2):
        if not len(s.koepfe):return False
        u=x-s.koepfe[:,0];w=y-s.koepfe[:,1];co,si=np.cos(s.T),np.sin(s.T)
        return bool((((u*co+w*si)/(s.A*f))**2+((-u*si+w*co)/(s.C*f))**2<1).any())
    def messen(s,x,yp,t,tol):
        """-> (art, mitte, staerke); art: ok (gemessen) | in (in der Linie verschwunden) | dick (Hals, Kopf, Balken) | leer"""
        q,O=s.q,s.O;H=O.shape[0]
        if not(0<=x<O.shape[1] and q<yp<H-q):return 'leer',yp,0
        a=int(yp-.8*q);sp=O[a:int(yp+.8*q)+2,x]>SW;e=np.diff(np.r_[0,sp.astype(np.int8),0]);L=[(o+a,u+a-1) for o,u in zip(np.flatnonzero(e==1),np.flatnonzero(e==-1))]
        v=s.nahe(x,yp);hb=s.d/2+.5
        if v is not None and abs(yp-v)<hb+t/2+tol:                       # Strich und Linie koennen verschmelzen
            eo=(v-hb)-(yp-t/2);eu=(yp+t/2)-(v+hb);r=[(o,u) for o,u in L if o<=v+1 and u>=v-1]
            if max(eo,eu)<max(1.5,.06*q):return 'in',yp,0
            if r:
                o,u=r[0]
                if u-o+1>.62*q+s.d:return 'dick',yp,0
                ob,un=(v-hb)-o,u-(v+hb);m=o+t/2-.5 if eo>=eu else u-t/2+.5
                if (ob if eo>=eu else un)<.04*q:                         # an dieser Kante ist die Linie nicht verdickt
                    if max(eo,eu)<.1*q+1:return 'in',yp,0
                elif abs(m-yp)<=tol:return 'ok',m,0
        if not L:return 'leer',yp,0
        o,u=min(L,key=lambda r:max(r[0]-yp,yp-r[1],0)+.01*abs((r[0]+r[1])/2-yp));n=u-o+1
        if o-tol>yp or u+tol<yp:return 'leer',yp,0
        if n>max(.42*q,1.9*t):return 'dick',yp,0
        if v is not None and o<=v+hb and u>=v-hb:return 'leer',yp,0      # haengt an der Linie, passt aber nicht (oben schon geprueft)
        m=(o+u)/2;return ('ok',m,n) if abs(m-yp)<=tol else ('leer',yp,0)

def _punkte(s,x,y,t):
    """Messpunkte eines Stuecks neu aus dem Druck"""
    aus=[]
    for c,yc in zip(x,y):
        art,m,n=s.messen(int(c),yc,t,.1*s.q+1.5)
        if art=='ok':aus.append((float(c),m,n))
    return np.array(aus,float).reshape(-1,3)

def _kurven(s,P,x0,x1,grund=None):
    """glatte Kurven mit gleichbleibendem Kruemmungssinn durch alle Messpunkte, die einfachste zuerst -> (f, ri)"""
    q=s.q
    if len(P)<max(8,1.2*q):return
    u=lambda x:(x-(x0+x1)/2)/max(1,x1-x0)*2;X,Y=P[:,0],P[:,1];L=x1-x0;why='rest'
    for gd in(2,3,4):
        w=np.ones(len(X))
        for _ in range(3):
            p=np.polyfit(u(X),Y,gd,w=w);r=np.abs(Y-np.polyval(p,u(X)));w=np.where(r>.09*q+1,.15,1.)
        if np.percentile(r,92)>.055*q+1 or (r>.12*q+1.5).mean()>.02:why='rest';continue
        xs=np.linspace(x0,x1,200);ys=np.polyval(p,u(xs));c=np.interp(xs,[x0,x1],[ys[0],ys[-1]]);st=c-ys;ri=1 if st[np.abs(st).argmax()]>0 else -1;stich=(st*ri).max()      # ri=1: Scheitel oben
        k2=np.polyval(np.polyder(p,2),u(xs))*ri*(2/max(1,L))**2                 # >0: richtig herum gekruemmt
        if stich<max(.22*q,.012*L):why='gerade';continue
        if (k2<-.12*stich/L**2).mean()>.04 or k2.max()>.9/q:why='kruemmung';continue
        if stich>.22*L or np.abs(np.gradient(ys,xs)).max()>1:why='steil';continue
        yield (lambda x,p=p:np.polyval(p,u(x))),ri
        why='beleg'
    if grund is not None:grund.append(why)

def _passen(s,P,x0,x1,grund=None):return next(_kurven(s,P,x0,x1,grund),None)

def _verbinden(s,P,x0,x1,g0,g1,t,grund=None):
    """zwei Stuecke mit Luecke g0..g1: Kurve suchen, die auch in der Luecke vom Druck gedeckt ist -> (Messpunkte, f, ri)"""
    for f,ri in _kurven(s,P,x0,x1,grund):
        Q=P
        if g1>g0+2:
            for _ in range(2):                                            # Messpunkte aus der Luecke dazunehmen und neu einpassen
                x=np.arange(np.ceil(g0)+1,np.floor(g1));G=_punkte(s,x,f(x),t);r=_passen(s,np.vstack([P,G]),x0,x1)
                if r is None or r[1]!=ri:break
                Q=np.vstack([P,G]);f=r[0]
        if _belegt(s,f,x0,x1,t):return Q,f,ri
    return None

def _belegt(s,f,x0,x1,t):
    """die Kurve muss ueberall, wo sie neben der Linie liegt, Tinte treffen"""
    q=s.q;n=leer=lauf=laengst=unsichtbar=ul=0;tot=0
    for x in range(int(np.ceil(x0)),int(x1)+1):
        art,*_=s.messen(x,float(f(x)),t,.11*q+1.5);tot+=1
        if art=='in':ul+=1;unsichtbar=max(unsichtbar,ul)
        else:ul=0
        if art in('ok','leer'):n+=1;leer+=art=='leer';lauf=lauf+1 if art=='leer' else 0;laengst=max(laengst,lauf)
    return n>.25*tot and leer<=.06*n and laengst<=.4*q and unsichtbar<=NEU*q

def _kopf_dazwischen(s,f,a,z):
    if not len(s.koepfe):return False
    c=s.koepfe[(s.koepfe[:,0]>a-.6*s.A)&(s.koepfe[:,0]<z+.6*s.A)]
    return bool(len(c)) and bool((np.abs(c[:,1]-f(c[:,0]))<.6*s.q).any())

def _laufen(s,P,ri,t):
    """vom Ende aus weiter entlang der Kurve der letzten Messpunkte -> neue Messpunkte"""
    q=s.q;A=P[np.argsort(P[:,0]*ri)];pts=list(map(tuple,A));neu=[];x=int(round(pts[-1][0]));ohne=dict(leer=0,dick=0,**{'in':0});seit=0
    def einpassen():
        Q=np.array(pts[-int(9*q):]);Q=Q[Q[:,0]*ri>Q[-1,0]*ri-7*q];sp=np.ptp(Q[:,0])
        gd=2 if sp>2.5*q else 1;c=Q[-1,0];p=np.polyfit((Q[:,0]-c)/q,Q[:,1],gd)
        if gd==2:                                                    # ein Bogen kippt nicht in den Gegenschwung: falsch gekruemmt -> Gerade am Ende
            ganz=np.polyfit((P[:,0]-c)/q,P[:,1],2)[0] if np.ptp(P[:,0])>3*q else p[0]
            if p[0]*ganz<0:p=np.polyfit((Q[:,0]-c)/q,Q[:,1],1)
        return p,c
    if np.ptp([b[0] for b in pts[-int(9*q):] if b[0]*ri>pts[-1][0]*ri-7*q])==0:return np.empty((0,3))   # einzelner Punkt am Ende: keine Richtung, nicht verlaengern
    p,c=einpassen();k=0
    while True:
        x+=ri;seit+=1;yp=float(np.polyval(p,(x-c)/q))
        if not 2<=x<s.O.shape[1]-2 or abs(np.polyval(np.polyder(p),(x-c)/q))/q>1:break
        if s.imkopf(x,yp,1.25) or s.imkopf(x+ri*.15*q,yp,1.1):break       # kurz vor dem Kopf ist Schluss
        art,m,n=s.messen(x,yp,t,min(.2*q,.07*q+1+.012*seit))
        if art=='ok':
            pts.append((float(x),m,n));neu.append((float(x),m,n));seit=0;ohne=dict(leer=0,dick=0,**{'in':0});k+=1
            if k>=max(3,.4*q):p,c=einpassen();k=0
            continue
        ohne[art]+=1
        if ohne['leer']>.16*q+1 or ohne['dick']>.55*q or ohne['in']>NEU*q:break
    while neu:                                                       # einzelne Treffer am Ende sind Zufall
        n=1
        while n<len(neu) and abs(neu[-n][0]-neu[-n-1][0])<=3:n+=1
        if n>=.25*q:break
        del neu[-n:]
    return np.array(neu,float).reshape(-1,3)

def schliessen(O,q,linien,dicke,kurven,koepfe,F=None):
    """kurven: [(X,Y,D,nummer)] vorhandene Bogenstuecke -> [(X,Y,D,[ersetzte Nummern])]"""
    s=Seite(O,q,linien,dicke,koepfe,F);K=[]
    for X,Y,D,nr in kurven:
        X,Y,D=map(np.asarray,(X,Y,D))
        if len(X)<3 or X[-1]-X[0]<.8*q or np.median(D)>.42*q:continue      # dicker ist kein Bogen (Balken, Gabelansatz)
        x=np.arange(np.ceil(X[0]),np.floor(X[-1])+1);y=np.interp(x,X,Y)
        if s.nahe(int(x[len(x)//2]),float(y[len(y)//2])) is None and all(s.nahe(int(x[i]),float(y[i])) is None for i in(0,-1)):
            if not any(a-q<x[0]<z+q and ys[0]-4*q<y[0]<ys[-1]+4*q for a,z,ys,_ in linien):continue
        t=float(np.clip(np.median(D),.09*q,.3*q));P=_punkte(s,x,y,t);K.append(dict(x=x,y=y,t=t,P=P,nr=nr))
    K.sort(key=lambda k:-len(k['x']));aus=[];weg=set()
    for i,k in enumerate(K):
        if i in weg or len(k['P'])<q or k['x'][-1]-k['x'][0]<1.2*q:continue
        P,x0,x1,t,teile=k['P'],k['x'][0],k['x'][-1],k['t'],[i]
        # 1. weitere Stuecke, die auf derselben Kurve liegen
        weiter=True
        while weiter:
            weiter=False
            kand=sorted((max(m['x'][0]-x1,x0-m['x'][-1]),j) for j,m in enumerate(K) if j not in teile and j not in weg)
            for g,j in kand:
                m=K[j]
                if g>LUECKE*q:break
                if len(m['P'])<.5*q:continue
                a,z=min(x0,m['x'][0]),max(x1,m['x'][-1])
                if (z-a)-(x1-x0)<.4*q:continue                           # liegt innerhalb: nur Doppel, unten behandelt
                rechts=m['x'][-1]>x1
                if abs(float(np.median(m['y']))-float(np.median(k['y'])))>.22*(z-a):continue
                l0,l1=(x1,m['x'][0]) if rechts else (m['x'][-1],x0)
                r=_verbinden(s,np.vstack([P,m['P']]),a,z,l0,l1,t,MELD)
                if r is None:continue
                Q,f,_=r;rm=np.abs(m['P'][:,1]-f(m['P'][:,0]));ra=np.abs(P[:,1]-f(P[:,0]))
                if np.percentile(rm,90)>.06*q+1 or np.percentile(ra,90)>.06*q+1:
                    if MELD is not None:MELD.append(('teilrest',int(a),int(z)))
                    continue
                if l1>l0 and _kopf_dazwischen(s,f,l0,l1):
                    if MELD is not None:MELD.append(('kopf',int(a),int(z)))
                    continue
                P,x0,x1=Q,a,z;teile.append(j);weiter=True;break
        # 2. Enden entlang der Kurve verlaengern, soweit der Druck sie deckt
        r=_passen(s,P,x0,x1)
        erste=r
        for _ in range(3):
            dazu=False
            for ri in(1,-1):
                N=_laufen(s,P,ri,t)
                if not len(N):continue
                a,z=min(x0,N[:,0].min()),max(x1,N[:,0].max())
                if (z-a)-(x1-x0)<.3*q:continue
                for anteil in(1.,.66,.4):                              # zu weit gelaufen: kuerzer versuchen
                    n=int(len(N)*anteil)
                    if n<.25*q:break
                    M=N[:n];a,z=min(x0,M[:,0].min()),max(x1,M[:,0].max());Q=np.vstack([P,M]);r2=_passen(s,Q,a,z)
                    if r2 is not None and (r is None or r2[1]==r[1]) and _belegt(s,r2[0],a,z,t):P,x0,x1,r=Q,a,z,r2;dazu=True;break
            if not dazu:break
        if r is None:continue
        f=r[0];x=np.arange(np.ceil(x0),np.floor(x1)+1);y=f(x)
        # Enden nicht in Koepfe zeichnen
        va,vz=0,len(x)
        while va<vz-1 and s.imkopf(x[va],y[va],1.15):va+=1
        while vz>va+1 and s.imkopf(x[vz-1],y[vz-1],1.15):vz-=1
        x,y=x[va:vz],y[va:vz]
        y=_anschmiegen(s,x,y,P)
        if len(x)<3*q or not _belegt(s,f,x[0],x[-1],t):continue
        ersetzt=[j for j,m in enumerate(K) if j not in weg and m['x'][0]>x[0]-.6*q and m['x'][-1]<x[-1]+.6*q and (np.abs(np.interp(m['x'],x,y)-m['y'])<.3*q).mean()>.75]
        if i not in ersetzt:continue                                    # die neue Kurve muss das Ausgangsstueck ganz enthalten
        zugewinn=len(x)-max(len(K[j]['x']) for j in ersetzt)
        luecken=_luecken([K[j]['x'] for j in ersetzt])
        if zugewinn<.8*q and not luecken:continue
        frei=P[P[:,2]>0][:,2];tm=float(np.clip(np.median(frei) if len(frei)>.5*q else t,.09*q,.24*q))
        u=(x-x[0])/max(1,x[-1]-x[0]);D=np.maximum(.6*tm+.6*tm*np.sin(np.pi*u)**.6,1.6)
        weg.update(ersetzt);aus.append((x,y,D,[K[j]['nr'] for j in ersetzt]))
    return aus

def _anschmiegen(s,x,y,P):
    """die Einpassung traegt ueber die Luecken, an den Enden ist ein Bogen aber oft steiler: dort den Messpunkten folgen (hoechstens .15 q)"""
    import kurven
    i=np.round(P[:,0]-x[0]).astype(int);ok=(i>=0)&(i<len(x));i,m=i[ok],P[ok,1];ok=np.abs(m-y[i])<.15*s.q;i,m=i[ok],m[ok]
    n=np.bincount(i,minlength=len(x)).astype(float);z=np.where(n>0,np.bincount(i,m,minlength=len(x))/np.maximum(n,1),y)
    g=kurven.glatt(x,z,np.where(n>0,1.,.15),s.q);return y+np.clip(g-y,-.15*s.q,.15*s.q)

def _luecken(xs):
    """bleibt zwischen den ersetzten Stuecken etwas offen?"""
    I=sorted((x[0],x[-1]) for x in xs);z=I[0][1]
    for a,e in I[1:]:
        if a>z+1:return True
        z=max(z,e)
    return False
