"""Merkmale fuer Handschrift: Schraege und Krummheit der Haelse, Streuung der Koepfe"""
import sys,numpy as np,cv2,geometrie as G,putzen,time
def merkmale(z):
    b=z['b'].copy();li=[tuple(x) for x in z['l']]
    if not li:return None
    q=float(np.median([g[3] for g in li]))
    # senkrechte Striche: laenger als 2 Abstaende, schmal; auch schraege bis 20 Grad
    m=(b>.5).astype(np.uint8);w=[]
    for x0,x1,v,_ in li:
        y0,y1=max(0,int(v[0]-4*q)),min(b.shape[0],int(v[-1]+4*q));s=m[y0:y1,max(0,int(x0)):int(x1)]
        sk=cv2.morphologyEx(s,cv2.MORPH_OPEN,np.ones((int(.9*q),1),np.uint8));sk=cv2.dilate(sk,np.ones((3,3),np.uint8));n,l,st,_=cv2.connectedComponentsWithStats(sk)
        for j in range(1,n):
            x,y,bb,h,a=st[j]
            if h<2.2*q or bb>1.3*q or a/h>.45*q:continue
            k=l[y:y+h,x:x+bb]==j;yy=np.flatnonzero(k.any(1));br=k.sum(1)[yy];g_=br<=max(1.45*np.percentile(br,30),.2*q);yy=yy[g_]      # Zeilen mit Kopf, Faehnchen oder Balken zaehlen nicht
            if len(yy)<1.8*q:continue
            xx=np.array([np.flatnonzero(k[i]).mean() for i in yy]);p=np.polyfit(yy,xx,1);r=np.abs(xx-np.polyval(p,yy));w.append((np.degrees(np.arctan(p[0])),np.percentile(r,90)/q,h/q))
    w=np.array(w) if w else np.zeros((0,3))
    k,F=G.koepfe(z['b'].copy(),q)
    if len(w)<8:return len(w),0,0,0,len(k),q
    med=np.median(w[:,0]);return len(w),round(float(np.percentile(np.abs(w[:,0]-med),75)),2),round(float((np.abs(w[:,0]-med)>2.5).mean()),2),round(float(np.median(w[:,1])),3),len(k),round(q,1)
def handschrift(z):
    """-> (ja/nein, Messwerte). Gemessen 24.12.2026 an 22 Seiten: Streuung der Halsrichtung gedruckt hoechstens .9 Grad, von Hand mindestens 1.4"""
    m=merkmale(z)
    if m is None:return False,None
    return bool(m[0]>=12 and m[1]>=1.15 and m[2]>=.12),[float(v) for v in m]
if __name__=='__main__':
    for k in sys.argv[1:]:
        try:print(k,merkmale(np.load(f'roh/{k}.npz',allow_pickle=True)),flush=True)
        except FileNotFoundError:print(k,'fehlt')
