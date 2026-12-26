"""Kuenstliche Seite: Vorzeichnungen aller Schluessel zeichnen, verschmieren, verrauschen, wieder lesen."""
import sys,os,cv2,numpy as np
HIER=os.path.dirname(os.path.abspath(__file__));sys.path[:0]=[HIER,os.path.join(HIER,'..','..','..','restorer','aufbereitung')]
import schluessel as C,vorzeichnung as V
Q=24                                                                  # Linienabstand in Pixeln wie bei groben Scans
def seite(zeilen,schrift='Leland',dx=1.0,note=None,saat=1,nah=None,sauber=False):
    """zeilen: [(schluessel,art,anzahl)]; note=(art,Hoehe): Vorzeichen vor der ersten Note, weiter rechts"""
    H,W=int(len(zeilen)*10*Q+4*Q),40*Q;B=np.zeros((H*4,W*4),np.uint8);li=[];sc=[]
    def setzen(code,x,y,s=schrift):
        cv2.fillPoly(B,[np.round((p*Q+[x,y])*4).astype(np.int32) for p in C.umrisse(s,code)],255)
    for i,(schl,art,n) in enumerate(zeilen):
        y0=(5+10*i)*Q;ys=[y0+j*Q for j in range(5)];li.append((Q,W-Q,ys,Q))
        for y in ys:cv2.line(B,(Q*4,y*4),((W-Q)*4,y*4),255,int(.11*Q*4))
        code,linie=C.ZEICHEN[schl];cx=2*Q;setzen(code,cx,ys[linie]);sc.append(dict(l=i,art=schl,schrift=schrift,g=(1.,1.),guete=.95,x=cx,y=ys[linie],h=Q,sicher=True))
        for j,h in enumerate(V.hoehen(art,schl)[:n]):setzen(V.CODE[art],cx+(3.3+j*dx)*Q,y0+h*Q)
        x=cx+(3.3+n*dx+2.2)*Q
        if note:setzen(V.CODE[note[0]],x,y0+note[1]*Q);x+=1.4*Q
        if nah and nah[0]==i:setzen(V.CODE['be'],cx+3.5*Q,y0+2*Q);x=cx+4.6*Q      # Vorzeichen dicht hinter dem Schluessel
        h=2. if nah else note[1] if note else 2.;setzen(0xE0A4,x,y0+h*Q)
    O=cv2.resize(B,(W,H),interpolation=cv2.INTER_AREA).astype(np.float32)/255;O=cv2.GaussianBlur(O,(0,0),1.2)
    O=np.clip(O+np.random.default_rng(saat).normal(0,.08,O.shape).astype(np.float32),0,1)
    if sauber:O=(cv2.resize(B,(W,H),interpolation=cv2.INTER_AREA)>127).astype(np.float32)      # Schwarzweissscan: Papier genau 0
    return O,li,sc
def pruefe(name,zeilen,**kw):
    O,li,sc=seite(zeilen,**kw);E={e['l']:e for e in V.finde(O,Q,li,.11,sc)};richtig=sicher=falsch=0
    for i,(_,art,n) in enumerate(zeilen):
        e=E.get(i);gel=(e['art'],e['anzahl']) if e else (art,0);ok=gel==(art,n);richtig+=ok
        if e and e['sicher']:sicher+=1;falsch+=not ok
    soll=sum(n>0 for *_,n in zeilen);print(f'{name}: richtig {richtig}/{len(zeilen)}, sicher {sicher}/{soll}, falsch-sicher {falsch}')
    return richtig,sicher,falsch,len(zeilen),soll
if __name__=='__main__':
    R=[]
    for art in('be','kreuz'):
        for n in range(1,8):
            R.append(pruefe(f'{n} {art}',[('violin',art,n),('bass',art,n),('alt',art,n),('tenor',art,n)],schrift='Leland' if n%2 else 'Bravura',dx=1.0 if art=='be' else 1.1,saat=n))
    R.append(pruefe('keine, mit b vor der ersten Note',[('violin','be',0),('bass','be',0),('violin','be',0)],note=('be',2.)))
    R.append(pruefe('2 be, mit b vor der ersten Note',[('violin','be',2),('bass','be',2),('violin','be',2)],note=('be',2.5)))
    R.append(pruefe('transponierende Zeile',[('violin','kreuz',2),('violin','be',1),('violin','be',1),('bass','be',1)],dx=1.05))
    R.append(pruefe('keine, eine Zeile mit b dicht am Schluessel',[('violin','be',0)]*4,nah=(1,)))
    for art in('be','kreuz'):
        for n in(1,3,5):R.append(pruefe(f'sauber {n} {art}',[('violin',art,n),('bass',art,n),('violin',art,n),('bass',art,n)],sauber=True))
    a=np.sum(R,0);print(f'gesamt: richtig {a[0]}/{a[3]}, sicher {a[1]}/{a[4]}, falsch-sicher {a[2]}')
    assert a[2]==0 and a[0]>=.95*a[3] and a[1]>=.8*a[4]
