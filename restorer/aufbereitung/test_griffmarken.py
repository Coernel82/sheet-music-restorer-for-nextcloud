"""Kuenstliche Griffbilder: Marken finden, Verwechslungen ablehnen, Maske und Formen pruefen. Aufruf: python test_griffmarken.py"""
import sys,pathlib,numpy as np,cv2
sys.path.insert(0,str(pathlib.Path(__file__).parent))
import griffmarken as gm
DS,Y,Q=30,120,30.
def gitter(x0):
    """Eintrag wie aus griff.finde: erst 6 Saiten, dann 5 Querlinien"""
    rec=lambda a,b,c,d:np.array([[a,b],[c,b],[c,d],[a,d]],float);S=[x0+i*DS for i in range(6)];B=[Y+2+j*36 for j in range(5)]
    F=[rec(x-2,B[0]-3,x+2,B[-1]+3) for x in S]+[rec(S[0]-2,y-3,S[-1]+2,y+3) for y in B]
    return dict(formen=F,saiten=6,buende=5,sicher=True,sattel=False),S
def zeichne(g,art,x,y,r=10):
    s=8;P=lambda a,b:(int(round(a*s)),int(round(b*s)))
    if art=='o':cv2.circle(g,P(x,y),int(r*s),255,4,cv2.LINE_AA,3)
    elif art=='x':
        for d in(1,-1):cv2.line(g,P(x-r,y-d*r),P(x+r,y+d*r),255,4,cv2.LINE_AA,3)
    elif art=='punkt':cv2.circle(g,P(x,y),int(r*s),255,-1,cv2.LINE_AA,3)
    elif art=='plus':cv2.line(g,P(x-r,y),P(x+r,y),255,4,cv2.LINE_AA,3);cv2.line(g,P(x,y-r),P(x,y+r),255,4,cv2.LINE_AA,3)
    else:cv2.putText(g,art,(int(x-r),int(y+r)),cv2.FONT_HERSHEY_SIMPLEX,r/11,255,3,cv2.LINE_AA)
def seite(belegung,blur=0.):
    """belegung: je Gitter Liste (Saite, Art[, Versatz nach oben])"""
    g=np.zeros((260,len(belegung)*220+60),np.uint8);G=[]      # weiche Kanten zeichnet cv2 nur in 8 Bit
    for n,bel in enumerate(belegung):
        gr,S=gitter(60+n*220);G.append(gr)
        for p in gr['formen']:cv2.fillPoly(g,[np.round(p).astype(np.int32)],255)
        for t in bel:zeichne(g,t[1],S[t[0]],Y-17-(t[2] if len(t)>2 else 0))
    g=g.astype(np.float32)/255;return (cv2.GaussianBlur(g,(0,0),blur) if blur else g),G
def arten(M,G):return sorted((int(round((k['sx']-k['saite']*DS-60)/220)),k['saite'],k['art']) for k in M)
def test_finden():
    bel=[[(0,'x'),(1,'o'),(3,'o'),(5,'o')],[(0,'x'),(1,'x'),(2,'o')],[(2,'o'),(3,'o'),(4,'o')]]
    for blur in(0.,1.5,2.5):
        g,G=seite(bel,blur);M=gm.seite(g,G,Q);soll=sorted((n,s,a) for n,b in enumerate(bel) for s,a in b)
        assert arten(M,G)==soll,(blur,arten(M,G))
        assert len({k['zry'] for k in M if k['art']=='o'})==1 and max(k['zy'] for k in M)-min(k['zy'] for k in M)<1e-6
def test_ablehnen():
    for blur in(0.,1.5):
        g,G=seite([[(0,'punkt'),(1,'plus'),(2,'1'),(3,'3'),(4,'B'),(5,'m')],[(0,'2'),(1,'4'),(2,'F'),(3,'7'),(4,'A'),(5,'E')]],blur)
        assert not gm.seite(g,G,Q),arten(gm.seite(g,G,Q),G)
def test_hoehe_der_seite():
    g,G=seite([[(0,'x'),(1,'o'),(3,'o')],[(2,'o',22)]]);assert all(n==0 for n,_,_ in arten(gm.seite(g,G,Q),G))      # steht deutlich hoeher als alle anderen: Druck
def test_barre_und_schrift():
    g,G=seite([[],[]])
    a=np.zeros(g.shape,np.uint8);cv2.ellipse(a,(135,Y-2),(80,18),0,180,360,255,3,cv2.LINE_AA);cv2.putText(a,'Gsus4',(290,Y-12),cv2.FONT_HERSHEY_SIMPLEX,1.6,255,4,cv2.LINE_AA);g=np.maximum(g,a.astype(np.float32)/255)
    assert not gm.seite(g,G,Q),arten(gm.seite(g,G,Q),G)
def test_unsicheres_gitter():
    g,G=seite([[(0,'x'),(1,'o')]]);G[0]['sicher']=False;assert not gm.seite(g,G,Q)
def test_maske_und_formen():
    bel=[[(0,'x'),(1,'o'),(2,'o')]];g,G=seite(bel);M=gm.seite(g,G,Q);assert len(M)==3
    ganz=np.zeros(g.shape,bool)
    for k in M:
        m=gm.maske(k,Q,g.shape);ganz|=m;assert not m[k['oben']:].any();x=np.nonzero(m)[1];assert x.max()-x.min()<=DS+1
    assert not (g[:Y-4][~ganz[:Y-4]]>.5).any()                        # alte Marken ganz abgedeckt
    F=gm.formen(M,Q);assert [len(f) for f in F]==[1,2,2]
    n=np.zeros(g.shape,np.uint8)
    for f in F:cv2.fillPoly(n,[np.round(p*8).astype(np.int32) for p in f],1,8,3)
    alt=g[:Y-4]>.5;neu=n[:Y-4]>0;assert (alt&neu).sum()/(alt|neu).sum()>.55
    k=M[1];assert not n[int(k['zy']),int(k['zx'])]                    # Ring bleibt innen offen
    assert n[int(M[0]['zy']),int(M[0]['zx'])]                         # Kreuz ist in der Mitte voll
if __name__=='__main__':
    for name,f in list(globals().items()):
        if name.startswith('test_'):f();print('ok',name)
