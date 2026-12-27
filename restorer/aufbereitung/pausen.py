"""Viertel-, Achtel-, Sechzehntel- und Zweiunddreissigstelpausen: freie Notenschriften (SIL OFL) einpassen.
Pausen sitzen um ganze Linienabstaende versetzt (mehrere Stimmen), auch ausserhalb des Systems; gezeichnet wird nur, was der Druck deckt und was frei steht."""
import cv2,numpy as np,os,functools
from PIL import Image,ImageDraw,ImageFont
HIER=os.path.dirname(os.path.abspath(__file__))
ORT=next((p for p in(os.path.join(HIER,'schriften'),os.path.join(HIER,'..','schriften'),os.path.join(HIER,'..','..','..','restorer','aufbereitung','schriften')) if os.path.isdir(p)),'')
SCHRIFT=('Bravura','Leland','FinaleMaestro','MScore','Gootville')
ZEICHEN={'viertel':0xE4E5,'achtel':0xE4E6,'sechzehntel':0xE4E7,'zweiunddreissigstel':0xE4E8}   # Bezugspunkt: mittlere Linie
KNOEPFE={'viertel':0,'achtel':1,'sechzehntel':2,'zweiunddreissigstel':3}
S=16;OBEN,UNTEN=7,11;K=6                                              # Feld ab oberster Linie in q; Versatz hoechstens K Linienabstaende
GR=tuple((g,b) for g in(.86,.93,1.,1.07,1.14) for b in(.9,1.,1.1,1.2))  # Groesse, zusaetzliche Breite
@functools.lru_cache(None)
def glyph(schrift,code,T=80):
    """-> Bild (1=Tinte), Bezugspunkt x,y; T Pixel je Linienabstand"""
    F=ImageFont.truetype(os.path.join(ORT,schrift+'.otf'),4*T);x0,y0,x1,y1=F.getbbox(chr(code),anchor='ls');B=Image.new('L',(x1-x0+4,y1-y0+4),0);ImageDraw.Draw(B).text((2-x0,2-y0),chr(code),font=F,fill=255,anchor='ls');return np.asarray(B,np.float32)/255,2-x0,2-y0
@functools.lru_cache(None)
def umrisse(schrift,code):
    """Umrisse in Linienabstaenden um den Bezugspunkt"""
    G,x,y=glyph(schrift,code,240);k,_=cv2.findContours((G>.5).astype(np.uint8),cv2.RETR_CCOMP,cv2.CHAIN_APPROX_NONE);return [cv2.approxPolyDP(c,.7,True)[:,0].astype(np.float32)/240-np.float32([x,y])/240 for c in k if len(c)>12]
@functools.lru_cache(None)
def knoepfe(schrift,art):
    """Mittelpunkte der runden Koepfe einer Fahnenpause (aus der Schrift selbst), in q um den Bezugspunkt"""
    n=KNOEPFE[art]
    if not n:return ()
    G,x,y=glyph(schrift,ZEICHEN[art],80);D=cv2.distanceTransform(np.pad((G>.5).astype(np.uint8),1),cv2.DIST_L2,5)[1:-1,1:-1];P=[]
    for _ in range(n):
        _,v,_,(u,w)=cv2.minMaxLoc(D);P.append(((u-x)/80,(w-y)/80));cv2.circle(D,(u,w),48,0,-1)
    return tuple(P)
def _ohne(F,d,oben):
    """Zeilen im Linienraster ueberbruecken - beim Druck und beim Muster gleich (Zeile oben*S ist ein Linienplatz)"""
    r=max(2,int(np.ceil(d/2*S+.5)));G=F.copy()
    for y in range(int(round(oben*S))%S,F.shape[0],S):
        if y-r-1<0 or y+r+1>=F.shape[0]:continue
        a,z=F[y-r-1],F[y+r+1]
        for j in range(-r,r+1):t=(j+r+1)/(2*r+2);G[y+j]=a*(1-t)+z*t
    return G
@functools.lru_cache(maxsize=4000)
def _muster(schrift,art,gb,d):
    """-> Muster, Lage des Bezugspunkts darin"""
    g,br=gb;G,x,y=glyph(schrift,ZEICHEN[art]);T=80;W,H=6*S,10*S;M=np.float32([[g*br*S/T,0,2*S-x*g*br*S/T],[0,g*S/T,5*S-y*g*S/T]]);F=cv2.warpAffine(G,M,(W,H),flags=cv2.INTER_AREA);F=cv2.GaussianBlur(F,(0,0),.8)
    ys,xs=np.nonzero(F>.05);p=int(.25*S);a,e,o,u=max(0,xs.min()-p),min(W,xs.max()+p+1),max(0,ys.min()-p),min(H,ys.max()+p+1);return _ohne(F,d,5)[o:u,a:e],2*S-a,5*S-o
def _feld(O,l,d):
    x0,x1,ys,_=l;q=(ys[-1]-ys[0])/4;L=x0-q;W=int((x1-x0+2*q)/q*S);M=np.float32([[q/S,0,L],[0,q/S,ys[0]-OBEN*q]])
    F=cv2.warpAffine(O,M,(W,(OBEN+UNTEN)*S),flags=cv2.INTER_LINEAR|cv2.WARP_INVERSE_MAP);return _ohne(F,d,OBEN),L,q
def _spitzen(f,m,ox,oy,ab):
    """Fundstellen nur auf den Linienplaetzen -> [(guete,x,y,k)] des Bezugspunkts im Feld"""
    if m.shape[0]>f.shape[0] or m.shape[1]>f.shape[1]:return []
    R=cv2.matchTemplate(f,m,cv2.TM_CCOEFF_NORMED);r=int(.25*S);P=[];M=m>.5;soll=float(m[M].mean())
    for k in range(-K,K+1):
        y=(OBEN+2+k)*S-oy;a,z=max(0,y-r),min(R.shape[0],y+r+1)
        if a>=z:continue
        B=R[a:z];best=B.max(0);mx=cv2.dilate(best.reshape(1,-1),np.ones((1,int(.8*S)),np.uint8))[0]
        for x in np.flatnonzero((best>=ab)&(best>=mx)):
            yy=a+int(B[:,x].argmax())
            if f[yy:yy+m.shape[0],x:x+m.shape[1]][M].mean()>.3*soll:P.append((float(best[x]),int(x)+ox,yy+oy,k))   # auf leerem Papier korreliert auch Rauschen
    return P
def _genau(f,schrift,art,gb,d,x,y,r=int(.3*S)):
    """beste Lage dicht um (x,y) -> guete, x, y (Feld, mit Bruchteilen)"""
    m,ox,oy=_muster(schrift,art,gb,d);a,b=x-ox-r,y-oy-r;h,w=m.shape
    if a<0 or b<0 or b+h+2*r>f.shape[0] or a+w+2*r>f.shape[1]:return 0.,x,y
    R=cv2.matchTemplate(f[b:b+h+2*r,a:a+w+2*r],m,cv2.TM_CCOEFF_NORMED);_,g,_,(u,v)=cv2.minMaxLoc(R)
    def fein(p):return .5*(p[0]-p[2])/(p[0]-2*p[1]+p[2]) if p[0]-2*p[1]+p[2]<0 else 0.
    du=fein(R[v,u-1:u+2]) if 0<u<R.shape[1]-1 else 0.;dv=fein(R[v-1:v+2,u]) if 0<v<R.shape[0]-1 else 0.
    return float(g),a+u+du+ox,b+v+dv+oy
def formen(z):return [p*np.float32([z['g'][0]*z['g'][1],z['g'][0]])*z['h']+np.float32([z['x'],z['y']]) for p in umrisse(z['schrift'],ZEICHEN[z['art']])]
def pruefe(O,z,linien,d):
    """Druck gegen Zeichen -> deck (Zeichen ist bedruckt), an (daranhaengende Tinte), nah (Fremdes dicht daneben), kopf (runde Koepfe voll); je bezogen auf die Zeichenflaeche"""
    q=z['h'];P=formen(z);A=np.vstack(P);x0,y0=np.maximum(0,np.floor(A.min(0)-1.6*q)).astype(int);x1,y1=np.minimum([O.shape[1],O.shape[0]],np.ceil(A.max(0)+1.6*q)).astype(int)
    if x1-x0<q or y1-y0<q:return dict(deck=0.,teil=0.,an=9.,nah=9.,kopf=0.,seit=9.,mehr=0.)
    V=O[y0:y1,x0:x1];M=np.zeros(V.shape,np.uint8);cv2.fillPoly(M,[np.round((p-[x0,y0])*16).astype(np.int32) for p in P],1,8,4)
    # oertliche Schwelle: blasser Druck wird an seiner eigenen Staerke gemessen
    st=float(np.percentile(V[M>0],75)) if M.any() else 1.;t=min(.35,max(.15,.45*st));T=(V>t).astype(np.uint8)
    L=np.zeros(V.shape,bool);h=max(1,int(np.ceil(d*q/2+max(.6,.07*q))))      # ausgefranste Linien: grosszuegig
    ohne=T.copy()
    for l in linien:
        if l[0]>x1 or l[1]<x0:continue
        for v in l[2]:
            a,b=int(round(v-y0))-h,int(round(v-y0))+h+1
            if b<=0 or a>=V.shape[0]:continue
            L[max(0,a):max(0,b)]=True
            durch=(T[a-1] if a>0 else 0)&(T[b] if b<V.shape[0] else 0)          # nur was die Linie kreuzt, bleibt stehen
            k=np.ones(2*int(.1*q)+1,np.uint8);ohne[max(0,a):max(0,b)]=T[max(0,a):max(0,b)]&cv2.dilate(np.uint8(durch*np.ones(V.shape[1],np.uint8)),k).reshape(1,-1)
    ell=lambda r:cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(2*r+1,2*r+1))
    fl=max(1.,float(M.sum()));weit=cv2.dilate(M,ell(max(1,int(round(.17*q)))));ferner=cv2.dilate(M,ell(max(2,int(round(.34*q)))))
    frei=(M>0)&~L;Td=cv2.dilate(T,ell(max(1,int(round(.05*q)))));deck=float(Td[frei].mean()) if frei.any() else 0.
    # jeder Hoehenabschnitt fuer sich: ein Notenkopf deckt den Kopf der Pause, der Strich darunter fehlt dann aber ganz
    ab=np.linspace(A[:,1].min()-y0,A[:,1].max()-y0,5);teil=1.
    for a,b in zip(ab,ab[1:]):
        w=frei[max(0,int(a)):int(b)+1];teil=min(teil,float(Td[max(0,int(a)):int(b)+1][w].mean())) if w.sum()>=.04*q*q else teil
    n,lab=cv2.connectedComponents(ohne,connectivity=8);ids=np.unique(lab[(M>0)&(ohne>0)]);ids=ids[ids>0];an=float((np.isin(lab,ids)&(weit==0)&~L).sum())/fl
    nah=float(((ohne>0)&(weit==0)&(ferner>0)&~np.isin(lab,ids)).sum())/fl
    def voll(u,v,rr=.14,ohne_linien=False):                                                   # gefuellte Scheibe am Platz eines runden Kopfes
        cx,cy=z['x']+u*z['g'][0]*z['g'][1]*q-x0,z['y']+v*z['g'][0]*q-y0;r=max(1,int(round(rr*q)));E=np.zeros(V.shape,np.uint8);best=0.
        for dx in(-r,0,r):
            for dy in(-r,0,r):
                E[:]=0;cv2.circle(E,(int(round(cx+dx)),int(round(cy+dy))),r,1,-1);w=(E>0)
                if ohne_linien:                                      # eine dicke Notenlinie ist kein Kopf
                    n_=w.sum();w&=~L
                    if w.sum()<.3*n_:continue
                if w.any():best=max(best,float((V[w]>max(t,.55*st)).mean()))
        return best
    K=knoepfe(z['schrift'],z['art']);kopf=min([voll(u,v) for u,v in K],default=1.);mehr=0.
    if z['art'] in('achtel','sechzehntel'):                          # ein Kopf darueber: in Wahrheit die naechstkuerzere Pause, deren oberes Faehnchen nur duenn haengt
        oben,unten=sorted(knoepfe(z['schrift'],'sechzehntel'),key=lambda k:k[1]);u,v=min(K,key=lambda k:k[1]);mehr=voll(u+oben[0]-unten[0],v+oben[1]-unten[1],.19,True)
    # Nachbarschaft links und rechts in Hoehe des Zeichens: ausserhalb des Systems steht eine Pause allein, eine Ziffer 7 in Text oder Akkordsymbol nicht
    a0,a1=(A.min(0)-[x0,y0]).astype(int),(A.max(0)-[x0,y0]).astype(int);R=np.zeros(V.shape,bool);R[max(0,a0[1]):a1[1]+1,max(0,a0[0]-int(1.2*q)):a1[0]+int(1.2*q)+1]=True
    seit=float(((ohne>0)&(weit==0)&R&~L).sum())/fl
    return dict(deck=deck,teil=teil,an=an,nah=nah,kopf=kopf,seit=seit,mehr=mehr)
def _passt(p,w=0.):return p['deck']>=(.72 if w>=.8 else .8) and p['an']<=.2 and p['nah']<=.12 and p['kopf']>=.85 and p['mehr']<.75 and p['teil']>=.2   # gut passende Form darf duenner gedruckt sein
def _sicher(z,n,linien):
    """n: klare Fundstellen derselben Art auf der Seite (dann ist die Schrift der Seite belegt)"""
    # die Viertelpause hat keinen runden Kopf als Probe und aehnelt Kreuz und Akkord: strenger
    s0=(.8 if z['art']=='viertel' else .76) if n>=3 else (.84 if z['art']=='viertel' else .82)
    if z['x']<linien[z['l']][0]+2.8*z['h']:return False              # dort steht der Schluessel (der Bassschluessel gleicht einer gespiegelten Fahnenpause)
    if abs(z['k'])>2:                                                # ganz ausserhalb des Systems: Text und Akkordziffern
        if z['guete']<.88 or z['seit']>.03:return False
    return bool(z['guete']>=s0 and _passt(z,z['guete']))
def finde(O,q,linien,dicke,alle=False,nur=None):
    """-> [dict(art,schrift,g,guete,x,y,h,sicher,l,k,deck,an,nah,kopf)]; x,y Bildpunkt des Bezugspunkts, k Versatz von der Mittellinie in Linienabstaenden.
    alle=True: auch verworfene Fundstellen (zum Messen)"""
    arten=nur or ZEICHEN;d=round(float(dicke)*50)/50;O=np.minimum(O,1).astype(np.float32);weich=cv2.GaussianBlur(O,(0,0),max(.4,.3*q/S));F=[_feld(weich,l,d) for l in linien];C=[]
    for i,(f,L,h) in enumerate(F):
        for art in arten:
            for s in SCHRIFT:
                for gb in((1.,1.05),):
                    m,ox,oy=_muster(s,art,gb,d)
                    C+=[dict(i=i,art=art,s=s,gb=gb,w=w,x=x,y=y,k=k,X=L+x*h/S,Y=linien[i][2][0]-OBEN*h+y*h/S,h=h) for w,x,y,k in _spitzen(f,m,ox,oy,.55)]
    # je Art und Ort eine Stelle; dasselbe Zeichen aus zwei Systemen: das naehere System zaehlt
    N=[];raster={}
    for c in sorted(C,key=lambda c:(-c['w']+.02*abs(c['k']))):
        u,v=int(c['X']//c['h']),int(c['Y']//c['h'])
        if any(o['art']==c['art'] and abs(o['X']-c['X'])<.7*c['h'] and abs(o['Y']-c['Y'])<.7*c['h'] for du in(-1,0,1) for dv in(-1,0,1) for o in raster.get((u+du,v+dv),())):continue
        raster.setdefault((u,v),[]).append(c);N.append(c)
    def bau(c,key,fund):
        s,gb=key;w,x,y=fund;L=F[c['i']][1];h=c['h'];l=linien[c['i']]
        return dict(art=c['art'],schrift=s,g=gb,guete=w,x=L+x*h/S,y=l[2][0]-OBEN*h+y*h/S,h=h,l=c['i'],k=c['k'],sicher=False)
    def such(c,key):return _genau(F[c['i']][0],key[0],c['art'],key[1],d,c['x'],c['y'])
    def grob(c):                                                     # was schon grob weder gedeckt noch frei ist, braucht keine feine Suche
        z=bau(c,(c['s'],c['gb']),(c['w'],c['x'],c['y']));p=pruefe(O,z,linien,d);return p['deck']>=.55 and p['an']<=.8
    N=[c for c in N if grob(c)]
    wahl={};zahl={}
    for art in arten:                                                # Schrift und Groesse je Seite und Art: Median ueber die klarsten Fundstellen
        I=[]
        for c in sorted((c for c in N if c['art']==art),key=lambda c:-c['w']):
            if len(I)>=12 or c['w']<.62:break
            t={(s,gb):such(c,(s,gb)) for s in SCHRIFT for gb in GR};best=max(t,key=lambda k:t[k][0]-.15*abs(k[1][1]-1.05))
            if t[best][0]>.75 and _passt(pruefe(O,bau(c,best,t[best]),linien,d)):I.append(t)
        zahl[art]=len(I)
        if I:wahl[art]=max(I[0],key=lambda k:np.median([t[k][0] for t in I])-.15*abs(k[1][1]-1.05)-.15*abs(k[1][0]-1))
    aus=[]
    for c in N:
        key=wahl.get(c['art'])
        if key is None:                                              # keine klare Fundstelle dieser Art auf der Seite
            t={(s,gb):such(c,(s,gb)) for s in SCHRIFT for gb in((.93,1.),(.93,1.1),(1.,1.),(1.,1.1),(1.07,1.))};key=max(t,key=lambda k:t[k][0])
        z=bau(c,key,such(c,key));p=pruefe(O,z,linien,d);z.update(p)
        z['n']=zahl[c['art']];z['sicher']=_sicher(z,z['n'],linien);aus.append(z)
    # am selben Ort gewinnt die Art mit der besseren Deckung von Form und Druck
    R=[]
    for z in sorted(aus,key=lambda z:(not z['sicher'],-(z['guete']-.3*z['an']))):
        A=np.vstack(formen(z));a,b=A.min(0),A.max(0)
        if not any(min(b[0],e[0])-max(a[0],c_[0])>.4*z['h'] and min(b[1],e[1])-max(a[1],c_[1])>.4*z['h'] for c_,e,_ in R):R.append((a,b,z))
    return [z for _,_,z in R if alle or z['sicher']]
def maske(z,q,form,rand=.18):
    """Flaeche, die beim Einsetzen aus dem Rest geloescht wird: Zeichen samt ausgefranstem Saum (der Punkt einer punktierten Pause liegt weiter weg)"""
    m=np.zeros(form,np.uint8);P=formen(z);cv2.fillPoly(m,[np.round(f*16).astype(np.int32) for f in P],1,8,4);r=max(1,int(round(rand*q)));A=np.vstack(P);x0,y0=np.maximum(0,A.min(0)-q).astype(int);x1,y1=(A.max(0)+q).astype(int)
    m[y0:y1,x0:x1]=cv2.dilate(m[y0:y1,x0:x1],cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(2*r+1,2*r+1)));return m>0
