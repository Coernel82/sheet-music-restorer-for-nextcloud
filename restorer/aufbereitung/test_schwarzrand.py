"""Scanraender muessen weg, die Akkolade nah am Blattrand bleibt. Aufruf: python -m unittest test_schwarzrand"""
import unittest,cv2,numpy as np
import putzen
H,W=4400,3200
def seite():
    i=np.zeros((H,W),np.float32)
    for o in(600,1700,2800):
        for z in(0,300):
            for k in range(5):i[o+z+k*26:o+z+k*26+3,70:3100]=1
        i[o:o+407,70:75]=1                                           # Anfangsstrich
    return i
def klammer(i,o):
    k=np.zeros((H,W),np.uint8);cv2.ellipse(k,(52,o+102),(12,102),0,90,270,1,7);cv2.ellipse(k,(52,o+306),(12,102),0,90,270,1,7);i[k>0]=1;return k>0
class Test(unittest.TestCase):
    def test_akkolade_bleibt(self):
        i=seite();K=[klammer(i,o) for o in(600,1700,2800)];r=putzen.schwarzrand(i.copy())
        for k in K:self.assertGreater(r[k].mean(),.99)
    def test_akkolade_rechts_gespiegelt(self):
        i=seite();k=klammer(i,1700);r=putzen.schwarzrand(i[:,::-1].copy())[:,::-1];self.assertGreater(r[k].mean(),.99)
    def test_randstrich_verschwindet(self):
        for a,e in((300,3900),(1150,1650)):                          # ganze Blatthoehe und nur zwischen zwei Systemen
            i=seite();i[a:e,20:27]=1;r=putzen.schwarzrand(i.copy());self.assertEqual(float(r[a:e,20:27].max()),0)
if __name__=='__main__':unittest.main()
