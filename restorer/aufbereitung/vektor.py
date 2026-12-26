"""Formen als Vektoren, uebrige Zeichen als geglaettete Umrisse -> PDF ohne Stufen"""
import cv2,numpy as np,zlib,bezier
def rest(b,formen,q):
    """was nicht als Form erkannt ist (Schluessel, Text, Vorzeichen ...), ohne die Fransen an den Formen"""
    H,W=b.shape;S=np.zeros((H,W),np.uint8)
    for f in formen:cv2.fillPoly(S,[np.round(k*16).astype(np.int32) for k in f],1,cv2.LINE_8,4)
    r=((b>.3)&(S==0)).astype(np.uint8);k=int(.13*q)|1;nah=cv2.dilate(S,np.ones((2*(k//2)+3,)*2,np.uint8));n,l,st,_=cv2.connectedComponentsWithStats(r,connectivity=4);ges=st[:,4];fern=np.bincount(l[nah==0],minlength=n)
    weg=fern<np.maximum(3,.04*ges);weg[0]=False;x=b.copy();x[weg[l]]=0;blass=(l==0)&(nah>0)&(b<=.3);x[blass]=0
    behalten=((l>0)&~weg[l]).astype(np.uint8);an=cv2.dilate(behalten,np.ones((7,7),np.uint8));x[(S>0)&(an==0)]=0;x[(S>0)&(an>0)]=1
    return x
def umrisse(x,s=1.15):
    """glatte Umrisse bei halber Pixelgroesse"""
    g=cv2.resize((np.clip(x,0,1)*255).astype(np.uint8),None,fx=2,fy=2,interpolation=cv2.INTER_CUBIC);g=cv2.GaussianBlur(g,(0,0),2*s);m=(g>112).astype(np.uint8);K,h=cv2.findContours(m,cv2.RETR_CCOMP,cv2.CHAIN_APPROX_NONE);aus=[]
    if h is None:return aus,m
    kern=np.exp(-np.arange(-6,7)**2/(2*2.2**2));kern/=kern.sum()
    for k in K:
        p=k[:,0].astype(float)
        if len(p)<8:continue
        if len(p)>26:p=np.stack([np.convolve(np.r_[p[-6:,i],p[:,i],p[:6,i]],kern,'valid') for i in(0,1)],1)
        # findContours laeuft durch Pixelmitten: halben Pixel nach aussen
        d=np.roll(p,-1,0)-np.roll(p,1,0);nn=np.stack([d[:,1],-d[:,0]],1)/np.maximum(np.linalg.norm(d,axis=1),1e-6)[:,None];p=p-nn*.5*(1)
        q=cv2.approxPolyDP(p.astype(np.float32)[:,None],.16,True)[:,0]
        if len(q)>2:aus.append((q+.5)/2-.5)
    return aus,m
def bilddaten(v,W,H):
    """kleinste von zwei verlustfreien Packungen: glatt oder als Unterschied zur Zeile darueber"""
    k=b'/Type/XObject/Subtype/Image/Width %d/Height %d/ColorSpace/DeviceGray/BitsPerComponent 4'%(W,H);oben=v.copy();oben[1:]-=v[:-1]
    a=zlib.compress(v.tobytes(),9);b=zlib.compress(np.hstack([np.full((H,1),2,np.uint8),oben]).tobytes(),9)
    if len(b)<len(a):a=b;k+=b'/DecodeParms<</Predictor 15/Colors 1/BitsPerComponent 4/Columns %d>>'%W
    return b'<<'+k+b'/Filter/FlateDecode/Length %d>>stream\n'%len(a)+a+b'\nendstream'
def pdf(datei,seiten,dpi=400):
    """seiten: (H,W,formen,umrisse,blass)"""
    o=[None,None];add=lambda d:(o.append(d),len(o))[1];kids=[];s=72/dpi
    def strom(kopf,d):z=zlib.compress(d,9);return b'<<'+kopf+b'/Filter/FlateDecode/Length %d>>stream\n'%len(z)+z+b'\nendstream'
    for H,W,formen,um,blass in seiten:
        t=[f'{s:.5f} 0 0 {-s:.5f} {s*.5:.4f} {(H-.5)*s:.4f} cm 0 g'];w=bezier.text;res=b''
        if blass is not None and blass.max()>0:
            v=((255-(blass*255).astype(np.uint8))//16).astype(np.uint8);v=np.pad(v,((0,0),(0,W%2)),constant_values=15);v=v[:,::2]<<4|v[:,1::2]      # 16 Graustufen, zwei Pixel je Byte
            im=add(bilddaten(v,W,H));t.append(f'q {W} 0 0 {-H} -.5 {H-.5} cm /B Do Q');res=b'/XObject<</B %d 0 R>>'%im
        t.append('.1 0 0 .1 0 0 cm')                       # Pfade in Zehntelpixeln
        if um:t.append('\n'.join(w(k) for k in um)+' f*')
        for f in formen:t.append(' '.join(w(k) for k in f)+' f*')
        c=add(strom(b'','\n'.join(t).encode()));kids.append(add(b'<</Type/Page/Parent 2 0 R/MediaBox[0 0 %.2f %.2f]/Contents %d 0 R/Resources<<%s>>>>'%(W*s,H*s,c,res)))
    o[0]=b'<</Type/Catalog/Pages 2 0 R>>';o[1]=b'<</Type/Pages/Count %d/Kids[%s]>>'%(len(kids),b' '.join(b'%d 0 R'%k for k in kids));z=b'%PDF-1.5\n%\xe2\xe3\xcf\xd3\n';off=[]
    for i,d in enumerate(o):off.append(len(z));z+=b'%d 0 obj\n'%(i+1)+d+b'\nendobj\n'
    x=len(z);z+=b'xref\n0 %d\n0000000000 65535 f \n'%(len(o)+1)+b''.join(b'%010d 00000 n \n'%a for a in off)+b'trailer<</Size %d/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF'%(len(o)+1,x);open(datei,'wb').write(z);return len(z)
