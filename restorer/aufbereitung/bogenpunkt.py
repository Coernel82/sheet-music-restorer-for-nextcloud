"""Verlaengerungspunkt, den ein Bogenanfang beruehrt: runde Verdickung am linken Ende einer sonst duennen Kurve"""
import cv2,numpy as np
def daneben(vorlage,q,X,Y,D):
    """Bogen herausschneiden: bleibt daran eine runde, satte Flaeche haengen? -> (x,y,r)"""
    H,W=vorlage.shape;x0,x1=int(X[0]-.1*q),int(min(X[0]+1.6*q,X[-1]));y0,y1=int(Y[0]-1.3*q),int(Y[0]+1.3*q)
    if x0<0 or y0<0 or x1>=W or y1>=H:return []
    v=vorlage[y0:y1,x0:x1];yc=np.interp(np.arange(x0,x1),X,Y)-y0;d=np.abs(np.arange(y1-y0)[:,None]-yc[None]);m=((v>.62)&(d>.11*q)).astype(np.uint8);n,l,st,ce=cv2.connectedComponentsWithStats(m);aus=[]
    for j in range(1,n):
        x,y,w,h,a=st[j]
        if not(.2*q<w<.55*q and .2*q<h<.55*q and a>.6*w*h and .55<w/h<1.8) or x<=0 or y<=0 or x+w>=x1-x0 or y+h>=y1-y0 or d[l==j].min()>.24*q:continue
        # ringsum frei bis auf den Bogen
        g=int(.12*q);r=np.zeros_like(m);r[max(0,y-g):y+h+g,max(0,x-g):x+w+g]=1;r[max(0,y-1):y+h+1,max(0,x-1):x+w+1]=0
        if ((v>.62)&(r>0)&(d>.11*q)).sum()>.1*r.sum():continue
        aus.append((x0+ce[j][0],y0+ce[j][1],(w+h)/4))
    return aus
def finde(vorlage,q,linien,kurven,schon,haelse):
    H,W=vorlage.shape;aus=[];soll=2*float(np.median([o[2] for o in schon])) if len(schon)>2 else .36*q      # ein echter Punkt ist so gross wie die anderen der Seite
    for X,Y,D,_ in kurven:
        if X[-1]-X[0]<1.8*q:continue
        gut=lambda x,y:min((abs(y-v) for x0,x1,ys,_ in linien for v in ys if x0-q<x<x1+q),default=9e9)>=.27*q and not any(np.hypot(x-o[0],y-o[1])<.5*q for o in schon) and any(.35*q<x-(s_[0]+s_[2])/2<1.7*q and s_[1]-1.2*q<y<s_[3]+1.2*q and s_[3]-s_[1]>1.8*q for s_ in haelse)
        n_=[z for z in daneben(vorlage,q,X,Y,D) if gut(*z[:2])]
        if n_:aus.append(n_[0]);continue
        p=np.polyfit(X[:max(6,int(1.5*q))]-X[0],Y[:max(6,int(1.5*q))],1);xs=np.arange(int(X[0]-.5*q),int(min(X[0]+3.2*q,X[-1])));ob=np.zeros(len(xs));un=np.zeros(len(xs))
        if len(xs)<2*q or xs[0]<1 or xs[-1]>=W-1:continue
        g=int(.5*q)
        for i,x in enumerate(xs):
            y=int(round(np.interp(x,X,Y) if x>=X[0] else np.polyval(p,x-X[0])))
            if y-g<0 or y+g+1>=H:break
            v=vorlage[y-g:y+g+1,x]>.42
            k=np.flatnonzero(v[g-2:g+3])
            if not len(k):continue
            m=g-2+k[np.argmin(np.abs(k-2))];a=z=m
            while a>0 and v[a-1]:a-=1
            while z<2*g and v[z+1]:z+=1
            ob[i],un[i]=y-g+a,y-g+z+1
        t=un-ob;nah=np.zeros(len(xs),bool)
        for x0,x1,ys,_ in linien:
            for v in ys:nah|=(xs>x0)&(xs<x1)&(ob<v+.1*q)&(un>v-.1*q)
        frei=(t>0)&~nah;hinten=frei&(xs>X[0]+1.4*q)
        if hinten.sum()<.25*q:continue
        d=float(np.median(t[hinten]));dick=frei&(t>max(1.55*d,.24*q))&(xs<X[0]+1.5*q);i=np.flatnonzero(dick)
        if not len(i):continue
        for s in np.split(i,np.flatnonzero(np.diff(i)>1)+1):
            b=len(s);h=t[s].max()
            if not(.18*q<b<.65*q and .24*q<h<.62*q and .5<b/h<1.7) or h<.72*soll:continue
            # beiderseits wieder duenn, sonst ist es ein Kopf, ein Hals oder eine Linie
            l_,r_=t[max(0,s[0]-int(.22*q))],t[min(len(t)-1,s[-1]+int(.22*q))]
            if max(l_,r_)>.8*h or r_==0:continue
            x=float(xs[s].mean());y=float((ob[s].min()+un[s].max())/2)
            if x<X[0]+.12*q or not any(.35*q<x-(s_[0]+s_[2])/2<1.7*q and s_[1]-1.2*q<y<s_[3]+1.2*q and s_[3]-s_[1]>1.8*q for s_ in haelse):continue
            if min((abs(y-v) for x0,x1,ys,_ in linien for v in ys if x0-q<x<x1+q),default=9e9)<.27*q or any(np.hypot(x-o[0],y-o[1])<.5*q for o in schon):continue
            aus.append((x,y,float((b+h)/4)));break
    return aus
