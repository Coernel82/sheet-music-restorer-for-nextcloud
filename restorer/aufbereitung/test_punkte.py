"""Verlaengerungspunkte stehen im Zwischenraum: ein runder Rest auf einer Notenlinie (Bogenanfang) ist keiner"""
import unittest,cv2,numpy as np,hohl
Q=24;L=[100+i*Q for i in range(5)];LIN=[(20,900,L,Q)]
def bild(punkte,r=5):
    b=np.zeros((320,920),np.float32)
    for x,y in punkte:cv2.circle(b,(int(x),int(y)),r,1.,-1)
    return b
class T(unittest.TestCase):
    ECHT=[(140,112),(340,136),(540,160)];KOEPFE=[(110,112),(310,136),(510,160),(710,136)]
    def test_echte_punkte_bleiben(self):
        self.assertEqual(len(hohl.punkte(bild(self.ECHT),Q,self.KOEPFE,LIN)),3)
    def test_auf_der_linie_ist_kein_punkt(self):
        for y in(124,148,126,146):
            b=bild(self.ECHT+[(738,y)]);p=hohl.punkte(b,Q,self.KOEPFE,LIN)
            self.assertEqual(len(p),3,y);self.assertFalse(any(abs(z[0]-738)<5 for z in p));self.assertEqual(b[y-3:y+4,733:744].max(),0)
    def test_leicht_verrutschter_punkt_bleibt(self):
        self.assertEqual(len(hohl.punkte(bild(self.ECHT+[(738,142)]),Q,self.KOEPFE,LIN)),4)      # ein Viertel Abstand neben der Linie
    def test_hilfslinienbereich_unberuehrt(self):
        K=self.KOEPFE+[(810,220)];self.assertEqual(len(hohl.punkte(bild(self.ECHT+[(838,220)]),Q,K,LIN)),4)
    def test_fern_von_koepfen_bleibt_der_druck(self):
        b=bild(self.ECHT+[(860,124)]);hohl.punkte(b,Q,self.KOEPFE,LIN);self.assertEqual(b[124,860],1)
if __name__=='__main__':unittest.main()
