"""Text nachzeichnen: Tesseract liest, die am besten deckende von zwoelf gaengigen Schriften wird gewaehlt, und jeder Buchstabe muss einzeln zum Druck passen.
Gezeichnet wird nur, was von allen Zeichen am besten deckt - ein Lesefehler kann so kein falsches Zeichen erzeugen. Alles andere bleibt Druck."""
import cv2,numpy as np,subprocess,os,re,functools
from PIL import ImageFont,Image,ImageDraw
WF='C:/Windows/Fonts/';T=64                                          # Muster: 64 Pixel je Geviert
FAM=dict(times=('times.ttf','timesbd.ttf','timesi.ttf','timesbi.ttf'),arial=('arial.ttf','arialbd.ttf','ariali.ttf','arialbi.ttf'),palatino=('pala.ttf','palab.ttf','palai.ttf','palabi.ttf'),georgia=('georgia.ttf','georgiab.ttf','georgiai.ttf','georgiaz.ttf'),
 schoolbook=('Edwin-Roman.otf','Edwin-Bold.otf','Edwin-Italic.otf','Edwin-BdIta.otf'),cambria=('cambria.ttc','cambriab.ttf','cambriai.ttf','cambriaz.ttf'),constantia=('constan.ttf','constanb.ttf','constani.ttf','constanz.ttf'),bookantiqua=('BKANT.TTF',),century=('CENTURY.TTF',),
 calibri=('calibri.ttf','calibrib.ttf','calibrii.ttf','calibriz.ttf'),gothic=('GOTHIC.TTF','GOTHICB.TTF','GOTHICI.TTF','GOTHICBI.TTF'),verdana=('verdana.ttf','verdanab.ttf','verdanai.ttf','verdanaz.ttf'))
def _ort(n):
    for o in(os.path.join(os.path.dirname(os.path.abspath(__file__)),'schriften'),os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','schriften'),WF):
        if os.path.isfile(os.path.join(o,n)):return os.path.join(o,n)
SCHNITTE=[(f,n) for f,v in FAM.items() for n in v if _ort(n)]
ALLE='ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyzäöüÄÖÜß0123456789.,;:!?\'’()-/&'
@functools.lru_cache(None)
def _f(n,g):return ImageFont.truetype(_ort(n),g)
@functools.lru_cache(None)
def _weite(n,t):return _f(n,400).getlength(t)               # Schriftmasse sind fest, hunderttausendfach erfragt
@functools.lru_cache(None)
def _box(n,t):return _f(n,400).getbbox(t,anchor='ls')
@functools.lru_cache(4000)
def bild(n,z,g=T,k=0):
    """-> Muster (1=Tinte), Bezugspunkt x,y auf der Grundlinie; k: rundum so viele Bildpunkte kraeftiger"""
    x0,y0,x1,y1=_f(n,g).getbbox(z,anchor='ls',stroke_width=k);B=Image.new('L',(max(1,x1-x0)+2,max(1,y1-y0)+2),0);ImageDraw.Draw(B).text((1-x0,1-y0),z,font=_f(n,g),fill=255,anchor='ls',stroke_width=k);return np.asarray(B,np.float32)/255,1-x0,1-y0
@functools.lru_cache(4000)
def umriss(n,z,k=0):
    G,x,y=bild(n,z,400,k);k,_=cv2.findContours((G>.5).astype(np.uint8),cv2.RETR_CCOMP,cv2.CHAIN_APPROX_NONE);return [cv2.approxPolyDP(c,.6,True)[:,0].astype(np.float32)/400-np.float32([x,y])/400 for c in k if len(c)>8]
def lesen(x,q,sprache='eng+deu',tess=r'C:\Program Files\Tesseract-OCR\tesseract.exe'):
    """x: Tinte ohne Notenzeichen -> [(text, x,y,w,h, sicherheit, zeile)]"""
    im=255-(np.clip(x,0,1)*255).astype(np.uint8);ok,p=cv2.imencode('.png',im);e=dict(os.environ,OMP_THREAD_LIMIT='1');r=subprocess.run([tess,'-','-','-l',sprache,'--psm','11','--dpi','400','tsv'],input=p.tobytes(),capture_output=True,env=e).stdout.decode('utf-8','replace');aus=[]
    for z in r.splitlines()[1:]:
        f=z.split('\t')
        if len(f)==12 and float(f[10])>=0 and f[11].strip():aus.append((f[11].strip(),*map(int,f[6:10]),float(f[10]),(f[2],f[3],f[4])))
    return aus
def _setz(n,text,s):
    """Buchstaben mit x-Lage in Pixeln bei Schriftgrad s"""
    return [(c,_weite(n,text[:i])*s/400) for i,c in enumerate(text)]
def _ncc(a,b):
    a=a-a.mean();b=b-b.mean();n=np.sqrt((a*a).sum()*(b*b).sum());return float((a*b).sum()/n) if n>1e-6 else 0.
def _grad(n,text,h):
    x0,y0,x1,y1=_box(n,text);return h/max(1,(y1-y0))*400,-y0/400,(x0/400,x1/400)
def _probe(x,wt,n,s=None,HP=40):
    """Wort in Schnitt n an den Kasten anpassen (in kleiner Aufloesung) -> guete, grad, grundlinie, links, streckung"""
    t,X,Y,w,h=wt[:5];s0,auf,(l,r)=_grad(n,t,h);s=s0 if s is None else s;st=w/max(1.,(r-l)*s)
    if not .74<st<1.4:return 0,s,0,0,1
    p=int(.35*h)+2
    if X<p or Y<p or X+w+p>x.shape[1] or Y+h+p>x.shape[0]:return 0,s,0,0,1
    f=min(1.,HP/h);k=(X,Y,w,h,f)
    if k not in _FELD:_FELD[k]=cv2.GaussianBlur(cv2.resize(x[Y-p:Y+h+p,X-p:X+w+p].astype(np.float32),None,fx=f,fy=f,interpolation=cv2.INTER_AREA),(0,0),.8)
    W=_FELD[k];fx,fy=W.shape[1]/(w+2*p),W.shape[0]/(h+2*p);M=np.zeros(W.shape,np.float32);sf=s*f
    for c,u in _setz(n,t,s):
        if c==' ':continue
        G,a,b=bild(n,c,max(8,int(round(sf))));gx,gy=int(round((p-l*s*st+u*st)*fx-a)),int(round((p+auf*s)*fy-b));x0,y0=max(0,gx),max(0,gy);H=G[y0-gy:M.shape[0]-gy,x0-gx:M.shape[1]-gx]
        if H.size:M[y0:y0+H.shape[0],x0:x0+H.shape[1]]=np.maximum(M[y0:y0+H.shape[0],x0:x0+H.shape[1]],H)
    M=cv2.GaussianBlur(M,(0,0),.8);v=5;R=cv2.matchTemplate(W,M[v:-v,v:-v],cv2.TM_CCOEFF_NORMED);_,m,_,(dx,dy)=cv2.minMaxLoc(R);return m,s,Y+auf*s+(dy-v)/fy,X-l*s*st+(dx-v)/fx,st
_FELD={};FETT=.035                                                   # blasser Druck wirkt weichgezeichnet fetter: fett nur bei klarem Vorsprung
def _art(k):
    n=k.lower();return ('bold' in n or n.endswith(('bd.ttf','bi.ttf','z.ttf','b.ttf','bdita.otf')),'italic' in n or n.endswith(('i.ttf','z.ttf','ita.otf')))
AKK=re.compile(r'^\(?/?[A-G][b#♭♯]?(m|maj|min|dim|aug|sus|add|\+|°)*[0-9?]*[b#♭♯0-9()+-]*(sus|add|maj)?[0-9]*(/[A-G][b#♭♯]?)?\)?$')
def _bild(formen,x0,y0,w,h):
    m=np.zeros((h,w),np.uint8)
    for f in formen:cv2.fillPoly(m,[np.round((p-[x0,y0])*16).astype(np.int32) for p in f],1,cv2.LINE_8,4)
    return m
def _teile(x,w):
    """Akkordsymbol mit Vorzeichen: Buchstabengruppen einzeln, das Vorzeichen bleibt Druck"""
    t=w[0]
    if not(AKK.match(t) and re.search('[b#♭♯]',t)):return [w]
    X,Y,B,H=w[1:5];n,l,st,_=cv2.connectedComponentsWithStats((x[Y:Y+H,X:X+B]>.45).astype(np.uint8));K=sorted([st[j] for j in range(1,n) if st[j][4]>.004*H*H and st[j][3]>.25*H],key=lambda a:a[0])
    if len(K)!=len(t):return []
    aus=[]
    for m in re.finditer('[^b#♭♯]+',t):
        k=np.array(K[m.start():m.end()]);x0,y0,x1,y1=k[:,0].min(),k[:,1].min(),(k[:,0]+k[:,2]).max(),(k[:,1]+k[:,3]).max();aus.append((m.group(),X+int(x0),Y+int(y0),int(x1-x0),int(y1-y0),w[5],w[6]))
    return aus
def _kasten(x,w):
    """Kasten ohne fremde Reste ueber oder unter dem Wort (Balkenende, Bogen), die durch eine Leerzeile vom Wort getrennt sind"""
    if re.search('[ijäöüÄÖÜ:;!?=%"“”„–—-]',w[0]):return w
    X,Y,B,H=w[1:5];Y=max(0,Y);z=np.flatnonzero((x[Y:Y+H,max(0,X):X+B]>.2).any(1))
    if len(z)<5:return w
    T=np.split(z,np.flatnonzero(np.diff(z)>max(3,.07*H))+1);t=max(T,key=len)
    return (w[0],X,Y+int(t[0]),B,int(t[-1]-t[0])+1,*w[5:]) if len(T)>1 and len(t)>.45*H else w
PUNKTE=[]
def komma(x,text,n,s,grund,links,streck):
    """Punkt oder Komma? Beide sehen fuer Tesseract in groben Scans gleich aus. Ein Komma reicht unter die Grundlinie, ein Punkt nicht"""
    t=list(text)
    for i,(c,u) in enumerate(_setz(n,text,s)):
        if c!='.' or i and t[i-1]=='.' or i+1<len(t) and t[i+1] in '.0123456789':continue        # Auslassungspunkte und Zahlen bleiben
        X=links+u*streck;x0,y0=max(0,int(X-.12*s)),max(0,int(grund-.22*s));F=(x[y0:int(grund+.3*s),x0:int(X+.6*s)]>.45).astype(np.uint8)
        if not F.size:continue
        k,l,st,_=cv2.connectedComponentsWithStats(F);g=int(grund+.07*s)-y0;a=0.
        for j in range(1,k):
            bx,by,bw,bh,_a=st[j]
            if bw<.3*s and bx<.4*s and bh<.42*s:a+=float((l[g:]==j).sum())/s/s      # Haltestrich nach dem Wort zaehlt nicht
        if a>.004:t[i]=','
        PUNKTE.append((text,round(a,4),(x0,y0,int(.7*s),int(.55*s))))
    return ''.join(t)
def ohne_notenwert(W):
    """Metronomangabe: die Note vor oder nach dem Gleichheitszeichen liest Tesseract als J, d oder o. Sie ist kein Buchstabe und bleibt wie die Zahl Druck"""
    weg=set()
    for i,a in enumerate(W):
        t=a[0]
        if re.fullmatch(r'[^\s=]{0,3}=[^\s=]{0,4}',t) and re.search('[^=]',t.split('=')[0]):weg.add(i);continue      # Note und = in einem Wort
        kurz=len(t)<=3 and not re.fullmatch(r'\d{2,3}',t) and '=' not in t;wie_note=re.fullmatch(r'[JjdoO♩♪][.,·]?',t)
        if re.fullmatch(r'=?\d{2,3}\)?',t) and (t[0]=='=' or any('=' in b[0] and abs(a[2]+a[4]/2-b[2]-b[4]/2)<.6*a[4] and -.2*a[4]<a[1]-b[1]-b[3]<1.6*a[4] for b in W)):weg.add(i);continue      # Zahl dahinter: gleiche Schrift wie die Note
        if not kurz:continue
        for j,b in enumerate(W):
            if i==j or abs(a[2]+a[4]/2-b[2]-b[4]/2)>.6*max(a[4],b[4]):continue
            r,l=b[1]-a[1]-a[3],a[1]-b[1]-b[3];h=max(a[4],b[4])
            if '=' in b[0] and (b[0][0]=='=' and -.2*h<r<1.6*h or b[0][-1]=='=' and -.2*h<l<1.6*h):weg.add(i)
            elif wie_note and re.fullmatch(r'\d{2,3}',b[0]) and .8*h<r<3.5*h:weg.add(i)              # das = selbst nicht gelesen
    return [w for i,w in enumerate(W) if i not in weg]
def ohne_kleine_noten(W,q,linien):
    """Eine kleine Note mit Hals, Faehnchen oder Punkt liest Tesseract sicher als r, d, p oder J. Ein einzelner Buchstabe nahe am System zaehlt nur, wenn in derselben Zeile ein richtiges Wort steht (Liedtext: a, I, o). Ebenso das + hinter einem Akkord, das als t gelesen wird"""
    def allein(w):
        if len(w[0].strip('.,;:\'’-'))>1 or not w[0].strip('.,;:\'’-').isalpha() or AKK.match(w[0]):return False
        m=w[2]+w[4]/2
        if not any(a-q<w[1]+w[3]/2<e+q and v[0]-6*q<m<v[-1]+6*q for a,e,v,_ in linien):return False
        fuss=w[2]+w[4]
        return not any(b is not w and b[5]>75 and not AKK.match(b[0]) and len(re.findall(r'[^\W\d_]',b[0]))>1 and min(abs(b[2]+b[4]/2-m),abs(b[2]+b[4]-fuss))<.45*q for b in W)
    return [w for w in W if not allein(w)]
def nachzeichnen(x,q,woerter=None,melden=None,linien=()):
    """-> [dict(text, formen, kasten, n, guete)], bearbeitet x nicht"""
    W=[w for w in ohne_notenwert(woerter if woerter is not None else lesen(x,q)) if w[5]>30 and re.search(r'\w',w[0]) and .5*q<w[4]<6*q and w[3]>.2*q]
    # im Notensystem steht kein Text: dort sieht eine Pause wie eine 7 aus
    W=[w for w in W if not any(a-q<w[1]+w[3]/2<e+q and v[0]-.35*q<w[2]+w[4]/2<v[-1]+.35*q for a,e,v,_ in linien)]
    # einzelne Ziffern oder Zeichen dicht am System nur, wenn Tesseract sehr sicher ist (Triolen, Fingersatz)
    W=[w for w in W if w[0].strip('.,;') not in('7','77')]             # allein stehend oft eine Achtelpause ausserhalb des Systems
    W=[w for w in W if len(w[0])>1 or w[5]>80 or not any(a-q<w[1]+w[3]/2<e+q and v[0]-2.5*q<w[2]+w[4]/2<v[-1]+2.5*q for a,e,v,_ in linien)]
    W=ohne_kleine_noten(W,q,linien)
    # Zeichen, die in Noten nicht vorkommen, sind Lesefehler: aus €m wird Cm, alles andere bleibt Druck
    W=[(w[0].replace('€','C'),*w[1:]) for w in W];W=[w for w in W if all(c in ALLE+'#♭♯+°?–—"“”„’' for c in w[0])]
    W=[_kasten(x,w) for w in W]
    if not W:return []
    W=[(re.sub(r'(?<=[A-Gm#b])\?','7',w[0]),*w[1:]) if AKK.match(w[0]) else w for w in W]
    # Schnitte vorauswaehlen: lange Woerter entscheiden, danach bekommt jede Groessenklasse eine Schrift
    g0={}
    def weich(h):
        s=max(.8,round(.05*h*2)/2)
        if s not in g0:g0[s]=cv2.GaussianBlur(x.astype(np.float32),(0,0),s)   # setdefault rechnete die ganze Seite bei jedem Wort neu
        return g0[s]
    _FELD.clear();klar=sorted([w for w in W if w[5]>85 and len(w[0])>2 and w[0].isalpha()],key=lambda w:-len(w[0]))[:24] or W[:12];wahl=set()
    if klar:
        V=[{f+n:_probe(x,w,n)[0]-FETT*_art(n)[0] for f,n in SCHNITTE} for w in klar]
        for _ in range(5):                                           # Schnitte, die zusammen alle klaren Woerter am besten decken
            b=[max((v[k] for k in wahl),default=0) for v in V];wahl.add(max(V[0],key=lambda k:sum(max(0,v[k]-u) for v,u in zip(V,b))))
    W=[u for w in W for u in _teile(x,w)];P=[{f+n:(lambda r:(r[0]-FETT*_art(n)[0],*r[1:]))(_probe(x,w,n)) for f,n in SCHNITTE if f+n in wahl} for w in W]
    # eine Schrift je Groessenklasse; eine zweite nur, wenn genug Text klar fuer sie spricht
    aus=[];G=np.array([_grad('times.ttf',w[0],w[4])[0] for w in W]);gew=np.array([min(8,len(w[0])) for w in W],float);C=np.full(len(W),-1);c=0;frei=np.array([max(v[0] for v in p.values())>.6 for p in P])
    while (frei&(C<0)).any():
        I=np.flatnonzero(frei&(C<0));s0=max(G[I],key=lambda g:gew[I][abs(G[I]/g-1)<.12].sum());J=I[abs(G[I]/s0-1)<.12];R=list(J)
        while R:
            su={k:sum(P[i][k][0]*gew[i] for i in R) for k in P[0]};n=max(su,key=su.get);ab=[i for i in R if max(v[0] for v in P[i].values())-P[i][n][0]>.12 or P[i][n][0]<.6];an=[i for i in R if i not in ab]
            if not an or C.max()>=0 and any(C[j]>=0 for j in J) and (gew[an].sum()<16 or np.average([P[i][n][0] for i in an],weights=gew[an])<.82):
                for i in R:C[i]=C[J].max() if C[J].max()>=0 else c      # zu wenig Beleg fuer eine eigene Schrift
                if C[J].max()==c:c+=1
                break
            for i in an:C[i]=c
            c+=1;R=ab
    fertig={};SATZ={}
    def versuch(i,streng):
        w=W[i];na,sw=SATZ[i];v,s_,gr,li,st=_probe(x,w,na,sw)
        if v>.5 and '.' in w[0]:w=W[i]=(komma(x,w[0],na,s_,gr,li,st),*w[1:])
        Z=_pruefe(weich(w[4]),w[0],na,s_,gr,li,st) if v>.5 else []
        if melden is not None:melden.append((w[0],na,round(s_,1),round(v,2),[(c_,round(a,2),b_,round(d,2),round(_[-1],2)) for c_,a,b_,d,*_ in Z]))
        akk=bool(AKK.match(w[0])) and any(c in w[0] for c in 'b#♭♯');fo=[];ok=[];lage=[]
        for c_,a,b_,d,gx,gy,u in Z:
            gut_=(a>.68 and c_==b_ or a>.76 and d<.02 if streng else a>.55 and (c_==b_ or d<.03)) and (c_==b_ or u>.05 or any(c_ in m and b_ in m for m in GLEICHE)) and not(akk and c_ in 'b#♭♯')
            gut_=gut_ or v>.85 and w[5]>95 and a>.86 and d<.005 and len(Z)>1 and w[0].isalpha()      # ganz sicher gelesenes Wort: i und l, b und h duerfen sich aehneln
            if gut_:lage.append((c_,gx,gy));fo.append([p*s_+np.float32([gx,gy]) for p in umriss(na,c_)])
            ok.append(gut_)
        if not fo or not(all(ok) or akk):return None
        X0,Y0=max(0,w[1]-4),max(0,w[2]-4);ink=x[Y0:w[2]+w[4]+4,X0:w[1]+w[3]+4]>.45;m=_bild(fo,X0,Y0,ink.shape[1],ink.shape[0]);r=2*max(1,int(round(.05*s_)))+1;K_=np.ones((r,r),np.uint8)
        zuviel=float((m.astype(bool)&~(cv2.dilate(ink.astype(np.uint8),K_)>0)).sum()/max(1,m.sum()));rest_=ink&~(cv2.dilate(m,K_)>0)
        if akk and not all(ok):                                  # im Akkordsymbol bleibt das Vorzeichen Druck
            frei=np.ones(ink.shape[1],bool)
            for (c_,_a,_b,_d,gx,_y,_u),g_ in zip(Z,ok):
                if not g_:frei[max(0,int(gx-X0-.1*s_)):max(0,int(gx-X0+_weite(na,c_)/400*s_+.06*s_))]=False
            rest_=rest_&frei[None,:]
        fehlt=float(rest_.sum()/max(1,ink.sum()))
        if melden is not None:melden[-1]=melden[-1]+(round(zuviel,3),round(fehlt,3))
        return dict(text=w[0],formen=fo,kasten=w[1:5],n=na,guete=v,grad=s_,lage=lage) if zuviel<(.06 if streng else .1) and fehlt<(.05 if streng else .1) else None
    for k in range(c):
        I=[i for i in range(len(W)) if C[i]==k]
        if not I:continue
        ge=np.array([min(8,len(W[i][0])) for i in I],float)
        n=max(P[I[0]],key=lambda n:sum(P[i][n][0]*u for i,u in zip(I,ge)));gut=[P[i][n][1] for i in I if P[i][n][0]>.7];s=float(np.median(gut)) if len(gut)>1 else None;na=next(b for a,b in SCHNITTE if a+b==n)
        for i in I:
            w=W[i];SATZ[i]=(na,s if s and abs(P[i][n][1]/s-1)<.12 else None)
            if len(w[0])>3:                                      # einzelnes fettes oder kursives Wort (Tempo I, cresc.): eigener Schnitt, wenn er klar besser deckt
                fam=[b for f,b in SCHNITTE if any(b in FAM[g] and na in FAM[g] for g in FAM)];r0=_probe(x,w,na)[0]-FETT*_art(na)[0];b_=max(fam,key=lambda b:_probe(x,w,b)[0]-FETT*_art(b)[0])
                if b_!=na and _probe(x,w,b_)[0]-FETT*_art(b_)[0]>max(.75,r0+.06):SATZ[i]=(b_,None)
            r_=versuch(i,True)
            if r_:fertig[i]=r_
    # Zeilen einheitlich: Fehlendes mit milderer Pruefe nachholen; bleibt zu viel Druck, bleibt die ganze Zeile Druck
    offen=set(range(len(W)))
    while offen:
        i=min(offen,key=lambda i:W[i][2]);m=W[i][2]+W[i][4]/2;Z_=[j for j in offen if abs(W[j][2]+W[j][4]/2-m)<.6*max(W[i][4],.6*q)];offen-=set(Z_);Z_=[j for j in Z_ if not AKK.match(W[j][0])]
        if not Z_:continue
        g_=lambda J:sum(len(W[j][0]) for j in J)
        if g_([j for j in Z_ if j in fertig])>=.4*g_(Z_):
            for j in Z_:
                if j not in fertig and j in SATZ and W[j][5]>75:
                    r_=versuch(j,False)
                    if r_:fertig[j]=r_
        if g_([j for j in Z_ if j in fertig])<.75*g_(Z_):
            for j in Z_:fertig.pop(j,None)
    # dichter Textblock (Copyright, Strophen): nicht eine Zeile gedruckt und die naechste gezeichnet
    ZL=[]
    for i in sorted((i for i in range(len(W)) if not AKK.match(W[i][0])),key=lambda i:W[i][2]):
        m=W[i][2]+W[i][4]/2
        if ZL and abs(m-ZL[-1][0])<.45*max(W[i][4],ZL[-1][1]):ZL[-1][2].append(i)
        else:ZL.append([m,W[i][4],[i]])
    bl=[]
    for z in ZL:
        a_=min(W[i][1] for i in z[2]);b_=max(W[i][1]+W[i][3] for i in z[2])
        if bl and z[0]-bl[-1][-1][0]<1.75*np.median([W[i][4] for i in z[2]]) and min(b_,bl[-1][-1][4])-max(a_,bl[-1][-1][3])>.5*min(b_-a_,bl[-1][-1][4]-bl[-1][-1][3]):bl[-1].append(z+[a_,b_])
        else:bl.append([z+[a_,b_]])
    for B_ in bl:
        J=[i for z in B_ for i in z[2]];g=sum(len(W[i][0]) for i in J);d=sum(len(W[i][0]) for i in J if i in fertig)
        if len(B_)>1 and g>40 and d<.9*g:
            for i in J:fertig.pop(i,None)
    # Bleibt auf der Seite das meiste gedruckt, fallen einzelne gezeichnete Woerter nur auf: Liedtext und Akkordsymbole je fuer sich
    for akk in(False,True):
        J=[i for i in range(len(W)) if bool(AKK.match(W[i][0]))==akk and any(u.isalpha() for u in W[i][0])]
        for gr_ in([i for i in J if W[i][4]<=1.3*np.median([W[j][4] for j in J])],) if J else ():
            g=sum(len(W[i][0]) for i in gr_);d=sum(len(W[i][0]) for i in gr_ if i in fertig)
            if 0<d<.6*g:
                for i in gr_:fertig.pop(i,None)
    # Strichstaerke: gedruckte zu gezeichneter Tinte ist auf einer Seite fuer alle Woerter gleich. Ausreisser sind im falschen Schnitt (fett, kursiv) gesetzt
    def tinte(r_):
        X,Y,w,h=r_['kasten'];X,Y=max(0,X-3),max(0,Y-3);t=x[Y:Y+h+6,X:X+w+6];m=_bild(r_['formen'],X,Y,t.shape[1],t.shape[0]);return float(t.sum()/max(1,m.sum()))
    ti={i:tinte(r_) for i,r_ in fertig.items()}
    if len(ti)>5:
        mitte=lambda J:float(np.median(np.repeat([ti[i] for i in J],[min(8,len(W[i][0])) for i in J])))
        alle=mitte(list(ti));gr={}
        for i in ti:gr.setdefault((fertig[i]['n'],W[i][4]>1.35*np.median([W[j][4] for j in ti if fertig[j]['n']==fertig[i]['n']])),[]).append(i)
        eig={i:len(J)>5 for J in gr.values() for i in J};mi={i:mitte(J) if len(J)>5 else alle for J in gr.values() for i in J}      # je Schrift eigener Massstab: jede druckt anders kraeftig
        TI.clear();TI.extend((W[i][0],round(ti[i]/mi[i],2),fertig[i]['n'],round(fertig[i]['guete'],3),int(W[i][2])) for i in ti)
        for i in list(ti):
            med=mi[i]
            if .765*med<ti[i]<(1.13 if eig[i] and len(W[i][0])>3 else 1.22)*med:continue
            na=SATZ[i][0];r0=fertig.pop(i);fam=next(v for v in FAM.values() if na in v);best=None
            for b_ in fam:
                if b_==na or not _ort(b_):continue
                SATZ[i]=(b_,None);r_=versuch(i,True)
                if r_ and .84*med<tinte(r_)<1.17*med and r_['guete']>r0['guete']-.02 and (best is None or r_['guete']>best['guete']):best=r_
            if best:fertig[i]=best
            elif .72*med<ti[i]<1.25*med:fertig[i]=r0                 # nichts passt besser und der Abstand ist klein: nicht ein einzelnes Wort als Druck in der Zeile lassen
            if melden is not None:melden.append((W[i][0],'SCHNITT',round(ti[i]/med,2),best['n'] if best else 'Druck',[]))
    kraeftig(x,[fertig[i] for i in sorted(fertig)])
    return [fertig[i] for i in sorted(fertig)]
def kraeftig(x,A):
    """Buchstaben so kraeftig wie im Druck: die Schrift vom Rechner ist oft magerer als die gedruckte. Je Schnitt und Groesse ein gemeinsames Mass (Median)"""
    gr={}
    for a in A:gr.setdefault((a['n'],next((g for g in gr if g[0]==a['n'] and abs(a['grad']/g[1]-1)<.15),(0,a['grad']))[1]),[]).append(a)
    for J in gr.values():
        D=[]
        for a in J:
            X,Y,w,h=a['kasten'];X,Y=max(0,X-3),max(0,Y-3);t=x[Y:Y+h+6,X:X+w+6];m=_bild(a['formen'],X,Y,t.shape[1],t.shape[0]);k_=2*max(1,int(.09*a['grad']))+1
            um=sum(float(np.linalg.norm(np.roll(p,-1,0)-p,axis=1).sum()) for f in a['formen'] for p in f);fl=sum(abs(sum(float(cv2.contourArea(p.astype(np.float32),True)) for p in f)) for f in a['formen']);t=((t>.5)&(cv2.dilate(m,np.ones((k_,k_),np.uint8))>0)).sum();D+=[(float(t)-fl)/max(um,1.)/a['grad']]*min(8,len(a['lage']))
        k=int(round(400*np.clip(np.median(D),0,.04)))                 # Tinte je Umfang: so weit muss der Rand nach aussen
        for a in J:
            a['kraeftiger']=k
            if k:a['formen']=[[p*a['grad']+np.float32([gx,gy]) for p in umriss(a['n'],c,k)] for c,gx,gy in a['lage']]
@functools.lru_cache(None)
def aehnlich(n,c):
    """Zeichen, mit denen c in dieser Schrift verwechselt werden kann"""
    def lege(z):M=np.zeros((T*2,T*2),np.float32);G,a,b=bild(n,z);l=_weite(n,z)/400*T;return cv2.GaussianBlur(cv2.warpAffine(G,np.float32([[1,0,T-l/2-a],[0,1,T*1.3-b]]),(T*2,T*2)),(0,0),3)
    A=lege(c);return [z for z in ALLE if z!=c and _ncc(A,lege(z))>.35 and abs(_weite(n,z)-_weite(n,c))<90]
TI=[]
GLEICHE=[set(z) for z in('lI1|','\'’,.','oO0','-–','cC','sS','vV','wW','xX','zZ','uU','.:;!','kK','pP')]
def _pruefe(g,text,n,s,grund,links,streck):
    """je Buchstabe: beste Lage im engen Fenster, und schlaegt ihn ein anderes Zeichen? -> (zeichen, guete, bestes, vorsprung, x, y)"""
    aus=[];k=s/T;v=max(2,int(.07*s));sg=max(.8,.035*s)
    def lege(c,x,y,X,Y,w,h):
        G,a,b=bild(n,c);return cv2.GaussianBlur(cv2.warpAffine(G,np.float32([[k,0,x-a*k-X],[0,k,y-b*k-Y]]),(w,h),flags=cv2.INTER_LINEAR),(0,0),sg)
    for c,x in _setz(n,text,s):
        if c==' ':continue
        x=links+x*streck;G,a,b=bild(n,c);X,Y=int(x-a*k)-v,int(grund-b*k)-v;w,h=int(G.shape[1]*k)+2*v+2,int(G.shape[0]*k)+2*v+2
        if X-2*v<0 or Y-2*v<0 or Y+h+2*v>g.shape[0] or X+w+2*v>g.shape[1]:return []
        M=lege(c,x,grund,X,Y,w,h);R=cv2.matchTemplate(g[Y-v:Y+h+v,X-v:X+w+v],M,cv2.TM_CCOEFF_NORMED);_,a_,_,(dx,dy)=cv2.minMaxLoc(R);gx,gy=x+dx-v,grund+(dy-v)*.5
        o=int(.8*s);Y2,h2=max(0,int(grund)-o),int(1.1*s);X2,w2=X,w;F=g[Y2:Y2+h2,X2:X2+w2];h2,w2=F.shape;A=_ncc(F,lege(c,gx,gy,X2,Y2,w2,h2));fb,vor=c,0.   # Gegenprobe mit aehnlichen Zeichen im selben Feld
        eig=lege(c,gx,gy,X2,Y2,w2,h2);t_=eig>.6;hoch=float(np.median(F[t_])) if t_.any() else 1.;N=np.clip(F/max(hoch,.2),0,1.2);klar=1.
        for z in aehnlich(n,c):
            B=lege(z,gx+(_weite(n,c)-_weite(n,z))*s/800,gy,X2,Y2,w2,h2);d=_ncc(F,B)-A
            if not any(c in m and z in m for m in GLEICHE):          # nur dort hinsehen, wo sich beide Zeichen unterscheiden
                D=eig-B;su=float(np.abs(D).sum())
                if su>.012*s*s:klar=min(klar,2*float((D*(N-.5)).sum())/su)
            if d>vor:fb,vor=z,d
        aus.append((c,float(a_),fb,float(vor),gx,gy,klar))
    return aus
def einsetzen(x,q,linien=()):
    """-> (x ohne die nachgezeichneten Woerter, Formen je Buchstabe, Woerter)"""
    A=nachzeichnen(x,q,linien=linien);F=[];x=x.copy()
    for a in A:
        X,Y,w,h=a['kasten'];p=int(.15*a['grad'])+2;X0,Y0=max(0,X-p),max(0,Y-p);f=x[Y0:Y+h+p,X0:X+w+p];r=2*int(.09*a['grad'])+3;eng=_bild(a['formen'],X0,Y0,f.shape[1],f.shape[0]);m=cv2.dilate(eng,np.ones((r,r),np.uint8));F+=a['formen']
        # Satzzeichen, das Tesseract nicht mitgelesen hat, bleibt ganz stehen; ebenso Bogen oder Strich dicht ueber oder unter dem Wort
        y_=np.concatenate([p_[:,1] for g_ in a['formen'] for p_ in g_])-Y0;oben,unten=float(y_.min()),float(y_.max())
        n,l,st,_=cv2.connectedComponentsWithStats((f>.25).astype(np.uint8));u=np.bincount(l[eng>0],minlength=n);e_=max(float(p_[:,0].max()) for g_ in a['formen'][-1:] for p_ in g_)-X0
        fest=(u<.1*st[:,4])&(st[:,4]>.004*a['grad']**2)&((st[:,0]+st[:,2]/2>e_)|(st[:,1]+st[:,3]/2>unten)|(st[:,1]+st[:,3]/2<oben));fest[0]=False;fest=cv2.dilate(fest[l].astype(np.uint8),np.ones((3,3),np.uint8))>0;alt=f.copy();f[m>0]=0
        # lose Kruemel der alten Buchstaben
        n,l,st,_=cv2.connectedComponentsWithStats((f>.1).astype(np.uint8));k=(st[:,4]<.004*a['grad']**2);k[0]=False;f[k[l]]=0;f[fest]=alt[fest]
    return x,F,A
