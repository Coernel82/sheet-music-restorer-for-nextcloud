"""python test_textzeile.py: Fliesstext ist kein Notensystem, zerrissene, blasse und volle Notenlinien bleiben eins"""
import cv2,numpy as np
import textzeile as T
def text(q=72,h=1.1):
    a=np.zeros((700,3400),np.uint8);ys=[150+k*q for k in range(5)]
    for k,y in enumerate(ys):cv2.putText(a,'Der Begriff kommt vom afroamerikanischen Adjektiv und beschreibt Musik die seit den Jahren'[k:],(100,int(y+.22*q)),cv2.FONT_HERSHEY_SIMPLEX,2*h*q/72,255,max(1,int(.09*q)),cv2.LINE_AA)
    return a/255.,ys
def linien(q=24,luecke=0,noten=True,blass=1.):
    a=np.zeros((400,1700),np.float32);r=np.random.default_rng(1);ys=[120+k*q for k in range(5)]
    for y in ys:
        a[y-1:y+2,100:1600]=blass
        if luecke:
            for x in range(100,1600,5*q):
                if r.random()<luecke:a[y-1:y+2,x:x+4*q]=0
    if noten:
        for x in range(160,1560,int(2.2*q)):cv2.ellipse(a,(x,int(ys[int(r.integers(0,5))])),(int(.6*q),int(.45*q)),-20,0,360,1.,-1);a[ys[0]:ys[-1],x+int(.6*q):x+int(.6*q)+3]=1
    return a,ys
def test_text():
    for q in(24,45,72):
        a,ys=text(q);assert T.ist(a,100,2900*q/72+100,ys,q),T.masse(a,100,2900*q/72+100,ys,q)
def test_noten():
    for q in(16,24,58):
        for l in(0,.4,.7):
            for b in(1.,.35):
                a,ys=linien(q,l,blass=b);assert not T.ist(a,100,1600,ys,q),(q,l,b,T.masse(a,100,1600,ys,q))
if __name__=='__main__':
    test_text();test_noten();print('ok')
