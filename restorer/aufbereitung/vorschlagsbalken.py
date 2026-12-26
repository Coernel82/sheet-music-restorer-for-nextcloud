"""Kurzer Balken zweier kleiner Vorschlagsnoten: sieht nach dem Oeffnen aus wie ein Notenkopf"""
import cv2,numpy as np
def balkchen(m,x,y,A,C,T,q):
    """m: Tinte 0/1. Hat der vermeintliche Kopf links UND rechts am Rand einen duennen Strich in dieselbe Richtung und keinen in die andere? Sitzt dort aussen noch ein
    kleiner Kopf, ist es der kurze Balken zweier kleiner Vorschlagsnoten"""
    H,W=m.shape;r=int(.3*q);duenn=.34*q
    def strich(s,v):
        """Anteil duenner Tinte jenseits des Kopfs, auf Seite s in Richtung v"""
        best=0.
        for dx in np.arange(.55,1.25,.07):
            X=int(round(x+s*dx*A));Y=np.arange(int(y+v*(1.0*C+.12*q)),int(y+v*(C+.95*q)),v)
            if X-r-1<0 or X+r+1>=W or Y.min()<0 or Y.max()>=H:return 0.
            z=[]
            for i in Y:
                if not m[i,X]:z.append(0);continue
                zeile=m[i,X-r:X+r+1];a=b=r
                while a>0 and zeile[a-1]:a-=1
                while b<2*r and zeile[b+1]:b+=1
                z.append(b-a+1<=duenn or 2)                          # 2: quer laufende Tinte (Notenlinie), zaehlt nicht mit
            g=[u for u in z if u!=2]
            if len(g)>=.35*q:best=max(best,float(np.mean([u==1 or u is True for u in g])))
        return best
    def kopf(v):
        """kleiner Kopf aussen am Strich: links am linken bei Haelsen nach unten gezeichneten Balken, sonst rechts am rechten"""
        for dx in np.arange(.55,1.25,.07):
            X=x-v*dx*A
            for y_ in np.arange(y+v*(C+.35*q),y+v*(C+2.6*q),v*.08*q):
                a,b=sorted((X-v*.62*q,X-v*.17*q));a,b,o,u=int(a),int(b)+1,int(y_-.17*q),int(y_+.17*q)+1
                if a>=0 and o>=0 and b<W and u<H and m[o:u,a:b].mean()>=.9:return True
        return False
    for v in(1,-1):
        if min(strich(-1,v),strich(1,v))>.85 and max(strich(-1,-v),strich(1,-v))<.5 and kopf(v):return True
    return False
