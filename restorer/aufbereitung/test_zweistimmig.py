import unittest,cv2,numpy as np,zweistimmig as Z
Q=26.;F=(17.,12.,-.5);X=200
def seite(koepfe,trenn,linien=()):
    """Spalte mit Koepfen auf den Hoehen <koepfe>; die ersten <trenn> haengen am Hals nach oben, der Rest am Hals nach unten"""
    A,C,T=F;xe=np.hypot(A*np.cos(T),C*np.sin(T));ye=(A*A-C*C)*np.sin(T)*np.cos(T)/xe;b=np.zeros((900,400),np.uint8)
    for y in koepfe:cv2.ellipse(b,(X,int(y)),(int(A),int(C)),np.degrees(T),0,360,255,-1)
    r,l=int(X+xe-2),int(X-xe+2);o,u=koepfe[:trenn],koepfe[trenn:]
    cv2.line(b,(r,int(o[0]-3.5*Q)),(r,int(o[-1]+ye)),255,2);cv2.line(b,(l,int(u[0]-ye)),(l,int(u[-1]+3.5*Q)),255,2)
    for y in linien:b[int(y)-1:int(y)+2]=255
    return b.astype(np.float32)/255,(r,koepfe[0]-3.5*Q,r,koepfe[-2],3.),(l,koepfe[-1],l,koepfe[-1]+3.5*Q,3.),ye
class T(unittest.TestCase):
    def pruefe(self,ko,t,linien=()):
        v,r,l,ye=seite(ko,t,linien);(a,b),n=Z.trennen([r,l],Q,[(X,y) for y in ko],F,v);self.assertEqual(n,1);self.assertAlmostEqual(a[3],ko[t-1]+ye,delta=1);self.assertAlmostEqual(b[1],ko[t]-ye,delta=1)
    def test_oberstimme_allein(self):self.pruefe([300,300+Q,300+2*Q],1)
    def test_oberstimme_zwei_koepfe(self):self.pruefe([300,300+Q,300+2*Q],2)
    def test_abstand_und_notenlinien(self):self.pruefe([300,300+2*Q,300+3*Q],1,[300+Q,300+2*Q,300+3*Q])
    def test_naechste_zeile_bleibt(self):
        v,r,l,_=seite([300,300+Q,300+9*Q],2);se=[(r[0],r[1],r[2],295,3.),l];self.assertEqual(Z.trennen(se,Q,[(X,300),(X,300+Q),(X,300+9*Q)],F,v),(se,0))
    def test_nur_ein_hals(self):
        v,r,l,_=seite([300,300+Q,300+2*Q],1);self.assertEqual(Z.trennen([r],Q,[(X,300)],F,v),([r],0))
if __name__=='__main__':unittest.main()
