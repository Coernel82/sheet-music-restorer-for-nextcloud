"""python -m unittest test_anfangsstrich  (im Ordner des Moduls)"""
import unittest,cv2,numpy as np,anfangsstrich as A
Q=20;D=2;YS=[100,120,140,160,180];XS=200
LINIEN=[(XS-1.5,400,YS,Q)];STRICH=[(XS,99,XS,181,3,True)]
def kasten(x0,y0,x1,y1):return [np.array([[x0,y0],[x1,y0],[x1,y1],[x0,y1]],float)]
FORMEN=[kasten(XS-1.5,99,XS+1.5,181)]+[kasten(XS-1.5,y-1,400,y+1) for y in YS]
def seite(oben=206,unten=194):
    """schraeg gedruckter Strich; uebrig bleibt, was neben dem gezeichneten liegt"""
    O=np.zeros((300,500),np.float32);cv2.line(O,(oben,99),(unten,181),1,3)
    for y in YS:cv2.line(O,(min(oben,XS),y),(400,y),1,D)
    x=np.zeros_like(O);cv2.line(x,(oben,99),(unten,181),1,3);x[:,XS-2:XS+3]=0
    for y in YS:x[y-1:y+2,XS:]=0
    return x,O
def lauf(x,O,formen=FORMEN):return A.entfernen(x,O,Q,LINIEN,STRICH,formen,D)
class Anfangsstrich(unittest.TestCase):
    def test_schraeger_rest_faellt_weg(self):
        x,O=seite();y,n=lauf(x,O);self.assertEqual(n,1);self.assertLess(y.sum(),.1*x.sum())
    def test_eingabe_bleibt(self):
        x,O=seite();v=x.copy();lauf(x,O);np.testing.assert_array_equal(x,v)
    def test_klammer_bleibt(self):
        x,O=seite();yy=np.arange(99,182);xx=(XS-16-7*np.sin((yy-99)/82*2*np.pi)).round().astype(int)
        k=np.zeros_like(x)
        for a,b in zip(xx,yy):k[b,a-2:a+3]=1
        x=np.maximum(x,k);O=np.maximum(O,k);y,_=lauf(x,O);np.testing.assert_array_equal(y[k>0],x[k>0])
    def test_eckige_klammer_daneben_nichts_tun(self):
        x,O=seite(XS,XS);k=np.zeros_like(x);k[95:186,XS-14:XS-7]=1;x=np.maximum(x,k);O=np.maximum(O,k)
        y,n=lauf(x,O);self.assertEqual(n,0);np.testing.assert_array_equal(y,x)
    def test_ohne_gezeichneten_strich_bleibt_der_druck(self):
        x,O=seite();y,n=lauf(x,O,FORMEN[1:]);self.assertEqual(n,0);np.testing.assert_array_equal(y,x)
    def test_eigener_strich_parallel_bleibt(self):
        x,O=seite(188,188);y,n=lauf(x,O);self.assertEqual(n,0)
if __name__=='__main__':unittest.main()
