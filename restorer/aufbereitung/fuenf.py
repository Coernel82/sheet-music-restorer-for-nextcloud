"""Sitzen die fuenf Linien am richtigen Platz? Eine Notenlinie ist auf ganzer Laenge gedruckt, Hilfslinien nur unter den Noten.
Stehen viele Hilfslinien dicht unter oder ueber dem System, kann das Raster um eine Linie verrutschen: dann waeren alle Noten um eine Terz falsch."""
import numpy as np
def deckung(G,x0,x1,y,q):
    """Anteil der Spalten, in denen bei Hoehe y Tinte liegt; dicke Sachen (Balken, Koepfe) zaehlen nicht als Linie"""
    H=len(G);a,b=int(round(y-.2*q)),int(round(y+.2*q))+1;o,u=int(round(y-.42*q)),int(round(y+.42*q))
    if o<1 or u>H-2:return 0.
    x0,x1=int(x0),int(x1);da=G[a:b,x0:x1].max(0)>.15;dick=(G[o,x0:x1]>.15)|(G[u,x0:x1]>.15)
    return float(da[~dick].mean()) if (~dick).sum()>.2*len(da) else 0.
def pruefe(G,x0,x1,ys,q):
    """-> Verschiebung in Linien (-1 = eine nach oben, 0 = richtig) und die Deckungen von oben nach unten"""
    ys=[float(v) for v in ys];s=(ys[-1]-ys[0])/4
    d=[deckung(G,x0,x1,v,q) for v in [ys[0]-s,*ys,ys[-1]+s]];m=float(np.median(d[1:6]))
    if m<.5:return 0,d                                                # Linien selbst kaum zu sehen: kein Urteil
    if d[0]>.8*m and d[0]>d[5]+.2:return -1,d
    if d[6]>.8*m and d[6]>d[1]+.2:return 1,d
    return 0,d
def richten(G,erg):
    aus=[];n=0
    for x0,x1,ys,q in erg:
        ys=np.array(ys,float)
        for _ in range(2):
            v,_d=pruefe(G,x0,x1,ys,q)
            if not v:break
            s=(ys[-1]-ys[0])/4;w=ys[0]-s if v<0 else ys[-1]+s;r=np.arange(int(round(w-.25*q)),int(round(w+.25*q))+1)
            p=G[r,int(x0):int(x1)].mean(1);w=float((r*(p-p.min())).sum()/max(1e-6,(p-p.min()).sum()))      # die dazugekommene Linie genau auf die Tinte legen
            ys=np.array([w,*ys[:-1]] if v<0 else [*ys[1:],w]);n+=1
        aus.append((x0,x1,ys,q))
    return aus,n
if __name__=='__main__':
    import glob,putzen,pathlib
    n=0
    for f in sorted(glob.glob('roh/*.npz')+glob.glob('../frisch*/arbeit*/roh/*.npz')+glob.glob('../fototest/arbeit/roh/*.npz')+glob.glob('../aufarbeit/roh/*.npz')):
        try:z=np.load(f,allow_pickle=True);G=putzen.hintergrund(z['orig'])
        except Exception as e:print(f,type(e).__name__);continue
        n+=1
        for k,g in enumerate(z['l']):
            v,d=pruefe(G,g[0],g[1],g[2],float(g[3]))
            if v or max(d[0],d[6])>.6:print(f[-34:],k,v,[round(x,2) for x in d],flush=True)
    print(n,'Seiten')
