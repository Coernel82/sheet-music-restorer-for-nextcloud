"""Lautstaerkezeichen (p, pp, mp, mf, f, ff, fp, sfz ...): freie Notenschriften (SIL OFL) einpassen.
Statt ueberall zu korrelieren werden freistehende Tintengruppen ausserhalb der Systeme gesucht und als Ganzes mit dem Zeichen verglichen:
so faellt jedes Wort, jedes beruehrte Zeichen und jeder Teil eines groesseren Gebildes von selbst heraus."""
import cv2,numpy as np,os,functools
from PIL import Image,ImageDraw,ImageFont
HIER=os.path.dirname(os.path.abspath(__file__))
ORT=next((p for p in(os.path.join(HIER,'schriften'),os.path.join(HIER,'..','schriften'),os.path.join(HIER,'..','..','..','restorer','aufbereitung','schriften')) if os.path.isdir(p)),'')
SCHRIFT=('Bravura','Leland','FinaleMaestro','MScore','Gootville')
ZEICHEN={'p':0xE520,'f':0xE522,'pp':0xE52B,'mp':0xE52C,'mf':0xE52D,'ff':0xE52F,'ppp':0xE52A,'fff':0xE530,'fp':0xE534,'fz':0xE535,'sf':0xE536,'sfp':0xE537,'sfz':0xE539,'sffz':0xE53B,'rf':0xE53C,'rfz':0xE53D,'m':0xE521}   # m nur als Gegenprobe
BUCHSTABEN=dict(p=0xE520,m=0xE521,f=0xE522,r=0xE523,s=0xE524,z=0xE525)
S=20                                                                  # Vergleichsraster: Bildpunkte je Linienabstand
def text(schrift,art):return ''.join(chr(BUCHSTABEN[c]) for c in art) if schrift=='MScore' else chr(ZEICHEN[art])   # MScore hat keine fertigen Zeichen
@functools.lru_cache(None)
def glyph(schrift,art,T=80):
    """-> Bild (1=Tinte, auf die Tinte beschnitten), Bezugspunkt x,y darin; T Pixel je Linienabstand"""
    F=ImageFont.truetype(os.path.join(ORT,schrift+'.otf'),4*T);c=text(schrift,art);x0,y0,x1,y1=F.getbbox(c,anchor='ls');B=Image.new('L',(x1-x0+4*T,y1-y0+2*T),0);ImageDraw.Draw(B).text((2*T-x0,T-y0),c,font=F,fill=255,anchor='ls')
    a,b,e,u=B.point(lambda v:255 if v>127 else 0).getbbox();return np.asarray(B.crop((a,b,e,u)),np.float32)/255,2*T-x0-a,T-y0-b
@functools.lru_cache(None)
def umrisse(schrift,art):
    """Umrisse in Linienabstaenden um den Bezugspunkt"""
    G,x,y=glyph(schrift,art,240);k,_=cv2.findContours(np.pad((G>.5).astype(np.uint8),2),cv2.RETR_CCOMP,cv2.CHAIN_APPROX_NONE);return [cv2.approxPolyDP(c,.7,True)[:,0].astype(np.float32)/240-np.float32([x+2,y+2])/240 for c in k if len(c)>12]
def formen(z):return [p*np.float32([z['g'][0]*z['g'][1],z['g'][0]])*z['h']+np.float32([z['x'],z['y']]) for p in umrisse(z['schrift'],z['art'])]
def maske(z,q,form,rand=.18):
    """Flaeche, die beim Einsetzen aus dem Rest geloescht wird: Zeichen samt ausgefranstem Saum"""
    m=np.zeros(form,np.uint8);P=formen(z);cv2.fillPoly(m,[np.round(f*16).astype(np.int32) for f in P],1,8,4);r=max(1,int(round(rand*q)));A=np.vstack(P);x0,y0=np.maximum(0,A.min(0)-q).astype(int);x1,y1=(A.max(0)+q).astype(int)
    m[y0:y1,x0:x1]=cv2.dilate(m[y0:y1,x0:x1],cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(2*r+1,2*r+1)));return m>0
def _ell(r):return cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(2*r+1,2*r+1))
def _gruppen(T,linien):
    """freie Tintengruppen ausserhalb der Systeme -> [(q, x0,y0,x1,y1, Maske der Gruppe im Kasten)]"""
    H,W=T.shape;q=float(np.median([(l[2][-1]-l[2][0])/4 for l in linien]));A=T.copy();zone=np.zeros((H,W),np.uint8)
    for x0,x1,ys,_ in linien:                                        # Systeme selbst leeren; gesucht wird bis 9 Abstaende daneben
        a,b=max(0,int(x0-3*q)),min(W,int(x1+3*q));zone[max(0,int(ys[0]-9*q)):int(ys[-1]+9*q),a:b]=1
    for x0,x1,ys,_ in linien:
        A[max(0,int(ys[0]-.2*q)):int(ys[-1]+.2*q)+1,max(0,int(x0-q)):int(x1+q)]=0
    n,lab,st,_=cv2.connectedComponentsWithStats(A,connectivity=8)
    weg=st[:,4]<.025*q*q;weg[0]=True;A[weg[lab]]=0                    # Staub
    r=max(1,int(round(.13*q)));n,gl,gs,_=cv2.connectedComponentsWithStats(cv2.dilate(A,_ell(r)),connectivity=8);gl=gl*A
    aus=[]
    for i in range(1,n):
        x,y,w,h,_=gs[i]
        if w<.9*q or h<1.*q or w>9*q or h>4.5*q:continue
        m=(gl[y:y+h,x:x+w]==i).astype(np.uint8);ys_,xs=np.nonzero(m)
        if not len(xs):continue
        x0,y0,x1,y1=x+xs.min(),y+ys_.min(),x+xs.max()+1,y+ys_.max()+1
        if not(.8*q<=x1-x0<=8.5*q and .9*q<=y1-y0<=3.9*q) or not zone[(y0+y1)//2,(x0+x1)//2]:continue
        aus.append((q,int(x0),int(y0),int(x1),int(y1),m[y0-y:y1-y,x0-x:x1-x]))
    return aus,A,q
def _nachbarn(A,T,g,linien):
    """-> (Fremdtinte links/rechts innerhalb .6 q und innerhalb .4 q je Zeichenflaeche, rand: Gruppe geht in ein geleertes System weiter)"""
    q,x0,y0,x1,y1,m=g;H,W=A.shape;h=y1-y0;u,o=y0+int(.2*h),y1-int(.2*h);k=max(1,int(round(.13*q)));E=cv2.dilate(np.pad(m,k),_ell(k))[k:-k,k:-k]
    def fremd(w):
        l,r=max(0,x0-int(w*q)),min(W,x1+int(w*q));V=A[u:o,l:r].copy();n=np.zeros((o-u,r-l),np.uint8);n[:,x0-l:x1-l]=E[u-y0:o-y0];V[n>0]=0;return float(V.sum())/max(1.,float(m.sum()))
    rand=0
    for a_,b_,ys,_ in linien:
        if b_+q<x0 or a_-q>x1:continue
        # erste geleerte Zeile unter bzw. ueber der Gruppe: steht dort Tinte unter der Gruppenkante, haengt das Zeichen am System
        for zeile,kante,buendig in((int(ys[0]-.2*q),m[-1],y1==int(ys[0]-.2*q)),(int(ys[-1]+.2*q),m[0],y0==int(ys[-1]+.2*q)+1)):
            if buendig and 0<=zeile<H and (T[zeile,x0:x1]&cv2.dilate(kante.reshape(1,-1),np.ones((1,3),np.uint8))[0]).any():rand=1
    return fremd(.6),fremd(.4),rand
@functools.lru_cache(maxsize=6000)
def _muster(schrift,art,w,h):
    """Zeichen auf genau w x h Vergleichspunkte"""
    G=glyph(schrift,art)[0];p=4;F=cv2.resize(G,(w,h),interpolation=cv2.INTER_AREA);return cv2.GaussianBlur(np.pad(F,p),(0,0),.8)[p-1:p+h+1,p-1:p+w+1]
def _masse(schrift,art):G=glyph(schrift,art)[0];return G.shape[1]/80,G.shape[0]/80          # Breite, Hoehe in q
def _vergleich(V,B,schrift,art,w,h,R=6):
    """Zeichen (w x h) im Feld V (Gruppe mit Rand R) -> (guete, deck, rein, dx, dy): deck = Zeichen ist bedruckt, rein = Druck liegt im Zeichen"""
    M=_muster(schrift,art,w,h)
    if M.shape[0]>V.shape[0] or M.shape[1]>V.shape[1]:return (0.,0.,0.,0,0)
    E=cv2.matchTemplate(V,M,cv2.TM_CCOEFF_NORMED);_,g,_,(u,v)=cv2.minMaxLoc(E)
    Z=np.zeros(V.shape,np.uint8);Z[v:v+M.shape[0],u:u+M.shape[1]]=M>.5;k=_ell(2);dZ=cv2.dilate(Z,k);dB=cv2.dilate(B,k)
    deck=float(dB[Z>0].mean()) if Z.any() else 0.;rein=float(dZ[B>0].mean()) if B.any() else 0.
    return float(g),deck,rein,u+1-R,v+1-R
def _feld(O,g,R=6):
    q,x0,y0,x1,y1,m=g;s=S/q;p=int(np.ceil((R+2)/s));H,W=O.shape;X0,Y0=x0-p,y0-p
    C=np.zeros((y1-y0+2*p,x1-x0+2*p),np.float32);k=max(1,int(round(.1*q)));E=cv2.dilate(np.pad(m,p),_ell(k))
    a,b,c,d=max(0,Y0),min(H,y1+p),max(0,X0),min(W,x1+p);C[a-Y0:b-Y0,c-X0:d-X0]=O[a:b,c:d];C*=E     # nur die Gruppe, Nachbarn zaehlen getrennt
    w,h=int(round((x1-x0)*s)),int(round((y1-y0)*s));M=np.float32([[s,0,R-p*s],[0,s,R-p*s]]);V=cv2.warpAffine(cv2.GaussianBlur(C,(0,0),max(.4,.4/s)),M,(w+2*R,h+2*R),flags=cv2.INTER_LINEAR)
    # eigene Schwelle: blasser Druck wird an seiner Staerke gemessen
    st=float(np.percentile(V[V>.15],80)) if (V>.15).any() else 1.;return V,(V>max(.2,.45*st)).astype(np.uint8),w,h
def _passe(V,B,w,h,schrift,art,groesse=None,breit=(.88,1.15)):
    """beste Groesse dieses Zeichens fuer die Gruppe -> dict oder None; die Hoehe gibt die Groesse, die Breite folgt daraus"""
    bw,bh=_masse(schrift,art);gr=h/S/bh;br=w/S/bw/gr
    if not(.72<=gr<=1.4 and breit[0]-.04<=br<=breit[1]+.04):return None
    if groesse and not .9<=gr/groesse<=1.1:return None
    best=None
    for dw,dh in((0,0),(-1,0),(1,0),(0,-1),(0,1),(-2,-1),(2,1),(-1,-1),(1,1)):
        ww,hh=w+dw,h+dh;r=_vergleich(V,B,schrift,art,ww,hh)
        if best is None or r[0]>best[0][0]:best=(r,ww,hh)
    (g,deck,rein,dx,dy),ww,hh=best;gr=hh/S/bh;br=ww/S/bw/gr
    return dict(art=art,schrift=schrift,g=(gr,br),guete=g,deck=deck,rein=rein,dx=dx,dy=dy)
def _wert(c):return c['guete']-.5*(2-c['deck']-c['rein'])
def finde(O,q,linien,dicke,alle=False):
    """-> [dict(art,schrift,g,guete,x,y,h,sicher,deck,rein,nah,rand,abstand)]; x,y Bildpunkt des Bezugspunkts (Grundlinie links), g=(Groesse,Breite).
    alle=True: auch verworfene Fundstellen (zum Messen)"""
    if not linien:return []
    O=np.minimum(O,1).astype(np.float32);T=(O>.3).astype(np.uint8);G,A,q=_gruppen(T,linien);K=[]
    for gr_ in G:
        nah,dicht,rand=_nachbarn(A,T,gr_,linien)
        if dicht>.25 and not alle:continue
        V,B,w,h=_feld(O,gr_);C=[c for s in SCHRIFT for a in ZEICHEN for c in[_passe(V,B,w,h,s,a)] if c]
        if C and max(c['guete'] for c in C)>.5:K.append((gr_,V,B,w,h,C,nah,rand,dicht))
    # Schrift und Groesse der Seite: die Schrift, die die klarsten Stellen zusammen am besten erklaert
    klar=sorted((k for k in K if k[6]<=.05 and not k[7]),key=lambda k:-max(map(_wert,k[5])))
    klar=[k for k in klar if max(map(_wert,k[5]))>.66][:12];schrift=groesse=None
    if klar:
        def summe(s):return np.mean([max([_wert(c) for c in k[5] if c['schrift']==s],default=0.) for k in klar])
        schrift=max(SCHRIFT,key=summe);groesse=float(np.median([max((c for c in k[5] if c['schrift']==schrift),key=_wert,default=max(k[5],key=_wert))['g'][0] for k in klar]))
    aus=[]
    for gr_,V,B,w,h,C,nah,rand,dicht in K:
        q_,x0,y0,x1,y1,_=gr_
        E=[c for c in C if schrift is None or c['schrift']==schrift] or C;best=max(E,key=_wert)
        andere=max((_wert(c) for c in C if c['art']!=best['art']),default=0.)        # zweitbeste Art in irgendeiner Schrift
        eigen=max((_wert(c) for c in E if c['art']!=best['art']),default=0.)
        z=dict(best);s=S/q_;gx,gy=z['g'];G_,ux,uy=glyph(z['schrift'],z['art'])
        z['x']=x0+z.pop('dx')/s+ux/80*gx*gy*q_;z['y']=y0+z.pop('dy')/s+uy/80*gx*q_;z['h']=q_
        z.update(nah=nah,dicht=dicht,rand=rand,abstand=_wert(best)-eigen,abstand2=_wert(best)-andere,kasten=(x0,y0,x1,y1),seite=len(klar),mass=gx/groesse if groesse else 1.)
        z['sicher']=_sicher(z);aus.append(z)
    return [z for z in aus if alle or z['sicher']]
def _sicher(z):
    a=z['art']
    # ein einzelner Buchstabe braucht Wortabstand (.6 q); zusammengesetzte Zeichen wie mf kommen in keinem Wort vor, ihnen genuegen .4 q ("mf a tempo")
    nah=z['nah'] if len(a)==1 or z['guete']<.84 else z['dicht']
    if a=='m' or z['rand'] or nah>.02 or not .9<=z['mass']<=1.1:return False
    if z['deck']<.9 or z['rein']<.9 or z['abstand']<.05:return False
    s=.85 if z['seite']>=3 else .86                                     # ohne weitere Zeichen ist die Schrift der Seite nicht belegt
    if len(a)==1:s+=.02                                                # ein einzelner Buchstabe gleicht am ehesten Text oder Note
    return bool(z['guete']>=s)
