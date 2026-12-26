"""Vergleicht Original und Aufbereitung Bildpunkt fuer Bildpunkt: was fehlt, was ist neu? Beide Seiten liegen deckungsgleich."""
import cv2,numpy as np
import putzen
def _flecken(m,q,art,mind):
    n,l,st,ce=cv2.connectedComponentsWithStats(m.astype(np.uint8));H,W=m.shape;rx,ry=W*.025,H*.02;aus=[]
    for x,y,w,h,a in st[1:]:
        if a<mind or x+w<rx or x>W-rx or y+h<ry or y>H-ry:continue
        aus.append([int(x),int(y),int(w),int(h),art,round(float(a/q/q),2)])
    return aus
def _spur(O,x,y,w,h,q,frei=False):
    """Wie deutlich steht hier eine durchgehende senkrechte Linie? Kontrast zur Umgebung, den 70 % der Zeilen erreichen"""
    k,b=max(3,int(.17*q)),int(.45*q);c=x+w/2;best=-1.
    for d in range(-int(.12*q),int(.12*q)+1):
        m=int(round(c+d))
        if m-b<0 or m+b+1>O.shape[1]:continue
        l,r=O[y:y+h,m-b:m-k].mean(1),O[y:y+h,m+k:m+b].mean(1);z=O[y:y+h,m-1:m+2].mean(1)-np.maximum(l,r)
        if frei:                                                     # Zeilen auf Notenlinien, Koepfen und Balken zaehlen nicht
            z=z[np.maximum(l,r)<.1]
            if len(z)<.6*q:continue
        best=max(best,float(np.quantile(z,.3)))
    return best
def _rauschen(O,frei,h,q,n=1500):
    """dieselbe Messung an zufaelligen leeren Stellen der Seite"""
    r=np.random.default_rng(1);H,W=O.shape;b=int(.6*q);A=[]
    for _ in range(12*n):
        x,y=int(r.integers(W*.04+b,W*.96-b)),int(r.integers(H*.03,H*.97-h))
        if frei[y:y+h:3,x-b:x+b:3].all():
            A.append(_spur(O,x-2,y,5,h,q))
            if len(A)>=n:break
    return float(np.quantile(A,.995)) if len(A)>=200 else 1.
def blasse_senkrechte(O,q,laenge=1.2,tief=.04):
    """Maske aller duennen senkrechten Linien ab `laenge` Notenlinienabstaenden, auch kaum sichtbarer. Zeilen auf Notenlinien und Koepfen zaehlen nicht mit."""
    k,b=max(3,int(.17*q)),int(.45*q);w=b-k+1;box=lambda a,g:cv2.blur(a,g,borderType=cv2.BORDER_REPLICATE);m=box(O,(3,1));s=box(O,(w,1));v=int((k+b)/2)
    l=np.roll(s,v,1);r=np.roll(s,-v,1);se=np.maximum(l,r);C=m-se;frei=(se<.1).astype(np.float32);ja=((C>tief)&(se<.1)).astype(np.float32)
    # Schwerpunkt der Linie, damit die Flanken breiter Striche nicht zaehlen; leichte Neigung ueber die Breite 3 abgefangen
    ja=cv2.dilate(ja,np.ones((1,3),np.uint8));h=int(laenge*q);F=box(frei,(1,h));J=box(ja*frei,(1,h));t=((J>.85*F)&(F>.5)).astype(np.uint8)
    t[:,:v+w]=0;t[:,-v-w:]=0
    return (cv2.dilate(t,np.ones((h//2*2+1,1),np.uint8))>0)&(ja>0)
def linien_ergaenzt(O,N,q,linien):
    """Notenlinien, die im Druck auf mehr als einem Drittel der Laenge fehlen; die anderen Linien des Systems belegen ihre Lage"""
    aus=[]
    for x0,x1,ys,_ in linien:
        a,z=max(0,int(x0)),min(O.shape[1],int(x1));D=[]
        for v in ys:
            r=max(2,int(.12*q));o=O[max(0,int(v)-r):int(v)+r+2,a:z];n=N[max(0,int(v)-r):int(v)+r+2,a:z];D.append(float((o.max(0)>.13)[n.max(0)>.5].mean()) if o.size and (n.max(0)>.5).any() else 1.)
        if sum(d>.8 for d in D)<3:continue                            # ohne drei sichere Linien ist auch die Lage unsicher
        for v,d in zip(ys,D):
            if d<.65:aus.append([a,int(v-.15*q),z-a,max(3,int(.3*q)),'linie',round(1-d,2)])
    return aus
def fremde_linien(O,N,q,linien):
    """Gezeichnete Notenlinien, die durch Text laufen: ueber eine laengere Strecke fehlt im Druck die Mehrheit der fuenf Linien, waehrend zwischen ihnen etwas gedruckt ist"""
    aus=[];r=max(1,int(.1*q));B=int(1.5*q)
    for x0,x1,ys,_ in linien:
        a=max(0,int(x0));n=(int(x1)-a)//B
        if n<3:continue
        f=lambda M,s:np.array([(M[max(0,int(y)-r):int(y)+r+1,a:a+n*B].max(0)>s).reshape(n,B).mean(1) for y in ys])
        ne=np.median(f(N,.5),0);al=np.median(f(O,.12),0);Z=np.mean([(O[int((u+v)/2-.25*q):int((u+v)/2+.25*q)+1,a:a+n*B]>.3).reshape(-1,n,B).mean((0,2)) for u,v in zip(ys,ys[1:])],0)
        s=(ne>.85)&(al<.7);s=cv2.morphologyEx(s.astype(np.uint8)[None],cv2.MORPH_CLOSE,np.ones((1,3),np.uint8))[0];d=np.flatnonzero(np.diff(np.r_[0,s,0].astype(int)))
        for i,j in zip(d[::2],d[1::2]):
            if j-i>=5 and Z[i:j].mean()>.05:aus.append([int(a+i*B),int(ys[0]-.2*q),int((j-i)*B),int(ys[-1]-ys[0]+.4*q),'linie',round(float(1-al[i:j].mean()),2)])
    return aus
def pruefe(orig,neu,q,linien,striche=(),papier=()):
    """orig, neu: Graubilder gleicher Groesse; linien: [(x0,x1,ys,q)] -> [[x,y,b,h,'fehlt'|'neu',Groesse]]"""
    O=putzen.hintergrund(orig);N=1-neu.astype(np.float32)/255;E=lambda r:cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(2*max(1,int(round(r*q)))+1,)*2)
    dil=lambda m,r:cv2.dilate(m.astype(np.uint8),E(r))>0;auf=lambda m,r:cv2.morphologyEx(m.astype(np.uint8),cv2.MORPH_OPEN,E(r))>0
    li=np.zeros(O.shape,bool)
    for x0,x1,ys,_ in linien:
        for v in ys:li[max(0,int(v-.12*q)):int(v+.12*q)+2,max(0,int(x0-.3*q)):int(x1+.3*q)]=True
    fehlt=(O>.55)&~dil(N>.3,.16);fehlt|=auf((O>.6)&~dil(N>.3,.07),.08)
    # blasser Druck: Schwellen fuer "neu" am Schwaerzegrad der Noten dieser Seite messen
    satt=float(np.quantile(O[N>.5],.6)) if (N>.5).any() else 1.;v=float(np.clip(satt/.8,.45,1.))
    neues=(N>.5)&~dil(O>.13*v,.16)&~li;neues|=auf((N>.5)&~dil(O>.2*v,.06),.09)
    ganz=linien_ergaenzt(O,N,q,linien);fremd=fremde_linien(O,N,q,linien)                               # im Druck fehlende Notenlinien: eine Meldung je Linie statt vieler Bruchstuecke
    for x,y,w,h,*_ in ganz:neues[max(0,y-2):y+h+2,max(0,x-int(.3*q)):x+w+int(.3*q)]=False
    fe=_flecken(fehlt,q,'fehlt',.045*q*q);ne=_flecken(neues,q,'neu',.035*q*q)
    # kaum sichtbare senkrechte Striche (Haelse, Taktstriche), die in der Aufbereitung fehlen; nur in Reichweite eines Notensystems
    bs=blasse_senkrechte(O,q)&~cv2.dilate((N>.3).astype(np.uint8),np.ones((3,2*int(.3*q)+1),np.uint8)).astype(bool);bs=cv2.morphologyEx(cv2.dilate(bs.astype(np.uint8),np.ones((max(3,int(.35*q)),5),np.uint8)),cv2.MORPH_OPEN,np.ones((int(1.35*q),1),np.uint8))
    for f in _flecken(bs,q,'fehlt',0):
        if f[2]<.5*q and f[3]>=1.35*q and any(x0-.5*q<f[0]+f[2]/2<x1+.5*q and f[1]<ys[-1]+4*q and f[1]+f[3]>ys[0]-4*q for x0,x1,ys,_ in linien):fe.append(f)
    fe=[f for f in fe if not any(f[0]+f[2]/2>p[0]-6 and f[0]+f[2]/2<p[0]+p[2]+6 and p[1]-6<f[1]+f[3]/2<p[1]+p[3]+6 for p in papier)]
    def ergaenzt(f):
        """Luecke in einem erkannten geraden Strich, der sonst ueberwiegend gedruckt ist und neben dem dort nichts steht"""
        x,y,w,h=f[:4]
        for x0,y0,x1,y1,t,takt in striche:
            c=(x0+x1)/2
            if not(abs(x+w/2-c)<.2*q and w<.4*q and h<1.3*q and y>y0-3 and y+h<y1+3):continue
            sp=O[int(max(0,y0)):int(y1)+1,int(c)-3:int(c)+4].max(1)>.13*v
            if sp.mean()<(.22 if takt else .5):continue
            if takt:return True
            a,z=max(0,int(y-.5*q)),int(y+h+.5*q);k=int(.2*q);b=int(.5*q);se=np.concatenate([O[a:z,int(c)-b:int(c)-k],O[a:z,int(c)+k:int(c)+b]],1)>.3
            if se.mean()<.1:return True
        return False
    # sehr blasser Strich: gedruckt, wenn sich seine Spur klar vom Papierrauschen dieser Seite abhebt
    frei=~dil(N>.15,.25);ra={}
    def blass(f):
        x,y,w,h=f[:4]
        if w>.4*q:return False
        hk=int(np.clip(round(h/(.25*q)),1,8)*.25*q)
        if hk not in ra:ra[hk]=_rauschen(O,frei,hk,q)
        if _spur(O,x,y,w,h,q)>max(.05,1.5*ra[hk]):return True
        # schwaches Stueck in einem Strich, der ober- und unterhalb davon zu sehen ist
        for x0,y0,x1,y1,*_ in striche:
            c=(x0+x1)/2
            if abs(x+w/2-c)<.2*q and y>y0-3 and y+h<y1+3 and h<.8*q:
                if h<.45*q and _spur(O,int(c)-2,int(max(0,y0)),5,int(y1-y0),q,True)>max(.03,2*ra[hk]):return True
                a,e=int(max(0,y0,y-.8*q)),int(min(y1,y+h+.8*q))
                if e-a>=q and _spur(O,int(c)-2,a,5,e-a,q,True)>max(.03,2*ra[hk]):return True
        return False
    def zugelaufen(f):
        """winziges Loch zwischen dicken Strichen, etwa im Schluessel"""
        x,y,w,h=f[:4];r=int(.2*q);return f[5]<.07 and (O[max(0,y-r):y+h+r,max(0,x-r):x+w+r]>.5*v).mean()>.35
    pruefe.rausch=ra
    return fremd+fe+ganz+[f for f in ne if not ergaenzt(f) and not blass(f) and not zugelaufen(f)]+[list(p) for p in papier]
def bild(orig,neu,funde,datei):
    a=orig.astype(np.float32)/255;b=neu.astype(np.float32)/255;o,n=1-a,1-b;s=np.maximum(o+n,1e-6);t=np.maximum(o,n)[...,None];f=(o[...,None]*np.array([30,30,225.])+n[...,None]*np.array([235,70,20.]))/s[...,None];z=255*(1-t)+f*t
    z=z.astype(np.uint8).copy()
    for x,y,w,h,art,_ in funde:cv2.rectangle(z,(x-14,y-14),(x+w+14,y+h+14),(0,0,220) if art=='fehlt' else (220,90,0),4)
    cv2.imwrite(datei,z)
