"""Vorzeichnung (Tonart) am Zeilenanfang als Ganzes einpassen: Reihenfolge und Tonhoehe stehen je Schluessel fest; gesucht sind Art, Anzahl,
Abstand, Schrift und Groesse, gemeinsam ueber alle Zeilen der Seite. Gezeichnet (sicher) wird nur, was der Druck deckt und ohne Rest erklaert."""
import cv2,numpy as np,functools
import schluessel as C
S=C.S;H0,H1=C.H0,C.H1                                                 # Feld wie beim Schluessel: S Pixel je Linienabstand
X0,X1=1.6,16.                                                         # Feld ab Schluesselanfang in q
CODE=dict(be=0xE260,aufl=0xE261,kreuz=0xE262)
# Hoehe der Zeichen in Linienabstaenden unter der obersten Linie (Violinschluessel), in der festen Reihenfolge h e a d g c f bzw. f c g d a e h
BE=(2.,.5,2.5,1.,3.,1.5,3.5);KREUZ=(0.,1.5,-.5,1.,2.5,.5,2.)
VERSATZ=dict(violin=0.,bass=1.,alt=.5,tenor=-.5)
def hoehen(art,schl):
    if schl=='tenor' and art=='kreuz':return (3.,1.,2.5,.5,2.,0.,1.5)      # einzige Ausnahme der Oktavlagen
    return tuple(y+VERSATZ[schl] for y in (BE if art=='be' else KREUZ))
GR=tuple((g,b) for g in(.9,.97,1.04,1.11) for b in(.9,1.,1.1,1.22))       # Groesse, zusaetzliche Breite
DX=np.arange(.65,1.56,.05)                                            # Abstand der Zeichen in q: eng gestochen bis weit
ANF=(2.4,5.2)                                                         # erstes Zeichen: hinter dem Schluessel (knapp 3 q breit)
SOCKEL=.45                                                            # ab dieser Guete zaehlt ein weiteres Zeichen als vorhanden
DA=.4;DECK=.4                                                         # so viel Tinte muss unter dem Muster liegen / vom Kern jedes Zeichens gedruckt sein
@functools.lru_cache(20000)
def _muster(schrift,art,g,br,y,d):
    """ein Zeichen auf Hoehe y im Feld, Linien ueberbrueckt -> Ausschnitt, Lage des Bezugspunkts darin, ungebrueckte Tinte"""
    G,x,yy=C.glyph(schrift,CODE[art]);T=80;ox,oy=2.*S,(y-H0)*S;M=np.float32([[g*br*S/T,0,ox-x*g*br*S/T],[0,g*S/T,oy-yy*g*S/T]])
    F=cv2.warpAffine(G,M,(5*S,int((H1-H0)*S)),flags=cv2.INTER_AREA);ys,xs=np.nonzero(F>.2);p=int(.12*S);a,e,o,u=xs.min()-p,xs.max()+p+1,max(0,ys.min()-p),min(F.shape[0],ys.max()+p+1)
    return C._ohne(cv2.GaussianBlur(F,(0,0),1.1),d)[o:u,a:e].copy(),ox-a,oy-o,o,F[o:u,a:e].copy()
def _feld(O,cx,ys,d):
    g=(ys[-1]-ys[0])/4;M=np.float32([[g/S,0,cx+X0*g],[0,g/S,ys[0]+H0*g]])
    F=cv2.warpAffine(cv2.GaussianBlur(np.minimum(O,1).astype(np.float32),(0,0),max(.4,.35*g/S)),M,(int((X1-X0)*S),int((H1-H0)*S)),flags=cv2.INTER_LINEAR|cv2.WARP_INVERSE_MAP);return C._ohne(F,d)
def _antwort(F,m,ox,o):
    """beste Guete je Lage x des Bezugspunkts im Feld, Hoehe hoechstens .22 q neben dem Sollplatz"""
    r=int(.22*S);aus=np.full(F.shape[1],-1.,np.float32);dy=np.zeros(F.shape[1],int);a=max(0,o-r);W=F[a:o+m.shape[0]+r]
    if W.shape[0]<m.shape[0]:return aus,dy
    R=cv2.matchTemplate(W,m,cv2.TM_CCOEFF_NORMED);R[~np.isfinite(R)]=-1
    R[cv2.matchTemplate(W,m,cv2.TM_CCORR)<DA*float((m*m).sum())]=-1      # leeres Papier hat keine Streuung, dort ist die Guete Zufall
    k=int(round(ox));n=min(R.shape[1],len(aus)-k);j=R[:,:n].argmax(0);aus[k:k+n]=R[j,np.arange(n)];dy[k:k+n]=j+a-o;return aus,dy
def _zeile(F,art,schl,schrift,g,br,d):
    """-> Antworten (7 Zeichen x Feldbreite), um .1 q Spiel verbreitert; dazu die rohen"""
    R=[];D=[]
    for y in hoehen('be' if art=='aufl' else art,schl):
        m,ox,oy,o,_=_muster(schrift,art,g,br,y,d);a,dy=_antwort(F,m,ox,o);R.append(a);D.append(dy)
    R=np.stack(R);return cv2.dilate(R,np.ones((1,5),np.uint8)),R,D
def _kette(B,dx):
    """bei festem Abstand: je Anfang und Anzahl die Summe der Gueten ueber dem Sockel -> (Wert, Anfang, Anzahl)"""
    a,e=int((ANF[0]-X0)*S),int((ANF[1]-X0)*S);W=B.shape[1]
    v=np.array([int(round(i*dx*S)) for i in range(7)]);P=B[np.arange(7)[:,None],np.minimum(np.arange(a,e)+v[:,None],W-1)];K=np.cumsum(P-SOCKEL,0);n,x=np.unravel_index(int(K.argmax()),K.shape)
    return (float(K[n,x]),a+int(x),int(n)+1) if K[n,x]>0 else (0.,a,0)
def _lesen(F,schl,d,art,wahl_):
    """Schrift, Groesse und Abstand gemeinsam fuer die Zeilen F -> (schrift,g,br), dx, Wert"""
    best=(-1.,None,1.)
    for k in wahl_:
        T=[_zeile(f,art,s,*k,d)[0] for f,s in zip(F,schl)];W=np.array([sum(_kette(B,dx)[0] for B in T) for dx in DX])
        W=W-.02*abs(k[2]-1)-.02*np.abs(DX-1.)          # bei Gleichstand die uebliche Form
        j=int(W.argmax())
        if W[j]>best[0]:best=(float(W[j]),k,float(DX[j]))
    return best[1],best[2],best[0]
def _glieder(B,R,D,x,n,dx):
    """je Zeichen die genaue Lage -> [(x im Feld, dy in Pixeln, Guete)]"""
    aus=[]
    for i in range(n):
        c=min(x+int(round(i*dx*S)),R.shape[1]-1);a=max(0,c-2);j=a+int(R[i,a:c+3].argmax());aus.append((j,int(D[i][j]),float(R[i,j])))
    return aus
def _deckung(F,art,schl,k,d,G):
    """schwaechstes Zeichen: welcher Anteil seines Kerns ist wirklich gedruckt"""
    H=hoehen(art,schl);aus=1.
    for i,(x,dy,_) in enumerate(G):
        _,ox,oy,o,U=_muster(k[0],art,k[1],k[2],H[i],d);a,b=int(round(x-ox)),o+dy;W=F[max(0,b):b+U.shape[0],max(0,a):a+U.shape[1]]
        aus=min(aus,float((W[U>.6]>.35).mean()) if W.shape==U.shape and (U>.6).any() else 0.)
    return aus
def _rest(F,art,schl,k,d,G,links):
    """unerklaerte Tinte: Anteil im Bereich der Zeichen, Tinte dicht rechts davon und dicht links davor (ab Schluesselende 'links')"""
    M=np.zeros(F.shape,np.float32);H=hoehen(art,schl)
    for i,(x,dy,_) in enumerate(G):
        _,ox,oy,o,U=_muster(k[0],art,k[1],k[2],H[i],d);a,b=int(round(x-ox)),o+dy
        if a<0 or b<0 or a+U.shape[1]>M.shape[1] or b+U.shape[0]>M.shape[0]:return 1.,1.,1.,None
        M[b:b+U.shape[0],a:a+U.shape[1]]=np.maximum(M[b:b+U.shape[0],a:a+U.shape[1]],U)
    ys,xs=np.nonzero(M>.5);x0,x1,y0,y1=xs.min(),xs.max()+1,ys.min(),ys.max()+1
    weit=cv2.dilate((M>.2).astype(np.uint8),cv2.getStructuringElement(2,(9,9)))>0;T=(F>.4)&~weit
    for i in range(5):                                                 # an den Linien ist nichts messbar
        y=int(round((i-H0)*S));n=max(2,int(np.ceil(d/2*S+1)));T[y-n:y+n+1]=False
    la=max(x0-int(.3*S),links+int(.15*S));r=float(T[y0:y1,la:x1].sum())/max((M>.5).sum(),1)
    sy=slice(int(-H0*S)-int(.5*S),int((4-H0)*S)+int(.5*S))             # Spalten ueber die Hoehe des Systems
    def spalte(a,b):                                                   # laengster zusammenhaengender Lauf (in Linienabstaenden); Koernung zaehlt so nicht
        lauf=best=0
        for zl in ((F[sy,a:b]>.4)&~weit[sy,a:b]) if b>a else ():lauf=(lauf+1)*zl;best=max(best,int(np.max(lauf,initial=0)))
        return best/S
    return r,spalte(x1+1,x1+int(.3*S)),spalte(max(la,x0-int(.3*S)),x0-1),M
def finde(O,q,linien,dicke,schluessel):
    """-> [dict(l,art,anzahl,sicher,guete,teile=[dict(schrift,code,g,br,x,y,h)],werte)] je Zeile mit Schluessel und Fund; x,y = Bezugspunkte im Bild"""
    d=round(float(dicke),2);Z=[]
    for z in schluessel:
        ys=linien[z['l']][2];h=(ys[-1]-ys[0])/4;Z.append(dict(s=z,l=z['l'],schl=z['art'],h=h,y0=ys[0],cx=z['x'],F=_feld(O,z['x'],ys,d),
            links=int((np.vstack(C.formen(z))[:,0].max()-z['x'])/h*S-X0*S)))
    if not Z:return []
    # Schrift je Art an den Zeilen waehlen, die fuer diese Art am besten antworten (bei Tonartwechsel sind das nicht dieselben); 6 genuegen
    wahl_={};sv=[z['schl'] for z in Z]
    for art in CODE:
        grob=[(s,g,b) for s in C.SCHRIFT for g,b in((.97,1.),(.97,1.15),(1.07,1.08))];best=np.zeros(len(Z))
        for k in grob:
            for i,z in enumerate(Z):
                B=_zeile(z['F'],art,z['schl'],*k,d)[0];best[i]=max(best[i],max(_kette(B,v)[0] for v in DX[::2]))
        vor=np.argsort(-best,kind='stable')[:6];Fv=[Z[i]['F'] for i in vor];s_=[sv[i] for i in vor]
        w={s:_lesen(Fv,s_,d,art,[k for k in grob if k[0]==s])[2] for s in C.SCHRIFT};zwei=sorted(w,key=w.get)[::-1][:2];wahl_[art]=_lesen(Fv,s_,d,art,[(s,g,b) for s in zwei for g,b in GR])
    for z in Z:
        z['a']={}
        for art in CODE:
            k,dx,_=wahl_[art];B,R,D=_zeile(z['F'],art,z['schl'],*k,d);w=max((_kette(B,v)+(float(v),) for v in DX if abs(v-dx)<.12),key=lambda w:w[0]-.3*abs(w[3]-dx))
            G=_glieder(B,R,D,w[1],w[2],w[3]);weiter=0.
            for v in DX:                                               # steht dahinter doch noch eins? (auch mit etwas anderem Abstand)
                if w[2]<7 and G and abs(v-w[3])<.22:
                    c=G[-1][0]+int(round(v*S));weiter=max(weiter,float(B[w[2],min(c,B.shape[1]-1)]))
            z['a'][art]=dict(wert=w[0],n=w[2],dx=w[3],G=G,weiter=weiter,k=k)
        R_=sorted(z['a'],key=lambda a:-z['a'][a]['wert']);z['art']=R_[0];a=z['a'][R_[0]];z['n']=a['n'];z['abstand']=a['wert']-z['a'][R_[1]]['wert']
    stimmen={}
    for z in Z:
        a=z['a'][z['art']]
        if z['n'] and min(g[2] for g in a['G'])>.5:stimmen[z['art'],z['n']]=stimmen.get((z['art'],z['n']),0)+1
    aus=[]
    for z in Z:
        a=z['a'][z['art']];n,art,G=z['n'],z['art'],a['G']
        if not n:continue
        m=float(np.mean([g[2] for g in G]));mi=min(g[2] for g in G);r,re,li,_=_rest(z['F'],art,z['schl'],a['k'],d,G,z['links'])
        mit=stimmen.get((art,n),0);deck=_deckung(z['F'],art,z['schl'],a['k'],d,G);gleich=mit>=2 and mit>=.5*sum(v for (a_,_),v in stimmen.items() if a_==art)
        # rechts und links: eine senkrechte Spalte Tinte ab .6 Linienabstand waere ein Strich oder Bauch eines weiteren Zeichens
        frei=deck>=DECK and r<.22 and re<.6 and li<.6 and a['weiter']<.5
        klar=z['abstand']>max(.1,.06*n)
        gut=gleich and m>.64 and mi>.5 or m>.77 and mi>.66
        # ein einzelnes Zeichen sieht wie ein Vorzeichen vor der ersten Note aus: es muss sich in den Zeilen wiederholen
        if n==1:gut=gleich and mit>=.4*len(Z) and m>.72
        # ein unsicher erkannter Schluessel wird durch die Tonhoehen bestaetigt: die Zeichen sitzen nur beim richtigen Schluessel auf ihrem Platz
        sicher=bool(art!='aufl' and gut and frei and klar and (z['s']['sicher'] or gleich and m>.72 and mi>.6 and z['s']['guete']>.6))
        H=hoehen('be' if art=='aufl' else art,z['schl']);k=a['k'];h=z['h']
        teile=[dict(schrift=k[0],code=CODE[art],g=k[1],br=k[2],x=z['cx']+(X0+x/S)*h,y=z['y0']+(H[i]+dy/S)*h,h=h) for i,(x,dy,_) in enumerate(G)]
        aus.append(dict(l=z['l'],art=art,anzahl=n,sicher=sicher,guete=round(m,3),teile=teile,schl=z['schl'],
            werte=dict(deck=round(deck,2),mi=round(mi,2),abstand=round(z['abstand'],2),rest=round(r,2),rechts=round(re,2),links=round(li,2),weiter=round(a['weiter'],2),mit=mit,dx=round(a['dx'],2))))
    # eine Zeile, die von der sicheren Mehrheit derselben Seite abweicht, braucht eine sehr gute eigene Passung (transponierende Stimme, Tonartwechsel)
    for z in aus:
        andere=[u for u in aus if u['sicher'] and u is not z]
        if z['sicher'] and andere and not any(u['art']==z['art'] and u['anzahl']==z['anzahl'] for u in andere) and (z['guete']<=.77 or z['werte']['mi']<=.66):z['sicher']=False
    return aus
def formen(z):
    return [p*np.float32([t['g']*t['br'],t['g']])*t['h']+np.float32([t['x'],t['y']]) for t in z['teile'] for p in C.umrisse(t['schrift'],t['code'])]
def maske(z,q,form,rand=.2):
    """Flaeche, die aus dem Rest geloescht wird: die Zeichen samt Rand, zugelaufene Zwischenraeume eingeschlossen"""
    m=np.zeros(form,np.uint8)
    for t in z['teile']:
        F=formen(dict(teile=[t]));A=np.vstack(F);x0,y0=np.maximum(0,A.min(0)-q).astype(int);x1,y1=(A.max(0)+q).astype(int)+1
        e=np.zeros(m[y0:y1,x0:x1].shape,np.uint8);cv2.fillPoly(e,[np.round(f-[x0,y0]).astype(np.int32) for f in F],1);r=2*int(round(rand*q))+1;r2=2*int(round(.3*q))+1
        m[y0:y1,x0:x1]|=cv2.dilate(e,cv2.getStructuringElement(2,(r,r)))|cv2.morphologyEx(e,cv2.MORPH_CLOSE,cv2.getStructuringElement(2,(r2,r2)))
    return m>0
