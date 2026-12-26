"""test_groblinien.py: kuenstliche Zeilen mit Luecken, hohlem Kopf und Zeilenende. Aufruf: python test_groblinien.py (oder pytest)"""
import cv2,numpy as np
import groblinien as G
Q=24
YS=[200.+Q*k for k in range(5)]
def seite(luecken=True,welle=0.,ende=1400):
    """gepunktetes System von x=100 bis ende; 255 = Papier"""
    a=np.full((500,1600),255,np.uint8)
    for y in YS:
        for x in range(100,ende):
            if luecken and (x//9)%4==3:continue
            yy=int(round(y+welle*np.sin(x/300)));a[yy-1:yy+2,x]=0
    return a
LI=[(100,1399,YS,float(Q))]
def zeile(a,y,von,bis):return (a[int(y)-2:int(y)+3,von:bis]<128).any(0)
def test_luecken_zu():
    a=seite();b,info=G.ergaenzen(a,LI);assert info==['gezogen']
    assert all(zeile(b,y,150,1350).all() for y in YS)
def test_nur_ergaenzt_und_nicht_ueber_das_ende():
    a=seite();b,_=G.ergaenzen(a,LI)
    assert (b<=a).all()
    assert (b[:,:95]==255).all() and (b[:,1402:]==255).all()
def test_gekruemmt():
    a=seite(welle=4);b,_=G.ergaenzen(a,LI)
    for y in YS:
        x=np.arange(150,1350);yy=np.round(y+4*np.sin(x/300)).astype(int);assert (b[yy,x]<128).all()
def test_hohler_kopf_bleibt_offen():
    """halbe Note auf der mittleren Linie, die Linie fehlt im Kopf: dort bleibt Papier"""
    a=seite();y=int(YS[2]);a[y-9:y+10,585:616]=255
    cv2.ellipse(a,(600,y),(15,10),0,0,360,0,3);innen=a[y-3:y+4,594:607].copy();assert (innen==255).all()
    b,_=G.ergaenzen(a,LI);assert (b[y-3:y+4,594:607]==255).all()
def test_grosse_luecke_aller_linien_bleibt():
    """unterbrochenes System (vor einer Coda): nichts hinueberziehen"""
    a=seite();a[:,700:900]=255
    b,_=G.ergaenzen(a,LI);assert (b[:,720:880]==255).all()
def test_eine_verblasste_linie():
    a=seite(luecken=False);a[int(YS[1])-2:int(YS[1])+3,600:800]=255
    b,_=G.ergaenzen(a,LI);assert zeile(b,YS[1],600,800).all()
def test_unveraendert_ohne_system():
    a=np.full((500,1600),255,np.uint8);assert np.array_equal(G.ergaenzen(a,[])[0],a)
    rng=np.random.default_rng(1);a[rng.random(a.shape)<.02]=0          # Rauschen ist kein System
    b,info=G.ergaenzen(a,LI);assert np.array_equal(a,b) and info!=['gezogen']
    a=seite();assert np.array_equal(G.ergaenzen(a,[(100,300,YS,float(Q))])[0],a)      # zu kurz: Griffbild, Textzeile
def test_durchgehende_linien_bleiben():
    a=seite(luecken=False);b,_=G.ergaenzen(a,LI);assert np.array_equal(a,b)
def test_doppelt_gedruckte_linie():
    """graue Haelfte ueber einer dunklen, zusammen zu dick fuer eine Linie: kein zweiter Strich im Grau"""
    a=np.full((500,1600),255,np.uint8)
    for y in YS:
        y=int(y);a[y-5:y+1,100:1400]=140;a[y+1:y+5,100:1400]=0
        a[y-5:y+1,300:420]=255;a[y-5:y+1,800:950]=255
    b,_=G.ergaenzen(a,LI);assert ((a.astype(int)-b)>60).sum()==0
if __name__=='__main__':
    for n,f in list(globals().items()):
        if n.startswith('test_'):f();print('ok',n)
