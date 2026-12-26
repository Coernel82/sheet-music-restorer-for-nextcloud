"""Taktangaben (2/4, 3/4, 6/8, 12/8 ...): Ziffernpaare im System suchen. Sie bleiben Druck; ihre Rundungen sind keine hohlen Notenkoepfe."""
import cv2,numpy as np,functools
import schluessel as S
T=S.S                                                                 # Pixel je Linienabstand im Feld
OBEN,UNTEN=range(2,10),(2,4,8)
@functools.lru_cache(None)
def _muster(ziffer,d,f,br):
    G,x,y=S.glyph('Bravura',0xE080+ziffer);k=f*T/80;w=int(G.shape[1]*k*br)+7;M=np.float32([[k*br,0,3],[0,k,T-y*k+3]])      # Bezugspunkt = Mitte der Ziffer
    F=cv2.warpAffine(G,M,(w,2*T+7),flags=cv2.INTER_AREA);return _bruecke(F,(3,T+3,2*T+3),d)
def _bruecke(F,ys,d):
    """Zeilen auf den Notenlinien ueberbruecken, beim Druck und beim Muster gleich"""
    F=F.copy();r=max(2,int(np.ceil(d/2*T+1)))
    for y in ys:
        a,z=F[max(0,y-r-1)].copy(),F[min(len(F)-1,y+r+1)].copy()
        for j in range(-r,r+1):
            if 0<=y+j<len(F):t=(j+r+1)/(2*r+2);F[y+j]=a*(1-t)+z*t
    return F
def finde(O,q,linien,dicke,schwelle=.62):
    """-> [dict(x0,x1,y0,y1,guete,text)] in Bildpunkten"""
    d=round(float(dicke),2);aus=[]
    for a,z,ys,_ in linien:
        g=(ys[-1]-ys[0])/4;f=T/g;B=int((z-a)*f)+2*T;M=np.float32([[1/f,0,a-T/f],[0,1/f,ys[0]-(T+3)/f]]);F=cv2.warpAffine(cv2.GaussianBlur(np.minimum(O,1).astype(np.float32),(0,0),max(.4,.35/f)),M,(B,6*T+7),flags=cv2.INTER_LINEAR|cv2.WARP_INVERSE_MAP)
        F=_bruecke(F,[T+3+i*T for i in range(5)],d);r=int(.2*T);best={}
        for teil,o,Z in(('o',T,OBEN),('u',3*T,UNTEN)):
            f_=F[max(0,o-r):o+2*T+7+r];R=np.full(B,-1.,np.float32);W=np.zeros(B,int)
            for n in Z:
                for gr in(.96,1.05):
                    for br in(.9,1.,1.12):
                        m=_muster(n,d,gr,br)
                        if m.shape[1]>=B:continue
                        v=cv2.matchTemplate(f_,m,cv2.TM_CCOEFF_NORMED);v[cv2.matchTemplate(f_,m,cv2.TM_CCORR)<.6*float((m*m).sum())]=-1;v=v.max(0);h=m.shape[1]//2;x=np.arange(len(v))+h;b=v>R[x];R[x[b]]=v[b];W[x[b]]=n
            best[teil]=(R,W)
        (Ro,Wo),(Ru,Wu)=best['o'],best['u'];Rm=cv2.dilate(Ro[None],np.ones((1,int(.9*T)|1)))[0];v=np.where((Rm>schwelle)&(Ru>schwelle),Rm+Ru,0)      # Zaehler darf etwas versetzt sein (12/8)
        while v.max()>0:
            x=int(v.argmax());n=int(.45*T);lo=max(0,x-n);xo=lo+int(Ro[lo:x+n+1].argmax());v[max(0,x-2*T):x+2*T]=0;b=1.75 if abs(xo-x)>.3*T else 1.05
            aus.append(dict(x0=a+(x/T-1-b)*g,x1=a+(x/T-1+b)*g,y0=ys[0]-.25*g,y1=ys[-1]+.25*g,guete=round(float(min(Rm[x],Ru[x])),2),text=f'{Wo[xo]}/{Wu[x]}'))
    # ein Paar steht in mehreren Systemen untereinander: Einzelfunde brauchen eine hoehere Guete
    return [t for t in aus if t['guete']>.74 or any(o is not t and abs(o['x0']-t['x0'])<q and o['text']==t['text'] and abs(o['y0']-t['y0'])<30*q for o in aus)]
# ---- eindeutige Taktangaben aus der passenden Notenschrift ----
GROESSE=(.88,.94,1.,1.06);BREITE=(.85,.93,1.,1.08,1.18)
@functools.lru_cache(None)
def _form(schrift,ziffer,d,f,br):
    G,x,y=S.glyph(schrift,0xE080+ziffer);k=f*T/80;w=int(G.shape[1]*k*br)+7;M=np.float32([[k*br,0,3],[0,k,T-y*k+3]])
    return _bruecke(cv2.warpAffine(G,M,(w,2*T+7),flags=cv2.INTER_AREA),(3,T+3,2*T+3),d),x*k*br+3          # Bild, Bezugspunkt
def einpassen(O,q,linien,dicke,funde):
    """ergaenzt jeden Fund um sicher und teile=[(ziffer,schrift,g,br,x,y,h)]. Untereinander stehende Angaben sind gleich und werden gemeinsam gelesen;
    eine Schrift und Groesse gilt fuer die ganze Seite. Sicher heisst: Form passt gut, keine andere Ziffer kommt nahe, daneben steht keine zweite Ziffer (12/8)."""
    d=round(float(dicke),2);r=int(.2*T);V=[]
    for t in funde:
        t['sicher']=False;t['teile']=[];l=min(linien,key=lambda l:abs(l[2][0]-t['y0']-.25*q)+(0 if l[0]-q<t['x0']<l[1]+q else 1e6));ys=l[2];g=(ys[-1]-ys[0])/4;f=T/g;m=(t['x0']+t['x1'])/2;B=int(5*T);x_=m-2.5*g
        F=cv2.warpAffine(cv2.GaussianBlur(np.minimum(O,1).astype(np.float32),(0,0),max(.4,.35/f)),np.float32([[g/T,0,x_],[0,g/T,ys[0]-(T+3)*g/T]]),(B,6*T+7),flags=cv2.INTER_LINEAR|cv2.WARP_INVERSE_MAP);F=_bruecke(F,[T+3+i*T for i in range(5)],d);w={}
        for teil,o,Z in((0,T,OBEN),(1,3*T,UNTEN)):
            f_=F[max(0,o-r):o+2*T+7+r]
            for s in S.SCHRIFT:
                for n in Z:
                    for gr in GROESSE:
                        for br in BREITE:
                            M,bx=_form(s,n,d,gr,br);h=M.shape[1]/2;v=cv2.matchTemplate(f_,M,cv2.TM_CCOEFF_NORMED);a=max(0,int(2.5*T-.6*T-h));v=v[:,a:int(2.5*T+.6*T-h)]
                            if not v.size:continue
                            _,gu,_,(x,y)=cv2.minMaxLoc(v);w[teil,s,n,gr,br]=(gu,x_+(x+a+bx)*g/T,ys[1 if not teil else 3]+(y-min(o,r))*g/T)
        V.append((t,w,g,F,x_))
    if not V:return funde
    G=[]                                                             # Gruppen: gleiche Stelle in den Zeilen eines Systems
    for i,(t,*_) in enumerate(V):
        for h in G:
            if any(abs(V[j][0]['x0']-t['x0'])<.8*q and abs(V[j][0]['y0']-t['y0'])<22*q for j in h):h.append(i);break
        else:G.append([i])
    def wahl(h,s,gr,br):
        """beste und zweitbeste Ziffer oben und unten, gemittelt ueber die Gruppe"""
        aus=[]
        for teil,Z in((0,OBEN),(1,UNTEN)):
            p={n:float(np.mean([V[i][1].get((teil,s,n,gr,br),(0,))[0] for i in h])) for n in Z};R=sorted(p,key=p.get)[::-1];aus.append((R[0],p[R[0]],p[R[0]]-p[R[1]]))
        return aus
    K=[(s,gr,br) for s in S.SCHRIFT for gr in GROESSE for br in BREITE];s,gr,br=max(K,key=lambda k:np.mean([a[1] for h in G for a in wahl(h,*k)])-.1*abs(k[2]-1))
    for h in G:
        (n0,g0,a0),(n1,g1,a1)=wahl(h,s,gr,br);ok=min(g0,g1)>.76 and min(a0,a1)>.07
        for i in h:
            t,w,g,F,x_=V[i];P=[(n,s,gr,br,*w[teil,s,n,gr,br][1:],g) for teil,n in((0,n0),(1,n1))];t['passt']=[round(v,2) for v in(g0,a0,g1,a1)];e=min(w[0,s,n0,gr,br][0],w[1,s,n1,gr,br][0])
            z=np.zeros(F.shape,np.uint8)
            for p in P:cv2.fillPoly(z,[np.round((k-np.float32([x_,0]))*T/g).astype(np.int32)+np.int32([0,round((T+3)-0)]) for k in _umriss(p,0,(p[5]-t['y0']-.25*g))],1)
            zo=np.nonzero(z[:3*T+3].any(0))[0];neben=False               # zweistelliger Zaehler: links dicht daneben Tinte, aber nur in der oberen Haelfte
            if len(zo):
                sp=slice(max(0,zo[0]-int(.75*T)),max(1,zo[0]-int(.12*T)));neben=bool(((F[T+3:3*T+3,sp]>.4).mean(0)>.6).any() and not ((F[3*T+3:5*T+3,sp]>.4).mean(0)>.35).any())
            t['teile']=P;t['text']=f'{n0}/{n1}';t['sicher']=bool(ok and e>.68 and not neben and abs(P[0][4]-P[1][4])<.3*g)
    return funde
def _umriss(p,x0=None,y=None):
    n,s,gr,br,x,y_,h=p;return [k*np.float32([gr*br,gr])*h+np.float32([x,y_ if y is None else y]) for k in S.umrisse(s,0xE080+n)]
def formen(t):return [k for p in t['teile'] for k in _umriss(p)]
def maske(t,q,form,rand=.3):
    m=np.zeros(form,np.uint8);cv2.fillPoly(m,[np.round(k).astype(np.int32) for k in formen(t)],1);r=2*int(round(rand*q))+1;return cv2.dilate(m,cv2.getStructuringElement(2,(r,r)))>0
if __name__=='__main__':
    import sys,putzen,time
    A=[]
    for a in sys.argv[1:]:
        z=np.load(a,allow_pickle=True);O=putzen.hintergrund(z['orig']);li=[tuple(v) for v in z['l']];q=float(np.median([v[3] for v in li]));t0=time.time();E=einpassen(O,q,li,float(z['d'])/q,finde(O,q,li,float(z['d'])/q));print(a[-12:-4],round(time.time()-t0,1),[(t['text'],t['passt'],t['sicher'],t['teile'][0][1][:5],t['teile'][0][2:4]) for t in E])
        for t in E[:3]:
            x0,y0=max(0,int(t['x0']-1.5*q)),max(0,int(t['y0']-1*q));c=z['orig'][y0:y0+int(6.5*q),x0:x0+int(6*q)];n=np.full((c.shape[0]*4,c.shape[1]*4),255,np.uint8);cv2.fillPoly(n,[np.round((k-[x0,y0])*32).astype(np.int32) for k in formen(t)],0,cv2.LINE_AA,3)
            b=[cv2.copyMakeBorder(cv2.resize(v,(200,216)),2,2,2,2,0) for v in(c,n)]
            if not t['sicher']:b[1][:8]=120
            A.append(np.vstack(b))
    while len(A)%9:A.append(A[0]*0)
    cv2.imwrite('ziff.png',np.vstack([np.hstack(A[i:i+9]) for i in range(0,len(A),9)]))
