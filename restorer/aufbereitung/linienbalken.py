"""Balken, die genau auf einer Notenlinie liegen: beim Entfernen der Linie zerfransen sie. Gemessen wird die Dicke der verschmolzenen Tinte
zwischen zwei Haelsen, deren freie Enden an derselben Linie liegen."""
import numpy as np
def _lauf(s,m):
    """Tintenlauf um Zeile m in der Spalte s -> (oben,unten) oder None"""
    if not s[m]:
        w=[j for j in(m-1,m+1,m-2,m+2) if 0<=j<len(s) and s[j]]
        if not w:return None
        m=w[0]
    o=u=m
    while o>0 and s[o-1]:o-=1
    while u<len(s)-1 and s[u+1]:u+=1
    return o,u
def massstab(O,q,ys,v,x0,x1,r):
    """Dicke der uebrigen Linien darueber und darunter und derselben Linie daneben"""
    H,W=O.shape;ve=[];X=np.arange(int(max(0,x0+.18*q)),int(min(W-1,x1-.18*q))+1)
    for w in ys:
        if w!=v and r<int(w)<H-r-1:
            t=[l[1]-l[0]+1 for x in X[::2] if (l:=_lauf(O[int(w)-r:int(w)+r+1,x]>.5,r))];t=[u for u in t if u<.5*q]
            if len(t)>.3*len(X[::2]):ve.append(np.median(t))
    for A,Z in((x0-2.2*q,x0-.3*q),(x1+.3*q,x1+2.2*q)):
        t=[l[1]-l[0]+1 for x in range(max(0,int(A)),min(W,int(Z)),2) if (l:=_lauf(O[int(v)-r:int(v)+r+1,x]>.5,r))]
        if len(t)>.3*q:ve.append(min(np.median(t),.3*q))
    return ve
def wie_linie(O,q,linien,d,x0,x1,ym,st,dk):
    """Balken, der waagerecht genau auf einer Notenlinie liegt und kaum dicker ist als die Linien daneben: Rest einer dick gescannten Linie"""
    if abs(st)*(x1-x0)>.25*q or dk>.42*q:return False
    r=int(1.1*q)
    for a,z,ys,_ in linien:
        for v in ys:
            if a<(x0+x1)/2<z and abs(ym+st*(x1-x0)/2-v)<.2*q and r<int(v)<O.shape[0]-r-1:
                ve=massstab(O,q,ys,v,x0,x1,r);T=[l[1]-l[0]+1 for x in range(int(max(0,x0+.18*q)),int(min(O.shape[1]-1,x1-.18*q))+1) if (l:=_lauf(O[int(v)-r:int(v)+r+1,x]>.5,r))]
                t=float(np.median(T)) if T else 0.                   # im selben Bild gemessen wie der Massstab: die bearbeitete Seite traegt dicker auf
                return t<max(1.45*d,d+2) or bool(ve) and t<max(1.6*np.median(ve),np.median(ve)+.13*q)
    return False
def finde(O,q,linien,se,koepfe,d,balken=()):
    """se: Haelse mit Kopf -> [(links,rechts,p_oben,p_unten)], p = Gerade (Steigung, Achse) der Kante"""
    aus=[];mx=lambda s:(s[0]+s[2])/2;H,W=O.shape;r=int(1.1*q)
    def fern(s,y):
        """freies Ende: das andere Ende liegt naeher an den Koepfen dieses Halses, und bis zum Kopf ist Platz fuer einen Hals"""
        K=[cy for cx,cy in koepfe if .35*q<abs(cx-mx(s))<1.1*q and s[1]-.9*q<cy<s[3]+.9*q]
        if not K:return True
        hier=min(abs(cy-y) for cy in K);dort=min(abs(cy-(s[1]+s[3]-y)) for cy in K);return hier>1.4*q and hier>dort
    def kopf(x,y):return any(abs(cx-x)<1.3*q and abs(cy-y)<.85*q for cx,cy in koepfe)
    for a,z,ys,_ in linien:
        for v in ys:
            E=[]                                                     # freie Halsenden an dieser Linie
            for s in se:
                for y,ri in((s[1],1),(s[3],-1)):
                    if a<mx(s)<z and abs(y-v)<.75*q and s[3]-s[1]>1.8*q and not kopf(mx(s),y) and fern(s,y):E.append((mx(s),ri))
            E.sort();paare=[]
            if int(v)-r<0 or int(v)+r>=H:continue
            for (x0,r0),(x1,r1) in zip(E,E[1:]):
                if r0!=r1 or not .8*q<x1-x0<9*q:continue
                X=np.arange(int(x0+.18*q),int(x1-.18*q)+1);L=[_lauf(O[int(v)-r:int(v)+r+1,x]>.5,r) for x in X]
                T=np.array([0 if l is None else l[1]-l[0]+1 for l in L],float);gut=(T>=max(1.45*d,d+2))&(T<.95*q)
                if gut.mean()<.85 or np.median(T)<max(1.5*d,.24*q):continue
                # rauhe, dicke Linien sind noch kein Balken: Massstab sind die uebrigen Linien darueber und darunter und dieselbe Linie daneben
                ve=massstab(O,q,ys,v,x0,x1,r)
                if ve and (np.median(T[gut])<1.6*np.median(ve) or np.median(T[gut])<np.median(ve)+.13*q):continue
                paare.append((x0,x1,r0,X[gut],np.array([l[0] for l,g in zip(L,gut) if g])+int(v)-r,np.array([l[1] for l,g in zip(L,gut) if g])+int(v)-r))
            gruppen=[]
            for p in paare:                                          # derselbe Balken laeuft ueber mehrere Haelse
                if gruppen and gruppen[-1][-1][1]==p[0] and gruppen[-1][-1][2]==p[2]:gruppen[-1].append(p)
                else:gruppen.append([p])
            def kanten(G):
                X=np.concatenate([g[3] for g in G]).astype(float);P=[]
                for i in(4,5):
                    Y=np.concatenate([g[i] for g in G]).astype(float);k=np.ones(len(X),bool)
                    for _ in range(4):
                        p=np.polyfit(X[k],Y[k],1);e=np.abs(Y-np.polyval(p,X));k=e<=max(1.2,2.5*np.median(e[k]))
                        if k.sum()<.6*len(X):return None
                    if np.percentile(e,80)>.1*q+1:return None
                    P.append(p)
                if abs(P[0][0]-P[1][0])>.03 or abs(P[0][0])>.25:return None
                x=(X[0]+X[-1])/2;dk=np.polyval(P[1],x)-np.polyval(P[0],x)+1
                return P if .24*q<dk<.85*q else None
            for G in gruppen:
                teile=[(G,kanten(G))]
                if teile[0][1] is None:teile=[([g],kanten([g])) for g in G] if len(G)>1 else []
                for g,P in teile:
                    if P is None:continue
                    l,re=g[0][0],g[-1][1];m=np.linspace(l,re,9)[1:-1]
                    if all(any(b[0]-.3*q<x<b[1]+.3*q and abs((b[2](x)+b[3](x))/2-(np.polyval(P[0],x)+np.polyval(P[1],x))/2)<.3*q for b in balken) for x in m):continue      # schon gezeichnet
                    aus.append((l,re,P[0],P[1]))
    return aus
def verlaengern(O,q,se,balken):
    """Balkenstuecke, die mitten zwischen zwei Haelsen abbrechen (schraeg ueber eine Notenlinie): bis zum naechsten Hals fuehren, wenn dort
    durchgehend Tinte liegt -> [(nummer,links,rechts)]"""
    aus=[];mx=lambda s:(s[0]+s[2])/2;H,W=O.shape
    for i,(l,r,oo,uu) in enumerate(balken):
        if r-l<1.*q:continue
        st=[mx(s) for s in se if s[1]<uu(mx(s))+.45*q and s[3]>oo(mx(s))-.45*q];n=[l,r]
        for j,(X,ri) in enumerate(((l,-1),(r,1))):
            if any(abs(x-X)<.4*q for x in st):continue
            w=[x for x in st if 0<(x-X)*ri<4.5*q]
            if not w:continue
            z=min(w,key=lambda x:abs(x-X));xs=np.arange(int(min(X,z)),int(max(X,z))+1);xs=xs[(xs>0)&(xs<W)]
            y=np.stack([oo(xs)+(uu(xs)-oo(xs))*f for f in(.2,.35,.5,.65,.8)]).round().astype(int)
            if y.min()<0 or y.max()>=H:continue
            c=(O[y,xs]>.45).mean(0)
            # ein Vorzeichen in der Luecke hat Tinte ueber und unter dem Streifen: dann nicht darueberzeichnen
            aussen=[(O[np.clip((f_(xs)+k*.3*q).round().astype(int),0,H-1),xs]>.45).mean() for f_,k in((oo,-1),(uu,1))]
            if max(aussen)>.5 or sum(aussen)>.7:continue
            # Stummel neben einem durchgehenden Balken: nur verlaengern, wenn der Streifen auf ganzer Hoehe gefuellt ist
            m_=(X+z)/2;voll=any(k_!=i and b[0]-.3*q<min(X,z) and b[1]+.3*q>max(X,z) and .5*q<abs(b[2](m_)-oo(m_))<1.4*q for k_,b in enumerate(balken))
            if (c>(.75 if voll and r-l<2*q else .55)).mean()>.9:n[j]=z                               # die Notenlinie allein deckt hoechstens zwei der fuenf Hoehen
        if n!=[l,r]:aus.append((i,n[0],n[1]))
    return aus
