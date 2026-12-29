"""Einzelne blasse Eintragung kommt zurueck, Schmutz nicht. Aufruf: python -m unittest test_blei"""
import unittest,cv2,numpy as np,blei
Q=24
def seite():
    o=np.full((1200,1600),255,np.uint8)
    for t in(300,800):
        for i in range(5):cv2.line(o,(100,t+i*Q),(1500,t+i*Q),0,3)
        for x in range(200,1400,150):cv2.ellipse(o,(x,t+2*Q+12),(15,11),-20,0,360,0,-1);cv2.line(o,(x+14,t+2*Q+8),(x+14,t-Q//2),0,3)
    return o
def mit_p():
    n=seite();o=n.copy()
    cv2.line(o,(700,620),(700,700),205,4);cv2.ellipse(o,(718,640),(20,20),0,150,400,205,4)      # P
    cv2.line(o,(770,615),(768,670),205,4);cv2.circle(o,(768,690),4,205,-1)                       # !
    n[640:700,694:712]=np.where(o[640:700,694:712]<230,0,255)                                    # nur ein Stueck des P nachgezeichnet
    return o,n
class Blei(unittest.TestCase):
    def test_ausrufezeichen_kommt_zurueck(self):
        o,n=mit_p();e=blei.ebene(o,n,Q);self.assertIsNotNone(e)
        self.assertGreater(e[620:665,764:776].max(),.35);self.assertGreater((e[618:662,725:745]>.2).sum(),20)
        self.assertEqual(e[290:410].max(),0);self.assertEqual(e[790:910].max(),0)
    def test_saubere_seite(self):o=seite();self.assertIsNone(blei.ebene(o,o,Q))
    def test_staub(self):
        o=seite();n=o.copy()
        for x,y in((300,600),(900,650),(1200,560)):cv2.circle(o,(x,y),4,200,-1)
        self.assertIsNone(blei.ebene(o,n,Q))
    def test_falz(self):
        o=seite();n=o.copy();cv2.line(o,(170,620),(370,620),210,4)
        for x in (226,300):o[610:630,x:x+14]=255
        n[610:630,244:290]=np.where(o[610:630,244:290]<230,0,255);self.assertIsNone(blei.ebene(o,n,Q))
if __name__=='__main__':unittest.main()
