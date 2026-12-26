"""PYTHONUTF8=1 ../../venv-gpu/Scripts/python.exe -m unittest test_scankante   (im Ordner)"""
import sys,types,pathlib,tempfile,unittest,numpy as np,cv2
from unittest import mock
import scankante
MM=400/25.4;H,W=3000,2300;Q=26
def mm(x):return int(x*MM)
# zwei Notensysteme ab x=300, wie auf einer Seite mit 19 mm Rand
LINIEN=[(300,2150,[y+Q*k for k in range(5)],Q) for y in(600,1400)]
def seite():
    a=np.zeros((H,W),np.float32)
    for _,_,ys,_ in LINIEN:
        for y in ys:a[y-2:y+2,300:2150]=1
    return a
def balken(a,x,y,breit,hoch,korn=True,saat=1):
    a[y:y+hoch,x:x+breit]=1
    if korn:
        r=np.random.default_rng(saat)
        for _ in range(int(hoch/MM*6)):
            cx=x+breit+int(r.integers(3,mm(1.2)));cy=y+int(r.integers(0,hoch-4));a[cy:cy+3,cx:cx+3]=1
    return a
def weg(a,li=LINIEN):return scankante.finde(a,li)
class Treffer(unittest.TestCase):
    def test_links_oben_samt_koernern(self):
        a=balken(seite(),30,0,mm(3.5),mm(12));M,K=weg(a)
        self.assertEqual(len(K),1);self.assertFalse(((a>0)&~M)[:mm(12),30:30+mm(3.5)].any())
        self.assertFalse(M[:,200:].any())
    def test_rechts(self):
        a=balken(seite()[:,::-1].copy(),30,2300,mm(3),mm(20))[:,::-1].copy()
        li=[(W-b,W-x,v,q) for x,b,v,q in LINIEN];self.assertEqual(len(weg(a,li)[1]),1)
    def test_unten_quer(self):
        a=seite();a[H-mm(5):H-mm(2),600:1100]=1;r=np.random.default_rng(2)
        for _ in range(300):
            cx=int(r.integers(600,1095));cy=H-mm(5)-int(r.integers(3,mm(1.2)));a[cy:cy+3,cx:cx+3]=1
        self.assertEqual(len(weg(a)[1]),1)
    def test_duenner_strich_ins_blatt_bleibt(self):
        a=balken(seite(),30,100,mm(3.5),mm(20));a[200:204,30:600]=1;M,K=weg(a)
        self.assertEqual(len(K),1);self.assertFalse(M[:,mm(8):].any())
    def test_nur_der_teil_ausserhalb(self):
        a=balken(seite(),30,500,mm(3.5),mm(25));li=[(60+mm(3.5),2150,v,q) for _,_,v,q in LINIEN[:1]]+[LINIEN[1]]
        M,K=weg(a,li);self.assertEqual(len(K),1);self.assertTrue(M[800:850].any())
        # neben dem System geht nur der dicke Kern: Koerner und alles ab 0,4 q vor den Linien bleiben
        self.assertFalse(M[600-3*Q+1:704+3*Q-1,60+mm(3.5)-int(.4*Q):].any());self.assertTrue(M[620:680,40:30+mm(3)].all())
    def test_klammer_neben_dem_fleck_bleibt(self):
        a=balken(seite(),30,560,mm(3.5),mm(14));x=30+mm(3.5)+mm(1.4);a[580:730,x:x+mm(1)]=1;li=[(x+mm(1)+10,2150,v,q) for _,_,v,q in LINIEN]
        M,K=weg(a,li);self.assertEqual(len(K),1);self.assertFalse(M[580:730,x:x+mm(1)].any())
class Gegenbeispiele(unittest.TestCase):
    def bleibt(self,a,li=LINIEN):
        M,K=weg(a,li);self.assertEqual(K,[]);self.assertFalse(M.any())
    def test_glatter_schmuckbalken(self):self.bleibt(balken(seite(),30,100,mm(4),mm(40),korn=False))
    def test_duenner_strich_mit_staub(self):self.bleibt(balken(seite(),30,100,mm(.8),mm(40)))
    def test_grosse_seitenzahl_und_titel(self):
        a=seite().astype(np.uint8);cv2.putText(a,'37',(40,150),cv2.FONT_HERSHEY_SIMPLEX,3,1,14);cv2.putText(a,'TITEL',(700,140),cv2.FONT_HERSHEY_TRIPLEX,4,1,18);self.bleibt(a.astype(np.float32))
    def test_schrift_mit_schleifen_und_koernern(self):
        a=seite();r=np.random.default_rng(3)
        for k in range(4):cv2.ellipse(a,(700+k*75,mm(4)),(30,40),0,0,360,1,22)
        for _ in range(200):
            cx=int(r.integers(670,960));cy=mm(4)+55+int(r.integers(0,12));a[cy:cy+3,cx:cx+3]=1
        self.bleibt(a)
    def test_fleck_tief_im_blatt(self):self.bleibt(balken(seite(),mm(9),100,mm(3.5),mm(20)))
    def test_volle_tinte_fuehrt_ins_blatt(self):
        a=balken(seite(),30,100,mm(3.5),mm(20));a[200:240,30:600]=1;self.bleibt(a)
    def test_im_system(self):self.bleibt(balken(seite(),30,620,mm(3.5),mm(8)),[(40,2150,v,q) for _,_,v,q in LINIEN])
    def test_ohne_notensysteme(self):self.bleibt(balken(np.zeros((H,W),np.float32),30,100,mm(4),mm(30)),[])
    def test_umrahmung(self):
        a=seite();cv2.rectangle(a,(40,40),(W-40,H-40),1,int(2.5*MM));self.bleibt(a)
class Anwenden(unittest.TestCase):
    def test_nimmt_aus_seite_und_fassung(self):
        v=balken(seite(),30,0,mm(3.5),mm(12));g=(255*(1-v)).astype(np.uint8)
        P=types.SimpleNamespace(hintergrund=lambda g:(255-g.astype(np.float32))/255,schwarzrand=lambda i:i)
        L=np.empty((2,4),object)
        for i,l in enumerate(LINIEN):L[i,:]=list(l)
        with tempfile.TemporaryDirectory() as d,mock.patch.dict(sys.modules,{'putzen':P}):
            f=str(pathlib.Path(d)/'s.npz');np.savez(f,orig=g,b=v,roh=v,hohl=v>2,dick=v>2,papier=np.array([],dtype=object),l=L)
            vor,n=scankante.anwenden(f,g.copy());z=dict(np.load(f,allow_pickle=True))
        self.assertEqual(n,1);self.assertEqual(vor[100,60],255);self.assertEqual(z['roh'][100,60],0);self.assertGreater(z['orig'][100,60],200)
        self.assertEqual(z['papier'][0][4],'rand');self.assertLess(vor[600,1000],50)
if __name__=='__main__':unittest.main()
