"""Enge Oeffnungen in Ziffern und Buchstaben offen halten: Beim Glaetten laeuft die 3 sonst zur 8 zu, das c zum o.
Eine Innenflaeche, die im Druck durch einen hellen Spalt nach aussen offen ist, bleibt offen. Spalt heisst: quer dazu ist
der Druck auf beiden Seiten deutlich dunkler. Eine blasse Haarlinie ist das nicht, sie ist quer zum Weg ueberall gleich hell."""
import cv2,numpy as np
HELL=.52;WEG=[]
def spalt(O,q):
    """Karte der hellen Rinnen, 0/1"""
    v=cv2.GaussianBlur(O.astype(np.float32),(0,0),.6);H,W=v.shape;m=cv2.dilate(v,np.ones((2*int(.25*q)+1,)*2,np.uint8));aus=np.zeros((H,W),bool)
    for k in{max(2,int(round(.07*q))),max(2,int(round(.11*q)))}:
        P=cv2.copyMakeBorder(v,k,k,k,k,cv2.BORDER_REPLICATE);t=lambda dy,dx:P[k+dy:k+dy+H,k+dx:k+dx+W];e=max(1,int(round(.7*k)))
        for dy,dx in((0,k),(k,0),(e,e),(e,-e)):aus|=np.minimum(t(dy,dx),t(-dy,-dx))-v>.22*np.maximum(m,.2)
    return aus&(m>.25)
def oeffnen(x,m2,O,q):
    """x Tinte, m2 Umrissmaske (doppelte Aufloesung) -> (x, Zahl der offen gehaltenen Stellen)"""
    m=cv2.resize(m2,(x.shape[1],x.shape[0]),interpolation=cv2.INTER_AREA)>0;n,l,st,_=cv2.connectedComponentsWithStats((~m).astype(np.uint8),connectivity=4);R=None;zahl=0;H,W=x.shape;g=int(.4*q)
    gr=(st[:,4]>.008*q*q)&(st[:,4]<1.2*q*q)&(st[:,2]<1.6*q)&(st[:,3]<1.6*q);gr[0]=False
    for j in np.flatnonzero(gr):
        if R is None:R=spalt(O,q)
        a,b,w,h=st[j,:4];s=(slice(max(0,b-g),b+h+g),slice(max(0,a-g),a+w+g));L=l[s];innen=L==j;aussen=(L>0)&~innen&~gr[L]
        if not aussen.any():continue
        r=(R[s]&m[s]).astype(np.uint8);k,lr=cv2.connectedComponents(r);dn=lambda y:cv2.dilate(y.astype(np.uint8),np.ones((5,5),np.uint8))>0
        beide=np.intersect1d(np.unique(lr[dn(innen)]),np.unique(lr[dn(aussen)]));beide=beide[beide>0]
        if not len(beide):continue
        # hellster Weg nach aussen: wie dunkel ist seine dunkelste Stelle, gemessen an der Tinte ringsum?
        o=O[s];dk=float(np.quantile(o[(o>.3)],.8)) if (o>.3).any() else 1.;weg_=1.
        for t in np.arange(.1,.75,.05):
            _,lt=cv2.connectedComponents((o<t*dk).astype(np.uint8),connectivity=4)
            if np.intersect1d(np.unique(lt[innen&(lt>0)]),np.unique(lt[aussen&(lt>0)])).size:weg_=t;break
        WEG.append((a+w/2,b+h/2,weg_))
        if weg_>HELL:continue
        c=min(beide,key=lambda i:(lr==i).sum());d=cv2.dilate((lr==c).astype(np.uint8),np.ones((3,3),np.uint8))>0;x[s][d]=0;zahl+=1
    return x,zahl
