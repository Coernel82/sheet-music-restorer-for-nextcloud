"""Hals eines gefuellten Kopfes, von dem nur eine hauchduenne Spur gedruckt ist. Massstab ist das Rauschen derselben Seite:
dieselbe Messung an vielen Stellen ohne Zeichen. Die Laenge folgt der Spur, mindestens 2.5, hoechstens 5 Linienabstaende."""
import numpy as np,cv2
def _kontrast(O,q):
    """je Bildpunkt: Tinte in einem schmalen senkrechten Strich minus Tinte links und rechts davon"""
    b=max(1,int(round(.12*q)))|1;k=max(1,int(round(.3*q)));m=cv2.blur(O.astype(np.float32),(b,1));d=k+b//2
    M=np.float32([[1,0,d],[0,1,0]]);N=np.float32([[1,0,-d],[0,1,0]]);W,H=O.shape[1],O.shape[0];return m-np.maximum(cv2.warpAffine(m,M,(W,H)),cv2.warpAffine(m,N,(W,H)))
def finde(vorlage,q,offen,A,linien,koepfe,se=()):
    """offen: Koepfe ohne Hals -> [(x,oben,unten,kopf_y)]"""
    if not len(offen):return []
    O=np.clip(vorlage,0,1);H,W=O.shape;K=_kontrast(O,q);zeile=np.zeros(H,bool)
    for x0,x1,ys,_ in linien:
        for v in ys:zeile[max(0,int(v-.16*q)):int(v+.16*q)+1]=True       # auf den Notenlinien ist senkrecht nichts zu messen
    n=int(2.5*q)
    def spur(x,y,ri,l=n):
        a,z=(int(y+.55*q),int(y+.55*q+l)) if ri>0 else (int(y-.55*q-l),int(y-.55*q));a,z=max(0,a),min(H,z);r=np.flatnonzero(~zeile[a:z])+a
        if len(r)<.5*l or not 2<=x<W-2:return 0.,0.
        w=K[r][:,int(x)-1:int(x)+2].max(1);h=np.array_split(w,5);return float(w.mean()),float(min(np.mean(t) for t in h))      # Mittel und schwaechstes Fuenftel
    # Rauschen: freie Stellen in den Systemen
    R=np.random.default_rng(1);frei=cv2.dilate((O>.35).astype(np.uint8),np.ones((3,int(.5*q)|1),np.uint8));N=[]
    for x0,x1,ys,_ in linien:
        for _ in range(60):
            x,y=R.uniform(x0+2*q,max(x0+3*q,x1-q)),R.uniform(ys[0],ys[-1]);a,z=int(y+.55*q),int(y+.55*q)+n
            if z<H and int(x)<W-3 and frei[a:z,int(x)][~zeile[a:z]].mean()<.05:N.append(spur(x,y,1)[0])
    if len(N)<20:return []
    m,s=float(np.median(N)),float(np.percentile(N,95)-np.median(N))+.004;aus=[]
    for cx,cy in offen:
        T=[]
        for ri,sx in((1,-1),(-1,1)):                                 # nach unten links, nach oben rechts
            for dx in np.arange(-.22,.23,.05)*q:
                x=cx+sx*.93*A+dx;w,l=spur(x,cy,ri);T.append(((w-m)/s,(l-m)/s,ri,x))
        T.sort(reverse=True);g,l,ri,x=T[0];ander=max(t[0] for t in T if t[2]!=ri)
        if g<4 or l<.8 or ander>.5*g:continue
        y=cy+ri*3*q
        while abs(y-cy)<5*q and spur(x,y-ri*.55*q,ri,int(.6*q))[0]>m+max(2*s,.35*(g*s)):y+=ri*.25*q
        aus.append((x,min(cy,y),max(cy,y),cy,round(g,1),round(l,1)))
    return aus
def knoten(vorlage,q,koepfe,A,linien,se):
    """Hals, von dem nur die Kreuzungen mit den Notenlinien gedruckt sind: jenseits des Akkords sitzt auf mindestens zwei aufeinander
    folgenden Linien genau in der Halsspalte ein kleiner Knoten -> [(x,oben,unten)]"""
    O=np.clip(vorlage,0,1);H,W=O.shape;K=sorted(map(tuple,koepfe));aus=[];weg=set()
    def dicke(x,v):
        x=int(round(x));a,z=max(0,int(v-.55*q)),min(H,int(v+.55*q)+1)
        return float((O[a:z,x-1:x+2].mean(1)>.4).sum()) if 2<=x<W-2 else 0.
    def knoten_(X,v):
        """Lage des Knotens nahe X oder None: deutlich dicker als die Linie links und rechts, und schmal"""
        T=[(dicke(X+t,v),X+t) for t in np.arange(-.25,.26,.06)*q];d,x=max(T);x=float(np.mean([t[1] for t in T if t[0]==d]))
        nb=max(np.median([dicke(x+s*t*q,v) for t in(.3,.38,.46)]) for s in(1,-1))
        return x if 0<nb<.3*q and nb+max(2,.09*q)<=d<.75*q else None
    for i,c in enumerate(K):
        if i in weg:continue
        G=[i];neu=True
        while neu:
            neu=False
            for j,e in enumerate(K):
                if j not in G and any(abs(e[0]-K[g][0])<.5*A and abs(e[1]-K[g][1])<2.6*q for g in G):G.append(j);neu=True
        weg.update(G);cx=float(np.median([K[g][0] for g in G]));o,u=min(K[g][1] for g in G),max(K[g][1] for g in G)
        ys=next((v for x0,x1,v,_ in linien if x0<cx<x1 and v[0]-3*q<u and o<v[-1]+3*q),None)
        if ys is None or any(abs((s[0]+s[2])/2-cx)<1.4*A and min(s[3],u+q)-max(s[1],o-q)>0 and (s[1]<o-1.8*q or s[3]>u+1.8*q) for s in se):continue
        F=[]
        for ri in(1,-1):
            X=cx-ri*.93*A;rand=u if ri>0 else o;L=sorted((v for v in ys if .7*q<ri*(v-rand)<4.3*q),key=lambda v:ri*v);T=[]
            for v in L:
                x=knoten_(X,v)
                if x is None or T and abs(x-T[-1][0])>.13*q:break
                T.append((x,v))
            F.append((len(T),ri,T,rand))
        F.sort(key=lambda f:-f[0])
        if F[0][0]<2 or F[1][0]:continue
        _,ri,T,rand=F[0];x=float(np.mean([t[0] for t in T]));e=max(ri*T[-1][1],ri*rand+3.5*q)*ri;f=o if ri>0 else u;aus.append((x,min(e,f),max(e,f)))
    return aus
