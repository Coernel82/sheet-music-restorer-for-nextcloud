"""Akkordkoepfe mit Rasterloechern: gefunden nur am selben Hals und auf der Stufe, nie ohne Druck. Aufruf: python test_akkordkopf.py"""
import cv2,numpy as np
import akkordkopf as AK
q=24.;d=3;F=(15.6,11.2,-.45);v0=200.;LINIEN=[(20,980,[v0+i*q for i in range(5)],3)]

def kopf(V,x,y,loecher=False):
    cv2.ellipse(V,(int(x*8),int(y*8)),(int(F[0]*8),int(F[1]*8)),np.degrees(F[2]),0,360,1.,-1,cv2.LINE_8,3)
    if loecher:
        for dx,dy in((-6,1),(5,-3),(2,5)):cv2.circle(V,(int(x+dx),int(y+dy)),2,0.,-1)

def seite(hals=True,dritter=True):
    """sechs sichere Koepfe mit Hals, am letzten ein Kopf mit Loechern eine Terz darueber"""
    V=np.zeros((420,1000),np.float32)
    for y in LINIEN[0][2]:cv2.line(V,(20,int(y)),(980,int(y)),1.,d)
    voll=[(100.+i*130,v0+3*q) for i in range(6)]
    for x,y in voll:kopf(V,x,y);cv2.line(V,(int(x+F[0]-2),int(y)),(int(x+F[0]-2),int(y-4*q)),1.,3)
    x,y=voll[-1][0],v0+2*q
    if dritter:kopf(V,x,y,True)
    if not hals:cv2.rectangle(V,(int(x+F[0]-4),0),(int(x+F[0]+1),int(y-.7*q)),0,-1);V[int(y-.7*q):int(y+.7*q),int(x+F[0]-4):int(x+F[0]+2)]=0
    return V,voll,(x,y)

def test_findet_loechrigen_kopf():
    V,voll,(x,y)=seite();n=AK.finde(V,q,d,F,LINIEN,voll)
    assert len(n)==1 and abs(n[0][0]-x)<3 and abs(n[0][1]-y)<2,n

def test_ohne_druck_kein_kopf():
    V,voll,_=seite(dritter=False);assert AK.finde(V,q,d,F,LINIEN,voll)==[]

def test_ohne_hals_kein_kopf():
    V,voll,_=seite(hals=False);assert AK.finde(V,q,d,F,LINIEN,voll)==[]

def test_balken_ist_kein_kopf():
    V,voll,(x,y)=seite(dritter=False);cv2.rectangle(V,(int(x-60),int(y-.3*q)),(int(x+F[0]),int(y+.3*q)),1.,-1)
    assert AK.finde(V,q,d,F,LINIEN,voll)==[]

def test_besetzte_stelle_bleibt():
    V,voll,k=seite();assert AK.finde(V,q,d,F,LINIEN,voll,andere=[k])==[]

if __name__=='__main__':
    for n,f in list(globals().items()):
        if n.startswith('test_'):f();print('ok',n)
