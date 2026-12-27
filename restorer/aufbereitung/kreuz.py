"""Kreuze als Ganzes erkennen: zwei schraege Querbalken, zwei senkrechte Striche. Form je Seite als Median, unklare bleiben Druck."""
import cv2,numpy as np
# Form p: bw Balkenbreite, bt Balkendicke, sl Steigung, g Balkenabstand, dx halber Strichabstand, vt Strichdicke, vh Strichhoehe, so Versatz rechts (alles in q)
START=dict(bw=1.0,bt=.26,sl=.28,g=1.0,dx=.2,vt=.12,vh=2.6,so=.2)
AUFL=dict(bw=.68,bt=.26,sl=.28,g=1.0,dx=.28,vt=.12,vh=2.7,so=0.)                 # Aufloesungszeichen: Balken nur zwischen den Strichen
DECK=.17                                                             # so viel jedes Teils muss gedruckt sein
def _weich(a,b):
    v=b-np.abs(a);v+=.5;return v.clip(0,1,out=v)                     # ohne Zwischenfelder, millionenfach aufgerufen
E3=np.eye(3)*1e-3
def teile(p,q,dx,dy,YX):
    """weich gezeichnete Teile: Balken, linker, rechter Strich; Mittelpunkt (dx,dy) im Feld"""
    yy,xx=YX;x,y=xx-dx,yy-dy;s=-p['sl']*x;f=_weich(x,p['bw']*q/2)
    if p.get('art')=='n':
        f=_weich(x,p['dx']*q+p['vt']*q/2);lang=(p['vh']/2+p['g']/2)*q/2;mitte=(p['vh']/2-p['g']/2)*q/2;B=np.maximum(_weich(y+p['g']*q/2-s,p['bt']*q/2),_weich(y-p['g']*q/2-s,p['bt']*q/2))*f
        return B,_weich(x+p['dx']*q,p['vt']*q/2)*_weich(y+mitte,lang),_weich(x-p['dx']*q,p['vt']*q/2)*_weich(y-mitte,lang)
    bar=np.maximum(_weich(y+p['g']*q/2-s,p['bt']*q/2),_weich(y-p['g']*q/2-s,p['bt']*q/2))*f
    st=lambda v:_weich(x-v*p['dx']*q,p['vt']*q/2)*_weich(y+v*p['so']*q/2,p['vh']*q/2)
    return bar,st(-1),st(1)
def messpunkte(F,w,YX):
    """nur die gueltigen Punkte, je Feld einmal: Koordinaten, Druck und dessen Streuung"""
    y=F[w];v=y-y.mean();return (YX[0][w],YX[1][w]),y,max((v*v).sum(),1e-6)
def passt(P,p,q,dx,dy):
    """Druckbild an den Messpunkten P als Summe der drei Teile (Staerken frei) -> (Uebereinstimmung, Staerken)"""
    YX,y,streu=P;B,L,R=teile(p,q,dx,dy,YX);frei=1-B;L=L*frei;R=R*frei;M=np.stack([B,L,R],1);T=M.T;a=np.linalg.solve(T@M+E3,T@y).clip(0,1.1)
    r=y-M@a;return 1-float(np.add.reduce(r*r)/streu),a
def _feld(O,cx,cy,q,zeilen):
    h,b=int(1.75*q),int(.95*q);x0,y0=int(round(cx))-b,int(round(cy))-h
    if x0<0 or y0<0 or x0+2*b+1>O.shape[1] or y0+2*h+1>O.shape[0]:return None
    s=(slice(y0,y0+2*h+1),slice(x0,x0+2*b+1));F=np.minimum(O[s],1);w=~zeilen[s];return F,w,x0,y0,np.mgrid[0:2*h+1,0:2*b+1].astype(np.float32)
def einpassen(O,cx,cy,q,zeilen,p,frei=(),runden=3,eng=False):
    f=_feld(O,cx,cy,q,zeilen)
    if f is None:return None
    F,w,x0,y0,YX=f;w=w&(np.abs(YX[1]-cx+x0)<p['bw']*q/2+.08*q) if eng else w;p=dict(p);dx,dy=cx-x0,cy-y0;P=messpunkte(F,w,YX);alt_={}
    def mass(p,dx,dy):                                               # die Suche prueft viele Lagen mehrfach; der Typ zaehlt mit, er bestimmt die Rechengenauigkeit
        k=(dx,type(dx),dy,type(dy),*p.values(),*map(type,p.values()));e=alt_.get(k)
        if e is None:e=alt_[k]=passt(P,p,q,dx,dy)
        return e
    be,a=mass(p,dx,dy)
    st=dict(bw=.08,bt=.04,sl=.06,g=.05,dx=.04,vt=.03,vh=.15,so=.1);gr=dict(bw=(.75,1.35),bt=(.2,.45),sl=(.14,.6),g=(.8,1.2),dx=(.12,.42),vt=(.06,.2),vh=(1.9,3.2),so=(0,.6));sch=.14*q
    for r in range(runden):
        for _ in range(4):
            alt=be
            for ax in(0,1):
                for d in(-sch,sch):
                    n=mass(p,dx+d*(ax==0),dy+d*(ax==1))
                    if n[0]>be+1e-4:be,a=n;dx+=d*(ax==0);dy+=d*(ax==1)
            for k in frei:
                for d in(-st[k],st[k]):
                    z=dict(p);z[k]=float(np.clip(z[k]+d/2**r,*gr[k]));z['bw']=2*z['dx']+z['vt'] if z.get('art') else z['bw'];n=mass(z,dx,dy)
                    if n[0]>be+1e-4:be,a=n;p=z
            if be<alt+1e-3:break
        sch/=2
    return dict(x=x0+dx,y=y0+dy,p=p,guete=be,a=a)
def kandidaten(O,q,zeilen,art=''):
    """Stellen mit zwei schraegen kurzen Balken uebereinander"""
    f_=min(1.,13/q)                                                  # Suche in kleiner Aufloesung, genau wird es beim Einpassen
    if f_<1:
        g=(round(O.shape[1]*f_),round(O.shape[0]*f_));O=cv2.resize(np.minimum(O,1).astype(np.float32),g,interpolation=cv2.INTER_AREA);zeilen=cv2.resize(zeilen.astype(np.float32),g,interpolation=cv2.INTER_AREA)>.6;q=q*f_
    X=np.minimum(O,1).copy();X[zeilen]=np.nan;gut=(~zeilen).astype(np.float32);X=np.nan_to_num(X).astype(np.float32)
    def mit(poly):
        r=int(1.3*q);k=np.zeros((2*r+1,)*2,np.float32);cv2.fillPoly(k,[np.round((np.array(poly)*q+r)*16).astype(np.int32)],1,cv2.LINE_AA,4);return cv2.filter2D(X,-1,k,borderType=cv2.BORDER_CONSTANT)/np.maximum(cv2.filter2D(gut,-1,k,borderType=cv2.BORDER_CONSTANT),.25*k.sum())
    bal=lambda y,b,t,sl=.28,x=0:[(x-b/2,y+sl*b/2-t/2),(x+b/2,y-sl*b/2-t/2),(x+b/2,y-sl*b/2+t/2),(x-b/2,y+sl*b/2+t/2)]
    if art=='n':
        o,u=mit(bal(-.5,.5,.2)),mit(bal(.5,.5,.2));L=mit([(-.35,-1.25),(-.21,-1.25),(-.21,-.7),(-.35,-.7)]);R=mit([(.35,1.25),(.21,1.25),(.21,.7),(.35,.7)]);S=np.minimum(o,u)-.6*mit(bal(0,.25,.3))-.4*np.minimum(1,mit(bal(-.5,.25,.3,x=-.65)))+.3*np.minimum(L,R)
        m=(S==cv2.dilate(S,np.ones((int(.7*q)|1,)*2,np.uint8)))&(S>.3);return [(int((x+.5)/f_),int((y+.5)/f_),float(S[y,x])) for y,x in np.argwhere(m)]
    o,u=mit(bal(-.5,.85,.2)),mit(bal(.5,.85,.2));mi=mit(bal(0,.3,.3,x=-.42))+mit(bal(0,.3,.3,x=.42));aus=(mit(bal(-.5,.25,.3,x=-.82))+mit(bal(.5,.25,.3,x=.82)))/2;ob=(mit(bal(-1.0,.3,.25,x=-.45))+mit(bal(1.0,.3,.25,x=.45)))/2
    S=np.minimum(o,u)-.5*mi*.5-.4*aus-.4*ob;m=(S==cv2.dilate(S,np.ones((int(.7*q)|1,)*2,np.uint8)))&(S>.24);return [(int((x+.5)/f_),int((y+.5)/f_),float(S[y,x])) for y,x in np.argwhere(m)]
def _ohren(O,z,q,zeilen):
    """Kontrast der vier Strichenden ausserhalb der Balken: lo, lu, ro, ru"""
    p=z['p'];r=[];k=int(round(.3*q))
    for v in(-1,1):
        x=z['x']+v*p['dx']*q;c=z['y']-v*p['so']*q/2
        for u in(-1,1):
            a,b=sorted((z['y']+u*(p['g']/2+p['bt']/2+.16)*q,c+u*(p['vh']/2-.12)*q));a,b=int(a),int(b)+1;xi=int(round(x));t=slice(a,b);f=~zeilen[t,xi]
            if f.sum()<3 or v*u and xi-k<0:r.append(0.);continue
            m=O[t,xi-1:xi+2].max(1);j=xi+v*k;j_=xi+v*int(round(.2*q))
            r.append(max(float(np.median((m-O[t,g])[f])) for g in((j,j_) if .2*q>4 else (j,))))      # .2q: dicht daneben kann ein Notenhals stehen
    return r
def _balken_da(O,z,q,zeilen):
    """beide Querbalken muessen auch aussen, neben den Strichen und abseits der Notenlinien, gedruckt sein"""
    p=z['p'];n=[];r=1.6*q;x0,y0=int(z['x']-r),int(z['y']-r);yy,xx=np.mgrid[0:int(2*r)+1,0:int(2*r)+1]+np.array([y0,x0])[:,None,None]
    if x0<0 or y0<0 or yy.max()>=O.shape[0] or xx.max()>=O.shape[1]:return False
    x=xx-z['x'];y=yy-z['y']+p['sl']*x;v=O[yy,xx];ok=~zeilen[yy,xx]&(np.abs(x)<p['bw']*q/2-1)&(np.abs(np.abs(x)-p['dx']*q)>p['vt']*q/2+1)
    for u in(-1,1):
        for seite in(-1,1):
            m=ok&(np.abs(y-u*p['g']*q/2)<p['bt']*q/2-.5)&(x*seite>0)
            if m.sum()>=4:n.append(float(np.median(v[m])))
    return len(n)<2 or float(np.median(n))>.4*float(np.quantile(v[np.abs(xx-z['x'])<p['bw']*q/2],.97))
def _zwei_striche(z):
    """beide senkrechten Striche sind gedruckt und ragen aus den Balken heraus; Viertelpause, Taktstrich auf Linien und Hals neben Ziffern haben nur einen"""
    a,o=z['a'],z['ohren'];return min(a[1],a[2])>.3*max(a[1],a[2]) and min(max(o[:2]),max(o[2:]))>.1*max(o)
def _ohne_pausen(O,q,linien,dicke,Z):
    """schmal gestochene Viertelpausen gleichen einem Kreuz mit engen Strichen: wo eine Pause sicher und klar besser passt, steht kein Kreuz"""
    import pausen;R=pausen.finde(O,q,linien,dicke,nur=('viertel',))
    return [z for z in Z if not any(abs(r['x']+.5*q-z['x'])<.9*q and abs(r['y']-z['y'])<1.2*q and r['guete']>z['guete']+.1 for r in R)]
def finde(O,q,linien,dicke=.1):
    zeilen=np.zeros(O.shape,bool);nah=np.zeros(O.shape[0],bool);S=[]
    for x0,x1,ys,_ in linien:
        for v in ys:zeilen[int(v-.1*q):int(v+.1*q)+2,int(x0):int(x1)]=True
        S.append((x0,x1,ys[0]-3.2*q,ys[-1]+3.2*q))
    K=[k for k in kandidaten(O,q,zeilen) if any(a-q<k[0]<b+q and c<k[1]<d for a,b,c,d in S)];Z=[]
    for x,y,_ in K:
        g=einpassen(O,x,y,q,zeilen,START,(),2)                          # grob vorpruefen
        if g is None:continue
        z=einpassen(O,g['x'],g['y'],q,zeilen,START,('bw','bt','sl','g','dx','vt','vh','so')) if g['guete']>=.25 and g['a'][0]>=.25 else None
        if z and z['guete']>.45 and z['a'][0]>.35:z['ohren']=_ohren(O,z,q,zeilen);Z.append(z);continue
        z=einpassen(O,x,y,q,zeilen,START,(),2,True)                     # dicht an einem Kopf: nur die eigene Breite ansehen
        if z and z['guete']>.45 and z['a'][0]>.35:z['ohren']=_ohren(O,z,q,zeilen);z['nah']=True;Z.append(z)
    def sicher(z,g):
        l,r=min(z['ohren'][:2]),min(z['ohren'][2:]);p=z['p']
        # Balken muessen staerker sein als die Striche duenn sind, sonst ist es ein Taktstrich auf Notenlinien; der Balken selbst muss ueberall gedruckt sein
        return bool(z['a'][0]>.55*max(z['a']) and _balken_da(O,z,q,zeilen)) and bool(g>.75 and z['a'][0]>.4 or g>.6 and max(l,r)>.06 or g>.47 and max(l,r)>.25 or g>.47 and min(z['ohren'])>.08)
    am_rand=lambda p:(p['bt']<.215)+(p['sl']<.155)+(p['bw']<.77)+(p['vh']>3.15)>=2
    Z=[z for z in Z if not _doppelstrich(O,z,q,zeilen)]
    if any(z['guete']>.47 for z in Z):Z=_ohne_pausen(O,q,linien,dicke,Z)
    klar=[z for z in Z if not z.get('nah') and z['guete']>.7 and z['a'][0]>.4 and max(min(z['ohren'][:2]),min(z['ohren'][2:]))>.05 and not am_rand(z['p'])]
    klar=[z for z in klar if min(z['a'][1:])>.03]                      # fehlt ein Strich spurlos, ist es ein Taktstrich oder Hals auf Notenlinien
    if not klar:return [],Z
    P={k:float(np.median([z['p'][k] for z in klar])) for k in START};aus=[]
    for z in Z:
        n=einpassen(O,z['x'],z['y'],q,zeilen,P)
        if n is None:continue
        n['ohren']=_ohren(O,n,q,zeilen);n['frei']=z['guete'];n['sicher']=sicher(n,n['guete']) and not am_rand(z['p'])
        if z.get('nah'):n['sicher']=False
        if not n['sicher'] and (n['guete']<.72 or z.get('nah')):                       # Notenkopf oder Nachbarzeichen im Feld: nur die eigene Breite ansehen
            m=einpassen(O,n['x'],n['y'],q,zeilen,P,(),3,True)
            if m:
                m['ohren']=_ohren(O,m,q,zeilen);o_=m['ohren'];m['frei']=z['guete'];m['sicher']=bool((m['guete']>.66 and max(min(o_[:2]),min(o_[2:]))>.25 or m['guete']>.8 and min(m['a'])>.5*max(m['a'])) and m['a'][0]>.55*max(m['a']) and _balken_da(O,m,q,zeilen) and not am_rand(z['p']))
                if m['sicher']:n=m
        if (n['sicher'] or not z.get('nah')) and n['guete']>.4 and not am_rand(z['p']) and not any(abs(n['x']-u['x'])<.6*q and abs(n['y']-u['y'])<.6*q for u in aus):aus.append(n)
    # Fehlt einer der beiden Striche, muss der Rest sehr gut passen, oder daneben steht ein gut passendes Kreuz derselben Vorzeichnung. Sonst koennte es eine Pause sein
    halt=[n for n in aus if n['sicher'] and n['guete']>.7]
    for n in aus:
        if n['sicher'] and not _zwei_striche(n) and n['guete']<=.7 and not any(u is not n and abs(u['x']-n['x'])<1.7*q and abs(u['y']-n['y'])<3*q for u in halt):n['sicher']=False
    return aus,Z
def aufloeser(O,q,linien,kreuze=(),koepfe=()):
    """Aufloesungszeichen: gleiche Messung mit eigener Form. Links nur oben, rechts nur unten ein freies Strichende"""
    zeilen=np.zeros(O.shape,bool);S=[]
    for x0,x1,ys,_ in linien:
        for v in ys:zeilen[int(v-.1*q):int(v+.1*q)+2,int(x0):int(x1)]=True
        S.append((x0,x1,ys[0]-3.2*q,ys[-1]+3.2*q))
    Z=[];A=dict(AUFL,art='n')
    def gut(z,g):
        if z is None:return False
        o=z['ohren']=_ohren(O,z,q,zeilen);p=z['p'];z['guete_eng']=z['guete'];a=z['a']
        return z['guete']>g and a[0]>.4*max(a) and min(a)>.12*max(a) and min(o[0],o[3])>.3*max(a) and max(o[1],o[2])<.45*min(o[0],o[3]) and _balken_da(O,z,q,zeilen)
    for x,y,_ in kandidaten(O,q,zeilen,'n'):
        if not any(a-q<x<b+q and c<y<d for a,b,c,d in S) or any(abs(x-k['x'])<.6*q and abs(y-k['y'])<1.2*q for k in kreuze):continue
        z=einpassen(O,x,y,q,zeilen,A,(),2,True)
        if z is None or z['guete']<.3:continue
        z=einpassen(O,z['x'],z['y'],q,zeilen,A,('bt','sl','g','dx','vt','vh'),3,True)
        if gut(z,.6):Z.append(z)
    # gezielt links neben jedem Notenkopf auf dessen Hoehe: dort genuegen auch blasse Strichenden
    frei_ende=lambda z:z['ohren'][0]>.25 and z['ohren'][3]>.25 and max(z['ohren'][1:3])<.6*min(z['ohren'][0],z['ohren'][3])
    halb=[]
    for cx,cy in koepfe:
        b=None
        for d in(1.25,1.5,1.8,2.1):
            x=cx-d*q
            if any(abs(x-g['x'])<.5*q and abs(cy-g['y'])<q for g in list(kreuze)+Z):b=None;break
            z=einpassen(O,x,cy,q,zeilen,A,(),2,True)
            if z is None or z['guete']<.35 or z['a'][0]<.25:continue
            z=einpassen(O,z['x'],z['y'],q,zeilen,A,('bt','sl','g','dx','vt','vh'),3,True)
            if abs(z['y']-cy)<.35*q and(b is None or z['guete']>b['guete']):b=z
        if b is None or b['guete']<.62 or b['a'][0]<.5 or not _balken_da(O,b,q,zeilen):continue
        b['ohren']=_ohren(O,b,q,zeilen);o=b['ohren'];b['kopf']=True
        if frei_ende(b) and min(b['a'][1:])>.2:Z.append(b)
        elif b['guete']>.74 and b['a'][0]>.6 and b['a'][1]>.5 and o[0]>.5 and max(o[1:3])<.15:b['sicher']=False;b['frei']=b['guete'];halb.append(b)      # nur zur Haelfte gedruckt: melden
    if not Z:return halb
    P={k:float(np.median([z['p'][k] for z in Z])) for k in AUFL};P['art']='n';aus=[]
    for z in Z:
        n=einpassen(O,z['x'],z['y'],q,zeilen,P,(),3,True);n['sicher']=(gut(n,.66) or bool(z.get('kopf')) and n['guete']>.58 and frei_ende(n) and _balken_da(O,n,q,zeilen)) and P['bt']>.15 and P['sl']>.08;n['frei']=z['guete']
        if not any(abs(n['x']-u['x'])<.6*q and abs(n['y']-u['y'])<.6*q for u in aus):aus.append(n)
    return aus+halb
def deckung(O,z,q,zeilen):
    """schwaechster der vier Teile: welcher Anteil liegt auf Tinte? Ein Taktstrich mit Notenlinien hat nur einen senkrechten Strich"""
    r=int(2*q);x0,y0=max(0,int(z['x'])-r),max(0,int(z['y'])-r);s=(slice(y0,y0+2*r+1),slice(x0,x0+2*r+1));v=cv2.dilate(np.minimum(O[s],1).astype(np.float32),np.ones((1,3),np.uint8));frei=~zeilen[s];st=float(np.quantile(O[s],.97));A=[]
    for f in formen(z,q):
        m=np.zeros(v.shape,np.uint8);cv2.fillPoly(m,[np.round(f-[x0,y0]).astype(np.int32)],1);m=(m>0)&frei
        if m.sum()>=6:A.append(float((v[m]>max(.06,.13*st)).mean()))
    return min(A) if A else 0.
def _spitzen(O,z,q,zeilen):
    """Aufloeser: links oben und rechts unten so lang wie gedruckt, sonst bleiben die Spitzen als Kruemel stehen"""
    F=formen(z,q);aus=[];H,W=O.shape;r=max(1,int(.06*q));n=int(.32*q)
    for v,f in((-1,F[1]),(1,F[3])):
        x=int(round(f[:,0].mean()));y0=f[:,1].min() if v<0 else f[:,1].max();w=0;leer=0
        for i in range(1,int(.9*q)):
            y=int(round(y0+v*i))
            if not(0<=y<H and n+r<x<W-n-r-1):break
            if zeilen[y,x]:continue                                  # an der Notenlinie nicht messbar, dahinter kann es weitergehen
            mi=float(O[y,x-r:x+r+1].max());se=max(float(O[y,x-n]),float(O[y,x+n]))
            if mi>.3 and se<.5*mi:w=i;leer=0
            else:
                leer+=1
                if leer>.12*q:break
        aus.append(w)
    return aus
def _enden(O,z,q,zeilen):
    """Tinte an den vier Strichenden jenseits der Balken: links oben, links unten, rechts oben, rechts unten (None: von einer Notenlinie verdeckt)"""
    p=z['p'];H,W=O.shape;aus=[];r=max(1,int(.08*q))
    for s in(-1,1):
        for v in(-1,1):
            x=z['x']+s*p['dx']*q;y0=z['y']-s*p['sl']*p['dx']*q+v*(p['g']/2+p['bt']/2+.14)*q;w=[]
            for i in range(int(.3*q)):
                y=int(round(y0+v*i));xi=int(round(x))
                if 0<=y<H and r<=xi<W-r and not zeilen[y,xi]:w.append(float(O[y,xi-r:xi+r+1].max()))
            aus.append(float(np.median(w)) if len(w)>=.1*q else None)
    return aus
def _doppelstrich(O,z,q,zeilen):
    """beide Striche laufen nach oben oder unten weit ueber die Laenge eines Kreuzes hinaus: doppelter Taktstrich auf Notenlinien"""
    H,W=O.shape;r=max(1,int(.08*q))
    for v in(-1,1):
        w=[]
        for s in(-1,1):
            x=int(round(z['x']+s*z['p']['dx']*q));y=np.arange(int(z['y']+v*1.95*q),int(z['y']+v*2.7*q),v);y=y[(y>=0)&(y<H)]
            y=y[~zeilen[y,x]] if r<=x<W-r else y[:0];w.append(float(np.mean([O[i,x-r:x+r+1].max()>.4 for i in y])) if len(y)>=.3*q else 0.)
        if min(w)>.9:return True
    return False
def _umdeuten(O,k,q,zeilen):
    """Kreuz, dem links unten und rechts oben die Strichenden fehlen, ist ein Aufloeser"""
    for z in k:
        if not z['sicher'] or z['p'].get('art'):continue
        lo,lu,ro,ru=_enden(O,z,q,zeilen);z['enden']=(lo,lu,ro,ru);da=[w for w in(lo,ru) if w is not None];weg=[w for w in(lu,ro) if w is not None]
        if len(weg)==2 and da and min(da)>.45 and max(weg)<.2*min(1,min(da)):
            z['p']=dict(z['p'],art='n',bw=2*z['p']['dx']+z['p']['vt']);continue
        # Notenlinien koennen die Strichenden verdecken: beide Formen frei einpassen. Echte Kreuze passen als Aufloeser immer schlechter
        n=einpassen(O,z['x'],z['y'],q,zeilen,dict(AUFL,art='n'),('bt','sl','g','dx','vt','vh'),3)
        if n is None or n['guete']<.7:continue
        g=einpassen(O,z['x'],z['y'],q,zeilen,START,tuple(START),3)
        if g is not None and n['guete']>g['guete']+.03:z.update(x=n['x'],y=n['y'],a=n['a'],p=n['p'],guete=n['guete'])
def alle(O,q,linien,koepfe=(),dicke=.1):
    k=finde(O,q,linien,dicke)[0];aus=[];zeilen=np.zeros(O.shape,bool)
    for x0,x1,ys,_ in linien:
        for v in ys:zeilen[int(v-.13*q):int(v+.13*q)+2,int(x0):int(x1)]=True
    for z in k:
        z['deckung']=deckung(O,z,q,zeilen)
        if z['deckung']<DECK:z['sicher']=False;z['guete']=min(z['guete'],.5)
    _umdeuten(O,k,q,zeilen)
    a_=aufloeser(O,q,linien,[z for z in k if z['sicher']],koepfe)
    for z in a_:
        z['deckung']=deckung(O,z,q,zeilen)
        if z['deckung']<DECK:z['sicher']=False;z['guete']=min(z['guete'],.5)
    for z in k+a_:
        if z['sicher'] and z['p'].get('art'):z['spitze']=_spitzen(O,z,q,zeilen)
    for z in sorted(k+a_,key=lambda z:(-z['sicher'],-z['guete'])):      # je Stelle nur ein Zeichen, das sichere zuerst
        if not any(abs(z['x']-u['x'])<.5*q and abs(z['y']-u['y'])<.8*q for u in aus):aus.append(z)
    return aus
def maske(z,q,form,rand=.14):
    """Flaeche des Zeichens mit etwas Rand"""
    m=np.zeros(form,np.uint8);F=formen(z,q)
    for f in F:cv2.fillPoly(m,[np.round(f).astype(np.int32)],1)
    v=np.vstack([F[0],F[2]]).astype(np.float32);cv2.fillPoly(m,[np.round(cv2.convexHull(v)).astype(np.int32)],1);y0,y1,x0,x1=[int(max(0,w)) for w in(z['y']-2.2*q,z['y']+2.2*q,z['x']-1.6*q,z['x']+1.6*q)];r=2*int(round(rand*q))+1;m[y0:y1,x0:x1]=cv2.dilate(m[y0:y1,x0:x1],np.ones((r,r),np.uint8));return m>0
def formen(z,q):
    p=z['p'];x,y=z['x'],z['y'];b,t,s=p['bw']*q/2,p['bt']*q/2,p['sl'];F=[]
    if p.get('art')=='n':b=(p['dx']+max(p['vt'],.1)/2)*q
    for v in(-1,1):
        c=y+v*p['g']*q/2;F.append(np.array([[x-b,c+s*b-t],[x+b,c-s*b-t],[x+b,c-s*b+t],[x-b,c+s*b+t]],float))
        xx=x+v*p['dx']*q;m=y-v*p['so']*q/2;h,w=p['vh']*q/2,max(p['vt'],.1)*q/2
        if p.get('art')=='n':m=y+v*(p['vh']/2-p['g']/2)*q/2;h=(p['vh']/2+p['g']/2)*q/2
        o,u=m-h,m+h
        if z.get('spitze'):o,u=(o-z['spitze'][0],u) if v<0 else (o,u+z['spitze'][1])
        F.append(np.array([[xx-w,o],[xx+w,o],[xx+w,u],[xx-w,u]],float))
    return F
def _eins(k):
    import putzen,time
    cv2.setNumThreads(1);t=time.time();z=np.load(f'roh/{k}.npz',allow_pickle=True);o=z['orig'];li=[tuple(x) for x in z['l']];q=float(np.median([x[3] for x in li]));O=putzen.hintergrund(o);import geometrie;G=alle(O,q,li,geometrie.koepfe(z['b'],q)[0]);A=[]
    txt=(k,len(G),'sicher',sum(g['sicher'] for g in G),round(time.time()-t,1),'aufl',sum(g['sicher'] for g in G if g['p'].get('art')),[round(b,2) for b in G[-1]['p'].values() if b!='n'] if G else '')
    for g in [g for g in G if not g['sicher']][:6]+[g for g in G if g['p'].get('art')][:14]+[g for g in G if g['sicher'] and not g['p'].get('art')][-4:]:
        X,Y=int(g['x']),int(g['y']);R=int(1.9*q);c=cv2.copyMakeBorder(o,R,R,R,R,cv2.BORDER_REPLICATE)[Y:Y+2*R,X:X+2*R];n=np.full((R*6,R*6),255,np.uint8)
        for f in formen(g,q):cv2.fillPoly(n,[np.round((f-[X-R,Y-R])*3*8).astype(np.int32)],0,cv2.LINE_AA,3)
        j=np.hstack([cv2.resize(c,(100,100)),cv2.resize(n,(100,100),interpolation=cv2.INTER_AREA)]);j=cv2.copyMakeBorder(j,16,2,2,2,0,value=255 if g['sicher'] else 150);cv2.putText(j,f"{k} {g['guete']:.2f} {' '.join(str(int(100*e)) for e in g['ohren'])}",(2,12),0,.35,0,1);A.append(j)
    return txt,A
if __name__=='__main__':
    import sys
    from concurrent.futures import ProcessPoolExecutor
    A=[]
    with ProcessPoolExecutor(4) as p:
        for t,a in p.map(_eins,sys.argv[1:]):print(*t,flush=True);A+=a
    while len(A)%8:A.append(np.full_like(A[0],255))
    cv2.imwrite('kreuz.png',np.vstack([np.hstack(A[i:i+8]) for i in range(0,len(A),8)]))
