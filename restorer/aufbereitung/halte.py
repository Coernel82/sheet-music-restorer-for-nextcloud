"""Halteboegen zwischen zwei gleich hohen Koepfen, die mit einer Notenlinie verschmelzen: symmetrische Kurve als Ganzes einpassen.
Neben den Linien muss die Kurve auf der Mitte eines duennen Strichs liegen, an der Linie auf Tinte."""
import numpy as np,cv2
TEST=False
def karten(O,linien,q,sw=.4):
    """grat: 1 auf der Mitte duenner Striche; zone: nahe einer Notenlinie; dicke: Strichstaerke an der Mitte"""
    H,W=O.shape;m=O>sw;zone=np.zeros((H,W),bool);li=np.zeros((H,W),bool)
    for a,z,ys,_ in linien:
        for v in ys:zone[max(0,int(v-.13*q)):int(v+.13*q)+1,max(0,int(a)):int(z)]=True;li[max(0,int(round(v))-1):int(round(v))+2,max(0,int(a)):int(z)]=True
    d=np.diff(np.pad(m.astype(np.int8),((1,1),(0,0))),axis=0);c,s=np.nonzero(d.T==1);c2,e=np.nonzero(d.T==-1);t=e-s;cu=np.vstack([np.zeros((1,W),np.int32),np.cumsum(li,0,dtype=np.int32)]);an=cu[e,c]>cu[s,c]
    for x,o,u in zip(c[an&(t<.75*q)],s[an&(t<.75*q)],e[an&(t<.75*q)]):zone[o:u,x]=True      # mit einer Linie verschmolzen
    ok=(t<=.42*q)&(t>=.05*q)&~an;c,s,e,t=c[ok],s[ok],e[ok],t[ok]
    grat=np.zeros((H,W),np.float32);dick=np.zeros((H,W),np.float32);mi=(s+e-1)/2;r=int(.16*q)+1
    for j in range(-r,r+1):
        y=np.round(mi).astype(int)+j;g=(y>=0)&(y<H);w=np.clip(1.25-np.abs(y-mi)/(.13*q),0,1);np.maximum.at(grat,(y[g],c[g]),w[g].astype(np.float32));dick[y[g],c[g]]=t[g]
    return grat,zone,m,dick
def _kurve(x0,x1,ye,h,p,s,U):
    X=x0+(x1-x0)*(U+1)/2;return X,ye-s*h*(1-np.abs(U)**p)
def _auslauf(X,Y,grat,zone,ink,frei,q):
    """Kurve an beiden Enden dem Strich folgen lassen, bis er aufhoert: ein kuerzerer Bogen liesse Reste stehen, die wie Punkte aussehen"""
    H,W=grat.shape;X,Y=list(X),list(Y);r=max(1,int(round(.1*q)))
    for d in(-1,1):
        n=max(3,int(.5*q));a,b=(X[0],Y[0]),(X[min(n,len(X)-1)],Y[min(n,len(Y)-1)])
        if d>0:a,b=(X[-1],Y[-1]),(X[-1-min(n,len(X)-1)],Y[-1-min(n,len(Y)-1)])
        m=(a[1]-b[1])/max(1,abs(a[0]-b[0]));y=a[1];x=int(a[0]);N=[];gut=0;leer=0
        for i in range(1,int(1.3*q)):
            x+=d;y+=m
            if not(0<=x<W and r+1<=y<H-r-1):break
            v=int(round(y))
            if not frei[v,x]:break
            g=grat[v-r:v+r+1,x];j=int(g.argmax())
            if g[j]>.5:y+=.4*(v-r+j-y);m+=.08*(v-r+j-y);gut=i;leer=0
            elif not(zone[v,x] and ink[v,x]):leer+=1
            N.append((float(x),y))
            if leer>.12*q:break
        N=N[:gut]
        if d<0:X[:0],Y[:0]=[e[0] for e in N[::-1]],[e[1] for e in N[::-1]]
        else:X+=[e[0] for e in N];Y+=[e[1] for e in N]
    return np.array(X),np.array(Y)
def auslaufen(R,O,linien,q,frei):
    if not R:return R
    grat,zone,ink,_=karten(O,linien,q);aus=[]
    for X,Y,D in R:
        x,y=_auslauf(X,Y,grat,zone,ink,frei,q);v=int(round(X[0]-x[0]));aus.append((x,y,np.pad(D,(v,len(x)-len(X)-v),mode='edge')))
    return aus
def finde(O,q,linien,koepfe,A,frei):
    """erst bei ueblicher Schwelle, dann blasse Boegen fuer die uebrigen Kopfpaare"""
    aus=_finde(O,q,linien,koepfe,A,frei,.4)
    for r in _finde(O,q,linien,koepfe,A,frei,.2):
        if not any(min(r[0][-1],u[0][-1])-max(r[0][0],u[0][0])>.3*(r[0][-1]-r[0][0]) and abs(np.median(r[1])-np.median(u[1]))<.5*q for u in aus):aus.append(r)
    return aus
def _finde(O,q,linien,koepfe,A,frei,sw):
    grat,zone,ink,dick=karten(O,linien,q,sw);H,W=O.shape;aus=[];K=sorted((float(k[0]),float(k[1])) for k in koepfe);U=np.linspace(-1,1,41)
    x0_=np.array([.15,.5,.85,1.2,1.5]);G=np.array([(a,b,y,h,p) for a in x0_ for b in x0_ for y in(.1,.35,.6,.85,1.1) for h in(.25,.4,.55,.7,.9,1.15) for p in(2.,2.7)])
    def wert(x0,x1,ye,h,p,s):
        X=x0[:,None]+(x1-x0)[:,None]*(U+1)/2;Y=ye[:,None]-s*h[:,None]*(1-np.abs(U)[None]**p[:,None]);xi=np.clip(np.round(X).astype(int),0,W-1);yi=np.clip(np.round(Y).astype(int),0,H-1)
        z=zone[yi,xi];g=grat[yi,xi];t=ink[yi,xi];v=np.where(z,np.where(t,.75,0),g);zm=z.mean(1);return v.mean(1)+.15*zm+.02*np.minimum((x1-x0)/q,8)-1.*(zm>.74),z,g,t      # nicht einfach der Notenlinie folgen
    for i,(ax,ay) in enumerate(K):
        n=[k for k in K[i+1:] if 2.2*q<k[0]-ax<16*q and abs(k[1]-ay)<.3*q]
        if not n:continue
        bx,by=n[0]                                                   # naechster Kopf derselben Hoehe
        for s in(1,-1):
            x0,x1=ax+G[:,0]*A,bx-G[:,1]*A;ye=(ay+by)/2-s*G[:,2]*q;h=G[:,3]*q;ok=x1-x0>1.6*q
            if not ok.any():continue
            P=[v[ok] for v in(x0,x1,ye,h,G[:,4])];w,_,_,_=wert(*P,s);j=np.argsort(-w)[:4];best=max(((float(w[a]),[float(v[a]) for v in P]) for a in j),key=lambda t:t[0])
            if best[0]<.6:continue
            for a in j:                                              # nachstellen
                w0,p0=float(w[a]),[float(v[a]) for v in P];st=[.3*q,.3*q,.12*q,.12*q,.3]
                for r in range(5):
                    for _ in range(6):
                        N=np.array([[p0[l]+(d*st[l] if l==u else 0) for l in range(5)] for u in range(5) for d in(-1,1)]);N[:,4]=np.clip(N[:,4],1.7,3.6);N[:,3]=np.clip(N[:,3],.2*q,1.5*q);v,_,_,_=wert(*N.T,s);b=int(v.argmax())
                        if v[b]<=w0+1e-4:break
                        w0,p0=float(v[b]),list(N[b])
                    st=[e/2 for e in st]
                if w0>best[0]:best=(w0,p0)
            w0,p0=best
            _,z,g,t=wert(*[np.array([e]) for e in p0],s);z,g,t=z[0],g[0],t[0];f=~z;hal=len(U)//2
            if TEST:print('   ',int(ax),int(ay),int(bx),s,round(w0,2),'zone',round(z.mean(),2),'frei',round(f[:hal].mean(),2),round(f[hal+1:].mean(),2),'grat',round(float(g[f].mean()),2) if f.any() else 0,'tinte',round(t.mean(),2),[round(v) for v in p0[:4]])
            if z.mean()<.12 or f.mean()<.24 or f.mean()<.35 and (g[f].mean()<.9 or t.mean()<.98) or min(f[:hal].mean(),f[hal+1:].mean())<.2:continue
            if (g[f]>.5).mean()<.88 or g[f].mean()<.75 or t.mean()<.95:continue
            X=np.arange(np.ceil(p0[0]),np.floor(p0[1])+1);uu=(X-p0[0])/(p0[1]-p0[0])*2-1;Y=p0[2]-s*p0[3]*(1-np.abs(uu)**p0[4]);yi,xi=np.round(Y).astype(int),X.astype(int)
            if yi.min()<2 or yi.max()>=H-2 or not frei[yi,xi][int(.1*len(X)):int(.9*len(X))].mean()>.9:continue
            d=dick[yi,xi][~zone[yi,xi]];d=d[d>0]
            if len(d)<.4*q:continue
            tm=float(np.clip(np.median(d),.08*q,.3*q));D=np.clip(tm*(.6+.6*np.cos(uu*np.pi/2)**.6),1.6,None);aus.append((X.astype(float),Y,D,round(w0,2)))
    gut=[]                                                           # dieselbe Tinte darf nur ein Kopfpaar beanspruchen
    for r in sorted(aus,key=lambda r:-r[3]):
        if not any(min(r[0][-1],u[0][-1])-max(r[0][0],u[0][0])>.4*min(r[0][-1]-r[0][0],u[0][-1]-u[0][0]) and abs(r[1][len(r[1])//2]-u[1][len(u[1])//2])<.4*q for u in gut):gut.append(r)
    return gut
if __name__=='__main__':
    import sys,putzen,geometrie as G,time
    A_=[];TEST='-v' in sys.argv;sys.argv=[a for a in sys.argv if a!='-v']
    for k in sys.argv[1:]:
        z=np.load(f'roh/{k}.npz',allow_pickle=True);li=[tuple(x) for x in z['l']];q=float(np.median([g[3] for g in li]));O=putzen.hintergrund(z['orig']);ks,F=G.koepfe(z['b'].copy(),q);t=time.time()
        if not F:continue
        import hohl;ho=hohl.hohle(z['roh'],q,F,[],li,ks);hk=[c for _,c_,_ in ho for c in c_]
        R=finde(O,q,li,list(ks)+hk,F[0],np.ones(O.shape,bool));print(k,len(R),round(time.time()-t,1),'s',[(int(r[0][0]),int(r[1].mean()),r[3]) for r in R],flush=True);B=cv2.cvtColor(z['orig'],cv2.COLOR_GRAY2BGR)
        for X,Y,D,w in R:
            cx,cy=int(X.mean()),int(Y.mean());r=(slice(max(0,cy-55),cy+55),slice(max(0,cx-140),cx+140));u=B[r].copy();cv2.polylines(B,[np.stack([X,Y],1).round().astype(np.int32)],False,(0,0,255),2)
            for s in(u,B[r]):c=np.full((110,280,3),255,np.uint8);c[:s.shape[0],:s.shape[1]]=s;cv2.putText(c,k,(2,10),0,.35,(200,0,0));A_.append(c)
    while len(A_)%6:A_.append(np.full((110,280,3),255,np.uint8))
    if A_:cv2.imwrite('ha.png',np.vstack([np.hstack(A_[i:i+6]) for i in range(0,len(A_),6)]))
