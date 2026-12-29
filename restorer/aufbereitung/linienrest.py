"""Flache Reste welliger Notenlinien: Tinte, die nur wenige Pixel ueber oder unter einer gezeichneten Linie klebt, ohne dass dort ein Zeichen weiter herausragt.
Steht daneben auf einer der beiden Seiten der Linie ein Zeichen (Bogen, Pause, Faehnchen), bleibt der Rest."""
import numpy as np
FLACH=.2;ABSTAND=.5;DRUEBEN=1.3                                                    # in Notenlinienabstaenden
def druckdicke(V,linien,q):
    """mittlere gedruckte Staerke der Notenlinien; V: Tinte der Vorlage 0..1"""
    h=[];r=int(.45*q)
    for x0,x1,ys,_ in linien:
        xs=np.arange(int(x0+8*q),int(min(x1,V.shape[1]-1)),max(2,int(.3*q)))
        for v in ys:
            y=int(round(v))
            if y<r or y+r>=V.shape[0] or not len(xs):continue
            s=(V[y-r:y+r+1][:,xs]>.5).sum(0);h.extend(s[(s>0)&(s<.4*q)].tolist())
    return float(np.median(h)) if len(h)>50 else 0.
def nur_linie(x,linien,d,D,q):
    """Spalten, in denen neben der Linie nicht mehr Tinte steht als die gedruckte Linie selbst dick war: das ist die Linie, auch in engen Luecken
    zwischen Zeichen (Taktangabe, Wiederholungspunkte), wo die Linienentfernung sie fuer einen Teil der Zeichen haelt"""
    if D<d+1:return x,0
    H,W=x.shape;aus=x.copy();h=int(np.ceil((D-d)/2))+1;zahl=0
    for x0,x1,ys,_ in linien:
        a,e=max(0,int(x0)),min(W,int(np.ceil(x1))+1)
        for v in ys:
            o=int(np.floor(v-d/2));u=int(np.ceil(v+d/2))
            if o-h-1<0 or u+h+1>=H:continue
            frei=(x[o-h-1,a:e]<.3)&(x[u+h+1,a:e]<.3);f=frei&(x[o-h:u+h+1,a:e]>.12).any(0);zahl+=int(f.sum())
            t=aus[o-h:u+h+1,a:e];t[:,f]=0
    return aus,zahl
def entfernen(x,linien,d,q):
    """x: uebrige Tinte 0..1 -> (x, Zahl der entfernten Stuecke)"""
    H,W=x.shape;zahl=0;aus=x.copy();h=max(2,int(round(FLACH*q)));frei=int(ABSTAND*q);weit=int(DRUEBEN*q);nah=max(1,int(round(.1*q)))
    for x0,x1,ys,_ in linien:
        a,e=max(0,int(x0)),min(W,int(np.ceil(x1))+1)
        if e-a<=2*nah:continue                                       # Linienstummel, schmaler als das Suchfenster
        for v in ys:
            drueben={}
            for s in(-1,1):
                k=int(round(v+s*(d/2+.5)));z=[min(H-1,max(0,k+s*j)) for j in range(h,2*h)];drueben[s]=(x[z,a:e]>.3).any(0)
            for s in(-1,1):
                k=int(round(v+s*(d/2+.5)));innen=[k+s*j for j in range(h)];aussen=[k+s*j for j in range(h,2*h)]
                if min(aussen+innen)<0 or max(aussen+innen)>=H:continue
                I=x[innen,a:e]>.12;f=(x[innen,a:e]>.3).any(0);g=(x[aussen,a:e]>.3).any(0);g=np.convolve(g,np.ones(2*nah+1),'same')>0
                flach=f&~g;c=np.flatnonzero(np.diff(np.r_[0,flach.astype(int),0]));kl=I[0]|I[1]
                for i,j in zip(c[::2],c[1::2]):
                    if not kl[i:j].any():continue                     # beruehrt die Linie nicht: Strich fuer sich
                    r=slice(max(0,i-frei),j+frei)
                    if g[r].any() or drueben[-s][max(0,i-weit):j+weit].any():continue    # ein Bogen, Pausenstrich oder Faehnchen quert oder streift hier die Linie
                    aus[min(innen):max(innen)+1,a+i:a+j]=0;zahl+=1
    return aus,zahl
