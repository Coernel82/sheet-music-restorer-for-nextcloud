"""Gegenprobe der Notenkoepfe an einer gemalten Seite. Aufruf im Ordner aufbereitung: python -m unittest test_kopfprobe"""
import unittest
import cv2,numpy as np
import kopfprobe
Q=26.
def eck(cx,cy,a,b,t=-.35):
    w=np.linspace(0,2*np.pi,72,endpoint=False);x,y=a*np.cos(w),b*np.sin(w);return np.stack([cx+x*np.cos(t)-y*np.sin(t),cy+x*np.sin(t)+y*np.cos(t)],1)
class Probe(unittest.TestCase):
    def test_erfundener_kopf(self):
        o=np.full((900,1600),255,np.uint8);L=[(60.,1540.,[300+i*Q for i in range(5)],Q)];F=[]
        for y in L[0][2]:cv2.line(o,(60,int(y)),(1540,int(y)),0,3)
        for i in range(12):
            p=eck(150+i*110,313+(i%4)*Q,.64*Q,.46*Q);cv2.fillPoly(o,[p.round().astype(int)],0);cv2.line(o,(int(p[:,0].max())-1,int(p[:,1].mean())),(int(p[:,0].max())-1,int(p[:,1].mean()-3.4*Q)),0,3);F.append([p])
        o=cv2.GaussianBlur(o,(0,0),.8)
        self.assertEqual(kopfprobe.pruefe(o,F,L,Q),[])
        falsch=eck(205,600,.64*Q,.46*Q);r=kopfprobe.pruefe(o,F+[[falsch]],L,Q)      # hier ist das Papier leer
        self.assertEqual(len(r),1);self.assertAlmostEqual(r[0][7],205,delta=2);self.assertGreater(r[0][5],.97)
if __name__=='__main__':unittest.main()
