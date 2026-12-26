"""Hilfslinien: kurze waagerechte Striche in festem Abstand ueber und unter dem System, je Notenkopf. Wurden frueher als Boegen gelesen und ueber
mehrere Noten hinweg verbunden. Lage und Laenge kommen aus dem Druck, die Staerke ist der Median der Seite."""
import numpy as np
def _spalte(g,x,y,r):
    """zusammenhaengende Tinte der Spalte x nahe y -> (oben, unten) oder None"""
    a=max(0,y-r);sp=g[a:y+r+1,x]>.4;i=np.flatnonzero(sp)
    if not len(i):return None
    n=i[np.abs(i+a-y).argmin()];o=u=n
    while o>0 and sp[o-1]:o-=1
    while u<len(sp)-1 and sp[u+1]:u+=1
    return o+a,u+a
def _messen(g,cx,ym,q,rand,durch):
    """rand: halbe Breite des Kopfs; durch: die Linie laeuft durch den Kopf, nur die Enden sind frei -> (links, rechts, mitte, staerke) oder None"""
    H,W=g.shape;best=None
    aussen=[int(cx+s*(rand+d*q)) for s in(-1,1) for d in(.08,.14,.2,.26,.32)] if durch else [int(cx+d*q) for d in(-.6,-.45,-.3,-.15,.15,.3,.45,.6)]
    if min(aussen)<1 or max(aussen)>=W-1 or not q<ym<H-q:return None
    M=[(x,z) for x in aussen if (z:=_spalte(g,x,int(round(ym)),int(.22*q))) and z[1]-z[0]+1<=.36*q]
    if len(M)<(4 if durch else 5) or durch and (sum(x<cx for x,_ in M)<2 or sum(x>cx for x,_ in M)<2):return None
    y=float(np.median([(a+b)/2 for _,(a,b) in M]));t=float(np.median([b-a+1 for _,(a,b) in M]))
    if abs(y-ym)>.2*q or np.ptp([(a+b)/2 for _,(a,b) in M])>.2*q:return None
    r=max(1,int(.08*q));z=int(round(y));zeile=g[max(0,z-r):z+r+1].max(0)>.4;l=int(cx);
    e=[]
    for s in(-1,1):
        x=int(cx+s*(rand if durch else .3*q));leer=0;ende=x
        while 1<x<W-1 and abs(x-cx)<2.4*q and leer<=max(1,.05*q):
            if zeile[x]:ende=x;leer=0
            else:leer+=1
            x+=s
        e.append(ende)
    if not .75*q<cx-e[0]<1.45*q or not .75*q<e[1]-cx<1.45*q:return None      # laenger: Bogen, Balken oder Linie der Nachbarnote
    return e[0],e[1],y,t
def _im_loch(g,cx,ym,q,rand):
    """Hilfslinie durch eine Ganze, die kaum ueber den Kopf hinausragt: im weissen Loch ist sie als duenner Strich zu sehen"""
    H,W=g.shape;y=int(round(ym));r=int(.22*q);M=[]
    if not q<ym<H-q or not q<cx<W-q:return None
    for d in(-.1,-.05,0,.05,.1):
        x=int(cx+d*q);z=_spalte(g,x,y,r)
        if not z or not .04*q<=z[1]-z[0]+1<=.26*q:return None
        a,b=z;f=max(2,int(.07*q))
        if g[a-f:a,x].min()>.3 or g[b+1:b+1+f,x].min()>.3:return None      # darueber und darunter muss Papier sein
        M.append(((a+b)/2,b-a+1))
    M=np.array(M)
    if np.ptp(M[:,0])>.12*q:return None
    return int(cx-rand-.2*q),int(cx+rand+.2*q),float(np.median(M[:,0])),float(np.median(M[:,1]))
def _einseitig(g,cx,ym,q,rand,koepfe):
    """nur auf einer Seite des Kopfs sichtbar oder blass: dort duenner, waagerechter Strich -> mitte, staerke"""
    H,W=g.shape;best=None
    if not q<ym<H-q or not 2*q<cx<W-2*q:return None
    r=int(.22*q);a=int(round(ym))-r
    for s in(-1,1):                                                  # dicke Tinte daneben, die kein bekannter Kopf ist: ein uebersehener Kopf, dessen Lage die Linie bestimmt
        x0,x1=sorted((int(cx+s*(rand+.25*q)),int(cx+s*(rand+1.05*q))));m=int(round(ym));F=g[:,max(0,x0):max(1,x1)]>.4
        ob=F[m-int(.55*q):m-int(.13*q)].any(0);un=F[m+int(.13*q)+1:m+int(.55*q)+1].any(0)      # gefuellt oder hohl: Tinte ueber und unter der Linie
        if (ob&un).mean()>.4 and not any(.6*q<(k[0]-cx)*s<2.6*q and abs(k[1]-ym)<.9*q for k in koepfe):return None
    for s in(-1,1):
        for sw in(.4,.2):
            M=[]
            for d in(.06,.1,.14,.18,.22):
                sp=g[a:a+2*r+1,int(cx+s*(rand+d*q))]>sw;i=np.flatnonzero(sp)
                if len(i) and i[-1]-i[0]+1<=.28*q and i[0]>0 and i[-1]<2*r:M.append((a+(i[0]+i[-1])/2,i[-1]-i[0]+1))
            if len(M)>=4 and np.ptp([y for y,_ in M])<.12*q:
                y=float(np.median([y for y,_ in M]));w=(abs(y-ym),y,float(np.median([t for _,t in M])))
                if w[0]<.18*q and (best is None or w<best):best=w
                break
    return best and best[1:]
def finde(g,q,linien,koepfe,schmal=9e9):
    """g: Tinte 0..1 -> [(links, rechts, mitte)], Staerke"""
    A=[];offen=[]
    for cx,cy,rand in koepfe:                                        # rand: halbe Breite dieses Kopfs; sitzt eine Ganze im Zwischenraum, ist ihr eigener Rand keine Hilfslinie
        for x0,x1,v,_ in linien:
            if not x0-q<cx<x1+q:continue
            for s,kante in((-1,v[0]),(1,v[-1])):
                w=(cy-kante)*s/q
                if not .7<w<6.4:continue
                if any(o is not v and a-q<cx<b+q and any((r_-cy)*(r_-kante)<0 for r_ in(o[0],o[-1])) for a,b,o,_ in linien):continue      # im Nachbarsystem oder dahinter
                y=kante
                for n in range(1,int(w+.3)+1):
                    ym=y+s*q;m=_messen(g,cx,ym,q,min(rand,schmal) if abs(ym-cy)<.22*q else rand,abs(ym-cy)<.62*q)
                    if m and rand>schmal and abs(ym-cy)<.22*q and min(cx-m[0],m[1]-cx)<rand+.07*q:m=None   # ragt nicht ueber die Ganze hinaus: nur deren Rand
                    if not m and rand>schmal and abs(ym-cy)<.22*q:
                        m=_messen(g,cx,ym,q,rand,True)          # breite Ganze: erst neben ihrem eigenen Rand messen
                        if m and min(cx-m[0],m[1]-cx)<rand+.07*q:m=None
                    if not m and rand>schmal and abs(ym-cy)<.22*q:m=_im_loch(g,cx,ym,q,rand)
                    if not m and rand<=schmal and n<=w+.15:offen.append((cx,cy,s,ym,rand))
                    y=m[2] if m else ym
                    if m:A.append(m)
    if len(A)>2:                                                     # jeder Kopf ausserhalb des Systems braucht seine Hilfslinien: Laenge wie bei den anderen der Seite
        lang=float(np.median([m[1]-m[0] for m in A]))/2;dick=float(np.median([m[3] for m in A]))
        for g_ in {o[:3] for o in offen}:                            # alle oder keine: fehlt eine dazwischen, gehoert der Kopf zum Nachbarsystem
            neu=[]
            for cx,_,_,ym,rand in [o for o in offen if o[:3]==g_]:
                if any(abs(m[2]-ym)<.25*q and m[0]<cx<m[1] for m in A):continue
                m=_einseitig(g,cx,ym,q,rand,koepfe);neu.append(m and (int(cx-lang),int(cx+lang),m[0],dick))
            if all(neu):A+=neu
    B=[]
    for m in sorted(A):                                              # Akkorde teilen sich ihre Hilfslinien
        for i,o in enumerate(B):
            if abs(o[2]-m[2])<.25*q and min(o[1],m[1])>max(o[0],m[0]):B[i]=(min(o[0],m[0]),max(o[1],m[1]),(o[2]+m[2])/2,(o[3]+m[3])/2);break
        else:B.append(m)
    return [b[:3] for b in B],float(np.median([b[3] for b in B])) if B else 0.
def formen(L,t):return [np.float32([[a-.5,y-t/2],[b+.5,y-t/2],[b+.5,y+t/2],[a-.5,y+t/2]]) for a,b,y in L]
def weg(b,L,t,q,sperre):
    for a,z,y in L:
        s=(slice(max(0,int(y-t/2-.1*q)),int(y+t/2+.1*q)+2),slice(max(0,int(a-.1*q)),int(z+.1*q)+2));f=b[s];f[~sperre[s]]=0
