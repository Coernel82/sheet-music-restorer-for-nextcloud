"""Kunstseiten in 200 dpi: die Buchkante samt Koernung muss weg, alles Gedruckte bleibt. Aufruf: python -m unittest test_buchschatten"""
import unittest,cv2,numpy as np
import buchschatten
DPI=200;mm=DPI/25.4;W,H=int(210*mm),int(297*mm);M=lambda v:int(v*mm)
def seite():
    g=np.full((H,W),255,np.uint8)
    for o in(30,70,110,150,190,230):
        for k in range(5):g[M(o+k*2):M(o+k*2)+3,M(18):M(195)]=0
        g[M(o):M(o+8),M(18):M(18)+4]=0;g[M(o):M(o+8),M(195)-4:M(195)]=0
        cv2.ellipse(g,(M(15),M(o+4)),(M(1),M(5)),0,90,270,0,5)
    return g
def schatten(g):
    g[:,M(4):M(5.8)]=0;r=np.random.default_rng(1);n=9000
    for x,y in zip(r.integers(M(5.8),M(9),n),r.integers(0,H-2,n)):g[y:y+2,x:x+2]=0
class Test(unittest.TestCase):
    def laeuft(self,g,schmutz):
        vor=g.copy();schmutz(g);neu=buchschatten.weg(g,DPI);dreck=(g<160)&(vor==255)
        self.assertEqual(int(((neu!=vor)&(vor<160)).sum()),0,'Gedrucktes angetastet')
        if dreck.any():self.assertGreater((neu[dreck]==255).mean(),.98)
    def test_links(self):self.laeuft(seite(),schatten)
    def test_rechts(self):
        def rechts(g):schatten(g[:,::-1])
        self.laeuft(seite(),rechts)
    def test_taktzahl_und_stimme_neben_dem_schatten(self):
        g=seite()
        for t,y in(('17',69),('Sop.',120)):cv2.putText(g,t,(M(10),M(y)),cv2.FONT_HERSHEY_SIMPLEX,.7,0,2)
        self.laeuft(g,schatten)
    def test_saubere_seite(self):
        g=seite();self.assertTrue(np.array_equal(buchschatten.weg(g,DPI),g))
    def test_durchgehender_taktstrich_bleibt(self):
        g=seite();g[M(30):M(265),M(18):M(19.5)]=0;g[M(4):M(293),M(18):M(19.5)]=0
        self.assertTrue(np.array_equal(buchschatten.weg(g,DPI),g))
    def test_kurzer_strich_am_rand_bleibt(self):
        g=seite();g[M(30):M(150),M(5):M(7)]=0
        self.assertTrue(np.array_equal(buchschatten.weg(g,DPI),g))
if __name__=='__main__':unittest.main()
