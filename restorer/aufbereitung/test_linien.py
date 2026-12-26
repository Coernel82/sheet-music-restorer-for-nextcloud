"""Schnelle Liniensuche (putzen.gitter, putzen.fuenf_sortiert) gegen die einfache Schleife auf einer kuenstlichen Seite: bitgleich."""
import itertools,unittest,cv2,numpy as np
import putzen

def schleife(p,cs,qs):
    """Vorlage: jede Lage einzeln"""
    f=lambda y:np.interp(y,np.arange(len(p)),p);be=(-1,)
    for q in qs:
        for c in cs:be=max(be,(sum(min(f(c+k*q),.35) for k in range(-2,3)),c,q))
    return be

def seite(s,saat):
    """5 Systeme mit leicht ungleichen Linien, dazu Balken, Flecken und Korn"""
    z=np.random.default_rng(saat);H,W=int(60*s),int(40*s);i=(z.random((H,W))*.08).astype(np.float32)
    for n in range(5):
        for k in range(5):
            y=int(round((6+11*n+k)*s+z.uniform(-.6,.6)));d=max(2,int(.12*s));i[y:y+d,int(2*s):W-int(2*s)]=z.uniform(.5,1)
    for _ in range(60):
        x,y=int(z.integers(0,W-s)),int(z.integers(0,H-s));cv2.ellipse(i,(x,y),(int(.6*s),int(.45*s)),-20,0,360,1.,-1)
    return i

class Gleich(unittest.TestCase):
    def test_netz_sortiert_alle_folgen(self):
        for f in itertools.product(range(5),repeat=5):
            t=putzen.fuenf_sortiert([np.array([v],np.float32) for v in f])
            self.assertEqual([int(a[0]) for a in t],sorted(f))

    def test_gitter_bei_gleichstaenden(self):
        # nur wenige Stufen, viel ueber .35: viele gleiche Summen, dort zaehlt das letzte Bit
        z=np.random.default_rng(1)
        for n in range(150):
            p=z.choice(np.array([0,.1,.35,.4,.9],np.float32),90) if n%2 else (z.random(90)<.85).astype(np.float32)*.8
            cs=np.arange(20.3,45.,.5);qs=np.arange(7.8,12.4,.2)
            self.assertEqual(tuple(float(v).hex() for v in putzen.gitter(p,cs,qs)),tuple(float(v).hex() for v in schleife(p,cs,qs)),n)

    def test_linien_und_kamm_auf_seite(self):
        for s,saat in((14.,2),(22.3,3),(31.5,4)):
            i=seite(s,saat);schnell=putzen.gitter
            for n in range(5):
                m=(8+11*n)*s+1.7
                neu=putzen.linien(i,int(2*s),i.shape[1]-int(2*s),m,s)
                putzen.gitter=schleife
                try:alt=putzen.linien(i,int(2*s),i.shape[1]-int(2*s),m,s)
                finally:putzen.gitter=schnell
                self.assertEqual([float(v).hex() for v in neu[0]+[neu[1]]],[float(v).hex() for v in alt[0]+[alt[1]]])
            r,bs=putzen.kamm(i,s);alt_=None
            for q in(.8,.9,1,1.1,1.2):
                t=np.sort(np.stack([np.minimum(np.roll(r,-int(round(k*s*q)),0),.35) for k in(-2,-1,0,1,2)]),0)
                c=.5*t.mean(0)+.5*(t[1]+t[2])/2
                c=c-.25*np.maximum(np.roll(r,-int(round(3*s*q)),0),0)-.25*np.maximum(np.roll(r,int(round(3*s*q)),0),0)
                alt_=c if alt_ is None else np.maximum(alt_,c)
            self.assertEqual(bs.tobytes(),alt_.tobytes())

if __name__=='__main__':cv2.setNumThreads(1);unittest.main()
