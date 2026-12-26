"""Violin-, Bass- und Altschluessel: freie Notenschriften (SIL OFL) einpassen. Die Hoehe im System folgt aus der Bedeutung; gezeichnet wird nur, was der Druck deckt."""
import cv2,numpy as np,os,functools
from PIL import Image,ImageDraw,ImageFont
HIER=os.path.dirname(os.path.abspath(__file__));ORT=next((p for p in(os.path.join(HIER,'schriften'),os.path.join(HIER,'..','schriften')) if os.path.isdir(p)),'')
SCHRIFT=('Bravura','Leland','FinaleMaestro','MScore','Gootville')
ZEICHEN=dict(violin=(0xE050,3),bass=(0xE062,1),alt=(0xE05C,2),tenor=(0xE05C,1))   # Codepunkt, Linie des Bezugspunkts
S=20;B0,B1,H0,H1=-1.6,5.6,-2.6,6.8                                    # Feld ab Systemanfang bzw. oberster Linie, in q
@functools.lru_cache(None)
def glyph(schrift,code,T=80):
    """-> Bild (1=Tinte), Bezugspunkt x,y; T Pixel je Linienabstand"""
    F=ImageFont.truetype(os.path.join(ORT,schrift+'.otf'),4*T);x0,y0,x1,y1=F.getbbox(chr(code),anchor='ls');B=Image.new('L',(x1-x0+4,y1-y0+4),0);ImageDraw.Draw(B).text((2-x0,2-y0),chr(code),font=F,fill=255,anchor='ls');return np.asarray(B,np.float32)/255,2-x0,2-y0
@functools.lru_cache(None)
def umrisse(schrift,code):
    """Umrisse in Linienabstaenden um den Bezugspunkt"""
    G,x,y=glyph(schrift,code,240);k,_=cv2.findContours((G>.5).astype(np.uint8),cv2.RETR_CCOMP,cv2.CHAIN_APPROX_NONE);return [cv2.approxPolyDP(c,.7,True)[:,0].astype(np.float32)/240-np.float32([x,y])/240 for c in k if len(c)>12]
def _feld(O,l):
    x0,_,ys,_=l;g=(ys[-1]-ys[0])/4;M=np.float32([[g/S,0,x0+B0*g],[0,g/S,ys[0]+H0*g]]);return cv2.warpAffine(cv2.GaussianBlur(np.minimum(O,1).astype(np.float32),(0,0),max(.4,.35*g/S)),M,(int((B1-B0)*S),int((H1-H0)*S)),flags=cv2.INTER_LINEAR|cv2.WARP_INVERSE_MAP)
def _ohne(F,d):
    """Zeilen auf den Notenlinien ueberbruecken - beim Druck und beim Muster gleich"""
    F=F.copy();r=max(2,int(np.ceil(d/2*S+1)))
    for i in range(5):
        y=int(round((i-H0)*S));a,z=F[y-r-1].copy(),F[y+r+1].copy()
        for j in range(-r,r+1):t=(j+r+1)/(2*r+2);F[y+j]=a*(1-t)+z*t
    return F
@functools.lru_cache(None)
def _muster(schrift,art,gb,d):
    """Muster im Feld bei x=1 q, Linien ueberbrueckt; -> Ausschnitt, Ursprung"""
    g,br=gb;c,li=ZEICHEN[art];G,x,y=glyph(schrift,c);T=80;M=np.float32([[g*br*S/T,0,1.*S-x*g*br*S/T],[0,g*S/T,(li-H0)*S-y*g*S/T]]);F=cv2.warpAffine(G,M,(int((B1-B0)*S),int((H1-H0)*S)),flags=cv2.INTER_AREA);F=cv2.GaussianBlur(F,(0,0),1.1);ys,xs=np.nonzero(F>.05);p=int(.25*S);a,e,o,u=max(0,xs.min()-p),xs.max()+p+1,max(0,ys.min()-p),min(F.shape[0],ys.max()+p+1);return _ohne(F,d)[o:u,a:e],a,o
def _passe(f,schrift,art,g,d,xe=3.2):
    """beste Lage: x frei bis xe, y hoechstens .3 q neben dem Sollplatz -> guete, dx (Bezugspunkt ab Systemanfang in q), dy"""
    m,a,o=_muster(schrift,art,g,d);r=int(.3*S);v=S;W=cv2.copyMakeBorder(f,r,r,v,0,cv2.BORDER_CONSTANT)[o:o+m.shape[0]+2*r,a:a+m.shape[1]+v+int(xe*S)]
    if W.shape[0]<m.shape[0] or W.shape[1]<m.shape[1]:return 0,0,0
    R=cv2.matchTemplate(W,m,cv2.TM_CCOEFF_NORMED);_,g_,_,(x,y)=cv2.minMaxLoc(R);return g_,1.+B0+(x-v)/S,(y-r)/S
GR=tuple((g,b) for g in(.88,.94,1.,1.06) for b in(.92,1.,1.08,1.16,1.24))          # Groesse, zusaetzliche Breite
def finde(O,q,linien,dicke):
    """-> [dict(l,art,schrift,g,guete,x,y,sicher)] je System; x,y Bildpunkt des Bezugspunkts"""
    d=round(float(dicke),2);F=[]
    for l in linien:
        f=_ohne(_feld(O,l),d);y=int(-H0*S);sp=(f[y:y+4*S]>.25).mean(0);r=np.flatnonzero(sp[:int((.9-B0-.2)*S)]>.8)
        if len(r):f[:,:r[-1]+3]=0
        F.append(f)
    A=[];tab={}
    for i,f in enumerate(F):
        for art in ZEICHEN:
            for s in SCHRIFT:
                for g in GR:tab[i,art,s,g]=_passe(f,s,art,g,d)
        w={a:max(tab[i,a,s,g][0] for s in SCHRIFT for g in GR) for a in ZEICHEN};R=sorted(w,key=w.get)[::-1];A.append((R[0],w[R[0]],w[R[0]]-w[R[1]]))
    aus=[]
    for art in ZEICHEN:
        I=[i for i,a in enumerate(A) if a[0]==art and a[1]>.5 and a[2]>.08]
        if not I:continue
        s,g=max(((s,g) for s in SCHRIFT for g in GR),key=lambda k:np.median([tab[i,art,*k][0] for i in I])-.3*abs(k[1][1]-1));md=float(np.median([tab[i,art,s,g][0] for i in I]))
        for i in I:
            w,x,y=tab[i,art,s,g];l=linien[i];h=(l[2][-1]-l[2][0])/4;aus.append(dict(l=i,art=art,schrift=s,g=g,guete=w,x=l[0]+x*h,y=l[2][ZEICHEN[art][1]]+y*h,h=h,sicher=bool(w>.8 or w>.66 and md>.7 and len(I)>=3)))
    return aus
def formen(z):return [p*np.float32([z['g'][0]*z['g'][1],z['g'][0]])*z['h']+np.float32([z['x'],z['y']]) for p in umrisse(z['schrift'],ZEICHEN[z['art']][0])]
def maske(z,q,form,rand=.2):
    m=np.zeros(form,np.uint8);cv2.fillPoly(m,[np.round(f).astype(np.int32) for f in formen(z)],1);r=2*int(round(rand*q))+1;r2=2*int(round(.3*q))+1;A=np.vstack(formen(z));x0,y0=np.maximum(0,A.min(0)-q).astype(int);x1,y1=(A.max(0)+q).astype(int);m[y0:y1,x0:x1]=cv2.dilate(m[y0:y1,x0:x1],cv2.getStructuringElement(2,(r,r)))|cv2.morphologyEx(m[y0:y1,x0:x1],cv2.MORPH_CLOSE,cv2.getStructuringElement(2,(r2,r2)));return m>0
def _eins(k):
    import putzen,time
    cv2.setNumThreads(1);z=np.load(f'roh/{k}.npz',allow_pickle=True);t=time.time();O=putzen.hintergrund(z['orig']);li=[tuple(x) for x in z['l']];q=float(np.median([x[3] for x in li]));G=finde(O,q,li,float(z['d'])/q);R=[]
    for art in ZEICHEN:
        for g in sorted([g for g in G if g['art']==art],key=lambda g:g['guete'])[:4]:
            l=li[g['l']];X,Y=int(l[0]-.5*q),int(l[2][0]-2.4*q);w,h=int(5*q),int(9*q);c=cv2.copyMakeBorder(z['orig'],270,270,270,270,cv2.BORDER_REPLICATE)[Y+270:Y+h+270,X+270:X+w+270];n=np.full((h*4,w*4),255,np.uint8);cv2.fillPoly(n,[np.round((f-[X,Y])*32).astype(np.int32) for f in formen(g)],0,cv2.LINE_AA,3);a,b=cv2.resize(c,(120,216)),cv2.resize(n,(120,216),interpolation=cv2.INTER_AREA);j=np.hstack([cv2.cvtColor(a,8),cv2.merge([a,cv2.min(a,b),b])]);j=cv2.copyMakeBorder(j,16,2,2,2,0,value=(255,)*3);cv2.putText(j,f"{k} {g['schrift'][:5]} {g['guete']:.2f} {'ok' if g['sicher'] else '--'}",(2,12),0,.4,0,1);R.append(j)
    while len(R)<8:R.append(np.full((234,244,3),255,np.uint8))
    return (k,len(li),[(g['art'][0],g['schrift'][:4],g['g'],round(float(g['guete']),2),g['sicher']) for g in G],round(time.time()-t,1)),np.hstack(R[:8])
if __name__=='__main__':
    import sys
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(4) as p:
        A=[]
        for t,a in p.map(_eins,sys.argv[1:]):print(*t,flush=True);A.append(a)
    cv2.imwrite('schl.png',np.vstack(A))
