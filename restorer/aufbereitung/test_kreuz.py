"""Schnelles Einpassen (kreuz.messpunkte/passt/einpassen) gegen die einfache Fassung auf einer kuenstlichen Seite: bitgleich."""
import unittest,cv2,numpy as np
import kreuz

def weich(a,b):return np.clip(b-np.abs(a)+.5,0,1)
def passt_einfach(F,w,p,q,dx,dy,YX):
    """Vorlage: ganzes Feld zeichnen, dann auf die gueltigen Punkte beschraenken"""
    neu,kreuz._weich=kreuz._weich,weich
    try:B,L,R=kreuz.teile(p,q,dx,dy,YX)
    finally:kreuz._weich=neu
    L=L*(1-B);R=R*(1-B);M=np.stack([B[w],L[w],R[w]],1);y=F[w];G=M.T@M+np.eye(3)*1e-3;a=np.clip(np.linalg.solve(G,M.T@y),0,1.1)
    r=y-M@a;v=y-y.mean();return 1-float((r*r).sum()/max((v*v).sum(),1e-6)),a

def seite(q,saat):
    """Kreuze und Aufloeser zwischen Notenlinien, dazu Korn"""
    z=np.random.default_rng(saat);O=(z.random((int(14*q),int(20*q)))*.1).astype(np.float32)
    zeilen=np.zeros(O.shape,bool)
    for k in range(5):
        y=int((5+k)*q);O[y:y+3]=.9;zeilen[y-2:y+5]=True
    orte=[(int(x*q),int(7*q)) for x in(3,7,11,15)]
    for n,(x,y) in enumerate(orte):
        p=dict(kreuz.AUFL,art='n') if n%2 else dict(kreuz.START)
        yy,xx=np.mgrid[0:O.shape[0],0:O.shape[1]].astype(np.float32)
        for t in kreuz.teile(p,q,x,y,(yy,xx)):O=np.maximum(O,t.astype(np.float32))
    return O,zeilen,orte

class Gleich(unittest.TestCase):
    def bits(self,v):return (float(v[0]).hex(),v[1].tobytes())

    def test_passt(self):
        z=np.random.default_rng(1)
        for q in(18.,np.float64(26.5)):
            O,zeilen,orte=seite(q,2)
            for x,y in orte:
                F,w,x0,y0,YX=kreuz._feld(O,x,y,q,zeilen);P=kreuz.messpunkte(F,w,YX)
                for p in(kreuz.START,dict(kreuz.AUFL,art='n')):
                    for _ in range(20):
                        d=[x-x0+z.uniform(-4,4),y-y0+z.uniform(-4,4)]
                        for dx,dy in((float(d[0]),float(d[1])),(np.float64(d[0]),np.float64(d[1]))):
                            self.assertEqual(self.bits(kreuz.passt(P,p,q,dx,dy)),self.bits(passt_einfach(F,w,p,q,dx,dy,YX)))

    def test_einpassen_mit_und_ohne_gedaechtnis(self):
        schnell=kreuz.passt,kreuz.messpunkte
        frei=('bw','bt','sl','g','dx','vt','vh','so')
        def lauf():
            E=[]
            for q in(18.,np.float64(26.5)):
                O,zeilen,orte=seite(q,3)
                for n,(x,y) in enumerate(orte):
                    p=dict(kreuz.AUFL,art='n') if n%2 else kreuz.START
                    for eng in(False,True):
                        g=kreuz.einpassen(O,x+2,y-1,q,zeilen,p,frei,3,eng)
                        E.append((float(g['x']).hex(),float(g['y']).hex(),float(g['guete']).hex(),g['a'].tobytes(),repr(g['p'])))
            return E
        neu=lauf()
        # zum Vergleich jede Bewertung mit der einfachen Fassung
        kreuz.messpunkte=lambda F,w,YX:(F,w,YX)
        kreuz.passt=lambda P,p,q,dx,dy:passt_einfach(P[0],P[1],p,q,dx,dy,P[2])
        try:alt=lauf()
        finally:kreuz.passt,kreuz.messpunkte=schnell
        self.assertEqual(neu,alt)

class Viertelpause(unittest.TestCase):
    """schmale Viertelpausen werden kein Kreuz, echte Kreuze bleiben"""
    def test_pause_ist_kein_kreuz(self):
        import pausen
        q=25.;O=np.zeros((int(14*q),int(60*q)),np.float32);ys=[(5+k)*q for k in range(5)];li=[(0,O.shape[1]-1,ys,q)]
        for y in ys:O[int(y):int(y)+3]=.9
        m=np.zeros(O.shape,np.uint8);ort=[12*q,24*q,36*q,48*q];s=next(iter(pausen.SCHRIFT))
        for x in ort:
            for f in pausen.formen(dict(schrift=s,art='viertel',g=(1.,1.),h=q,x=x,y=7*q)):cv2.fillPoly(m,[np.round(f).astype(np.int32)],1)
        O=np.maximum(O,cv2.GaussianBlur(m.astype(np.float32),(0,0),1.2))
        yy,xx=np.mgrid[0:O.shape[0],0:O.shape[1]].astype(np.float32);kr=[18*q,42*q]
        for x in kr:
            for t in kreuz.teile(dict(kreuz.START),q,x,7*q,(yy,xx)):O=np.maximum(O,t.astype(np.float32))
        G=[g for g in kreuz.finde(O,q,li)[0] if g['sicher']]
        self.assertEqual(sorted(round(g['x']/q) for g in G),[18,42])
        # selbst wenn jede Pause als Kreuz durchginge, faellt sie weg, das Kreuz nicht
        Z=[dict(x=x+.5*q,y=7*q,guete=.74) for x in ort]+[dict(x=x,y=7*q,guete=.74) for x in kr]
        self.assertEqual([round(z['x']/q) for z in kreuz._ohne_pausen(O,q,li,.1,Z)],[18,42])

if __name__=='__main__':cv2.setNumThreads(1);unittest.main()
