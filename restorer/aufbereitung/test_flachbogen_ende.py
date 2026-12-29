"""Einzelner Messpunkt am Bogenende nach langer Luecke: kein Absturz, keine Verlaengerung"""
import unittest,numpy as np,flachbogen as FB
class Ende(unittest.TestCase):
    def test_einzelner_punkt(self):
        q=20;s=FB.Seite(np.zeros((400,800)),q,[],2,[],None);x=np.arange(100,200.)
        P=np.vstack([np.stack([x,np.full(100,200.),np.full(100,3.)],1),[[600,200.,3.]]])
        self.assertEqual(FB._laufen(s,P,1,3).shape,(0,3))
if __name__=='__main__':unittest.main()
