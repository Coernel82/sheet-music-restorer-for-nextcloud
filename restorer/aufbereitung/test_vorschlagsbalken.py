"""Balken zweier Vorschlagsnoten gegen Achtel mit Faehnchen; doppelter Taktstrich und verdeckter Aufloeser gegen Kreuz"""
import unittest,cv2,numpy as np
import kreuz,vorschlagsbalken as V
Q=24.;F=(.62*Q,.45*Q,-.35)

class Balken(unittest.TestCase):
    def test_vorschlagsnoten(self):
        m=np.zeros((300,300),np.uint8);cv2.fillPoly(m,[np.array([[135,100],[165,90],[165,110],[135,120]])],1)
        for x,y in((135,165),(165,155)):cv2.line(m,(x,105),(x,y),1,3);cv2.ellipse(m,(x-9,y),(9,6),-20,0,360,1,-1)
        self.assertTrue(V.balkchen(m,150,105,*F,Q));self.assertTrue(V.balkchen(m[::-1,::-1],149,194,*F,Q))

    def test_achtel_mit_faehnchen_bleibt(self):
        m=np.zeros((300,300),np.uint8);cv2.ellipse(m,(150,105),(16,11),-20,0,360,1,-1);cv2.line(m,(136,108),(136,190),1,3)
        cv2.polylines(m,[np.array([[136,190],[156,165],[164,140],[164,112]])],False,1,3)
        self.assertFalse(V.balkchen(m,150,105,*F,Q))

class Zeichen(unittest.TestCase):
    def test_doppelter_taktstrich_ist_kein_kreuz(self):
        O=np.zeros((400,600),np.float32);Z=np.zeros(O.shape,bool)
        z=dict(x=300,y=150,p=dict(kreuz.START))
        O[84:270,294:297]=1;O[84:270,304:307]=1;self.assertTrue(kreuz._doppelstrich(O,z,Q,Z))
        O[:]=0;O[119:182,294:297]=1;O[119:182,304:307]=1;self.assertFalse(kreuz._doppelstrich(O,z,Q,Z))

if __name__=='__main__':unittest.main()
