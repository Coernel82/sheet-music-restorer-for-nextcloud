"""python -m unittest test_arpeggio  (im Ordner des Moduls)"""
import unittest,cv2,numpy as np,arpeggio as A,griff,hilfslinien as H,randrest,putzen
Q=26;YS=[200+Q*i for i in range(5)];LIN=[(20,780,YS,Q)]
def blatt():
    b=np.zeros((600,800),np.float32)
    for y in YS:cv2.line(b,(20,y),(780,y),1,4)
    return b
def welle(b,x,y0,y1,T=Q,hub=.14*Q):
    y=np.arange(y0,y1);p=np.stack([x+hub*np.sin(2*np.pi*y/T),y],1);cv2.polylines(b,[np.round(p*16).astype(np.int32)],False,1.,5,cv2.LINE_8,4);return b
class Arpeggio(unittest.TestCase):
    def test_welle(self):self.assertEqual(len(A.finde(welle(blatt(),300,190,360),Q,LIN)),1)
    def test_welle_im_freien(self):self.assertEqual(len(A.finde(welle(blatt(),300,400,560),Q,LIN)),1)
    def test_hals(self):
        b=blatt();cv2.line(b,(300,190),(300,360),1,4);self.assertEqual(A.finde(b,Q,LIN),[])
    def test_hals_mit_koepfen(self):
        b=blatt();cv2.line(b,(300,190),(300,360),1,4)
        for y in(213,239,265):cv2.ellipse(b,(289,y),(17,12),-20,0,360,1,-1)
        self.assertEqual(A.finde(b,Q,LIN),[])
    def test_aufloesungszeichen(self):
        b=blatt();cv2.line(b,(300,190),(300,275),1,4);cv2.line(b,(316,215),(316,305),1,4);cv2.line(b,(300,225),(316,218),1,12);cv2.line(b,(300,272),(316,265),1,12);self.assertEqual(A.finde(b,Q,LIN),[])
    def test_hilfslinie_nicht_im_nachbarsystem(self):
        b=blatt();L=LIN+[(20,780,[y+230 for y in YS],Q)];cv2.line(b,(280,404),(326,404),1,5)          # Strich zwischen den Systemen, Kopf im oberen System
        self.assertEqual(H.finde(b,Q,L,[(303,291,17)])[0],[])
class Sattel(unittest.TestCase):
    def test_sattel_und_bogen(self):
        S=np.linspace(20,120,6);g=np.zeros((80,140),np.float32);g[20:28,18:123]=1;self.assertTrue(griff._gleich_dick(g,S,20,8))
        g[:]=0;g[26:29,18:123]=1;x=np.linspace(20,120,60);cv2.polylines(g,[np.stack([x,27-7*np.sin(np.pi*(x-20)/100)],1).round().astype(np.int32)],False,1.,4);self.assertFalse(griff._gleich_dick(g,S,18,10))
class Griffzeile(unittest.TestCase):
    def bild(self,gitter):
        g=np.zeros((600,2400),np.float32);ys=[250+i*Q for i in range(5)]
        for x in(1000,1140):
            for y in ys:g[int(y)-1:int(y)+2,x:x+100]=1
            if gitter:
                for k in range(6):g[250:250+int(4*Q)+1,x+20*k-1 if k else x:x+20*k+2]=1
        return g,ys
    def test_zwei_griffbilder(self):
        g,ys=self.bild(True);E=[(50,2300,[y-200 for y in ys],Q),(1000,1240,ys,Q),(50,2300,[y+200 for y in ys],Q)]
        self.assertEqual(putzen.griffzeilen(E,g),1);self.assertEqual(len(E),2)
    def test_kurze_echte_zeile(self):
        g,ys=self.bild(False);E=[(50,2300,[y-200 for y in ys],Q),(1000,1240,ys,Q),(50,2300,[y+200 for y in ys],Q)]
        self.assertEqual(putzen.griffzeilen(E,g),0);self.assertEqual(len(E),3)
class Wortanfang(unittest.TestCase):
    S=np.array([[5,50,4,28,100],[14,58,14,28,150],[30,58,9,20,100],[42,50,4,28,90],[50,58,13,20,120],[5,300,4,28,100]])
    def test_l_vor_buchstaben(self):self.assertTrue(randrest._wort(0,self.S,Q))
    def test_einzelner_strich(self):self.assertFalse(randrest._wort(5,self.S,Q))
if __name__=='__main__':unittest.main()
