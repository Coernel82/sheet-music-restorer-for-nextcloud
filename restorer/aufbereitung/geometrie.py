"""Glatte Formen statt ausgefranster: Haelse und Taktstriche als Geraden, Boegen als Kurven, gefuellte Koepfe als Ellipsen.
Gezeichnet wird nur, wo die Vorlage schon Tinte in dieser Form hat; Form und Staerke stammen aus der Seite."""
import sys,cv2,numpy as np
SH=4
TAKTZ=[];GRIFF_ALT=[]                                                    # ungeklaerte Griffbilder: Druckbild bleibt, zur Pruefung
HOHL=[]
def laeufe(m,achse):
    """Laufabschnitte: (reihe, anfang, ende) entlang der Achse"""
    a=m if achse==1 else m.T;p=np.zeros((a.shape[0],a.shape[1]+2),np.int8);p[:,1:-1]=a;d=np.diff(p,axis=1);r,s=np.nonzero(d==1);_,e=np.nonzero(d==-1);return r,s,e
FORMEN=[]
def flaeche(b,pkt,merken=True):
    if merken:FORMEN.append([np.asarray(pkt,float)])
    x,y,w,h=cv2.boundingRect(np.floor(pkt).astype(np.int32));x-=2;y-=2;w+=5;h+=5;X,Y=max(0,x),max(0,y);X1,Y1=min(b.shape[1],x+w),min(b.shape[0],y+h)
    if X1<=X or Y1<=Y:return
    k=np.zeros(((Y1-Y)*SH,(X1-X)*SH),np.uint8);cv2.fillPoly(k,[np.round((pkt-[X,Y]+.5)*SH-.5).astype(np.int32)],255)
    np.maximum(b[Y:Y1,X:X1],cv2.resize(k,(X1-X,Y1-Y),interpolation=cv2.INTER_AREA).astype(np.float32)/255,out=b[Y:Y1,X:X1])
def ell(cx,cy,a,c,th,f=1,n=72):
    t=np.linspace(0,2*np.pi,n,endpoint=False);u,v=a*f*np.cos(t),c*f*np.sin(t);return np.stack([cx+u*np.cos(th)-v*np.sin(th),cy+u*np.sin(th)+v*np.cos(th)],1)
def kerne(o,ko,F):
    """Tinte der Vorlage im Inneren eines Kopfes im Verhaeltnis zu seinem Rand; deutlich unter 1: innen hell"""
    A,C,T=F;g=int(A)+2;yy,xx=np.mgrid[-g:g+1,-g:g+1];u=xx*np.cos(T)+yy*np.sin(T);v=-xx*np.sin(T)+yy*np.cos(T);r=np.sqrt((u/A)**2+(v/C)**2);aus=[]
    for cx,cy in ko:
        x,y=int(round(cx)),int(round(cy));f=o[y-g:y+g+1,x-g:x+g+1] if y>=g and x>=g else o[:0]
        aus.append(float(np.percentile(f[r<.5],35)/max(np.percentile(f[(r>.55)&(r<.9)],70),.05)) if f.shape==r.shape else 1.)
    return aus
def gesprenkelt(o,cx,cy,F,kern_=1.):
    """gefuellter Kopf mit vielen kleinen Fehlstellen: das groesste helle Feld bleibt klein; bei einem hohlen Kopf ist es
    mindestens ein Zehntel der Flaeche (auch in groben Scans, wo das Loch nur grau ist)"""
    A,C,T=F;g=int(A)+2;x,y=int(round(cx)),int(round(cy));yy,xx=np.mgrid[-g:g+1,-g:g+1];u=xx*np.cos(T)+yy*np.sin(T);v=-xx*np.sin(T)+yy*np.cos(T);R=np.sqrt((u/A)**2+(v/C)**2)
    f=o[y-g:y+g+1,x-g:x+g+1] if y>=g and x>=g else o[:0]
    if f.shape!=R.shape:return False
    mitte=f[R<.4].mean()/max(f[(R>.6)&(R<.9)].mean(),1e-6);p=np.percentile(f[R<.9],85)
    def feld(s_):n,l,st,_=cv2.connectedComponentsWithStats(((f<s_*p)&(R<.8)).astype(np.uint8),connectivity=4);return st[1:,4].max(initial=0)/(R<1).sum()
    return mitte>.7 and feld(.7)<.085 or mitte>.94 and kern_>.74 and feld(.5)<.087
def koepfe(b,q):
    m=(b>.5).astype(np.uint8);K=cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(int(.8*q)|1,int(.6*q)|1));o=cv2.morphologyEx(m,cv2.MORPH_OPEN,K);n,l,st,ce=cv2.connectedComponentsWithStats(o);f=[]
    for j in range(1,n):
        x,y,w,h,a=st[j]
        if .95*q<w<1.65*q and .68*q<h<1.2*q:
            mo=cv2.moments((l[y:y+h,x:x+w]==j).astype(np.uint8),True);M=np.array([[mo['mu20'],mo['mu11']],[mo['mu11'],mo['mu02']]])/a;e,v=np.linalg.eigh(M)
            if a/(4*np.pi*np.sqrt(max(e[0]*e[1],1e-6)))>.93:th=np.arctan2(v[1,1],v[0,1]);th=(th+np.pi/2)%np.pi-np.pi/2;f.append((2*np.sqrt(e[1]),2*np.sqrt(e[0]),th,ce[j][0],ce[j][1],j))
    if len(f)<6:return [],None
    f=np.array([z[:3] for z in f]);F=tuple(np.median(gruppen(f)[0],0));import vorschlagsbalken;return [k for k in suche(m,F) if not vorschlagsbalken.balkchen(m,*k,*F,q)],F
def streuung(x):
    m=np.median(x);return m,max(1.4826*np.median(np.abs(x-m)),.025*m)
def gruppen(f):
    """Messwerte (Laenge, Hoehe, Winkel) nach Groesse ordnen: Median und Streuung; was mehr als 3,5 Streuungen
    abseits liegt, gehoert nicht dazu und bildet, falls mehrfach vorhanden und in sich einheitlich, eine eigene Gruppe"""
    rest=f;aus=[]
    while len(rest)>=4 and len(aus)<3:
        g=np.sqrt(rest[:,0]*rest[:,1]);h,k=np.histogram(np.log(g),bins=np.arange(np.log(g.min())-.05,np.log(g.max())+.15,.05));p=np.convolve(h,[1,1,1],'same').argmax()   # haeufigste Groesse als Start
        kern=g[np.abs(np.log(g)-(k[p]+k[p+1])/2)<.09];m,sg=streuung(kern);d=np.abs(g-m)<3.5*sg
        if d.sum()<4:break
        aus.append(rest[d]);rest=rest[~d]
    aus.sort(key=len,reverse=True);return aus or [f]
def vorzeichenkopf(k,linien,q):
    """Koepfe, die in Wahrheit der Bauch des ersten b der Vorzeichnung sind: als Erstes nach dem Schluessel auf der Stufe des b (mittlere Linie im Violin-,
    vorletzte im Bassschluessel), und das in mindestens der Haelfte der Notenzeilen. Einzeln waere es eine Note"""
    T=[]
    for x0,x1,v,_ in linien:
        h=(v[-1]-v[0])/8;Z=sorted((c for c in k if x0+2.2*q<c[0]<x0+6*q and v[0]-1.2*q<c[1]<v[-1]+1.2*q),key=lambda c:c[0])
        if Z and min(abs((Z[0][1]-v[0])/h-s) for s in(4,6))<.6:T.append(Z[0])
    return T if len(T)>=max(3,.5*len(linien)) else []
def koernige(k,F,vorlage,q):
    """Koepfe, die im Scan nur aus Koernern bestehen: weichgezeichnet suchen; der Kern muss so dunkel sein wie der Rand"""
    V=np.clip(vorlage,0,1).astype(np.float32);A,C,T=F;S=cv2.GaussianBlur(V,(0,0),.2*C);aus=[]
    for cx,cy in suche((S>.45).astype(np.uint8),F):
        if min(((cx-x)/A)**2+((cy-y)/C)**2 for x,y in k)<1.6 or not gesprenkelt(V,cx,cy,F):continue
        x,y,g=int(cx),int(cy),int(A);f=V[max(0,y-int(.6*C)):y+int(.6*C)+1,max(0,x-int(.6*A)):x+int(.6*A)+1]
        if f.size and f.mean()>.62 and frei_herum((S>.45).astype(np.uint8),cx,cy,A,C):aus.append((cx,cy))
    return aus
def suche(m,F,ringmax=.62):
    A,C,T=F;g=int(A)+3;yy,xx=np.mgrid[-g:g+1,-g:g+1];u=xx*np.cos(T)+yy*np.sin(T);v=-xx*np.sin(T)+yy*np.cos(T);rad=np.sqrt((u/A)**2+(v/C)**2).astype(np.float32)
    kern=(rad<=.97).astype(np.float32);kern/=kern.sum();ring=((rad>1.12)&(rad<1.32)).astype(np.float32);ring/=ring.sum()
    mf=m.astype(np.float32);dek=cv2.filter2D(mf,-1,kern,borderType=cv2.BORDER_CONSTANT);um=cv2.filter2D(mf,-1,ring,borderType=cv2.BORDER_CONSTANT)
    w=dek-.35*um;w[(dek<.93)|(um>ringmax)]=0;gip=(w>0)&(w>=cv2.dilate(w,np.ones((int(C*1.3)|1,int(A*1.3)|1))));aus=[]
    n,l,st,ce=cv2.connectedComponentsWithStats(gip.astype(np.uint8))
    for j in range(1,n):
        cx,cy=ce[j]
        if all(((cx-k[0])/A)**2+((cy-k[1])/C)**2>1.6 for k in aus):aus.append((cx,cy))
    return aus
def am_hals(cx,cy,A,q,se):
    return any(min(y0,y1)-.6*q<cy<max(y0,y1)+.6*q and .45*A<abs(cx-(x0+x1)/2)<1.35*A for x0,y0,x1,y1,t in se)
def frei_herum(m,cx,cy,a,c):
    """kein Balkenstueck: links und rechts zusammen hoechstens der Hals"""
    H,W=m.shape;t=np.linspace(0,2*np.pi,40);x=np.clip(np.round(cx+1.35*a*np.cos(t)).astype(int),0,W-1);y=np.clip(np.round(cy+1.35*c*np.sin(t)).astype(int),0,H-1);return m[y,x].mean()<.3
def stichnoten(b,q,F,gross,se):
    """kleinere Groessenklasse: nur wenn mehrere gleich grosse kleine Koepfe an Haelsen haengen"""
    m=(b>.5).astype(np.uint8);A,C,T=F
    for cx,cy in gross:cv2.fillPoly(m,[ell(cx,cy,A,C,T,1.12).astype(np.int32)],0)
    o=cv2.morphologyEx(m,cv2.MORPH_OPEN,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(int(1.0*A)|1,int(1.0*C)|1)));n,l,st,ce=cv2.connectedComponentsWithStats(o);f=[]
    for j in range(1,n):
        x,y,w,h,a=st[j]
        if not(1.1*A<w<1.75*A and 1.0*C<h<1.75*C):continue
        mo=cv2.moments((l[y:y+h,x:x+w]==j).astype(np.uint8),True);M=np.array([[mo['mu20'],mo['mu11']],[mo['mu11'],mo['mu02']]])/a;e,v=np.linalg.eigh(M)
        if a/(4*np.pi*np.sqrt(max(e[0]*e[1],1e-6)))>.93 and frei_herum(m,*ce[j],w/2,h/2) and am_hals(*ce[j],w/2,q,se):th=np.arctan2(v[1,1],v[0,1]);f.append((2*np.sqrt(e[1]),2*np.sqrt(e[0]),(th+np.pi/2)%np.pi-np.pi/2))
    if len(f)<4:return [],None
    f=np.array(f);gr=gruppen(f)[0];G=tuple(np.median(gr,0))
    if len(gr)<4 or len(gr)<.6*len(f) or not .5*A<G[0]<.86*A or abs(G[2]-T)>.35:return [],None
    return [k for k in suche(m,G,.4) if am_hals(*k,G[0],q,se)],G
def kopf_zeichnen(b,k,F,q):
    A,C,T=F;H,W=b.shape;g=int(A*1.4)+3
    for cx,cy in k:
        x0,y0=int(cx)-g,int(cy)-g
        if x0<0 or y0<0 or x0+2*g+1>W or y0+2*g+1>H:continue
        r=b[y0:y0+2*g+1,x0:x0+2*g+1];yy,xx=np.mgrid[y0:y0+2*g+1,x0:x0+2*g+1];u=(xx-cx)*np.cos(T)+(yy-cy)*np.sin(T);v=-(xx-cx)*np.sin(T)+(yy-cy)*np.cos(T);d=np.sqrt((u/A)**2+(v/C)**2)
        aussen=((r>.12)&(d>.99)).astype(np.uint8);n,l=cv2.connectedComponents(aussen);weit=np.unique(l[(d>1.28)&(aussen>0)]);r[(aussen>0)&~np.isin(l,weit)]=0
        flaeche(b,ell(cx,cy,A,C,T))
def senkrecht(b,q,koepfe=(),A=0):
    """Haelse, Taktstriche -> [(x_oben,y0,x_unten,y1,staerke)]"""
    H,W=b.shape;m=b>.22;r,s,e=laeufe(m,1);ok=(e-s)<=max(3,.30*q);aus=geraden(b,q,r[ok],((s+e-1)/2)[ok],(e-s)[ok])
    V=cv2.blur(b,(1,int(1.1*q)|1));k=int(.32*q);L=np.zeros_like(V);L[:,k:]=V[:,:-k];Q=np.zeros_like(V);Q[:,:-k]=V[:,k:]
    m=(V-np.maximum(L,Q)>.08)&(b>.08);r,s,e=laeufe(m,1);ok=(e-s)<=max(3,.36*q);md=np.median([a[4] for a in aus]) if aus else .12*q
    for x0,y0,x1,y1,t in geraden(b,q,r[ok],((s+e-1)/2)[ok],(e-s)[ok]):
        if any(abs((a[0]+a[2])/2-(x0+x1)/2)<.3*q and min(a[3],y1)-max(a[1],y0)>.5*(y1-y0) for a in aus):continue
        ys=np.arange(int(y0),int(y1)+1);xs=np.round(np.interp(ys,[y0,y1],[x0,x1])).astype(int);g=(xs>k+1)&(xs<W-k-2);ys,xs=ys[g],xs[g]
        if len(ys)<1.9*q:continue
        mit=np.maximum(np.maximum(b[ys,xs-1],b[ys,xs]),b[ys,xs+1])>.08;frei=(b[ys,xs-k]<.2)&(b[ys,xs+k]<.2);lang=y1-y0>3.7*q
        haengt=any(.45*A<abs(cx-np.interp(cy,[y0,y1],[x0,x1]))<1.35*A and y0-.9*q<cy<y1+.9*q and min(abs(cy-y0),abs(cy-y1))<1.3*q for cx,cy in koepfe)
        if mit.mean()>.94 and frei.mean()>(.72 if lang else .55) and (haengt or lang):aus.append((x0,y0,x1,y1,md))
    if aus:
        t=np.array([a[4] for a in aus]);md=np.median(t);aus=[(*a[:4],md if abs(a[4]-md)<.45*md+1 else a[4]) for a in aus]     # einheitliche Halsstaerke
    return aus
def geraden(b,q,r,mitte,breite):
    H,W=b.shape;T=np.zeros((H,W),np.uint8);T[r,np.round(mitte).astype(int)]=1
    d=cv2.dilate(T,np.ones((1,3),np.uint8));z=cv2.morphologyEx(cv2.morphologyEx(d,cv2.MORPH_CLOSE,np.ones((int(.7*q)|1,1),np.uint8)),cv2.MORPH_OPEN,np.ones((int(1.5*q)|1,1),np.uint8))
    z=cv2.dilate(z,np.ones((1,3),np.uint8));n,l,st,_=cv2.connectedComponentsWithStats(z);R,X,B=r,mitte,breite;lab=l[R,np.round(X).astype(int)];o=np.argsort(lab,kind='stable');lab,R,X,B=lab[o],R[o],X[o],B[o];gr=np.searchsorted(lab,np.arange(n+1));aus=[]
    for j in range(1,n):
        a,c=gr[j],gr[j+1];y,x,w=R[a:c],X[a:c],B[a:c]
        if st[j][3]<2*q or c-a<1.1*q:continue
        p=np.polyfit(y,x,1)
        for _ in range(3):
            g=np.abs(x-np.polyval(p,y))<max(.8,.06*q)
            if g.sum()<8:break
            p=np.polyfit(y[g],x[g],1)
        else:
            y0,y1=y[g].min(),y[g].max()
            if abs(p[0])<.035 and g.mean()>.8 and y1-y0>1.9*q and len(np.unique(y[g]))>.55*(y1-y0):aus.append((np.polyval(p,y0),y0,np.polyval(p,y1),y1,float(np.median(w[g]))))
    return aus
def stuecke(s,schutz):
    """Hals ohne die Abschnitte an hohlen Koepfen; deren Umriss bleibt, wie er ist"""
    x0,y0,x1,y1,t=s;ys=np.arange(int(y0),int(y1)+1);xs=np.clip(np.round(np.interp(ys,[y0,y1],[x0,x1])).astype(int),0,schutz.shape[1]-1);ys=np.clip(ys,0,schutz.shape[0]-1);f=np.r_[0,(~schutz[ys,xs]).astype(np.int8),0];d=np.diff(f);aus=[]
    for a,z in zip(np.flatnonzero(d==1),np.flatnonzero(d==-1)-1):
        if z-a>=2:aus.append((float(np.interp(ys[a],[y0,y1],[x0,x1])),int(ys[a]),float(np.interp(ys[z],[y0,y1],[x0,x1])),int(ys[z]),t))
    return aus
def bis_kopf(s,k,A,q):
    x0,y0,x1,y1,t=s;m=(x1-x0)/max(1,y1-y0)
    if any(.45*A<abs(cx-(x0+m*(cy-y0)))<1.2*A and y0-.5*q<cy<y1+.5*q for cx,cy in k):return s      # haengt schon an einem Kopf
    for cx,cy in k:
        if .45*A<abs(cx-(x0+m*(cy-y0)))<1.2*A:
            if 0<y0-cy<1.3*q:x0+=m*(cy-y0);y0=int(cy)
            elif 0<cy-y1<1.3*q:x1+=m*(cy-y1);y1=int(cy)
    return x0,y0,x1,y1,t
def wellig(s,g,q):
    """Arpeggio: die Tinte pendelt gleichmaessig um die Senkrechte. Ein Hals oder Taktstrich bleibt gerade, auch wenn sein Rand ausgefranst ist"""
    x=int(round((s[0]+s[2])/2));y0,y1=max(0,int(s[1])),min(g.shape[0],int(s[3])+1);r=int(.42*q)
    if y1-y0<1.5*q or x-r<0 or x+r+1>g.shape[1]:return False
    f=np.minimum(g[y0:y1,x-r:x+r+1],1);w=(f>.4).sum(1);ok=(w>0)&(w<.42*q)
    if ok.mean()<.6:return False
    yy=np.flatnonzero(ok);m=(f[ok]*np.arange(-r,r+1)).sum(1)/np.maximum(f[ok].sum(1),1e-3);m=np.interp(np.arange(y1-y0),yy,m)
    k=max(3,int(.1*q)|1);m=np.convolve(np.pad(m,k//2,'edge'),np.ones(k)/k,'valid');m=m-np.polyval(np.polyfit(np.arange(len(m)),m,1),np.arange(len(m)));h=.035*q
    z=0;n=0
    for v in m:                                                      # Seitenwechsel mit Mindestausschlag zaehlen
        t=1 if v>h else -1 if v<-h else 0
        if t and t!=z:n+=1;z=t
    return n>=2.2*(y1-y0)/q and n>=5
def strich(b,s,q):
    x0,y0,x1,y1,t=s;W=b.shape[1]
    for y in range(int(y0),int(y1)+1):
        c=x0+(x1-x0)*(y-y0)/max(1,y1-y0);a=max(0,int(c-.4*q));z=b[y,a:int(c+.4*q)+2];i=np.flatnonzero(z>.1)
        if len(i):
            p=int(round(c))-a;n=i[np.abs(i-p).argmin()]
            if abs(n-p)<=.15*q+1:
                l=r=n
                while l>0 and z[l-1]>.1:l-=1
                while r<len(z)-1 and z[r+1]>.1:r+=1
                if r-l+1<=1.7*t+2 and l>0 and r<len(z)-1:z[l:r+1]=0
    t=min(t,max(.2*q,2.5))                                           # Unschaerfe macht Striche breiter, als sie gedruckt waren
    flaeche(b,np.array([[x0-t/2,y0-.5],[x0+t/2,y0-.5],[x1+t/2,y1+.5],[x1-t/2,y1+.5]]))
def loecher(b,q):
    """Umgebung kleiner Innenflaechen (hohle Koepfe, Vorzeichen, Buchstaben): dort wird nichts umgezeichnet"""
    a=np.zeros(b.shape,np.uint8)
    for th in(.3,.45,.6):
        n,l,st,_=cv2.connectedComponentsWithStats((b<th).astype(np.uint8),connectivity=4);gut=(st[:,4]<.8*q*q)&(st[:,4]>.012*q*q)&(st[:,2]<1.25*q)&(st[:,3]<1.1*q);gut[0]=False;a|=gut[l].astype(np.uint8)
    return cv2.dilate(a,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(int(.6*q)|1,)*2))>0
def zeichen(b,q,hmax=3):
    """einzeln stehende kompakte Zeichen: Buchstaben, Ziffern, Punkte"""
    n,l,st,_=cv2.connectedComponentsWithStats((b>.25).astype(np.uint8));w,h=st[:,2],st[:,3];gut=(h>.4*q)&(w<3*q)&(h>.33*w)&(h<hmax*q)&(w>.22*q)|(hmax>2.5)&(h>.25*q)&(h<=.4*q)&(w<1.45*h)&(h<1.45*w)&(st[:,4]>.65*w*h);gut[0]=False
    return cv2.dilate(gut[l].astype(np.uint8),np.ones((3,3),np.uint8))>0
def dicht(b,q):
    """Balken und Koepfe: flaechige Tinte"""
    o=cv2.morphologyEx((b>.4).astype(np.uint8),cv2.MORPH_OPEN,np.ones((int(.36*q)|1,int(.5*q)|1),np.uint8));n,l,st,_=cv2.connectedComponentsWithStats(o);g=st[:,2]>1.05*q;g[0]=False
    return cv2.dilate(g[l].astype(np.uint8),np.ones((5,3),np.uint8))>0
def beidseits(b,c,q,A):
    """Tinte links UND rechts neben dem Kopf, in q. Echte Koepfe messen hoechstens .36 (dort laeuft nur die Notenlinie), Verdickungen in Balken ueber .5"""
    r=[]
    for ri in(-1,1):
        m=9.
        for f in np.arange(1.,1.92,.06):
            x=int(round(c[0]+ri*f*A))
            if not 0<=x<b.shape[1]:return 0.
            best=k=0
            for t in b[max(0,int(c[1]-.95*q)):int(c[1]+.95*q)+1,x]>.4:k=k+1 if t else 0;best=max(best,k)
            m=min(m,best/q)
        r.append(m)
    return min(r)
def im_balken(b,c,q,ab=0.):
    """Kleiner Kopf waere in Wahrheit das Ende eines Balkens: von seiner Mitte aus laeuft die Tinte als gleich dickes Band weiter"""
    x,y=float(c[0]),float(c[1]);H,W=b.shape
    for ri in(-1,1):
        yy,ok,d=y,0,[]
        for i in range(0,int(1.5*q),2):
            X=int(x+ri*i)
            if not 0<=X<W:break
            a=int(max(0,yy-.6*q));v=b[a:int(yy+.6*q)+1,X]>.4;m=int(round(yy))-a
            if m>=len(v) or not v[max(0,m-2):m+3].any():break
            m=max(0,m-2)+int(np.flatnonzero(v[max(0,m-2):m+3])[0]);o=u=m
            while o>0 and v[o-1]:o-=1
            while u<len(v)-1 and v[u+1]:u+=1
            d.append(u-o+1);yy=a+(o+u)/2 if u-o<.75*q else yy;ok+=2
        if ok>=1.45*q and .2*q<np.median(d)<.75*q and np.quantile(d,.15)>max(.6*np.median(d),ab*q):return True
    return False
def balkenende(b,c,q,A):
    """Vermeintlicher Kopf ist das Ende eines Balkens (auch zweier zusammengelaufener): neben ihm geht dicke Tinte weiter als der naechste Kopf breit waere"""
    H,W=b.shape
    for ri in(-1,1):
        for nei in(0,-.25,.25,-.5,.5):
            gut=n=0;voll=True
            for f in np.arange(1.15*A,1.15*A+1.6*q,.08*q):
                x=int(round(c[0]+ri*f));n+=1
                if not 0<=x<W:continue
                m=c[1]+nei*f;v=b[max(0,int(m-.6*q)):int(m+.6*q)+1,x]>.4;k=best=0
                for t in v:k=k+1 if t else 0;best=max(best,k)
                gut+=best>=.36*q
                if voll and best<.36*q:
                    voll=False
                    if n>1.2/.08 and any((lambda s:np.diff(np.flatnonzero(np.diff(np.r_[0,s,0]))[:2] if s.any() else [0,0])[0])((b[max(0,int(m-.3*q)):int(m+1.5*q)+1,max(0,x-ri*i)]>.4).astype(int))>1.6*q or (b[max(0,int(m-1.5*q)):int(m+.3*q)+1,max(0,x-ri*i)]>.4).all() for i in range(int(.4*q))):return True      # kurzer Balken: das Band endet am naechsten Hals
            if gut>=.96*n:return True
    return False
def taktnummer(b,F,o,u,q,linien):
    """Ziffern einer Taktnummer dicht am Schluessel: eigene kleine Zeichen ueber der obersten Notenlinie, die den Schluessel nirgends treffen"""
    H,W=b.shape;x0,y0,x1,y1=max(0,int(o[0]-1.5*q)),max(0,int(o[1]-1.5*q)),min(W,int(u[0]+1.5*q)+1),min(H,int(u[1])+1);aus=np.zeros(b.shape,bool);mx=(o[0]+u[0])/2
    oben=[v[0] for a,z,v,_ in linien if a-2*q<mx<z and v[0]-2.5*q<(o[1]+u[1])/2<v[-1]+2.5*q]
    if not oben:return aus
    s=np.zeros((y1-y0,x1-x0),np.uint8);cv2.fillPoly(s,[np.round(f-[x0,y0]).astype(np.int32) for f in F],1);n,l,st,_=cv2.connectedComponentsWithStats((b[y0:y1,x0:x1]>.3).astype(np.uint8),connectivity=8)
    for j in range(1,n):
        a,c,d,e_,_=st[j]
        if .45*q<e_<1.5*q and .1*q<d<1.1*q and c+y0+e_<oben[0]+.05*q and not s[l==j].any():aus[y0:y1,x0:x1]|=l==j
    return aus
def schluesselrest(b,m,o,u,q):
    """Was vom gedruckten Schluessel neben der Notenschrift uebrig bleibt (andere Schrift, schraeger Druck): ganze Reste innerhalb seines Kastens"""
    H,W=b.shape;x0,y0,x1,y1=max(0,int(o[0]-.3*q)),max(0,int(o[1]-.3*q)),min(W,int(u[0]+.3*q)+1),min(H,int(u[1]+.3*q)+1);r=((b[y0:y1,x0:x1]>.12)&~m[y0:y1,x0:x1]).astype(np.uint8);aus=np.zeros_like(m)
    n,l,st,_=cv2.connectedComponentsWithStats(r);h,w=r.shape
    for j in range(1,n):
        a,c,d,e,_=st[j]
        if a>0 and c>0 and a+d<w and c+e<h:aus[y0:y1,x0:x1]|=l==j
    return aus
def pause(b,c,q,linien):
    """Ganze oder halbe Pause: flaches Rechteck, das mit einer langen Seite an einer Notenlinie liegt"""
    ys=[v for x0,x1,vs,_ in linien if x0-q<c[0]<x1+q for v in vs];g=int(1.3*q);x,y=int(c[0]),int(c[1])
    if not ys or min(x,y)<g:return False
    f=cv2.morphologyEx((b[y-g:y+g+1,x-g:x+g+1]>.45).astype(np.uint8),cv2.MORPH_OPEN,np.ones((max(3,int(.3*q)),max(3,int(.5*q))),np.uint8));n,l,st,_=cv2.connectedComponentsWithStats(f);j=l[g,g]
    if not j:return False
    x0,y0,w,h,a=st[j];o,u=y0+y-g,y0+h+y-g
    return .85*q<w<1.7*q and .28*q<h<.75*q and w>1.6*h and a>.87*w*h and any(min(abs(v-o),abs(v-u))<.22*q for v in ys)
def balkenspalt(b,c,q,linien):
    """Spalt zwischen zwei Balken ist kein hohler Kopf. Notenlinien ueber und unter einem echten Kopf (bis .35 q dick) zaehlen erst ab .38 q als Balken, freie Baender (Hilfslinien .2 q) ab .28 q"""
    ys=[v for x0,x1,vs,_ in linien if x0-q<c[0]<x1+q for v in vs];g=[.38 if any(.2*q<u*(v-c[1])<.8*q for v in ys) else .28 for u in(-1,1)]
    return any(im_balken(b,(c[0],c[1]-d*q),q,g[0]) and im_balken(b,(c[0],c[1]+d*q),q,g[1]) for d in(.3,.4,.5))
def _lauf(s,i,d):
    n=0
    while 0<=i<len(s) and s[i]:n+=1;i+=d
    return n
def zwischenraum(b,c,q,linien=()):
    """Weisser Raum zwischen zwei Balken oder zwei vollen Koepfen: oben und unten dicke Tinte (ein hohler Kopf hat duenne Raender), dabei seitlich offen oder zwischen zwei Haelsen"""
    H,W=b.shape;x,y=int(round(c[0])),int(round(c[1]));r=int(1.25*q);w=int(2*q)
    if x-r<0 or y-w<0 or x+r>=W or y+w>=H:return False
    t=b[y-w:y+w+1,x-r:x+r+1]>.5;o,u=[],[];k=int(.25*q)
    for X in range(r-k,r+k+1):
        s=t[:,X];z=[w+d for d in range(-k,k+1) if not s[w+d]]
        if not z:continue
        a=e=min(z,key=lambda v:abs(v-w))
        while a>0 and not s[a]:a-=1
        while e<len(s)-1 and not s[e]:e+=1
        o.append(_lauf(s,a,-1));u.append(_lauf(s,e,1))
    ys=[v-c[1] for x0,x1,vs,_ in linien if x0-q<c[0]<x1+q for v in vs];g=[.4*q+DICKE[0] if any(.4*q<m*d<q for d in ys) else .45*q for m in(-1,1)]      # eine Notenlinie direkt am Rand macht auch einen echten Kopfrand dicker
    if not o or np.median(o)<g[0] or np.median(u)<g[1]:return False
    n,l=cv2.connectedComponents((~t[w-r:w+r+1]).astype(np.uint8),connectivity=4);z=l[r-int(.2*q):r+int(.2*q)+1,r-k:r+k+1];z=z[z>0]
    if not len(z):return False
    g=l==np.bincount(z).argmax()
    if g[:,0].any() or g[:,-1].any():return True
    def senkrecht(a,e):
        s_=b[max(0,y-4*w):y+4*w+1,max(0,a):e]>.5;m=y-max(0,y-4*w);s_=s_[:,:-2]|s_[:,1:-1]|s_[:,2:];return max((_lauf(s_[:,i],m,-1)+_lauf(s_[:,i],m+1,1) for i in range(s_.shape[1])),default=0)
    return senkrecht(x-r,x-int(.45*q))>2.5*q and senkrecht(x+int(.45*q),x+r)>2.5*q
def echo(s,g,q):
    """Schatten der JPEG-Kompression: blasser Strich dicht neben einem viel dunkleren, der ihn auf ganzer Laenge begleitet"""
    if g is None:return False
    x=int(round((s[0]+s[2])/2));ya,yz=max(0,int(s[1])),int(s[3])+1;w=int(.9*q);i=int(.3*q)
    if x-w<0 or x+w>=g.shape[1] or yz-ya<3:return False
    sp=np.median(g[ya:yz,x-w:x+w+1],0);return bool(sp[w-2:w+3].max()<.35*max(sp[:w-i].max(),sp[w+i+1:].max()))
BALKEN=[]
VERBOTEN=[]                                                     # (x,y,Art): Koepfe, die die Gegenprobe am Druck widerlegt hat; dort bleibt das Druckbild
def am_balken(s,q):
    """Hals endet genau an der Aussenkante des Balkens"""
    x0,y0,x1,y1,t=s;m=(x0+x1)/2;o,u=[],[]
    for l,r,oo,uu in BALKEN:
        if l-1<=m<=r+1:
            if abs(oo(m)-y0)<.55*q:o.append(oo(m))
            if abs(uu(m)-y1)<.55*q:u.append(uu(m))
    return x0,(min(o)+t*.3 if o else y0),x1,(max(u)-t*.3 if u else y1),t
def _grobe_balken(b,q,K,aus,se):
    """Ausgefranste Balken weicher Scans: zwischen zwei Halsenden den Streifen suchen, der die Tinte am besten trifft"""
    if len(aus)<4:return []
    H,W=b.shape;dm=float(np.median([a[5]-a[4] for a in aus]))+1;neu=[];B=np.minimum(b,1);C=np.vstack([np.zeros((1,W),np.float32),np.cumsum(B,0,dtype=np.float32)])
    def frei(x,w,y):return not any(a[0]<x+.7*w and a[0]+a[2]>x+.3*w and abs(a[1]+(a[4]+a[5])/2+a[3]*(x+w/2-a[0])-y)<1.*q for a in aus+neu)
    for x,y,w,h in K:
        if w<1.1*q or h>.6*w+1.6*q or y<2*q or y+h>H-2*q:continue
        S=[s for s in se if x-.45*q<(s[0]+s[2])/2<x+w+.45*q and (y-.6*q<s[1]<y+h+.6*q or y-.6*q<s[3]<y+h+.6*q)];l=[s for s in S if abs((s[0]+s[2])/2-x)<.45*q];r=[s for s in S if abs((s[0]+s[2])/2-x-w)<.45*q]
        if not l or not r or not frei(x,w,y+h/2):continue
        ab=sum(s[3]>y+h+q for s in l+r)-sum(s[1]<y-q for s in l+r)
        if not ab:continue
        X=np.arange(x+2,x+w-2);t=(X-x)/w;best=None;d=dm;R=np.arange(y-.4*q,y+h-d+.4*q,1.5)
        for yl in R:
            for yr in R:
                if abs(yr-yl)>.5*w:continue
                o=yl+(yr-yl)*t;a=np.clip(np.round(o).astype(int),0,H-1);z=np.clip(np.round(o+d).astype(int),1,H);k=int(.16*q)+1;inn=(C[z,X]-C[a,X])/(z-a);au=(C[a-1,X]-C[np.maximum(a-1-k,0),X])/k;un=(C[np.minimum(z+1+k,H),X]-C[np.minimum(z+1,H-1),X])/k
                g=inn.mean()-.45*(au.mean() if ab>0 else un.mean())-.2*(un.mean() if ab>0 else au.mean())
                if best is None or g>best[0]:best=(g,yl,yr,inn,(au if ab>0 else un).mean())
        if best is None:continue
        g,yl,yr,inn,au=best
        if inn.mean()>.9 and (inn>.6).mean()>.96 and au<.3:s_=(yr-yl)/w;neu.append((x,int(round(yl)),w,s_,yl-round(yl),yl-round(yl)+d-1))
    return neu
def balken(b,q,kopf,se=(),koepfe=(),linien=(),vorlage=None):
    """Balken als gerade Flaechen: Ober- und Unterkante je als Gerade messen"""
    m=((b>.5)&~kopf).astype(np.uint8);o=cv2.morphologyEx(m,cv2.MORPH_OPEN,np.ones((int(.28*q)|1,int(.9*q)|1),np.uint8));n,l,st,_=cv2.connectedComponentsWithStats(o);aus=[]
    def messen(n,l,st):
        neu=[]
        for j in range(1,n):
            x,y,w,h,a=st[j]
            if w<1.1*q or a<.3*q*w or h>.6*w+.7*q:continue
            k=l[y:y+h,x:x+w]==j;X=np.arange(w);o1=k.argmax(0);u1=h-1-k[::-1].argmax(0);g=k.any(0)&(k.sum(0)>=u1-o1)
            if g.sum()<.8*w:continue
            P=[]
            for v in(o1,u1):
                gg=g.copy()
                for _ in range(3):
                    p=np.polyfit(X[gg],v[gg],1);r=np.abs(v-np.polyval(p,X));gg=g&(r<max(1.5,2.5*np.median(r[g])))
                    if gg.sum()<.6*w:break
                else:P.append((p,np.percentile(r[g],85)))
            if len(P)<2 or max(P[0][1],P[1][1])>.09*q+.5 or abs(P[0][0][0]-P[1][0][0])>max(.035,.22*q/w) or abs(P[0][0][0])>.6:continue
            st_=(P[0][0][0]+P[1][0][0])/2;ob=P[0][0][1]+(P[0][0][0]-st_)*w/2;un=P[1][0][1]+(P[1][0][0]-st_)*w/2;dk=un-ob+1
            # ein Balken haengt an mindestens einem Hals, der an seinem Rand beginnt oder endet; sonst ist es ein Bogen oder eine Pause
            mi=(o1+u1)/2.;stich=np.abs(np.polyfit((X[g]-w/2)/(w/2),mi[g],2)[0])          # Bogen ist gekruemmt, Balken nicht
            if stich>.1*q:continue
            an=[s for s in se if x-.4*q<(s[0]+s[2])/2<x+w+.4*q and s[1]-.5*q<y+un+st_*((s[0]+s[2])/2-x) and s[3]+.5*q>y+ob+st_*((s[0]+s[2])/2-x) and min(abs((s[0]+s[2])/2-x),abs((s[0]+s[2])/2-x-w))<.45*q]
            mi_=lambda X:y+(ob+un)/2+st_*(X-x)
            innen=[s for s in se if x-.4*q<(s[0]+s[2])/2<x+w+.4*q and min(abs(s[1]-mi_((s[0]+s[2])/2)),abs(s[3]-mi_((s[0]+s[2])/2)))<.6*q]      # Haelse, die genau hier enden
            beide=all(any(abs((s[0]+s[2])/2-X)<.45*q for s in an) for X in(x,x+w))
            if stich>.07*q and not(beide and dk>.42*q):continue
            if not an and dk>.42*q and len(innen)>1:an=innen
            if .3*q<dk<.85*q and an:neu.append((x,y,w,st_,ob,un,beide,(b[y:y+h,x:x+w]>.5)[k].mean()))
        return neu
    aus=[a[:6] for a in messen(n,l,st)]
    for sg in(-.42,-.24,.24,.42):      # steile kurze Balken: der waagerechte Kern laesst von ihnen nur ein Stueck uebrig
        kb=int(.9*q)|1;kh=int(.28*q)|1;hh=kh+2*int(np.ceil(abs(sg)*(kb//2)));kn=np.zeros((hh,kb),np.uint8)
        for c in range(kb):
            y_=hh//2+int(round(sg*(c-kb//2)));kn[max(0,y_-kh//2):y_+kh//2+1,c]=1
        n1,l1,st1,_=cv2.connectedComponentsWithStats(cv2.morphologyEx(m,cv2.MORPH_OPEN,kn))
        for x,y,w,s_,ob,un,beide,_ in messen(n1,l1,st1):
            if not beide or abs(s_)<.12 or w>9*q:continue
            alt=[a for a in aus if min(a[0]+a[2],x+w)-max(a[0],x)>.4*min(w,a[2]) and abs(a[1]+(a[4]+a[5])/2+a[3]*((max(a[0],x)+min(a[0]+a[2],x+w))/2-a[0])-(y+(ob+un)/2+s_*((max(a[0],x)+min(a[0]+a[2],x+w))/2-x)))<.45*q]
            if any(a[2]>w-.25*q for a in alt):continue
            aus=[a for a in aus if not any(a is z for z in alt)]+[(x,y,w,s_,ob,un)]
    aus+=_grobe_balken(b,q,[tuple(int(v) for v in st[j][:4]) for j in range(1,n)],aus,se)
    def akkord(x,y,w,s,ob,un):
        """Kopf mitten in einem Akkord, den die Kopfsuche nicht fand: dicht darueber und darunter je ein Kopf, oder auf einer Hilfslinie"""
        st=[cy-(y+(ob+un)/2+s*w/2) for cx,cy in koepfe if abs(cx-x-w/2)<.6*q]
        return w<1.8*q and (any(-1.5*q<d<0 for d in st) and any(0<d<1.5*q for d in st) or any(p[0][0]<x+.35*w and p[1][0]>x+.65*w and y+ob-.35*q<(p[0][1]+p[2][1])/2<y+un+.35*q for p in HILF))
    if DBG:print('kurz',[(a[0],a[1],a[2],akkord(*a)) for a in aus if a[2]<1.8*q])
    def kopfende(x,y,w,s,ob,un):
        """Streifen dort, wo Koepfe sitzen: Kopf samt Notenlinie und Vorzeichen (langer Streifen) oder ein uebersehener Kopf neben seinem Akkordnachbarn (kurzer)"""
        mi=lambda X:y+(ob+un)/2+s*(X-x)
        if w<1.8*q:
            if not any(abs(cx-x-w/2)<.6*q and .7*q<abs(cy-mi(cx))<1.25*q for cx,cy in koepfe):return False
            return not any(a[2]>1.8*q and a[0]-.4*q<x+w/2<a[0]+a[2]+.4*q and .4*q<abs(a[1]+(a[4]+a[5])/2+a[3]*(x+w/2-a[0])-mi(x+w/2))<1.4*q for a in aus)
        for X in(x,x+w):
            for t in se:
                m=(t[0]+t[2])/2
                if abs(m-X)<.45*q and any(abs(cx-m)<1.4*q and abs(cy-mi(m))<.65*q for cx,cy in koepfe) and max(mi(m)-t[1],t[3]-mi(m))>2*q and min(abs(t[1]-mi(m)),abs(t[3]-mi(m)))<.8*q:return True
        return False
    aus=[a for a in aus if not akkord(*a) and not kopfende(*a)]
    if vorlage is not None:                                          # Rest einer dick gescannten Notenlinie ist kein Balken
        import linienbalken;aus=[a for a in aus if not linienbalken.wie_linie(vorlage,q,linien,DICKE[0],a[0],a[0]+a[2],a[1]+(a[4]+a[5])/2,a[3],a[5]-a[4]+1)]
    if len(aus)>3:                                                   # deutlich duenner als die Balken der Seite und genau auf einer Notenlinie: dick gedruckte Linie, kein Balken
        D_=float(np.median([a[5]-a[4]+1 for a in aus]))
        def auf_l(a):
            x,y,w,s_,ob,un=a;return any(g[0]-q<x and x+w<g[1]+q and any(all(abs(y+(ob+un)/2+s_*t*w-v)<.42*q for t in(0,.5,1)) for v in g[2]) for g in linien)
        aus=[a for a in aus if not(a[5]-a[4]+1<.75*D_ and auf_l(a))]
    for x,y,w,s,ob,un in aus:
        for i in range(-1,w+1):
            X=x+i
            if not 0<=X<b.shape[1]:continue
            t,u=y+ob+s*i,y+un+s*i;r=int(.28*q)
            for a,z in((int(t)-r,int(np.floor(t))),(int(np.ceil(u))+1,int(u)+r+1)):
                a=max(a,0);sp=b[a:z,X]
                # nur Fransen: Tinte, die innerhalb des Streifens endet
                if len(sp) and (sp[0] if a<t-1 and z<=np.ceil(t) else sp[-1])<.3:sp[:]=0
        l,r=x-.5,x+w-.5;oo=lambda X,y=y,ob=ob,s=s,x=x:y+ob-.5+s*(X-x);uu=lambda X,y=y,un=un,s=s,x=x:y+un+.5+s*(X-x)
        for a in se:
            m,t=(a[0]+a[2])/2,a[4]
            if a[1]-.4*q<uu(m) and a[3]+.4*q>oo(m):
                if abs(m-l)<.32*q:l=m-t/2
                if abs(m-r)<.32*q:r=m+t/2
        flaeche(b,np.array([[l,oo(l)],[r,oo(r)],[r,uu(r)],[l,uu(l)]]));BALKEN.append((l,r,oo,uu))
    return len(aus)
def auf_linie(b,vorlage,q,linien,se,koepfe,A_,md):
    """Balken genau auf einer Notenlinie nachzeichnen, Fransen daneben entfernen"""
    if vorlage is None or not linien:return 0
    import linienbalken;S=[s for s in se if s[0] not in TAKT and any(.45*A_<abs(cx-(s[0]+s[2])/2)<1.4*A_ and s[1]-.9*q<cy<s[3]+.9*q for cx,cy in koepfe)];L=linienbalken.finde(vorlage,q,linien,S,koepfe,DICKE[0],BALKEN);D_=[(o_(l)+0-u_(l)) for l,r,u_,o_ in BALKEN];D_=float(np.median(D_)) if len(D_)>3 else 0.
    L=[a for a in L if np.polyval(a[3],(a[0]+a[1])/2)-np.polyval(a[2],(a[0]+a[1])/2)+1>.75*D_]       # deutlich duenner als die Balken der Seite: nur eine dick gedruckte Notenlinie
    for l,r,po,pu in L:
        l-=md/2;r+=md/2;oo=lambda X,p=po:np.polyval(p,X)-.5;uu=lambda X,p=pu:np.polyval(p,X)+.5;f=.22*q
        for X in range(max(0,int(l)),min(b.shape[1],int(r)+1)):
            t,u=oo(X),uu(X)
            for a,z in((int(t-f),int(np.floor(t))+1),(int(np.ceil(u)),int(u+f)+1)):
                sp=b[max(a,0):z,X]
                if len(sp) and (sp[0] if z<=u else sp[-1])<.3:sp[:]=0      # nur Fransen, die im Streifen enden
        flaeche(b,np.array([[l,oo(l)],[r,oo(r)],[r,uu(r)],[l,uu(l)]]));BALKEN.append((l,r,oo,uu))
    for i,l,r in linienbalken.verlaengern(vorlage,q,S,BALKEN):
        a,z,oo,uu=BALKEN[i];l,r=(l-md/2 if l<a else l),(r+md/2 if r>z else r);BALKEN[i]=(l,r,oo,uu)
        for X in range(max(0,int(l)),min(b.shape[1],int(r)+1)):
            if a<=X<=z:continue
            for p,w in((int(oo(X)-.22*q),int(np.floor(oo(X)))+1),(int(np.ceil(uu(X))),int(uu(X)+.22*q)+1)):
                sp=b[max(p,0):w,X]
                if len(sp) and (sp[0] if w<=uu(X) else sp[-1])<.3:sp[:]=0
        flaeche(b,np.array([[l,oo(l)],[r,oo(r)],[r,uu(r)],[l,uu(l)]]))
    return len(L)
def VZ_formen(z):
    import vorzeichnung;return vorzeichnung.formen(z)
SCHL=[];PAUSEN=[];TONART=[];DYN=[];FAHNEN=[];DICKE=[2.]
VORZ=[]                                                         # erkannte Kreuze (kreuz) und unklare Vorzeichen (zeichen)
ERG=[]                                                          # aus Balken gefolgerte Haelse und Balkenenden ohne Hals, fuer die Kontrolle
KONTR=[None,None]
def kontrast_(vorlage,q,linien):
    import halsspur;K=halsspur._kontrast(np.clip(vorlage,0,1),q);zeile=np.zeros(K.shape[0],bool)
    for _,_,ys,_ in linien:
        for v in ys:zeile[max(0,int(v-.16*q)):int(v+.16*q)+1]=True
    return [K,zeile]
def endspur(X,o,u,q,ri,roh=None):
    """gedruckter, aber blasser Hals am Balkenende, dessen Kopf nicht erkannt ist (Kleinstich): der Spur folgen -> (x,oben,unten)"""
    K,zeile=KONTR
    if K is None:return None
    H,W=K.shape;best=None
    for r in((ri,) if ri else (1,-1)):
        for x in X+np.arange(-.15,.16,.05)*q:
            if not 2<=x<W-2:continue
            y=np.arange(int(u+1),min(H,int(u+6*q))) if r>0 else np.arange(int(o-1),max(0,int(o-6*q)),-1)
            if len(y)<1.5*q:continue
            w=K[y][:,int(round(x))-1:int(round(x))+2].max(1);g=~zeile[y];f=int(.6*q)
            for ab_ in(0,int(.25*q),int(.5*q),int(.75*q),int(q)):                         # ein zweiter Balken liegt vielleicht noch dazwischen
                n=ab_
                while n+f//2<=len(y):                                # Fenster fuer Fenster, Notenlinien zaehlen nicht
                    t=w[n:n+f][g[n:n+f]]
                    if len(t)>2 and (t.mean()<.07 or (t>.035).mean()<.7):break
                    n+=f//2
                if n-ab_>=.7*q:break
            kopf=False
            if roh is not None and n-ab_>=.7*q:                      # endet die Spur an einem Fleck von Kopfgroesse, darf sie kuerzer sein
                g_=int(.45*q)
                for se_,e_ in[(a,int(y[min(n+int(d*q),len(y)-1)])) for a in(-1,1) for d in(0,.3,.6)]:
                    a_=int(x+min(0,se_)*.95*q+.12*q*se_);f_=roh[max(0,e_-g_):e_+g_,max(0,a_):max(0,int(a_+.75*q))];kopf|=f_.size>0 and float((f_>.4).mean())>.45
            if n-ab_<(.7 if kopf else 1.6)*q:continue
            m=float(w[ab_:n][g[ab_:n]].mean())
            if m>.1 and (best is None or m*n>best[0]):best=(m*n,x,y[min(n,len(y)-1)],r)
    return None if best is None else (best[1],(o+u)/2,best[2]) if best[3]>0 else (best[1],best[2],(o+u)/2)
def bis_oktave(se,k,A,q,linien,roh):
    """Oktavgriff: steht in derselben Spalte ein weiterer gefuellter Kopf ohne eigenen Hals, laeuft der Hals des Nachbarn bis zu ihm durch"""
    se=[tuple(s) for s in se]
    for cx,cy in ohne_hals(se,k,A,q,linien):
        b=None
        for i,s in enumerate(se):
            if s[0] in TAKT:continue
            x=(s[0]+s[2])/2;ri=1 if x>cx else -1                      # Hals rechts vom Kopf fuehrt nach oben, links nach unten
            if not .6*A<abs(x-cx)<1.25*A:continue
            n=[c for c in k if abs(c[0]-cx)<.3*q and s[1]-.9*q<c[1]<s[3]+.9*q];fuss=s[3] if ri>0 else s[1];d=(cy-fuss)*ri
            if not n or not .5*q<d<6.5*q or min(abs(c[1]-fuss) for c in n)>.9*q:continue      # der Hals endet am Nachbarkopf, dahinter fehlt der Rest
            if s[3]-s[1]<1.8*q:continue
            if b is None or d<b[0]:b=(d,i,ri,x)
        if b:
            _,i,ri,x=b;s=se[i];se[i]=(s[0],s[1],s[2],cy,s[4]) if ri>0 else (s[0],cy,s[2],s[3],s[4]);a,z=sorted((s[3] if ri>0 else s[1],cy));roh[max(0,int(a)):int(z)+1,max(0,int(round(x))-1):int(round(x))+2]=1.;ERG.append([x-3,a,6,z-a,'ergaenzt',(z-a)/q])
    return se
def balkenhaelse(se,q,k,A,dick,roh):
    """Im Druck unsichtbare Haelse: an jedem Balkenende sitzt einer, und jeder Kopf unter dem Balken haengt an ihm"""
    se=[tuple(s) for s in se];mx=lambda s:(s[0]+s[2])/2;frei=[s for s in se if s[0] in TAKT]
    def hals(X):return [i for i,s in enumerate(se) if s not in frei and abs(mx(s)-X)<.38*q]
    for l,r,oo,uu in list(BALKEN):
        hier=[s for s in se if s not in frei and l-.4*q<mx(s)<r+.4*q and s[1]<uu(mx(s))+.6*q and s[3]>oo(mx(s))-.6*q]
        ab=sum(s[3]>uu(mx(s))+1.2*q for s in hier);auf=sum(s[1]<oo(mx(s))-1.2*q for s in hier)
        if ab and auf:continue                                        # Richtung nicht eindeutig
        ri=1 if ab else -1;nur=False
        if not ab and not auf:                                        # kein einziger Hals gedruckt: an beiden Balkenenden muss auf derselben Seite ein Kopf haengen
            if r-l<1.6*q:continue
            def kopf_an(X,ri):return any(abs(cx+ri*.93*A-X)<.45*q and 1.2*q<ri*(cy-(uu(X) if ri>0 else oo(X)))<6*q for cx,cy in k)
            w=[z for z in(1,-1) if kopf_an(l,z) and kopf_an(r,z)]
            if len(w)!=1:continue
            ri=w[0];nur=True
        kante=lambda X:uu(X) if ri>0 else oo(X);X_=[]
        for cx,cy in k:
            X=cx+ri*.93*A;d=ri*(cy-kante(X))
            # Sekunde: der Nachbar steht auf der anderen Seite desselben Halses, dieser Kopf bekommt keinen eigenen
            if not any(se[i][3]-se[i][1]>1.5*q and se[i][1]<cy+q and se[i][3]>cy-q for i in hals(X)) and any(1.2*A<ri*(cx-dx)<2.5*A and .3*q<abs(cy-dy)<.75*q for dx,dy in k):continue
            if l-.45*q<X<r+.45*q and 1.0*q<d<6*q:X_.append((X,cy,d))
        while X_:
            X=min(X_,key=lambda v:v[2])[0];g=[v for v in X_ if abs(v[0]-X)<.35*q];X_=[v for v in X_ if v not in g];rand=min(abs(X-l),abs(X-r))<.45*q
            ys=[v[1] for v in g];n=min(ys) if ri>0 else max(ys);f=max(ys) if ri>0 else min(ys);H=hals(X)
            if any(se[i][1]<uu(X)+.6*q and se[i][3]>oo(X)-.6*q for i in H):continue          # reicht schon in den Balken
            an=[i for i in H if any(se[i][1]-.9*q<y<se[i][3]+.9*q for y in ys)]
            anders=any(s not in frei and abs(abs(mx(s)-(X-ri*.93*A))-.93*A)<.35*q and s[1]-.7*q<n<s[3]+.7*q and (not rand or (n-s[1] if ri>0 else s[3]-n)>1.2*q) and i_ not in an for i_,s in enumerate(se))
            if anders or not rand and not (an or hier or nur):continue
            # liegt dazwischen ein weiterer Balken derselben Seite, gehoert der Kopf zu jenem
            if any(b_[0]-.4*q<X<b_[1]+.4*q and b_[1]-b_[0]>1.6*q and ri*(b_[2](X)-oo(X))>.9*q*2 and ri*(n-b_[2](X))>0 for b_ in BALKEN):continue
            x=mx(se[an[0]]) if an else (l+dick/2 if abs(X-l)<.45*q else r-dick/2 if abs(X-r)<.45*q else X);e=(oo(x)+uu(x))/2;ende=f
            if an:ende=max([f]+[se[i][3] for i in an]) if ri>0 else min([f]+[se[i][1] for i in an])
            y0,y1=min(e,ende),max(e,ende)
            for i in sorted(an,reverse=True):se.pop(i)
            se.append((x,y0,x,y1,dick));roh[max(0,int(y0)):int(y1)+1,max(0,int(round(x))-1):int(round(x))+2]=1.
            a,z=sorted((kante(x),n));ERG.append([x-3,a,6,z-a,'ergaenzt',(z-a)/q])
        if r-l>1.6*q and not any(l-.3*q<c[0]<r+.3*q and abs(c[1]-(oo(c[0])+uu(c[0]))/2)<1.3*q for c in k):                                                 # Balkenende, zu dem es weder Hals noch Kopf gibt
            for X in(l,r):
                if any(b_[0]!=l and b_[0]-.6*q<X<b_[1]+.6*q and abs(b_[2](X)-oo(X))<.4*q for b_ in BALKEN):continue      # der Balken geht dort weiter
                if not any(abs(mx(s)-X)<.45*q and s[1]<uu(X)+.8*q and s[3]>oo(X)-.8*q for s in se):
                    h=endspur(X+(dick/2 if X==l else -dick/2),oo(X),uu(X),q,ri if hier or nur else 0,roh)
                    if h:se.append((h[0],h[1],h[0],h[2],dick));roh[max(0,int(h[1])):int(h[2])+1,max(0,int(round(h[0]))-1):int(round(h[0]))+2]=1.;continue
                    ERG.append([X-.5*q,oo(X)-.5*q,q,uu(X)-oo(X)+q,'hals',1])
    return se
def balken_ohne_haelse(se,k,A,q,linien,roh,dick):
    """dicker gerader Strich, an dessen beiden Enden Koepfe ohne Hals stehen: beide Haelse folgen daraus"""
    K=sorted(ohne_hals(se,k,A,q,linien));H,W=roh.shape;neu=[]
    def lauf(x,y):
        x,y=int(round(x)),int(round(y))
        if not(0<=x<W and 0<=y<H) or roh[y,x]<.4:return None
        o=u=y
        while o>0 and roh[o-1,x]>.4 and y-o<q:o-=1
        while u<H-1 and roh[u+1,x]>.4 and u-y<q:u+=1
        return (o,u) if .3*q<=u-o+1<=.8*q else None
    for i,(ax,ay) in enumerate(K):
        for bx,by in K[i+1:]:
            if not 1.8*q<bx-ax<16*q or abs(by-ay)>3*q or any(min(abs(n[0]-X) for X in(ax+n[3]*.93*A,bx+n[3]*.93*A))<.3*q for n in neu):continue
            for ri in(1,-1):
                X,Z=ax+ri*.93*A,bx+ri*.93*A;aus=[]
                for x in(X+.35*q,Z-.35*q):                           # dicke Striche in Halsreichweite, vom Kopf aus gesehen
                    cy=ay if x<(X+Z)/2 else by;r=[]
                    for d in np.arange(1.7*q,6*q,.15*q):
                        l=lauf(x,cy-ri*d)
                        if l and (not r or abs(l[0]-r[-1][0])>2):r.append(l)
                    aus.append([(o+u)/2 for o,u in r])
                gut=[]
                for ya in aus[0]:
                    for yb in aus[1]:
                        if abs(yb-ya)>.35*(Z-X):continue
                        L=[lauf(x,np.interp(x,[X,Z],[ya,yb])) for x in np.linspace(X+.35*q,Z-.35*q,max(12,int((Z-X)/(.4*q))))]
                        # dahinter ist der Strich zu Ende: sonst Notenlinie, Systemklammer oder ein laengerer Balken
                        if np.mean([l is not None for l in L])>=.92 and not lauf(X-.6*q,ya) and not lauf(Z+.6*q,yb):gut.append((ya,yb))
                if len(gut):
                    ya,yb=max(gut,key=lambda g:-ri*g[0]);neu.append((ax,ay,ya,ri));neu.append((bx,by,yb,ri));break
            else:continue
            break
    for x,y,b_,ri in neu:
        X=x+ri*.93*A;o,u=min(y,b_),max(y,b_);se=se+[(X,o,X,u,dick)];roh[max(0,int(o)):int(u)+1,max(0,int(round(X))-1):int(round(X))+2]=1.;ERG.append([X-3,o,6,u-o,'ergaenzt',(u-o)/q])
    return se
def ohne_hals(se,k,A,q,linien):
    """gefuellte Koepfe, an denen kein Hals haengt, auch nicht ueber Nachbarn im Akkord"""
    k=[c for c in k if any(x0-q<c[0]<x1+q and v[0]-6*q<c[1]<v[-1]+6*q for x0,x1,v,_ in linien)];S=[((s[0]+s[2])/2,s[1],s[3]) for s in se if s[0] not in TAKT]
    ok=[any(.5*A<abs(x-cx)<1.5*A and o-.9*q<cy<u+.9*q for x,o,u in S) for cx,cy in k];neu=True
    while neu:                                                       # im Akkord traegt ein Hals alle
        neu=False
        for i,c in enumerate(k):
            if not ok[i] and any(ok[j] and abs(c[0]-d[0])<2.2*A and abs(c[1]-d[1])<1.3*q for j,d in enumerate(k)):ok[i]=neu=True
    return [c for c,o in zip(k,ok) if not o]
OHNEH=[];KEINKOPF=[];LOSE=[];UNKLAR=[];WORT=[];KOPF=[[],None];BLEI=[]
def gedruckt(v,c):
    """Anteil der Zeilen mit Tinte an der Spalte c: ein Hals ist durchgehend gedruckt, die Flanke eines Kopfes oder Faehnchens nicht"""
    return (v[:,c-1:c+2].max(1)>.12).mean()
def auf_tinte(se,q,vorlage,gruppen,A,b):
    """Hals dorthin setzen, wo er gedruckt ist: die Ellipse ist oft etwas schmaler als der gedruckte Kopf, sonst stuenden zwei Haelse nebeneinander.
    Der Kopf rueckt mit, damit keine Luecke bleibt"""
    H,W=vorlage.shape;aus=[];r=int(.38*q);mx=lambda s:(s[0]+s[2])/2;alle=[c for ks,_ in gruppen for c in ks]
    for s in se:
        x=mx(s)
        if s[0] in TAKT or not r+3<x<W-r-3:aus.append(s);continue
        ys=np.arange(max(0,int(s[1]+.15*q)),min(H,int(s[3]-.15*q)));f=np.ones(len(ys),bool)
        for cx,cy in alle:
            if abs(cx-x)<1.9*A:f&=np.abs(ys-cy)>.62*q
        for l_,r_,oo,uu in BALKEN:
            if l_-.4*q<x<r_+.4*q:f&=(ys<oo(x)-.12*q)|(ys>uu(x)+.12*q)
        ys=ys[f]
        if len(ys)<.6*q:aus.append(s);continue
        xi=int(round(x));p=np.convolve(np.minimum(vorlage[ys][:,xi-r-1:xi+r+2],1).mean(0),np.ones(3)/3,'valid');g=p-np.median(p);i=int(g.argmax());d=i-r+xi-x
        if not .06*q<abs(d)<.34*q or g[i]<.12 or g[i]<1.35*max(g[r-1:r+2].max(),1e-3) or not 0<i<len(g)-1 or gedruckt(vorlage[ys],xi-r+i)<min(.8,gedruckt(vorlage[ys],xi)):aus.append(s);continue
        n_=(*[x+d,s[1],x+d,s[3]],*s[4:]);aus.append(n_);an=[]
        for j,t in enumerate(STRICHE):
            if abs(mx(t)-x)<.5 and abs(t[1]-s[1])<2 and abs(t[3]-s[3])<2:STRICHE[j]=(x+d,t[1],x+d,t[3],*t[4:])
        for ks,FF in gruppen:
            for j,(cx,cy) in enumerate(ks):
                if .5*A<abs(cx-x)<1.4*A and s[1]-.8*q<cy<s[3]+.8*q and (abs(cx-x-d)>abs(cx-x)) and sum(.5*A<abs(cx-mx(t))<1.4*A and t[1]-.8*q<cy<t[3]+.8*q for t in se)==1:
                    x0,y0=int(cx-2*q),int(cy-1.4*q);f_=b[max(0,y0):y0+int(2.8*q),max(0,x0):x0+int(4*q)];z=np.zeros(f_.shape,np.uint8);cv2.fillPoly(z,[(ell(cx,cy,*FF[:3],1.14)-[max(0,x0),max(0,y0)]).astype(np.int32)],1);f_[z>0]=0;ks[j]=(cx+d,cy)      # der alte Platz bliebe sonst als Rest stehen
    return aus
def mittlere(k,F,vorlage,q):
    """Dreiklang in Terzen: der mittlere Kopf ist mit den Nachbarn verschmolzen und wird sonst uebersehen"""
    neu=[];H,W=vorlage.shape
    for i,(ax,ay) in enumerate(k):
        for bx,by in k:
            if not(1.75*q<by-ay<2.3*q and abs(ax-bx)<.45*q):continue
            x,y=(ax+bx)/2,(ay+by)/2
            if any(abs(cx-x)<.9*q and abs(cy-y)<.55*q for cx,cy in list(k)+neu) or not(q<x<W-q and q<y<H-q):continue
            m=np.zeros((int(2*q),int(3*q)),np.uint8);x0,y0=int(x-1.5*q),int(y-q);cv2.fillPoly(m,[(ell(x,y,*F,.86)-[x0,y0]).astype(np.int32)],1);g=vorlage[y0:y0+m.shape[0],x0:x0+m.shape[1]]
            if g.shape==m.shape and (g[m>0]>.5).mean()>.97:neu.append((x,y))
    return neu
def vorzeichnung(kr,linien,q):
    """Die Vorzeichen am Zeilenanfang wiederholen sich: was in mindestens zwei weiteren Systemen an genau derselben Stelle sicher ist, gilt auch bei
    unsauberem Druck"""
    def ort(z):
        for x0,x1,v,_ in linien:
            if x0-.5*q<z['x']<x0+9*q and v[0]-2*q<z['y']<v[-1]+2*q:return z['x']-x0,z['y']-v[0]
    S=[o for z in kr if z['sicher'] and (o:=ort(z))]
    for z in kr:
        if z['sicher'] or z['guete']<.5 or not (o:=ort(z)):continue
        # im Bassschluessel steht dieselbe Vorzeichnung einen Linienabstand tiefer
        if any(sum(abs(o[0]-s[0])<.45*q and abs(o[1]-v-s[1])<.3*q for s in S)>=n for v,n,g in((0,2,.5),(q,2,.62),(-q,2,.62)) if z['guete']>g):z['sicher']=True
def zweitbalken(b,q,se,A):
    """Zweite und dritte Balken laufen parallel zum ersten und sind gleich dick: Streifen neben jedem Balken suchen, von Hals zu Hals oder als Stummel"""
    neu=0;H,W=b.shape;i=0;mx=lambda s:(s[0]+s[2])/2;se=[s for s in se if s[0] not in TAKT]
    while i<len(BALKEN) and i<600:
        l,r,oo,uu=BALKEN[i];i+=1
        if r-l<1.6*q:continue
        X=sorted(mx(s) for s in se if l-.4*q<mx(s)<r+.4*q and s[1]<uu(mx(s))+.3*q and s[3]>oo(mx(s))-.3*q);X=[x for j,x in enumerate(X) if j==0 or x-X[j-1]>.5*q]
        if len(X)<2:continue
        st=(oo(r)-oo(l))/(r-l);d=uu(l)-oo(l);da=lambda x,o:any(z is not BALKEN[i-1] and z[0]-.2*q<x<z[1]+.2*q and abs((z[2](x)+z[3](x))/2-(oo(x)+uu(x))/2-o)<.38*q for z in BALKEN)
        def deckung(x0,x1,o):
            xs=np.arange(int(np.ceil(x0+.12*q)),int(x1-.12*q)+1);xs=xs[(xs>1)&(xs<W-2)]
            if len(xs)<4:return 0,1
            t=np.clip(np.round(oo(xs)+o+d*np.linspace(.2,.8,5)[:,None]).astype(int),0,H-1);g=np.clip(np.round((oo(xs) if o<0 else uu(xs))+np.sign(o)*(abs(o)-d)*np.linspace(.3,.7,3)[:,None]).astype(int),0,H-1);return float((b[t,xs].mean(0)>.55).mean()),float(b[g,xs].min(0).mean())
        def sitz(x0,x1,o):
            """Der Streifen passt nach der Deckung in einem ganzen Bereich; genau sitzt er dort, wo innen am meisten und gleich daneben am wenigsten Tinte liegt"""
            xs=np.arange(int(np.ceil(x0+.12*q)),int(x1-.12*q)+1);xs=xs[(xs>1)&(xs<W-2)]
            if len(xs)<4:return o
            def m(w,f):return float(b[np.clip(np.round(oo(xs)+w+d*np.asarray(f)[:,None]).astype(int),0,H-1),xs].mean())
            return max((w for w in np.arange(o-.35*q,o+.36*q,.5) if d*1.1<=abs(w)<=1.1*q),key=lambda w:m(w,np.linspace(.06,.94,9))-.5*m(w,(-.22,-.14,-.06))-.5*m(w,(1.06,1.14,1.22))-.0005*abs(w-o),default=o)
        for ri in(-1,1):
            funde=[]
            for a,z in zip(X,X[1:]):
                if da((a+z)/2,ri*.8*q):continue
                best=max(((lambda c,g:(c-.6*g,c,g,o))(*deckung(a,z,o)) for o in ri*np.arange(max(d*1.2,.6*q),1.1*q,1.)),default=None)
                if best and best[1]>.86 and best[2]<.6:funde.append((a,z,sitz(a,z,best[3])));continue
                for x,s in((a,1),(z,-1)):                            # Stummel: vom Hals aus, bis die Tinte aufhoert
                    if da(x+s*.6*q,ri*.8*q):continue
                    e=x+s*1.0*q;best=max(((lambda c,g:(c-.6*g,c,g,o))(*deckung(min(x,e),max(x,e),o)) for o in ri*np.arange(max(d*1.2,.6*q),1.1*q,1.)),default=None)
                    if best and best[1]>.9 and best[2]<.35:
                        w=1.0
                        while w<1.7 and deckung(*sorted((x+s*(w-.1)*q,x+s*(w+.45)*q)),best[3])[0]>.7:w+=.1
                        if w<1.65:
                            o_=sitz(min(x,e),max(x,e),best[3]);xs=np.arange(int(x+s*.7*q),int(x+s*(w+.35)*q),s);xs=xs[(xs>1)&(xs<W-2)];v=b[np.clip(np.round(oo(xs)+o_+d*np.linspace(.2,.8,5)[:,None]).astype(int),0,H-1),xs].mean(0)>.5 if len(xs) else np.zeros(0,bool)
                            en=xs[np.flatnonzero(~v)[0]]-s*.5 if (~v).any() and not v[:1].sum()==0 else x+s*(w+.1)*q;funde.append((min(x,en),max(x,en),o_))
            # ein Balken liegt nur dort, wohin die Haelse reichen - sonst ist es ein Bogen neben dem Balken
            def reicht(x,o):
                y=oo(x)+o+d/2;return any(abs(mx(s)-x)<.35*q and s[1]-.25*q<y<s[3]+.25*q for s in se)
            funde=[f for f in funde if any(reicht(x,f[2]) for x in X if f[0]-.2*q<x<f[1]+.2*q)]
            def stark(x0,x1,o):
                """Balken einer Gruppe sind gleich dick: ein kleiner Bogen ueber dem Balken ist deutlich duenner"""
                xs=np.arange(int(np.ceil(x0+.15*q)),int(x1-.15*q)+1);xs=xs[(xs>1)&(xs<W-2)];L=[]
                for x in xs[::2]:
                    m=int(round(oo(x)+o+d/2));S_=b[max(0,m-int(d)):m+int(d)+1,x]>.5;j=min(m,int(d))
                    if not len(S_) or j>=len(S_):continue
                    if not S_[j]:L.append(0);continue
                    e0,e1=j,j
                    while e0>0 and S_[e0-1]:e0-=1
                    while e1<len(S_)-1 and S_[e1+1]:e1+=1
                    L.append(e1-e0+1)
                return not L or np.median(L)>=.68*d
            funde=[f for f in funde if stark(*f)]
            if not funde:continue
            o=float(np.median([f[2] for f in funde]));zus=[list(funde[0][:2])]
            for a,z,_ in funde[1:]:
                if a-zus[-1][1]<.3*q:zus[-1][1]=max(z,zus[-1][1])
                else:zus.append([a,z])
            for a,z in zus:
                o1=lambda x,o=o,oo=oo:oo(x)+o;u1=lambda x,o=o,uu=uu:uu(x)+o;r_=.3*q
                for x in range(max(0,int(a)-1),min(W,int(z)+2)):     # ausgefranste Tinte dieses Balkens weg; ein Hals dort wird ohnehin neu gezeichnet
                    y0,y1=int(max(0,o1(x)-(min(r_,abs(o)-d) if ri>0 else r_))),int(min(H,u1(x)+(r_ if ri>0 else min(r_,abs(o)-d))+1));b[y0:y1,x]=0
                flaeche(b,np.array([[a,o1(a)],[z,o1(z)],[z,u1(z)],[a,u1(a)]]));BALKEN.append((a,z,o1,u1));neu+=1
    return neu
def taktluecken(se,q,linien,koepfe,A):
    """Taktstrich durch beide Systeme einer Akkolade, wenn die uebrigen Taktstriche dort auch durchlaufen"""
    L=sorted(linien,key=lambda l:l[2][0]);mx=lambda s:(s[0]+s[2])/2;se=[tuple(s) for s in se]
    def kopflos(s):x=mx(s);return not any(.45*A<abs(cx-x)<1.35*A and s[1]-.6*q<cy<s[3]+.6*q for cx,cy in koepfe)
    for a,z in zip(L,L[1:]):
        o0,o1,u0,u1=a[2][0],a[2][-1],z[2][0],z[2][-1];lk=max(a[0],z[0])+1.5*q
        if u0-o1>14*q or min(a[1],z[1])-lk<10*q:continue
        ganz=[s for s in se if mx(s)>lk and s[1]<o0+.5*q and s[3]>u1-.5*q]
        oben=[s for s in se if mx(s)>lk and s[1]<o0+.5*q and o1-.4*q<s[3]<u0-.3*q and kopflos(s)];unten=[s for s in se if mx(s)>lk and s[3]>u1-.5*q and o1+.3*q<s[1]<u0+.4*q and kopflos(s)]
        for s in oben:
            t=[v for v in unten if abs(mx(v)-mx(s))<.3*q]
            if not t or not(ganz or s[3]>o1+1.5*q or t[0][1]<u0-1.5*q):continue
            v=t[0];x=(mx(s)+mx(v))/2;se=[w for w in se if w is not s and w is not v]+[(x,s[1],x,v[3],(s[4]+v[4])/2)];TAKT.add(x) if isinstance(TAKT,set) else TAKT.append(x);unten=[w for w in unten if w is not v]
    return se
def zwickel(b,q,koepfe_,se,linien,schutz):
    """Schmutz im Winkel zwischen Kopf und Notenlinie: kleine flache Reste, die am Kopf haengen, im Bereich einer Linie"""
    H,W=b.shape;form=np.zeros((H,W),np.uint8);ring=np.zeros((H,W),np.uint8);band=np.zeros((H,W),bool)
    for kl,F in koepfe_:
        if F:
            for cx,cy in kl:cv2.fillPoly(form,[np.round(ell(cx,cy,*F,1.0)).astype(np.int32)],1);cv2.fillPoly(ring,[np.round(ell(cx,cy,*F,1.18)).astype(np.int32)],1)
    for x0,y0,x1,y1,t in se:cv2.line(form,(int(round(x0)),int(y0)),(int(round(x1)),int(y1)),1,max(1,int(round(t))+2))
    for a,z,ys,_ in linien:
        for v in ys:band[max(0,int(v-.33*q)):int(v+.33*q)+1,a:z]=True
    rest=((b>.1)&(form==0)).astype(np.uint8);n,l,st,_=cv2.connectedComponentsWithStats(rest,connectivity=4);am=np.zeros(n,bool);am[np.unique(l[(ring>0)&(rest>0)])]=True
    ges=np.bincount(l.ravel(),minlength=n);imb=np.bincount(l[band],minlength=n);loch=np.bincount(l[schutz],minlength=n)
    weg=am&(st[:,3]<.5*q)&(st[:,2]<.95*q)&(ges<.3*q*q)&(imb>.7*ges)&(loch<.3*ges);weg[0]=False;b[weg[l]]=0;return int(weg.sum())
def schaerfen(b):
    """grauer Saum an kraeftiger Tinte wird steil; Blasses ohne Schwarz daneben bleibt"""
    nah=cv2.dilate((b>.75).astype(np.uint8),np.ones((5,5),np.uint8))>0;b[nah]=np.clip((b[nah]-.5)*2.4+.5,0,1)
def gerade(b,s,q):
    """Schlangenlinie (Arpeggio) ist kein Hals: Mitte der duennen Stellen muss auf der Geraden liegen"""
    x0,y0,x1,y1,t=s;k=int(.4*q);ab=[]
    for y in range(int(y0),int(y1)+1):
        c=x0+(x1-x0)*(y-y0)/max(1,y1-y0);p=int(round(c))
        if p-k<0 or p+k+1>b.shape[1] or y>=b.shape[0]:continue
        z=b[y,p-k:p+k+1]
        i=np.flatnonzero(z>.25)
        if len(i) and i[-1]-i[0]<.36*q:ab.append(abs((i*z[i]).sum()/z[i].sum()-k-(c-p)))
    return len(ab)<q or np.percentile(ab,80)<.075*q+.3
def boegen(b,q,linien,sperre,griffe=()):
    """sperre: Koepfe und Haelse. Nur einzeln verlaufende, glatte, duenne Kurven"""
    H,W=b.shape;m=(b>.25)&~sperre;c,s,e=laeufe(m,0);ok=(e-s)<=.42*q;U=np.zeros((H,W),np.uint8);c,s,e=c[ok],s[ok],e[ok]
    for x,a,z in zip(c,s,e):U[a:z,x]=1
    ver=cv2.morphologyEx(U,cv2.MORPH_CLOSE,np.ones((3,int(.9*q)|1),np.uint8))|U;n,l,st,_=cv2.connectedComponentsWithStats(ver);lab=l[s,c];o=np.lexsort((c,lab));lab,c,s,e=lab[o],c[o],s[o],e[o];gr=np.searchsorted(lab,np.arange(n+1));neu=[]
    for j in range(1,n):
        x0,y0,w,h,_=st[j]
        if w<1.3*q or h>.75*w:continue
        if any(x0>g[0]-.6*q and x0+w<g[2]+.6*q and y0>g[1]-2*q and y0+h<g[3]+.3*q for g in griffe):continue      # Barrebogen und Kreuzchen eines Griffbilds sind keine Notenboegen
        a,z=gr[j],gr[j+1];x=c[a:z].astype(float);ym=(s[a:z]+e[a:z]-1)/2;t=(e[a:z]-s[a:z]).astype(float);ux=np.unique(x)
        if len(ux)<.6*w or len(x)>1.15*len(ux):continue
        frei=np.ones(len(x),bool)
        for (la,lb,ys,_) in linien:
            for v in ys:frei&=~((x>=la)&(x<=lb)&(np.abs(ym-v)<.22*q))
        if frei.sum()<.3*len(x):continue
        n_=(x-x0)/w*2-1
        for gd in(1,2,3,4,6):
            if len(x)<gd*6:break
            g=frei.copy()
            for _ in range(3):
                p=np.polyfit(n_[g],ym[g],gd);r=np.abs(ym-np.polyval(p,n_));g=frei&(r<max(1.2,3*np.median(r[frei])))
            rand_=frei&((x<x.min()+.1*w)|(x>x.max()-.1*w))      # Enden duerfen nicht ausscheren
            if np.percentile(r[frei],92)<.045*q+.35 and g.sum()>.85*frei.sum() and (not rand_.any() or np.percentile(r[rand_],90)<.09*q+.35):break
        else:continue
        if len(x)<gd*6:continue
        X=np.linspace(x.min(),x.max(),max(8,int(w/3)));Y=np.polyval(p,(X-x0)/w*2-1)
        hat=np.maximum.reduce([b[np.clip(np.round(Y).astype(int)+v,0,H-1),np.clip(np.round(X).astype(int),0,W-1)] for v in(-2,-1,0,1,2)])>.15;fe=np.flatnonzero(np.convolve(hat,np.ones(3),'same')>=2)
        if len(fe)<4:continue
        X=X[fe[0]:fe[-1]+1];Y=Y[fe[0]:fe[-1]+1]                        # Enden nur, wo Tinte ist
        if len(X)<6 or X[-1]-X[0]<.8*w:continue
        steig=np.gradient(Y,X);kr=np.gradient(steig,X)[1:-1]
        if w<5*q and min((kr>2e-4).mean(),(kr<-2e-4).mean())>.2:continue     # kurzer Bogen schlaengelt sich nicht
        if np.abs(steig).max()>1.4:continue
        tp=np.polyfit(n_[g],t[g],2 if gd>1 else 0);D=np.clip(np.polyval(tp,(X-x0)/w*2-1),max(1.3,.5*np.median(t)),1.25*np.percentile(t,90))
        neu.append((j,x0,y0,w,h,(X[0],Y[0],D[0],(Y[2]-Y[0])/(X[2]-X[0]),X[-1],Y[-1],D[-1],(Y[-1]-Y[-3])/(X[-1]-X[-3])),np.concatenate([np.stack([X,Y-D/2],1),np.stack([X,Y+D/2],1)[::-1]])))
    neu_=[]
    ends=[]
    for j,x0,y0,w,h,en,p in neu:
        k=(l[y0:y0+h,x0:x0+w]==j).astype(np.uint8);k=cv2.copyMakeBorder(k,2,2,2,2,cv2.BORDER_CONSTANT);k=cv2.dilate(k,np.ones((3,3),np.uint8));Y,X=max(0,y0-2),max(0,x0-2);r=b[Y:y0+h+2,X:x0+w+2];k=k[Y-y0+2:Y-y0+2+r.shape[0],X-x0+2:X-x0+2+r.shape[1]]
        sp=sperre[Y:y0+h+2,X:x0+w+2];weg=(k>0)&~sp;z=np.zeros(r.shape,np.uint8);cv2.fillPoly(z,[np.round(p-[X,Y]).astype(np.int32)],1);z=cv2.dilate(z,np.ones((3,3),np.uint8))
        if (weg&(r>.5)&(z==0)).sum()>.12*max(1,(weg&(r>.5)).sum()):continue
        r[weg]=0;neu_.append(p);ends.append(en)
    neu=neu_
    for p in neu:
        flaeche(b,p);h_=len(p)//2;o_,u_=p[:h_],p[h_:][::-1];KURVEN.append((o_[:,0],(o_[:,1]+u_[:,1])/2,u_[:,1]-o_[:,1],len(FORMEN)-1))
    # Luecke zwischen zwei Bogenstuecken schliessen, wenn dort eine Notenlinie kreuzt und Richtung und Lage passen
    for a in ends:
        for z in ends:
            g=z[0]-a[4]
            if not 0<=g<2.2*q:continue
            st=(z[1]-a[5])/max(g,1)
            if abs(a[5]+a[7]*g-z[1])>.05*q+.12*g or max(abs(st-a[7]),abs(st-z[3]))>.16 and g>.3*q:continue
            if not any(la<a[4]<lb and any(min(a[5],z[1])-.28*q<v<max(a[5],z[1])+.28*q for v in ys) for la,lb,ys,_ in linien):continue
            flaeche(b,np.array([[a[4]-1,a[5]-a[6]/2],[z[0]+1,z[1]-z[2]/2],[z[0]+1,z[1]+z[2]/2],[a[4]-1,a[5]+a[6]/2]]))
    return len(neu)
def getrennt(se,q,linien,vorlage):
    """Durchgezogener Taktstrich, der in den Systemen klar gedruckt ist, in der Luecke dazwischen aber gar nicht: es sind mehrere"""
    aus=[]
    for s in se:
        if s[0] not in TAKT or s[3]-s[1]<6*q:aus.append(s);continue
        x=s[0];S=sorted((v[0],v[-1]) for a,z,v,_ in linien if a-1.2*q<x<z+1.2*q and v[0]>s[1]-q and v[-1]<s[3]+q)
        def anteil(y0,y1):
            m=vorlage[int(y0):int(y1),max(0,int(x-.3*q)):int(x+.3*q)+1];return float((m.max(1)>.2).mean()) if m.size else 1.
        o=s[1]
        for (a,b_),(c,d) in zip(S,S[1:]):
            if c-b_>1.5*q and anteil(b_+.35*q,c-.35*q)<.12 and min(anteil(a,b_),anteil(c,d))>.7:
                aus.append((x,o,x,b_+s[4]/2,s[4]));o=c-s[4]/2
        aus.append((x,o,x,s[3],s[4]))
    return aus
def lot(s,q):
    """Haelse stehen senkrecht"""
    x0,y0,x1,y1,t=s;return ((x0+x1)/2,y0,(x0+x1)/2,y1,t) if abs(x1-x0)<max(1.6,.09*q) else s
def taktstrich(s,q,linien,koepfe,A):
    """Striche von aeusserer zu aeusserer Notenlinie ohne Kopf daran: exakt senkrecht, enden genau auf den Linien"""
    x0,y0,x1,y1,t=s;x=(x0+x1)/2;S=[(v[0],v[-1]) for a,z,v,_ in linien if a-1.2*q<x<z+1.2*q]
    if y1-y0<3.4*q or not S:return s
    o=min((v[0] for v in S),key=lambda v:abs(v-y0));u=min((v[1] for v in S),key=lambda v:abs(v-y1))
    if abs(o-y0)>.6*q or abs(u-y1)>.6*q or u-o<3.4*q:return s
    if any(.45*A<abs(cx-x)<1.35*A and y0-.6*q<cy<y1+.6*q for cx,cy in koepfe):return s
    TAKT.append(x);return (x,o-t/2,x,u+t/2,t)
TAKT=[]
def kreuzpaar(se,vorlage,q):
    """zwei enge Striche mit zwei dicken Querbalken, die auf beiden Seiten ueberstehen: ein Kreuz, keine Haelse -> Menge der Striche"""
    aus=set();S=sorted((s for s in se if s[0] not in TAKT),key=lambda s:s[0]+s[2])
    for i,a in enumerate(S):
        for b in S[i+1:]:
            xa,xb=(a[0]+a[2])/2,(b[0]+b[2])/2
            if xb-xa>.95*q:break
            o,u=max(a[1],b[1]),min(a[3],b[3])
            if xb-xa<.3*q or u-o<1.6*q or u-o<.6*max(a[3]-a[1],b[3]-b[1]):continue
            F=vorlage[max(0,int(o)):int(u)+1]>.45;w=max(2,int(.1*q));l,r=int(round(xa)),int(round(xb))
            if l-3*w<0 or r+3*w>=F.shape[1]:continue
            z=lambda y0,y1:F[:,y0:y1].mean(1)>.8                       # Balken laufen schraeg: jede Zone hat ihre eigenen Zeilen
            def baender(m):
                k=np.flatnonzero(np.diff(np.r_[0,m.astype(np.int8),0]));return [(c+d)/2 for c,d in zip(k[::2],k[1::2]) if .18*q<d-c<.8*q]
            M=baender(z(int((xa+xb)/2)-1,int((xa+xb)/2)+2));L=baender(z(l-3*w,l-2*w+1));R=baender(z(r+2*w,r+3*w+1))
            if len(M)>=2 and any(.7*q<d-c<1.5*q and all(any(abs(t-v)<.45*q for t in B) for v in(c,d) for B in(L,R)) for c in M for d in M if d>c):aus|={tuple(a[:4]),tuple(b[:4])}
    return aus
def ueber_weiss(s,ak,A_,q,vorlage):
    """Hals, der ueber leeres Papier zu einem fremden Balken laeuft (zwei Stimmen uebereinander, Striche eines Kreuzes): dort endet er.
    Nur wenn der Rest hinter der Luecke bloss der Balken selbst ist und der Hals davor schon seinen eigenen Balken erreicht oder keinen Kopf hat;
    ein im Druck unterbrochener Hals bleibt ganz."""
    x=(s[0]+s[2])/2;o,u=max(0,int(round(s[1]))),min(vorlage.shape[0],int(round(s[3]))+1);r=max(2,int(.2*q))
    if u-o<1.5*q:return s
    t=(vorlage[o:u,max(0,int(x)-r):int(x)+r+1]>.15).any(1);B=[(oo(x),uu(x)) for l,r_,oo,uu in BALKEN if l-.5*q<=x<=r_+.5*q]
    if not B:return s
    d=np.diff(np.r_[1,t.astype(int),1]);L=[(a+o,e+o) for a,e in zip(np.flatnonzero(d<0),np.flatnonzero(d>0)) if e-a>.12*q]
    for a,e in L:
        for unten in(True,False):
            rest=(e,u) if unten else (o,a);kern=(o,a) if unten else (e,u)
            if rest[1]-rest[0]>1.1*q or not any(b0-.35*q<rest[0] and rest[1]<b1+.35*q for b0,b1 in B):continue
            rand=kern[1] if unten else kern[0];kopf=any(abs(cx-x)<1.45*A_ and kern[0]-.6*q<cy<kern[1]+.6*q for cx,cy in ak);eigen=any(b0-.35*q<rand<b1+.35*q for b0,b1 in B)
            if (eigen and a+.4*q<e) or not kopf:return (s[0],s[1],s[2],float(a))+tuple(s[4:]) if unten else (s[0],float(e),s[2],s[3])+tuple(s[4:])
    return s
def an_kopf(s,q,gruppen_,roh,alle=()):
    """Hals beruehrt den Kopf genau am seitlichen Scheitelpunkt der schraegen Ellipse: dort liegt seine Aussenkante, dort endet er"""
    x0,y0,x1,y1,t=s;x=(x0+x1)/2;K=[]
    def erreicht(z):
        a,e=(z,y0) if z<y0 else (y1,z)
        if e-a<.12*q or z>=y0 and z<=y1:return True
        v=roh[max(0,int(a)):int(e)+1,max(0,int(x)-2):int(x)+3];return v.size>0 and (v.max(1)<.12).sum()<.2*q
    for kl,F in gruppen_:
        if not F or not len(kl):continue
        A,C,T=F[:3];xe=float(np.hypot(A*np.cos(T),C*np.sin(T)));ye=float((A*A-C*C)*np.sin(T)*np.cos(T)/xe)
        for cx,cy in kl:
            r=1 if x>cx else -1
            if .45*A<abs(x-cx)<1.4*A and y0-1.*q<cy<y1+1.*q and erreicht(cy+r*ye):K.append((cy+r*ye,cx+r*(xe-t/2),r))
    if not K:return s
    # Kopf mit eigenem Hals auf der Gegenseite gehoert zur anderen Stimme: dort nicht hin
    def fremd(k):
        for a0,b0,a1,b1,_t in alle:
            u=(a0+a1)/2
            if k[2]>0 and .5*q<x-u<1.75*q and -.75*q<k[0]-b0<.75*q+.1 and b1-k[0]>1.4*q:return True       # Hals links nach unten
            if k[2]<0 and .5*q<u-x<1.75*q and -.75*q<b1-k[0]<.75*q+.1 and k[0]-b0>1.4*q:return True       # Hals rechts nach oben
        return False
    eigen=[k for k in K if not fremd(k)]
    if eigen and len(eigen)<len(K):
        K=eigen
        if y1-y0>2.2*q:                      # auf der Seite des fremden Kopfes am letzten eigenen enden
            o,u=min(k[0] for k in K),max(k[0] for k in K)
            if K[0][2]>0 and u-y0>1.4*q:y1=u
            if K[0][2]<0 and y1-o>1.4*q:y0=o
    re=[k for k in K if k[2]>0];li=[k for k in K if k[2]<0];g=re if len(re)>=len(li) else li;xn=float(np.median([k[1] for k in g]))
    if abs(xn-x)<.24*q:x=xn
    o=min(k[0] for k in K);u=max(k[0] for k in K)
    if abs(o-y0)<.95*q and y1-o>.8*q:y0=o
    if abs(u-y1)<.95*q and u-y0>.8*q:y1=u
    return (x,y0,x,y1,t)
def doppelte(se,q,roh):
    """Zwei Haelse dicht nebeneinander auf gleicher Hoehe sind einer, zweimal gefunden: der mit der gedruckten Tinte bleibt"""
    def tinte(s):x=int(round((s[0]+s[2])/2));v=roh[max(0,int(s[1])):int(s[3])+1,max(0,x-1):x+2];return float((v.max(1)>.4).mean()) if v.size else 0.
    aus=sorted(se,key=lambda s:-(s[3]-s[1])*(s[0] in TAKT)-tinte(s));gut=[]
    for s in aus:
        x=(s[0]+s[2])/2
        if any(t is not s and t[0] in TAKT and abs((t[0]+t[2])/2-x)<.33*q and min(s[3],t[3])-max(s[1],t[1])>.8*(s[3]-s[1]) and (t[3]-t[1],id(t))>(s[3]-s[1],id(s)) for t in aus):continue   # leicht schraeger Taktstrich, zweimal gemessen; so nah steht kein Hals an einem Taktstrich
        if s[0] not in TAKT and any(t is not s and t[0] not in TAKT and abs((t[0]+t[2])/2-x)<.22*q and min(s[3],t[3])-max(s[1],t[1])>.8*(s[3]-s[1]) and (t[3]-t[1],id(t))>(s[3]-s[1],id(s)) for t in aus):continue   # Stueck eines laengeren Halses
        if s[0] not in TAKT and any(t[0] not in TAKT and .05*q<abs((t[0]+t[2])/2-x)<.42*q and min(s[3],t[3])-max(s[1],t[1])>.75*min(s[3]-s[1],t[3]-t[1]) and min(s[3]-s[1],t[3]-t[1])>.5*max(s[3]-s[1],t[3]-t[1]) for t in gut) and tinte(s)<.6:continue
        gut.append(s)
    return [s for s in se if any(s is t for t in gut)]
def enden(s,q,roh):
    """Kein Hals ueber die gedruckte Tinte hinaus"""
    x0,y0,x1,y1,t=s;H,W=roh.shape;x=int(round((x0+x1)/2));a,z=max(0,int(y0)),min(H,int(y1)+1);v=np.flatnonzero(roh[a:z,max(0,x-int(.16*q)):x+int(.16*q)+1].max(1)>.13) if z>a else []
    if not len(v):return s
    o,u=a+int(v[0]),a+int(v[-1]);return (x0,o if o-y0>.15*q else y0,x1,u if y1-u>.15*q else y1,t)
def fortsetzen(s,q,roh,koepfe,A,balken_=()):
    """Laeuft der gedruckte Strich am freien Ende noch gerade und lueckenlos weiter, gehoert das zum Hals (Faehnchen, Hilfslinien)"""
    x0,y0,x1,y1,t=s;H,W=roh.shape;x=int(round((x0+x1)/2));r=[y0,y1]
    if not 3<=x<W-4:return s
    for i,ri in((0,-1),(1,1)):
        y=int(round(r[i]));beste=0
        for dx in(-2,-1,0,1,2):
            n=0
            while n<3*q and 0<=y+ri*(n+1)<H and roh[y+ri*(n+1),x+dx]>.5:n+=1
            beste=max(beste,n)
        if beste<.45*q or beste>=2.9*q:continue
        a,b=sorted((y,y+ri*beste));k=int(.4*q);se_=roh[a:b+1,[x-k,min(W-1,x+k)]]>.4
        if se_.all(1).mean()>.5 or min(se_[:,0].mean(),se_[:,1].mean())>.4:continue        # in einem Balken oder Zeichen
        if any(abs(cx-x)<1.5*A and a-.5*q<cy<b+.5*q for cx,cy in koepfe):continue
        r[i]=y+ri*beste
    return (x0,r[0],x1,r[1],t)
ZWEI=[0]
HALS=[];RAST={}
def halslaengen(se,q,gruppen_,roh):
    """Frei stehende Haelse (ohne Balken und Faehnchen) sind auf einer Seite gleich lang: Median nehmen, wenn die Abweichung in der Streuung liegt.
    Ausreisser (Hilfslinien, enge Stimmen) behalten ihre gemessene Laenge."""
    H,W=roh.shape;L=[];FA=[];HALS.clear()
    for i,(x0,y0,x1,y1,t) in enumerate(se):
        x=(x0+x1)/2;K=[(cy,1 if x>cx else -1) for kl,F in gruppen_ if F for cx,cy in kl if .45*F[0]<abs(x-cx)<1.4*F[0] and y0-q<cy<y1+q]
        if x0 in TAKT or not K:continue
        o,u=min(k[0] for k in K),max(k[0] for k in K);hoch=o-y0;tief=y1-u
        if min(hoch,tief)>.8*q or max(hoch,tief)<1.8*q:continue
        auf=hoch>tief;sp=y0 if auf else y1
        if any(l-.4*q<=x<=r+.4*q and oo(x)-.9*q<sp<uu(x)+.9*q for l,r,oo,uu in BALKEN):continue
        ya,yz=(sp-.1*q,sp+2*q) if auf else (sp-2*q,sp+.1*q);k=int(x+.3*q);f=roh[max(0,int(ya)):int(yz),k:k+max(2,int(.2*q))]
        fahne=f.size and (f.max(1)>.4).mean()>.16                      # Faehnchen haengt am Ende
        bal=False
        for ri in(-1,1):                                             # Balken links oder rechts am Ende
            c0,c1=sorted((int(x+ri*.35*q),int(x+ri*.85*q)));f=roh[max(0,int(sp-.8*q)):int(sp+.8*q),max(0,c0):max(0,c1)]
            if f.size:z=np.r_[0,(f.mean(1)>.8).astype(int),0];dd=np.flatnonzero(np.diff(z));bal|=len(dd)>0 and (dd[1::2]-dd[::2]).max()>.26*q
        if bal:continue
        if fahne:
            FA.append((i,auf,hoch if auf else tief,o if auf else u));continue
        L.append((i,auf,hoch if auf else tief))
        HALS.append(((x0+x1)/2,u if auf else o,auf,(hoch if auf else tief)/q,(u-o)/q,o if auf else u))
    if len(L)<6:return se,0,0.
    # Stichregel: Halslaenge haengt davon ab, ob der Kopf auf einer Linie oder dazwischen sitzt und wohin der Hals zeigt; Unterstimmen haben kuerzere.
    # Je Fall die haeufigen Laengen der Seite suchen und auf die naechste einrasten, sonst gilt die gemessene Laenge.
    def lage(i,auf,yk=None):
        x=(se[i][0]+se[i][2])/2;yk=HALS[j[i]][5] if yk is None else yk;c=[z for z in LINIEN if z[0]-q<x<z[1]+q]
        if not c:return 0
        y=min(c,key=lambda z:abs(np.mean(z[2])-yk))[2];p=(y[-1]-yk)/(y[-1]-y[0])*8
        return int(round(p))%2 if abs(p-round(p))<.35 else 2
    j={l[0]:n for n,l in enumerate(L)};art=[(auf,lage(i,auf)) for i,auf,_ in L];rast={}
    for k in set(art):
        v=np.array([l[2]/q for l,z in zip(L,art) if z==k]);r=[]
        while len(v)>=4:
            n=(np.abs(v[:,None]-v[None])<.1).sum(1);p=int(n.argmax())
            if n[p]<max(4,.12*len(v)):break
            r.append(float(np.median(v[np.abs(v-v[p])<.1])));v=v[np.abs(v-r[-1])>.22]
        rast[k]=r
    RAST.clear();RAST.update(rast);m=float(np.median([l[2] for l in L]));n=0;se=list(se)
    def nur_linie(s,auf,d):
        """Steht am Halsende auf der Strecke d nur Tinte von Notenlinien?"""
        x0,y0,x1,y1,t=s;x=int(round((x0+x1)/2));a,z=(y0,y0+d) if auf else (y1-d,y1);a,z=max(0,int(a)),min(H,int(z)+1)
        w=(roh[a:z,max(0,x-int(.12*q)):x+int(.12*q)+1]>.15).any(1);yy=np.arange(a,z);frei=np.ones(len(yy),bool)
        for l,r,ys,_ in LINIEN:
            if l-q<x<r+q:
                for v in ys:frei&=np.abs(yy-v)>.2*q
        return frei.sum()>.25*q and w[frei].mean()<.2
    for (i,auf,l),k,fa in [(*z,False) for z in zip(L,art)]+[((i,auf,l),(auf,lage(i,auf,yk)),True) for i,auf,l,yk in FA]:
        r=rast.get(k) or [3.5];m_=min(r,key=lambda z:abs(z-l/q))
        if l/q-m_>.25:
            u=[z for z in r+[3.5] if .3<l/q-z<1.4]
            u=[z for z in u if nur_linie(se[i],auf,l-z*q-.12*q)]
            if not u:continue
            m_=min(u,key=lambda z:abs(z-3.4))
        elif fa or m_-l/q>.25:continue
        d=m_*q-l
        x0,y0,x1,y1,t=se[i];x=int(round(x0))
        if d>0:                                                      # verlaengern nur ins Freie
            a,z=(y0-d-.15*q,y0-.25*q) if auf else (y1+.25*q,y1+d+.15*q);fr=roh[max(0,int(a)):max(0,int(z)),max(0,x-int(.28*q)):x+int(.28*q)+1].copy();fr[(fr>.4).mean(1)>.95]=0
            if fr.size and fr.max()>.4:continue
        se[i]=(x0,y0-d,x1,y1,t) if auf else (x0,y0,x1,y1+d,t);n+=1
    return se,n,m/q
def in_balken(s,q):
    """Hals reicht bis in den aeussersten Balken hinein, keine Luecke dazwischen"""
    x0,y0,x1,y1,t=s;x=(x0+x1)/2;e=.04*q
    for _ in range(2):
        o,u=[],[]
        for l,r,oo,uu in BALKEN:
            if not l-.25*q<=x<=r+.25*q:continue
            a,z=oo(x),uu(x)
            if y1>z+.8*q and a-1.3*q<y0<z+.75*q:o.append(a+e)
            if y0<a-.8*q and a-.75*q<y1<z+1.3*q:u.append(z-e)
        if o:y0=min(o)
        if u:y1=max(u)
    return (x0,y0,x1,y1,t)
def kuerzen(s,roh,q,koepfe,A):
    """Hals nicht ueber eine leere Stelle in Text oder in den Kopf einer anderen Stimme verlaengern"""
    x0,y0,x1,y1,t=s;H,W=roh.shape;ys=np.arange(max(0,int(round(y0))),min(H-1,int(round(y1)))+1)
    zeile=lambda c:min((max(l[2][0]-c,c-l[2][-1],0),i_) for i_,l in enumerate(LINIEN) if l[0]-q<x0<l[1]+q)[1] if any(l[0]-q<x0<l[1]+q for l in LINIEN) else 0
    if len(ys)<q:return [s]
    xs=np.clip(np.round(np.interp(ys,[y0,y1],[x0,x1])).astype(int),2,W-3);v=np.maximum.reduce([roh[ys,xs+k] for k in(-2,-1,0,1,2)])>.12;k=int(.35*q);seite=(roh[ys,np.maximum(xs-k,0)]>.3)|(roh[ys,np.minimum(xs+k,W-1)]>.3)
    an=[cy for cx,cy in koepfe if .4*A<abs(cx-np.interp(cy,[y0,y1],[x0,x1]))<1.4*A and y0-.7*q<cy<y1+.7*q];d=np.diff(np.r_[1,v.astype(int),1]);la,le=np.flatnonzero(d==-1),np.flatnonzero(d==1);a,z=0,len(ys);schnitt=[]
    for i,j in zip(la,le):
        if i==0:a=max(a,j) if j>.2*q else a;continue
        if j==len(ys):z=min(z,i) if j-i>.2*q else z;continue
        ob=[c for c in an if c<ys[i]+.2*q];un=[c for c in an if c>ys[j-1]-.2*q]
        if j-i>=.1*q:
            if not ob and i<1.6*q and seite[:i].mean()>.12:a=max(a,j);continue          # oberhalb der Luecke steht Schrift
            if not un and len(ys)-j<1.6*q and seite[j:].mean()>.12:z=min(z,i);continue
        if j-i>=.1*q and ob and un and ys[i]-max(ob)<.9*q and min(un)-ys[j-1]<.9*q:schnitt.append((i,j))
        elif j-i>=.4*q and i<.8*q and un and len(ys)-j>2.2*q and any(abs(cx-x0)<1.4*A and abs(cy-y0)<q and zeile(cy)!=zeile(min(un)) for cx,cy in koepfe):a=max(a,j);continue      # das Ende steckt im Kopf einer anderen Zeile
        elif j-i>=.4*q and len(ys)-j<.8*q and ob and i>2.2*q and any(abs(cx-x1)<1.4*A and abs(cy-y1)<q and zeile(cy)!=zeile(max(ob)) for cx,cy in koepfe):z=min(z,i);continue
        elif j-i>=.4*q and ob and un and max(ob)-y0>1.8*q and min(ys[i]-max(ob),min(un)-ys[j-1])<.9*q and y1-min(un)<.9*q and zeile(max(ob))!=zeile(min(un)):schnitt.append((i,j))   # zwei Stimmen verschiedener Zeilen genau uebereinander
        elif j-i>=.4*q and ob and un and y1-min(un)>1.8*q and min(ys[i]-max(ob),min(un)-ys[j-1])<.9*q and max(ob)-y0<.9*q and zeile(max(ob))!=zeile(min(un)):schnitt.append((i,j))
    aus=[];p=a
    for i,j in schnitt+[(z,z)]:
        if i-p>.8*q:aus.append((x0+(x1-x0)*(p/len(ys)),float(ys[p]) if p else y0,x0+(x1-x0)*(i/len(ys)),float(ys[i-1]) if i<len(ys) else y1,t))
        p=j
    return aus
LINIEN=[];STRICHE=[];KURVEN=[];KLEBT=[]
HILF=[];DBG=False
def naht(se,q,linien,koepfe,A,roh):
    """Taktstrich durch die Akkolade: Teilstuecke ueber die Luecke zwischen zwei Systemen verbinden, wenn dort Reste gedruckt sind"""
    se=sorted([tuple(s) for s in se],key=lambda s:s[1]);i=0;H,W=roh.shape
    def kopflos(s):x=(s[0]+s[2])/2;return not any(.45*A<abs(cx-x)<1.35*A and s[1]-.6*q<cy<s[3]+.6*q for cx,cy in koepfe)
    while i<len(se):
        a=se[i];x=(a[0]+a[2])/2;best=None
        for j,z in enumerate(se):
            u=(z[0]+z[2])/2;g=z[1]-a[3]
            if j!=i and abs(u-x)<.2*q and -.3*q<g<3.2*q and a[3]-a[1]>1.5*q and z[3]-z[1]>1.5*q and kopflos(a) and kopflos(z) and z[3]>a[3]:
                y0,y1=int(a[3]),int(z[1]);m=roh[y0:y1,max(0,int((x+u)/2)-int(.12*q)):int((x+u)/2)+int(.12*q)+1].max(1)>.13 if y1-y0>2 else np.ones(1)
                if m.mean()>.25 or g<.4*q:best=j if best is None or z[1]<se[best][1] else best
        if best is None:i+=1;continue
        z=se[best];l1,l2=a[3]-a[1],z[3]-z[1];xm=(x*l1+(z[0]+z[2])/2*l2)/(l1+l2);se[i]=(xm,a[1],xm,z[3],(a[4]+z[4])/2);se.pop(best);i-=best<i
    return se
def buendig(linien,se,q,roh):
    """Notenlinien liegen innerhalb der Akkolade: sie beginnen und enden genau an deren Aussenstrichen"""
    H,W=roh.shape;aus=[];senk=[((s[0]+s[2])/2,s[1],s[3],s[4]) for s in se if s[0] in TAKT]
    def an(x,ys,rechts=1.1):
        c=[s for s in senk if -1.1*q<s[0]-x<rechts*q and s[1]<ys[0]+.5*q and s[2]>ys[-1]-.5*q];return min(c,key=lambda s:abs(s[0]-x)) if c else None
    for x0,x1,ys,w in linien:
        a,z=an(x0,ys,2.),an(x1,ys);n0,n1=x0,x1
        if a:n0=a[0]-a[3]/2
        if z:
            n1=z[0]+z[3]/2;p=roh[int(ys[0]):int(ys[-1]),min(W-1,int(z[0]+.15*q)):min(W,int(max(x1,z[0])+.9*q))]>.4;d=np.flatnonzero(p.mean(0)>.75) if p.size else []
            if len(d):n1=int(z[0]+.15*q)+int(d[-1])+1                # dicker Schlussstrich dahinter
        aus.append((n0,n1,ys,w))
    # ohne eigenen Strich: wie die Nachbarn derselben Akkolade
    for i,(x0,x1,ys,w) in enumerate(aus):
        for j in(i-1,i+1):
            if 0<=j<len(aus) and any(s[1]<min(ys[-1],aus[j][2][-1])+.6*q and s[2]>max(ys[0],aus[j][2][0])-.6*q for s in senk):
                if an(linien[i][0],ys) is None and abs(aus[j][0]-x0)<1.1*q:x0=aus[j][0]
                if an(linien[i][1],ys) is None and abs(aus[j][1]-x1)<1.1*q:x1=aus[j][1]
        aus[i]=(x0,x1,ys,w)
    # laeuft eine Zeile ueber den letzten Taktstrich hinaus (Schatten am Blattrand), die Nachbarzeile endet aber dort und dahinter steht nichts: auch hier enden
    for i,(x0,x1,ys,w) in enumerate(aus):
        for j in(i-1,i+1):
            if not 0<=j<len(aus) or not 1.1*q<=x1-aus[j][1]<6*q or max(ys[0],aus[j][2][0])-min(ys[-1],aus[j][2][-1])>16*q:continue
            z=an(aus[j][1],ys,.6)
            if z is None or an(aus[j][1],aus[j][2],.6) is None:continue
            l,r=int(z[0]+z[3]/2+.25*q),min(W,int(x1)+1);frei=np.concatenate([roh[int(u+.2*q):int(v-.2*q)+1,l:r].ravel() for u,v in zip(ys,ys[1:])])
            if frei.size and (frei>.3).mean()<.02:x1=z[0]+z[3]/2;aus[i]=(x0,x1,ys,w);break
    return aus
def ohne_klammer(se,q,linien,roh):
    """Geschweifte Klammern links vom Systemstrich sind keine geraden Striche; steht der Systemstrich selbst nur blass da, tritt er an ihre Stelle"""
    mx=lambda s:(s[0]+s[2])/2.;V=roh>.06;aus=[];neu=[]
    for s in se:
        L=s[3]-s[1];x=mx(s)
        if L<1.2*q or not any(-2.5*q<x-x0<1.2*q and s[3]>v[0]-3*q and s[1]<v[-1]+3*q for x0,_,v,_ in linien):aus.append(s);continue
        if any(.35*q<mx(t)-x<2.4*q and t[3]-t[1]>4.5*q and t[3]-t[1]>=L-q and min(s[3],t[3])-max(s[1],t[1])>.7*L for t in se):continue
        r=(0,0)
        if L>6*q:                    # laenger als ein Notenschluessel
            for c in range(int(x+.35*q),min(int(x+2.4*q),V.shape[1]-2)):r=max(r,(V[int(s[1]):int(s[3]),c-1:c+2].any(1).mean(),c))
        if r[0]>.75:neu.append((r[1],s[1],r[1],s[3],s[4]))
        else:aus.append(s)
    return aus+neu
def vor_text(s,q,D,linien,koepfe):
    """Hals endet vor dem Liedtext: Luecke im Druck ausserhalb des Systems, dahinter Buchstaben auf beiden Seiten"""
    x0,y0,x1,y1,t=s;x=int(round((x0+x1)/2));H,W=D.shape;L=[v for a,z,v,_ in linien if a-3*q<x<z+3*q]
    nah=[cy for cx,cy in koepfe if abs(cx-x)<1.4*q and y0-q<cy<y1+q]
    if not L or not nah or not 2*q<x<W-2*q:return s
    for ri in(1,-1):
        ko=max(nah) if ri>0 else min(nah);en=y1 if ri>0 else y0
        if ri*(en-ko)<1.5*q:continue
        ys=np.arange(int(ko+ri*1.2*q),int(en)+ri,ri);ys=ys[(ys>=0)&(ys<H)];r=max(2,int(.09*q));tinte=D[ys][:,x-r:x+r+1].max(1)>.35;leer=0
        for j,(y,v) in enumerate(zip(ys,tinte)):
            leer=0 if v else leer+1
            # ohne Luecke in einen Buchstaben hinein (h, b, l unter dem Hals): deutlich laenger als eine Oktave, kein Balken am Ende, beidseits Schrift
            if ri*(y-ko)>3.5*q and ri*(en-ko)>3.8*q and not any(o[0]-.3*q<y<o[-1]+.3*q for o in L) and not any(l_-.4*q<x<r_+.4*q and abs((oo_(x)+uu_(x))/2-en)<1.2*q for l_,r_,oo_,uu_ in BALKEN):
                F=D[min(int(y),int(en)-1 if ri>0 else int(y)):int(en)+1] if ri>0 else D[int(en):int(y)+1]
                S_=[(F[:,u]>.35).any(1).mean() for u in(slice(int(x-1.3*q),int(x-.25*q)),slice(int(x+.25*q),int(x+1.3*q)))] if F.shape[0]>.2*q else [0,0]
                if (min(S_)>.45 or ri*(en-ko)>4.4*q and max(S_)>.45) and (F[:,int(x-1.3*q):int(x+1.3*q)]>.35).mean(1).max()<.75:return (x0,y0,x1,float(y),t) if ri>0 else (x0,float(y),x1,y1,t)
            if leer<max(3,.13*q) or any(o[0]-.6*q<y<o[-1]+.6*q for o in L):continue
            a,b=sorted((int(y),int(en)));F=D[a:b+1]
            if b-a<.25*q or b-a>2.5*q:break
            li,re=[(F[:,u]>.35).any(1).mean() for u in(slice(int(x-1.3*q),int(x-.25*q)),slice(int(x+.25*q),int(x+1.3*q)))]
            if (F[:,int(x-1.3*q):int(x+1.3*q)]>.35).mean(1).max()>.75:break                      # Balken, kein Text
            if any(z.shape[1]>q and (z>.35).mean(1).max()>.85 for z in(F[:,max(0,int(x-2.1*q)):int(x-.25*q)],F[:,int(x+.25*q):int(x+2.1*q)])):break      # Balkenende: Tinte nur auf einer Seite
            zu_=float(y-ri*leer);lang_=ri*(en-ko)>4.05*q and ri*(zu_-ko)>2.2*q and np.median(D[ys[j-leer+1:j+1]][:,x-r:x+r+1].max(1))<.1          # Buchstabe wie b oder l liegt genau unter dem Hals: nur eine Seite hat Tinte
            if min(li,re)>.45 or lang_ and max(li,re)>.4:
                zu=float(y-ri*leer);return (x0,y0,x1,zu,t) if ri>0 else (x0,zu,x1,y1,t)
            break
    return s
def ueber_balken(s,q,koepfe):
    """Hals endet am aeusseren Balken: was dahinter ohne Notenkopf weiterlaeuft, ist Durchschlag oder Schmutz"""
    x0,y0,x1,y1,t=s;x=(x0+x1)/2;nah=[cy for cx,cy in koepfe if abs(cx-x)<1.4*q and y0-.6*q<cy<y1+.6*q]
    if not nah:return s
    B=[(float(oo(x)),float(uu(x))) for l,r,oo,uu in BALKEN if l-.25*q<=x<=r+.25*q]
    u=[b for a,b in B if a>max(nah)+.8*q and a<y1];o=[a for a,b in B if b<min(nah)-.8*q and b>y0]
    if u and .12*q<y1-max(u)<3.2*q:y1=max(u)-.04*q
    if o and .12*q<min(o)-y0<3.2*q:y0=min(o)+.04*q
    return x0,y0,x1,y1,t
def teilen(linien,q,O):
    """Zwei Systeme nebeneinander (Coda, Schlussfassungen): wo ueber die ganze Hoehe mehrere Abstaende weit nichts gedruckt ist, endet die Notenzeile"""
    aus=[]
    for x0,x1,ys,w in linien:
        a=max(0,int(x0));f=O[max(0,int(ys[0]-.8*q)):int(ys[-1]+.8*q)+1,a:int(x1)+1]>.2
        voll=f.sum(0)>1;r=np.flatnonzero(np.diff(np.r_[0,(~voll).astype(int),0]));A=x0
        for s,e in zip(r[::2],r[1::2]):
            if e-s<3*q or s<4*q or e>len(voll)-4*q:continue
            if a+s-A>4*q:aus.append((A,int(a+s-1),ys,w))
            A=int(a+e)
        if x1-A>4*q:aus.append((A,x1,ys,w))
    return aus
def nur_gedruckt(linien,q,O):
    """Auf einer Seite mit sauber gedruckten Notenlinien: steht am Zeilenende (oder -anfang) statt der Linien nur Text, ist die Notenzeile dort zu Ende"""
    r=max(1,int(.08*q));B=int(q);M=[]
    for x0,x1,ys,w in linien:
        a=max(0,int(x0));n=(int(x1)+1-a)//B
        T=np.array([(O[max(0,int(y)-r):int(y)+r+1,a:a+n*B].max(0)>.3).reshape(n,B).mean(1) for y in ys]) if n else np.zeros((5,0))
        Z=np.mean([(O[int((u+v)/2-.25*q):int((u+v)/2+.25*q)+1,a:a+n*B]>.3).reshape(-1,n,B).mean((0,2)) for u,v in zip(ys,ys[1:])],0) if n else np.zeros(0)
        g=np.median(T,0) if n else np.zeros(0);M.append((np.array([np.median(g[max(0,i-1):i+2]) for i in range(n)]),Z,a,n))      # je Fenster: bedruckter Anteil der Linien, Tinte dazwischen
    alle=np.concatenate([m[0] for m in M]) if M else np.zeros(0)
    if not len(alle) or (alle>.9).mean()<.7:return linien              # zerrissener Druck: kein Massstab
    aus=[];links=float(np.median([l[0] for l in linien]));rechts=float(np.median([l[1] for l in linien]))
    for (x0,x1,ys,w),(g,Z,a,n) in zip(linien,M):
        leer=g<.7;v=next((i for i in range(n) if not leer[i]),n);h=next((i for i in range(n) if not leer[n-1-i]),n)
        text=lambda k,buendig=False:k.stop-k.start>=(15 if buendig else 4) and Z[k].mean()>.05      # wo die anderen Zeilen auch enden, ist eher der Druck blass
        if v==n:
            if n and text(slice(0,n)):continue                         # gar keine Notenzeile
            aus.append((x0,x1,ys,w));continue
        if h and text(slice(n-h,n),abs(x1-rechts)<2*q):x1=a+(n-h)*B
        if v and text(slice(0,v),abs(x0-links)<2*q):x0=a+v*B
        if x1-x0>4*q:aus.append((x0,x1,ys,w))
    return aus
def glaetten(b,q,linien,schutz,dick=None,roh=None,vorlage=None):
    """vorlage: Tinte 0..1 der unbehandelten Seite, nur fuer die Griffbilder"""
    if vorlage is not None:linien=nur_gedruckt(teilen(linien,q,vorlage),q,vorlage)
    LINIEN[:]=linien
    import hohl as Z,griff,griffmarken
    GRIFF_ALT.clear();ERG.clear()
    Z.GRAUHALS.clear();neu_=False;KURVEN.clear();FORMEN.clear();BALKEN.clear();HOHL.clear();roh=b.copy() if roh is None else roh.copy();gb=griff.finde(vorlage,q) if vorlage is not None else [];gb_alt=[]
    if vorlage is not None:
        import griffakkord;griffakkord.nachbessern(vorlage,q,gb)                # unsichere Griffbilder mit Akkordname und Bibliothek pruefen
    gm_=griffmarken.seite(vorlage,gb,q) if vorlage is not None else []       # x und o ueber den Griffbildern
    if gm_:
        vorlage=vorlage.copy();schutz=schutz.copy();dick=dick.copy() if dick is not None else None
        for t in gm_:
            m=griffmarken.maske(t,q,b.shape);b[m]=0;roh[m]=0;vorlage[m]=0;schutz[m]=False
            if dick is not None:dick[m]=False
    import griffkreise;gk_=griffkreise.finde(vorlage,q,gb,gm_)              # Ringe, die griffmarken nicht nimmt, aber im Druck ein Loch haben
    if gk_:b,roh,vorlage,schutz,dick=griffkreise.raeumen(gk_,b,roh,vorlage,schutz,dick)
    for g in gb:                                                     # Griffbilder aus der Seite nehmen, am Ende als Ganzes wieder einsetzen
        x0,y0,x1,y1=[max(0,v) for v in g['kasten']];fl=(slice(y0,y1),slice(x0,x1));gb_alt.append((fl,b[fl].copy()));b[fl]=0;roh[fl]=0;vorlage=vorlage.copy();vorlage[fl]=0;schutz=schutz.copy();schutz[fl]=False
        if dick is not None:dick=dick.copy();dick[fl]=False
    for g in gb:                                                     # Barre-Bogen ueber dem Gitter und Lagenangabe gehoeren dazu
        for x0,y0,x1,y1 in g.get('kaesten',[])[1:]:
            fl=(slice(max(0,y0),y1),slice(max(0,x0),x1));b[fl]=0;roh[fl]=0;vorlage=vorlage.copy();vorlage[fl]=0;schutz=schutz.copy();schutz[fl]=False
            if dick is not None:dick=dick.copy();dick[fl]=False
    b0_=b.copy()
    import ziffern;TAKTZ[:]=ziffern.finde(vorlage,q,linien,DICKE[0]/q) if vorlage is not None else [];zi_=[]
    if TAKTZ:ziffern.einpassen(vorlage,q,linien,DICKE[0]/q,TAKTZ)
    if vorlage is not None:                                          # C und durchgestrichenes C: sonst wird aus der Kugel eine Achtelpause
        import ctakt;TAKTZ.extend([t for t in ctakt.finde(vorlage,q,linien,DICKE[0]/q) if not any(o['x0']-.5*q<t['x1'] and t['x0']<o['x1']+.5*q and o['y0']<t['y1'] and t['y0']<o['y1'] for o in TAKTZ)])
    for t in TAKTZ:                                                  # Taktangaben bleiben Druck: ihre Rundungen saehen sonst wie hohle Koepfe aus (3/4 wurde 8/4)
        fl=(slice(max(0,int(t['y0'])),int(t['y1'])+1),slice(max(0,int(t['x0'])),int(t['x1'])+1));zi_.append((fl,b[fl].copy()));b[fl]=0;schutz=schutz.copy();schutz[fl]=False
        if dick is not None:dick=dick.copy();dick[fl]=False
    import arpeggio;ar_=arpeggio.finde(b,q,linien)
    if ar_:                                                          # Wellenlinie vor Akkorden bleibt Druck: sonst Hals und hohler Kopf
        m=arpeggio.maske(ar_,b.shape,q)
        x_=np.where(m,b,0.);zi_.append(((slice(0,b.shape[0]),slice(0,b.shape[1])),x_));b[m]=0;roh[m]=0;vorlage=vorlage.copy() if vorlage is not None else None;schutz=schutz.copy();schutz[m]=False
        if vorlage is not None:vorlage[m]=0
        if dick is not None:dick=dick.copy();dick[m]=False
    import strichel;STRL=strichel.finde(b,q,linien)
    for L in STRL:                                                     # 8va - - -: gestrichelt lassen, sonst schliessen Bogen- und Linienschluss die Luecken
        for x0,x1,y,_ in L:
            f_=(slice(max(0,int(y-.3*q)),int(y+.3*q)+1),slice(max(0,int(x0-.12*q)),int(x1+.12*q)+1));b[f_]=0;roh[f_]=0;schutz=schutz.copy();schutz[f_]=False
            if dick is not None:dick=dick.copy();dick[f_]=False
    import kreuz;kr=kreuz.alle(vorlage,q,linien,koepfe(b,q)[0],DICKE[0]/q) if vorlage is not None else [];VORZ.clear();vorzeichnung(kr,linien,q);kr_=[z for z in kr if z['sicher']]
    for z in kr:                                                     # Kreuze ebenso: als Ganzes erkannt, unklare bleiben Druck und werden gemeldet
        h,w=z['p']['vh']*q/2+.1*q,z['p']['bw']*q/2+.1*q
        if z['sicher'] or z['guete']>.6:VORZ.append([z['x']-w,z['y']-h,2*w,2*h,'kreuz' if z['sicher'] else 'zeichen',z['guete']])
        if z['sicher']:
            m=kreuz.maske(z,q,b.shape);b[m]=0;roh[m]=0;schutz=schutz.copy();schutz[m]=False
            if dick is not None:dick=dick.copy();dick[m]=False
    import bee;ko0=koepfe(b,q)[0];be=bee.finde(vorlage,b,q,linien,ko0,kr_) if vorlage is not None else [];be_=[z for z in be if z['sicher']]
    for z in be:
        if z['sicher'] or z['guete']>.55:p_=z['p'];VORZ.append([z['x']-.2*q,z['y']-p_['st']*q,(p_['bx']+.3)*q,(p_['st']+p_['fu']+.1)*q,'kreuz' if z['sicher'] else 'zeichen',z['guete']])
        if z['sicher']:
            m=bee.maske(z,q,b.shape);b[m]=0;roh[m]=0;schutz=schutz.copy();schutz[m]=False
            if dick is not None:dick=dick.copy();dick[m]=False
    import doppel;dk=doppel.finde(b,q,linien,koepfe(b,q)[0],kr_+be_) if vorlage is not None else []
    for z in dk:
        VORZ.append([z['mx']-.6*q,z['y']-.6*q,1.2*q,1.2*q,'kreuz' if z['sicher'] else 'zeichen',z['guete']])
        if z['sicher']:
            m=doppel.maske(z,q,b.shape);b[m]=0;roh[m]=0;schutz=schutz.copy();schutz[m]=False
            if dick is not None:dick=dick.copy();dick[m]=False
    UNKLAR[:]=[(z['x']-max(z['p']['bw']/2+.1,.72)*q,z['y']-z['p']['vh']*q/2-.1*q,z['x']+max(z['p']['bw']/2+.1,.72)*q,z['y']+z['p']['vh']*q/2+.1*q) for z in kr if not z['sicher'] and z['guete']>.6]
    kr_=kr_+be_
    import schluessel;sc=[z for z in schluessel.finde(vorlage,q,linien,DICKE[0]/q)] if vorlage is not None else [];SCHL[:]=sc;sc=[z for z in sc if z['sicher']]
    for z in sc:                                                     # Schluessel: Notenschrift, wo sie den Druck deckt
        A_=np.vstack(schluessel.formen(z));o_,u_=A_.min(0),A_.max(0);VORZ.append([o_[0],o_[1],u_[0]-o_[0],u_[1]-o_[1],'kreuz',z['guete']]);tn_=taktnummer(b,schluessel.formen(z),o_,u_,q,linien);m=schluessel.maske(z,q,b.shape);m=(m|schluesselrest(b,m,o_,u_,q))&~tn_;b[m]=0;roh[m]=0;schutz=schutz.copy();schutz[m]=False
        if dick is not None:dick=dick.copy();dick[m]=False
    import vorzeichnung as VZ;vz=[z for z in VZ.finde(vorlage,q,linien,DICKE[0]/q,SCHL) if z['sicher']] if vorlage is not None and SCHL else [];TONART[:]=vz
    for z in vz:                                                     # Vorzeichnung am Zeilenanfang: als Ganzes gelesen, ersetzt dort die einzeln gefundenen Zeichen
        A_=np.vstack(VZ.formen(z));o_,u_=A_.min(0)-.25*q,A_.max(0)+.25*q;in_=lambda x,y:o_[0]<x<u_[0] and o_[1]<y<u_[1]
        kr_=[k_ for k_ in kr_ if not in_(k_['x'],k_['y'])];VORZ[:]=[v for v in VORZ if not in_(v[0]+v[2]/2,v[1]+v[3]/2)];UNKLAR[:]=[v for v in UNKLAR if not in_((v[0]+v[2])/2,(v[1]+v[3])/2)]
        for t_ in z['teile']:B_=np.vstack(VZ.formen(dict(teile=[t_])));a_,e_=B_.min(0),B_.max(0);VORZ.append([a_[0],a_[1],e_[0]-a_[0],e_[1]-a_[1],'kreuz',z['guete']])
        m=VZ.maske(z,q,b.shape)
        if z['art']=='be':                                           # gedruckter Strich laenger als in der Schrift: Spitze darueber mit wegnehmen
            for t_ in z['teile']:B_=np.vstack(VZ.formen(dict(teile=[t_])));a_=B_.min(0);m[max(0,int(a_[1]-.75*q)):int(a_[1])+1,max(0,int(a_[0]-.2*q)):int(a_[0]+.35*q)+1]=True
        vorlage=vorlage.copy();vorlage[m]=0;b[m]=0;roh[m]=0;schutz=schutz.copy();schutz[m]=False
        if dick is not None:dick=dick.copy();dick[m]=False
    import pausen;pa=pausen.finde(vorlage,q,linien,DICKE[0]/q) if vorlage is not None else []
    # erkannte Vorzeichen, Schluessel und Taktangaben gehen vor
    pa=[z for z in pa if not any(v[4]=='kreuz' and v[0]<z['x']+.5*q<v[0]+v[2] and v[1]<z['y']<v[1]+v[3] for v in VORZ) and not any(t['x0']-.5*q<z['x']+.5*q<t['x1']+.5*q and t['y0']<z['y']<t['y1'] for t in TAKTZ)];PAUSEN[:]=pa
    for z in pa:                                                     # Pausen: Notenschrift, wo sie den Druck deckt
        m=pausen.maske(z,q,b.shape);b[m]=0;roh[m]=0;schutz=schutz.copy();schutz[m]=False
        if dick is not None:dick=dick.copy();dick[m]=False
    import dynamik;dy=dynamik.finde(vorlage,q,linien,DICKE[0]/q) if vorlage is not None else []
    dy=[z for z in dy if not any(t['x0']<z['kasten'][2] and z['kasten'][0]<t['x1'] and t['y0']<z['kasten'][3] and z['kasten'][1]<t['y1'] for t in TAKTZ)];DYN[:]=dy
    for z in dy:                                                     # p, mf, ff ...: Notenschrift; vor der Kopfsuche, sonst gilt das m als Kopf
        m=dynamik.maske(z,q,b.shape);b[m]=0;roh[m]=0;schutz=schutz.copy();schutz[m]=False
        if dick is not None:dick=dick.copy();dick[m]=False
    k,F=koepfe(b,q);ko_=[]
    if F:k=[c for c in k if beidseits(b,c,q,F[0])<.44]      # Verdickung zwischen zwei Balken ist kein Kopf
    if F:KEINKOPF[:]=[c for c in k if balkenende(b,c,q,F[0]) and not any(1.5*F[0]<abs(o[0]-c[0])<3.6*F[0] and abs(o[1]-c[1])<.7*q for o in k) or pause(b,c,q,linien) or any((lambda P:P.min(0)[0]<c[0]<P.max(0)[0] and P.min(0)[1]<c[1]<P.max(0)[1])(np.vstack(schluessel.formen(z))) for z in SCHL)];k=[c for c in k if not any(c is o for o in KEINKOPF)]
    if k and vorlage is not None:                                      # innen deutlich heller als am Rand: hohler Kopf oder Balkenrest, nicht ausfuellen
        V_=np.clip(vorlage,0,1);w_=[1. if v<.87 and gesprenkelt(V_,*p,F,v) else v for p,v in zip(k,kerne(V_,k,F))];hell_=[p for p,v in zip(k,w_) if v<.87];k=[p for p,v in zip(k,w_) if v>=.87]
        ko_[:]=koernige(k,F,vorlage,q) if k else [];k=k+ko_;hell_=[h for h in hell_ if not any(((h[0]-c[0])/F[0])**2+((h[1]-c[1])/F[1])**2<1 for c in ko_)]      # als koernig geklaert
        VORZ.extend([x-F[0],y-F[1],2*F[0],2*F[1],'zeichen',.5] for x,y in hell_)
    if k and vorlage is not None:k=k+mittlere(k,F,vorlage,q)
    if F:p_=[c for c in k if pause(b,c,q,linien)];KEINKOPF.extend(p_);k=[c for c in k if not any(c is o for o in p_)]      # auch unter den aus dem Graubild ergaenzten
    if len(k)>45*max(1,len(linien)) or F and not .5*q<F[0]<.85*q:k,F=[],None      # Vorlage zu grob: Koepfe nicht anfassen
    if linien:k=[c for c in k if any(v[0]-9*q<c[1]<v[-1]+9*q for _,_,v,_ in linien)]      # weit ab von jedem System steht nur Text
    k=[c for c in k if not any(x0-.5*q<c[0]<x0+2.3*q and v[0]-.3*q<c[1]<v[-1]+.3*q for x0,_,v,_ in linien)]
    verb_=[c for c in k if any(a_=='voll' and np.hypot(c[0]-x_,c[1]-y_)<.35*q for x_,y_,a_ in VERBOTEN)];KEINKOPF.extend(verb_);k=[c for c in k if not any(c is o for o in verb_)]
    if k and vorlage is not None:                                    # zugelaufenes erstes b der Vorzeichnung: steht in den meisten Zeilen als erstes an derselben Stufe
        vo_=vorzeichenkopf(k,linien,q);KEINKOPF.extend(vo_);k=[c for c in k if not any(c is o for o in vo_)]
    zu_=[]                                                           # Halbe auf einer Linie mit fast zugelaufenem Loch sind keine vollen Koepfe
    if k and vorlage is not None:zu_,un_=Z.zugelaufen(vorlage,k,F,q,linien);KEINKOPF.extend(un_);k=[c for c in k if not any(c is o for o in zu_+un_)]
    if F and k and vorlage is not None:                                # blasse Rasterscans: Akkordnachbarn sicherer Koepfe am selben Hals
        import akkordkopf;k=k+akkordkopf.finde(np.clip(vorlage,0,1),q,DICKE[0],F,linien,k,KEINKOPF+zu_)
    sp=np.zeros(b.shape,np.uint8);se=senkrecht(b,q,k,F[0] if F else 0);kk,G=stichnoten(b,q,F,k,se) if F else ([],None)
    if len(kk):kk=[c for c in kk if not im_balken(b,c,q)]
    if not len(kk):kk,G=[],None
    zt=zeichen(b,q,2.2)
    def echt(s):
        x0,y0,x1,y1,t=s;ys=np.clip(np.arange(int(y0),int(y1)+1),0,b.shape[0]-1);xs=np.clip(np.round(np.interp(ys,[y0,y1],[x0,x1])).astype(int),0,b.shape[1]-1)
        return zt[ys,xs].mean()<.25 and any(a-3*q<x0<z+3*q and y1>v[0]-5*q and y0<v[-1]+5*q for a,z,v,_ in linien)      # nicht in Text, nur bei einem System
    se=[s for s in se if echt(s) and gerade(b,s,q)];md=float(np.median([s[4] for s in se])) if se else .12*q
    if F and ko_:                                                      # koernig und ausserhalb eines Systems: nur mit Hals oder Akkordnachbar (sonst das m von mf)
        im=lambda c:any(x0-q<c[0]<z+q and v[0]-.7*q<c[1]<v[-1]+.7*q for x0,z,v,_ in linien)
        k=[c for c in k if not any(c is o for o in ko_) or im(c) or am_hals(*c,F[0],q,se) or any(abs(c[0]-o[0])<.5*F[0] and .6*q<abs(c[1]-o[1])<1.8*q for o in k if o is not c)]
    if F:se=[bis_kopf(s,k,F[0],q) for s in se];se+=Z.hals_suchen(b,q,k,F[0],se,md)
    if F and k:                                                      # ausserhalb der Systeme gehoert zu einem gefuellten Kopf ein Hals, sonst ist es ein Stueck Buchstabe
        nah_=[any(x0-q<c[0]<x1+q and v[0]-1.3*q<c[1]<v[-1]+1.3*q for x0,x1,v,_ in linien) for c in k];mit=[n_ or am_hals(*c,F[0],q,se) for c,n_ in zip(k,nah_)];los=True
        while los:
            los=False
            for i,c in enumerate(k):
                if not mit[i] and any(mit[j] and abs(c[0]-d[0])<2.2*F[0] and abs(c[1]-d[1])<1.3*q for j,d in enumerate(k)):mit[i]=los=True
        LOSE[:]=[c for c,m_ in zip(k,mit) if not m_];k=[c for c,m_ in zip(k,mit) if m_]
    se+=Z.systemstriche(b,q,linien,se,md);se=ohne_klammer(se,q,linien,roh)
    roh_=roh.copy() if zi_ else roh
    for fl,_ in zi_[:len(TAKTZ)]:roh_[fl]=0
    ho=Z.hohle(roh_,q,F,se,linien,k) if F else []
    if zu_:
        zu_=[c for c in zu_ if not any(np.hypot(c[0]-o[0],c[1]-o[1])<.5*q for h in ho for o in h[1])];mh_=[c for c in zu_ if Z.hals_passt(c,F[0],q,se)];KEINKOPF.extend(c for c in zu_ if not any(c is o for o in mh_))
        j=next((j for j,h in enumerate(ho) if h[2]=='halbe'),None);DBG and print('zugelaufen',mh_)
        if mh_:
            if j is None:ho.append(((*F,.80*F[0],.42*F[1],F[2]-.08),mh_,'halbe'))
            else:ho[j]=(ho[j][0],list(ho[j][1])+mh_,'halbe')
    if F and vorlage is not None and not any(h[2]=='halbe' for h in ho):n_=len(ho);ho=ho+Z.aus_grau(vorlage,q,F,se,linien,k,[z for h in ho for z in h[1]]);neu_=len(ho)>n_
    HALSREST=[]
    if F and vorlage is not None:                                    # blasse Halbe, deren Hals nur in Druckresten dasteht: Kopf und Hals belegen sich gegenseitig
        import halsrest;sm_=np.zeros(b.shape,bool)
        for x0,y0,w_,h_,*_ in VORZ:sm_[max(0,int(y0)):max(0,int(y0+h_)),max(0,int(x0)):max(0,int(x0+w_))]=True
        for t_ in TAKTZ:sm_[max(0,int(t_['y0'])):int(t_['y1'])+1,max(0,int(t_['x0'])):int(t_['x1'])+1]=True
        for z_ in DYN:x0,y0,x1,y1=z_['kasten'];sm_[max(0,int(y0)):int(y1)+1,max(0,int(x0)):int(x1)+1]=True
        nk_,rs_,P_=halsrest.finde(vorlage,q,F,linien,se,[c for h in ho if h[2]=='halbe' for c in h[1]],list(k)+[c for h in ho if h[2]!='halbe' for c in h[1]],sm_)
        if nk_:
            j=next((j for j,h in enumerate(ho) if h[2]=='halbe'),None)
            if j is None:ho.append((P_,nk_,'halbe'))
            else:ho[j]=(ho[j][0],list(ho[j][1])+nk_,'halbe')
        HALSREST[:]=rs_
    if ho and vorlage is not None:
        for j,(P,ks,a_) in enumerate(ho):
            if a_=='halbe' and (len(ks)>=3 or neu_):ho[j]=(P,ks+Z.blasse(vorlage,q,P,a_,ks,se,linien,k,[z for i_,h in enumerate(ho) if i_!=j for z in h[1]],F,zeig=HOHL),a_)
    ho=[(P,[c for c in ks if not balkenspalt(roh,c,q,linien) and not zwischenraum(roh,c,q,linien)],a) for P,ks,a in ho];ho=[h for h in ho if h[1]]
    if F and vorlage is not None:                                    # erst nach den Pruefungen: Terzakkorde aus hohlen Koepfen ergaenzen
        for j,(P,ks,a_) in enumerate(ho):AKK_=Z.im_akkord(vorlage,q,P,ks,linien,k,[z for i_,h in enumerate(ho) if i_!=j for z in h[1]],F[0],F[1]);AKK_=[c for c in AKK_ if not balkenspalt(roh,c,q,linien) and not zwischenraum(roh,c,q,linien)];ho[j]=(P,ks+AKK_,a_);DBG and print('akkord',a_,AKK_)
        alle_=[o for h in ho for o in h[1]]+list(k)
        for j,(P,ks,a_) in enumerate(ho):
            if a_=='halbe':
                weg_=[c for c in ks if Z.durchlaufend(c,P[0],q,se,alle_,linien)]
                if weg_:print('taktstrich statt hals',[(int(c[0]),int(c[1])) for c in weg_],file=sys.stderr,flush=True);ho[j]=(P,[c for c in ks if c not in weg_],a_)
    ho=[(P,[c for c in ks if not any(t['x0']<c[0]<t['x1'] and t['y0']<c[1]<t['y1'] for t in TAKTZ)],a) for P,ks,a in ho];ho=[h for h in ho if h[1]]
    ho=[(P,[c for c in ks if not any(a_=='hohl' and np.hypot(c[0]-x_,c[1]-y_)<.35*q for x_,y_,a_ in VERBOTEN)],a) for P,ks,a in ho];ho=[h for h in ho if h[1]]
    hk=[z for P,ks,_ in ho for z in ks];halbe=[z for P,ks,a in ho if a=='halbe' for z in ks]
    if halbe:se=[bis_kopf(s,halbe,F[0],q) for s in se]
    bl_=(0,0,0)
    druck_=roh.copy()
    if F and vorlage is not None:                                    # blasse Haelse und Taktstriche aus dem Original
        import blasse;se,*bl_=blasse.haelse(vorlage,q,list(k)+halbe,F[0],se,linien,cv2.dilate((roh>.15).astype(np.uint8),np.ones((9,9),np.uint8))==0,md)
        for x,ya,yz in blasse.SPUR:roh[max(0,int(ya)):int(yz)+1,max(0,int(round(x))-1):int(round(x))+2]=1.
    for x_,o_,u_ in {(g[0],g[1],g[3]) for g in Z.GRAUHALS}:          # Hals einer Halben, der nur im Graubild zu sehen ist
        if not any(abs((s[0]+s[2])/2-x_)<.4*q and min(s[3],u_)-max(s[1],o_)>.5*(u_-o_) for s in se):se.append((x_,o_,x_,u_,md))
    for x_,o_,u_ in HALSREST:                                        # erst hier: was die anderen Schritte ganz gefunden haben, bleibt; Bruchstuecke ersetzt ein Strich
        nah_=[s for s in se if abs((s[0]+s[2])/2-x_)<.3*q and min(s[3],u_)>max(s[1],o_)]
        if any(min(s[3],u_)-max(s[1],o_)>.85*(u_-o_) for s in nah_):continue
        se=[s for s in se if not(any(s is t for t in nah_) and s[1]>o_-.3*q and s[3]<u_+.3*q)]+[(x_,o_,x_,u_,md)];roh[max(0,int(o_)):int(u_)+1,max(0,int(round(x_))-1):int(round(x_))+2]=1.
    # Striche der Kreuze sind keine Haelse
    se=[s for s in se if not any(abs((s[0]+s[2])/2-z['x'])<.5*q and s[1]>z['y']-2.5*q and s[3]<z['y']+1.9*q for z in kr_+[z for z in kr if z['guete']>.6])]
    pu=Z.punkte(b,q,k+hk,linien,vorlage)
    for x0,y0,x1,y1,t in se:cv2.line(sp,(int(round(x0)),int(y0)),(int(round(x1)),int(y1)),1,int(t)+3)
    for kl,FF in((k,F),(kk,G)):
        for cx,cy in kl:cv2.fillPoly(sp,[ell(cx,cy,*FF,1.06).astype(np.int32)],1)
    ohne=schutz.copy()
    for P,ks,_ in ho:
        hm=np.zeros(b.shape,np.uint8)
        for cx,cy in ks:cv2.fillPoly(sp,[ell(cx,cy,*P[:3],1.06).astype(np.int32)],1);cv2.fillPoly(hm,[ell(cx,cy,*P[:3],1.7).astype(np.int32)],1)
        ohne&=hm==0
    import wortzone;wz=wortzone.finde(vorlage,q,linien,sp>0) if vorlage is not None else np.zeros(b.shape,bool)      # in Woertern keine Boegen suchen
    WORT[:]=[wz];KOPF[:]=[list(k),F]
    sperre=(sp>0)|ohne|wz|zeichen(b,q)|(dicht(b,q) if dick is None else dick);sb_=(sp>0)|ohne|wz|zeichen(b,q);na=0
    import hilfslinien;r_=F[0] if F else .66*q;hl_l,hl_t=hilfslinien.finde(roh,q,linien,[(cx,cy,next((max(r_,P[0]) for P,ks,a_ in ho if a_=='ganze' for u,v in ks if abs(u-cx)<2 and abs(v-cy)<2),r_)) for cx,cy in list(k)+list(hk)],r_);hilfslinien.weg(b,hl_l,hl_t,q,sp>0)
    HILF[:]=hilfslinien.formen(hl_l,hl_t);FORMEN.extend([p] for p in HILF)
    if vorlage is not None:                                          # Boegen flach auf einer Notenlinie zuerst: Stuecke davon wuerden sonst einzeln gezeichnet
        import anlieger;import halte;ha=[h[:3] for h in halte.finde(vorlage,q,linien,list(k)+list(hk),F[0],(sp==0)&~wz)] if F else [];an=ha+[r for r in anlieger.finde(vorlage,q,linien,DICKE[0],(sp==0)&~wz) if not any(min(r[0][-1],h[0][-1])-max(r[0][0],h[0][0])>.4*(r[0][-1]-r[0][0]) and abs(np.median(r[1])-np.median(h[1]))<.6*q for h in ha)];an=halte.auslaufen(an,vorlage,linien,q,(sp==0)&~wz);anlieger.weg(b,(sp>0)|ohne,an,q,linien);na=len(an)
        bogen_={len(FORMEN)+j for j in range(len(an))}
        for X_,Y_,D_ in an:FORMEN.append([np.concatenate([np.stack([X_,Y_-D_/2],1),np.stack([X_,Y_+D_/2],1)[::-1]])])
    for fl,x in zi_:b[fl]=np.maximum(b[fl],x)                         # ab hier wieder da, damit durchlaufende Boegen nicht abreissen
    nl=Z.baender(b,roh,q,linien,sb_);fm=np.zeros(b.shape,np.uint8)
    for f in FORMEN:cv2.fillPoly(fm,[f[0].astype(np.int32)],1)
    # weit ab von jedem System steht nur Text: Querstriche grosser Titelbuchstaben sind keine Boegen
    if linien:
        fern=np.ones(b.shape[0],bool)
        for x0,x1,v,_ in linien:fern[max(0,int(v[0]-9*q)):max(0,int(v[-1]+9*q))]=False
        sperre=sperre|fern[:,None]
    bogen_={id(FORMEN[i]) for i in bogen_} if vorlage is not None else set()
    KURVEN[:]=[c for c in KURVEN if wz[np.clip(np.round(c[1]).astype(int),0,wz.shape[0]-1),np.clip(np.round(c[0]).astype(int),0,wz.shape[1]-1)].mean()<.5]
    n=boegen(b,q,linien,sperre|(cv2.dilate(fm,np.ones((5,5),np.uint8))>0),[g['kasten'] for g in gb])
    bogen_|={id(FORMEN[c[3]]) for c in KURVEN};vor_={id(f) for f in FORMEN}
    import kurven,haar;nk,nv=kurven.verlaengern(b,haar.blass(roh,vorlage,q) if vorlage is not None else roh,q,linien,KURVEN,(sp>0)|ohne,FORMEN,flaeche,list(k)+list(hk),F)
    if vorlage is not None:                                          # Stuecke eines langen flachen Bogens zu einer Kurve
        import flachbogen,anlieger;kand=[]
        for i,f in enumerate(FORMEN):
            if id(f) in bogen_ or id(f) not in vor_:p=f[0];h=len(p)//2;o_,u_=p[:h],p[h:][::-1];kand.append((o_[:,0],(o_[:,1]+u_[:,1])/2,u_[:,1]-o_[:,1],i))
        fb=flachbogen.schliessen(vorlage,q,linien,DICKE[0],kand,list(k)+list(hk),F);alt_={i for *_,e in fb for i in e}
        if fb:
            m_=np.zeros(b.shape,np.uint8)
            for i in alt_:cv2.fillPoly(m_,[np.round(FORMEN[i][0]).astype(np.int32)],1)
            b[(cv2.dilate(m_,np.ones((3,3),np.uint8))>0)&~((sp>0)|ohne)]=0
            FORMEN[:]=[f for i,f in enumerate(FORMEN) if i not in alt_];anlieger.weg(b,(sp>0)|ohne,[c[:3] for c in fb],q,linien)
            for X_,Y_,D_,_ in fb:
                j=np.r_[0:len(X_)-1:2,len(X_)-1];X_,Y_,D_=X_[j],Y_[j],D_[j];flaeche(b,np.concatenate([np.stack([X_,Y_-D_/2],1),np.stack([X_,Y_+D_/2],1)[::-1]]))
    schaerfen(b);kopf=np.zeros(b.shape,np.uint8)
    for kl,FF in((k,F),(kk,G)):
        for cx,cy in kl:cv2.fillPoly(kopf,[ell(cx,cy,*FF,1.1).astype(np.int32)],1)
    nh=0
    if F and vorlage is not None:                                    # hauchduenne Spuren gedruckter Haelse an Koepfen, die sonst keinen haetten
        import halsspur
        for x_,o_,u_,*_ in halsspur.finde(vorlage,q,ohne_hals(se,list(k),F[0],q,linien),F[0],linien,k):
            if any(abs((s[0]+s[2])/2-x_)<.3*q and min(s[3],u_)-max(s[1],o_)>.5*q for s in se):continue
            se=se+[(x_,o_,x_,u_,md)];roh[max(0,int(o_)):int(u_)+1,max(0,int(round(x_))-1):int(round(x_))+2]=1.;nh+=1
    if F and vorlage is not None:
        import halsspur
        for x_,o_,u_ in halsspur.knoten(vorlage,q,k,F[0],linien,se):
            se=[s for s in se if not(abs((s[0]+s[2])/2-x_)<.4*q and s[1]>o_-.5*q and s[3]<u_+.5*q)]+[(x_,o_,x_,u_,md)];roh[max(0,int(o_)):int(u_)+1,max(0,int(round(x_))-1):int(round(x_))+2]=1.;nh+=1;ERG.append([x_-3,o_,6,u_-o_,'ergaenzt',(u_-o_)/q])
    if F:se=balken_ohne_haelse(se,list(k),F[0],q,linien,roh,md)
    A_=F[0] if F else .66*q;ak_=list(k)+list(hk)+list(kk);se=naht(se,q,linien,ak_,F[0] if F else .66*q,roh);TAKT.clear();se=[taktstrich(lot(s,q),q,linien,list(k)+list(hk)+list(kk),F[0] if F else .66*q) for s in se];ak=list(k)+list(hk)+list(kk);se=[u for s in se for u in ([s] if (s[0] in TAKT) else kuerzen(s,roh,q,ak,F[0] if F else .66*q))];gr_=[(k,F),(kk,G)]+[(ks,P) for P,ks,_ in ho];se=[s if s[0] in TAKT else an_kopf(s,q,gr_,b,[z for z in se if z[0] not in TAKT]) for s in se];se=auf_tinte(se,q,vorlage,gr_,A_,b) if vorlage is not None else se;ak=list(k)+list(hk)+list(kk);nb=balken(b,q,kopf>0,[s for s in se if s[0] not in TAKT and any(.45*A_<abs(cx-(s[0]+s[2])/2)<1.4*A_ and s[1]-.9*q<cy<s[3]+.9*q for cx,cy in ak)],ak,linien,vorlage);nb+=auf_linie(b,vorlage,q,linien,se,ak,A_,md);KONTR[:]=kontrast_(vorlage,q,linien) if vorlage is not None else [None,None];se=balkenhaelse(se,q,list(k),A_,md,roh);se=bis_oktave(se,list(k),F[0],q,linien,roh) if F else se;nzb=zweitbalken(b,q,se,A_);se=taktluecken(se,q,linien,ak_,A_);nz=zwickel(b,q,((k,F),(kk,G)),se,linien,ohne);se=[s if s[0] in TAKT else in_balken(am_balken(s,q),q) for s in se];se=[s if s[0] in TAKT else enden(s,q,roh) for s in se];se,nh,hl=halslaengen(se,q,gr_,roh);se=[s if s[0] in TAKT else fortsetzen(s,q,roh,ak,A_) for s in se];se=[s if s[0] in TAKT else vor_text(s,q,vorlage,linien,ak) for s in se] if vorlage is not None else se;se=[s if s[0] in TAKT else ueber_balken(s,q,ak) for s in se];LINIEN[:]=buendig(linien,se,q,roh);STRICHE[:]=[(*s,s[0] in TAKT) for s in se]
    if vorlage is not None:se=getrennt(se,q,linien,vorlage)
    se=doppelte(se,q,roh)
    def lose(s):
        """kurzer Strich ohne Kopf und ohne Balken: Teil eines unerkannten Vorzeichens oder einer Ziffer, bleibt Druck"""
        x=(s[0]+s[2])/2
        if tuple(s[:4]) in KP:return True
        if s[0] not in TAKT and vorlage is not None and (wellig(s,vorlage,q) or echo(s,vorlage,q)):return True
        return s[0] not in TAKT and s[3]-s[1]<3.2*q and not any(abs(cx-x)<1.45*A_ and s[1]-.9*q<cy<s[3]+.9*q for cx,cy in ak) and not any(l_-.4*q<x<r_+.4*q and s[1]<uu_(x)+.5*q and s[3]>oo_(x)-.5*q for l_,r_,oo_,uu_ in BALKEN)
    if vorlage is not None and F:                                    # Ober- und Unterstimme in einer Spalte: jeder Hals nur an seinen Koepfen
        import zweistimmig;se,ZWEI[0]=zweistimmig.trennen(se,q,ak,F,vorlage,TAKT)
    OHNEH[:]=ohne_hals(se,k,A_,q,linien) if F else [];ERG.extend([cx-A_,cy-.5*q,2*A_,q,'hals',1] for cx,cy in OHNEH if not any(e_[4]=='hals' and abs(e_[0]+e_[2]/2-cx)<q and abs(e_[1]+e_[3]/2-cy)<1.2*q for e_ in ERG))
    if vorlage is not None:se=[ueber_weiss(s,ak,A_,q,vorlage) if s[0] not in TAKT else s for s in se]
    KP=kreuzpaar(se,vorlage,q) if vorlage is not None else set()
    lo_=[s for s in se if lose(s)]
    if lo_:
        se=[s for s in se if not lose(s)];STRICHE[:]=[t_ for t_ in STRICHE if not any(t_[:4]==tuple(s[:4]) for s in lo_)]
        for s in lo_:                                                # das Druckbild wieder einsetzen, wo Zwischenschritte es veraendert haben
            r_=.4 if vorlage is not None and wellig(s,vorlage,q) else .2;f_=(slice(max(0,int(s[1]-r_*q)),int(s[3]+r_*q)+1),slice(max(0,int((s[0]+s[2])/2-r_*q)),int((s[0]+s[2])/2+r_*q)+1));b[f_]=np.maximum(b[f_],(druck_ if echo(s,vorlage,q) else roh)[f_])
    FAHNEN.clear();aus_=set()
    if vorlage is not None and F and linien:                         # Faehnchen aus der Notenschrift; erst hier stehen die Haelse fest
        import faehnchen;H_=[];nr_=[]
        for i,s in enumerate(se):
            if s[0] in TAKT:continue
            x,y0,y1=(s[0]+s[2])/2,s[1],s[3]
            unten=any(.45*F[0]<x-cx<1.4*F[0] and abs(cy-y1)<.9*q for cx,cy in ak)      # Kopf links unten: Hals nach oben
            oben=any(.45*F[0]<cx-x<1.4*F[0] and abs(cy-y0)<.9*q for cx,cy in ak)       # Kopf rechts oben: Hals nach unten
            if unten==oben:continue
            ende=y0 if unten else y1
            if any(l-.4*q<=x<=r+.4*q and oo(x)-.9*q<ende<uu(x)+.9*q for l,r,oo,uu in BALKEN):continue
            H_.append((x,y0,y1,'auf' if unten else 'ab'));nr_.append(i)
        for z in faehnchen.finde(vorlage,q,linien,H_,DICKE[0]/q):
            m=faehnchen.maske(z,q,b.shape);i=nr_[z['hals']];x0,y0,x1,y1=se[i][:4]
            se[i]=((x0,z['y'],x1,y1) if z['richtung']=='auf' else (x0,y0,x1,z['y']))+tuple(se[i][4:])
            b[m]=0;schutz=schutz.copy();schutz[m]=False;ohne=ohne.copy();ohne[m]=False
            if dick is not None:dick=dick.copy();dick[m]=False
            for j,f in enumerate(FORMEN):                            # was vorher als Bogen oder Kurve aus dem Faehnchen gelesen wurde, faellt weg
                P_=np.vstack(f)
                if P_[:,0].max()>z['x']-q and P_[:,0].min()<z['x']+3*q and m[np.clip(P_[:,1].astype(int),0,m.shape[0]-1),np.clip(P_[:,0].astype(int),0,m.shape[1]-1)].mean()>.7:aus_.add(j)
            FAHNEN.append(z)
    aus_={id(FORMEN[j]) for j in aus_}
    if vorlage is not None and F:                                    # blasse Haelse, deren Kopf erst hier am Druck bestaetigt wird: sonst bleiben sie gestrichelt
        import blasshals
        kb_=[(v[0],v[1],v[0]+v[2],v[1]+v[3]) for v in VORZ]+[(t['x0'],t['y0'],t['x1'],t['y1']) for t in TAKTZ]+[tuple(z['kasten']) for z in DYN]+[(*np.vstack(pausen.formen(z)).min(0),*np.vstack(pausen.formen(z)).max(0)) for z in PAUSEN]
        for x_,o_,u_ in blasshals.finde(vorlage,q,F,linien,se,lo_,k,halbe,[z for P,ks,a in ho if a=='ganze' for z in ks],kb_,WORT[0]):
            se=se+[(x_,o_,x_,u_,md)];STRICHE.append((x_,o_,x_,u_,md,False));roh[max(0,int(o_)):int(u_)+1,max(0,int(round(x_))-1):int(round(x_))+2]=1.
    for s in se:
        # Schutzflaechen (Loecher in Zeichen) gelten nicht dort, wo der Hals im Original durchgehend gedruckt ist
        x=int(round((s[0]+s[2])/2));ya,yz=max(0,int(s[1])),min(b.shape[0],int(s[3])+1);sl=slice(max(0,x-int(.12*q)),x+int(.12*q)+1);ink=(roh[ya:yz,sl]>.5).any(1);alt=ohne[ya:yz].copy();ohne[ya:yz][ink]=False
        st_=stuecke(s,ohne);ohne[ya:yz]=alt
        for u in st_:strich(b,u,q)
    for kl,FF in((k,F),(kk,G)):
        if FF:kopf_zeichnen(b,kl,FF,q)
    for P,ks,_ in ho:
        for z in ks:Z.ring_zeichnen(b,*z,P)
        for z in ks:FORMEN.append(Z.ringform(*z,P))
    if vorlage is not None:
        import bogenpunkt;KLEBT[:]=bogenpunkt.finde(vorlage,q,linien,KURVEN,pu,se);r_=float(np.median([p[2] for p in pu])) if len(pu)>2 else None;pu=list(pu)+[(x,y,r_ or max(.17*q,min(r,.24*q))) for x,y,r in KLEBT]
    for cx,cy,r in pu:FORMEN.append([ell(cx,cy,r,r,0)])
    for L in STRL:FORMEN.extend([p] for p in strichel.formen(L))
    for z in sc:FORMEN.append(schluessel.formen(z))
    FORMEN[:]=[f for f in FORMEN if id(f) not in aus_]
    for z in FAHNEN:FORMEN.append(faehnchen.formen(z))
    for z in pa:FORMEN.append(pausen.formen(z))
    for z in dy:FORMEN.append(dynamik.formen(z))
    for z in vz:FORMEN.extend(VZ.formen(dict(teile=[t_])) for t_ in z['teile'])
    for z in dk:
        if z['sicher']:FORMEN.extend([p] for p in doppel.formen(z,q))
    for z in kr_:FORMEN.extend([f] for f in (bee if z.get('bee') else kreuz).formen(z,q))
    if linien:                                                       # dort nichts nachzeichnen und das Druckbild zuruecksetzen: Titelbuchstaben haben auch Striche und Rundungen
        b[fern]=b0_[fern];FORMEN[:]=[f for f in FORMEN if not fern[int(np.clip(np.vstack(f)[:,1].mean(),0,len(fern)-1))]]
    for g in gb:
        if not g['sicher']:
            x0,y0,x1,y1=g['kasten'];FORMEN[:]=[f for f in FORMEN if not(lambda m:x0<m[0]<x1 and y0<m[1]<y1)(np.vstack(f).mean(0))];GRIFF_ALT.append([x0,y0,x1-x0,y1-y0,'griff',(x1-x0)*(y1-y0)])
    for g,(fl,x) in zip(gb,gb_alt):
        if g['sicher']:FORMEN.extend([p] for p in g['formen']);FORMEN.extend(g.get('lageformen',[]))
        else:b[fl]=x                                                 # im unsicheren Griffbild nichts Gezeichnetes stehen lassen
    FORMEN.extend(griffmarken.formen(gm_,q))
    FORMEN.extend(griffkreise.formen(gk_))
    for t,(fl,x) in zip(TAKTZ,zi_):                                  # sicher gelesene Taktangabe: Ziffern aus der Notenschrift statt der Drucktinte
        b[fl]=np.maximum(b[fl],x)
        if t['sicher']:
            b[ziffern.maske(t,q,b.shape,.2)]=0;FORMEN.append(ziffern.formen(t));A_=np.vstack(ziffern.formen(t));o_,u_=A_.min(0),A_.max(0);VORZ.append([o_[0],o_[1],u_[0]-o_[0],u_[1]-o_[1],'kreuz',t['guete']])
    for i_,(x0,x1,v,g_) in enumerate(LINIEN):                        # Notenlinien beginnen am Systemstrich, nicht an der Akkolade
        sl_=[float(np.vstack(schluessel.formen(z))[:,0].min()) for z in sc if z['l']==i_];sl_=[w for w in sl_ if w<x0+9*q]      # ganzer Strich links vom Schluessel: Systemstrich, auch wenn die Linie durch Randschatten weiter reicht
        X_=[(s[0]+s[2])/2 for s in se if s[1]<v[0]+.4*q and s[3]>v[-1]-.4*q and x0+.15*q<(s[0]+s[2])/2<(max(x0+1.8*q,min(sl_)) if sl_ else x0+1.8*q)]
        if not X_:                                                   # Schluessel nicht erkannt: der erste Strich, der zur Nachbarzeile durchlaeuft, ist der Systemstrich
            N_=[w[2] for j_,w in enumerate(LINIEN) if abs(j_-i_)==1];S_=sorted((s[0]+s[2])/2 for s in se if s[1]<v[0]+.4*q and s[3]>v[-1]-.4*q and x0-q<(s[0]+s[2])/2<x0+6*q and any(s[1]<n_[-1]+.4*q if n_[0]<v[0] else s[3]>n_[0]-.4*q for n_ in N_))
            if S_ and S_[0]>x0+.15*q and not any(x0<h_[0]<S_[0] and v[0]-3*q<h_[1]<v[-1]+3*q for h_ in k):X_=[S_[0]]
        if X_ and not any(z['l']==i_ and np.vstack(schluessel.formen(z))[:,0].min()<max(X_) for z in sc):LINIEN[i_]=(max(X_)-md/2,x1,v,g_)
    return dict(griffmarken=len(gm_),halsspur=nh,ohne_hals=len(OHNEH),zweistimmig=ZWEI[0],pausen=len(PAUSEN),faehnchen=len(FAHNEN),lautstaerke=len(DYN),tonart=[len(vz),len(SCHL)],taktangaben=[len(TAKTZ),sum(bool(t.get('sicher')) for t in TAKTZ)],strichlinien=len(STRL),hilfslinien=len(HILF),doppelkreuz=[len(dk),sum(z['sicher'] for z in dk)],schluessel=[len(SCHL),len(sc)],zweitbalken=nzb,kreuze=[len(kr_),sum(x[4]=='zeichen' for x in VORZ)],ergaenzt=sum(x[4]=='ergaenzt' for x in ERG),balken_offen=sum(x[4]=='hals' for x in ERG),griffbilder=[len(gb),sum(g['sicher'] for g in gb)],blass=list(bl_),koepfe=len(k),stich=len(kk),striche=len(se),takt=len(TAKT),kurven=nk,verbunden=nv,haelse_gleich=nh,halslaenge=round(float(hl),2),boegen=n,linienboegen=nl,anlieger=na,halteboegen=len(ha) if vorlage is not None else 0,balken=nb,zwickel=nz,punkte_=len(pu),**{a:len(ks) for P,ks,a in ho},form={a:[round(float(x)/q,2) for x in P[:2]]+[round(float(P[2]),2)]+[round(float(x)/q,2) for x in P[3:5]]+[round(float(P[5]),2)] for P,ks,a in ho})
