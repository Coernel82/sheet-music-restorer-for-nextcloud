"""Halbe mit Hals in Druckresten: Treffer und Gegenbeispiele"""
import unittest,cv2,numpy as np
import halsrest,hohl,geometrie

Q=24.;F=(.57*Q,.43*Q,-.4)
LINIEN=[(20,580,[150+i*Q for i in range(5)],Q)]                      # ein System 150..246
def seite(kopf='halbe',stueck=10,luecke=3,x=300,y=222):
    """blasse Seite; Hals rechts nach oben aus Stuecken, dazwischen Luecken"""
    V=np.zeros((420,600),np.float32)
    for v in LINIEN[0][2]:cv2.line(V,(20,int(v)),(580,int(v)),.6,2)
    A,C,T=F
    if kopf:
        P=(A,C,T,.80*A,.42*C,T-.08) if kopf=='halbe' else (.86*Q,.50*Q,0.,.40*Q,.27*Q,1.05);g=20
        V[y-g:y+g+1,x-g:x+g+1]=np.maximum(V[y-g:y+g+1,x-g:x+g+1],.75*hohl.soll(P,g).astype(np.float32))
    xs=int(round(x+.93*A))
    if stueck:
        for o in range(int(y-3.5*Q),int(y-.2*Q),stueck+luecke):V[o:min(o+stueck,int(y-.2*Q)),xs-1:xs+2]=.55
    return V,xs
def suche(V,se=(),halbe=(),andere=()):return halsrest.finde(V,Q,F,LINIEN,list(se),list(halbe),list(andere),np.zeros(V.shape,bool))

class Halsrest(unittest.TestCase):
    def test_gestrichelter_hals_an_halber(self):
        V,xs=seite();k,s,_=suche(V)
        self.assertEqual((len(k),len(s)),(1,1));x,o,u=s[0];self.assertLess(abs(x-xs),3);self.assertTrue(2.5*Q<u-o<4.3*Q)
    def test_sicherer_kopf_bekommt_nur_den_hals(self):
        V,_=seite();k,s,_=suche(V,halbe=[(300.,222.)]);self.assertEqual((len(k),len(s)),(0,1))
    def test_vorhandener_hals_bleibt_allein(self):
        V,xs=seite();self.assertEqual(suche(V,se=[(xs,138,xs,222,3.)])[1],[])
    def test_scanpunkte_untereinander(self):
        self.assertEqual(suche(seite(stueck=2,luecke=7)[0])[1],[])
    def test_luecke_ueber_weisses_papier(self):
        V,xs=seite();V[int(222-2.1*Q):int(222-1.3*Q),xs-3:xs+4]=0
        for v in LINIEN[0][2]:cv2.line(V,(xs-3,int(v)),(xs+3,int(v)),.6,2)
        self.assertEqual(suche(V)[1],[])
    def test_ganze_neben_taktstrich(self):
        V,_=seite('ganze',stueck=0);x=int(round(300+.93*F[0]));cv2.line(V,(x,150),(x,246),.7,3)
        self.assertEqual(suche(V)[1],[])
    def test_taktstrich_am_rand_einer_halben(self):
        V,_=seite(stueck=0,y=234);x=int(round(300+.93*F[0]));cv2.line(V,(x,150),(x,246),.7,3)
        self.assertEqual(suche(V)[1],[])
    def test_strich_laeuft_am_kopf_vorbei(self):
        V,xs=seite(y=198);cv2.line(V,(xs,198),(xs,260),.55,3);self.assertEqual(suche(V)[1],[])
    def test_hals_ohne_kopf(self):
        self.assertEqual(suche(seite(None)[0])[1],[])
    def test_kopf_ohne_hals(self):
        k,s,_=suche(seite(stueck=0)[0]);self.assertEqual((k,s),([],[]))

if __name__=='__main__':unittest.main()
