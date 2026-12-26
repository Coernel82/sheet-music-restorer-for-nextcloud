"""Halteboegen, die flach auf einer Notenlinie liegen: Scheitel ueber der Linie, Enden darunter (oder umgekehrt). Gemessen an der freien Kante der verschmolzenen Tinte."""
import numpy as np
def _laeufe(sp):
    d=np.diff(np.r_[0,sp.astype(np.int8),0]);return list(zip(np.flatnonzero(d==1),np.flatnonzero(d==-1)-1))
def messpunkte(O,a,z,v,ys,q,d,frei,sw=.4):
    """je Spalte: (x, mitte oder kante, art, staerke); art 0 frei, +1 Kante oben, -1 Kante unten"""
    H=O.shape[0];y0,y1=int(v-1.5*q),int(v+1.5*q)+1
    if y0<0 or y1>H:return []
    F=O[y0:y1,a:z]>sw;S=frei[y0:y1,a:z];aus=[];hb=d/2+.5
    yo,yu=int(v-hb-.1*q)-y0,int(v+hb+.1*q)-y0+1;oo,uu=int(v-.6*q)-y0,int(v+.6*q)-y0;mi=int(v)-y0;nahe=np.zeros(z-a,bool)
    for k,l in((yo,oo),(yu,uu)):                                      # nur Spalten bei laengerer Verdickung der Linie untersuchen
        c=F[k]&F[mi]&~F[l]
        for o,u in _laeufe(np.convolve(c,np.ones(5),'same')>0):
            if u-o>1.1*q and c[o:u+1].mean()>.6:nahe[max(0,int(o-4*q)):int(u+4*q)]=True
    for i in np.flatnonzero(nahe):
        for s,e in _laeufe(F[:,i]):
            o,u=s+y0,e+y0
            if not S[s:e+1,i].all():continue
            nah=[w for w in ys if o-1<=w<=u+1]
            if not nah:
                if e-s+1<.36*q and s>0 and e<F.shape[0]-1:aus.append((a+i,(o+u)/2,0,e-s+1))
            elif len(nah)==1 and abs(nah[0]-v)<1:
                ob,un=v-o-hb,u-v-hb
                if .07*q<ob<.55*q and un<.09*q:aus.append((a+i,o-.5,1,ob))
                elif .07*q<un<.55*q and ob<.09*q:aus.append((a+i,u+.5,-1,un))
    return aus
def finde(O,q,linien,d,frei):
    """-> [(X,Y,D)]"""
    aus=[]
    for a,z,ys,_ in linien:
        a,z=max(0,int(a)),min(O.shape[1],int(z))
        for v,sw in[(v,sw) for sw in(.4,.62) for v in ys]:            # weiche Scans: erst bei hoeherer Schwelle trennen sich Linie und Bogen
            M=messpunkte(O,a,z,v,ys,q,d,frei,sw)
            if not M:continue
            M=np.array(M,float)
            for ri in(1,-1):                                         # ri=1: Scheitel oben
                h_=(v-M[:,1])*ri;E=M[(M[:,2]==ri)|(M[:,2]==0)&(h_>.05*q)&(h_<.75*q)]     # Scheitel kann frei ueber der Linie schweben
                if len(E)<1.2*q:continue
                br=np.flatnonzero(np.diff(E[:,0])>.5*q)+1
                for g in np.split(E,br):
                    if len(g)<1.2*q or (g[:,2]==ri).sum()<.5*q or len(g)<.6*(g[-1,0]-g[0,0]):continue
                    r=_bogen(M,g,ri,v,q,d,O)
                    if r is None:continue
                    if any(r[0][0]<X[-1] and r[0][-1]>X[0] and abs(np.median(r[1])-np.median(Y))<.5*q for X,Y,_ in aus):continue
                    aus.append(r)
    return aus
def _bogen(M,g,ri,v,q,d,O):
    t0=M[M[:,2]==0];l0,l1=g[0,0],g[-1,0];nah=t0[(t0[:,0]>l0-3*q)&(t0[:,0]<l1+3*q)];tm=float(np.clip(np.median(nah[:,3]) if len(nah)>.5*q else .14*q,.09*q,.24*q))
    voll=np.array([m[3] if m[2]==ri and (lambda w:len(w)==0 or w.min()>.72)(O[int(m[1]+1.5):max(int(m[1]+1.5),int(v-d/2)),int(m[0])] if ri>0 else O[int(v+d/2)+1:int(m[1]-.5),int(m[0])]) else 0. for m in g])
    sp_=float(np.clip(np.percentile(voll,85)+.04*q,1.2*tm,.42*q)) if (voll>0).mean()>.3 else 1.2*tm   # Tinte zwischen Bogen und Linie: so dick ist er mindestens
    def staerke(x,x0,x1):return .6*tm+(sp_-.6*tm)*(np.sin(np.pi*np.clip((x-x0)/max(1,x1-x0),0,1))**.6)
    x0,x1=l0,l1;p=None;N=lambda x:(x-(l0+l1)/2)/(l1-l0)*2
    def punkte(x0,x1):
        m=(M[:,0]>=x0)&(M[:,0]<=x1);Q=M[m];y=Q[:,1]+Q[:,2]*staerke(Q[:,0],x0,x1)/2;return Q,y
    # Scheitelstueck allein
    Q,y=punkte(x0,x1);ob_=lambda Q:(Q[:,2]==ri)|(Q[:,2]==0)&((v-Q[:,1])*ri>.05*q)&((v-Q[:,1])*ri<.75*q)
    k=ob_(Q);p=np.polyfit(N(Q[k,0]),y[k],2)
    for _ in range(3):
        r=np.abs(y-np.polyval(p,N(Q[:,0])));k=ob_(Q)&(r<max(1.5,2.5*np.median(r[ob_(Q)])))
        if k.sum()<.8*q:return None
        p=np.polyfit(N(Q[k,0]),y[k],2)
    if p[0]*ri<=0:return None                                         # kein Scheitel in diese Richtung
    for _ in range(40):                                              # nach aussen wachsen
        w0,w1=x0,x1;Q,y=punkte(x0-.5*q,x1+.5*q);xs=Q[:,0];r=np.abs(y-np.polyval(p,N(xs)));aussen=np.maximum(l0-xs,xs-l1)/q
        k=r<.07*q+1+.05*np.clip(aussen,0,3)*(1.+.0*r);neu=xs[k]
        if not len(neu):break
        # auf der Linie entlang darf die Messung fehlen
        def rand(xe,ri_):
            x=xe
            for _s in range(int(2.6*q)):
                x+=ri_;yp=np.polyval(p,N(x))
                if ((np.abs(neu-x)<1)).any():return x
                if abs(yp-v)>.2*q and _s>.25*q:break
            return xe
        x0,x1=rand(x0,-1),rand(x1,1);Q,y=punkte(x0,x1);r=np.abs(y-np.polyval(p,N(Q[:,0])));k=r<.12*q+1
        if k.sum()<q:return None
        gd=4 if (x0<l0-.5*q or x1>l1+.5*q) and len(np.unique(Q[k,0]))>2.5*q else 2
        w=np.where(Q[k,2]==0,1.5,1.);p=np.polyfit(N(Q[k,0]),y[k],gd,w=w)
        if x0==w0 and x1==w1:break
    # Auslaeufer jenseits der Linie: Punkt fuer Punkt verfolgen
    B=[(Q[k,0],y[k],0)];G=M[(M[:,1]-v)*ri>.02*q];sp={}
    for m in G:sp.setdefault(int(m[0]),[]).append((m[1]-ri*tm*.35 if m[2]==-ri else m[1]))
    for xe,ri_ in((x0,-1),(x1,1)):
        x,yv,st,luecke,T=int(xe),None,0.,0,[]
        for _s in range(int(5*q)):
            x+=ri_;c=sp.get(x,[]);w=[u for u in c if abs(u-(v if yv is None else yv+st*(luecke+1)))<(.32*q+.2*_s if yv is None else .07*q+1)]
            if w:
                yn=min(w,key=lambda u:abs(u-(v if yv is None else yv)));T.append((x,yn));yv=yn;luecke=0
                if len(T)>5:n=min(len(T)-1,int(.5*q));st=(T[-1][1]-T[-1-n][1])/max(1,abs(T[-1][0]-T[-1-n][0]))
            else:
                luecke+=1
                if yv is not None and luecke>.3*q:
                    if len(T)<.35*q:T,yv,st,luecke=[],None,0.,0       # nur ein Kruemel: weitersuchen
                    else:break
                elif yv is None and _s>3.2*q:break
        if len(T)>=.35*q and (T[-1][1]-T[0][1])*ri>.05*q:B.append((*map(np.array,zip(*T)),1))
    if not sum(len(a[0]) for a in B):return None
    schw=len(B)-1;ax=np.concatenate([a[0] for a in B]).astype(int);ay=np.concatenate([a[1] for a in B]);x0,x1=ax.min(),ax.max();X=np.arange(x0,x1+1);L=len(X)
    if L<2.2*q:return None
    ws=np.bincount(ax-x0,minlength=L).astype(float);ys_=np.bincount(ax-x0,ay,minlength=L)/np.maximum(ws,1);gem=ws>0;import kurven;Y=kurven.glatt(X.astype(float),np.interp(X,X[gem],ys_[gem]),gem.astype(float),q)
    r=np.abs(ys_[gem]-Y[gem]);n=max(3,int(.8*q));kr=(Y[2*n:]-2*Y[n:-n]+Y[:-2*n])*ri if L>3*n else np.zeros(1)-1;c=np.interp(X,[X[0],X[-1]],[Y[0],Y[-1]]);stich=((c-Y)*ri).max()
    yi=np.round(Y).astype(int);xi=X.astype(int)
    if yi.min()<2 or yi.max()>O.shape[0]-3:return None
    ti=np.maximum.reduce([O[yi+j,xi] for j in(-1,0,1)])>.35;auf=np.abs(Y-v)<.2*q
    ok=dict(rest=np.percentile(r,90)<.05*q+1,kr=(kr<-.04*q).mean()<.08,stich=stich>.2*q and stich<1.8*q,tinte=ti.mean()>.95,belegt=(gem|auf).mean()>.84 and gem.mean()>.5,schwanz=min((Y[0]-v)*ri,(Y[-1]-v)*ri)>.1*q,steil=np.abs(np.gradient(Y,X)).max()<1.2)
    if MELD is not None:MELD.append((int(x0),int(x1),round(v),ri,round(stich/q,2),round(float(np.percentile(r,90)/q),3),round(ti.mean(),2),round((gem|auf).mean(),2),round(gem.mean(),2),schw,[a for a,b in ok.items() if not b]))
    if [a for a,b_ in ok.items() if not b_] in(['schwanz'],['stich','schwanz']):
        r_=_spiegeln(O,X,Y,v,ri,q)                                    # ein Ende verschmiert: Halteboegen sind symmetrisch, das andere Ende gespiegelt suchen
        if r_ is not None:
            X,Y=r_;return X,Y,np.clip(staerke(X,X[0],X[-1]),1.6,None)
    if ZEIG and stich>.3*q and not all(ok.values()):ZEIG.append((X,Y,round(float(np.max(kr)/q),3)))
    return (X.astype(float),Y,np.clip(staerke(X,x0,x1),1.6,None)) if all(ok.values()) else None
MELD=None;ZEIG=[]
def _spiegeln(O,X,Y,v,ri,q):
    li,re=(Y[0]-v)*ri>.1*q,(Y[-1]-v)*ri>.1*q
    if li==re:return None
    X=X.astype(float);m=int(np.argmin(Y*ri));h=(X[:m+1],Y[:m+1]) if li else (X[m:][::-1],Y[m:][::-1])        # gute Haelfte von aussen zum Scheitel
    if len(h[0])<1.1*q:return None
    ru=-1 if li else 1;xm,ym=X[m],Y[m];u=np.abs(h[0]-xm)[::-1];w=(h[1]-ym)[::-1]                     # Abstand vom Scheitel -> Fall
    n=int(u.max());U=np.arange(n+1.);W=np.interp(U,u,w);best=None;H,B=O.shape
    for br in(0.,.25,.5,.75,1.,1.3,1.6,2.):                          # ebenes Mittelstueck
        for st in(.8,.88,.94,1.,1.06,1.14,1.25):
            for sk in(.85,1.,1.15):
                a=br*q+U*st;xs=xm-ru*a;ys=ym+W*sk;xi,yi=np.round(xs).astype(int),np.round(ys).astype(int)
                if xi.min()<2 or xi.max()>=B-2 or yi.min()<q or yi.max()>=H-q:continue
                d=int(.3*q);mi=np.minimum(1,np.maximum.reduce([O[yi+j,xi] for j in(-1,0,1)]));au=ys*ri>(v+ri*.2*q)*ri
                if au.sum()<.3*q:continue
                kn=mi[au]-.5*(O[yi[au]+d,xi[au]]+O[yi[au]-d,xi[au]]);g=(mi>.3).mean()+.8*kn.mean()
                if best is None or g>best[0]:best=(g,(mi>.3).mean(),kn.mean(),(mi[au]>.3).mean(),xs,ys)
    if best is None or best[1]<.95 or best[2]<.3 or best[3]<.9:return None
    g=(h[0],h[1]) if li else (h[0][::-1],h[1][::-1]);o=np.argsort(best[4]);x2,y2=best[4][o],best[5][o]
    xx=np.r_[g[0],x2] if li else np.r_[x2,g[0]];yy=np.r_[g[1],y2] if li else np.r_[y2,g[1]];Z=np.arange(np.ceil(xx[0]),np.floor(xx[-1])+1);import kurven
    o=np.argsort(xx);return Z,kurven.glatt(Z,np.interp(Z,xx[o],yy[o]),np.ones(len(Z)),q)
def weg(b,sperre,kurven,q,linien=()):
    for X,Y,D in kurven:
        n=max(3,int(.5*q));l=np.arange(1,int(.3*q)+1.)               # ausgefranste Spitzen in Laufrichtung mitnehmen
        X,Y,D=np.r_[X[0]-l[::-1],X,X[-1]+l],np.r_[Y[0]-l[::-1]*(Y[n]-Y[0])/n,Y,Y[-1]+l*(Y[-1]-Y[-1-n])/n],np.r_[l*0+D[0],D,l*0+D[-1]]
        for x,y,dd in zip(X.astype(int),Y,D):
            if not 0<=x<b.shape[1]:continue                          # Bogen am Bildrand
            r=dd/2+.13*q;o,u=y-r,y+r
            for a,z,ys,_ in linien:                                  # Schmutz zwischen Bogen und Notenlinie gehoert dazu
                if a<=x<=z:
                    for v in ys:
                        if abs(v-y)<.34*q:o,u=min(o,v-.1*q),max(u,v+.1*q)
            o,u=max(0,int(o)),int(u)+1;sp=b[o:u,x];sp[~sperre[o:u,x]]=0
if __name__=='__main__':
    import sys,cv2,putzen,time
    A=[]
    for k in sys.argv[1:]:
        z=np.load(f'roh/{k}.npz',allow_pickle=True);MELD=[];O=putzen.hintergrund(z['orig']);li=[tuple(x) for x in z['l']];q=float(np.median([g[3] for g in li]));t=time.time();K=finde(O,q,li,float(z['d']),np.ones(O.shape,bool));print(k,len(K),'q',round(q,1),round(time.time()-t,1),'s')
        for m in MELD:print('  ',*m)
        B=cv2.cvtColor(z['orig'],cv2.COLOR_GRAY2BGR)
        for X,Y,D in K:cv2.polylines(B,[np.stack([X,Y],1).round().astype(np.int32)],False,(0,0,255),2)
        for X,Y,D in K[:7]:
            cx,cy=int(X.mean()),int(Y.mean());s=B[max(0,cy-60):cy+60,max(0,cx-420):cx+420];c=np.full((120,840,3),255,np.uint8);c[:s.shape[0],:s.shape[1]]=s;A.append(c)
    if A:A+= [np.full((120,840,3),255,np.uint8)]*(-len(A)%2);cv2.imwrite('an.png',np.vstack([np.hstack(A[i:i+2]) for i in range(0,len(A),2)]))
