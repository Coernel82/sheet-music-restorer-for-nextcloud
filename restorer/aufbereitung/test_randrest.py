"""Kunstseiten: Reste am Rand muessen weg, alles Echte bleibt. Aufruf: python -m unittest test_randrest"""
import unittest,cv2,numpy as np
import randrest
q=26;W,H=3200,4400;X0,X1=200,3000;OBEN=[600,1100,1600,2100,2600,3100,3600]
def seite():
    V=np.zeros((H,W),np.float32);L=[]
    for o in OBEN:
        ys=[o+k*q for k in range(5)]
        for y in ys:V[y-1:y+2,X0:X1]=1
        V[o:o+4*q,X0:X0+4]=1;V[o:o+4*q,X1-4:X1]=1
        for x in range(400,2900,300):cv2.ellipse(V,(x,o+2*q),(16,12),-20,0,360,1,-1)
        L.append((X0,X1,ys,q))
    return V,L
def punkt(V,x,y,r=4):cv2.circle(V,(x,y),r,1,-1)
def text(V,t,x,y,g=1.2):
    k=np.zeros(V.shape,np.uint8);cv2.putText(k,t,(x,y),cv2.FONT_HERSHEY_SIMPLEX,g,1,3);V[k>0]=1
class Test(unittest.TestCase):
    def laeuft(self,male,weg):
        V,L=seite();vorher=V.copy();male(V);zusatz=(V>.12)&(vorher<=.12);M,_=randrest.finde(V,q,L)
        self.assertEqual(int((M&(vorher>.12)).sum()),0,'Notenbild angetastet')
        if weg:self.assertGreater((M&zusatz).sum(),.9*zusatz.sum())
        else:self.assertEqual(int((M&zusatz).sum()),0)
    # Reste
    def test_punkte_neben_system(self):self.laeuft(lambda V:[punkt(V,x,y) for x,y in((3080,640),(3150,1650),(90,2150),(3100,3120))],True)
    def test_punkt_oben_an_der_kante(self):self.laeuft(lambda V:punkt(V,1500,20),True)
    def test_strich_oben_in_die_kante(self):self.laeuft(lambda V:V.__setitem__((slice(0,800),slice(3120,3132)),1),True)
    def test_splitter_unten(self):self.laeuft(lambda V:V.__setitem__((slice(H-8,H),slice(100,150)),1),True)
    def test_wolke_am_rand(self):
        def male(V):
            r=np.random.default_rng(1)
            for y in range(600,1400,18):punkt(V,int(120+r.integers(-30,30)),int(y+r.integers(-5,5)),int(r.integers(2,5)))
        self.laeuft(male,True)
    # Echtes
    def test_seitenzahl(self):self.laeuft(lambda V:(text(V,'12',60,120),text(V,'7',3120,4340)),False)
    def test_seitenzahl_mit_punkt(self):self.laeuft(lambda V:(text(V,'12',60,120),punkt(V,112,116)),False)
    def test_titel_und_copyright(self):self.laeuft(lambda V:(text(V,'Ein Titel. Mit: Punkten',900,200,2),text(V,'(c) 1998 by X. Y. Verlag',900,4250,.8)),False)
    def test_taktzahl_und_stimme(self):self.laeuft(lambda V:(text(V,'17',150,590,.9),text(V,'S.',90,1160,.9),text(V,'2',3060,1650,.9)),False)
    def test_handschrift(self):self.laeuft(lambda V:(cv2.polylines(V,[np.array([[40,900],[70,860],[90,920],[130,870],[160,910]])],False,1,5),text(V,'leise!',3030,2500,.9),cv2.line(V,(3100,1000),(3100,1500),1,6)),False)
    def test_akkolade(self):self.laeuft(lambda V:cv2.ellipse(V,(170,1800),(18,250),0,90,270,1,6),False)
    def test_punktlinie(self):self.laeuft(lambda V:[punkt(V,x,4380-60) for x in range(3010,3190,30)],False)
    def test_punkte_im_notenblock(self):self.laeuft(lambda V:[punkt(V,x,900) for x in(500,1200,2500)],False)
    def test_text_quer_am_rand(self):
        def male(V):
            t=np.zeros((60,900),np.float32);text(t,'Copyright 1998 Verlag',5,40,.8);V[1500:2400,3120:3180]=np.rot90(t)
        self.laeuft(male,False)
if __name__=='__main__':unittest.main()
