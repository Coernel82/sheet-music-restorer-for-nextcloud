"""Umrisse aus kurzen Geraden durch wenige Bezierkurven ersetzen: gleiche Form, weniger Daten"""
import numpy as np
TOL=.22          # groesste Abweichung in Pixeln bei 400 dpi (0,014 mm)
def _dicht(p):
    """Punkte hoechstens 2 Pixel auseinander, damit die Kurve auch zwischen den Ecken anliegt"""
    d=np.hypot(*(p[1:]-p[:-1]).T);n=np.clip(np.ceil(d/2),1,12).astype(int)
    if n.max()==1:return p
    i=np.repeat(np.arange(len(n)),n);t=(np.arange(len(i))-np.repeat(np.cumsum(n)-n,n))/n[i]
    return np.vstack([p[i]+(p[i+1]-p[i])*t[:,None],p[-1:]])
def _einheit(v):
    l=np.hypot(*v);return v/l if l>1e-9 else v
def _fit(p,a,b,aus,tief=0):
    n=len(p);s=p[-1]-p[0];l=np.hypot(*s)
    if l>1e-9:
        ab=np.abs((p[:,0]-p[0,0])*s[1]-(p[:,1]-p[0,1])*s[0])/l;laengs=((p-p[0])@s)/l
        if ab.max()<=TOL*.7 and laengs.min()>-TOL and laengs.max()<l+TOL:aus.append(p[-1:]);return
    if n<=2:aus.append(p[-1:]);return
    u=np.r_[0,np.cumsum(np.hypot(*(p[1:]-p[:-1]).T))];L=u[-1];u=u/L;halb=n//2
    for _ in range(4):
        m=1-u;B0,B1,B2,B3=m**3,3*u*m*m,3*u*u*m,u**3
        r=p-np.outer(B0+B1,p[0])-np.outer(B2+B3,p[-1]);c11=(B1*B1).sum();c22=(B2*B2).sum();c12=(B1*B2).sum()*(a@b);x1=(B1*(r@a)).sum();x2=(B2*(r@b)).sum()
        det=c11*c22-c12*c12
        if abs(det)<1e-9:break
        f1=(x1*c22-x2*c12)/det;f2=(c11*x2-c12*x1)/det
        if not(1e-3*L<f1<2*L and 1e-3*L<f2<2*L):f1=f2=L/3
        q1=p[0]+a*f1;q2=p[-1]+b*f2
        k=np.outer(B0,p[0])+np.outer(B1,q1)+np.outer(B2,q2)+np.outer(B3,p[-1]);e=np.hypot(*(k-p).T);halb=int(e[1:-1].argmax())+1
        if e.max()<=TOL:aus.append(np.array([q1,q2,p[-1]]));return
        if e.max()>6*TOL:break
        d1=3*(np.outer(m*m,q1-p[0])+np.outer(2*u*m,q2-q1)+np.outer(u*u,p[-1]-q2));d2=6*(np.outer(m,q2-2*q1+p[0])+np.outer(u,p[-1]-2*q2+q1))
        z=((k-p)*d1).sum(1);w=(d1*d1).sum(1)+((k-p)*d2).sum(1);u=np.clip(u-np.where(np.abs(w)>1e-9,z/np.where(w==0,1,w),0),0,1);u=np.maximum.accumulate(u)
    lo,hi=max(0,halb-2),min(n-1,halb+2);t=_einheit(p[lo]-p[hi]);_fit(p[:halb+1],a,t,aus,tief+1);_fit(p[halb:],-t,b,aus,tief+1)
def umriss(k):
    """geschlossener Linienzug -> (Start, [Stuecke]); Stueck = 1 Punkt (Gerade) oder 3 (Bezier)"""
    k=np.asarray(k,float);k=k[np.r_[True,np.hypot(*(k[1:]-k[:-1]).T)>1e-6]]
    if len(k)>1 and np.hypot(*(k[0]-k[-1]))<1e-6:k=k[:-1]
    if len(k)<4:return k[0],[x[None] for x in k[1:]]
    v=k-np.roll(k,1,0);w=np.roll(v,-1,0);lv,lw=np.hypot(*v.T),np.hypot(*w.T);wi=np.degrees(np.abs(np.arctan2(v[:,0]*w[:,1]-v[:,1]*w[:,0],(v*w).sum(1))))
    # Ecke: deutlicher Knick, oder Uebergang von einer langen Geraden
    ecke=np.flatnonzero((wi>42)|((wi>14)&(np.maximum(lv,lw)>9)))
    if not len(ecke):ecke=np.array([int(wi.argmax())])
    k=np.roll(k,-ecke[0],0);ecke=np.r_[ecke-ecke[0],len(k)];k=np.vstack([k,k[:1]]);aus=[]
    for i,j in zip(ecke[:-1],ecke[1:]):
        p=_dicht(k[i:j+1]);m=min(2,len(p)-1);_fit(p,_einheit(p[m]-p[0]),_einheit(p[-1-m]-p[-1]),aus)
    return k[0],aus
def text(k,f=10):
    """PDF-Pfad in ganzen Zehntelpixeln"""
    if len(k)<=8:                          # Linien, Haelse, Balken: gerade, dafuer eine Stelle genauer
        k=np.asarray(k,float)*f;return ' '.join('%s %s '%tuple(('%.1f'%v).removesuffix('.0') for v in p)+('l' if i else 'm') for i,p in enumerate(k))+' h'
    s,t=umriss(k);z=lambda p:'%d %d'%(round(p[0]*f),round(p[1]*f));a=[z(s)+' m']
    if len(t[-1])==1:t=t[:-1]              # letzte Gerade schliesst h
    for x in t:a.append(z(x[0])+' l' if len(x)==1 else ' '.join(map(z,x))+' c')
    return ' '.join(a)+' h'
