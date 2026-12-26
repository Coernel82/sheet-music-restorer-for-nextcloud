"""Verzogene Buchscans: der gedruckte Systemanfangsstrich steht schraeg oder gebogen, gezeichnet wird er senkrecht. Wo der Druck
davon abweicht, bliebe er als zweiter Strich oder Stummel daneben stehen. Gehoert die Druckspur zum gezeichneten Strich (eine einzige,
duenne, glatte Senkrechte dicht daneben), gilt sie als ersetzt. Klammern (S-Form, laufen weg) und Doppelstriche bleiben. Masse in Linienabstaenden q."""
import cv2,numpy as np
LINKS=.7;RECHTS=.35        # so weit darf die Spur vom gezeichneten Strich abweichen
UMFELD=1.4                 # so weit links wird nach einem zweiten Strich (eckige Klammer, Doppelstrich) gesucht
DUENN=.45                  # breiter ist kein Strich, sondern eine Linie, ein Schluessel oder die Bauchung einer Klammer
ANTEIL=.6                  # so viel der Strichlaenge muss die Spur belegen
GLATT=.09                  # Restfehler der Ausgleichsparabel: Verzug ist glatt, die Klammer (S-Form) nicht
INNEN=.8                   # ein Rest gehoert zum Strich, wenn er so weit in der Druckspur liegt

def spur(O,xs,y0,y1,q):
    """Druckspur des Strichs -> (Koeffizienten x(y), halbe Breite) oder None; O: Tinte 0..1"""
    H,W=O.shape;a=max(0,int(xs-UMFELD*q));b=min(W,int(xs+RECHTS*q)+1);y0,y1=max(0,int(y0)),min(H,int(y1)+1)
    if y1-y0<3*q or b-a<3:return None
    a_=max(0,a-int(q));M=O[y0:y1,a_:min(W,b+int(q))]>.35;Y=[];X=[];B=[]
    for r in range(M.shape[0]):
        k=np.flatnonzero(np.diff(np.r_[0,M[r].view(np.int8),0]))
        for i,j in zip(k[::2],k[1::2]):
            if j-i<=DUENN*q*1.4 and a<=a_+(i+j-1)/2<b:Y.append(r+y0);X.append(a_+(i+j-1)/2);B.append(j-i)
    if len(Y)<q:return None
    Y,X,B=map(np.array,(Y,X,B))
    T=np.zeros((y1-y0,b-a),np.uint8)
    for y,x,w in zip(Y,X,B):T[y-y0,max(0,int(x-w/2+.5)-a):int(x+w/2+.5)-a]=1
    T=cv2.morphologyEx(np.pad(T,((int(q),int(q)),(0,0))),cv2.MORPH_CLOSE,np.ones((int(.5*q)|1,1),np.uint8))[int(q):-int(q)]      # Notenlinien unterbrechen die Spur nicht
    n,l,st,_=cv2.connectedComponentsWithStats(T);lang=[j for j in range(1,n) if st[j,3]>=ANTEIL*(y1-y0)]
    if len(lang)!=1:return None                                      # keine Spur, oder zwei Striche: Doppelstrich, Wiederholung
    g=l[Y-y0,np.clip(X.round().astype(int)-a,0,b-a-1)]==lang[0];Y,X,B=Y[g],X[g],B[g]
    if len(np.unique(Y))<ANTEIL*(y1-y0):return None
    g=np.ones(len(Y),bool)
    for _ in range(3):
        p=np.polyfit(Y[g],X[g],2);f=np.abs(X-np.polyval(p,Y));g=f<max(1.,GLATT*q)
        if g.sum()<.5*len(Y):return None
    v=np.polyval(p,np.arange(y0,y1))-xs
    # verzogen heisst: die Spur trifft den gezeichneten Strich irgendwo; laeuft sie ganz daneben her, ist es ein eigener Strich
    if g.mean()<.85 or np.abs(v).max()>LINKS*q or np.abs(v).min()>np.median(B)/2+.08*q:return None
    return p,float(np.median(B[g]))/2

def gezeichnet(formen,xs,y0,y1):
    """Anteil der Zeilen, in denen an der Stelle des Strichs wirklich eine Form steht: sonst ist der Druck selbst der Strich"""
    y0,y1=int(y0)+1,int(y1);S=np.zeros((max(1,y1-y0),9),np.uint8);o=np.array([xs-4,y0])
    for f in formen:
        for k in f:
            k=np.asarray(k,float)
            if k[:,0].min()<xs+4 and k[:,0].max()>xs-4:cv2.fillPoly(S,[np.round((k-o)*16).astype(np.int32)],1,cv2.LINE_8,4)
    return float(S[:,3:6].any(1).mean())

def entfernen(x,O,q,linien,striche,formen,d):
    """x: uebrige Tinte 0..1, O: Tinte der Vorlage, striche: [(x0,y0,x1,y1,staerke,..)], formen: alles Gezeichnete -> (x, Zahl der Systeme)"""
    H,W=x.shape;aus=x;zahl=0;fertig=set()
    for a,_,ys,_ in linien:
        S=[s for s in striche if abs((s[0]+s[2])/2-a)<.6*q and s[1]<ys[0]+.5*q and s[3]>ys[-1]-.5*q and s[3]-s[1]>3.4*q]
        if not S:continue
        s=min(S,key=lambda s:abs((s[0]+s[2])/2-a));xs=(s[0]+s[2])/2;t=s[4]
        if tuple(s[:4]) in fertig:continue
        fertig.add(tuple(s[:4]))
        if gezeichnet(formen,xs,s[1],s[3])<.995:continue
        r=spur(O,xs,s[1],s[3],q)
        if r is None or 2*r[1]>max(2*t,.35*q):continue             # viel dicker als gezeichnet: eckige Klammer, bleibt
        p,h=r;oben,unten=max(0,int(s[1]-.05*q)),min(H,int(s[3]+.05*q)+1);l=max(0,int(xs-2.5*q));re=min(W,int(xs+q))
        A=aus[oben:unten,l:re];yy=np.arange(oben,unten);c=np.polyval(p,np.clip(yy,s[1],s[3]));rand=h+.14*q
        xx=np.arange(l,re)[None,:];m=np.abs(xx-c[:,None])<=rand                                   # die Druckspur selbst
        zl=np.zeros(len(yy),bool)
        for _,_,v,_ in linien:
            for w in v:zl|=np.abs(yy-w)<d/2+.12*q
        m|=(xx>=np.minimum(c,xs)[:,None]-rand-.2*q)&(xx<xs-t/2)&zl[:,None]                        # Stummel links vom Strich: Linien beginnen am Strich
        n,lab,st,_=cv2.connectedComponentsWithStats((A>.05).astype(np.uint8))
        # nur ganze Flecken, die in der Spur liegen: was darueber hinausreicht (Klammer, Zeichen, Schrift), bleibt unberuehrt
        drin=np.bincount(lab[m],minlength=n);weg=drin>=INNEN*st[:,4];weg[0]=False;m=weg[lab]
        if m.sum()<.04*q*q:continue
        if aus is x:aus=x.copy();A=aus[oben:unten,l:re]
        A[m]=0;zahl+=1
    return aus,zahl
