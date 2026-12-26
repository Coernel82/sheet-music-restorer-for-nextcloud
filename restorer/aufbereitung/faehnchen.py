"""Faehnchen einzelner Achtel-, Sechzehntel- und Zweiunddreissigstelnoten: freie Notenschriften (SIL OFL) einpassen.
Gemessen wird nur rechts vom Hals im Rahmen (u nach rechts ab linker Halskante, v ab Halsende zum Kopf hin, in q);
'ab' wird dazu senkrecht gespiegelt. Im Zweifel bleibt das Druckbild: eine falsche Zahl an Faehnchen aendert den Rhythmus."""
import cv2,numpy as np,os,functools
from PIL import Image,ImageDraw,ImageFont
HIER=os.path.dirname(os.path.abspath(__file__))
ORT=next((p for p in(os.path.join(HIER,'schriften'),os.path.join(HIER,'..','schriften'),os.path.join(HIER,'..','..','..','restorer','aufbereitung','schriften')) if os.path.isdir(p)),'')
SCHRIFT=('Bravura','Leland','FinaleMaestro','MScore','Gootville')
ZEICHEN={('achtel','auf'):0xE240,('achtel','ab'):0xE241,('sechzehntel','auf'):0xE242,('sechzehntel','ab'):0xE243,('zweiunddreissigstel','auf'):0xE244,('zweiunddreissigstel','ab'):0xE245}
ART=('achtel','sechzehntel','zweiunddreissigstel')
S=20;U0,U1,V0,V1=-1.2,2.4,-1.6,4.4                                   # Rahmen in q
GR=tuple((g,b) for g in(.86,.93,1.,1.08) for b in(.86,1.,1.14))      # Groesse, zusaetzliche Breite
KLEIN=tuple((g,b) for g in(.6,.66,.74) for b in(.9,1.05))            # Stichnoten: rund zwei Drittel

@functools.lru_cache(None)
def glyph(schrift,code,T=80):
    """-> Bild (1=Tinte), Bezugspunkt x, Halsende y (aeusserste Tinte im Halsstreifen: bei 32teln liegt es jenseits des Bezugspunkts)"""
    F=ImageFont.truetype(os.path.join(ORT,schrift+'.otf'),4*T);x0,y0,x1,y1=F.getbbox(chr(code),anchor='ls');B=Image.new('L',(x1-x0+4,y1-y0+4),0);ImageDraw.Draw(B).text((2-x0,2-y0),chr(code),font=F,fill=255,anchor='ls')
    G=np.asarray(B,np.float32)/255;ys=np.flatnonzero((G[:,2-x0:2-x0+int(.12*T)]>.5).any(1));auf=not code&1
    return G,2-x0,float(ys[0] if auf else ys[-1]+1)
@functools.lru_cache(None)
def umrisse(schrift,code):
    """Umrisse in q um (linke Halskante, Halsende)"""
    G,x,y=glyph(schrift,code,240);k,_=cv2.findContours((G>.5).astype(np.uint8),cv2.RETR_CCOMP,cv2.CHAIN_APPROX_NONE);return [(cv2.approxPolyDP(c,.7,True)[:,0].astype(np.float32)-np.float32([x,y]))/240 for c in k if len(c)>12]
def _punkte(schrift,art,ri,gb):
    """Umrisse im Messrahmen (Pixel)"""
    g,br=gb;s=1 if ri=='auf' else -1
    return [(p*np.float32([g*br,s*g])-np.float32([U0,V0]))*S for p in umrisse(schrift,ZEICHEN[art,ri])]
@functools.lru_cache(maxsize=2000)
def _form(schrift,art,ri,gb):
    """-> Flaeche im Messrahmen (0..1)"""
    H,W=int((V1-V0)*S),int((U1-U0)*S);M=np.zeros((H*4,W*4),np.uint8);cv2.fillPoly(M,[np.round((p+.5)*4*16-8).astype(np.int32) for p in _punkte(schrift,art,ri,gb)],255,8,4)
    return cv2.resize(M,(W,H),interpolation=cv2.INTER_AREA).astype(np.float32)/255

@functools.lru_cache(maxsize=2000)
def _weich(schrift,art,ri,gb):return cv2.GaussianBlur(_form(schrift,art,ri,gb),(0,0),.7)
def _rahmen(O,q,linien,d,h):
    """Ausschnitt um das Halsende -> Bild, Linienzeilen"""
    x,yo,yu,ri=h[:4];s=1 if ri=='auf' else -1;ws=_breite(O,q,h);end=_ende(O,q,h,ws);xl=x-ws*q/2
    # warpAffine: Zielpixel -> Quellpixel
    M=np.float32([[q/S,0,xl+U0*q],[0,s*q/S,end+s*V0*q]]);F=cv2.warpAffine(O,M,(int((U1-U0)*S),int((V1-V0)*S)),flags=cv2.INTER_LINEAR|cv2.WARP_INVERSE_MAP)
    L=[]
    for x0,x1,ys,_ in linien:
        if x0-q<x<x1+q:L+=[(s*(v-end)/q-V0)*S for v in ys]
    return F,tuple(int(round(v)) for v in L if -3<v<F.shape[0]+3),ws,xl,end
def _breite(O,q,h):
    """Halsstaerke in q: haeufige Laufbreite ueber die Halsmitte"""
    x,yo,yu=h[:3];H,W=O.shape;r=int(.4*q);b=[]
    for y in np.linspace(yo+.3*(yu-yo),yo+.7*(yu-yo),9):
        y=int(y);a=max(0,int(x)-r)
        if not 0<=y<H:continue
        z=O[y,a:int(x)+r+1]>.35;i=int(round(x))-a
        if not(0<=i<len(z) and z[i]):continue
        l=i
        while l>0 and z[l-1]:l-=1
        e=i
        while e<len(z)-1 and z[e+1]:e+=1
        b.append((e-l+1)/q)
    return float(np.clip(np.median(b),.08,.2)) if b else .12
def _ende(O,q,h,ws):
    """gedrucktes Halsende: vom Halsinneren nach aussen, solange der Strich laeuft (die Angabe der Halssuche ist oft etwas zu kurz oder zu lang)"""
    x,yo,yu,ri=h[:4];s=-1 if ri=='auf' else 1;e=yo if ri=='auf' else yu;H,W=O.shape;a=max(0,int(round(x-ws*q/2)));b=min(W,int(round(x+ws*q/2))+1)
    y=int(round(e-s*.6*q));n=0;letzt=y
    while 0<=y<H and s*(y-e)<.6*q and n<=max(1,.06*q):
        if b>a and O[y,a:b].max()>.4:n=0;letzt=y
        else:n+=1
        y+=s
    neu=float(letzt+(1 if s>0 else 0))
    return neu if abs(neu-e)<.55*q else float(e)
def _ohne(F,L,d):
    """Linienzeilen ueberbruecken - beim Druck und beim Muster gleich"""
    G=F.copy();r=max(1,int(np.ceil(d/2*S+.6)))
    for y in L:
        if y-r-1<0 or y+r+1>=F.shape[0]:continue
        a,z=F[y-r-1],F[y+r+1]
        for j in range(-r,r+1):t=(j+r+1)/(2*r+2);G[y+j]=a*(1-t)+z*t
    return G
def _px(u,v):return int(round((u-U0)*S)),int(round((v-V0)*S))
def _grenze(h,q):
    """wie weit zum Kopf hin gemessen wird: beim Hals nach unten steht der Kopf rechts, also im Messfeld"""
    lang=(h[2]-h[1])/q;return min(3.6,lang-(.65 if h[3]=='ab' else .1))
def _suche(R,schrift,art,ri,gb,d):
    """beste Lage des Musters rechts vom Hals -> guete, du, dv (q)"""
    F,L,ws,lim=R;M=_form(schrift,art,ri,gb);a=_px(ws+.05,0)[0]
    ys,xs=np.nonzero(M>.3)
    if not len(ys):return 0.,0.,0.
    o,u=max(0,ys.min()-int(.3*S)),min(M.shape[0],ys.max()+int(.3*S),_px(0,lim)[1]);e=min(M.shape[1],xs.max()+int(.25*S))
    r,c=int(.25*S),2                                                  # senkrecht frei, waagrecht klebt das Zeichen am Hals
    o=max(o,r);e=min(e,M.shape[1]-c);u=min(u,M.shape[0]-r)
    if u-o<S or e-a<.5*S:return 0.,0.,0.
    # alle Verschiebungen auf einmal; Linienzeilen des Drucks zaehlen bei keinem von beiden mit
    halb=max(1,int(np.ceil(d/2*S+.6)));behalten=np.ones(u-o,bool)
    for y in L:behalten[max(0,y-halb-o):max(0,y+halb+1-o)]=False
    f=F[o:u,a:e][behalten].ravel();f=f-f.mean();fn=float(np.linalg.norm(f))
    if fn<1e-3 or behalten.sum()<S:return 0.,0.,0.
    B=_weich(schrift,art,ri,gb)[o-r:u+r,a-c:e+c]
    St=np.lib.stride_tricks.sliding_window_view(B,(u-o,e-a))[:,:,behalten].reshape(2*r+1,2*c+1,-1)
    St=St-St.mean(2,keepdims=True);W=(St@f)/(np.linalg.norm(St,axis=2)*fn+1e-9)
    i,j=np.unravel_index(int(W.argmax()),W.shape)
    return max(0.,float(W[i,j])),(c-j)/S,(r-i)/S
def _laeufe(z,mind):
    d=np.diff(np.r_[0,z.astype(np.int8),0]);return int((np.flatnonzero(d==-1)-np.flatnonzero(d==1)>=mind).sum())
def _messen(R,schrift,art,ri,gb,d,du,dv):
    """Druck gegen Zeichen -> Kennzahlen, bezogen auf die Zeichenflaeche rechts vom Hals"""
    F,L,ws,lim=R;M=_form(schrift,art,ri,gb);M=cv2.warpAffine(M,np.float32([[1,0,du*S],[0,1,dv*S]]),(M.shape[1],M.shape[0]))>.5
    Z=np.zeros(M.shape,bool);r=max(1,int(np.ceil(d/2*S+.6)))
    for y in L:Z[max(0,y-r):max(0,y+r+1)]=True
    a=_px(ws+.05,0)[0];u=_px(0,lim)[1];N=M.copy();N[:,:a]=False;N[u:]=False
    st=float(np.percentile(F[N&~Z],75)) if (N&~Z).sum()>8 else 1.;t=min(.35,max(.15,.45*st));T=(F>t).astype(np.uint8)
    ell=lambda k:cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(2*k+1,2*k+1))
    fl=max(1.,float(N.sum()));weit=cv2.dilate(M.astype(np.uint8),ell(int(.18*S)))>0;fern=cv2.dilate(M.astype(np.uint8),ell(int(.5*S)))>0
    mittel=cv2.dilate(M.astype(np.uint8),ell(int(.32*S)))>0
    frei=N&~Z;dick=cv2.dilate(T,ell(1))>0;deck=float(dick[frei].mean()) if frei.any() else 0.
    # jeder Abschnitt laengs des Zeichens muss gedruckt sein (ein Balkenstummel oder Bogen deckt nur eine Seite)
    ys=np.nonzero(frei)[0];teil=1.
    if len(ys):
        g=np.linspace(ys.min(),ys.max()+1,6).astype(int)
        for i in range(5):
            B=frei[g[i]:g[i+1]]
            if B.sum()>6:teil=min(teil,float(dick[g[i]:g[i+1]][B].mean()))
    V=T.copy();V[Z]=0;V[:,:a]=0;V[u:]=0
    n,lab=cv2.connectedComponents(V,connectivity=8);ids=np.unique(lab[N&(V>0)]);ids=ids[ids>0];dran=np.isin(lab,ids)
    an=float((dran&~weit).sum())/fl;nah=float(((V>0)&~dran&fern&~weit).sum())/fl
    def teilfeld(u0,u1,v0,v1):
        x0,y0=_px(u0,v0);x1,y1=_px(u1,v1);B=np.s_[max(0,y0):max(0,y1),max(0,x0):max(0,x1)];w=T[B][~Z[B]];return float(w.mean()) if w.size else 0.
    links=teilfeld(-.75,-.12,-.3,.9)                                    # links vom Halsende: Balken gehen durch, Faehnchen nicht
    x0,y0=_px(-.2,dv-.8);x1,y1=_px(.6,dv-.3);B=np.s_[y0:y1,x0:x1];w=T[B].astype(bool)&~weit[B]&~Z[B];drueber=float(w.mean())     # jenseits des Halsendes ist nichts
    x0=_px(ws+.04,0)[0];x1=_px(ws+.2,0)[0]+1;w=N[:,x0:x1]&~Z[:,x0:x1];wurzel=float(dick[:,x0:x1][w].mean()) if w.any() else 0.     # Faehnchen haengt am Hals
    # Zahl der Faehnchen: Laeufe auf Schnitten neben dem Hals, Druck gegen Zeichen
    mehr=gleich=weniger=0;Tz=cv2.morphologyEx(T,cv2.MORPH_CLOSE,np.ones((2,2),np.uint8))&~Z.astype(np.uint8)|(T&Z)
    breite=np.nonzero(N.any(0))[0]
    if len(breite):
        zeilen=~Z[:u,0]
        for p in(.2,.35,.5,.65,.8):
            x=int(a+p*(breite.max()-a));s_=M[:u,x]|False;dru=Tz[:u,x].astype(bool)&mittel[:u,x]
            s_,dru=s_[zeilen],dru[zeilen]                              # Linien beim Zeichen wie beim Druck ausblenden
            nm,nd=_laeufe(s_,2),_laeufe(dru,2);mehr+=nd>nm;weniger+=nd<nm;gleich+=nd==nm
    # zwischen Hals und Faehnchen ist Papier: ein Kopf, Akkord oder Klecks fuellt die Zwickel
    voll=0.
    if N.any():
        ys_,xs_=np.nonzero(N);B=np.s_[ys_.min():ys_.max()+1,a:xs_.max()+1];leer=~(cv2.dilate(M.astype(np.uint8),ell(2))>0)[B]&~Z[B];voll=float(T[B][leer].mean()) if leer.sum()>8 else 0.
    return dict(voll=voll,deck=deck,teil=teil,an=an,nah=nah,links=links,drueber=drueber,wurzel=wurzel,mehr=mehr,gleich=gleich,weniger=weniger)
def _passt(p):return p['deck']>=.8 and (p['teil']>=.55 or p['teil']>=.3 and p['deck']>=.88) and p['an']<=.14 and p['nah']<=.08 and p['links']<=.12 and p['drueber']<=.1 and p['wurzel']>=.7 and p['mehr']<=1 and p['gleich']>=3 and p['voll']<=.1
def _wert(w,p):return w+.25*p['deck']-.5*p['an']-.3*p['nah']+.03*p['gleich']
def _vorpruefung(R):
    """rechts am Halsende Tinte, links und jenseits keine - sonst gar nicht erst einpassen"""
    F,L,ws,lim=R;G=_ohne(F,L,.14)>.25
    def m(u0,u1,v0,v1):x0,y0=_px(u0,v0);x1,y1=_px(u1,v1);return float(G[y0:y1,x0:x1].mean())
    return m(ws+.05,ws+.5,0,1.2)>.15 and m(ws+.05,1.3,.3,2.4)>.07 and m(-.75,-.15,0,.8)<.25 and m(-.4,1.,-1.3,-.6)<.25

def finde(O,q,linien,haelse,dicke,alle=False):
    """O Tinte 0..1, q Linienabstand, linien [(x0,x1,[5 y],g)], haelse [(x,y_oben,y_unten,'auf'|'ab')], dicke Linienstaerke in q.
    -> [dict(art,schrift,g,guete,x,y,h,richtung,sicher,...)]; (x,y) = linke Halskante und Halsende; ws Halsstaerke in q; hals Nummer"""
    d=float(dicke);O=np.minimum(O,1).astype(np.float32);weich=cv2.GaussianBlur(O,(0,0),max(.4,.3*q/S));C=[]
    for i,h in enumerate(haelse):
        lim=_grenze(h,q)
        if lim<1.7:continue                                            # zu kurz fuer ein Faehnchen
        F,L,ws,xl,end=_rahmen(weich,q,linien,d,h);R=(F,L,ws,lim)
        if not _vorpruefung(R):continue
        C.append(dict(i=i,R=R,xl=xl,end=end,ri=h[3],lang=(h[2]-h[1])/q))
    def stelle(c,s,gb,art):
        w,du,dv=_suche(c['R'],s,art,c['ri'],gb,d)
        if w<.4:return dict(w=w,du=du,dv=dv,p=None,wert=w-1)
        p=_messen(c['R'],s,art,c['ri'],gb,d,du,dv);return dict(w=w,du=du,dv=dv,p=p,wert=_wert(w,p))
    def arten(c,s,gb):return {a:stelle(c,s,gb,a) for a in ART}
    # Schrift und Groesse gelten je Seite: erst je Hals grob die Aehnlichkeit, dann die klarsten ueber alle Kombinationen
    for c in C:c['grob']=max(_suche(c['R'],s,a,c['ri'],(1.,1.),d)[0] for s in SCHRIFT for a in ART)
    klar=[]
    for c in sorted(C,key=lambda c:-c['grob']):
        if len(klar)>=12 or c['grob']<.5:break
        if c['lang']<2.9:continue                                      # kurze Haelse koennen Stichnoten sein
        vor=sorted(SCHRIFT,key=lambda s:-max(z['wert'] for z in arten(c,s,(1.,1.)).values()))[:3]        # nur die drei naechsten Schriften in allen Groessen
        t={(s,gb):max(arten(c,s,gb).values(),key=lambda z:z['wert']) for s in vor for gb in GR}
        if any(z['p'] and z['w']>=.7 and _passt(z['p']) for z in t.values()):klar.append(t)
    wahl=None
    if klar:wahl=max({k for t in klar for k in t},key=lambda k:np.median([t[k]['wert'] if k in t else 0. for t in klar])-.1*abs(k[1][0]-1)-.1*abs(k[1][1]-1))
    aus=[]
    for c in C:
        if wahl:s,gb=wahl
        else:
            s,gb=max(((s,(g,b)) for s in SCHRIFT for g,b in((.93,1.),(1.,1.),(1.,1.14),(1.08,1.))),key=lambda k:max(z['wert'] for z in arten(c,*k).values()))
        T=arten(c,s,gb);klein=False
        if c['lang']<3.2:
            K={(k,a):z for k in KLEIN for a,z in arten(c,s,k).items()};(k,a),z=max(K.items(),key=lambda e:e[1]['wert'])
            if z['wert']>max(t['wert'] for t in T.values())+.08:klein,gb,T=True,k,arten(c,s,k)
        art=max(T,key=lambda a:T[a]['wert']);z=T[art]
        if z['p'] is None:continue
        abstand=z['wert']-max(v['wert'] for a,v in T.items() if a!=art)
        p=z['p'];s0=.8 if klein else (.72 if len(klar)>=3 else .78)
        sicher=bool(z['w']>=s0 and _passt(p) and abstand>=.04)
        if klein:sicher&=art!='zweiunddreissigstel' and z['w']>=.85       # kleine Koepfe und Akkorde gleichen engen Faehnchen
        if art=='zweiunddreissigstel':sicher&=z['w']>=.85 and abstand>=.08 and p['weniger']<=2 and p['voll']<=.08     # selten; grobe 16tel saehen sonst wie 32tel aus
        g,br=gb
        aus.append(dict(art=art,schrift=s,g=gb,guete=z['w'],x=c['xl']+z['du']*q,y=c['end']+(1 if c['ri']=='auf' else -1)*z['dv']*q,h=q,richtung=c['ri'],
            ws=c['R'][2],xl=c['xl'],ende=c['end'],grenze=c['end']+(1 if c['ri']=='auf' else -1)*c['R'][3]*q,hals=c['i'],klein=klein,abstand=abstand,n=len(klar),sicher=sicher,**p))
    for z in aus:                                                      # an den Hals setzen: nie rechts neben der Halskante, sonst klafft eine Fuge
        z['x']=float(min(z['x'],z['xl']+.04*q))
    return [z for z in aus if alle or z['sicher']]
def formen(z):
    g,br=z['g'];return [p*np.float32([g*br,g])*z['h']+np.float32([z['x'],z['y']]) for p in umrisse(z['schrift'],ZEICHEN[z['art'],z['richtung']])]
def maske(z,q,form,rand=.16):
    """Flaeche, die beim Einsetzen aus dem Rest geloescht wird: Zeichen samt Saum, rechts vom Hals (der Hals bleibt unberuehrt)"""
    m=np.zeros(form,np.uint8);P=formen(z);cv2.fillPoly(m,[np.round(f*16).astype(np.int32) for f in P],1,8,4);r=max(1,int(round(rand*q)));A=np.vstack(P)
    x0,y0=np.maximum(0,A.min(0)-q).astype(int);x1,y1=(A.max(0)+q).astype(int)
    m[y0:y1,x0:x1]=cv2.dilate(m[y0:y1,x0:x1],cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(2*r+1,2*r+1)))
    m[:,:max(0,int(np.ceil(z['xl']+z['ws']*q))+1)]=0
    if z['richtung']=='ab':m[:max(0,int(z['grenze'])),:]=0              # dort sitzt der Kopf
    return m>0
