"""Blasse Eintragungen (Bleistift): graue Striche im Original, von denen in der gesaeuberten Seite zu wenig uebrig ist"""
import cv2,numpy as np,putzen
def verlust(o,n,q):
    """o: entzerrtes Original, n: gesaeuberte Seite (beide grau) -> (Laenge verlorener grauer Striche in Linienabstaenden, Zahl der Striche)"""
    O=putzen.hintergrund(o).astype(np.float32);H,W=O.shape;f=.35
    a=cv2.resize(O,None,fx=f,fy=f,interpolation=cv2.INTER_AREA);b=cv2.resize(n if n.shape==o.shape else cv2.resize(n,(W,H)),(a.shape[1],a.shape[0]),interpolation=cv2.INTER_AREA);qk=q*f
    g=cv2.GaussianBlur(a,(0,0),max(.8,.07*qk));r=float(np.median(np.abs(g[g<.3]-np.median(g[g<.3]))))*1.48
    hof=cv2.dilate((b<150).astype(np.uint8),np.ones((3,3),np.uint8));s=(g>max(.075,6*r)).astype(np.uint8)
    n_,l,st,_=cv2.connectedComponentsWithStats(cv2.morphologyEx(s,cv2.MORPH_CLOSE,np.ones((3,3),np.uint8)),connectivity=8);m=l>0
    fl=np.bincount(l.ravel(),minlength=n_).astype(float);da=np.bincount(l[hof>0],minlength=n_);hell=np.bincount(l.ravel(),weights=g.ravel(),minlength=n_)/np.maximum(fl,1)
    gr=np.maximum(st[:,2],st[:,3]);x,y=st[:,0]+st[:,2]/2,st[:,1]+st[:,3]/2;rand=(x<.035*a.shape[1])|(x>.965*a.shape[1])|(y<.02*a.shape[0])|(y>.98*a.shape[0])
    duenn=fl/np.maximum(gr,1)<.75*qk                                                   # Strich, keine Schattenflaeche
    ok=(gr>.9*qk)&(gr<14*qk)&(np.minimum(st[:,2],st[:,3])>.12*qk)&duenn&(hell<.5)&(da<.55*fl)&~rand;ok[0]=False
    return round(float((fl[ok]-da[ok]).sum()/(max(1.,.16*qk)*qk)),1),int(ok.sum()),(ok[l]).astype(np.uint8)
def einzelne(o,n,q):
    """Einzelne blasse Eintragung (P!, Atemzeichen), von der nur ein Teil nachgezeichnet wurde: Maske in Seitengroesse oder None.
    Gesucht wird ein blasser, halb nachgezeichneter Strich ausserhalb der Notenzeilen mit einem verlorenen, langen blassen Strich daneben.
    Viele solche Stellen auf einer Seite sind Papierkorn, dann nichts."""
    O=putzen.hintergrund(o).astype(np.float32);f=.35;H,W=o.shape;n=n if n.shape==o.shape else cv2.resize(n,(W,H))
    a=cv2.resize(O,None,fx=f,fy=f,interpolation=cv2.INTER_AREA);b=cv2.resize(n,a.shape[::-1],interpolation=cv2.INTER_AREA);qk=q*f
    g=cv2.GaussianBlur(a,(0,0),max(.8,.07*qk));u=g[g<.3];r=float(np.median(np.abs(u-np.median(u))))*1.48 if u.size else 0
    s=g>max(.05,6*r);k=max(1,int(.12*qk));N,l,st,_=cv2.connectedComponentsWithStats(cv2.morphologyEx(s.astype(np.uint8),cv2.MORPH_CLOSE,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(2*k+1,)*2)),connectivity=8)
    if N<2:return None
    L=l[s];fl=np.maximum(np.bincount(L,minlength=N),1).astype(float);tinte=(b<150).astype(np.uint8)
    da=np.bincount(l[s&(cv2.dilate(tinte,np.ones((3,3),np.uint8))>0)],minlength=N)/fl;hell=np.bincount(L,weights=g[s],minlength=N)/fl;mx=np.zeros(N);np.maximum.at(mx,L,g[s])
    gr=np.maximum(st[:,2],st[:,3])/qk;kl=np.minimum(st[:,2],st[:,3])/qk;dick=fl/np.maximum(gr,.01)/qk/qk
    zeile=cv2.dilate(cv2.morphologyEx(tinte,cv2.MORPH_OPEN,np.ones((1,int(12*qk)),np.uint8)),np.ones((int(1.6*qk),1),np.uint8));im=np.bincount(l[s&(zeile>0)],minlength=N)/fl
    dr=hell[(gr>1)&(gr<8)&(da>.8)];druck=np.median(dr) if dr.size else .4
    frei=im<.2;frei[0]=False
    anker=np.flatnonzero(frei&(gr>=1.2)&(gr<6)&(kl>=.5)&(da>=.3)&(hell<min(.25,.6*druck))&(mx<.6)&(dick<.9))
    weg=frei&(gr>.4)&(gr<5)&(da<.3)&(mx<.45)&(dick<.45);M=np.zeros(N,bool);z=0
    for i in anker:
        x,y,w,h=st[i,:4];dx=np.maximum(np.maximum(st[:,0]-x-w,x-st[:,0]-st[:,2]),0);dy=np.maximum(np.maximum(st[:,1]-y-h,y-st[:,1]-st[:,3]),0)
        g_=weg&(np.maximum(dx,dy)<1.5*qk)
        if not (gr[g_]>=1).any():continue
        g_[i]=True;S=st[g_]                                                             # alles in einer Flucht: Falz oder Linie, keine Schrift
        if min((S[:,0]+S[:,2]).max()-S[:,0].min(),(S[:,1]+S[:,3]).max()-S[:,1].min())<.9*qk:continue
        M|=g_;z+=1
    if not 0<z<=3:return None
    return cv2.resize(M[l].astype(np.uint8),(W,H),interpolation=cv2.INTER_NEAREST)
def ebene(o,n,q):
    """Graustufenbild 0..1 nur mit den blassen Eintragungen, oder None"""
    laenge,zahl,m=verlust(o,n,q)
    H,W=o.shape
    if zahl<4 or laenge<5:
        m=einzelne(o,n,q)
        if m is None:return None
        O=cv2.GaussianBlur(putzen.hintergrund(o).astype(np.float32),(0,0),max(.8,.05*q));n=n if n.shape==o.shape else cv2.resize(n,(W,H))
        m=cv2.dilate(m,np.ones((3,3),np.uint8))>0;v=O[m&(O>.04)]
        if not v.size:return None
        fak=float(np.clip(.6/max(np.percentile(v,90),.01),1.25,4))                      # so kraeftig, dass man es lesen kann
        return np.where(m&(cv2.dilate((n<140).astype(np.uint8),np.ones((3,3),np.uint8))==0)&(O>.04),np.clip(O*fak,0,.7),0).astype(np.float32)
    m=cv2.resize(cv2.dilate(m,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(2*int(.45*q)+1,)*2)),(W,H),interpolation=cv2.INTER_NEAREST)      # auch die feinen Reste zwischen den Strichen
    O=cv2.GaussianBlur(putzen.hintergrund(o).astype(np.float32),(0,0),.8);n=n if n.shape==o.shape else cv2.resize(n,(W,H))
    hof=cv2.dilate((n<140).astype(np.uint8),np.ones((3,3),np.uint8))
    return np.where((m>0)&(hof==0)&(O>.05),np.clip(O*1.25,0,.8),0).astype(np.float32)
def nachtragen(k,o,q):
    """blasse Eintragungen als graue Ebene zur fertigen Seite geben -> Zahl der ergaenzten Bildpunkte"""
    import pickle,vektor,pypdfium2 as P
    n=cv2.imread(f'roh/{k}_nach.png',0);e=ebene(o,n,q)
    if e is None:return 0
    s=pickle.load(open(f'roh/{k}.vek','rb'));H,W=s[:2];bl=s[4] if isinstance(s[4],np.ndarray) else np.zeros((H,W),np.float32)
    e=e if e.shape==(H,W) else cv2.resize(e,(W,H));s=(*s[:4],np.maximum(bl,e).astype(np.float32));pickle.dump(s,open(f'roh/{k}.vek','wb'));vektor.pdf(f'roh/{k}.pdf',[s])
    D=P.PdfDocument(f'roh/{k}.pdf');im=D[0].render(scale=400/72,grayscale=True).to_numpy();D.close();cv2.imwrite(f'roh/{k}_nach.png',im.reshape(im.shape[:2]));return int((e>0).sum())
if __name__=='__main__':
    import sys
    for k in sys.argv[1:]:
        z=np.load(f'roh/{k}.npz',allow_pickle=True);q=float(np.median([g[3] for g in z['l']]));n=cv2.imread(f'roh/{k}_nach.png',0);v=verlust(z['orig'],n,q);print(k,round(q),v[:2],flush=True)
        if k==sys.argv[1]:cv2.imwrite('d3.png',cv2.resize(255-v[2]*255,None,fx=.6,fy=.6))
