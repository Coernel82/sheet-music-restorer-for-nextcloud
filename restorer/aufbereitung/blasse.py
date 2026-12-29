"""Kaum sichtbare Haelse und Taktstriche: von den Notenkoepfen und Notensystemen aus der blassen Spur im Original folgen."""
import numpy as np
def _mittel(a):return np.add.reduce(a,1)/a.dtype.type(a.shape[1])   # wie a.mean(1), ohne den Aufwand darum
def _zeilen(O,x,y0,y1,q):
    """je Zeile: hebt sich die Spalte x ab? und: ist die Zeile frei von Notenlinien und Koepfen?"""
    k,b=max(3,int(.17*q)),int(.45*q);x=int(round(x));H,W=O.shape;y0,y1=max(0,int(y0)),min(H,int(y1))
    if x-b<0 or x+b+1>W or y1<=y0:return np.zeros(0),np.zeros(0,bool)
    m=np.maximum.reduce([_mittel(O[y0:y1,x-1+i:x+2+i]) for i in(-1,0,1)]);s=np.maximum(_mittel(O[y0:y1,x-b:x-k]),_mittel(O[y0:y1,x+k:x+b]));return m-s,s<.1
def _reichweite(c,f,q,tief,balken=False):
    """wie weit reicht die Spur vom Anfang aus ohne groessere Luecke; Zeilen auf Notenlinien zaehlen nicht"""
    if balken:                                                       # an Balken und Koepfen ist Schluss: breiter dunkler Bereich neben der Spur
        r=np.flatnonzero(np.diff(np.r_[0,(~f).astype(int),0]));b_=[a for a,e in zip(r[::2],r[1::2]) if e-a>.33*q]
        if b_:c,f=c[:b_[0]],f[:b_[0]]
    n=max(4,int(.75*q));ja=(c>tief)&f;ende=0;i=0
    v=np.flatnonzero(ja[:max(1,int(.6*q))])                          # dicht am Kopf stoert dessen Rand
    if len(v):i=int(v[0])
    while i<len(c):
        fr=f[i:i+n];a=ja[i:i+n]
        if fr.sum()>=.35*n and a.sum()<.62*fr.sum():break
        if fr.sum()>=.35*n:ende=i+int(np.flatnonzero(a)[-1])+1
        i+=max(1,n//4)
    return ende
def _folgen(O,x,y,ri,q,weit,tief,breit=.22,balken=False):
    """beste Spur ab (x,y) in Richtung ri -> (Laenge, x, Kontrast)"""
    best=(0,x,0.)
    for d in np.arange(-breit*q,breit*q+.01,1.):
        c,f=_zeilen(O,x+d,y,y+weit,q) if ri>0 else _zeilen(O,x+d,y-weit,y,q)
        if ri<0:c,f=c[::-1],f[::-1]
        if not len(c):continue
        l=_reichweite(c,f,q,tief,balken)
        if l and f[:l].any():
            g=float(np.median(c[:l][f[:l]]))
            if l>best[0]+.25*q or l>best[0]-.25*q and g>best[2]:best=(l,x+d,g)
    return best
def _bis_luecke(O,x0,y0,y1,x,y,ri,l,q,t,kopf=None):
    """kuerzt die Verlaengerung an der ersten leeren Stelle ueber .3 Abstaende; leer heisst: viel blasser als das gedruckte Stueck desselben Halses"""
    c0,f0=_zeilen(O,x0,y0,y1,q);g=float(np.median(c0[f0])) if f0.any() else 0.
    c,f=_zeilen(O,x,y,y+l,q) if ri>0 else _zeilen(O,x,y-l,y,q)
    if ri<0:c,f=c[::-1],f[::-1]
    leer=f&(c<max(t,.15*g));n=0
    for i,(e,frei) in enumerate(zip(leer,f)):
        if not frei:continue                                         # Notenlinie: weder Beleg noch Luecke
        n=n+1 if e else 0
        if n>(1. if kopf is not None and ri*(y-kopf)+i-n<2.6*q else .3)*q:return max(0,i-n)      # ein noch zu kurzer Hals (Regel 3,5) ist im Druck gestrichelt
    return l
def schwelle(O,frei,q):
    """Papierrauschen der Seite: Kontrast, den eine leere Spalte von 1,5 Abstaenden Hoehe fast nie erreicht"""
    r=np.random.default_rng(1);H,W=O.shape;h,b=int(1.5*q),int(.6*q);A=[]
    for _ in range(6000):
        x,y=int(r.integers(W*.04+b,W*.96-b)),int(r.integers(H*.03,H*.97-h))
        if frei[y:y+h:3,x-b:x+b:3].all():A.append(float(np.quantile(_zeilen(O,x,y,y+h,q)[0],.3)))
        if len(A)>=800:break
    return max(.03,2*float(np.quantile(A,.995))) if len(A)>=100 else .05
SPUR=[]                                                         # nachgewiesene blasse Stuecke: gelten danach als gedruckt
def haelse(O,q,koepfe,A,se,linien,frei,dick):
    """koepfe: [(cx,cy)] gefuellt oder halb; ergaenzt fehlende und verlaengert zu kurze Haelse. -> (Striche, neu, verlaengert)"""
    t=schwelle(O,frei,q);se=[tuple(s) for s in se];neu=lang=0;SPUR.clear()
    voll=lambda y,x:0<=int(y)<O.shape[0] and -1<=int(x)<=O.shape[1] and O[int(y),max(0,int(x)-1):int(x)+2].max()>.5
    for i,s in enumerate(se):                                        # zu kurz gezeichnete
        x0,y0,x1,y1,d=s;hoch=[c for c in koepfe if .4*A<x1-c[0]<1.4*A and y0-.4*q<c[1]<y1+1.6*q];runter=[c for c in koepfe if .4*A<c[0]-x0<1.4*A and y0-1.6*q<c[1]<y1+.4*q]
        if not hoch and not runter:continue
        for ri in(-1,1):
            x,y=(x0,y0) if ri<0 else (x1,y1);an=[c[1] for c in (hoch if ri>0 else runter)]
            if an and any(abs(c-y)<.9*q for c in an) and not any(ri*(c-y)>.9*q for c in an):continue      # hier sitzt der Kopf, der Hals endet
            l,xx,g=_folgen(O,x,y+ri*2,ri,q,int(3.6*q),t,.12,True)
            ab=[c[1] for c in koepfe if .4*A<abs(c[0]-(x0+x1)/2)<1.4*A and y0-.6*q<c[1]<y1+.6*q]
            l=_bis_luecke(O,x0,y0,y1,xx,y,ri,l,q,t,(max if ri>0 else min)(ab) if ab else None)                  # hinter einer leeren Stelle kommt Text oder Schmutz, nicht derselbe Hals
            if l<.35*q:continue
            if an and any(abs(c-y)<.9*q for c in an):                # weiter zum naechsten Kopf nur, wenn dazwischen wirklich ein Strich steht
                c,f=_zeilen(O,xx,min(y,y+ri*l),max(y,y+ri*l),q)
                if f.sum()<.45*q or (c[f]>t).mean()<.7:continue
                w=[ri*(c_-y) for c_ in an if l-.3*q<ri*(c_-y)<l+1.1*q]
                if w:l=min(w)
            y2=y+ri*l
            if y1-y0+l>8*q:continue
            SPUR.append((x,min(y,y2),max(y,y2)))
            if ri<0:y0=y2
            else:y1=y2
            lang+=1
        se[i]=(x0,y0,x1,y1,d)
    for cx,cy in koepfe:
        Z=[]
        for ri,x in((1,cx-.93*A),(-1,cx+.93*A)):
            # in dieser Richtung schon ein Hals? (die andere kann zu einer zweiten Stimme gehoeren)
            if any(abs((s[0]+s[2])/2-cx)<1.45*A and s[1]<cy+ri*1.1*q<s[3] for s in se):continue
            zweite=any(.35*A<abs((s[0]+s[2])/2-cx)<1.45*A and s[1]-.7*q<cy<s[3]+.7*q for s in se)
            weit=int(4.6*q);y_=cy+ri*.45*q                           # nicht ueber einen Balken hinaus; Koepfe desselben Akkords sind erlaubt
            _,f=_zeilen(O,x,min(y_,y_+ri*weit),max(y_,y_+ri*weit),q);f=f if ri>0 else f[::-1];r=np.flatnonzero(np.diff(np.r_[0,(~f).astype(int),0]))
            for a_,e_ in zip(r[::2],r[1::2]):
                m=y_+ri*(a_+e_)/2
                if a_>.5*q and e_-a_>.33*q and not any(abs(c[0]-cx)<1.2*A and abs(c[1]-m)<.75*q for c in koepfe):weit=int(a_)+2;break
            l,xx,g=_folgen(O,x,y_,ri,q,weit,t)
            if zweite and l and sum(max(0,min(s[3],max(cy,cy+ri*l))-max(s[1],min(cy,cy+ri*l))) for s in se if abs((s[0]+s[2])/2-xx)<.3*q)>.4*l:continue      # Hals der anderen Stimme
            e=cy+ri*(.45*q+l);balken_=any(voll(e+ri*d,xx+o_) for d in range(0,int(.45*q)) for o_ in(-.35*q,.35*q)) and not any(abs(e-y_)<.4*q for _,_,v_,_ in linien for y_ in v_)
            if l>=(2.4 if zweite else 1.0 if balken_ or any(abs(c[0]-cx)<.4*A and .8*q<ri*(c[1]-cy)<5*q and abs(c[1]-e)<.7*q for c in koepfe) else 1.9)*q:Z.append((l,ri,xx,g))
        if not Z:continue
        l,ri,x,g=max(Z);y=cy+ri*(.45*q+l);se.append((x,min(cy,y),x,max(cy,y),dick));SPUR.append((x,min(cy,y),max(cy,y)));neu+=1
    takt=0
    for a,z,v,_ in linien:                                           # Taktstriche ueber das ganze System
        y0,y1=int(v[0]),int(v[-1]);k,b=max(3,int(.17*q)),int(.45*q);X=np.r_[np.arange(max(b+1,int(a-.2*q)),int(a+.3*q)),np.arange(int(a+2.5*q),int(z+.3*q))];X=X[X<O.shape[1]-b-1]
        if not len(X) or y1-y0<3*q:continue
        G=np.array([(lambda c,f:(c[f]>t).mean() if f.sum()>.5*len(f) else 0.)(*_zeilen(O,x,y0+2,y1-1,q)) for x in X]);i=0
        while i<len(X):
            if G[i]<.88:i+=1;continue
            j=i
            while j+1<len(X) and G[j+1]>=.88 and X[j+1]==X[j]+1:j+=1
            x=float(X[i:j+1][np.argmax(G[i:j+1])]);i=j+1
            da=[s for s in se if abs((s[0]+s[2])/2-x)<.3*q and s[1]<y1+.3*q and s[3]>y0-.3*q];zu=np.zeros(y1-y0,bool)
            for s in da:zu[max(0,int(s[1])-y0):max(0,int(s[3])-y0)]=True
            if zu.mean()>.9 or x<a+q and any(abs((s[0]+s[2])/2-x)<1.8*q and s[1]<y0+q and s[3]>y1-q for s in se):continue
            if any(abs(c[0]-x)<1.5*A and y0-4*q<c[1]<y1+4*q for c in koepfe):continue
            unten=_folgen(O,x,y1+3,1,q,int(14*q),t)[0];se=[s for s in se if not any(s is d for d in da)];se.append((x,min([y0]+[s[1] for s in da]),x,max([y1+(unten if unten>1.5*q else 0)]+[s[3] for s in da]),dick));SPUR.append((x,y0,y1+(unten if unten>1.5*q else 0)));takt+=1
    # alles, was sich im Original nachweisen laesst, gilt den folgenden Schritten als gedruckt; Luecken bis .3 Abstaende eingeschlossen
    for x0,y0,x1,y1,_ in se:
        c,f=_zeilen(O,(x0+x1)/2,y0,y1,q);n=2*int(.15*q)+1
        if len(c)<q:continue
        ja=(c>t)|~f&(O[max(0,int(y0)):max(0,int(y0))+len(c),int(round((x0+x1)/2))]>.1);z=np.convolve(ja,np.ones(n),'same')>0;z=np.convolve(~z,np.ones(n),'same')==0;r=np.flatnonzero(np.diff(np.r_[0,z.astype(int),0]))
        for a,e in zip(r[::2],r[1::2]):SPUR.append(((x0+x1)/2,max(0,int(y0))+a,max(0,int(y0))+e-1))
    return se,neu,lang,takt
