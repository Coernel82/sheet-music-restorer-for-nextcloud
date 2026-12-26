"""PYTHONUTF8=1 ../../venv-gpu/Scripts/python.exe -m unittest test_griffkreise   (im Ordner)"""
import unittest,numpy as np,cv2
import griffkreise as G
Q=26;S=[100+22*i for i in range(6)];TOP=200;GB=[dict(kasten=(S[0]-6,TOP-4,S[-1]+7,TOP+150))]
def seite():
    g=np.zeros((420,320),np.float32)
    g[TOP:TOP+9,S[0]-1:S[-1]+2]=1
    for x in S:g[TOP:TOP+140,x-1:x+2]=1
    for y in range(TOP+35,TOP+141,35):g[y:y+3,S[0]-1:S[-1]+2]=1
    return g
def ring(g,x,y,r=9,dick=4):cv2.circle(g,(x,y),r,1.,dick)
def kreuz(g,x,y,r=8):cv2.line(g,(x-r,y-r),(x+r,y+r),1.,4);cv2.line(g,(x-r,y+r),(x+r,y-r),1.,4)
def loch(b,x,y):
    n,_,st,c=cv2.connectedComponentsWithStats((b<.5).astype(np.uint8),connectivity=4)
    return any(np.hypot(c[j][0]-x,c[j][1]-y)<8 and st[j][4]<400 for j in range(1,n))
class Ringe(unittest.TestCase):
    def test_freier_und_aufsitzender_ring(self):
        g=seite();ring(g,S[1],TOP-14);ring(g,S[3],TOP-8)
        R=G.finde(g,Q,GB);self.assertEqual(sorted(round(r['x']) for r in R),[S[1],S[3]])
    def test_ringe_die_sich_beruehren(self):
        g=seite()
        for x in S[1:4]:ring(g,x,TOP-12)
        self.assertEqual(len(G.finde(g,Q,GB)),3)
    def test_fassung_hat_wieder_ein_loch_und_gitter_bleibt(self):
        g=seite();ring(g,S[3],TOP-8);b=g.copy();b[TOP-22:TOP-6,S[3]+2:S[3]+14]=0       # rechts angeschnitten
        self.assertFalse(loch(b,S[3],TOP-8));R=G.finde(g,Q,GB);(b2,)=G.raeumen(R,b)
        for aussen,innen in G.formen(R):
            m=np.zeros(b.shape,np.uint8);cv2.fillPoly(m,[aussen.astype(np.int32)],1);cv2.fillPoly(m,[innen.astype(np.int32)],0);b2[m>0]=1
        self.assertTrue(loch(b2,S[3],TOP-8));np.testing.assert_array_equal(b2[TOP:],b[TOP:])
    def test_marken_von_griffmarken_nicht_doppelt(self):
        g=seite();ring(g,S[1],TOP-14);self.assertEqual(G.finde(g,Q,GB,[dict(x=S[1],y=TOP-14)]),[])
    def test_ohne_bilder_bleibt_none(self):
        self.assertEqual(G.raeumen([dict(x=50,y=50,rx=9,ry=9,oben=200,q=Q)],None)[0],None)
class Gegenbeispiele(unittest.TestCase):
    def nichts(self,g,gb=GB):self.assertEqual(G.finde(g,Q,gb),[])
    def test_kreuz_wird_nie_kreis(self):g=seite();kreuz(g,S[0],TOP-13);kreuz(g,S[2],TOP-8);self.nichts(g)
    def test_offener_ring_bleibt(self):
        g=seite();ring(g,S[2],TOP-14);g[TOP-18:TOP-10,S[2]+2:S[2]+16]=0;self.nichts(g)
    def test_klecks(self):g=seite();cv2.circle(g,(S[2],TOP-14),9,1.,-1);self.nichts(g)
    def test_b_vorzeichen_mit_stamm(self):
        g=seite();cv2.ellipse(g,(S[2],TOP-14),(7,8),0,0,360,1.,4);cv2.line(g,(S[2]-7,TOP-40),(S[2]-7,TOP-8),1.,4);self.nichts(g)
    def test_ring_hoch_ueber_dem_gitter(self):g=seite();ring(g,S[2],TOP-50);self.nichts(g)
    def test_buchstabenbauch_dicht_ueber_dem_gitter(self):g=seite();ring(g,S[2],TOP-24,7);self.nichts(g)
    def test_ring_zwischen_den_saiten(self):g=seite();ring(g,S[2]+11,TOP-14,8,3);self.nichts(g)
    def test_ohne_gitter(self):
        g=np.zeros((420,320),np.float32);ring(g,S[1],TOP-14);self.nichts(g);self.nichts(g,[])
if __name__=='__main__':unittest.main()
