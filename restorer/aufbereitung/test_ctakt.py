"""C und durchgestrichenes C werden gefunden, Ziffern und Notenkoepfe nicht"""
import unittest,cv2,numpy as np
import ctakt,ziffern
Q=25.
def seite(zeichen,schrift='Leland'):
    """zeichen: je System (Nummer der Ziffer, 10 = C, 11 = durchgestrichen) oder None"""
    O=np.zeros((int(16*Q*len(zeichen)),int(60*Q)),np.float32);li=[];m=np.zeros(O.shape,np.uint8)
    for i,n in enumerate(zeichen):
        ys=[(16*i+5+k)*Q for k in range(5)];li.append((Q,58*Q,ys,Q))
        for y in ys:O[int(y)-1:int(y)+2,int(Q):int(58*Q)]=.9
        if n is not None:
            for f in ziffern._umriss((n,schrift,1.,1.,8*Q,ys[2],Q)):cv2.fillPoly(m,[np.round(f).astype(np.int32)],1)
        for x in(14,18,22):cv2.ellipse(m,(int(x*Q),int(ys[2])),(int(.62*Q),int(.45*Q)),-20,0,360,1,-1)
    return np.maximum(O,cv2.GaussianBlur(m.astype(np.float32),(0,0),1.2)),li
class CTakt(unittest.TestCase):
    def test_c(self):
        for schrift in('Leland','Bravura'):
            for n,text in((10,'C'),(11,'C|')):
                O,li=seite([n,n],schrift);R=ctakt.finde(O,Q,li,.12)
                self.assertEqual([t['text'] for t in R],[text]*2);self.assertTrue(all(t['sicher'] for t in R))
                for t in R:self.assertLess(abs(t['teile'][0][4]-8*Q),.15*Q)
    def test_kein_c(self):
        for n in(None,3,6,8):
            O,li=seite([n,n]);self.assertEqual(ctakt.finde(O,Q,li,.12),[],n)
    def test_schluessel_ist_kein_c(self):
        import schluessel
        O,li=seite([None,None]);m=np.zeros(O.shape,np.uint8)
        for (x0,x1,ys,_),art in zip(li,('violin','bass')):
            for f in schluessel.formen(dict(schrift='Leland',art=art,g=(1.,1.),x=x0+.6*Q,y=ys[schluessel.ZEICHEN[art][1]],h=Q)):cv2.fillPoly(m,[np.round(f).astype(np.int32)],1)
        self.assertEqual(ctakt.finde(np.maximum(O,m),Q,li,.12),[])
    def test_leere_seite(self):
        self.assertEqual(ctakt.finde(np.zeros((400,1500),np.float32),Q,[(Q,58*Q,[(5+k)*Q for k in range(5)],Q)],.12),[])
if __name__=='__main__':unittest.main()
