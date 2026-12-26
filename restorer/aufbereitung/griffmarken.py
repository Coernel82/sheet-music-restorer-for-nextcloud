"""Marken ueber dem Griffbild: x (Saite nicht spielen) und o (leere Saite). Erkannt wird nur, was nach Form, Lage auf der Saite
und Groesse der Seite eindeutig ist; alles andere bleibt Druck."""
import cv2,numpy as np
N=20                                                                # Kantenlaenge des normierten Ausschnitts
def _lage(grif):
    """Saiten-x und Gitteroberkante aus den Formen von griff.finde (erst die Saiten, dann die Querlinien, dann der Sattel)"""
    F=grif['formen'];ns,nb=grif['saiten'],grif['buende'];S=np.array([(p[:,0].min()+p[:,0].max())/2 for p in F[:ns]])
    oben=F[ns][:,1].min()
    if grif.get('sattel'):oben=min(oben,F[ns+nb][:,1].min())
    return S,float(oben)
def _oberkante(g,S,oben,ds):
    """oberster Bildzeile des Gitterstrichs im Druck: Zeile, von der an nicht mehr fast die ganze Breite dunkel ist"""
    x0,x1=max(0,int(S[0])),int(S[-1])+1;H=g.shape[0];y=int(round(oben));a,b=max(0,int(oben-.5*ds)),min(H,int(oben+.5*ds)+1)
    if b<=a or x1<=x0:return None
    z=g[a:b,x0:x1];f=(z>.4*np.percentile(z,95)).mean(1);dick=np.flatnonzero(f>.72)
    if not len(dick):return None
    i=dick[np.argmin(np.abs(dick+a-y))]
    while i>0 and f[i-1]>.72:i-=1
    return a+int(i)
def _vorlagen():
    """Idealbilder auf N x N: Ringe und Kreuze mit verschiedenen Strichbreiten und Unschaerfen"""
    R=8;yy,xx=(np.mgrid[0:N*R,0:N*R]+.5)/(N*R)*2.3-1.15;aus={'o':[],'x':[],'nein':[]}
    for w in(.12,.2,.3,.42):
        r=np.hypot(xx,yy);o=((r<=1.02)&(r>=1.02-w)).astype(np.float32)
        x=((np.minimum(np.abs(xx-yy),np.abs(xx+yy))/np.sqrt(2)<=w/2)&(np.maximum(np.abs(xx),np.abs(yy))<=1)).astype(np.float32)
        for art,b in(('o',o),('x',x)):
            for s in(.5,1.2,2.):aus[art].append(cv2.GaussianBlur(cv2.resize(b,(N,N),interpolation=cv2.INTER_AREA),(0,0),s))
    for b in((np.hypot(xx,yy)<=1.),(np.maximum(np.abs(xx),np.abs(yy))<=1),((np.abs(xx)<=.2)|(np.abs(yy)<=.2))&(np.maximum(np.abs(xx),np.abs(yy))<=1)):     # Klecks, Block, stehendes Kreuz
        for s in(.5,1.2,2.):aus['nein'].append(cv2.GaussianBlur(cv2.resize(b.astype(np.float32),(N,N),interpolation=cv2.INTER_AREA),(0,0),s))
    def norm(a):a=a-a.mean();return a/max(np.linalg.norm(a),1e-6)
    return {k:np.stack([norm(a).ravel() for a in v]) for k,v in aus.items()}
V=_vorlagen()
def _merkmale(g,cx,cy,rx,ry):
    """Ausschnitt [cx±1.15rx, cy±1.15ry] auf N x N bringen und gegen die Idealbilder und die Formregeln pruefen"""
    M=np.float32([[2.3*rx/N,0,cx-1.15*rx+1.15*rx/N-.5],[0,2.3*ry/N,cy-1.15*ry+1.15*ry/N-.5]])
    p=cv2.warpAffine(g,M,(N,N),flags=cv2.INTER_LINEAR|cv2.WARP_INVERSE_MAP,borderMode=cv2.BORDER_CONSTANT)
    a=p-p.mean();n=np.linalg.norm(a)
    if n<1e-3:return None
    a=a/n;k={art:float((v@a.ravel()).max()) for art,v in V.items()}
    sym=min(float((a*a[:,::-1]).sum()),float((a*a[::-1]).sum()),float((a*a[::-1,::-1]).sum()))
    def an(x,y):                                                     # Tinte an Punkten in Einheiten der Halbachsen
        X=((np.asarray(x)+1.15)/2.3*N-.5).astype(np.float32);Y=((np.asarray(y)+1.15)/2.3*N-.5).astype(np.float32)
        return cv2.remap(p,X.reshape(1,-1),Y.reshape(1,-1),cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE).ravel()
    spitze=float(np.percentile(p,95));t=np.linspace(0,2*np.pi,24,endpoint=False);rr=np.linspace(.45,1.1,8)
    ring=an(np.outer(rr,np.cos(t)),np.outer(rr,np.sin(t))).reshape(len(rr),-1).max(0)          # je Richtung der dunkelste Punkt
    mitte=float(an([0,-.15,.15,0,0],[0,0,0,-.15,.15]).mean())
    ri=np.linspace(.3,.85,5);arm=np.array([np.median([an([sx*r+d,sx*r-d,sx*r],[sy*r,sy*r,sy*r]).max() for r in ri]) for sx in(-1,1) for sy in(-1,1) for d in(.12,)])
    luecke=np.array([an([sx*.78],[sy*.78])[0] for sx,sy in((0,1),(0,-1),(1,0),(-1,0))])
    return dict(o=k['o'],x=k['x'],nein=k['nein'],sym=sym,spitze=spitze,loch=mitte/max(float(ring.mean()),1e-3),rund=float(np.percentile(ring,4))/max(spitze,1e-3),
                mitte=mitte/max(spitze,1e-3),arm=float(arm.min())/max(spitze,1e-3),frei=float(np.sort(luecke)[-2:].mean())/max(float(arm.mean()),1e-3))
def _urteil(m):
    """-> (art, guete) oder (None, 0). Guete = Abstand zur zweitbesten Deutung plus Aehnlichkeit."""
    if m is None or m['spitze']<.3 or m['sym']<.45:return None,0.
    # Ring: Loch in der Mitte und ringsum Tinte; ein sehr aehnliches Bild darf Luecken haben (duenner Druck)
    ab=m['o']-max(m['x'],m['nein']);hohl=m['loch']<.45
    if m['o']>.72 and m['o']-m['x']>.12 and ab>(.05 if hohl else .12) and m['loch']<.62 and m['rund']>(.15 if m['o']>.8 and hohl else .42):return 'o',ab+m['o']-.72
    if m['x']>.68 and m['x']-max(m['o'],m['nein'])>.12 and m['mitte']>.55 and m['arm']>.4 and m['frei']<.6:return 'x',m['x']-max(m['o'],m['nein'])+m['x']-.68
    return None,0.
def marken(g,grif,q):
    """Marken eines Gitters. g: Tinte 0..1 der Seite, grif: Eintrag aus griff.finde. Unsichere Gitter bleiben ganz Druck."""
    if not grif.get('sicher') or not grif.get('formen'):return []
    S,oben=_lage(grif);ds=float(np.mean(np.diff(S)));yl=_oberkante(g,S,oben,ds)
    if yl is None or ds<6:return []
    H,W=g.shape;X0,X1=max(0,int(S[0]-1.3*ds)),min(W,int(S[-1]+1.3*ds)+1);Y0=max(0,int(yl-2.6*ds))
    if yl-Y0<ds or X1<=X0:return []
    z=np.minimum(g[Y0:yl,X0:X1],1);h,w=z.shape;aus=[]
    for i,sx in enumerate(S):
        x_=sx-X0;a,b=max(0,int(x_-.5*ds)),min(w,int(x_+.5*ds)+1);f=z[max(0,int(h-1.3*ds)):,a:b]
        if not f.size:continue
        spitze=float(np.percentile(f,97))
        if spitze<.3:continue
        best=None
        for anteil in(.45,.6,.3):                                    # blasse oder verlaufene Marken trennen sich erst bei anderer Schwelle
            n,l,st,_=cv2.connectedComponentsWithStats((z>max(.14,anteil*spitze)).astype(np.uint8),connectivity=8)
            alle=[]
            for j in range(1,n):
                x,y,bw,bh,fl=st[j];aa,bb=max(x,a),min(x+bw,b)
                if bb<=aa or fl<.008*ds*ds:continue
                pix=l[y:y+bh,aa:bb]==j
                if not pix.any():continue
                zz=np.flatnonzero(pix.any(1));sp=np.flatnonzero(pix.any(0));t=(aa+sp[0],y+zz[0],aa+sp[-1]+1,y+zz[-1]+1,j,x,bw,y)
                if abs((t[0]+t[2])/2-x_)<=.45*ds:alle.append(t)
            teile=[t for t in alle if t[3]>=h-1.1*ds and t[3]-t[1]>.12*ds]          # unterste Teile: dicht ueber dem Gitter
            if not teile:continue
            tief=max(teile,key=lambda t:t[3]);teile=[tief];rest=[t for t in alle if t is not tief]
            while True:                                              # Bruchstuecke eines duennen Rings dazunehmen
                x0=min(t[0] for t in teile);y0=min(t[1] for t in teile);x1=max(t[2] for t in teile);y1=max(t[3] for t in teile)
                dazu=[t for t in rest if t[1]<y1+.12*ds and t[3]>y0-.16*ds and max(y1,t[3])-min(y0,t[1])<1.5*ds]
                if not dazu:break
                teile+=dazu;rest=[t for t in rest if not any(t is d for d in dazu)]
            if any(t[7]<h-2.3*ds for t in teile):continue             # haengt an Schrift oder Bogen darueber
            if any(t[6]>1.15*ds*len(S) or (t[6]>1.2*ds and (t[5]<x_-(i+.8)*ds or t[5]+t[6]>x_+(len(S)-1-i+.8)*ds)) for t in teile):continue
            bw=x1-x0;k=None
            for ab in(0.,.08,.16):                                   # unten kann Unschaerfe des Gitterstrichs mit im Kasten sein
                y2=y1-int(round(ab*ds))
                if ab and y1<h-.12*ds:break
                bh=y2-y0
                if not(.3*ds<bw<=1.05*ds+1 and .35*ds<bh<1.5*ds and .42<bw/bh<1.55):continue
                cx,cy,rx,ry=X0+(x0+x1)/2,Y0+(y0+y2)/2,bw/2,bh/2
                if abs(cx-sx)>.24*ds:continue
                m=_merkmale(g,cx,cy,rx,ry);art,gu=_urteil(m)
                if k is None or gu>k['guete']:k=dict(art=art,saite=i,x=float(cx),y=float(cy),r=float((rx+ry)/2),rx=float(rx),ry=float(ry),kasten=(int(X0+x0),int(Y0+y0),int(X0+x1),int(Y0+y1)),sicher=art is not None,guete=float(gu),sx=float(sx),ds=ds,oben=yl,m=m)
            if k is None:continue
            k['px']=np.isin(l[y0:y1,x0:x1],[t[4] for t in teile])
            if best is None or k['guete']>best['guete']:best=k
            if k['art'] and k['guete']>.3:break
        if best and not best['art']:                                  # verklebte Marke: das gelesene Griffbild sagt, dass auf dieser Saite nichts gegriffen wird
            m=best['m'];mu=grif.get('muster');dicht=yl-best['kasten'][3]<=.15*ds and best['kasten'][3]-best['kasten'][1]<1.2*ds
            if m and mu is not None and len(mu)==len(S) and mu[i]==0 and dicht:
                art='o' if m['o']>.5 and m['o']-m['x']>.4 and m['loch']<.3 else 'x' if m['x']>.5 and m['x']-m['o']>.4 and m['mitte']>.8 else None
                if art:best.update(art=art,sicher=True,guete=.1)
        if best:aus.append(best)
    return aus
def angleichen(M,q=None):
    """Alle Kandidaten einer Seite: eine Groesse, eine Hoehe ueber dem Gitter. Was davon abweicht, bleibt Druck."""
    S=[k for k in M if k['art']]
    if not S:return []
    ds=float(np.median([k['ds'] for k in S]));rx=float(np.median([k['rx'] for k in S]));ry=float(np.median([k['ry'] for k in S]));dy=float(np.median([k['oben']-k['y'] for k in S]))
    br={a:tuple(float(np.median([k[n] for k in S if k['art']==a])) for n in('rx','ry')) for a in 'ox' if any(k['art']==a for k in S)}   # x und o sind im Druck oft verschieden gross
    ok=[]
    for k in S:
        b_,h_=br[k['art']];passt=abs(k['ry']/h_-1)<.25 and abs(k['rx']/b_-1)<.3 and abs(h_/ry-1)<.45 and abs((k['oben']-k['y'])-dy)<.28*ds
        if passt and (len(S)>1 or k['guete']>.35):ok.append(k)        # eine einzelne Marke auf der Seite hat keine Gegenprobe
    if not ok:return []
    sw=float(np.clip(.2*min(rx,ry)+.04*ds,.1*ds,.17*ds))
    for k in ok:
        k['zx']=k['sx'];k['zy']=k['oben']-dy;k['zrx'],k['zry']=br[k['art']];k['zs']=sw
    return ok
def seite(g,G,q):
    """g, Liste aus griff.finde -> sichere, angeglichene Marken der Seite"""
    return angleichen([k for grif in G for k in marken(g,grif,q)],q)
def formen(marken,q=None):
    """Polygonlisten je Marke wie in griff.py: Ring = [aussen, innen gegenlaeufig], Kreuz = ein Zwoelfeck"""
    aus=[];t=np.linspace(0,2*np.pi,40,endpoint=False)
    for k in marken:
        x,y,a,b,s=k.get('zx',k['x']),k.get('zy',k['y']),k.get('zrx',k['rx']),k.get('zry',k['ry']),k.get('zs',.14*k['ds'])
        b=min(b,max(.5*b,k['oben']-y))                                # nie in den Gitterstrich zeichnen
        if k['art']=='o':
            e=lambda a_,b_:np.stack([x+a_*np.cos(t),y+b_*np.sin(t)],1)
            aus.append([e(a,b),e(max(a-s,.3*a),max(b-s,.3*b))[::-1]])
        else:
            h=min(s/2*1.414,.45*min(a,b))                             # halbe Strichbreite, waagerecht gemessen
            P=[(-a,-b),(-a+h,-b),(0,-h*b/a),(a-h,-b),(a,-b),(a,-b+h*b/a),(h,0),(a,b-h*b/a),(a,b),(a-h,b),(0,h*b/a),(-a+h,b),(-a,b),(-a,b-h*b/a),(-h,0),(-a,-b+h*b/a)]
            aus.append([np.array(P,float)+[x,y]])
    return aus
def maske(marke,q,shape):
    """alte Tinte der Marke (leicht geweitet), nie der Gitterstrich und nichts ausserhalb ihres Kastens"""
    m=np.zeros(shape,bool);x0,y0,x1,y1=marke['kasten'];r=max(1,int(round(.1*marke['ds'])))
    p=cv2.dilate(np.pad(marke['px'].astype(np.uint8),r),np.ones((2*r+1,2*r+1),np.uint8))>0
    a,b=y0-r,x0-r;ya,yb=max(0,a),min(shape[0],marke['oben'],a+p.shape[0]);xa,xb=max(0,b),min(shape[1],b+p.shape[1])
    xa,xb=max(xa,int(marke['sx']-.5*marke['ds'])),min(xb,int(marke['sx']+.5*marke['ds'])+1)           # beruehrende Nachbarmarken nicht anfressen
    if yb>ya and xb>xa:m[ya:yb,xa:xb]=p[ya-a:yb-a,xa-b:xb-b]
    return m
