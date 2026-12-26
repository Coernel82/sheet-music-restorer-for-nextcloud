"""Buchrand neben dem Notenblatt: beim Scan eines Buchs bleiben nach dem Aufhellen Umrisse der Blattkanten und des Umschlags stehen.
Entfernt werden nur lange, schmale, fast gerade Streifen neben allen Notenzeilen oder an der Bildkante. Titelgrafik, Notizen und Text bleiben."""
import numpy as np,cv2
def strich(m,q,linien):
    """Kopierkante: feiner Strich ueber die ganze Blatthoehe links von allen Systemen (rechte Kante: gespiegelt aufrufen). Der Anfangsstrich eines Systems
    reicht nie ueber die oberste und unter die unterste Notenzeile hinaus, die Kante schon. -> x je Bildzeile oder None"""
    H,W=m.shape;b=int(min(.16*W,float(np.median([l[0] for l in linien]))-q));oben=min(l[2][0] for l in linien)-2*q;unten=max(l[2][-1] for l in linien)+2*q
    if b<8:return None
    y=np.arange(0,H,2);d=cv2.dilate(m[:,:b],np.ones((1,3),np.uint8))[y];frei=(y<oben)|(y>unten);beste=(0,None)
    if frei.sum()*2<8*q:return None
    X=np.arange(b)[None]
    for t in np.linspace(-.012,.012,25):
        k=np.round(X+t*(y[:,None]-H/2)).astype(int);gut=(k>=0)&(k<b);w=np.where(gut,d[np.arange(len(y))[:,None],np.clip(k,0,b-1)],0)
        g=w.mean(0);f=w[frei].mean(0);j=int(np.argmax(np.where(f>.4,g,0)))
        if f[j]>.4 and g[j]>beste[0]:beste=(float(g[j]),(j,t))
    if beste[0]<.5:return None
    j,t=beste[1];x=j+t*(np.arange(H)-H/2)
    # ein Strich, kein Schatten: daneben ist es deutlich leerer
    n=[np.clip(np.round(x+v).astype(int),0,W-1) for v in(-.5*q,.5*q)];z=np.arange(H)
    return None if min(m[z,k].mean() for k in n)>.6*beste[0] else x
def finde(O,q,linien):
    """O: Tinte 0..1 -> (Maske, [[x,y,b,h]])"""
    H,W=O.shape;leer=np.zeros((H,W),bool)
    if not linien:return leer,[]
    x0=min(l[0] for l in linien);x1=max(l[1] for l in linien);m=(O>.15).astype(np.uint8);k=max(1,int(.25*q))|1
    n,l,st,_=cv2.connectedComponentsWithStats(cv2.morphologyEx(m,cv2.MORPH_CLOSE,np.ones((k,k),np.uint8)));K=[];r=int(.6*q)
    for i in range(1,n):
        x,y,b,h,f=st[i]
        lang,schmal=max(b,h),min(b,h)
        if lang<10*q or schmal>min(4*q,.06*lang+.6*q):continue
        daneben=x>x1+1.2*q or x+b<x0-4*q                              # links stehen Klammern und Stimmennamen
        # was an die Bildkante stoesst, darf keine Notenzeile beruehren und kein schmaler gerader Strich ueber die Seite sein (Liedtextlinie, Bogen)
        beruehrt=any(x<b_ and x+b>a_ and y<v[-1]+1.5*q and y+h>v[0]-1.5*q for a_,b_,v,_ in linien)
        # Akkolade links am System, Bogen ueber dem Seitenende: nah an einer Notenzeile zaehlt nur, was viel laenger ist
        if h>b and h<30*q and any(y<v[-1]+q and y+h>v[0]-q and max(a_-x-b,x-b_)<3.5*q for a_,b_,v,_ in linien):continue
        if b>h and b<60*q and any(max(v[0]-y-h,y-v[-1])<6*q for _,_,v,_ in linien):continue
        if h>b and (daneben or (x<=r or x+b>=W-r) and not beruehrt) or b>h and (y<=r or y+h>=H-r) and not beruehrt:K.append(i)
    M0=leer.copy();K0=[];z=np.arange(W)[None]
    for sp in(0,1):
        li=[(W-1-b_,W-1-a_,v,g) for a_,b_,v,g in linien] if sp else linien;mm=m[:,::-1] if sp else m;x=strich(mm,q,li)
        if x is None:continue
        T=np.abs(z-x[:,None])<.22*q;aussen=z<x[:,None]
        # links davon liegt kein Papier mehr; stehen dort doch Zeichen, geht nur der Strich weg
        nn,ll,ss,_=cv2.connectedComponentsWithStats((mm*(aussen&~T)).astype(np.uint8))
        if not((ss[1:,3]>.5*q)&(ss[1:,3]<3*q)&(ss[1:,2]>.3*q)).sum()>3:T|=aussen
        # Schatten neben der Kante: liegt der Systemstrich gleich daneben, passt dazwischen nur die Akkolade, keine Schrift
        o_,u_=int(min(l_[2][0] for l_ in li)),int(max(l_[2][-1] for l_ in li));off=np.arange(int(q),int(6*q));zz=np.arange(o_,u_,2)
        g=mm[zz[:,None],np.clip(np.round(x[zz][:,None]+off).astype(int),0,W-1)];g=(g|np.roll(g,1,1)).mean(0);j=int(g.argmax())
        if g[j]>.4 and off[j]>1.9*q:T|=(z>=x[:,None])&(z<x[:,None]+off[j]-1.5*q)
        T&=mm>0;K0.append([int(W-1-x.max()) if sp else int(max(0,x.min())),0,int(np.ptp(x))+3,H]);M0|=T[:,::-1] if sp else T
    if not K:return (cv2.dilate(M0.astype(np.uint8),np.ones((5,5),np.uint8))>0,K0) if K0 else (leer,[])
    M=np.isin(l,K);nah=cv2.dilate(M.astype(np.uint8),np.ones((int(1.2*q)|1,)*2,np.uint8))>0
    klein=np.zeros(n,bool)                                            # Kruemel derselben Kante
    for i in np.unique(l[nah]):
        if i and i not in K and max(st[i][2],st[i][3])<.8*q and (st[i][0]>x1+1.2*q or st[i][0]+st[i][2]<x0-4*q or st[i][1]<=2*r or st[i][1]+st[i][3]>=H-2*r):klein[i]=True
    M|=klein[l]|M0;return cv2.dilate(M.astype(np.uint8),np.ones((5,5),np.uint8))>0,K0+[[int(v) for v in st[i][:4]] for i in K]
def anwenden(npz,vor):
    """aus der gemerkten Seite und der gesaeuberten Fassung nehmen; die Funde kommen in die Liste der Papierspuren"""
    import putzen
    z=dict(np.load(npz,allow_pickle=True));li=[tuple(x) for x in z['l']]
    if not li:return vor,0
    O=putzen.hintergrund(z['orig']);M,K=finde(O,float(np.median([g[3] for g in li])),li)
    if not K:return vor,0
    z['orig']=z['orig'].copy();z['orig'][M]=np.quantile(z['orig'],.9)
    for k in('b','roh'):z[k]=z[k].copy();z[k][M]=0
    for k in('hohl','dick'):
        if z[k].shape==M.shape:z[k]=z[k].copy();z[k][M]=0
    P=[list(p) for p in z['papier']]+[[*k,'rand',1.] for k in K];A=np.empty((len(P),6),object)
    for i,p in enumerate(P):A[i,:]=(list(p)+[1.])[:6]
    z['papier']=A;np.savez(npz,**z)
    m=cv2.resize(M.astype(np.uint8),vor.shape[::-1],interpolation=cv2.INTER_NEAREST)>0;vor=vor.copy();vor[m]=255;return vor,len(K)
if __name__=='__main__':
    import sys,os,putzen;A=[]
    for f in sys.argv[1:]:
        z=np.load(f,allow_pickle=True)
        if 'orig' not in z.files:continue
        li=[tuple(x) for x in z['l']];q=float(np.median([g[3] for g in li]));O=putzen.hintergrund(z['orig']);M,K=finde(O,q,li)
        if K:
            print(os.path.basename(f),O.shape,round(q),K,flush=True);b=cv2.cvtColor(255-(O*255).astype(np.uint8),cv2.COLOR_GRAY2BGR);b[M]=(0,0,255);h=700;b=cv2.resize(b,(int(b.shape[1]*h/b.shape[0]),h),interpolation=cv2.INTER_AREA)[:,:560];c=np.full((h,565,3),190,np.uint8);c[:,:b.shape[1]]=b;cv2.putText(c,os.path.basename(f),(5,20),0,.6,(255,0,0),2);A.append(c)
    while len(A)%5:A.append(A[0]*0+190)
    if A:cv2.imwrite('blattkante.png',np.vstack([np.hstack(A[i:i+5]) for i in range(0,len(A),5)]))
