"""Versuch: Notenseite reinigen, geradeziehen, Notenlinien nachziehen. Nur klassische Bildverarbeitung, erfindet keine Zeichen."""
import cv2,numpy as np
LETZT=[None]                                                       # zuletzt entzerrtes Original, deckungsgleich mit dem Ergebnis
def hintergrund(g):
    kl=cv2.resize(cv2.GaussianBlur(g,(0,0),1.5),None,fx=.25,fy=.25,interpolation=cv2.INTER_AREA);q=max(5,g.shape[1]//85//4*2//2|1)
    b=cv2.GaussianBlur(cv2.morphologyEx(cv2.medianBlur(kl,3),cv2.MORPH_CLOSE,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(q,q))),(0,0),max(1,q/5))
    w=cv2.GaussianBlur(cv2.dilate(kl,np.ones((4*q+1,4*q+1),np.uint8)),(0,0),2*q);b=np.maximum(b,(.72*w).astype(np.uint8))      # enge Systeme nicht fuer Hintergrund halten
    b=np.maximum(cv2.resize(b,(g.shape[1],g.shape[0])),40).astype(np.float32)
    n=np.clip(g/b,0,1);i=1-n;hoch=np.percentile(i[i>.25],70) if (i>.25).mean()>.002 else .8
    return np.clip(i/max(hoch,.35),0,1).astype(np.float32)          # Tinte 0..1
def schwarzrand(i):
    m=(i>.5).astype(np.uint8);n,l,st,_=cv2.connectedComponentsWithStats(cv2.morphologyEx(m,cv2.MORPH_OPEN,np.ones((25,25),np.uint8)))
    H,W=i.shape
    for j in range(1,n):
        x,y,w,h,a=st[j]
        if (x<8 or y<8 or x+w>W-8 or y+h>H-8) and (w>W*.12 or h>H*.12):i[max(0,y-6):y+h+6,max(0,x-6):x+w+6][cv2.dilate((l[max(0,y-6):y+h+6,max(0,x-6):x+w+6]==j).astype(np.uint8),np.ones((13,13)))>0]=0
    m=cv2.dilate((i>.3).astype(np.uint8),np.ones((5,5),np.uint8));n,l,st,_=cv2.connectedComponentsWithStats(m);rx,ry=int(W*.022),int(H*.016)
    x,y,w,h=st[:,0],st[:,1],st[:,2],st[:,3];weg=((x>W-rx)|(x+w<rx))&(h>8*w)&(h>H*.02)|((y+h<ry)|(y>H-ry))&(w>8*h)&(w>W*.05);weg[0]=False
    for j in np.flatnonzero(weg&(h>w)):                              # Akkolade nah am Blattrand: neben ihr laeuft auf ganzer Hoehe der Anfangsstrich des Systems
        u=int(H*.012);o_,e=y[j]+h[j]//20,y[j]+h[j]-h[j]//20;a_,b_=(x[j]+w[j]//2,x[j]+w[j]+u) if x[j]<W/2 else (max(0,x[j]-u),x[j]+w[j]//2)
        if ((i[o_:e,a_:b_]>.3)&(l[o_:e,a_:b_]!=j)).any(1).mean()>.9 and h[j]<.3*H:weg[j]=False
    i[weg[l]]=0
    return i
def quer(i):
    f=lambda a:np.abs(np.diff(a.sum(1))).mean()
    st=lambda a:np.mean([f(a[:,x:x+a.shape[1]//8]) for x in range(0,a.shape[1]*7//8,a.shape[1]//8)])/a.shape[1]*a.shape[1]
    return st(i.T)/i.shape[0]>1.25*st(i)/i.shape[1]
def abstand(i):
    H,W=i.shape;ac=0
    for x in range(W//10,W*9//10,W//24):
        p=i[:,x:x+W//24].mean(1);p=p-cv2.blur(p.reshape(-1,1),(1,H//40)).ravel();p=np.minimum(p,.6);F=np.fft.rfft(p,2*H);ac=ac+np.fft.irfft(np.abs(F)**2)[:H//40]
    lo=max(5,H//330);a=ac[lo:].copy();pk=[j for j in range(1,len(a)-1) if a[j]>a[j-1] and a[j]>=a[j+1]]
    gr=max(a[j] for j in pk);best=(-1,0)
    for j in sorted((j for j in pk if a[j]>.25*gr),key=lambda j:-a[j])[:5]:
        t=(lo+j);v=10/t if t>14 else 1;k=cv2.resize(i,None,fx=v,fy=v,interpolation=cv2.INTER_AREA) if v<1 else i
        r,c=kamm(k,t*v);best=max(best,(float(np.percentile(cv2.blur(c,(15,1)),99)),j))
    j=best[1];d=(a[j-1]-a[j+1])/(2*(a[j-1]-2*a[j]+a[j+1]))
    return lo+j+d
def winkel(i,s):
    k=cv2.resize(i,None,fx=.35,fy=.35,interpolation=cv2.INTER_AREA);h,w=k.shape;be=(0,0)
    for st,ra in((.5,4),(.1,.5)):
        m=be[1]
        for a in np.arange(m-ra,m+ra+1e-6,st):
            r=cv2.warpAffine(k,cv2.getRotationMatrix2D((w/2,h/2),a,1),(w,h));v=float((np.diff(r[:,w//8:-w//8].sum(1))**2).sum());be=max(be,(v,a))
    return be[1]
def fuenf_sortiert(t):
    """5 gleich grosse Felder punktweise sortieren: festes Vergleichsnetz, vielfach schneller als np.sort quer zum Speicher"""
    for a,b in((0,1),(3,4),(2,4),(2,3),(1,4),(0,3),(0,2),(1,3),(1,2)):
        u=np.minimum(t[a],t[b]);np.maximum(t[a],t[b],out=t[b]);t[a]=u
    return t
def kamm(i,s):
    b=max(3,int(1.6*s));L=cv2.blur(i,(b,max(1,int(s*.14))));o=max(2,int(round(s*.33)))
    r=np.minimum(L-np.roll(L,o,0),L-np.roll(L,-o,0));r=np.clip(r,-.15,.5)
    bs=None
    for q in(.8,.9,1,1.1,1.2):
        t=fuenf_sortiert([np.minimum(np.roll(r,-int(round(k*s*q)),0),.35) for k in(-2,-1,0,1,2)])
        c=t[0]+t[1]
        for u in t[2:]:c+=u
        c/=5;c=.5*c+.5*(t[1]+t[2])/2                              # zweit- und drittschwaechste: eine Linie darf fehlen
        c=c-.25*np.maximum(np.roll(r,-int(round(3*s*q)),0),0)-.25*np.maximum(np.roll(r,int(round(3*s*q)),0),0)
        bs=c if bs is None else np.maximum(bs,c)
    return r,bs
def systeme(i,s):
    """-> Liste (x, y_mitte(x), x0, x1)"""
    if s>13:
        v=11/s;k=cv2.resize(i,None,fx=v,fy=v,interpolation=cv2.INTER_AREA)
        return[(x/v,(y+.5)/v-.5,min(int(a/v),i.shape[1]-1),min(int(b/v),i.shape[1]-1)) for x,y,a,b in systeme(k,11.)]
    r,c=kamm(i,s);dx=max(2,int(s/2));C=cv2.blur(c,(dx,1))[:,::dx].copy();rand=int(2.2*s);C[:rand]=C[-rand:]=-.2;H,n=C.shape;aus=[]
    for _ in range(40):
        D=C[:,0].copy();Z=np.zeros((H,n),np.int8);m=max(1,int(dx*.06+.5))
        for x in range(1,n):
            best=D.copy();z=np.zeros(H,np.int8)
            for d in range(-m,m+1):
                if d:
                    q=np.roll(D,d)-.01*abs(d);t=q>best;best[t]=q[t];z[t]=-d
            D=best+C[:,x];Z[:,x]=z
        y=int(D.argmax());P=np.zeros(n,int)
        for x in range(n-1,-1,-1):P[x]=y;y=int(np.clip(y+int(Z[y,x]),0,H-1))
        w=C[P,np.arange(n)];g=np.convolve(w,np.ones(7)/7,'same')>.07
        idx=np.flatnonzero(g)
        if len(idx)<8*2 or w[idx].mean()<.09:
            if len(idx)<4:break
        # zusammenhaengende Abschnitte, Luecken bis 6 Abstaende ueberbruecken
        teile=np.split(idx,np.flatnonzero(np.diff(idx)>12)+1)
        gut=[t for t in teile if (t[-1]-t[0])*dx>6*s and w[t].mean()>.1]
        for t in gut:aus.append((np.arange(t[0],t[-1]+1)*dx,P[t[0]:t[-1]+1].astype(float),t[0]*dx,t[-1]*dx))
        for x in range(n):
            a=slice(max(0,P[x]-int(5.1*s)),P[x]+int(5.1*s))
            if gut and any(t[0]-3<=x<=t[-1]+3 for t in gut) or not gut:C[a,x]=np.minimum(C[a,x],-.05)
        if not gut:break
    st=lambda t:float(np.mean(c[t[1].astype(int),np.minimum(t[0],i.shape[1]-1)]))*(t[3]-t[2])
    gut=[]
    for t in sorted(aus,key=st,reverse=True):                        # ueberlappende schwaechere Funde verwerfen
        if all(min(t[3],u[3])-max(t[2],u[2])<s or abs(np.median(t[1])-np.median(u[1]))>5.2*s for u in gut):gut.append(t)
    if len(gut)>2:                                                    # kurzer, schwacher Fund dicht an einem echten System: meist Text oder Balken
        br=np.median([t[3]-t[2] for t in gut]);kr=np.median([st(t)/(t[3]-t[2]) for t in gut])
        gut=[t for t in gut if not((t[3]-t[2]<.6*br) and st(t)/(t[3]-t[2])<.75*kr and any(u is not t and u[3]-u[2]>.6*br and abs(np.median(t[1])-np.median(u[1]))<7*s for u in gut))]
    return sorted([ohne_sprung(t,c,s) for t in gut],key=lambda t:t[1].mean())
SPRUNG=[]                                      # zuletzt gefundene Spruenge: (x, y, Hoehe in Abstaenden, Punkte vorher, Punkte nachher, in der Zone, zurueckgenommen)
def ohne_sprung(t,c,s):
    """In zerrissenen Notenlinien kann der Verlauf auf die Nachbarlinie rutschen (alle Noten dahinter stuenden eine Terz falsch).
    Kennzeichen: Hoehenwechsel um rund einen Abstand auf kurzer Strecke, dort kaum Linientinte, und ohne den Wechsel passt der Rest auch"""
    x,y,x0,x1=t;y=y.copy();x=np.asarray(x);dx=max(1,x[1]-x[0]) if len(x)>1 else 1;w=max(3,int(9*s/dx))
    P=lambda Y,xx:c[np.clip(Y.round().astype(int),0,c.shape[0]-1),np.minimum(xx,c.shape[1]-1)]
    for _ in range(6):
        if len(y)<w+6:break
        # gegen die Neigung des ganzen Systems messen
        g=y-np.polyval(np.polyfit(x,y,1),x);D=g[w:]-g[:-w];k=int(np.abs(D).argmax());h=D[k]/s
        if abs(h)<.62:break
        # Zone enger fassen: wo der Wechsel wirklich liegt
        z=g[k:k+w+1];lo,hi=z[0]+.12*(z[-1]-z[0]),z[0]+.88*(z[-1]-z[0]);inn=(np.sign(D[k])*(z-lo)>0)&(np.sign(D[k])*(z-hi)<0);ii=np.flatnonzero(inn);a,b=(k+ii[0],k+ii[-1]+1) if len(ii) else (k,k+w)
        sch=np.sign(h)*max(1,round(abs(h)))*s;rechts=len(y)-b<=a;alt=y.copy();neu=y.copy()
        if rechts:neu[b:]-=sch;teil=slice(b,None)
        else:neu[:a+1]+=sch;teil=slice(0,a+1)
        l,r=max(0,a),min(len(y)-1,b);neu[l:r+1]=np.interp(x[l:r+1],[x[l],x[r]],[neu[l],neu[r]])
        if len(alt[teil])<2:break
        # der verschobene Teil darf sich fein einpassen
        best=max((float(P(neu[teil]+e,x[teil]).mean()),e) for e in np.arange(-.3*s,.31*s,1));v=float(P(alt[teil],x[teil]).mean());zone=float(P(alt[l:r+1],x[l:r+1]).mean());rest=float(np.median(P(alt,x)));ok=best[0]>.55*v and zone<.6*rest
        SPRUNG.append((int(x[l]),int(y[l]),round(float(h),2),round(v,3),round(best[0],3),round(zone,3),round(rest,3),bool(ok)))
        if not ok:break
        neu[teil]+=best[1];neu[l:r+1]=np.interp(x[l:r+1],[x[l],x[r]],[neu[l],neu[r]]);y=neu
    return(x,y,x0,x1)
def glatt(y,b):
    b=min(b|1,(len(y)-1)|1)
    if b<5:return y
    p=np.pad(y,b//2,mode='reflect',reflect_type='odd');f=np.hanning(b+2)[1:-1];return np.convolve(p,f/f.sum(),'valid')[:len(y)]
def entzerren(i,sy,s):
    H,W=i.shape;xs=np.arange(W);sch=[]
    for x,y,a,b in sy:
        y=glatt(y,int(8*s/max(1,x[1]-x[0])));v=np.interp(xs,x,y);z=np.median(y)
        sch.append((z,v-z))
    # nebeneinanderliegende Abschnitte auf gleicher Hoehe zusammenfassen: der laengere gilt
    e=[]
    for z,v in sorted(sch,key=lambda t:t[0]):
        if e and z-e[-1][0]<3*s:continue
        e.append((z,v))
    if not e:return i,None
    zs=np.array([z for z,_ in e]);V=np.stack([v for _,v in e]);yy=np.arange(H)
    j=np.clip(np.searchsorted(zs,yy)-1,0,max(0,len(zs)-2));j2=np.minimum(j+1,len(zs)-1)
    t=np.clip((yy-zs[j]-2.5*s)/np.maximum(1,zs[j2]-zs[j]-5*s),0,1)[:,None]*(j2>j)[:,None]
    dy=(V[j]*(1-t)+V[j2]*t).astype(np.float32)
    return cv2.remap(i,np.tile(xs.astype(np.float32),(H,1)),yy[:,None].astype(np.float32)+dy,cv2.INTER_CUBIC,borderValue=0),dy
def entzerren2(i,sy,s):
    H,W=i.shape;xs=np.arange(W);e=[]
    for x,y,a,b in sorted(sy,key=lambda t:np.median(t[1])):
        v=np.interp(xs,x,y);z=np.median(y)
        if e and z-e[-1][0]<3*s:continue
        e.append((z,v-z))
    zs=np.array([z for z,_ in e]);V=np.stack([v for _,v in e]);yy=np.arange(H);j=np.clip(np.searchsorted(zs,yy)-1,0,max(0,len(zs)-2));j2=np.minimum(j+1,len(zs)-1)
    t=np.clip((yy-zs[j]-2.5*s)/np.maximum(1,zs[j2]-zs[j]-5*s),0,1)[:,None]*(j2>j)[:,None]
    dy=(V[j]*(1-t)+V[j2]*t).astype(np.float32)
    return cv2.remap(i,np.tile(xs.astype(np.float32),(H,1)),yy[:,None].astype(np.float32)+dy,cv2.INTER_CUBIC,borderValue=0),dy
def gitter(p,cs,qs):
    """bestes (Summe, Mitte, Abstand) eines 5-Linien-Gitters im Profil p, alle Lagen auf einmal.
    Die Summe bildet Pythons sum() nach: die vorne gekappten Werte (.35) zaehlt es genauer als die folgenden, das entscheidet bei Gleichstaenden"""
    v=np.interp(cs[None,:,None]+np.arange(-2,3)*qs[:,None,None],np.arange(len(p)),p);kap=v>.35;v=np.where(kap,.35,v)
    vorn=np.logical_and.accumulate(kap,2).sum(2);S=np.array([sum([.35]*n) for n in range(6)])[vorn]
    for k in range(5):S=np.where(k>=vorn,S+v[:,:,k],S)
    a,b=np.nonzero(S==S.max());j=np.lexsort((qs[a],cs[b]))[-1]           # Gleichstand: groesste Mitte, dann groesster Abstand
    return S[a[j],b[j]],cs[b[j]],qs[a[j]]
def linien(i,x0,x1,m,s):
    """genaue Lage der 5 Linien im geraden Bild: Gitter anpassen, dann je Linie nachfuehren"""
    st=np.minimum(i[max(0,int(m-4*s)):int(m+4*s),x0:x1],1);o=max(0,int(m-4*s));h=st.shape[0]
    p=np.median(cv2.blur(st,(int(s),1))[:, ::max(1,int(s/2))],1)*.5+st.mean(1)*.5;p=np.maximum(p-cv2.blur(p.reshape(-1,1),(1,int(s*.9)|1)).ravel(),0)
    f=lambda y:np.interp(y,np.arange(h),p)
    _,c,q=gitter(p,np.arange(m-o-1.1*s,m-o+1.1*s,.5),np.arange(.78*s,1.24*s,.05 if s<30 else .1));r=[]
    for k in range(-2,3):
        y=np.arange(c+k*q-.14*q,c+k*q+.14*q+.1,.25);w=f(y);r.append(float((y*w).sum()/w.sum()) if w.sum()>.05 else c+k*q)
    ks=np.arange(-2,3);A=np.polyfit(ks,r,1);r=[a if abs(a-np.polyval(A,k))<.08*q else float(np.polyval(A,k)) for k,a in zip(ks,r)]
    return [o+y for y in r],q
MERK=None
RASTER=1.                                      # Groesse eines Bildpunkts der Vorlage in Zielpunkten; grobe Scans runden Linien auf ganze Punkte
def vorlagen_kurz(erg):
    L_=np.median([e_[1]-e_[0] for e_ in erg]);return [j for j,e_ in enumerate(erg) if e_[1]-e_[0]<.6*L_]
def griffzeilen(erg,g):
    """Die Bundlinien von Griffbildern nebeneinander sehen aus wie fuenf Notenlinien. Steckt eine kurze „Notenzeile“ ueberwiegend in Griffbildern, ist sie keine: aus erg nehmen"""
    import griff;weg=[]
    for j in vorlagen_kurz(erg):
        x0,x1,ys,q=erg[j];a,b=max(0,int(min(ys)-4*q)),int(max(ys)+4*q);l,r=max(0,int(x0-3*q)),int(x1+3*q);d=np.zeros(max(1,int(x1-x0)),bool)
        for k in (k_['kasten'] for k_ in griff.finde(g[a:b,l:r],q)):
            if k[1]+a<np.median(ys)<k[3]+a:d[max(0,int(k[0]+l-x0)):max(0,int(k[2]+l-x0))]=True
        if d.mean()>.5:weg.append(j)
    for j in reversed(weg):del erg[j]
    return len(weg)
def ganze_systeme(erg,vor,info):
    """Lueckige Notenlinien: Stuecke desselben Systems verbinden, Enden genau setzen und bis zum ueblichen Rand der Seite fuehren, wenn dort noch Linienreste liegen"""
    W=vor.shape[1]
    def rest(xa,xb,ys,q):
        """Anteil der Strecke mit Linientinte im Mittel der 5 Linien, abzueglich dessen, was mitten in den Zwischenraeumen liegt"""
        if xb-xa<2:return 1.
        f=lambda V:np.mean([(vor[int(v-.13*q):int(v+.13*q)+2,xa:xb].max(0)>.2).mean() for v in V]);return float(f(ys)-f([(a+b)/2 for a,b in zip(ys,ys[1:])]))
    E=sorted(([int(a),int(b),y,q] for a,b,y,q in erg),key=lambda e:(e[2][0],e[0]));zahl=0;weiter=True
    while weiter:
        weiter=False
        for i in range(len(E)):
            for j in range(len(E)):
                a,b=E[i],E[j]
                if i==j or a[0]>b[0] or abs(a[3]/b[3]-1)>.05 or max(abs(u-v) for u,v in zip(a[2],b[2]))>.3*a[3]:continue
                l=b[0]-a[1]
                if l<3.5*a[3] or rest(a[1],b[0],a[2],a[3])>.15:
                    wa,wb=a[1]-a[0],b[1]-b[0];E[i]=[a[0],max(a[1],b[1]),[(u*wa+v*wb)/(wa+wb) for u,v in zip(a[2],b[2])],(a[3]*wa+b[3]*wb)/(wa+wb)];del E[j];zahl+=1;weiter=True;break
            if weiter:break
    for e in E:
        # Enden genau: wo mindestens 3 Linien Tinte haben
        x0,x1,ys,q=e;z=lambda xa,xb:sum(vor[int(v-.12*q):int(v+.12*q)+2,xa:xb].max(0)>.16 for v in ys)
        xa=max(0,int(x0-2*q));xb=min(W,int(x1+2.5*q));zz=z(xa,xb);k=np.convolve(zz>=(4 if np.median(zz)>=4.5 else 3),np.ones(max(3,int(q*.3)))/max(3,int(q*.3)),'same')>.6;ix=np.flatnonzero(k)
        if len(ix):e[0],e[1]=xa+int(ix[0]),xa+int(ix[-1])
    lang=0
    if len(E)>2:
        for k,ri in((0,-1),(1,1)):
            M=np.array([e[k] for e in E]);ziel=float(np.median(M));q=float(np.median([e[3] for e in E]))
            if (np.abs(M-ziel)<1.5*q).mean()<.5:continue             # Seite hat keinen gemeinsamen Rand
            for e in E:
                fehlt=ri*(ziel-e[k])
                if fehlt<.8*q:continue
                a,b=sorted((e[k],int(ziel)));t=[(max(a,int(b-3*q)),b) if ri>0 else (a,min(b,int(a+3*q)))][0]      # Reste auch ganz aussen, sonst endet das System wirklich frueher
                if rest(a,b,e[2],e[3])>.12 and rest(*t,e[2],e[3])>.08:e[k]=int(ziel);lang+=1
    info['systeme_verbunden']=[zahl,lang];return [tuple(e) for e in E]
def mitziehen(g,dy):
    if dy is None:return g
    H,W=g.shape;return cv2.remap(g,np.tile(np.arange(W,dtype=np.float32),(H,1)),np.arange(H,dtype=np.float32)[:,None]+dy,cv2.INTER_CUBIC,borderValue=255)
def ohne_saum(v,s):
    """weicher Scan: grauer Saum direkt neben kraeftiger Tinte ist Unschaerfe, kein eigener Strich"""
    k=2*max(2,int(round(.2*s)))+1;m=cv2.dilate(cv2.GaussianBlur(v,(0,0),.8),cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(k,k)));r=np.clip((v/np.maximum(m,.25)-.34)/.2,0,1);
    # eigene duenne Striche (Haarlinien der Buchstaben, Faehnchen) sind ein Grat: beidseits heller. Ein Saum faellt nur nach einer Seite ab
    g=cv2.GaussianBlur(v,(0,0),.8);grat=np.zeros(v.shape,np.uint8);H,W=v.shape
    for k in[max(2,int(round(.11*s)))]+([int(round(1.4*RASTER+1))] if RASTER>2.5 else[]):      # grobe Vorlage: ein Strich ist bis zu zwei Bildpunkte breit
        P=cv2.copyMakeBorder(g,k,k,k,k,cv2.BORDER_REPLICATE);t=lambda dy,dx:P[k+dy:k+dy+H,k+dx:k+dx+W];e=max(1,int(round(.7*k)))
        for dy,dx in((0,k),(k,0),(e,e),(e,-e)):grat|=((g>1.25*np.maximum(t(dy,dx),t(-dy,-dx)))&(g>.1)).astype(np.uint8)
    n,l,st,_=cv2.connectedComponentsWithStats(grat);ok=np.maximum(st[:,2],st[:,3])>=.25*s;ok[0]=False;grat=cv2.dilate(ok[l].astype(np.uint8),np.ones((3,3),np.uint8))>0
    return np.where((m>.5)&~grat,v*r,v).astype(np.float32)
def putzen(g,dpi,ziel=400,dreh=None,form=True):
    f=ziel/dpi;g=cv2.resize(g,None,fx=f,fy=f,interpolation=cv2.INTER_CUBIC if f>1 else cv2.INTER_AREA) if abs(f-1)>.02 else g
    i=schwarzrand(hintergrund(g));info={};orig=g      # unveraendertes Original, wird nur genauso mitverformt
    if dreh is None and quer(i):dreh=1
    if dreh:i=np.rot90(i,dreh).copy();orig=np.rot90(orig,dreh).copy()
    s=abstand(i);a=winkel(i,s);H,W=i.shape
    if abs(a)>.05:i=cv2.warpAffine(i,cv2.getRotationMatrix2D((W/2,H/2),a,1),(W,H),flags=cv2.INTER_CUBIC,borderValue=0);orig=cv2.warpAffine(orig,cv2.getRotationMatrix2D((W/2,H/2),a,1),(W,H),flags=cv2.INTER_CUBIC,borderValue=255)
    s=abstand(i);sy=systeme(i,s);gl,dy=entzerren(i,sy,s);orig=mitziehen(orig,dy)
    # zweiter Durchgang: Restabweichung je Abschnitt messen und ausgleichen
    fein=[]
    for x,y,x0,x1 in systeme(np.clip(gl,0,1),s):
        m=np.median(y);ys,q=linien(np.clip(gl,0,1),x0,x1,m,s);bx=np.arange(x0,x1,max(4,int(2*s)));off=np.arange(-.3*q,.3*q+.01,.25);o=[];xo=[]
        for b0 in bx:
            sp=gl[:,b0:b0+int(2*s)];p=np.minimum(sp,.6).mean(1);v=sum(np.interp(yy+off,np.arange(H),p) for yy in ys);w=np.maximum(v-(v.min()+.6*(v.max()-v.min())),0)
            if v.max()-v.min()>.25 and w.sum()>0:o.append(float((off*w).sum()/w.sum()));xo.append(b0+s)
        if len(o)>4:
            o=np.array(o);o=np.array([np.median(o[max(0,j-1):j+2]) for j in range(len(o))]);fein.append((np.array(xo),m+glatt(o,3),x0,x1))
    if fein:
        gl,dy2=entzerren2(gl,fein,s);orig=mitziehen(orig,dy2)
    info.update(s=round(s,1),winkel=round(a,1),systeme=len(sy),welle=round(float(np.abs(dy).max()/s),2) if dy is not None else 0,dreh=dreh)
    import rand;kasten=[(t[2],t[3],float(np.median(t[1]))-2*s,float(np.median(t[1]))+2*s) for t in systeme(np.clip(gl,0,1),s)];import kratzer;info['kratzer']=kratzer.entfernen(gl,orig,s,kasten);papier=rand.entfernen(gl,orig,kasten);info['papier']=[p[4] for p in papier]
    vor=ohne_saum(np.clip(gl,0,1),s)
    v=cv2.GaussianBlur(vor,(0,0),max(.6,.42*f));el=lambda d:cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(int(d)|1,)*2)
    klein_=cv2.resize(np.where(v<.3,v,0),None,fx=.25,fy=.25,interpolation=cv2.INTER_AREA);wt=cv2.resize((v<.3).astype(np.float32),None,fx=.25,fy=.25,interpolation=cv2.INTER_AREA)
    rausch=cv2.resize(cv2.GaussianBlur(klein_,(0,0),s*.5)/np.maximum(cv2.GaussianBlur(wt,(0,0),s*.5),.05),(v.shape[1],v.shape[0]))   # Papierkorn je Gegend
    lo=.05+1.6*rausch;b=np.maximum(np.clip((v-.45)*5+.5,0,1),np.clip((v-lo)*2.1,0,1))      # Blasses bleibt grau stehen, nichts Duennes verschwindet
    n,l,st,_=cv2.connectedComponentsWithStats((b>.3).astype(np.uint8));klein=st[:,4]<.022*s*s;klein[0]=False
    gross=(~klein)[l]&(l>0);nah=cv2.dilate((l>0).astype(np.uint8),cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(int(s*.5)|1,)*2))
    _,l2=cv2.connectedComponents(nah);fl=np.bincount(l2.ravel(),weights=(l>0).ravel());winzig=fl[l2]<.05*s*s   # nur einzeln stehende Punkte entfernen
    klein=klein&np.isin(np.arange(n),np.unique(l[winzig&(l>0)]))
    b[klein[l]]=0;info['punkte']=int(klein.sum())
    # Schattenkante am Blattrand: flache Striche, die ganz in den aeussersten 5 mm liegen und am Rand entlang laufen
    e_=int(5*ziel/25.4);H_,W_=b.shape;st_=st;qu=(st_[:,2]>4*st_[:,3])&(st_[:,3]<.6*s)&((st_[:,1]+st_[:,3]<e_)|(st_[:,1]>H_-e_));le=(st_[:,3]>4*st_[:,2])&(st_[:,2]<.6*s)&((st_[:,0]+st_[:,2]<e_)|(st_[:,0]>W_-e_));rk=qu|le;rk[0]=False
    rk&=~np.array([any(t[2]-2.6*s<y_+h_/2<t[3]+2.6*s and x_<t[1]+s and x_+w_>t[0]-s for t in kasten) for x_,y_,w_,h_,_ in st_],bool)
    import randrest
    for j_ in np.flatnonzero(rk&le):rk[j_]=not randrest._wort(j_-1,st_[1:],s)      # das l von „lyrics“ am beschnittenen Rand ist kein Kantenstrich
    b[rk[l]]=0;info['randstriche']=int(rk.sum())
    vorbild=b.copy();erg=[];neu=0;staerke=[];gezogen=[];hohl=None
    for x,y,x0,x1 in systeme(vor,s):
        ys,q=linien(vor,x0,x1,np.median(y),s)
        if min(ys)<.5*q or max(ys)>H_-.5*q:info['abgeschnitten']=info.get('abgeschnitten',0)+1;continue      # am Blattrand abgeschnittene Zeile: bleibt, wie sie gedruckt ist
        erg.append((x0,x1,ys,q))
    if erg:                                                          # fuenf Zeilen Fliesstext sind kein Notensystem
        import textzeile;G_=hintergrund(orig);alle=len(erg);erg=[e_ for e_ in erg if not textzeile.ist(G_,*e_)];info['textzeilen']=alle-len(erg)
    # Textzeile statt Notensystem: kurz, anderer Linienabstand als die Seite und die Linien sind kaum durchgezogen
    if len(erg)>2:
        def durch(x0,x1,ys,q):return float(np.mean([(vor[int(v-.18*q):int(v+.18*q)+2,x0:x1].max(0)>.25).mean() for v in ys]))
        D_=[durch(*e_) for e_ in erg];Q_=np.median([e_[3] for e_ in erg]);L_=np.median([e_[1]-e_[0] for e_ in erg]);N_=np.median(D_);raus=[j for j,e_ in enumerate(erg) if e_[1]-e_[0]<.6*L_ and abs(e_[3]/Q_-1)>.07 and D_[j]<.85*N_]
        info['kein_system']=[[int(erg[j][0]),int(erg[j][2][0]),round(erg[j][3]/Q_,2),round(D_[j],2),round(float(N_),2)] for j in range(len(erg)) if erg[j][1]-erg[j][0]<.6*L_];erg=[e_ for j,e_ in enumerate(erg) if j not in raus]
    erg=ganze_systeme(erg,vor,info)
    if erg and vorlagen_kurz(erg):info['griffzeilen']=griffzeilen(erg,hintergrund(orig))
    # Ein echtes System ist auf ganzer Laenge gedruckt. Linien zwischen zwei Griffbildern, durch eine Textzeile oder quer ueber Boegen sind es nur stellenweise
    if erg:
        G_=hintergrund(orig);D_=[float(np.mean([(G_[max(0,int(round(v))-3):int(round(v))+4,int(x0):int(x1)].max(0)>.15).mean() for v in ys])) for x0,x1,ys,q in erg];N_=float(np.median(D_));info['liniendeckung']=round(N_,2)
        info['kein_system']=info.get('kein_system',[])+[[int(e_[0]),int(e_[2][0]),round(d_,2)] for e_,d_ in zip(erg,D_) if d_<.72*N_]
        erg=[e_ for e_,d_ in zip(erg,D_) if d_>=.72*N_]
        if erg:info['nebenlinien']=round(float(np.median([textzeile.masse(G_,*e_)[1] for e_ in erg])),2)
        import fuenf;erg,info['verrutscht']=fuenf.richten(G_,erg)              # Hilfslinien fuer eine Notenlinie gehalten?
    for x0,x1,ys,q in erg:
        t=[]
        for v in ys:
            sp=vor[int(v-.45*q):int(v+.45*q)+1,x0:x1]>.45;h=sp.sum(0);h=h[(h>0)&(h<.45*q)];t.append(np.median(h) if len(h) else 0)
        d=float(np.clip(np.median(t),.09*q,.15*q))
        if hohl is None:
            import geometrie;hohl=geometrie.loecher(b,q);dick=geometrie.dicht(b,q);fest=hohl|dick
        staerke.append(d);roh=[]
        for v in ys:
            c=int(round(v));sp=b[c-int(.45*q):c+int(.45*q)+1,x0:x1]>.25;h=sp.sum(0);h=h[(h>0)&(h<.45*q)];roh.append(np.median(h) if len(h) else d)
        grenz=1.6*float(np.median(roh))+1.5;T=.5*RASTER if RASTER>2.5 else 0.;HM=max(.42*q,min(2.2*RASTER,.45*q)) if T else .42*q
        for v in ys:
            r=int(round(.5*q));o=int(round(v))-r
            if o<0 or o+2*r+1>H:continue
            sp=b[o:o+2*r+1,x0:x1];an=sp>.12;tol=int(np.ceil(.16*q+.5*T));n=an.shape[1]
            # je Spalte den Lauf suchen, der die Linie trifft; ist er nur linienstark, ist es Linienrest und kommt weg
            nah=an[r-tol:r+tol+1];hat=nah.any(0);idx=np.where(nah,np.abs(np.arange(-tol,tol+1))[:,None],99).argmin(0)+r-tol;ob=idx.copy();un=idx.copy()
            for _ in range(int(max(grenz,HM))+2):
                t=hat&(ob>0)&an[np.maximum(ob-1,0),np.arange(n)];ob[t]-=1;t=hat&(un<2*r)&an[np.minimum(un+1,2*r),np.arange(n)];un[t]+=1
            # oertliche Linienstaerke: wo der Druck die Linie dicker zeigt, ist auch ihr Rest dicker
            lauf=un-ob+1.;mitte=(ob+un)/2+o-v;gu=hat&(lauf<=HM)&(np.abs(mitte)<=1+.2*q*.5+T);bl=max(4,int(1.5*q));nb=max(1,n//bl);oert=np.zeros(nb);breit=np.zeros(nb,bool)
            for j in range(nb):
                w_=slice(max(0,(j-3)*bl),(j+4)*bl);an_=gu[w_].sum()/max(1,hat[w_].sum());oert[j]=np.median(lauf[w_][gu[w_]]) if gu[w_].sum()>2.4*bl else 0;breit[j]=an_>.6 and gu[w_].sum()>3.5*bl
            gr=np.maximum(grenz,np.minimum(1.3*oert+1,HM))[np.minimum(np.arange(n)//bl,nb-1)];zu=np.maximum(0,.4*(gr-grenz))
            kurz=hat&(lauf<=gr)&(np.abs(mitte)<=1+.3*d+zu+T)
            if T:                                                     # grobe Vorlage: nur was in den Bildzeilen liegt, in denen die Linie hier wirklich laeuft; Balken und Koepfe ragen heraus
                duenn=hat&(lauf<=min(2.3*RASTER,HM))&(np.abs(mitte)<=1+.1*q+T);og=np.full(nb,r-d/2-1.);ug=np.full(nb,r+d/2+1.)
                for j in range(nb):
                    w_=slice(max(0,(j-3)*bl),(j+4)*bl);m_=duenn[w_]
                    if m_.sum()>.25*len(m_):og[j]=np.median(ob[w_][m_]);ug[j]=np.median(un[w_][m_])
                bj=np.minimum(np.arange(n)//bl,nb-1);kurz&=(ob>=og[bj]-2)&(un<=ug[bj]+2)
            linie=kurz&breit[np.minimum(np.arange(n)//bl,nb-1)]&(np.abs(mitte)<=1.5+.06*q+T)&~hohl[o+r,x0:x1];kurz=linie|kurz&~fest[o+r,x0:x1];dick[o+r-int(.25*q):o+r+int(.25*q)+1,x0:x1][:,linie]=False;lang=hat&~kurz;schutz=cv2.dilate(lang.astype(np.uint8)[None],np.ones((1,int(.16*q)|1),np.uint8))[0]>0
            yy=np.arange(2*r+1)[:,None];weg=(yy>=ob)&(yy<=un)&(kurz&(~schutz|(np.abs(yy+o-v)>d/2)));sp[weg]=0
            # Bogen oder Kopf beruehrt die Linie nur von einer Seite: Linienanteil abziehen
            seite=lang&((r-ob<=tol+1)^(un-r<=tol+1));band=(np.abs(yy+o-v)<=d/2+.6)&seite&~schutz&~fest[o+r,x0:x1];sp[band]=0
            neu+=int(((vor[int(round(v))-1:int(round(v))+2,x0:x1].max(0)<.3)).sum())
        gezogen.append((x0,x1,ys,q))
    if MERK and gezogen:np.savez(MERK,orig=orig,papier=np.array(papier,dtype=object),b=b.astype(np.float32),roh=vorbild.astype(np.float32),hohl=hohl,dick=dick,d=np.median(staerke),l=np.array(gezogen,dtype=object))
    if gezogen and form:
        import geometrie;info.update(geometrie.glaetten(b,float(np.median([g[3] for g in gezogen])),gezogen,hohl,dick,vorbild,hintergrund(orig)));gezogen=geometrie.LINIEN
    d=float(np.median(staerke)) if staerke else 0
    for x0,x1,ys,q in gezogen:
        for v in ys:
            o=int(v)-int(d)-2;sp=b[o:o+2*int(d)+6,max(0,int(round(x0))):int(round(x1))+1];np.maximum(sp,np.clip(d/2+.5-np.abs(np.arange(o,o+len(sp))[:,None]-v),0,1),out=sp)
    info['linie_ergaenzt']=round(neu/max(1,sum(5*(b_-a_) for a_,b_,_,_ in erg)),3);info['nachher']=len(erg)
    LETZT[0]=orig
    return (255*(1-b)).astype(np.uint8),(255*(1-vor)).astype(np.uint8),info
