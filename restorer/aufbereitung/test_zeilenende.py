"""Notenlinien enden am letzten Taktstrich: python -m unittest test_zeilenende"""
import unittest,numpy as np,geometrie as G
Q=26.
Y1=[200+i*Q for i in range(5)];Y2=[560+i*Q for i in range(5)]
class Zeilenende(unittest.TestCase):
    def lauf(self,x1,zeichen=False,strich=True):
        roh=np.zeros((800,1200),np.float32);T=[]
        if strich:T.append((1000.,Y1[0],1000.,Y1[-1],4.))
        T.append((1000.,Y2[0],1000.,Y2[-1],4.));T.append((100.,Y1[0],100.,Y2[-1],4.))
        if zeichen:roh[int(Y1[1]):int(Y1[3]),1030:1050]=1
        alt=set(G.TAKT) if not isinstance(G.TAKT,dict) else dict(G.TAKT)
        G.TAKT.clear()
        for t in T:G.TAKT.add(t[0]) if isinstance(G.TAKT,set) else G.TAKT.append(t[0])
        try:return G.buendig([(100,x1,Y1,Q),(100,1002,Y2,Q)],T,Q,roh)[0][1]
        finally:
            G.TAKT.clear();[G.TAKT.add(t) if isinstance(G.TAKT,set) else G.TAKT.append(t) for t in alt]
    def test_ueberlauf(self):self.assertAlmostEqual(self.lauf(1070),1002,delta=3)
    def test_zeichen_dahinter(self):self.assertEqual(self.lauf(1070,zeichen=True),1070)
    def test_ohne_taktstrich(self):self.assertEqual(self.lauf(1070,strich=False),1070)
    def test_weit(self):self.assertEqual(self.lauf(1190),1190)
if __name__=='__main__':unittest.main()
