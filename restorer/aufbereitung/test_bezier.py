"""Umrisse als Kurven: gleiche Form, weniger Daten. Direkt aufrufen."""
import numpy as np,cv2,bezier
def bild(s,t):
    """Bezierstuecke wieder in Punkte"""
    P=[s[None]];a=s
    for x in t:
        if len(x)==1:P.append(x)
        else:
            u=np.linspace(0,1,40)[1:,None];P.append((1-u)**3*a+3*u*(1-u)**2*x[0]+3*u*u*(1-u)*x[1]+u**3*x[2])
        a=x[-1]
    return np.vstack(P)
def maske(p):m=np.zeros((420,420),np.uint8);cv2.fillPoly(m,[np.round(p*64).astype(np.int32)],255,cv2.LINE_8,6);return m
w=np.linspace(0,2*np.pi,200,endpoint=False);oval=np.stack([200+90*np.cos(w)+20*np.sin(w),200+60*np.sin(w)],1)
stern=np.stack([200+(80+40*np.cos(5*w))*np.cos(w),200+(80+40*np.cos(5*w))*np.sin(w)],1)
kasten=np.array([[50,50],[350,50],[350,60],[205,60],[205,300],[195,300],[195,60],[50,60],[50,55]],float)
for n,p in dict(oval=oval,stern=stern,kasten=kasten).items():
    s,t=bezier.umriss(p);q=bild(s,t);a=np.vstack([p,p[:1]]).astype(np.float32)[:,None]
    ab=max(abs(cv2.pointPolygonTest(a,(float(x),float(y)),True)) for x,y in q);assert ab<.4,(n,ab)
    assert cv2.erode(cv2.absdiff(maske(p),maske(q)),np.ones((3,3))).sum()==0,n
    assert n=='kasten' or len(t)<len(p)/4,(n,len(t))
s,t=bezier.umriss(kasten);assert all(len(x)==1 for x in t)                # Ecken bleiben scharf
assert bezier.text(kasten[:4])=='500 500 m 3500 500 l 3500 600 l 2050 600 l h'
assert bezier.text(np.array([[1.234,2],[3,4],[5,6]]))=='12.3 20 m 30 40 l 50 60 l h'
print('ok')
