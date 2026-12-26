"""Boegen durch Notenlinien hindurch verfolgen, Stuecke zusammenfassen, als eine glatte Kurve zeichnen."""
import numpy as np
def messen(roh,x,yp,tol,q,ys,band,t=None):
    """Mitte und Staerke des duennen Strichs bei x nahe yp -> (art, mitte, staerke, oben, unten); art: tinte | linie | dick | leer"""
    H=roh.shape[0]
    if t is None and any(abs(yp-v)<band for v in ys):return 'linie',yp,0,0,0
    a=max(0,int(yp-.7*q));sp=roh[a:min(H,int(yp+.7*q)+1),x]>.25;i=np.flatnonzero(sp)
    if not len(i):return 'leer',yp,0,0,0
    n=i[np.abs(i+a-yp).argmin()];o=u=n
    while o>0 and sp[o-1]:o-=1
    while u<len(sp)-1 and sp[u+1]:u+=1
    nah=[v for v in ys if o+a-1<=v<=u+a+1]
    if nah and t is not None:                                         # mit einer Notenlinie verschmolzen: an der freien Kante messen
        if len(nah)>1 or u-o+1>.62*q:return 'dick',yp,0,0,0
        v=nah[0];ob,un=v-(o+a),(u+a)-v;fr=.13*q
        if max(ob,un)<fr or min(ob,un)>=fr:return 'linie',yp,0,0,0
        m=o+a+(t-1)/2 if ob>un else u+a-(t-1)/2
        return ('tinte',m,t,o+a,u+a+1) if abs(m-yp)<=tol else ('linie',yp,0,0,0)
    if o+a-tol>yp or u+a+tol<yp:return 'leer',yp,0,0,0
    if u-o+1>.4*q:return 'dick',yp,0,0,0
    m=(o+u)/2+a
    if any(o+a-1<=v<=u+a+1 for v in ys):return 'linie',yp,0,0,0        # haengt an einer Notenlinie: Mitte verfaelscht
    return ('tinte',m,u-o+1,o+a,u+a+1) if abs(m-yp)<=tol else ('leer',yp,0,0,0)
def weiter(X,Y,roh,linien,q,ri,t):
    """ab dem Ende (ri=1 rechts, -1 links) weiterlaufen -> [(x,y,staerke,oben,unten)] nur Messpunkte"""
    W=roh.shape[1];n=int(2.6*q);px=list(X[-n:] if ri>0 else X[:n][::-1]);py=list(Y[-n:] if ri>0 else Y[:n][::-1]);neu=[];ohne=dict(linie=0,dick=0,leer=0);x=int(px[-1]);st=t
    while True:
        x+=ri
        if not 2<=x<W-2:break
        k=min(len(px),n);u=(np.array(px[-k:])-x)/q;p=np.polyfit(u,np.array(py[-k:]),2 if k>q else 1);yp=float(p[-1])
        if abs(p[-2]/q)>1.5 or not 2*q<yp<roh.shape[0]-2*q:break
        ys=[v for a,z,vs,_ in linien if a<=x<=z for v in vs if abs(v-yp)<q];art,m,t,o,un=messen(roh,x,yp,min(.3*q,.08*q+.03*sum(ohne.values())),q,ys,.13*q,st)
        if art=='tinte':px.append(x);py.append(m);neu.append((x,m,t,o,un));ohne=dict(linie=0,dick=0,leer=0);continue
        ohne[art]+=1
        if ohne['leer']>.35*q or ohne['dick']>.3*q or ohne['linie']>5*q:break
    # einzelne Treffer am Ende sind Zufall: mindestens .25 q zusammenhaengend
    # und nach einer Strecke ohne Messung mindestens halb so lang wie diese, in derselben Richtung
    ende=X[-1] if ri>0 else X[0]
    while neu:
        g=[neu[-1]]
        for e in neu[-2::-1]:
            if abs(e[0]-g[-1][0])>3:break
            g.append(e)
        vor=neu[-len(g)-1][0] if len(neu)>len(g) else ende;leer=abs(g[-1][0]-vor)-1;ok=len(g)>=max(.22*q,.5*leer)
        if ok and leer>.5*q and len(g)>5:
            xx=np.array([e[0] for e in g]);yy=np.array([e[1] for e in g]);vx=np.array(list(X)+[e[0] for e in neu[:-len(g)]]);vy=np.array(list(Y)+[e[1] for e in neu[:-len(g)]]);na=np.abs(vx-vor)<2*q
            ok=abs(np.polyfit(xx,yy,1)[0]-np.polyfit(vx[na],vy[na],1)[0])<.1+.03*leer/q
        if ok:break
        del neu[-len(g):]
    return neu
def glatt(x,y,w,q):
    """Kurve mit geringster Aenderung der Kruemmung durch die Messpunkte; x ganzzahlig lueckenlos, w=0 ohne Messung"""
    s=max(1,int(round(len(x)/500)));xx=np.arange(x[0],x[-1]+s,s,float);n=len(xx);A=np.zeros((n,n));r=np.zeros(n);t=(x-x[0])/s;i=np.minimum(t.astype(int),n-2);f=t-i
    for a,fa in((i,1-f),(i+1,f)):
        np.add.at(r,a,w*fa*y)
        for c,fc in((i,1-f),(i+1,f)):np.add.at(A,(a,c),w*fa*fc)
    D=np.diff(np.eye(n),3,axis=0);A+=(1.1*q/s)**6*D.T@D*.4/s+1e-9*np.eye(n);return np.interp(x,xx,np.linalg.solve(A,r))
def kopfrand(x,y,koepfe,F,q,f=1.22):
    """ein Bogen endet vor dem Notenkopf: Enden, die in einen Kopf laufen, abschneiden -> (von, bis)"""
    a,z=0,len(x)
    if not F or not len(koepfe):return a,z
    A,C,T=F;w=int(2.4*q)
    for cx,cy in koepfe:
        if not x[0]-A<cx<x[-1]+A:continue
        i=np.flatnonzero(np.abs(x-cx)<1.4*A)
        if not len(i):continue
        u,v=(x[i]-cx)*np.cos(T)+(y[i]-cy)*np.sin(T),-(x[i]-cx)*np.sin(T)+(y[i]-cy)*np.cos(T);i=i[(u/A)**2+(v/C)**2<f*f]
        if not len(i):continue
        if i[0]<w:a=max(a,int(i[-1])+1)
        elif i[-1]>=len(x)-w:z=min(z,int(i[0]))
    return (a,z) if z-a>max(1.2*q,.5*len(x)) else (0,len(x))
def verlaengern(b,roh,q,linien,kurven,sperre,formen,flaeche,koepfe=(),F=None):
    """kurven: [(X,Y,D,index in formen)]"""
    K=[]
    for X,Y,D,i in kurven:
        x=np.arange(int(np.ceil(X[0])),int(X[-1])+1)
        if len(x)>q:K.append([x.astype(float),np.interp(x,X,Y),np.interp(x,X,D),[i],[]])
    K.sort(key=lambda k:-len(k[0]));weg=set();aus=[]
    for j,(x,y,d,ii,_) in enumerate(K):
        if j in weg:continue
        if np.abs(y-np.interp(x,[x[0],x[-1]],[y[0],y[-1]])).max()<max(.12*q,.012*len(x)):continue      # gerade: Hilfslinie, Klammer, Textstrich
        w=np.ones(len(x))
        for ri in(1,-1):
            for _r in range(4):
                neu=weiter(x,y,roh,linien,q,ri,float(np.median(d)))
                # laeuft in ein anderes Bogenstueck hinein?
                treffer=None;ende=(neu[-1][:2] if neu else (x[-1],y[-1]) if ri>0 else (x[0],y[0]))
                for m,(u,v,e,jj,_) in enumerate(K):
                    if m==j or m in weg:continue
                    au=u[0] if ri>0 else u[-1];xe=x[-1] if ri>0 else x[0]
                    if (u[-1]-xe)*ri<=.5*q:continue
                    # Lage des anderen Stuecks an der Stelle, wohin die Kurve zeigt
                    n=int(2.6*q);xx=x[-n:] if ri>0 else x[:n];yy=y[-n:] if ri>0 else y[:n]
                    if neu:xx=np.r_[xx,[a[0] for a in neu]];yy=np.r_[yy,[a[1] for a in neu]];o=np.argsort(xx);xx,yy=xx[o],yy[o]
                    xx,yy=(xx[-n:],yy[-n:]) if ri>0 else (xx[:n],yy[:n]);l=(au-ende[0])*ri
                    if l>(2.2*q if any(abs(ende[1]-v)<.5*q for a,z,vs,_ in linien if a<=ende[0]<=z for v in vs) else .5*q) or l<-(len(neu)+.6*q):continue
                    st=au if l>0 else ende[0];p=np.polyfit((xx-st)/q,yy,2 if len(xx)>q else 1);vy=np.interp(st,u,v);vs=np.gradient(v,u)[np.abs(u-st).argmin()]
                    if abs(p[-1]-vy)<.1*q+.09*max(l,0) and abs(p[-2]/q-vs)<.12+.03*max(l,0)/q:treffer=m;break
                if not neu and treffer is None:break
                px=np.r_[x,[a[0] for a in neu]];py=np.r_[y,[a[1] for a in neu]];pd=np.r_[d,[a[2] for a in neu]];pw=np.r_[w,np.ones(len(neu))]
                if treffer is not None:
                    u,v,e,jj,_=K[treffer];weg.add(treffer);ii=ii+jj;g=(u>px.max()) if ri>0 else (u<px.min());px=np.r_[px,u[g]];py=np.r_[py,v[g]];pd=np.r_[pd,e[g]];pw=np.r_[pw,np.ones(g.sum())]
                for a in neu:
                    c=int(a[0]);sp=b[a[3]:a[4],c];sf=sperre[a[3]:a[4],c];sp[~sf]=0
                o=np.argsort(px);px,py,pd,pw=px[o],py[o],pd[o],pw[o];x=np.arange(px[0],px[-1]+1);w=np.zeros(len(x));w[(px-px[0]).astype(int)]=pw;y=np.interp(x,px,py);d=np.interp(x,px,pd)
                if treffer is None:break
        y=glatt(x,y,w,q);n=int(.8*q)|1;va,vz=kopfrand(x,y,koepfe,F,q);x,y,d=x[va:vz],y[va:vz],d[va:vz]
        if len(d)>n:d=np.convolve(np.pad(d,n//2,mode='edge'),np.ones(n)/n,'valid')
        d=np.maximum(np.minimum(d,np.median(d)*1.35),1.6);r=np.minimum(np.arange(len(x)),np.arange(len(x))[::-1])/(.5*q);d=np.maximum(d*np.clip(.55+.45*r,0,1),1.5)       # Enden laufen spitz zu
        for i in ii:formen[i]=None
        s=slice(None,None,2);X=np.r_[x[s],x[-1]];Y=np.r_[y[s],y[-1]];D=np.r_[d[s],d[-1]];aus.append(np.concatenate([np.stack([X,Y-D/2],1),np.stack([X,Y+D/2],1)[::-1]]))
    # Reste der alten Stuecke liegen unter der neuen Kurve
    for p in aus:flaeche(b,p)
    formen[:]=[f for f in formen if f is not None];return len(aus),len(weg)
