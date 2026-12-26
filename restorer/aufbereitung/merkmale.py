import cv2,numpy as np
G=20.;N=81;M=40                                             # Messraster: 1 q = 20 Punkte
yy,xx=(np.mgrid[0:N,0:N]-M).astype(np.float32)
def ausschnitt(V,cx,cy,q):
    s=G/q;A=np.float32([[s,0,M-s*cx],[0,s,M-s*cy]])
    return cv2.warpAffine(V,A,(N,N),flags=cv2.INTER_AREA if s<1 else cv2.INTER_LINEAR,borderValue=0)
def linienmaske(linien,cx,cy,q):
    m=np.zeros((N,N),bool)
    for x0,x1,ys,_ in linien:
        if x0-2*q<cx<x1+2*q:
            for v in ys:
                r=(v-cy)/q*G
                if abs(r)<M+4:m|=np.abs(yy-r)<=.13*G
    return m
def abstand(e,q):
    _,a,b,t=e;a*=G/q;b*=G/q;u=xx*np.cos(t)+yy*np.sin(t);v=-xx*np.sin(t)+yy*np.cos(t);return np.sqrt((u/a)**2+(v/b)**2),min(a,b)
def strahlen(P,e,q,f,dx=0,dy=0,w=48):
    """Werte entlang von w Strahlen an den Ellipsenradien f -> [w,len(f)]"""
    _,a,b,t=e;a*=G/q;b*=G/q;p=np.linspace(0,2*np.pi,w,endpoint=False)[:,None];f=np.asarray(f,np.float32)[None];u=a*f*np.cos(p);v=b*f*np.sin(p)
    X=(M+dx+u*np.cos(t)-v*np.sin(t)).astype(np.float32);Y=(M+dy+u*np.sin(t)+v*np.cos(t)).astype(np.float32);return cv2.remap(P,X,Y,cv2.INTER_LINEAR)
def merkmale(P,L,art,e,inn,q,s):
    """P: Tinte im Messraster, L: Linienmaske, s: Schwaerze der Koepfe dieser Seite"""
    Z=np.clip(P/s,0,1);f={};d,kl=abstand(e,q);frei=~L;Lf=L.astype(np.float32)
    hell=lambda m:float(Z[m].mean()) if m.any() else 0.
    R=np.linspace(.55,1.5,20)
    best=None
    for dy in(-2,0,2):                                     # Lage um .1 q nachstellen
        for dx in(-2,0,2):
            S=strahlen(Z,e,q,R,dx,dy);SL=strahlen(Lf,e,q,R,dx,dy)>.5
            # aeussere Kante: groesster Abfall dunkel->hell zwischen .7 und 1.3 des Radius
            k=max(1,int(round(.14*G/(kl*(R[1]-R[0])))));D=S[:,:-k]-S[:,k:];mitte=(R[:-k]+R[k:])/2;ok=(mitte>.8)&(mitte<1.22)&~(SL[:,:-k]|SL[:,k:])
            D=np.where(ok,D,-9);j=D.max(1);gilt=ok.any(1)
            wert=float(np.clip(j[gilt],0,.6).mean()) if gilt.sum()>8 else 0
            if best is None or wert>best[0]:best=(wert,dx,dy,j,gilt)
    wert,dx,dy,j,gilt=best;f['kante']=wert/.6
    da=(j>.25)&gilt;f['kanteda']=float(da.sum()/max(gilt.sum(),1))
    # laengste Strecke ohne Kante (Linienstrahlen zaehlen nicht)
    w=(~da[gilt]).astype(int);m=l=0
    for t in np.r_[w,w]:l=l+1 if t else 0;m=max(m,l)
    f['kanteweg']=min(m,len(w))/max(len(w),1)
    d,_=abstand(e,q);d=cv2.warpAffine(d,np.float32([[1,0,dx],[0,1,dy]]),(N,N),borderValue=9)
    au=(d>1.2)&(d<1.55);f['aussen']=hell(au&frei)
    A=strahlen(Z,e,q,[1.25,1.4,1.55],dx,dy).mean(1);AL=(strahlen(Lf,e,q,[1.25,1.4,1.55],dx,dy)>.5).any(1);voll=(A>.6)&~AL;f['aussenda']=float(voll.sum()/max((~AL).sum(),1))
    f['oben']=hell(au&frei&(yy<-.35*G)&(np.abs(xx)<.5*G));f['unten']=hell(au&frei&(yy>.35*G)&(np.abs(xx)<.5*G))
    if art=='voll':
        f['fuell']=hell((d<.8)&frei);f['rand']=hell((d>.7)&(d<.95)&frei)
        f['loch']=float((Z[(d<.85)&frei]<.45).mean()) if ((d<.85)&frei).any() else 0
    else:
        di,_=abstand(inn,q);di=cv2.warpAffine(di,np.float32([[1,0,dx],[0,1,dy]]),(N,N),borderValue=9)
        ring=(d<.95)&(di>1.1);innen=di<.75
        f['ring']=hell(ring&frei);f['innen']=hell(innen&frei);f['diff']=f['ring']-f['innen']
        # Ringdeckung je Richtung
        S=strahlen(Z,e,q,np.linspace(.6,1.08,12),dx,dy).max(1);f['ringda']=float((S>.45).mean())
        # Loch im Druck: helle Flaeche, die im Inneren beginnt; laeuft sie aus dem Kopf heraus?
        for name,t in(('a',.3),('b',.55)):
            hl=((Z<t)|(L&(di<.95))).astype(np.uint8);hl[L&(di>=.95)]=0;n,lab=cv2.connectedComponents(hl,connectivity=4)
            saat=np.unique(lab[(di<.8)&(Z<t)&frei]);saat=saat[saat>0];G_=np.isin(lab,saat)&frei
            a=G_.sum();f['leck'+name]=float((G_&(d>1.05)).sum()/max(a,1));f['lochgr'+name]=float(a/max(((di<1)&frei).sum(),1))
            f['iou'+name]=float((G_&(di<1.05)).sum()/max((G_|((di<.95)&frei)).sum(),1))
        # innere Kante dunkel nach aussen, hell nach innen
        S=strahlen(Z,inn,q,[.6,.8,1.25,1.5],dx,dy);SL=(strahlen(Lf,inn,q,[.6,.8,1.25,1.5],dx,dy)>.5);S=np.where(SL,np.nan,S)
        with np.errstate(all='ignore'):
            D=np.fmax(S[:,2],S[:,3])-np.fmin(S[:,0],S[:,1])
        D=D[np.isfinite(D)];f['ikante']=float((D>.3).mean()) if len(D)>8 else 1.
    # Form gegen Sollbild (Linien ausgeblendet)
    soll=np.clip((1-d)*kl+.5,0,1)
    if art=='hohl':soll=soll*(1-np.clip((1-di)*min(inn[1],inn[2])*G/q+.5,0,1))
    m=(d<1.4)&frei
    u=Z[m]-Z[m].mean();v=soll[m]-soll[m].mean();f['korr']=float((u*v).sum()/max(np.sqrt((u*u).sum()*(v*v).sum()),1e-6))
    return f,(dx,dy)
