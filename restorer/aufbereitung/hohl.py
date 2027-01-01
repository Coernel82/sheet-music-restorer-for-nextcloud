"""Hohle Koepfe, Punkte und fehlende Haelse: messen, je Seite mitteln, sauber zeichnen."""
import cv2,numpy as np,functools
import geometrie as G
GRAU=[];GRAUHALS=[]
def maske(P,g,cx=0.,cy=0.):return _maske(tuple(P),tuple(map(type,P)),g,cx,cy)
@functools.lru_cache(512,typed=True)                                # dieselben Lagen bei jedem Kopf; der Typ bestimmt die Rechengenauigkeit
def _maske(P,typen,g,cx,cy):
    """P=(A,C,T,a,c,t): aeussere und innere Ellipse -> normierte Abstaende"""
    A,C,T,a,c,t=P;yy,xx=np.mgrid[-g:g+1,-g:g+1].astype(np.float32);x=xx-cx;y=yy-cy
    d=np.sqrt(((x*np.cos(T)+y*np.sin(T))/A)**2+((-x*np.sin(T)+y*np.cos(T))/C)**2);i=np.sqrt(((x*np.cos(t)+y*np.sin(t))/a)**2+((-x*np.sin(t)+y*np.cos(t))/c)**2);d.flags.writeable=i.flags.writeable=False;return d,i
def soll(P,g):
    """gezeichnetes Bild des Kopfes, weiche Kante, 1=Tinte"""
    d,i=maske(P,g);return np.clip((1-d)*min(P[0],P[1])+.5,0,1)*(1-np.clip((1-i)*min(P[3],P[4])+.5,0,1))
def linienband(linien,H,W,q,b=.12):
    m=np.zeros((H,W),bool)
    for a,z,ys,_ in linien:
        for v in ys:m[max(0,int(round(v-b*q))):int(round(v+b*q))+1,max(0,a):z]=True
    return m
def finde(b,q,P,band,ringmin=.70):
    g=int(max(P[0],P[1])*1.15)+2;d,i=maske(P,g);R=((d<.97)&(i>1.12)).astype(np.float32);L=(i<.82).astype(np.float32);R/=R.sum();L/=L.sum()
    f=np.minimum(b,1).astype(np.float32);r=cv2.filter2D(f,-1,R,borderType=cv2.BORDER_CONSTANT);l=cv2.filter2D(f,-1,L,borderType=cv2.BORDER_CONSTANT)
    w=r-l;w[(r<ringmin)|(l>.5)]=0;m=(w>.42)&(w>=cv2.dilate(w,np.ones((int(.5*q)|1,int(.7*q)|1))));n,_,_,ce=cv2.connectedComponentsWithStats(m.astype(np.uint8));return [tuple(c) for c in ce[1:]]
def pruefe(b,k,P,band,rmin=.84,lmax=.2,gross=2):
    """Lage nachstellen, Linienbereich nicht mitzaehlen"""
    H,W=b.shape;g=int(max(P[0],P[1])*1.4)+2;x,y=int(round(k[0])),int(round(k[1]))
    if min(x,y)<g+gross+1 or x+g+gross+2>W or y+g+gross+2>H:return None
    best=None
    for s in(1.,.5):
        mx,my=(0,0) if best is None else best[1:3];z=gross if s==1 else 1
        for dy in np.arange(-z,z+.1)*s+my:
            for dx in np.arange(-z,z+.1)*s+mx:
                d,i=maske(P,g,dx,dy);a=b[y-g:y+g+1,x-g:x+g+1];fr=~band[y-g:y+g+1,x-g:x+g+1];r=(d<.95)&(i>1.12)&fr;l=(i<.8)&fr
                if r.sum()<10 or l.sum()<4:continue
                rr,ll=(a[r]>.4).mean(),(a[l]>.45).mean();au=(d>1.12)&(d<1.35)&fr;aa=(a[au]>.45).mean() if au.any() else 0;v=rr-ll-.15*aa
                if best is None or v>best[0]:best=(v,dx,dy,rr,ll,aa)
    if best is None or best[3]<rmin or best[4]>lmax or best[5]>.62:return None
    return x+best[1],y+best[2]
def anpassen(b,ks,P,band):
    """mittlere Form aller Funde (Median, ohne Linien) und dazu passende Ellipsen"""
    g=int(max(P[0],P[1])*1.25)+2;S=[]
    for cx,cy in ks[:60]:
        a=cv2.getRectSubPix(b.astype(np.float32),(2*g+1,2*g+1),(float(cx),float(cy)));m=cv2.getRectSubPix(band.astype(np.uint8)*255,(2*g+1,2*g+1),(float(cx),float(cy)));a=a.copy();a[m>20]=np.nan;S.append(a)
    with np.errstate(all='ignore'):
        import warnings
        with warnings.catch_warnings():warnings.simplefilter('ignore');M=np.nanmedian(np.array(S),0)
    ok=np.isfinite(M);d,_=maske(P,g);ok&=d<1.12;ziel=np.where(ok,M,0);P=np.array(P,float);f=lambda p:float(((soll(p,g)-ziel)[ok]**2).mean());v=f(P);sch=np.array([1,1,.12,1,1,.15])
    for _ in range(40):
        neu=False
        for j in range(6):
            for s in(1,-1):
                p=P.copy();p[j]+=s*sch[j]
                if min(p[0],p[1],p[3],p[4])<1.5 or p[3]>p[0]*.95 or p[4]>p[1]*.9:continue
                w=f(p)
                if w<v-1e-6:P,v,neu=p,w,True
        if not neu:
            sch=sch/2
            if sch[0]<.1:break
    return tuple(P),v,M
def hals_passt(k,A,q,se):
    """Halbe: Hals rechts geht nach oben, links nach unten (ein b hat ihn links nach oben)"""
    cx,cy=k
    for x0,y0,x1,y1,t in se:
        x=np.interp(cy,[y0,y1],[x0,x1])
        if not .55*A<abs(x-cx)<1.3*A or not y0-.7*q<cy<y1+.7*q:continue
        if x>cx and cy-y0>1.3*q or x<cx and y1-cy>1.3*q:return True
    return False
def grauhals(vorlage,k,A,q,band):
    """blasser Hals im Graubild: rechts nach oben oder links nach unten auf ganzer Laenge dunkler als daneben -> Anteil der Zeilen, x, Ende"""
    H,W=vorlage.shape;cx,cy=k;best=(0.,0,0);s=max(2,int(round(.25*q)))
    for ri in(1,-1):
        ys=np.arange(int(cy-3*q),int(cy-.7*q)) if ri>0 else np.arange(int(cy+.7*q),int(cy+3*q))
        if ys[0]<0 or ys[-1]>=H:continue
        for x in range(int(cx+ri*.93*A-.22*q),int(cx+ri*.93*A+.22*q)+1):
            if x-s-1<0 or x+s+2>W:continue
            f=~band[ys,x]
            if f.sum()<.8*q:continue
            y=ys[f];m=vorlage[y,x-1:x+2].max(1);l=vorlage[y,x-s-1:x-s+2].max(1);r=vorlage[y,x+s-1:x+s+2].max(1);an=float((m-np.maximum(l,r)>.06).mean())
            if an<=best[0]:continue
            e=y0=int(cy+(-ri)*3*q);leer=0                                      # so weit der Strich ohne groessere Luecke reicht
            while 0<=y0<H and abs(y0-cy)<5*q and leer<.3*q:
                if band[y0,x] or vorlage[y0,x-1:x+2].max()-max(vorlage[y0,x-s-1:x-s+2].max(),vorlage[y0,x+s-1:x+s+2].max())>.06:leer=0 if not band[y0,x] else leer;e=y0 if not band[y0,x] else e
                else:leer+=1
                y0-=ri
            best=(an,x,e)
    return best
def nahe_system(k,q,linien,r=6):return any(a-q<k[0]<z+q and v[0]-r*q<k[1]<v[-1]+r*q for a,z,v,_ in linien)
def hohle(b,q,F,se,linien,volle):
    H,W=b.shape;band=linienband(linien,H,W,q);A,C,T=F if F else (.66*q,.47*q,-.45);aus=[]
    def frei(k,kk,f):return all(((k[0]-o[0])/(f*A))**2+((k[1]-o[1])/(f*C))**2>1 for o in kk)
    for art,P in(('halbe',(A,C,T,.80*A,.42*C,T-.08)),('ganze',(.86*q,.50*q,0.,.40*q,.27*q,1.05))):
        lauf=0;ks=[]
        while lauf<2:
            ks=[]
            for k in finde(b,q,P,band):
                k=pruefe(b,k,P,band,*((.80,.28) if lauf==0 else (.84,.22)))
                if k is None or not nahe_system(k,q,linien) or any(x0-.5*q<k[0]<x0+2.3*q and v[0]-.3*q<k[1]<v[-1]+.3*q for x0,_,v,_ in linien) or not frei(k,volle,.9) or not frei(k,ks,1.) or not all(frei(k,z[1],1.) for z in aus):continue
                if art=='halbe' and not hals_passt(k,P[0],q,se):continue
                ks.append(k)
            if lauf==1 or len(ks)<3:break
            P0=P;P,v,_=anpassen(b,ks,P,band)
            if v>.05 or not .8<P[0]/P0[0]<1.25 or not .75<P[1]/P0[1]<1.3:ks=[];break
            lauf+=1
        if lauf==1 and ks:aus.append((P,ks,art))
    return aus
def zugelaufen(vorlage,k,F,q,linien):
    """Halbe und Ganze auf einer Linie, deren Loch fast zugelaufen ist: uebrig sind zwei helle Reste, einer ueber und einer unter der Linie. Ein koernig
    gedruckter voller Kopf hat dagegen viele kleine Fehlstellen. -> (hohl, unklar): unklar bleibt, wie es gedruckt ist"""
    A,C,T=F;g=int(A)+2;yy,xx=np.mgrid[-g:g+1,-g:g+1];r=np.hypot((xx*np.cos(T)+yy*np.sin(T))/A,(-xx*np.sin(T)+yy*np.cos(T))/C);innen=r<.78;n_=innen.sum()
    V=cv2.GaussianBlur(np.clip(vorlage,0,1).astype(np.float32),(0,0),max(.02*q,.3));M=[]
    for c in k:
        x,y=int(round(c[0])),int(round(c[1]))
        if min(x,y)<g:continue
        w=V[y-g:y+g+1,x-g:x+g+1]
        if w.shape!=r.shape:continue
        dunkel=float(np.median(w[r<.85]))
        if dunkel<.3:continue
        n,l,st,ce=cv2.connectedComponentsWithStats(((w<.5*dunkel)&innen).astype(np.uint8))
        f=[(st[j,4]/n_,float(w[l==j].min())/dunkel,(ce[j][1]-g)/q) for j in range(1,n) if st[j,4]>.006*n_]
        if not f:continue
        L=[v for a,b,v,_ in linien if a-q<x<b+q];d=9.
        if L:v=min(L,key=lambda v:max(v[0]-y,y-v[-1],0));t=(y-v[0])/((v[-1]-v[0])/(len(v)-1));d=abs(t-round(t))
        M.append((c,f,d))
    if sum(len(f)>2 for _,f,_ in M)>max(2,.25*len(M)):return [],[]       # die ganze Seite ist koernig
    hohl=[];rest=[]
    for c,f,d in M:
        o=max((e for e in f if e[2]<-.08),default=None);u=max((e for e in f if e[2]>.08),default=None)
        if d<.27 and len(f)<=3 and o and u and o[0]+u[0]>.05 and min(o[0],u[0])>.012 and o[1]<.42 and u[1]<.42:hohl.append(c)
        elif d<.27 and len(f)<=2 and max(f)[0]>.03 and max(f)[1]<.35:rest.append(c)
    return hohl,rest if len(hohl)>=3 else []
def blasse(vorlage,q,P,art,ks,se,linien,volle,andere,F,grenze=.62,zeig=None):
    """Hohle Koepfe, die im Scan nur stellenweise schwarz sind: die gemittelte Form der Seite am Graubild vergleichen"""
    H,W=vorlage.shape;band=linienband(linien,H,W,q);A,C=F[0],F[1];g=int(max(P[0],P[1])*1.4)+1;S=cv2.GaussianBlur(np.clip(vorlage,0,1).astype(np.float32),(0,0),.05*q);T=cv2.GaussianBlur(soll(P,g).astype(np.float32),(0,0),.05*q);aus=[]
    frei=lambda k,kk,f:all(((k[0]-o[0])/(f*A))**2+((k[1]-o[1])/(f*C))**2>1 for o in kk)
    d,i=maske(P,g);innen=i<.75;ring=(d<.95)&(i>1.1)
    da={};mitte=lambda v:np.add.reduce(v)/v.dtype.type(v.size)          # wie v.mean()
    def guete(x,y):
        x,y=int(round(x)),int(round(y))
        if (x,y) not in da:da[x,y]=_guete(x,y)                       # Nachbarfunde pruefen dieselben Lagen
        return da[x,y]
    def _guete(x,y):
        if min(x,y)<g or x+g>=W or y+g>=H:return None
        a=S[y-g:y+g+1,x-g:x+g+1];m=~band[y-g:y+g+1,x-g:x+g+1]&(d<1.35)
        if m.sum()<40 or (ring&m).sum()<10 or (innen&m).sum()<4:return None
        u=a[m];u=u-mitte(u);v=T[m];v=v-mitte(v);n=float(np.sqrt((u*u).sum()*(v*v).sum()));return float((u*v).sum()/max(n,1e-6)),float(mitte(a[ring&m])),float(mitte(a[innen&m]))
    r=cv2.matchTemplate(S,T,cv2.TM_CCOEFF_NORMED);r=cv2.copyMakeBorder(r,g,g,g,g,cv2.BORDER_CONSTANT,value=-1)[:H,:W];ys,xs=np.nonzero((r>.45)&(r>=cv2.dilate(r,np.ones((int(.5*q)|1,int(.7*q)|1)))));K=[]
    for x,y in zip(xs,ys):
        if not nahe_system((x,y),q,linien):continue
        b_=max(((v,x+dx,y+dy) for dy in range(-3,4) for dx in range(-3,4) if (v:=guete(x+dx,y+dy))),default=None)
        if b_ is None or b_[0][0]<grenze or b_[0][1]<.3 or b_[0][2]>.55*b_[0][1]:continue
        K.append((b_[0][0],float(b_[1]),float(b_[2])))
    K.sort(reverse=True)
    for v,x,y in K:
        k=(x,y)
        if any(x0-.5*q<x<x0+2.3*q and t[0]-.3*q<y<t[-1]+.3*q for x0,_,t,_ in linien) or not frei(k,volle,.9) or not frei(k,ks+aus,1.) or not frei(k,andere,1.):continue
        nachbar=any(abs(x-o[0])<.35*A and .8*q<abs(y-o[1])<4.2*q for o in ks+aus) or any(abs(x-o[0])<.35*A and .8*q<abs(y-o[1])<1.7*q for o in volle)
        if art=='halbe' and not hals_passt(k,P[0],q,se) and not(nachbar and v>grenze+.03):
            if v<.74:continue
            h_,hx,he=grauhals(vorlage,k,P[0],q,band)
            if zeig is not None:GRAU.append((round(x),round(y),round(v,2),round(h_,2)))
            if h_<.8:continue
            GRAUHALS.append((hx,min(he,y),hx,max(he,y)))
        if zeig is not None:zeig.append((k,v))
        aus.append(k)
    return aus
def im_akkord(vorlage,q,P,ks,linien,volle,andere,A,C):
    """Akkord aus Halben oder Ganzen in Terzen: die Koepfe beruehren sich, und eine Hilfslinie laeuft durch die Mitte. Genau einen Linienabstand ueber und unter
    jedem Kopf nachsehen und nur dort vergleichen, wo weder Nachbarkopf noch Linie liegt"""
    H,W=vorlage.shape;V=np.clip(vorlage,0,1);aus=[];g=int(max(P[0],P[1])*1.4)+3;band=linienband(linien,H,W,q);yy,xx=np.mgrid[-g:g+1,-g:g+1]
    frei=lambda k,kk,f:all(((k[0]-o[0])/(f*A))**2+((k[1]-o[1])/(f*C))**2>1 for o in kk);offen=list(ks)
    def auf_linie(x,y):
        """Kopf auf einer Linie oder Hilfslinie; sonst sitzt er im Zwischenraum, und nichts darf seinen seitlichen Rand verdecken"""
        L=[v for a,b,v,_ in linien if a-q<x<b+q]
        if not L:return True
        v=min(L,key=lambda v:max(v[0]-y,y-v[-1],0));w=(y-v[0])/((v[-1]-v[0])/(len(v)-1));return abs(w-round(w))<.25
    while offen:
        kx,ky=offen.pop(0)[:2]
        for s in(-1,1):
            best=None;mitte=.15*q if auf_linie(kx,ky+s*q) else -1
            for dy in np.arange(-.14*q,.141*q,1.):
                for dx in np.arange(-.12*q,.121*q,1.):
                    x,y=kx+dx,ky+s*q+dy;X,Y=int(round(x)),int(round(y))
                    if min(X,Y)<g+1 or X+g+2>W or Y+g+2>H:continue
                    d,i=maske(P,g,x-X,y-Y);a=V[Y-g:Y+g+1,X-g:X+g+1];m=(np.abs(yy)>mitte)&~band[Y-g:Y+g+1,X-g:X+g+1]
                    for o in ks+aus+list(volle):
                        if abs(o[0]-X)<2.5*q and abs(o[1]-Y)<2*q:m&=maske(P,g,o[0]-X,o[1]-Y)[0]>1.12
                    r=(d<.93)&(i>1.15)&m;l=(i<.78)&m;R=(d<.93)&(i>1.15)&(np.abs(yy)>mitte)
                    if r.sum()<max(12,.3*R.sum()) or l.sum()<6:continue
                    rr,ll=float((a[r]>.45).mean()),float((a[l]>.45).mean())
                    for S in(xx<0,xx>0):                              # linker und rechter Rand muessen beide gedruckt sein
                        if (r&S).sum()>=5:rr=min(rr,float((a[r&S]>.45).mean())+.03)
                    if best is None or rr-ll>best[0]:best=(rr-ll,x,y,rr,ll)
            if best and best[3]>.85 and best[4]<.22 and nahe_system(best[1:3],q,linien) and frei(best[1:3],ks+aus,.9) and frei(best[1:3],volle,.9) and frei(best[1:3],andere,.9):
                aus.append((best[1],best[2]));offen.append((best[1],best[2]))
    return aus
def aus_grau(vorlage,q,F,se,linien,volle,andere):
    """Seite ohne sicher gedruckte Halbe: mit der ueblichen Form am Graubild suchen, dann die Form der Seite anpassen"""
    A,C,T=F;P=(A,C,T,.80*A,.42*C,T-.08);ks=blasse(vorlage,q,P,'halbe',[],se,linien,volle,andere,F,grenze=.74)
    if len(ks)<2:return []
    band=linienband(linien,*vorlage.shape,q);N,v,_=anpassen(np.clip(vorlage,0,1),ks,P,band)
    if v>.05 or not .8<N[0]/P[0]<1.25 or not .75<N[1]/P[1]<1.3:return []
    return [(N,ks,'halbe')]
def ringform(cx,cy,P):
    A,C,T,a,c,t=P;return [G.ell(cx,cy,A,C,T),G.ell(cx,cy,a,c,t)[::-1]]
def ring_zeichnen(b,cx,cy,P):
    A,C,T=P[:3];H,W=b.shape;g=int(max(A,C)*1.4)+3;x0,y0=int(cx)-g,int(cy)-g
    if x0<0 or y0<0 or x0+2*g+1>W or y0+2*g+1>H:return False
    r=b[y0:y0+2*g+1,x0:x0+2*g+1];yy,xx=np.mgrid[y0:y0+2*g+1,x0:x0+2*g+1];u=(xx-cx)*np.cos(T)+(yy-cy)*np.sin(T);v=-(xx-cx)*np.sin(T)+(yy-cy)*np.cos(T);d=np.sqrt((u/A)**2+(v/C)**2)
    au=((r>.12)&(d>.99)).astype(np.uint8);n,l=cv2.connectedComponents(au);weit=np.unique(l[(d>1.28)&(au>0)]);r[(au>0)&~np.isin(l,weit)]=0;r[d<=.99]=0;return True
def linienrest(x,y,q,linien,vorlage):
    """dunkle Stelle einer Notenlinie: genau auf der Linie und ohne Tinte darueber und darunter"""
    if vorlage is None or min((abs(y-v) for z in linien for v in z[2] if z[0]-q<x<z[1]+q),default=9e9)>.2*q:return False
    x,y,h,w=int(round(x)),int(round(y)),int(.22*q),max(1,int(.12*q));f=lambda v:vorlage[max(0,v-1):v+2,max(0,x-w):x+w+1].mean()
    return min(f(y-h),f(y+h))<.2
def auf_linie(x,y,q,linien):
    """Mitte genau auf einer Notenlinie?"""
    return any(z[0]-.3*q<x<z[1]+.3*q and abs(y-v)<.2*q for z in linien for v in z[2])
def punkte(b,q,koepfe,linien,vorlage=None):
    """Verlaengerungspunkte rechts neben Koepfen (auch doppelte): gleich grosse Kreise"""
    n,l,st,ce=cv2.connectedComponentsWithStats((b>.4).astype(np.uint8));w,h,a=st[:,2],st[:,3],st[:,4];g=(w>.24*q)&(w<.62*q)&(h>.24*q)&(h<.62*q)&(a>.66*w*h)&(np.abs(w-h)<.16*q);g[0]=False;c=[(ce[j][0],ce[j][1],np.sqrt(a[j]/np.pi),j) for j in np.flatnonzero(g)];ok=[]
    for p in [p for p in c if linienrest(p[0],p[1],q,linien,vorlage)]:c.remove(p);b[l==p[3]]=0
    K=np.array(koepfe) if len(koepfe) else np.zeros((0,2))
    for p in [p for p in c if auf_linie(p[0],p[1],q,linien)]:        # ein Verlaengerungspunkt steht immer im Zwischenraum: auf der Linie ist es ein Bogenanfang oder ein Fleck
        c.remove(p)
        if p[2]<.31*q and len(K) and ((p[0]-K[:,0]>.6*q)&(p[0]-K[:,0]<2.6*q)&(np.abs(p[1]-K[:,1])<.85*q)).any():b[l==p[3]]=0
    for stufe in range(2):
        for p in c:
            if any(p[3]==o[3] for o in ok):continue
            if stufe==0:t=len(K) and ((p[0]-K[:,0]>.8*q)&(p[0]-K[:,0]<2.6*q)&(np.abs(p[1]-K[:,1])<.85*q)).any()
            else:t=any(.4*q<p[0]-o[0]<1.3*q and abs(p[1]-o[1])<.2*q for o in ok)
            if t:ok.append(p)
    if len(ok)<3:return []
    r=np.array([o[2] for o in ok]);m,s=G.streuung(r);ok=[o for o in ok if abs(o[2]-m)<max(3.5*s,.18*m)]
    for o in ok:
        x,y,w_,h_,_=st[o[3]];z=b[max(0,y-2):y+h_+2,max(0,x-2):x+w_+2];lz=l[max(0,y-2):y+h_+2,max(0,x-2):x+w_+2];z[(lz==o[3])|(lz==0)]=0
    for j in range(1,n):                                            # kleiner Rest eines Bogens neben einem Punkt saehe wie eine zweite Punktierung aus
        if a[j]<.45*np.pi*m*m and w[j]<.6*q and any(.4*q<ce[j][0]-o[0]<1.7*q and abs(ce[j][1]-o[1])<.45*q for o in ok):x,y,w_,h_,_=st[j];b[max(0,y-3):y+h_+3,max(0,x-3):x+w_+3]=0
    return [(o[0],o[1],m) for o in ok]
def hals_suchen(b,q,koepfe,A,se,md):
    """Koepfe ohne Hals: am Kopfrand gezielt nach einem (auch lueckenhaften) Strich suchen"""
    neu=[];H,W=b.shape;V=(b>.08)
    for cx,cy in koepfe:
        if any(.45*A<abs(np.interp(cy,[s[1],s[3]],[s[0],s[2]])-cx)<1.4*A and s[1]-.4*q<cy<s[3]+.4*q for s in se+neu):continue
        best=None
        for ri in(1,-1):          # rechts hoch, links runter
            for x in range(int(cx+ri*.93*A-.2*q),int(cx+ri*.93*A+.2*q)+1):
                if not max(2,int(.3*q)-1)<x<W-max(3,int(.3*q)):continue
                ya,yz=(int(cy-5*q),int(cy-.35*q)) if ri>0 else (int(cy+.35*q),int(cy+5*q))
                if ya<0 or yz>=H:continue
                z=V[ya:yz,x-1:x+2].any(1);k=int(.3*q);bre=(V[ya:yz,x-k]&V[ya:yz,x+k]);z=z[::-1] if ri>0 else z
                luecke=0;end=0;an=0
                for i,t in enumerate(z):
                    if t:luecke=0;end=i;an+=1
                    else:
                        luecke+=1
                        if luecke>.42*q:break
                if end>1.7*q and an>.6*end and bre[:].mean()<.5 and (best is None or an>best[0]):best=(an,x,ri,end)
        if best:
            _,x,ri,end=best;neu.append((x,int(cy-.35*q-end),x,int(cy),md) if ri>0 else (x,int(cy),x,int(cy+.35*q+end),md))
    return neu
def systemstriche(b,q,linien,se,md):
    """gepunkteter Strich am Anfang oder Ende zwischen zwei Systemen"""
    neu=[];V=b>.08;L=sorted(linien,key=lambda z:z[2][0])
    for o,u in zip(L,L[1:]):
        ya,yz=int(o[2][0]),int(u[2][-1]);za,zz=int(o[2][-1]+.3*q),int(u[2][0]-.3*q)
        if not 1.5*q<zz-za<14*q:continue
        for xo,xu in((o[0],u[0]),(o[1],u[1])):
            if abs(xo-xu)>.8*q:continue
            if any(abs((s[0]+s[2])/2-(xo+xu)/2)<.5*q and s[1]<za+q and s[3]>zz-q for s in se):continue
            best=(0,0)
            for x in range(int(min(xo,xu)-.45*q),int(max(xo,xu)+.45*q)+1):
                if 2<x<b.shape[1]-3:best=max(best,(V[za:zz,x-1:x+2].any(1).mean(),x))
            if best[0]>.5:neu.append((best[1],ya,best[1],yz,md))
    return neu
def zweiter_balken(b,x,y,t,q):
    """Faengt oder endet der Strich so dick wie ein Balken und laeuft dort ein gleich dicker Strich parallel daneben, ist es der zweite Balken einer Gruppe: Boegen laufen duenn aus"""
    H=b.shape[0]
    for seite in(1,-1):
        rand=x.min() if seite>0 else x.max();nah=np.abs(x-rand)<1.3*q;xs,ys,ts=x[nah],y[nah],t[nah]
        if len(np.unique(xs))<.9*q:continue
        aussen=np.abs(xs-rand)<.35*q;dick=float(np.median(ts))
        if dick<.17*q or float(np.median(ts[aussen]))<.75*dick:continue
        for ri in(-1,1):
            D=[];T=[]
            for a,v in zip(xs.astype(int),ys):
                u0,u1=sorted((v+ri*.42*q,v+ri*1.25*q));u0,u1=max(0,int(u0)),min(H,int(u1)+1);e=np.diff(np.r_[0,(b[u0:u1,a]>.4).astype(np.int8),0]);L=[(o+u0,u+u0) for o,u in zip(np.flatnonzero(e==1),np.flatnonzero(e==-1)) if u-o>=.6*dick]
                if L:o,u=min(L,key=lambda r:abs((r[0]+r[1])/2-v));D.append((o+u-1)/2-v);T.append(u-o)
            if len(D)>=.85*len(xs) and .6*dick<=np.median(T)<=1.7*dick and np.percentile(np.abs(np.array(D)-np.median(D)),85)<.1*q+.5:return True
    return False
def baender(b,roh,q,linien,sperre):
    """Halte- und Bindeboegen, die an Notenlinien entlanglaufen: Stuecke zusammenfassen, eine Kurve, die ueberall Tinte im Original hat"""
    H,W=b.shape;m=(b>.25)&~sperre;c,s,e=G.laeufe(m,0);ok=(e-s)<=.45*q;c,s,e=c[ok],s[ok],e[ok];U=np.zeros((H,W),np.uint8)
    for x,a,z in zip(c,s,e):U[a:z,x]=1
    band=linienband(linien,H,W,q,.3);ver=cv2.morphologyEx(U,cv2.MORPH_CLOSE,np.ones((int(.2*q)|1,int(2.4*q)|1),np.uint8))|U;n,l,st,_=cv2.connectedComponentsWithStats(ver);lab=l[s,c];o=np.lexsort((c,lab));lab,c,s,e=lab[o],c[o],s[o],e[o];gr=np.searchsorted(lab,np.arange(n+1));zahl=0
    imb=np.bincount(l[band&(U>0)],minlength=n)
    ys_=[(la,lb,v) for la,lb,ys,_ in linien for v in ys]
    for j in range(1,n):
        x0,y0,w,h,_=st[j]
        if w<1.6*q or h>.6*w or h>3*q or imb[j]<.12*q*q:continue
        a,z=gr[j],gr[j+1];x=c[a:z].astype(float);ym=(s[a:z]+e[a:z]-1)/2;t=(e[a:z]-s[a:z]).astype(float);frei=np.ones(len(x),bool)
        for la,lb,v in ys_:
            if y0-q<v<y0+h+q:frei&=~((x>=la)&(x<=lb)&(np.abs(ym-v)<.17*q))
        if frei.sum()<.22*w or len(np.unique(x[frei]))<.2*w:continue
        n_=(x-x0)/w*2-1;best=None
        for gd in(2,4):
            g=frei.copy()
            for _ in range(5):
                if g.sum()<gd*5:break
                p=np.polyfit(n_[g],ym[g],gd);r=np.abs(ym-np.polyval(p,n_));g=frei&(r<max(1.3,2.5*np.median(r[frei])))
            else:
                if g.sum()>.75*frei.sum() and np.percentile(r[g],90)<.05*q+.5:best=(p,g);break
        if best is None:continue
        p,g=best;X=np.arange(x[g].min(),x[g].max()+1)
        if zweiter_balken(b,x[g],ym[g],t[g],q):continue
        if len(X)<1.6*q:continue
        N=(X-x0)/w*2-1;Y=np.polyval(p,N);yi=np.round(Y).astype(int);xi=X.astype(int)
        if yi.min()<2 or yi.max()>=H-2:continue
        # Enden nur so weit, wie neben den Notenlinien Tinte liegt
        auf=np.zeros(len(X),bool)
        for la,lb,v in ys_:auf|=(X>=la)&(X<=lb)&(np.abs(Y-v)<.2*q)
        hat=(np.maximum.reduce([b[yi+k,xi] for k in(-2,-1,0,1,2)])>.2)&~auf;w_=max(3,int(.2*q));fest=np.flatnonzero(np.convolve(hat,np.ones(w_),'same')>.7*w_)
        if len(fest)<.3*q:continue
        i0,i1=max(0,int(fest[0]-.15*q)),min(len(X),int(fest[-1]+.15*q)+1);X,Y,N,yi,xi=X[i0:i1],Y[i0:i1],N[i0:i1],yi[i0:i1],xi[i0:i1]
        if len(X)<1.6*q:continue
        tr=np.maximum.reduce([roh[yi+k,xi] for k in(-1,0,1)])>.2;kr=np.gradient(np.gradient(Y,X),X)
        if tr.mean()<.93 or np.abs(np.gradient(Y,X)).max()>1 or (kr>0).any() and (kr<0).any() and min((kr>1e-4).mean(),(kr<-1e-4).mean())>.15:continue
        if abs(np.median(kr))*len(X)**2/8<.12*q:continue        # gerade am Notenliniensystem entlang: kein Bogen
        tm=np.median(t[g]);sch=np.sin(np.pi*np.clip((X-X[0])/(X[-1]-X[0]),0,1))**.6;D=np.clip(tm*(.55+.6*sch),1.6,None)
        for xx,yy,dd in zip(xi,Y,D):
            r=int(dd/2+.12*q)+1;o_,u_=int(yy)-r,int(yy)+r+1;sp=b[max(0,o_):u_,xx];sf=sperre[max(0,o_):u_,xx];sp[~sf]=0
        G.flaeche(b,np.concatenate([np.stack([X,Y-D/2],1),np.stack([X,Y+D/2],1)[::-1]])[::1]);G.KURVEN.append((X.astype(float),Y,D,len(G.FORMEN)-1));zahl+=1
    return zahl
def durchlaufend(k,A,q,se,koepfe,linien):
    """Ein Hals endet an seinem Kopf (rechts nach oben, links nach unten); ein Taktstrich laeuft vorbei. True: jeder Strich am Rand durchmisst das ganze
    System und laeuft am Kopf vorbei, ohne dass irgendwo ein weiterer Kopf an ihm haengt (Oktaven; Sekunden sitzen auf der anderen Seite)"""
    cx,cy=k[:2];n=0;S=[(float(np.interp(cy,sorted((s[1],s[3])),(s[0],s[2]) if s[1]<=s[3] else (s[2],s[0]))),min(s[1],s[3]),max(s[1],s[3])) for s in se]
    sys_=[v for a,z,v,_ in linien if a-q<cx<z+q and v[0]-q<cy<v[-1]+q]
    if not sys_:return False
    for x,y0,y1 in S:
        if not .55*A<abs(x-cx)<1.3*A or not y0-.3*q<cy<y1+.3*q:continue
        for _ in range(6):                                           # im blassen Druck zerfaellt ein Strich in Stuecke
            nah=[t for t in S if abs(t[0]-x)<.25*q and t[1]<y1+1.3*q and t[2]>y0-1.3*q];a,z=min(t[1] for t in nah),max(t[2] for t in nah)
            if (a,z)==(y0,y1):break
            y0,y1=a,z
        if y0>sys_[0][0]+.5*q or y1<sys_[0][-1]-.5*q or (y1-cy if x>cx else cy-y0)<1.3*q:return False
        if not any(abs(y0-v[0])<.6*q for _,_,v,_ in linien) or not any(abs(y1-v[-1])<.6*q for _,_,v,_ in linien):return False      # Taktstriche enden an Notensystemen, Haelse irgendwo
        if any(abs(o[0]-x)<1.4*A and y0-1.2*q<o[1]<y1+1.2*q and max(abs(o[0]-cx),abs(o[1]-cy))>.3*q for o in koepfe):return False
        n+=1
    return n>0
