"""Scanreste am Blattrand: Staubpunkte und Punktwolken neben den Systemen, Striche der Blattkante, angeschnittene Splitter.
staub.py laesst Punkte stehen, sobald irgendwo auf gleicher Hoehe etwas Groesseres steht (im Rand neben Systemen also immer),
blattkante.py verlangt 10 q Laenge und einen Streifen, putzen.py einen Strich ganz in den aeussersten 5 mm. Hier zaehlt die Lage
neben dem Notenblock. Masse in Notenlinienabstaenden q. Im Zweifel bleibt alles stehen."""
import cv2,numpy as np
PUNKT=.45      # kleiner ist kein lesbarer Buchstabe und keine Ziffer (die sind ab rund 0,7 q hoch)
ZEICHEN=.6     # in Punktwolken: was kleiner als eine Ziffer ist, gehoert zur Wolke
NAH=.8         # Abstand eines solchen Punkts zu seinem Zeichen
def _reihe(i,S,C,K,q):
    """gleich grosse Punkte in gleichen Abstaenden auf einer Geraden: gedruckte Punktlinie"""
    for a in(0,1):
        r=K[(np.abs(C[K,1-a]-C[i,1-a])<.12*q)&(np.abs(C[K,a]-C[i,a])<12*q)]
        r=r[(np.abs(S[r,2:4].max(1)-S[i,2:4].max())<=.35*S[i,2:4].max()+1)]
        if len(r)<4:continue
        g=np.diff(np.sort(C[r,a]));m=np.median(g)
        if m>.2*q and (np.abs(g-m)<.2*m).mean()>=.7:return True
    return False
def _zeile(i,S,q,H):
    """mehrere Stuecke nebeneinander an der Ober- oder Unterkante: eine angeschnittene Textzeile bleibt"""
    x,y,w,h=S[:,:4].T;an=(y<.5*q)if S[i,1]<.5*q else(y+h>H-.5*q)
    return bool(an[i]) and (an&(np.abs(x+w/2-x[i]-w[i]/2)<8*q)).sum()>3
def _wort(i,S,q):
    """schmaler Buchstabe (l, i, t) am Anfang oder Ende einer Textzeile, die bis an die beschnittene Kante reicht: weitere Buchstaben schliessen an"""
    x,y,w,h=S[:,:4].T.astype(float);buch=(h>.35*q)&(h<2.6*q)&(w<2.6*q)&(np.minimum(y+h,y[i]+h[i])-np.maximum(y,y[i])>.5*np.minimum(h,h[i]))
    d=np.maximum(x-x[i]-w[i],x[i]-x-w);buch[i]=False
    return bool((buch&(d<.6*q)).any() and (buch&(d<5*q)).sum()>=3)
def finde(V,q,linien):
    """V: Tinte 0..1 der geraden Seite, linien: [(x0,x1,[5 y],q)] -> (Maske, [[x,y,b,h,art]])"""
    H,W=V.shape;leer=np.zeros((H,W),bool)
    if len(linien)<2:return leer,[]                                   # ohne sicheren Notenblock kein Rand
    X0=np.percentile([l[0] for l in linien],40);X1=np.percentile([l[1] for l in linien],60);     # ein in die Reste verlaengertes System zaehlt nicht
    O=min(l[2][0] for l in linien);U=max(l[2][-1] for l in linien)
    m=(V>.12).astype(np.uint8);n,l,st,ce=cv2.connectedComponentsWithStats(m,connectivity=8)
    if n<2:return leer,[]
    S=st[1:];C=ce[1:];x,y,w,h,a=S.T.astype(float);lang=np.maximum(w,h)
    links=x+w<X0-.3*q;rechts=x>X1+.3*q;seit=links|rechts
    kante=np.minimum(np.minimum(x,W-x-w),np.minimum(y,H-y-h))           # Abstand zur naechsten Blattkante
    ausser=(y+h<O-4*q)|(y>U+4*q)                                       # ueber/unter allen Systemen
    punkt=lang<PUNKT*q;K=np.flatnonzero(punkt)
    Z=np.flatnonzero(lang>=PUNKT*q);weg={}                    # auch kleine Schrift (Kleinbuchstaben) schuetzt ihren Punkt
    # 1. Punkte: im Rand neben den Systemen, oder dicht an der Blattkante ueber/unter allen Systemen
    for i in np.flatnonzero(punkt&(seit|ausser&(kante<2.5*q))):
        dx=np.maximum(0,np.maximum(x[Z]-x[i]-w[i],x[i]-x[Z]-w[Z]));dy=np.maximum(0,np.maximum(y[Z]-y[i]-h[i],y[i]-y[Z]-h[Z]))
        nah=Z[np.hypot(dx,dy)<NAH*q]
        # ein Nachbar zaehlt nur, wenn er selbst kein Kantenstrich ist
        if any(not(np.minimum(w[j],h[j])<.3*q and kante[j]<q) for j in nah):continue
        if _reihe(i,S,C,K,q):continue
        if (np.hypot(*(C-C[i]).T)<1.2*q).sum()>3:continue              # Kette: zerfallener Bleistiftstrich
        if _zeile(i,S,q,H):continue
        weg[i]='punkt'
    # 2. Striche der Blattkante oben und unten: lang, flach, ueber/unter dem Notenblock
    for i in np.flatnonzero((lang>=4*q)&(w>h)&(np.minimum(y,H-y-h)<q)):
        if a[i]/lang[i]<=1.2*q and h[i]<=max(2*q,.12*lang[i]) and (y[i]+h[i]<O-4*q or y[i]>U+4*q):weg[i]='strich'
    # 2b. Striche seitlich und Punktwolken: nur im Randstreifen suchen, damit ein bis zur Kante laufender Linienrest nichts mit dem System verbindet
    extra=np.zeros((H,W),bool)
    for seite,a0,a1 in(('links',0,int(X0-2*q)),('rechts',int(X1+.4*q),W)):
        if a1-a0<3:continue
        N,L,T,_=cv2.connectedComponentsWithStats(m[:,a0:a1],connectivity=8)
        for j in range(1,N):
            px,py,pw,ph,pa=T[j];px+=a0
            # laeuft in die Blattkante; eine Handschrift oder ein Taktstrich tut das nicht
            if ph>=4*q and ph>pw and min(px,W-px-pw,py,H-py-ph)<q and pa/ph<=1.2*q and pw<=max(2*q,.12*ph):
                extra[:,a0:a1]|=L==j;weg[('strich',seite,j)]=[px,py,pw,ph]
    # Kruemel dicht an Klammer, Akkolade oder Taktstrich sind deren Rand oder Bruchstuecke: die bleiben
    gross=np.isin(l,1+np.flatnonzero(lang>=2*q));fern=cv2.distanceTransform((~gross).astype(np.uint8),cv2.DIST_L2,3) if gross.any() else np.full((H,W),9.*q)
    for i,(rand_,grenze) in enumerate(((0,X0+q),(1,X1-q))):
        sp=np.zeros_like(m)
        if rand_==0:sp[:,:max(0,int(grenze))]=m[:,:max(0,int(grenze))]
        else:sp[:,int(grenze):]=m[:,int(grenze):]
        # Wolke: Haeufchen, die naeher als 1 q beieinander liegen
        _,G,T,_=cv2.connectedComponentsWithStats(cv2.dilate(sp,np.ones((int(q)|1,)*2,np.uint8)),connectivity=8)
        gr=G[np.clip(ce[1:,1].astype(int),0,H-1),np.clip(ce[1:,0].astype(int),0,W-1)]
        innen=(x+w<=grenze) if rand_==0 else (x>=grenze)
        for j in range(1,len(T)):
            bx,by,bw,bh=T[j][:4]
            # schmal entlang der Kante, nahe an ihr, fast nur Punkte: Schrift und Handschrift haben groessere Teile
            if bh<6*q or bh<3*bw or bw>4*q or min(bx,W-bx-bw)>.08*W:continue
            K_=np.flatnonzero((gr==j)&innen)
            if len(K_)<12 or (lang[K_]<PUNKT*q).mean()<.75:continue
            for k_ in K_[lang[K_]<ZEICHEN*q]:
                if fern[S[k_,1]:S[k_,1]+S[k_,3],S[k_,0]:S[k_,0]+S[k_,2]].min()>.8*q:weg.setdefault(int(k_),'wolke')
    # 3. angeschnittene Splitter: flach an der Kante selbst, der Laenge nach an ihr entlang
    for i in np.flatnonzero((kante<.5*q)&(lang<4*q)&(seit|ausser)):
        quer=min(y[i],H-y[i]-h[i])<.5*q and h[i]<.6*q and w[i]>2*h[i];hoch=min(x[i],W-x[i]-w[i])<.5*q and w[i]<.6*q and h[i]>2*w[i]
        if hoch and not _wort(i,S,q) or quer and not _zeile(i,S,q,H):weg[i]='splitter'
    if not weg:return leer,[]
    E=[k for k in weg if not isinstance(k,tuple)];f=np.zeros(n,bool);f[[i+1 for i in E]]=True;M=f[l]|extra
    M=(cv2.dilate(M.astype(np.uint8),np.ones((5,5),np.uint8))>0)&~((m>0)&~M)        # Saum mitnehmen, nie Nachbartinte
    return M,[[int(v) for v in S[i,:4]]+[weg[i]] for i in sorted(E)]+[[int(v) for v in b_]+['strich'] for k,b_ in weg.items() if isinstance(k,tuple)]
def anwenden(npz,vor):
    """wie blattkante.anwenden: aus der gemerkten Seite und der gesaeuberten Fassung nehmen"""
    z=dict(np.load(npz,allow_pickle=True));li=[tuple(x) for x in z['l']]
    if not li:return vor,0
    M,K=finde(z['roh'],float(np.median([g[3] for g in li])),li)
    if not K:return vor,0
    z['orig']=z['orig'].copy();z['orig'][M]=np.quantile(z['orig'],.9)
    for k in('b','roh','hohl','dick'):
        if z[k].shape==M.shape:z[k]=z[k].copy();z[k][M]=0
    P=[list(p) for p in z['papier']]+[[*k[:4],'rand',1.] for k in K];A=np.empty((len(P),6),object)
    for i,p in enumerate(P):A[i,:]=(list(p)+[1.])[:6]
    z['papier']=A;np.savez(npz,**z)
    vor=vor.copy();vor[cv2.resize(M.astype(np.uint8),vor.shape[::-1],interpolation=cv2.INTER_NEAREST)>0]=255;return vor,len(K)
