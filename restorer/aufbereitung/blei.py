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
def ebene(o,n,q):
    """Graustufenbild 0..1 nur mit den blassen Eintragungen, oder None"""
    laenge,zahl,m=verlust(o,n,q)
    if zahl<4 or laenge<5:return None
    H,W=o.shape;m=cv2.resize(cv2.dilate(m,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(2*int(.45*q)+1,)*2)),(W,H),interpolation=cv2.INTER_NEAREST)      # auch die feinen Reste zwischen den Strichen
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
