"""Unsichere Griffbilder (blass, Barre-Bogen) mit Akkordname und Griffbibliothek pruefen und neu zeichnen.
Der Druck entscheidet: gezeichnet wird nur, was an jeder Saite klar zu lesen ist; blasse Stellen nur, wenn genau ein Griff
der Bibliothek zum gelesenen Akkordnamen passt. Alle Tinte im geloeschten Kasten muss durch die Zeichnung erklaert sein."""
import cv2,numpy as np,json,re,functools,itertools,pathlib,sys,os,subprocess
TESS=r'C:\Program Files\Tesseract-OCR\tesseract.exe'
H_=pathlib.Path(__file__).resolve().parent
if str(H_) not in sys.path:sys.path.insert(0,str(H_))
import griff,schrift
# Schwellen der Zellbewertung (Anteil Tinte in der Punktscheibe), gemessen an den sicheren Gittern: siehe griffdaten.md
VOLL=.80;LEER=.45          # darueber sicher ein Punkt, darunter sicher keiner
REST=.05;FEHL=.10          # hoechstens so viel unerklaerte Drucktinte bzw. Zeichnung ohne Druck
STIMMUNG=(40,45,50,55,59,64)

# ---------------- Gitter ----------------
def _linien(p,anteil):
    r=np.flatnonzero(np.diff(np.r_[0,(p>anteil).astype(int),0]));return (r[::2]+r[1::2]-1)/2,r[1::2]-r[::2]
def geometrie(g,q,a):
    """-> dict(S Saiten-x, B Buende-y, ts, tb, sattel=(y0,y1)|None) oder None"""
    x0,y0,x1,y1=[max(0,int(v)) for v in a['kasten']]
    X0,Y0=max(0,x0-int(.3*q)),max(0,y0-int(.3*q));c=g[Y0:y1+int(.3*q),X0:x1+int(.3*q)]
    if min(c.shape)<q:return None
    for s in(.3,.2,.13,.08):
        m=(c>s).astype(np.uint8)
        v=cv2.morphologyEx(m,cv2.MORPH_OPEN,np.ones((int(1.2*q),1),np.uint8));h=cv2.morphologyEx(m,cv2.MORPH_OPEN,np.ones((1,int(1.5*q)),np.uint8))
        if not v.any() or not h.any():continue
        S,_=_linien(v.sum(0),.55*v.sum(0).max())
        if len(S)!=6:continue
        ds=float(np.median(np.diff(S)))
        if ds<.25*q or np.abs(np.diff(S)-ds).max()>.18*ds:continue
        S=np.linspace(S[0],S[-1],6) if np.abs(np.linspace(S[0],S[-1],6)-S).max()<.12*ds else S
        hz=h[:,int(S[0]):int(S[-1])+1];B,dick=_linien(hz.mean(1),.72)
        if len(B)<4:continue
        t=float(np.median(dick))
        # ein dicker Sattel zaehlt mit seiner Unterkante als Linie
        dk=dick>max(1.9*t,.18*q);B=np.where(dk,B+(dick-t)/2,B);oberst=(B-t/2,dick)
        d=np.diff(B);db=float(np.percentile(d,60))
        # nur die gleichmaessige Kette (Balken eines Barre oder Textstriche gehoeren nicht dazu)
        best=[]
        for i in range(len(B)):
            k=[i]
            while True:
                z=B[k[-1]]+db;j=int(np.argmin(np.abs(B-z)))
                if abs(B[j]-z)>.16*db or j==k[-1]:break
                k.append(j)
            if len(k)>len(best):best=k
        if len(best)<4 or len(best)>8 or not .35<ds/db<1.6:continue
        P=B[best];satt=None;i0=best[0]
        if dk[i0]:
            import griff
            if griff._gleich_dick(np.clip(c/max(.3,float(np.percentile(c,96))),0,1),S,P[0]+t/2-dick[i0],dick[i0]):satt=(P[0]+t/2-dick[i0],P[0]+t/2)
        P=np.linspace(P[0],P[-1],len(P))
        sb=_linien(v.sum(0),.55*v.sum(0).max())[1]
        return dict(S=S+X0,B=P+Y0,tb=float(np.clip(t,max(.07*q,1.6),.16*q)),ts=float(np.clip(np.median(sb),max(.07*q,1.6),.14*q)),
                    sattel=None if satt is None else (satt[0]+Y0,satt[1]+Y0))
    return None

# ---------------- Punkte, Balken, Bogen ----------------
def _flanken(gg,x,y,r,ts):
    a,b=int(y-r),int(x-r);R=int(2*r)+2
    if a<0 or b<0 or a+R>gg.shape[0] or b+R>gg.shape[1]:return 0.
    yy,xx=np.mgrid[a:a+R,b:b+R];m=((yy-y)**2+(xx-x)**2<=r*r)&(np.abs(xx-x)>.5*ts+.8);return float(gg[a:a+R,b:b+R][m].mean()) if m.any() else 0.
def _zellen(gg,G):
    """je Saite und Bund: (Bewertung 0..1, y des Punkts); der Saitenstrich selbst zaehlt nicht mit, sonst ist jede Zelle halb voll"""
    S,B=G['S'],G['B'];ds,db=S[1]-S[0],B[1]-B[0];ra=max(.28*ds,G['ts']/2+2.5);W=np.zeros((6,len(B)-1));Y=np.zeros_like(W)
    for i,x in enumerate(S):
        for r,(a,b) in enumerate(zip(B,B[1:])):
            ys=np.arange(a+max(.27*db,.9*ra),b-max(.27*db,.9*ra)+.5,1.)
            if not len(ys):ys=np.array([(a+b)/2])
            w=np.array([_flanken(gg,x,y,ra,G['ts']) for y in ys]);W[i,r]=w.max();Y[i,r]=ys[w>w.max()-.03].mean()
    return W,Y
def _radius(gg,P,ds):
    R=[]
    for x,y in P:
        t=[r for r in np.arange(.24,.62,.02)*ds if griff._kreis(gg,x,y,r)>.76];R.append(max(t) if t else .3*ds)
    return float(min(np.median(R),.44*ds)) if R else .34*ds
def _balken(gg,G,Y,W):
    """dicker Querstrich (Barre als Balken): -> [(bund, saite_von, saite_bis, y, dicke)]"""
    S,B=G['S'],G['B'];ds=S[1]-S[0];aus=[]
    for r in range(len(B)-1):
        y=None;voll=[]
        ys=np.arange(B[r]+.22*(B[1]-B[0]),B[r+1]-.22*(B[1]-B[0]),1.)
        if not len(ys):continue
        xm=(S[:-1]+S[1:])/2
        M=np.array([[griff._kreis(gg,x,y_,.16*ds) for x in xm] for y_ in ys])
        i=int((M>.8).sum(1).argmax());y=ys[i];voll=M[i]>.8
        j=0
        while j<5:
            if voll[j]:
                k=j
                while k<5 and voll[k]:k+=1
                x=int(xm[j]);sp=gg[max(0,int(y-.5*ds)):int(y+.5*ds),x]>.5;n=int(sp.sum())
                # ein Balken ist ueberall fast so dick wie ein Punkt; duenner: Bogenrest, eingeschnuert: einzelne Punkte
                dk=[]
                y0_=max(0,int(y-.6*ds))
                for x_ in range(int(S[j]),int(S[k])+1):
                    z_=np.flatnonzero(gg[y0_:int(y+.6*ds),x_]<=.5)+y0_-y
                    dk.append((z_[z_>0].min() if (z_>0).any() else .6*ds)-(z_[z_<0].max() if (z_<0).any() else -.6*ds)-1)
                if min(dk)>=.5*ds and min(dk)>=.65*np.percentile(dk,90):aus.append((r,j,k,float(y),float(min(np.median(dk),.8*ds))))
                j=k
            j+=1
    return aus
def _bogen(gg,G,P,rr,oben):
    """duenner Bogen ueber mehrere Saiten (Barre): Geradenstuecke der Linien und Punkte ausblenden, Rest als Parabel
    -> dict(x0,x1,koeff,dicke,maske) oder None"""
    S,B=G['S'],G['B'];ds,db=S[1]-S[0],B[1]-B[0]
    y0=max(0,int(oben));y1=int(B[-1]);x0,x1=max(0,int(S[0]-.5*ds)),int(S[-1]+.5*ds)+1
    m=(gg[y0:y1,x0:x1]>.4).astype(np.uint8)
    if not m.size:return []
    loch=np.zeros_like(m)
    for x in S:cv2.rectangle(loch,(int(round(x-x0-G['ts']))-1,0),(int(round(x-x0+G['ts']))+1,m.shape[0]),1,-1)
    quer=np.zeros_like(m)
    for y in B:cv2.rectangle(quer,(0,int(round(y-y0-.8*G['tb']))-1),(m.shape[1],int(round(y-y0+.8*G['tb']))+1),1,-1)
    if G['sattel']:cv2.rectangle(quer,(0,int(G['sattel'][0]-y0)-1),(m.shape[1],int(G['sattel'][1]-y0)+1),1,-1)
    punkte=np.zeros_like(m)
    for x,y in P:cv2.circle(punkte,(int(round(x-x0)),int(round(y-y0))),int(round(1.15*rr))+1,1,-1)
    f=m&(1-loch)&(1-quer)&(1-punkte)
    # Luecken an den Saiten schliessen, dann zusammenhaengende flache Stuecke suchen
    k=2*int(round(2*G['ts']))+5
    z=cv2.morphologyEx(f,cv2.MORPH_CLOSE,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(k,max(3,int(2*G['tb'])|1))))
    n,l,st,_=cv2.connectedComponentsWithStats(z);aus=[]
    for j in range(1,n):
        x,y,w,h,_a=st[j]
        if w<.75*ds or h>.75*db:continue
        yy,xx=np.nonzero((l==j)&(f>0))
        if len(np.unique(xx))<.45*w:continue
        ux=np.unique(xx);uy=np.array([yy[xx==u].mean() for u in ux]);dk=np.array([(xx==u).sum() for u in ux])
        d=float(np.median(dk))
        if d>.32*ds:continue
        K=np.polyfit(ux+x0,uy+y0,2);res=np.abs(np.polyval(K,ux+x0)-uy-y0)
        if np.median(res)>.08*db or K[0]<-.002/ds:continue
        a_,b_=float(ux.min()+x0),float(ux.max()+x0)
        if K[0]*((b_-a_)/2)**2<max(1.5,.09*db):continue
        # Enden stecken oft in den Endpunkten: bis zur naechsten Saite verlaengern
        for x_,_y in P:
            if 0<a_-x_<rr+.3*ds and abs(np.polyval(K,x_)-_y)<db:a_=x_
            if 0<x_-b_<rr+.3*ds and abs(np.polyval(K,x_)-_y)<db:b_=x_
        if b_-a_<.8*ds:continue
        aus.append(dict(x0=a_,x1=b_,K=K,dicke=max(d,1.5)))
    return aus
def _bogenform(b):
    x=np.linspace(b['x0'],b['x1'],40);y=np.polyval(b['K'],x);t=np.linspace(0,1,40);d=b['dicke']*(.55+.6*np.sin(np.pi*t))
    return np.vstack([np.stack([x,y-d/2],1),np.stack([x,y+d/2],1)[::-1]])

# ---------------- Akkordname ----------------
TON=dict(C=0,D=2,E=4,F=5,G=7,A=9,B=11,H=11)
ART={'':(0,4,7),'m':(0,3,7),'5':(0,7),'7':(0,4,7,10),'m7':(0,3,7,10),'maj7':(0,4,7,11),'mmaj7':(0,3,7,11),'6':(0,4,7,9),'m6':(0,3,7,9),'69':(0,4,7,9,2),
 'sus':(0,5,7),'sus4':(0,5,7),'sus2':(0,2,7),'7sus4':(0,5,7,10),'7sus':(0,5,7,10),'dim':(0,3,6),'dim7':(0,3,6,9),'m7b5':(0,3,6,10),'aug':(0,4,8),'+':(0,4,8),'7b5':(0,4,6,10),'aug7':(0,4,8,10),
 '7#5':(0,4,8,10),'9':(0,4,7,10,2),'m9':(0,3,7,10,2),'maj9':(0,4,7,11,2),'add9':(0,4,7,2),'add2':(0,4,7,2),'madd9':(0,3,7,2),'add11':(0,4,7,5),'add4':(0,4,7,5),'11':(0,4,7,10,2,5),
 '13':(0,4,7,10,2,9),'7b9':(0,4,7,10,1),'7#9':(0,4,7,10,3)}
def akkord(wort):
    """'F#m7/C#' -> (Grundton 0..11, Toene, Bass|None) oder None; deutsche und amerikanische Schreibweisen"""
    t=wort.strip().strip('.,:;|[]"\'`_—').replace('♭','b').replace('♯','#').replace('°','dim').replace('ø','m7b5').replace('Δ','maj7').replace(' ','')
    m=re.match(r'^\(?([A-H])(#|b|-?flat|-?sharp)?(.*?)\)?$',t)
    if not m:return None
    grund=(TON[m[1]]+({'#':1,'-sharp':1,'sharp':1,'b':-1,'-flat':-1,'flat':-1}.get(m[2],0)))%12;rest=m[3];bass=None
    b=re.search(r'/([A-H])(#|b)?$',rest)
    if b:bass=(TON[b[1]]+{'#':1,'b':-1,None:0}[b[2]])%12;rest=rest[:b.start()]
    rest=rest.replace('(','').replace(')','').replace('6/9','69').replace('M7','maj7').replace('Maj','maj').replace('ma7','maj7').replace('maj7maj7','maj7').replace('MA7','maj7')
    rest=re.sub(r'^(min|mi|-)',"m",rest) if not rest.startswith('maj') else rest
    if rest in('maj','M'):rest=''
    rest=rest.replace('majj','maj')
    if rest=='maj7' or rest in ART:return grund,frozenset((grund+i)%12 for i in ART[rest]),bass
    return None
@functools.lru_cache(1)
def bibliothek():
    D=json.load(open(H_/'quelle'/'guitar.json',encoding='utf-8')) if (H_/'quelle'/'guitar.json').exists() else json.load(open(H_/'guitar.json',encoding='utf-8'))
    aus=[]
    for L in D['chords'].values():
        for a in L:
            for p in a['positions']:
                f=tuple(-1 if x<0 else 0 if x==0 else x+p['baseFret']-1 for x in p['frets'])
                aus.append(dict(frets=f,barres=[b+p['baseFret']-1 for b in p.get('barres',[])],name=a['key']+a['suffix']))
    return aus
def namen(g,G,q):
    """Woerter ueber dem Gitter lesen -> [(wort, akkord)], die unterste Zeile zuerst"""
    S,B=G['S'],G['B'];x0,x1=max(0,int(S[0]-1.8*q)),int(S[-1]+1.8*q);oben=G['sattel'][0] if G['sattel'] else B[0];y1=int(oben-.15*q);y0=max(0,int(oben-4.2*q))
    if y1-y0<.8*q:return []
    c=g[y0:y1,x0:x1];f=max(1.,45/q);c=cv2.resize(c,None,fx=f,fy=f,interpolation=cv2.INTER_CUBIC);c=cv2.copyMakeBorder(c,20,20,20,20,0,value=0)
    W=schrift.lesen(np.clip(c,0,1),q*f,sprache='eng')
    Z={}
    for w in W:Z.setdefault(w[6],[]).append(w)
    aus=[]
    for z in sorted(Z.values(),key=lambda z:-z[0][2]):
        for t in [''.join(w[0] for w in z)]+[w[0] for w in z]:
            k=akkord(t)
            if k and k not in [a for _,a in aus]:aus.append((t,k))
    if not aus:                                                      # einzelne Buchstaben (C, D, G) uebersieht die Seitensuche: als Zeile lesen
        for t in _zeilen(g[y0:y1,x0:x1],q):
            k=akkord(t)
            if k and k not in [a for _,a in aus]:aus.append((t,k))
    return aus[:3]
def _zeilen(c,q):
    """Zeilen mit buchstabengrossen Zeichen, jede einzeln an Tesseract (Zeile, ein Zeichen allein als Zeichen); unterste zuerst"""
    n,l,st,_=cv2.connectedComponentsWithStats((c>.4).astype(np.uint8))
    K=sorted((j for j in range(1,n) if .55*q<st[j][3]<2.2*q and st[j][2]<3*q),key=lambda j:-(st[j][1]+st[j][3]))
    for _ in range(2):
        if not K:return
        o=K[0];ym=st[o][1]+st[o][3]/2;Z=[j for j in K if abs(st[j][1]+st[j][3]/2-ym)<.6*st[o][3]];K=[j for j in K if j not in Z]
        a=st[Z];x0,y0,x1,y1=a[:,0].min(),a[:,1].min(),(a[:,0]+a[:,2]).max(),(a[:,1]+a[:,3]).max()
        f=48./max(1,st[o][3]);i=cv2.resize(c[max(0,y0-3):y1+3,max(0,x0-3):x1+3],None,fx=f,fy=f,interpolation=cv2.INTER_CUBIC)
        i=255-(np.clip(cv2.copyMakeBorder(i,30,30,30,30,0,value=0),0,1)*255).astype(np.uint8)
        r=subprocess.run([TESS,'-','-','-l','eng','--psm','10' if len(Z)==1 else '7','--dpi','300'],input=cv2.imencode('.png',i)[1].tobytes(),capture_output=True,env=dict(os.environ,OMP_THREAD_LIMIT='1'))
        t=r.stdout.decode('utf-8','replace').strip()
        if t:yield t

# ---------------- Lage ('4fr') ----------------
@functools.lru_cache(None)
def _muster():
    A=[]
    for f,n in schrift.SCHNITTE:
        for z in '0123456789fr':
            G,_,_=schrift.bild(n,z);A.append((z,n,_norm(G)))
    return A
def _norm(G):
    ys,xs=np.nonzero(G>.5);G=G[ys.min():ys.max()+1,xs.min():xs.max()+1];h,w=G.shape
    k=np.zeros((24,24),np.float32);s=22/max(h,w);r=cv2.resize(G,(max(1,int(round(w*s))),max(1,int(round(h*s)))),interpolation=cv2.INTER_AREA)
    k[(24-r.shape[0])//2:(24-r.shape[0])//2+r.shape[0],(24-r.shape[1])//2:(24-r.shape[1])//2+r.shape[1]]=r
    k=cv2.GaussianBlur(k,(0,0),.8);k-=k.mean();return k/max(np.linalg.norm(k),1e-6)
def lage(g,G,q):
    """Lagenangabe rechts oder links neben dem Gitter -> dict(n,text,schnitt,kasten) oder None"""
    S,B=G['S'],G['B'];ds,db=S[1]-S[0],B[1]-B[0]
    for x0,x1 in((S[-1]+.45*ds,S[-1]+4*q),(S[0]-4*q,S[0]-.45*ds)):
        X0,X1=max(0,int(x0)),min(g.shape[1],int(x1));Y0,Y1=max(0,int(B[0]-.4*db)),int(B[-1]+.2*db)
        if X1-X0<.4*q:continue
        n,l,st,_=cv2.connectedComponentsWithStats((g[Y0:Y1,X0:X1]>.4).astype(np.uint8))
        K=[j for j in range(1,n) if .35*q<st[j][3]<1.6*q and st[j][2]<1.8*q and st[j][4]>.02*q*q]
        if not K:continue
        # die Zeile der obersten Zeichen
        o=min(K,key=lambda j:st[j][1]);ym=st[o][1]+st[o][3]/2
        Z=sorted((j for j in K if abs(st[j][1]+st[j][3]/2-ym)<.4*st[o][3]+.2*q),key=lambda j:st[j][0])
        if x1<S[0]:Z=Z[-4:]
        text='';wahl=[];kast=[]
        for j in Z:
            x,y,w,h,_a=st[j]
            if kast and x-kast[-1][2]>.6*q:break
            p=np.where(l[y:y+h,x:x+w]==j,g[Y0+y:Y0+y+h,X0+x:X0+x+w],0)
            if p.max()<.5:break
            k=_norm(p/p.max());asp=h/max(w,1);best={}
            for z,nm,M in _muster():
                v=float((k*M).sum())
                if v>best.get(z,(0,''))[0]:best[z]=(v,nm)
            R=sorted(best,key=lambda z:-best[z][0]);z=R[0]
            if best[z][0]<.78 or z.isdigit() and best[z][0]-best[R[1]][0]<.04:break
            text+=z;wahl.append(best[z][1]);kast.append((X0+x,Y0+y,X0+x+w,Y0+y+h))
        m=re.match(r'^([2-9]|1[0-9])(fr)?$',text)
        if m and (m[2] or len(Z)==len(text) and Y0+ym<B[1]+.15*db):
            K_=np.array(kast);return dict(n=int(m[1]),text=text,ganz=len(text)==len(K) and (g[int(max(y for *_,y in kast))+2:int(max(y for *_,y in kast)+1.2*q),int(min(k_[0] for k_ in kast)):int(max(k_[2] for k_ in kast))+1]>.4).sum()<.03*q*q,schnitt=max(set(wahl),key=wahl.count),kasten=(int(K_[:,0].min()),int(K_[:,1].min()),int(K_[:,2].max()),int(K_[:,3].max())),zeichen=kast)
    return None
def _frei(g,G,q):
    """steht neben den obersten Buenden nichts, was eine Lagenangabe sein koennte?"""
    S,B=G['S'],G['B'];ds,db=S[1]-S[0],B[1]-B[0];y0,y1=max(0,int(B[0]-.2*db)),int(B[2]+.2*db)
    for a,b in((S[-1]+.6*ds,S[-1]+2.2*q),(S[0]-2.2*q,S[0]-.6*ds)):
        c=(g[y0:y1,max(0,int(a)):max(0,int(b))]>.4).astype(np.uint8)
        n,_,st,_=cv2.connectedComponentsWithStats(c)
        if any(.3*q<st[j][3]<1.6*q and st[j][4]>.04*q*q for j in range(1,n)):return False
    return True
def lageformen(L):
    F=[]
    for z,(x0,y0,x1,y1) in zip(L['text'],L['zeichen']):
        C=schrift.umriss(L['schnitt'],z);A=np.vstack(C);u,o=A.min(0),A.max(0);s=np.array([x1-x0,y1-y0])/(o-u)
        F.append([(c-u)*s+[x0,y0] for c in C])
    return F

# ---------------- Pruefen und Zeichnen ----------------
def _ell(x,y,r):t=np.linspace(0,2*np.pi,40,endpoint=False);return np.stack([x+r*np.cos(t),y+r*np.sin(t)],1)
def _rec(x0,y0,x1,y1):return np.array([[x0,y0],[x1,y0],[x1,y1],[x0,y1]],float)
def formen(griff_,G,q):
    """griff_: dict(P=[(x,y)], r, balken, boegen) -> Polygone in der Reihenfolge von griff.py (Saiten, Buende, Sattel, ...)"""
    S,B,ts,tb=G['S'],G['B'],G['ts'],G['tb']
    F=[_rec(x-ts/2,B[0]-tb/2,x+ts/2,G.get('ende',B[-1]+tb/2)) for x in S]+[_rec(S[0]-ts/2,y-tb/2,S[-1]+ts/2,y+tb/2) for y in B]
    if G['sattel']:F.append(_rec(S[0]-ts/2,G['sattel'][0],S[-1]+ts/2,G['sattel'][1]))
    F+=[_ell(x,y,griff_['r']) for x,y in griff_['P']]
    for _r,a,b,y,d in griff_['balken']:F+=[_rec(S[a],y-d/2,S[b],y+d/2),_ell(S[a],y,d/2),_ell(S[b],y,d/2)]
    F+=[_bogenform(b) for b in griff_['boegen']]
    return F
def maske(F,shape,q,kaesten):
    """alte Tinte, die geloescht werden darf: Gitter mit Punkten und Barre, Lagenangabe (nie Akkordname, x, o)"""
    m=np.zeros(shape,bool)
    for k_ in kaesten:x0,y0,x1,y1=[max(0,int(v)) for v in k_];m[y0:y1,x0:x1]=True
    return m
def _probe(gg,F,G,q,kaesten):
    """-> (unerklaerte Drucktinte, Zeichnung ohne Druck, groesster Fleck unerklaert in q^2)"""
    K_=np.array(kaesten);x0,y0=[max(0,int(v)) for v in K_[:,:2].min(0)];x1,y1=[int(v) for v in K_[:,2:].max(0)]
    drin=maske(None,gg.shape,q,kaesten)[y0:y1,x0:x1];c=np.where(drin,gg[y0:y1,x0:x1],0);m=np.zeros((c.shape[0],c.shape[1]),np.uint8)
    for p in F:cv2.fillPoly(m,[np.round((p-[x0,y0])*16).astype(np.int32)],1,cv2.LINE_8,4)
    k=np.ones((2*max(1,int(.1*q))+1,)*2,np.uint8);ink=c>.55;frei=(ink&~(cv2.dilate(m,k)>0)).astype(np.uint8)
    n,_,st,_=cv2.connectedComponentsWithStats(frei);fleck=max((st[j][4] for j in range(1,n)),default=0)/q**2
    # ein breites Stueck ohne Erklaerung ist ein Zeichen (kleiner Bogen, Balken), kein Korn: es ginge sonst verloren
    breit=max((st[j][2] for j in range(1,n)),default=0)/((G['S'][1]-G['S'][0]) or 1)
    soft=((c>.35)&~(cv2.dilate(m,k)>0)).astype(np.uint8);n2,_,st2,_=cv2.connectedComponentsWithStats(soft)
    breit=max(breit,max((st2[j][2] for j in range(1,n2) if st2[j][4]>.03*q*q),default=0)/(G['S'][1]-G['S'][0]))
    ohne=(m>0)&~(cv2.dilate((c>.2).astype(np.uint8),k)>0)
    return float(frei.sum()/max(1,ink.sum())),float(ohne.sum()/max(1,m.sum())),float(fleck),float(breit)
def bibgriffe(ak,lg,nb):
    """Punktmuster (je Saite Bund im Gitter, 0 = keiner) aller Bibliotheksgriffe zum Akkord in dieser Lage, mit Barre-Bund"""
    grund,toene,bass=ak;aus=[]
    for p in bibliothek():
        T=[(STIMMUNG[i]+f)%12 for i,f in enumerate(p['frets']) if f>=0]
        ok=toene|({bass} if bass is not None else set())
        if not T or any(t not in ok for t in T) or grund not in T or len(set(toene)-set(T))>(1 if len(toene)>2 else 0):continue
        if bass is not None and T[0]!=bass:continue
        r=tuple(0 if f<=0 else f-lg+1 for f in p['frets'])
        if any(f>0 and not 1<=x<=nb for f,x in zip(p['frets'],r)):continue
        aus.append((r,p))
    return aus

def pruefen(g,q,a,merke=None):
    """g: Tinte 0..1, a: Eintrag aus griff.finde -> dict(sicher, grund, formen, kasten, lage, ...)"""
    def nein(grund,**k):return dict(sicher=False,grund=grund,**k)
    G=geometrie(g,q,a)
    if G is None:return nein('gitter')
    S,B=G['S'],G['B'];ds,db=S[1]-S[0],B[1]-B[0];nb=len(B)-1
    x0,x1=S[0]-.25*q,S[-1]+.25*q+1
    oben=G['sattel'][0] if G['sattel'] else B[0]-G['tb']/2
    c=g[max(0,int(B[0])):int(B[-1])+1,max(0,int(S[0])):int(S[-1])+1]
    if not c.size:return nein('gitter')
    satt=max(.2,float(np.percentile(c,96)));gg=np.clip(g[:int(B[-1]+2*q),:int(S[-1]+5*q)]/satt,0,1)
    W,Y=_zellen(gg,G)
    if merke is not None:merke.update(W=W)
    bk=_balken(gg,G,Y,W)
    unter={(i,r) for r,a_,b_,y,d in bk for i in range(a_,b_+1)}
    klar=[(i,r) for i in range(6) for r in range(nb) if W[i,r]>=VOLL and (i,r) not in unter]
    zweifel=[(i,r) for i in range(6) for r in range(nb) if LEER<W[i,r]<VOLL and (i,r) not in unter]
    P=[(S[i],Y[i,r]) for i,r in klar];rr=_radius(gg,P,ds)
    bo=_bogen(gg,G,P+[(S[i],Y[i,r]) for i,r in zweifel],rr,oben-.8*db)
    # ein Barre-Bogen verbindet gegriffene Saiten: unter beiden Enden sitzt ein Punkt (sonst ist es der Rand eines o oder x)
    sp={i for i,_r in klar+zweifel}|{i for _r,a_,b_,*_ in bk for i in range(a_,b_+1)}
    bo=[b for b in bo if all(any(abs(S[i]-x_)<.45*ds for i in sp) for x_ in(b['x0'],b['x1']))]
    if bo:
        g2=gg.copy()
        for b in bo:
            x_=np.linspace(b['x0']+rr,b['x1']-rr,40)
            if x_[-1]>x_[0]:cv2.polylines(g2,[np.round(np.stack([x_,np.polyval(b['K'],x_)],1)).astype(np.int32)],False,0.,int(b['dicke']+3))
        W,Y=_zellen(g2,G)
        klar=[(i,r) for i,r in klar if W[i,r]>=VOLL];zweifel=[(i,r) for i in range(6) for r in range(nb) if LEER<W[i,r]<VOLL and (i,r) not in unter];P=[(S[i],Y[i,r]) for i,r in klar]
    if bk and ds<20:return nein('Balken zu grob',W=W)
    if not klar and not bk:return nein('keine Punkte',W=W)
    if len(zweifel)>3:return nein('zu viele blasse Stellen',W=W)
    # Kasten: was geloescht wird. Oben nur bis zum Gitter bzw. Bogen, damit x und o stehen bleiben
    ob=oben-1;kasten=(int(x0),int(ob),int(x1),int(B[-1]+.25*q)+1);extra_=[]
    for b in bo:
        P_=_bogenform(b);a_,c_=P_.min(0)-1,P_.max(0)+2
        if c_[1]>a_[1] and a_[1]<ob:extra_.append((int(a_[0]),int(a_[1]),int(c_[0]),int(min(c_[1],ob+1))))
    ob=min([ob]+[k_[1] for k_ in extra_])
    # ueber dem Gitter darf nichts Breites stehen bleiben (nicht erkannter Bogen waere halb Druck, halb neu)
    a_,b_=max(0,int(oben-1.2*db)),max(0,int(ob)-1);c_=(gg[a_:b_,max(0,int(S[0]-.3*ds)):int(S[-1]+.3*ds)]>.35).astype(np.uint8)
    if c_.size:
        n_,_,st_,_=cv2.connectedComponentsWithStats(c_)
        if any(st_[j][2]>1.6*ds and st_[j][3]<.8*db and st_[j][4]<.3*ds*st_[j][2] for j in range(1,n_)):return nein('Rest ueber dem Gitter',W=W)
    # offene Gitter: Saiten laufen unten ueber den letzten Bund hinaus
    y_=int(B[-1]+G['tb'])+1
    while y_<min(g.shape[0],int(B[-1]+db)) and sum(g[y_,max(0,int(x)-2):int(x)+3].max()>.35*satt for x in S)>=5:y_+=1
    if y_-B[-1]>.15*db+G['tb']:G['ende']=float(y_);kasten=(kasten[0],kasten[1],kasten[2],y_+2)
    # das gefundene Gitter muss vollstaendig sein: oben keine Saiten weiter, unten kein Punkt unter dem letzten Bund
    y_=int(oben-.45*db)
    if y_>0 and sum(g[y_-2:y_+3,max(0,int(x)-2):int(x)+3].max(1).min()>.35*satt for x in S)>=4:return nein('Gitter oben abgeschnitten',W=W)
    g_=np.clip(g/satt,0,1);ra_=max(.28*ds,G['ts']/2+2.5)
    if any(_flanken(g_,x,y,ra_,G['ts'])>.55 for x in S for y in np.arange(B[-1]+.3*db,B[-1]+.75*db,2.)):return nein('Gitter unten abgeschnitten',W=W)
    def bild(extra):
        Q=[(S[i],Y[i,r]) for i,r in klar+extra];D=dict(P=Q,r=rr,balken=bk,boegen=bo);F=formen(D,G,q);return F,_probe(gg,F,G,q,[kasten]+extra_)
    def punktmuster(extra):
        f=[0]*6
        for r,a_,b_,y,d in bk:
            for i in range(a_,b_+1):f[i]=max(f[i],r+1)
        for i,r in klar+extra:f[i]=max(f[i],r+1)
        return tuple(f)
    def passt(p):
        F,(rest,ohne,fleck,breit)=p;return rest<REST and ohne<FEHL and fleck<.06 and breit<.35
    V=[list(x) for n in range(len(zweifel)+1) for x in itertools.combinations(zweifel,n)]
    V=[(x,bild(x)) for x in V if all(W[i,r]>=.6 for i,r in x)];V=[(x,p) for x,p in V if passt(p)]
    if merke is not None:merke.update(W=W,klar=klar,zweifel=zweifel,boegen=bo,balken=bk,probe=[p[1] for _,p in V] or bild([])[1])
    if not V:return nein('Tinte unerklaert',W=W)
    # ein Finger je Saite; ein tieferer Punkt auf derselben Saite nur als Ende eines Barre
    bar_r={r for r,*_ in bk}|{int(np.clip((np.polyval(b['K'],(b['x0']+b['x1'])/2)-B[0])//db,0,nb-1)) for b in bo}
    def eindeutig(extra):
        alle=klar+extra
        return all(sum(1 for i,r in alle if i==s and r not in bar_r)<=1 for s in range(6))
    V=[(x,p) for x,p in V if eindeutig(x)]
    if not V:return nein('zwei Punkte je Saite',W=W)
    L=None if G['sattel'] else lage(g,G,q)
    # ohne Sattel und ohne irgendein Zeichen daneben: erste Lage
    lg=1 if G['sattel'] else L['n'] if L else 1 if _frei(g,G,q) else None
    if not zweifel:
        x,(F,pr)=V[0];weg='Druck'
        ak=None
    else:
        if lg is None:return nein('blass, Lage unbekannt',W=W)
        N=namen(g,G,q)
        if not N:return nein('blass, kein Akkordname',W=W)
        T=[]
        for wort,ak in N:
            B_=bibgriffe(ak,lg,nb)
            for x,p in V:
                f=punktmuster(x)
                for r,pos in B_:
                    # Bibliotheksgriff deckt sich genau mit den Punkten: je Saite gleich, unter einem Barre hoechstens der Barre-Bund
                    if r==f:T.append((x,p,wort))
        treffer={tuple(x):(x,p,w) for x,p,w in T}
        if len(treffer)!=1:return nein('blass, kein eindeutiger Griff (%d)'%len(treffer),W=W,namen=[w for w,_ in N])
        x,(F,pr),wort=next(iter(treffer.values()));weg='Akkord '+wort
    # Lagenangabe nur als Ganzes neu setzen, sonst bleibt sie Druck
    if L and not L['ganz']:L=None
    lf=lageformen(L) if L else []
    kaesten=[kasten]+extra_+([(L['kasten'][0]-2,L['kasten'][1]-2,L['kasten'][2]+2,L['kasten'][3]+2)] if L else [])
    return dict(sicher=True,grund=weg,formen=F,kasten=kasten,kaesten=kaesten,lage=L,lageformen=lf,probe=pr,saiten=6,buende=len(B),sattel=bool(G['sattel']),
                mass=(float(S[-1]-S[0]),float(B[-1]-B[0])),punkte=len(klar)+len(x),muster=punktmuster(x))

def punkte_rund(g,P,satt=1.):
    """Sind die gezeichneten Punkte im Druck wirklich runde, volle Punkte? Ein x (gedaempfte Saite) reicht an den Ecken ueber den Kreis hinaus und
    laesst die Seiten frei; in sehr kleinem oder grobem Druck sehen beide gleich aus, dann entscheidet niemand und das Bild bleibt Druck"""
    g=np.minimum(g/satt,1).astype(np.float32);H=[]
    for p in P:
        x,y,r=(p[:,0].min()+p[:,0].max())/2,(p[:,1].min()+p[:,1].max())/2,np.ptp(p[:,0])/2;an=lambda f,w:cv2.remap(g,(x+f*r*np.cos(np.radians(w))).astype(np.float32),(y+f*r*np.sin(np.radians(w))).astype(np.float32),cv2.INTER_LINEAR)
        if np.sort(an(1.25,np.arange(-20,21,4)[None]+np.array([[45],[135],[225],[315]])).max(1))[1]>.5:return False
        H.append(float(an(.8,np.arange(-10,11,5)[None]+np.array([[0],[180]])).mean()))
    return not H or float(np.median(H))>=.62 and min(H)>=.4
def bestaetigt(g,q,a):
    """Steht genau dieses Griffmuster in der Bibliothek unter dem gedruckten Akkordnamen? Dann sind auch unrunde Punkte Punkte"""
    G=geometrie(g,q,a)
    if G is None:return False
    S,B=G['S'],G['B'];ds,db=S[1]-S[0],B[1]-B[0];f=[0]*6
    for p in a['formen']:
        if len(p)!=40:continue
        x,y=(p[:,0].min()+p[:,0].max())/2,(p[:,1].min()+p[:,1].max())/2;i,r=int(np.abs(S-x).argmin()),int((y-B[0])//db)
        if abs(S[i]-x)>.4*ds or not 0<=r<len(B)-1:return False
        f[i]=max(f[i],r+1)
    L=None if a.get('sattel') else lage(g,G,q);lg=1 if a.get('sattel') else L['n'] if L else 1 if _frei(g,G,q) else None
    return lg is not None and any(tuple(r)==tuple(f) for _,ak in namen(g,G,q) or [] for r,_ in bibgriffe(ak,lg,len(B)-1))
def nachbessern(g,q,A):
    """unsichere Eintraege aus griff.finde, soweit moeglich, sicher machen (in place) -> A"""
    M=[a for a in A if a['sicher']]
    for a in A:
        if a['sicher']:continue
        try:r=pruefen(g,q,a)
        except Exception as e:r=dict(sicher=False,grund=repr(e))
        if not r['sicher']:continue
        # alle Bilder einer Seite sind gleich gross
        if M and (abs(r['mass'][0]/np.median([m['mass'][0] for m in M])-1)>.12):continue
        a.update(r)
    satt=lambda k:max(.2,float(np.percentile(g[max(0,k[1]):k[3],max(0,k[0]):k[2]],96)))
    for a in A:                                                      # x auf einer Saite wuerde sonst zum Punkt: das Bild bleibt Druck
        if a['sicher'] and not punkte_rund(g,[p for p in a['formen'] if len(p)==40],satt(a['kasten'])) and not bestaetigt(g,q,a):a['sicher']=False;a['grund']='Punkte nicht eindeutig rund'
    return A
