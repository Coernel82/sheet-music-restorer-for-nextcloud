"""Ist der Druck schon sauber? Gemessen an den Notenlinien der unveraenderten Seite: gleichmaessig dick, gerade, lueckenlos, und dazwischen reines Papier.
Solche Seiten (digital gesetzt, nur als Bild gespeichert) gewinnen durch Nachzeichnen nichts und bleiben, wie sie sind."""
import cv2,numpy as np
def masse(g,linien,q):
    """g: graue Seite (0 schwarz). -> dict(rau, welle, luecke, papier)"""
    T=1-g.astype(np.float32)/255;H,W=g.shape;rau=[];welle=[];lue=[];pap=[];r=max(3,int(.32*q))
    for x0,x1,ys,_ in linien:
        x0,x1=max(0,int(x0+q)),min(W,int(x1-.5*q))
        if x1-x0<20*q:continue
        for v in ys:
            v=int(round(v))
            if v-r<0 or v+r+1>H:continue
            B=T[v-r:v+r+1,x0:x1];d=B.sum(0);frei=(B[0]<.25)&(B[-1]<.25)                                   # Spalten, in denen nur die Linie steht
            if frei.sum()<8*q:continue
            y=(B*np.arange(-r,r+1)[:,None]).sum(0)/np.maximum(d,.3);da=frei&(d>.6)
            lue.append(1-float(da.sum()/frei.sum()))
            if da.sum()<5*q:lue[-1]=1.;continue
            m=float(np.median(d[da]));rau.append(float(np.percentile(np.abs(d[da]-m),90))/m);x=np.flatnonzero(da);p=np.polyfit(x,y[da],1);welle.append(float(np.percentile(np.abs(y[da]-np.polyval(p,x)),95))/q)
        for a,b in zip(ys,ys[1:]):                                   # Papier zwischen den Linien: Korn und Flecken
            m=int((a+b)/2);B=T[m-1:m+2,x0:x1];w=B[B<.6];pap.append(float(np.percentile(w,85)) if len(w) else 1.)
    f=lambda a:round(float(np.median(a)),3) if a else 9.
    return dict(rau=f(rau),welle=f(welle),luecke=round(float(np.mean(lue)),3) if lue else 9.,papier=f(pap))
def ist(m):return m['rau']<.05 and m['welle']<.015 and m['luecke']<.02 and m['papier']<.03         # echte Scans: rau ab .11, welle ab .012
if __name__=='__main__':
    import sys,os
    for p in sys.argv[1:]:
        z=np.load(p,allow_pickle=True);li=[tuple(v) for v in z['l']];q=float(np.median([v[3] for v in li]));print(os.path.basename(p)[:-4].ljust(9),masse(z['orig'],li,q),flush=True)
