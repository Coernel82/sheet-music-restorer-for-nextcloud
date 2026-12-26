"""Kopierschmutz: dichte Wolken winziger Punkte. Einzelne Punkte (Staccato, i-Punkte, Verlaengerungspunkte) stehen nie zu Dutzenden beieinander."""
import cv2,numpy as np
def weg(g,dpi,einbit=False):
    """-> (Bild ohne Punktwolken, Zahl der entfernten Punkte)"""
    f=dpi/25.4;papier=float(np.percentile(g[::7,::7],80));m=(g<papier-70).astype(np.uint8);n,l,st,c=cv2.connectedComponentsWithStats(m,connectivity=8)
    if n<60:return g,0
    a=st[:,4];gr=np.maximum(st[:,2],st[:,3]);klein=(gr<.55*f)&(a<.16*f*f);klein[0]=False
    # Bleistift ist koernig, aber grau: nur satt schwarze Punkte sind Kopierschmutz; reine Schwarzweissscans kennen kein Grau
    if not einbit:klein&=np.bincount(l[g<papier-150],minlength=n)>.35*a
    if klein.sum()<20:return g,0
    H,W=g.shape;s=4;D=np.zeros((H//s+1,W//s+1),np.float32);y,x=(c[klein][:,1]/s).astype(int),(c[klein][:,0]/s).astype(int);np.add.at(D,(y,x),1);k=int(3*f/s)*2+1
    D=cv2.boxFilter(D,-1,(k,k),normalize=False);d=D[np.clip((c[:,1]/s).astype(int),0,D.shape[0]-1),np.clip((c[:,0]/s).astype(int),0,D.shape[1]-1)]      # Punkte im Umkreis von 6 mm
    # grosse Zeichen in der Naehe: dort nur bei sehr dichter Wolke
    gross=cv2.resize(((~klein)[l]&(l>0)).astype(np.uint8)*255,(D.shape[1],D.shape[0]),interpolation=cv2.INTER_AREA);R=cv2.blur((gross>30).astype(np.float32),(k,k))
    r=R[np.clip((c[:,1]/s).astype(int),0,D.shape[0]-1),np.clip((c[:,0]/s).astype(int),0,D.shape[1]-1)]
    raus=klein&(d>np.where(r<.03,22,60))
    # groebere Flecken mitten in einer Wolke am Seitenrand
    rand=(c[:,0]<.07*W)|(c[:,0]>.93*W)|(c[:,1]<.03*H)|(c[:,1]>.96*H);raus|=rand&(gr<4*f)&(d>70);raus[0]=False
    if not raus.any():return g,0
    M=cv2.dilate(raus[l].astype(np.uint8),np.ones((3,3),np.uint8))>0;M&=~(((~raus)[l])&(l>0));o=g.copy();o[M]=np.uint8(min(255,papier));return o,int(raus.sum())
if __name__=='__main__':
    import sys,vorstufe,sqlite3,random
    B=[]
    for a in sys.argv[2:]:
        i,n=a.split(':');g=vorstufe.seite(int(i),n,400);o,z=weg(g,400);print(a,z,flush=True)
        if z:B.append(cv2.resize(np.hstack([g,o]),(1200,int(600*g.shape[0]/g.shape[1])),interpolation=cv2.INTER_AREA))
    if B:
        h=max(b.shape[0] for b in B);cv2.imwrite(sys.argv[1],np.vstack(B))
