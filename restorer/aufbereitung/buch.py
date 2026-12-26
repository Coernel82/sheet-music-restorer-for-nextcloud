"""Spuren vom Buch- und Heftscan am Blattrand: schwarze Scanraender, Falzschatten, Lochreihen und Spiralen der Ringheftung.
Arbeitet auf dem Graubild vor allem anderen und setzt nur gefundene Stellen auf Papierweiss."""
import cv2,numpy as np
def _noten(m,mm):
    """Kasten je Notensystem (auch liegend): dort wird nie geloescht"""
    aus=np.zeros_like(m)
    for a,z in((m,False),(m.T.copy(),True)):
        li=cv2.morphologyEx(cv2.morphologyEx(a,cv2.MORPH_CLOSE,np.ones((1,5),np.uint8)),cv2.MORPH_OPEN,np.ones((1,int(18*mm)),np.uint8))
        li[cv2.morphologyEx(a,cv2.MORPH_OPEN,np.ones((max(3,int(1.6*mm)),)*2,np.uint8))>0]=0          # Flaechen sind keine Linien
        b=cv2.morphologyEx(li,cv2.MORPH_CLOSE,np.ones((int(3.2*mm),1),np.uint8));n,l,st,_=cv2.connectedComponentsWithStats(b);k=np.zeros_like(a)
        for x,y,w,h,f in st[1:]:
            if h>4*mm and w>25*mm:
                q=li[y:y+h,x:x+w].max(1);q=int((np.diff(q.astype(int),prepend=0)==1).sum())
                if q>=4:k[max(0,y-int(2*mm)):y+h+int(2*mm),max(0,x-int(.6*mm)):x+w+int(.6*mm)]=1
        aus|=k.T if z else k
    return aus
def gleich(a,st,z,g):
    """Wie aehnlich sind sich die Flecken? Schnitt/Vereinigung mit ihrem Mittelbild: Loecher ~ gleich, Ziffern und Notenzeilen nicht"""
    w,h=[int(np.median([st[i][q] for i in g]))+4 for q in(2,3)];A=np.pad(a,((h,h),(w,w)));B=np.array([A[int(z[i][1]+h/2):int(z[i][1]+h/2)+h,int(z[i][0]+w/2):int(z[i][0]+w/2)+w] for i in g]).astype(float);M=np.median(B,0)
    return float(np.median(np.minimum(B,M).sum((1,2))/np.maximum(np.maximum(B,M).sum((1,2)),1)))
MESS=[]
def _dicht(y,mm):
    d=np.diff(np.sort(y));d=d[d>1.5*mm];return len(d)>=7 and np.median(d)<13*mm and (np.abs(d/np.median(d)-np.round(d/np.median(d)))<.2).mean()>.65
def finde(k,mm,falz=None):
    """k: Graubild, mm: Pixel je Millimeter -> Maske, Liste der Arten. falz='links'/'rechts': dort nur Lochreihe suchen, der Bildrand ist keiner"""
    H,W=k.shape;arten=[];weg=np.zeros((H,W),np.uint8);E=lambda d:cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(max(1,int(round(d*mm)))|1,)*2)
    hell=cv2.GaussianBlur(cv2.dilate(cv2.medianBlur(k,3),np.ones((int(12*mm)|1,)*2,np.uint8)),(0,0),4*mm);m=(k<.62*np.maximum(hell,150)).astype(np.uint8)
    # 1. dunkle Flaechen, die am Bildrand haengen
    d=(cv2.GaussianBlur(k,(0,0),.5*mm)<125).astype(np.uint8);o=cv2.morphologyEx(d,cv2.MORPH_OPEN,E(3.))
    n,l,st,_=cv2.connectedComponentsWithStats(o);bleibt=np.array([False]+[a>30*mm*mm or min(x,W-x-w)<1.5*mm or min(y,H-y-h)<1.5*mm for x,y,w,h,a in st[1:]])      # der dicke Bauch eines Schluessels gehoert nicht zur Flaeche daneben
    for seite in(0,1):                                           # viele kleine Flecken dicht untereinander sind Bindungszaehne, Schluessel stehen weiter auseinander
        kl=[j for j in range(1,n) if not bleibt[j] and (st[j][0]+st[j][2]<26*mm if not seite else st[j][0]>W-26*mm)]
        if _dicht([st[j][1]+st[j][3]/2 for j in kl],mm):bleibt[kl]=True
    o=cv2.morphologyEx(bleibt[l].astype(np.uint8),cv2.MORPH_CLOSE,E(3.))
    p=cv2.copyMakeBorder(o,1,1,1,1,cv2.BORDER_CONSTANT,value=0);n,l,st,_=cv2.connectedComponentsWithStats(o)
    r=2*mm;am=np.array([False]+[min(x,W-x-w)<(6*mm if h>.45*H else r) or min(y,H-y-h)<(6*mm if w>.45*W else r) for x,y,w,h,_ in st[1:]]);tinte=(k<hell*.8).astype(np.uint8);tinte[cv2.dilate(am[l].astype(np.uint8),E(1.5))>0]=0;noten=_noten(tinte,mm)
    for j in range(1,n):
        x,y,w,h,a=st[j]
        if not am[j] or a<25*mm*mm or falz and(x+w>W-r if falz=='rechts' else x<r):continue
        s=(l==j).astype(np.uint8)
        if (s&noten).sum()>.15*a:continue
        if w<.45*W and h<6*mm and min(y,H-y-h)<r and noten[max(0,y-int(8*mm)):y+h+int(8*mm),x:x+w].any(0).mean()>.6:continue     # vom Blattrand angeschnittene Balken
        weg|=s;arten.append('rand')
    # Ausbuchtungen neben den Systemen und in den Fusszeilen sind mitverschmolzener Druck (Schluessel, Buchstaben): Flaeche auf ihre uebliche Tiefe begrenzen
    for v,n_,quer in((weg,noten,0),(weg[:,::-1],noten[:,::-1],0),(weg.T,noten.T,1),(weg.T[:,::-1],noten.T[:,::-1],1)):
        b=int(25*mm);u=v[:,:b];da=u[:,:int(2*mm)].any(1)
        if not da.any():continue
        e=np.where(da,b-np.argmax(u[:,::-1],1),0);z=np.flatnonzero(da)
        q=int(17*mm);t=np.array([np.median(e[max(0,y-q):y+q+1]) for y in range(len(e))])+.8*mm
        nahe=cv2.dilate(n_[:,:b+int(8*mm)].copy(),np.ones((1,int(16*mm)|1),np.uint8))[:,:b] if not quer else np.ones_like(u)
        l_=(np.arange(b)[None]>t[:,None])&(u&nahe>0);nl,ll,ls,_=cv2.connectedComponentsWithStats(l_.astype(np.uint8));hh=len(u)
        kl=[c for c in range(1,nl) if ls[c][3]<17*mm and ls[c][1]>3*mm and ls[c][1]+ls[c][3]<hh-3*mm and ls[c][4]>1.5*mm*mm and ls[c][0]+ls[c][2]<b-1]                   # keine Ecke, kein langer Streifen
        if not quer and _dicht([ls[c][1]+ls[c][3]/2 for c in kl],mm):continue                                 # Kamm oder Lochreihe: die Zaehne muessen weg
        for c in kl:u[ll==c]=0
    hart=np.zeros_like(weg)                                      # Kante zum Papier scharf (Scanrand) oder weich (Buchschatten)?
    n2,l2,_,_=cv2.connectedComponentsWithStats(weg)
    for j in range(1,n2):
        s=(l2==j).astype(np.uint8);r_=(cv2.dilate(s,E(4.4))>0)&(cv2.dilate(s,E(2.4))==0)&(noten==0)
        if r_.any() and np.median(k[r_]/np.maximum(hell[r_],1))>.86:hart|=s
    if hart.any():
        # ausgefranster Saum der Flaeche und alles zwischen Flaeche und Bildrand
        s=cv2.dilate(hart,E(2.4))&(1-noten);nah=cv2.dilate(hart,E(12.));saum=s.copy();q=m&(1-noten)&(1-cv2.dilate(hart,E(.9)))      # ohne die Flaeche selbst, sonst haengt alles zusammen
        n,l,st,_=cv2.connectedComponentsWithStats(q)
        druck=[j for j in range(1,n) if st[j][4]>1.*mm*mm and .0<saum[l==j].mean()<.55];zahn=set()
        for seite in(0,1):
            kl=[j for j in druck if (st[j][0]+st[j][2]<30*mm if not seite else st[j][0]>W-30*mm) and st[j][3]<12*mm]
            if _dicht([st[j][1]+st[j][3]/2 for j in kl],mm):zahn|=set(kl)                         # Bindungszaehne
        for j in range(1,n):
            x,y,w,h,a=st[j];f_=(slice(y,y+h),slice(x,x+w));t=l[f_]==j
            if not saum[f_][t].any():continue
            if j in zahn:s[f_]|=t.astype(np.uint8)
            elif j in druck:                              # Schluessel, Klammer oder Buchstabe dicht am Rand: Druck, nicht Saum
                x0,y0,x1,y1=max(0,x-3),max(0,y-3),x+w+3,y+h+3;s[y0:y1,x0:x1]&=1-(cv2.dilate((l[y0:y1,x0:x1]==j).astype(np.uint8),np.ones((3,3),np.uint8))&(1-hart[y0:y1,x0:x1]))
            elif nah[f_][t].all():s[f_]|=t.astype(np.uint8)
        weg|=s
        # Raender eines gestanzten Kamms: Zaehne ueber die ganze Hoehe -> Streifen durchgehend leeren
        for v,n_ in((weg,noten),(weg[:,::-1],noten[:,::-1])):
            e=np.where(v[:,:int(2*mm)].any(1),np.argmin(np.pad(v[:,:int(16*mm)],((0,0),(0,1))),1),0);z=np.flatnonzero(e);sp=int((np.diff((e>0).astype(int))==1).sum())
            if sp<5 or z[-1]-z[0]<.5*H or len(z)<.25*H:continue
            x=int(np.percentile(e[z],95)+1.2*mm)
            if x<14*mm and not n_[:,:x].any():v[:,:x]=1;arten.append('kamm')
    # 2. Lochreihe oder Spirale: viele gleich grosse Flecken gleichmaessig untereinander am Rand
    r=int(34*mm);f=cv2.morphologyEx(m&(1-weg),cv2.MORPH_CLOSE,E(.6))
    dt=cv2.distanceTransform(f,cv2.DIST_L2,3)
    for seite in(('links','rechts') if H>=W or falz else('oben','unten')):
        a={'links':f,'rechts':f[:,::-1],'oben':f.T,'unten':f.T[:,::-1]}[seite][:,:r].copy();N={'links':noten,'rechts':noten[:,::-1],'oben':noten.T,'unten':noten.T[:,::-1]}[seite][:,:r]
        n,l,st,z=cv2.connectedComponentsWithStats(a);D={'links':dt,'rechts':dt[:,::-1],'oben':dt.T,'unten':dt.T[:,::-1]}[seite][:,:r];im=np.bincount(l.ravel(),weights=N.ravel(),minlength=n)/np.maximum(st[:,4],1)
        c=[j for j in range(1,n) if 1.5*mm<=st[j][3]<=8*mm and 1.2*mm<=st[j][2]<=16*mm and st[j][4]>1.*mm*mm and st[j][0]<26*mm and im[j]<.3]
        best=[];wert=0
        for j in c:
            g=[i for i in c if abs(st[i][0]+st[i][2]/2-st[j][0]-st[j][2]/2)<2.2*mm+.025*abs(z[i][1]-z[j][1]) and .6<st[i][3]/st[j][3]<1.6 and .5<st[i][2]/st[j][2]<2]
            if len(g)>=8 and np.median([D[l==i].max() for i in g])<.3*mm:continue        # Ziffern und Buchstaben sind duenner
            y=np.sort([z[i][1] for i in g])
            if len(g)<8:continue
            t=np.diff(y);p=float(np.median(t))
            if not 4*mm<p<16*mm:continue
            q=t/p;gut=(np.abs(q-np.round(q))<.17)&(q>.6)
            # Nummernspalte: gleich daneben geht die Textzeile weiter
            neben=np.mean([(a&(1-N))[st[i][1]:st[i][1]+st[i][3],st[i][0]+st[i][2]+1:st[i][0]+st[i][2]+int(8*mm)].any(0).sum()>1.5*mm for i in g])
            if neben>.4:continue
            if gut.mean()>.8 and len(g)*p>.45*len(a):
                q=gleich(a,st,z,g);MESS.append((round(q,2),len(g),round(p/mm,1),round(float(np.median([st[i][0] for i in g]))/mm)))
                x=np.median([st[i][0] for i in g])/mm
                if (q>.64 or q>.44 and x<7) and x<19 and q*len(g)>wert:best,wert=g,q*len(g)
        if not best:continue
        # Reihe darf schraeg stehen: Aussenkante als Gerade; alles weiter aussen gehoert nicht zum Blatt
        Y=np.array([z[j][1] for j in best]);X=np.array([st[j][0]+st[j][2] for j in best],float);g=np.polyfit(Y,X,1);ab=float(np.percentile(X-np.polyval(g,Y),95));kante=lambda y:np.polyval(g,y)+min(max(0,ab),2*mm)+.8*mm
        if abs(g[0])>.04:continue
        M=float(np.median([st[j][3] for j in best]));P=float(np.median(np.diff(np.sort(Y))));y0,y1=Y.min()-1.5*P,Y.max()+1.5*P;s=np.zeros_like(a)
        yy,xx=np.mgrid[:a.shape[0],:r];innen=(xx<=kante(yy))
        for j in range(1,n):
            x,y,w,h,fl=st[j];t=(l==j);u=t&innen
            if u.sum()==fl:s|=t.astype(np.uint8)                              # liegt ganz in oder ausserhalb der Reihe
            elif y0<z[j][1]<y1 and (u.sum()>.75*fl or h>1.8*M):s|=u.astype(np.uint8)     # ragt hinein: nur den Teil in der Reihe
            elif y0<z[j][1]<y1 and h<2*M and w<9*mm and x<kante(z[j][1])-1.5*mm:s|=t.astype(np.uint8)
        s=cv2.dilate(s,E(.9))&(1-N);arten.append('ring '+seite);v=np.zeros_like(f)
        if seite=='links':v[:,:r]=s
        elif seite=='rechts':v[:,W-r:]=s[:,::-1]
        elif seite=='oben':v[:r]=s.T
        else:v[H-r:]=s[:,::-1].T
        weg|=v
    # einzelne Aktenlocher am Rand, auch vom Bildrand halbiert: volle runde Scheibe, viel dicker als jeder Notenkopf
    n,l,st,z=cv2.connectedComponentsWithStats(cv2.morphologyEx(m,cv2.MORPH_OPEN,E(3.2)))      # loest angrenzende Notenlinien
    for j in range(1,n):
        x,y,w,h,a=st[j]
        if not(1.9*mm<w<9*mm and 5*mm<h<9*mm or 5*mm<w<9*mm and 1.9*mm<h<9*mm) or a<.7*w*h or min(x,W-x-w,*((y,H-y-h) if W>H else ()))>17*mm:continue
        t=(l[y:y+h,x:x+w]==j).astype(np.uint8);q=cv2.convexHull(cv2.findNonZero(t));d=max(w,h);(_,_),R=cv2.minEnclosingCircle(q)
        if a<.93*cv2.contourArea(q) or cv2.distanceTransform(np.pad(t,1),cv2.DIST_L2,3).max()<1.4*mm or 2*R>1.16*d or a>.86*w*h and min(w,h)>.7*d:continue
        if (weg[y:y+h,x:x+w]&t).sum()>.95*a:continue
        v=np.zeros_like(weg);v[y:y+h,x:x+w]=t;r_=(cv2.dilate(v,E(4.4))>0)&(cv2.dilate(v,E(2.))==0)&(weg==0)      # steht frei auf Papier, haengt hoechstens an Linien
        if not r_.any() or (k[r_]>.8*np.maximum(hell[r_],170)).mean()<.75:continue
        v=np.zeros_like(weg);v[y:y+h,x:x+w]=t;weg|=cv2.dilate(v,E(1.6));arten.append('loch')
    return weg,arten,noten
def falz(k,mm):
    """Buchfalz nahe am Rand: durchgehende dunkle Rinne im Papierton, dahinter liegt schon die Nachbarseite -> Maske alles jenseits"""
    H,W=k.shape;aus=np.zeros((H,W),np.uint8);q=int(6*mm)|1;b=cv2.GaussianBlur(cv2.morphologyEx(k,cv2.MORPH_CLOSE,np.ones((q,q),np.uint8)),(0,0),1.).astype(float);arten=[];t=(k<cv2.GaussianBlur(cv2.dilate(k,np.ones((9,9),np.uint8)),(0,0),4)*.88).astype(np.uint8)
    if np.median(b)<140:return aus,arten                   # dunkel gedruckte Seite
    for name in('links','rechts','oben','unten'):
        a={'links':b,'rechts':b[:,::-1],'oben':b.T,'unten':b.T[:,::-1]}[name];h,w=a.shape;r=int(.17*w);n=24;Y=[];X=[];D=[]
        for j in range(n):
            p=a[j*h//n:(j+1)*h//n,:r+int(8*mm)].mean(0);x=int(np.argmin(p[int(3*mm):r]))+int(3*mm)
            if p[:x].max()-p[x]>18 and p[x:].max()-p[x]>18:Y.append((j+.5)*h/n);X.append(x);D.append(p[x])
        if len(X)<.7*n:continue
        X=np.array(X,float);Y=np.array(Y);m=np.median(X);g=np.abs(X-m)<8*mm
        if g.sum()<.65*n:continue
        f=np.polyfit(Y[g],X[g],1);re=X-np.polyval(f,Y)
        if (np.abs(re)<2.5*mm).sum()<.6*n or abs(f[0])>.05:continue
        # laufen Notenlinien ueber die Kante, ist es nur ein Schatten auf dem Blatt
        T={'links':t,'rechts':t[:,::-1],'oben':t.T,'unten':t.T[:,::-1]}[name];li=cv2.morphologyEx(cv2.morphologyEx(T[:,:r+int(40*mm)].copy(),cv2.MORPH_CLOSE,np.ones((1,7),np.uint8)),cv2.MORPH_OPEN,np.ones((1,int(9*mm)),np.uint8));ky=np.polyval(f,np.arange(h))
        dick=cv2.morphologyEx(li,cv2.MORPH_OPEN,np.ones((int(1.2*mm),1),np.uint8));li=li&(1-dick);y=np.arange(h);quer_=li[y,np.clip(ky-1.*mm,0,w-1).astype(int)]&li[y,np.clip(ky+2.5*mm,0,li.shape[1]-1).astype(int)]
        zahl=int((np.diff(quer_.astype(int),prepend=0)==1).sum())
        if zahl>=6 and np.median(D)>120:continue             # eine wirklich dunkle Rinne ist immer ein Falz
        v=np.arange(w)[None,:]<=np.polyval(f,np.arange(h))[:,None]+1.2*mm;v=v.astype(np.uint8)
        aus|={'links':v,'rechts':v[:,::-1],'oben':v.T,'unten':v[:,::-1].T}[name];arten.append('falz '+name)
    return aus,arten
HEFT=[]
def heftrand(k,noten,mm):
    """Gestanzter Kamm, Drahtbuegel: der Streifen aussen neben den Systemen wechselt gleichmaessig zwischen hell und dunkel -> ganz leeren"""
    H,W=k.shape;aus=np.zeros((H,W),np.uint8);arten=[]
    if H<W:return aus,arten
    for name in('links','rechts'):
        N,K=(noten,k) if name=='links' else (noten[:,::-1],k[:,::-1]);z=np.flatnonzero(N.any(1))
        if len(z)<.12*H or z[-1]-z[0]<.4*H:continue
        e=int(np.percentile(N[z].argmax(1),3)-4.*mm)
        if not 4*mm<e<32*mm:continue
        best=0
        for a,b in((0,e),(0,e//2),(e//2,e)):                     # Buegel fuellen oft nur einen Teil des Streifens
            p=K[:,a:b].astype(float).mean(1);p=cv2.GaussianBlur(p[:,None],(1,0) if 0 else (1,5),0)[:,0];p-=cv2.blur(p[:,None],(1,int(20*mm)|1))[:,0];p=np.clip(p,-60,60)
            Q=[]
            for j in range(3):                                   # muss auf ganzer Hoehe gleichmaessig sein
                v=p[j*H//4:j*H//4+H//2];s=v.std()
                if s<3:Q.append((0,0));continue
                v=v-v.mean();A=np.array([(v[:-t]*v[t:]).mean()/s**2 for t in range(1,int(17*mm))]);t0=int(5*mm);t=t0+int(np.argmax(A[t0:]));tal=A[:t].min()
                Q.append((A[t] if tal<A[t]-.45 and 5.5*mm<t<16*mm else 0,t))
            T=[t for _,t in Q];w=min(q for q,_ in Q)
            if max(T)-min(T)<1.2*mm and w>best:best,takt=w,int(np.median(T))
        if best>.3:HEFT.append((round(float(best),2),name,round(e/mm)))
        if best<.5:continue
        # nur so weit leeren, wie die Spalten im Takt der Bindung wechseln: dahinter stehen Stimmnamen
        S=cv2.blur(K[:,:e].astype(np.float32),(3,5));S=np.clip(S-cv2.blur(S,(1,int(20*mm)|1)),-60,60);sd=S.std(0);r=np.array([(S[:-takt,x]*S[takt:,x]).mean()/max(sd[x],1)**2 if sd[x]>4 else 0 for x in range(e)])
        z=np.flatnonzero(r>.3)
        if not len(z):continue
        e=min(e,int(z[-1]+1.2*mm))
        aus|=(lambda v:v if name=='links' else v[:,::-1])(np.repeat((np.arange(W)<e)[None].astype(np.uint8),H,0));arten.append('kamm '+name)
    return aus,arten
def fuellen(g,w,k,mm):
    """Geloeschtes mit dem Papierton daneben fuellen, damit keine Kante entsteht (die spaeter wie ein Strich aussaehe)"""
    q=int(5*mm)|1;b=cv2.morphologyEx(k,cv2.MORPH_CLOSE,np.ones((q,q),np.uint8));d=cv2.dilate(w,np.ones((3,3),np.uint8));_,l=cv2.distanceTransformWithLabels(d,cv2.DIST_L2,5,labelType=cv2.DIST_LABEL_PIXEL)
    t=np.zeros(l.max()+1,np.uint8);t[l[d==0]]=b[d==0];f=cv2.GaussianBlur(t[l],(0,0),1.5*mm);G=(g.shape[1],g.shape[0]);z=cv2.resize(cv2.GaussianBlur(w.astype(np.float32),(0,0),1),G)>.3;g=g.copy();g[z]=cv2.resize(f,G)[z];return g
def schnittkante(g,dpi,seite):
    """Falzstrich dicht an der Schnittkante einer Doppelseite: langer duenner Strich ausserhalb der Systeme"""
    f=100/dpi;k=cv2.resize(g,None,fx=f,fy=f,interpolation=cv2.INTER_AREA);mm=100/25.4;K=k if seite=='links' else k[:,::-1].copy();H,W=K.shape
    N=_noten((K<cv2.GaussianBlur(cv2.dilate(K,np.ones((9,9),np.uint8)),(0,0),4)*.88).astype(np.uint8),mm);z=np.flatnonzero(N.any(1));e=int(min(14*mm,np.percentile(N[z].argmax(1),3)-1.*mm)) if len(z)>.1*H else int(9*mm)
    if e<1.5*mm:return g
    S=K[:,:e];m=(S<cv2.morphologyEx(S,cv2.MORPH_CLOSE,np.ones((1,int(4*mm)|1),np.uint8)).astype(float)-14).astype(np.uint8);n,l,st,_=cv2.connectedComponentsWithStats(cv2.morphologyEx(m,cv2.MORPH_CLOSE,np.ones((int(6*mm),3),np.uint8)));v=np.zeros_like(K)
    for j in range(1,n):
        if st[j][3]>.18*H and st[j][4]<2.5*mm*st[j][3]:v[:,:e]|=(l==j).astype(np.uint8)
    if not v.any():return g
    v=cv2.dilate(v,np.ones((3,int(1.4*mm)|1),np.uint8));v[:,e+int(.5*mm):]=0;return fuellen(g,v if seite=='links' else v[:,::-1].copy(),k,mm)
def haelften(g,dpi,t):
    """Doppelseite an Spalte t trennen. Eine Lochreihe im Falz gehoert zu beiden Haelften: erst mit Ueberstand suchen, dann schneiden"""
    dpi=len(g)/11.69;u=int(14*dpi/25.4);aus=[]                     # jede Haelfte ist eine A4-Seite, oft verkleinert
    for h,fz in((g[:,:min(g.shape[1],t+u)],'rechts'),(g[:,max(0,t-u):],'links')):
        h,ar=reinigen(h,dpi,fz);h=h[:,:t] if fz=='rechts' else h[:,t-max(0,t-u):];h,ar2=reinigen(h.copy(),dpi);h=schnittkante(h,dpi,'rechts' if fz=='rechts' else 'links');aus.append((h,ar+ar2))
    return aus
def umschlag(k,mm):
    """Titelseite mit Foto oder Farbflaechen: nicht anfassen. Eine Notenseite hat innen keine grossen getoenten Flaechen"""
    H,W=k.shape;r=int(20*mm);p=np.percentile(k,90);d=(cv2.morphologyEx(k,cv2.MORPH_CLOSE,np.ones((int(1.2*mm)|1,)*2,np.uint8))<.82*max(p,180)).astype(np.uint8);d=cv2.morphologyEx(d,cv2.MORPH_OPEN,np.ones((int(7*mm),)*2,np.uint8))
    return d[r:-r,r:-r].mean()>.03
def reinigen(g,dpi,falz_=None):
    f=100/dpi;k=cv2.resize(g,None,fx=f,fy=f,interpolation=cv2.INTER_AREA);mm=100/25.4
    if umschlag(k,mm):return g,[]
    z,ar=falz(k,mm) if not falz_ else(None,[])
    if ar:g=fuellen(g,z,k,mm);k=cv2.resize(g,(k.shape[1],k.shape[0]),interpolation=cv2.INTER_AREA)
    w,arten,N=finde(k,mm,falz_);HEFT.clear();h,ha=heftrand(k,N,mm) if not falz_ else(0,[]);u=w
    if ha:w=w|h;arten=arten+ha
    if not arten or u.mean()>.25:return g,ar          # so viel Schwarz ist gedruckt (Umschlag), kein Scanrand
    return fuellen(g,w,k,mm),ar+arten
if __name__=='__main__':
    import sys;sys.path.insert(0,'../../restorer')
    import db,bild,pypdfium2 as P,time
    import doppelseite
    c=db.verbinden();R=[];out=sys.argv[1]
    def lade(a):
        i,n=map(int,a.split(':'));s=P.PdfDocument(str(bild.dateien(c,i)[0]))[n-1];z=11.69*72/(max if s.get_height()>s.get_width() else min)(s.get_width(),s.get_height())
        if s.get_width()>s.get_height():z=8.27*72/s.get_height()
        return np.squeeze(s.render(scale=z*150/72,grayscale=True).to_numpy()).copy()
    for a in sys.argv[2:]:
        if '+' in a:
            x,y=[lade(q) for q in a.split('+')];h=min(len(x),len(y));g=np.hstack([x[:h],y[:h]]);g=cv2.resize(g,None,fx=.707,fy=.707,interpolation=cv2.INTER_AREA)
        else:g=lade(a)
        t=doppelseite.trennstelle(g);
        if t:
            q=haelften(g,150,t);h=np.full((len(g),g.shape[1]+30),128,np.uint8);h[:,:t]=q[0][0];h[:,t+30:]=q[1][0];ar=[t,q[0][1],q[1][1]]
        else:h,ar=reinigen(g,150)
        v=np.hstack([cv2.resize(q,(int(620*q.shape[1]/q.shape[0]),620),interpolation=cv2.INTER_AREA) for q in(g,h)]);v=cv2.copyMakeBorder(v,18,4,3,3,cv2.BORDER_CONSTANT,value=128);v=cv2.cvtColor(v,8);cv2.putText(v,f'{a} {ar}',(3,13),0,.45,(255,255,255),1);R.append(v);print(a,ar,flush=True)
    Z=[np.hstack(R[i:i+3]) for i in range(0,len(R),3)];B=max(z.shape[1] for z in Z);cv2.imwrite(out,np.vstack([cv2.copyMakeBorder(z,0,0,0,B-z.shape[1],cv2.BORDER_CONSTANT,value=128) for z in Z]))
