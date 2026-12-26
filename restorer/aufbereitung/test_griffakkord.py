"""Kunstbilder: Gitter mit Barre-Bogen, blasser Punkt mit und ohne Akkordname, Namensformen. Lauf: python test_griffakkord.py"""
import sys,pathlib,numpy as np,cv2
from PIL import Image,ImageDraw,ImageFont
H=pathlib.Path(__file__).resolve().parent;sys.path.insert(0,str(H))
import griffakkord as GA
Q=24.;S=[60+18*i for i in range(6)];B=[100+21*i for i in range(5)]
def seite(punkte,bogen=None,name=None,sattel=True,blass=()):
    """punkte: [(saite, bund ab 1)], bogen: (bund, saite_von, saite_bis), blass: Punkte mit halber Schwaerze"""
    g=np.zeros((260,240),np.float32);ell=lambda i,r,v:cv2.circle(g,(S[i]*8,int((B[r-1]+B[r])*4)),6*8,v,-1,cv2.LINE_AA,3)
    for x in S:cv2.rectangle(g,(x-1,B[0]),(x+1,B[-1]),1.,-1)
    for y in B:cv2.rectangle(g,(S[0]-1,y-1),(S[-1]+1,y+1),1.,-1)
    if sattel:cv2.rectangle(g,(S[0]-1,B[0]-6),(S[-1]+1,B[0]),1.,-1)
    for p in punkte:ell(*p,1.)
    for p in blass:ell(*p,.68)
    if bogen:
        r,a,b=bogen;x=np.linspace(S[a],S[b],60);y=B[r-1]-4-11*np.sin(np.linspace(0,np.pi,60))
        cv2.polylines(g,[np.stack([x,y],1).astype(np.int32)],False,1.,2,cv2.LINE_AA)
    if name:
        t_=Image.new('L',(g.shape[1],g.shape[0]),0);ImageDraw.Draw(t_).text((S[1],B[0]-24),name,font=ImageFont.truetype('C:/Windows/Fonts/timesbd.ttf',34),fill=255,anchor='ls')
        g=np.maximum(g,np.asarray(t_,np.float32)/255)
    return np.clip(cv2.GaussianBlur(g,(0,0),.7),0,1)
A=dict(kasten=(S[0]-6,B[0]-8,S[-1]+7,B[-1]+7))
def pr(g):return GA.pruefen(g,Q,A)
def punkte_in(r):return r['muster']

def test_namen():
    for t,soll in(('F#m7',(6,{6,9,1,4},None)),('Bbmaj7',(10,{10,2,5,9},None)),('B♭M7',(10,{10,2,5,9},None)),('C#dim',(1,{1,4,7},None)),('D/F#',(2,{2,6,9},6)),
                  ('Hm',(11,{11,2,6},None)),('G(add9)',(7,{7,11,2,9},None)),('C6/9',(0,{0,4,7,9,2},None)),('E-',(4,{4,7,11},None)),('Asus4',(9,{9,2,4},None))):
        k=GA.akkord(t);assert k and (k[0],set(k[1]),k[2])==soll,(t,k)
    for t in('Intro','the','Coda','4fr'):assert GA.akkord(t) is None,t
def test_bibliothek():
    r={p for p,_ in GA.bibgriffe(GA.akkord('C'),1,4)};assert (0,3,2,0,1,0) in r
def test_klar():
    r=pr(seite([(1,3),(2,2),(4,1)]));assert r['sicher'] and r['muster']==(0,3,2,0,1,0),r['grund']
    assert len(r['formen'])==6+5+1+3
def test_bogen():
    r=pr(seite([(0,1),(1,3),(2,3),(3,2),(4,1),(5,1)],bogen=(1,0,5),sattel=False))
    assert r['sicher'] and r['muster']==(1,3,3,2,1,1),r['grund']
    assert len(r['formen'])==6+5+6+1
def test_blass_mit_name():
    r=pr(seite([(1,3),(4,1)],blass=[(2,2)],name='C'));assert r['sicher'] and r['muster']==(0,3,2,0,1,0) and r['grund'].startswith('Akkord'),r['grund']
def test_blass_ohne_name():
    r=pr(seite([(1,3),(4,1)],blass=[(2,2)]));assert not r['sicher'],r['grund']
def test_name_widerspricht():
    r=pr(seite([(1,3),(4,1)],blass=[(2,2)],name='E'));assert not r['sicher'],r['grund']
def test_fremde_tinte():
    g=seite([(1,3),(2,2),(4,1)]);cv2.line(g,(S[0],B[1]+3),(S[-1],B[3]-3),1.,3)
    assert not pr(g)['sicher']
def test_maske():
    r=pr(seite([(1,3),(2,2),(4,1)],name='C'));m=GA.maske(None,(260,240),Q,r['kaesten']);assert m[B[2],S[2]] and not m[:B[0]-9].any()

if __name__=='__main__':
    n=0
    for k,f in list(globals().items()):
        if k.startswith('test_'):f();n+=1;print('ok',k)
    print(n,'Tests')
