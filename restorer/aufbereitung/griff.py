"""Gitarrengriffbilder: Gitter aus gleichmaessigen Saiten und Buenden mit Punkten. Als Ganzes erkennen und neu zeichnen;
passt das Modell nicht genau zum Druck, bleibt das Druckbild unveraendert stehen."""
import cv2,numpy as np
def _kontrast(p,pos,d):
    """Dunkelheit an den Linien und jeweils in der Mitte dazwischen"""
    r=max(1,int(round(.1*d)));n=len(p);an=np.array([p[max(0,int(round(x))-r):int(round(x))+r+1].max(initial=0) for x in pos]);zw=np.array([np.median(p[max(0,int((a+b)/2)-r):int((a+b)/2)+r+1]) if n else 0 for a,b in zip(pos,pos[1:])]);return an,zw
def _raster(p,a,z,zahlen,mind):
    """Anzahl gleichmaessiger Linien zwischen a und z"""
    best=None
    for n in zahlen:
        d=(z-a)/(n-1)
        if d<mind:continue
        pos=np.linspace(a,z,n);an,zw=_kontrast(p,pos,d);k=an[1:-1]-np.maximum(zw[:-1],zw[1:]) if n>2 else np.array([0.]);w=float(np.mean(k))-1.0*float(np.maximum(.03-k,0).mean())/.03*.1
        # Linien, die das Raster nicht erklaert
        rest=np.ones(len(p),bool)
        for x in pos:rest[max(0,int(x-.22*d)):int(x+.22*d)+1]=False
        rest[:max(0,int(a))]=False;rest[int(z):]=False;u=float(np.percentile(p[rest],97)) if rest.any() else 0;w-=.8*max(0,u-float(np.median(zw))-.04)
        if best is None or w>best[0]:best=(w,n,pos,an,zw,float(k.min()))
    return best
def _kreis(g,x,y,r):
    a,b=int(y-r),int(x-r);R=int(2*r)+2;yy,xx=np.mgrid[a:a+R,b:b+R]
    if a<0 or b<0 or a+R>g.shape[0] or b+R>g.shape[1]:return 0.
    m=(yy-y)**2+(xx-x)**2<=r*r;return float(np.minimum(g[a:a+R,b:b+R],1)[m].mean())
def _gitter(g,q,A):
    """Gitter, die das Modell nicht versteht (z. B. mit Barre-Bogen): nur als Druckbild schuetzen"""
    m=(g>.16).astype(np.uint8);v=cv2.morphologyEx(m,cv2.MORPH_OPEN,np.ones((int(1.6*q),1),np.uint8));h=cv2.morphologyEx(m,cv2.MORPH_OPEN,np.ones((1,int(1.7*q)),np.uint8))
    h&=1-cv2.dilate(cv2.morphologyEx(h,cv2.MORPH_OPEN,np.ones((1,int(8*q)),np.uint8)),np.ones((int(.24*q)|1,1),np.uint8));n,l,st,_=cv2.connectedComponentsWithStats(cv2.dilate(h|v,np.ones((3,3),np.uint8)));aus=[]
    def linien_(p,gr):
        r=np.flatnonzero(np.diff(np.r_[0,(p>gr).astype(int),0]));return (r[::2]+r[1::2])/2
    for nr,(x,y,w,hh,a) in enumerate(st[1:],1):
        if not(2*q<w<7*q and 2*q<hh<8*q) or any(min(x+w,b['kasten'][2])>max(x,b['kasten'][0]) and min(y+hh,b['kasten'][3])>max(y,b['kasten'][1]) for b in A):continue
        e=l[y:y+hh,x:x+w]==nr;S=linien_(((v[y:y+hh,x:x+w]>0)&e).sum(0),.55*hh);B=linien_(((h[y:y+hh,x:x+w]>0)&e).sum(1),.6*w)
        if not(4<=len(S)<=7 and len(B)>=3):continue
        d=np.diff(S);f=np.diff(B)
        if d.max()>1.3*d.min() or S[0]>.2*w or S[-1]<.8*w or f.min()<.35*q:continue       # gleichmaessige Saiten bis an beide Raender
        r=int(.4*q);aus.append(dict(kasten=(int(x-r),int(y-.15*q),int(x+w+r),int(y+hh+.15*q)),formen=[],sicher=False,saiten=len(S),buende=len(B),gitter=True))
    return aus
def finde(g,q):
    A=_finde_alle(g,q);return A+_gitter(g,q,A)
def _finde_alle(g,q):
    """Alle Bilder einer Seite sind gleich gross und haben gleich viele Buende: blasse mit diesem Vorwissen nachsuchen"""
    A=_finde(g,q,.16);M=[a for a in A if a['sicher']]
    if len(M)<2:return A
    sat=float(np.mean([a['sattel'] for a in M]))>.5;A=_finde(g,q,.16,sattel=sat);M=[a for a in A if a['sicher']] or M
    w=np.median([a['mass'][0] for a in M]);h=np.median([a['mass'][1] for a in M]);nb=int(np.bincount([a['buende'] for a in M]).argmax())
    fremd=lambda a:abs(a['mass'][0]/w-1)>.12 or abs(a['mass'][1]/h-1)>.12 or a['buende']!=nb
    for sch in(.16,.11,.075,.05):
        for a in _finde(g,q,sch,nb,h,sat):
            if abs(a['mass'][0]/w-1)>.12 or abs(a['mass'][1]/h-1)>.12:continue
            k=a['kasten'];deckt=[b for b in A if min(k[2],b['kasten'][2])>max(k[0],b['kasten'][0]) and min(k[3],b['kasten'][3])>max(k[1],b['kasten'][1])]
            if deckt and all(b['sicher'] and not fremd(b) for b in deckt):continue
            if deckt and not a['sicher']:continue                    # unsicher: nur als Schutz des Druckbilds, wo sonst nichts steht
            A=[b for b in A if not any(b is d for d in deckt)]+[a]
    sz=int(np.bincount([a['saiten'] for a in A if a['sicher']] or [6]).argmax())
    for a in A:a['sicher']=a['sicher'] and a['saiten']==sz and not(a['buende']!=nb and abs(a['mass'][1]/h-1)<.06)      # gleich hoch, aber andere Zahl Querlinien: verlesen
    return A
def _gleich_dick(gg,S,o,dk):
    """Ein Sattel ist ueberall gleich dick. Ein Barre-Bogen dicht ueber dem Gitter ist nur in der Mitte dick, aussen steht darunter Papier"""
    a,b=max(0,int(o+.15*dk)),int(o+.85*dk)+1;w=[float(gg[a:b,int(l+.35*(r-l)):int(l+.65*(r-l))+1].mean()) for l,r in zip(S,S[1:])]
    return len(w)<3 or min(w[0],w[-1])>.72*max(w)
def _finde(g,q,schwelle,buende=None,hoehe=None,sattel=None):
    """g: Tinte 0..1 -> [dict(kasten, saiten, buende, punkte, ...)]"""
    m=(g>schwelle).astype(np.uint8);h=cv2.morphologyEx(m,cv2.MORPH_OPEN,np.ones((1,int(1.7*q)),np.uint8));v=cv2.morphologyEx(m,cv2.MORPH_OPEN,np.ones((int(1.2*q),1),np.uint8))
    h&=1-cv2.dilate(cv2.morphologyEx(h,cv2.MORPH_OPEN,np.ones((1,int(8*q)),np.uint8)),np.ones((int(.24*q)|1,1),np.uint8))      # Notenlinien: ein Griffbild dicht darueber haengt sonst an ihnen
    n,l,st,_=cv2.connectedComponentsWithStats(cv2.dilate(h|v,np.ones((3,3),np.uint8)));aus=[]
    for nr,(x,y,w,hh,a) in enumerate(st[1:],1):
        if not(1.8*q<w<7*q and 1.8*q<hh<7*q):continue
        # Rand: Ausdehnung der waagerechten Linien
        r=int(.9*q);X0,Y0=max(0,x-r),max(0,y-r);c=np.minimum(g[Y0:y+hh+r,X0:x+w+r],1);ei=l[Y0:y+hh+r,X0:x+w+r]==nr;H=h[Y0:y+hh+r,X0:x+w+r]*ei
        zz=np.flatnonzero(H.sum(1)>.75*H.sum(1).max())
        if not len(zz) or np.ptp(zz)<1.2*q:continue
        ln=[(np.flatnonzero(H[i])[0],np.flatnonzero(H[i])[-1]) for i in zz];a0=float(np.median([s for s,_ in ln]));a1=float(np.median([s for _,s in ln]))
        # oben und unten: auch blasse Randlinien, bis dorthin reichen die Saiten
        Vv=np.flatnonzero(((v[Y0:y+hh+r,X0:x+w+r]>0)&ei).any(1));lz=np.flatnonzero(H.sum(1)>.4*H.sum(1).max());lz=lz[(lz>=Vv[0]-.15*q)&(lz<=Vv[-1]+.15*q)] if len(Vv) else lz
        o,u=min(int(zz[0]),int(lz[0])),max(int(zz[-1]),int(lz[-1]));pz=c[:,int(a0)+2:max(int(a0)+3,int(a1)-1)].mean(1);ps=c[o:u+1].mean(0)
        def mitte(p,i,d):                                            # Randlinie genau: Schwerpunkt
            i=int(np.clip(i,0,len(p)-1));s=slice(max(0,i-d),i+d+1);w_=np.maximum(p[s]-.5*p[s].max(),0);return float((np.arange(len(p))[s]*w_).sum()/max(w_.sum(),1e-6))
        d=max(2,int(.12*q));a0,a1=mitte(ps,a0+1,d),mitte(ps,a1-1,d)
        s=_raster(ps,a0,a1,(4,5,6,7),.3*q)
        # oberster Strich kann ein dicker Sattel sein
        while o<u-q and pz[o]<=.6*pz[o:o+int(.4*q)].max():o+=1
        dk=0
        while o+dk<u and pz[o+dk]>.6*pz[o:o+int(.4*q)].max():dk+=1
        zt=[i for i in range(o,u+1) if pz[i]>.6*pz[o:u+1].max()];un=mitte(pz,u-1,d);du=max(1,sum(1 for i in range(max(0,int(un-.3*q)),min(len(pz),int(un+.3*q)+1)) if pz[i]>.55*pz[int(round(un))]))
        ob=o+dk/2 if dk<.2*q else o+dk-du/2
        f=_raster(pz,ob,un,(3,4,5,6,7,8),.4*q)
        # blasse Zwischenlinien: doppelt so feines Raster gilt, wenn alle zusaetzlichen Linien als Spitze zu sehen sind
        while f and s and f[1]<=4 and (un-ob)/(f[1]-1)>1.35*(s[2][1]-s[2][0]):
            nn=2*f[1]-1;pos=np.linspace(ob,un,nn);sp=pos[1]-pos[0];neu_=pos[1::2];rk=int(round(.12*sp))+1;k_=min(pz[int(round(y_))-rk:int(round(y_))+rk+1].max()-min(np.median(pz[int(y_-.42*sp):int(y_-.25*sp)+1]),np.median(pz[int(y_+.25*sp):int(y_+.42*sp)+1])) for y_ in neu_)
            if k_<.012:break
            f=(f[0],nn,pos,None,None,max(f[5],.04))
        if buende and f and s and abs((un-ob)/hoehe-1)<.12:f=(max(f[0],.1),buende,np.linspace(ob,un,buende),None,None,max(f[5],.04))
        if s is None or f is None or s[1] not in(4,5,6,7) or s[0]<.06 or f[0]<.1 or s[5]<.015 or f[5]<.04:continue
        S,B=s[2],f[2];ds,db=S[1]-S[0],B[1]-B[0]
        # laufen die Saiten ueber den Rand des Rasters hinaus bis zu einer weiteren Linie, gehoert die dazu
        sx=np.clip(np.round(S).astype(int),1,c.shape[1]-2);zx=np.clip(np.round((S[1:]+S[:-1])/2).astype(int),0,c.shape[1]-1);sai=lambda a,b:(np.max([c[a:b,sx+i] for i in(-1,0,1)],0).mean(0)-c[a:b][:,zx].mean()) if b>a else np.zeros(1)
        innen=float(np.median(sai(int(B[0]+.25*db),int(B[1]-.25*db)))) if len(B)>1 else 0
        for ri in(-1,1):
            for _ in range(2):
                r_=B[0] if ri<0 else B[-1];y_=r_+ri*db;a_,b_=sorted((int(r_+ri*.25*db),int(r_+ri*.75*db)))
                if not 1<=y_<c.shape[0]-1 or a_<0 or b_>c.shape[0] or (sai(a_,b_)>.4*innen).mean()<.8:break
                B=np.r_[y_,B] if ri<0 else np.r_[B,y_]
                if ri<0:dk=0;o=int(y_)
        un=B[-1]
        if not .35<ds/db<1.6:continue
        satt=float(np.percentile(c,96));gg=np.clip(c/satt,0,1);P=[];ra=.27*ds
        stk=[];eng_s=False
        for y_ in B[1:]:
            i=int(round(y_));a_=pz[max(0,i-int(.3*db)):i+int(.3*db)+1];stk.append(int((a_>.6*a_.max()).sum()))
        dick_=dk>=.2*q and dk>1.6*np.median(stk)
        if sattel is not None:
            if sattel:
                a_=max(0,int(B[0]-.4*q));w_=np.flatnonzero(pz[a_:int(B[0]+.4*q)]>.6*pz[a_:int(B[0]+.4*q)].max())
                if len(w_):o=a_+int(w_[0]);dk=int(w_[-1]-w_[0])+1;dick_=dk>1.35*np.percentile(stk,25) or dk>=.3*q;dk=max(dk,int(.2*q)) if dick_ else 0
                else:dick_=False;dk=0                                # wo der Sattel sein muesste, ist keine Tinte
            elif dick_:eng_s=True
        if dick_ and not _gleich_dick(gg,S,o,dk):dick_=eng_s=False;dk=0
        # jede Zelle (Saite x Bund) bewerten; Finger sitzen in der Mitte zwischen zwei Buenden, nicht auf der Linie
        leer=[];eng=False
        for x_ in S:                                                 # je Saite hoechstens ein Finger
            je=[]
            for y0,y1 in zip(B,B[1:]):
                ys=np.arange(max(y0+.27*db,o+dk+.8*ra if dick_ and y0==B[0] else 0),y1-.27*db,1.)
                if not len(ys):eng=True;continue
                w_=np.array([_kreis(gg,x_,yy,ra) for yy in ys]);k=ys[w_>w_.max()-.03];je.append((float(w_.max()),float(k.mean())))
            je.sort(reverse=True)
            if je and je[0][0]>=.72:P.append([float(x_),je[0][1],je[0][0]]);je=je[1:]
            leer+=[a_ for a_,_ in je]
        # sicher nur, wenn volle und leere Zellen klar getrennt sind
        luecke=min([p[2] for p in P]+[1.])-max(leer+[0.]);eng|=luecke<.2 or max(leer+[0.])>.62;P=[p[:2] for p in P]
        # Gitter geht seitlich weiter: Saiten fehlen
        for x_ in(S[0]-.5*ds,S[-1]+.5*ds):
            xi=int(round(x_))
            if 1<=xi<gg.shape[1]-1 and np.mean([gg[max(0,int(y_)-2):int(y_)+3,xi-1:xi+2].max(0).mean()>.45 for y_ in B])>.6:eng=True
        # Groesse der Punkte: groesster Kreis, der noch voll ist, gemeinsam fuer das ganze Bild
        rr=0.
        if P:
            R=[]
            for x_,y_ in P:
                t=[r_ for r_ in np.arange(.2,.62,.02)*ds if _kreis(gg,x_,y_,r_)>.74];R.append(max(t) if t else ra)
            rr=float(np.median(R))
        quer=[]
        for i,(x_,y_) in enumerate(P):                                # Barre: dicker Querstrich zwischen Nachbarpunkten
            for x2,y2 in P[i+1:]:
                if .8*ds<x2-x_<1.2*ds and abs(y2-y_)<.2*db and _kreis(gg,(x_+x2)/2,(y_+y2)/2,.2*ds)>.72:quer.append((x_,y_,x2,y2))
        ts=max(.07*q,1.6);tb=float(np.clip(du,ts,.16*q))
        mod=np.zeros(c.shape,np.uint8);F=[];ell=lambda x_,y_,r_:np.stack([x_+r_*np.cos(np.linspace(0,2*np.pi,40,endpoint=False)),y_+r_*np.sin(np.linspace(0,2*np.pi,40,endpoint=False))],1)
        rec=lambda x0,y0,x1,y1:np.array([[x0,y0],[x1,y0],[x1,y1],[x0,y1]],float)
        for x_ in S:F.append(rec(x_-ts/2,B[0]-tb/2,x_+ts/2,B[-1]+tb/2))
        for i,y_ in enumerate(B):F.append(rec(S[0]-ts/2,y_-tb/2,S[-1]+ts/2,y_+tb/2))
        if dick_:F.append(rec(S[0]-ts/2,o,S[-1]+ts/2,o+dk))
        for x_,y_ in P:F.append(ell(x_,y_,rr))
        for x0,y0,x1,y1 in quer:F.append(rec(x0,(y0+y1)/2-.6*rr,x1,(y0+y1)/2+.6*rr))
        for p in F:cv2.fillPoly(mod,[np.round(p).astype(np.int32)],1)
        # Probe: jede deutliche Tinte im Gitter ist erklaert, jeder Punkt des Modells hat Tinte
        k=np.ones((2*max(1,int(.09*q))+1,)*2,np.uint8);t=slice(max(0,int(B[0]-.1*q)),int(B[-1]+.1*q)+1),slice(max(0,int(S[0]-.1*q)),int(S[-1]+.1*q)+1);nah=cv2.dilate(mod,k)[t]>0;frei=(gg[t]>.6)&~nah;anteil=float(frei.sum()/max(1,(gg[t]>.6).sum()))
        rb=max(1,int(.1*q));zl_=lambda y_:gg[max(0,int(y_)-rb):int(y_)+rb+1,int(S[0]):int(S[-1])+1].max(0,initial=0);fr_=np.min(np.abs(np.arange(int(S[0]),int(S[-1])+1)[:,None]-S[None]),1)>.25*ds;gru=float(np.median([np.median(zl_((a_+b_)/2)[fr_]) for a_,b_ in zip(B,B[1:])]));belegt=min(float((zl_(y_)[fr_]>min(.4,gru+.05)).mean()) for y_ in B)      # jede Querlinie ist auch gedruckt: dunkler als die Zellen daneben
        ka_=float(o) if dick_ else B[0];oben_=float((gg[max(0,int(ka_-.4*q)):max(1,int(ka_-.2*q)),int(S[0]-.3*q):int(S[-1]+.3*q)]>.5).any(0).mean()) if ka_>.4*q else 0      # Ringe fuer leere Saiten sitzen direkt auf dem Gitter
        o_=(o-1 if dick_ else B[0]-du/2-1) if oben_>.08 else o-.15*q
        aus.append(dict(kasten=(int(X0+min(S[0],a0)-.25*q),int(Y0+o_),int(X0+S[-1]+.25*q)+1,int(Y0+B[-1]+.25*q)+1),formen=[p+[X0,Y0] for p in F],belegt=round(belegt,2),sicher=anteil<.07 and not eng and not eng_s and belegt>.6,luecke=round(luecke,2),anteil=round(anteil,3),sattel=bool(dick_),mass=(float(S[-1]-S[0]),float(B[-1]-B[0])),saiten=s[1],buende=len(B),punkte=len(P),guete=(round(s[0],2),round(f[0],2),round(s[5],3),round(f[5],3))))
    return aus
if __name__=='__main__':
    import sys,putzen
    A=[]
    for k in sys.argv[1:]:
        z=np.load(f'roh/{k}.npz',allow_pickle=True);o=z['orig'];q=float(np.median([x[3] for x in z['l']]));G=finde(putzen.hintergrund(o),q);print(k,'q',round(q,1),len(G))
        for g in G:
            print('  ',{a:b for a,b in g.items() if a!='formen'});x0,y0,x1,y1=g['kasten'];x0-=20;y0-=30;c=o[y0:y1+20,x0:x1+20];n=np.full((c.shape[0]*4,c.shape[1]*4),255,np.uint8)
            for p in g['formen']:cv2.fillPoly(n,[np.round(((p-[x0,y0])*4+2)*8).astype(np.int32)],0,cv2.LINE_AA,3)
            i=np.hstack([cv2.resize(c,(n.shape[1],n.shape[0]),interpolation=cv2.INTER_CUBIC),n]);A.append(cv2.copyMakeBorder(cv2.resize(i,(380,int(380*i.shape[0]/i.shape[1])),interpolation=cv2.INTER_AREA),2,2,2,2,0))
    if A:
        h=max(a.shape[0] for a in A);A=[cv2.copyMakeBorder(a,0,h-a.shape[0],0,0,0,value=255) for a in A]
        while len(A)%5:A.append(np.full_like(A[0],255))
        cv2.imwrite('griff.png',np.vstack([np.hstack(A[i:i+5]) for i in range(0,len(A),5)]))
