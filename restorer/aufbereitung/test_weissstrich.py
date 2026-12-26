import unittest,numpy as np,cv2,weissstrich as w
Q=24.;D=2.4
LIN=[(20,580,[100.+Q*i for i in range(5)],D),(20,580,[320.+Q*i for i in range(5)],D)]
def seite():
    O=np.zeros((480,600),np.float32)
    for x0,x1,ys,_ in LIN:
        for y in ys:O[int(y)-1:int(y)+2,x0:x1]=.8
    return O
def kopf(cx,cy):
    t=np.linspace(0,2*np.pi,72,endpoint=False);return np.stack([cx+.65*Q*np.cos(t),cy+.45*Q*np.sin(t)],1)
def hals(x,y0,y1,t=3.):return w.polygon_hals((x,y0,x,y1,t))
def bogen(x0,x1,y0,y1,stich=0.,t=3.):
    x=np.linspace(x0,x1,40);y=np.linspace(y0,y1,40)-stich*np.sin(np.linspace(0,np.pi,40));return w.polygon_band((x,y-t/2,y+t/2))
def male(O,p,v=.9):cv2.fillPoly(O,[np.round(p).astype(np.int32)],v)
def lauf(F,O):
    b=np.zeros(O.shape,np.float32)
    for f in F:male(b,f[0],1.)
    aus,n=w.anwenden(b,F,O,Q,LIN,D);return aus,n,b
def spanne(p):return float(p[:,0].min()),float(p[:,1].min()),float(p[:,0].max()),float(p[:,1].max())
class Test(unittest.TestCase):
    def test_hals_zum_fremden_balken_endet_am_kopf(self):
        O=seite();k=kopf(200,172);male(O,k);male(O,hals(214,90,170));balken=np.array([[180,312],[260,312],[260,322],[180,322]],float);male(O,balken)
        aus,n,b=lauf([[k],[hals(214,90,318)],[balken]],O)
        self.assertEqual(n,1);H=[f[0] for f in aus if w.hals(f[0],Q)];self.assertEqual(len(H),1)
        self.assertAlmostEqual(spanne(H[0])[1],90,delta=2);self.assertLess(spanne(H[0])[3],172+.45*Q)
        self.assertEqual(float(b[220:300,212:217].max()),0.)                     # auch aus dem Tintenbild weg
    def test_am_kopf_geteilter_hals_wird_als_einer_beurteilt(self):
        O=seite();k=kopf(200,172);male(O,k);male(O,hals(214,90,170));balken=np.array([[180,312],[260,312],[260,322],[180,322]],float);male(O,balken)
        aus,n,_=lauf([[k],[hals(214,90,171)],[hals(214,171,318)],[balken]],O)
        H=[f[0] for f in aus if w.hals(f[0],Q)];self.assertEqual((n,len(H)),(1,1));self.assertLess(spanne(H[0])[3],172+.45*Q)
    def test_luecke_zum_balken_und_kurze_druckluecke_bleiben(self):
        O=seite();k=kopf(200,196);male(O,k);h=hals(214,110,196);male(O,h);O[150:162]=np.where(O[150:162]>.85,0,O[150:162])      # Luecke .5 q
        self.assertEqual(lauf([[k],[h]],O)[1],0)
    def test_blasse_spur_zaehlt(self):
        O=seite();k=kopf(200,196);male(O,k);h=hals(214,40,196);male(O,h,.16)
        self.assertEqual(lauf([[k],[h]],O)[1],0)
    def test_verlorener_hals_bleibt_ergaenzt(self):
        # Schwarzweissscan ohne den duennen Hals: nach einem Schnitt haette der Kopf keinen Hals mehr
        O=seite();k=kopf(200,196);male(O,k)
        self.assertEqual(lauf([[k],[hals(214,40,196)]],O)[1],0)
    def test_druckluecke_zum_eigenen_balken_bleibt(self):
        # Hals nur auf einer Seite des Kopfes: die Tinte hinter der Luecke ist sein eigener Balken, der Hals reicht hinein
        O=seite();k=kopf(200,196);male(O,k);h=hals(214,40,196);male(O,hals(214,90,196));balken=np.array([[190,38],[260,38],[260,52],[190,52]],float);male(O,balken)
        self.assertEqual(lauf([[k],[h],[balken]],O)[1],0)
    def test_taktstrich_ohne_kopf_bleibt(self):
        O=seite();h=hals(400,100,416);male(O,hals(400,100,196));male(O,hals(400,320,416))
        self.assertEqual(lauf([[h]],O)[1],0)
    def test_bogen_ueber_sein_ende_hinaus_wird_gekuerzt(self):
        O=seite();male(O,bogen(60,240,190,184,-14));p=bogen(60,240,190,184,-14);x,a,z=w.band(p,Q)
        lang=w.polygon_band((np.r_[x,np.arange(244,341,4.)],np.r_[a,np.linspace(181,105,25)],np.r_[z,np.linspace(184,108,25)]))
        aus,n,b=lauf([[lang]],O)
        self.assertEqual(n,1);self.assertEqual(len(aus),1);self.assertLess(spanne(aus[0][0])[2],250);self.assertAlmostEqual(spanne(aus[0][0])[0],60,delta=1)
        self.assertEqual(float(b[100:130,300:345].max()),0.)
    def test_bogen_mit_kurzer_druckluecke_bleibt(self):
        O=seite();p=bogen(60,400,240,240,30);male(O,p);O[:,200:214]=0
        self.assertEqual(lauf([[p]],O)[1],0)
    def test_bogen_in_der_mitte_getrennt(self):
        O=seite();p=bogen(60,400,250,252,20);male(O,p);O[180:300,200:260]=0
        aus,n,_=lauf([[p]],O);self.assertEqual((n,len(aus)),(1,2))
    def test_balken_und_notenlinie_sind_keine_striche(self):
        balken=np.array([[50,200],[200,206],[200,218],[50,212]],float);linie=np.array([[20,99],[580,99],[580,101],[20,101]],float)
        self.assertEqual(lauf([[balken],[linie]],seite())[1],0)
if __name__=='__main__':unittest.main()
