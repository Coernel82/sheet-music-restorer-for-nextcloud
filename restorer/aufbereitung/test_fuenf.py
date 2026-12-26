"""Verrutschtes Fuenferraster: python test_fuenf.py"""
import unittest
import numpy as np
import fuenf
Q=26.
def seite(linien=5,hilfs=True):
    """System mit Hilfslinien unter jeder zweiten Note"""
    G=np.zeros((600,2000),np.float32)
    for k in range(linien):y=int(200+k*Q);G[y-1:y+2,100:1900]=1
    if hilfs:
        for x in range(150,1850,90):y=int(200+5*Q);G[y-1:y+2,x:x+45]=1
    return G
class T(unittest.TestCase):
    def test_richtig(self):
        E,n=fuenf.richten(seite(),[(100,1900,[200+k*Q for k in range(5)],Q)]);self.assertEqual(n,0)
    def test_zu_tief_und_zu_hoch(self):
        for v in(-1,1):
            E,n=fuenf.richten(seite(),[(100,1900,[200+(k+v)*Q for k in range(5)],Q)]);self.assertEqual(n,1)
            self.assertTrue(np.abs(E[0][2]-[200+k*Q for k in range(5)]).max()<1.5)
    def test_tabulatur(self):                                          # sechs gleich starke Linien: nichts verschieben
        for v in(0,1):self.assertEqual(fuenf.richten(seite(6,False),[(100,1900,[200+(k+v)*Q for k in range(5)],Q)])[1],0)
if __name__=='__main__':unittest.main()
