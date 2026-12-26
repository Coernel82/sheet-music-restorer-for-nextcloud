"""Kratzer und Schmutzstreifen vom Scanner: ein duenner, fast senkrechter Strich ueber die halbe Seite, der auch zwischen den Systemen weiterlaeuft."""
import cv2,numpy as np
def finde(v,q,systeme=()):
    """v: Tinte 0..1 -> [(x oben, x unten, y0, y1)] als Geraden ueber die Bildhoehe"""
    H,W=v.shape;s=max(4,int(q/4));k=max(4,int(.35*q));h=H//s;V=cv2.resize(v[:h*s],(W,h),interpolation=cv2.INTER_AREA);V=cv2.blur(V,(3,1))
    A=np.maximum(np.pad(V,((0,0),(k,0)))[:,:W],np.pad(V,((0,0),(0,k)))[:,k:]);ja=((V-A)>.035);zu=(V>.55)|(A>.3)           # zu: von Zeichen verdeckt, sagt nichts aus
    ja=cv2.dilate((ja&~zu).astype(np.uint8),np.ones((1,3),np.uint8))>0;aus=[];y=np.arange(h);J=ja.astype(np.float32);Z=zu.astype(np.float32);F=[]
    for m in np.arange(-.035,.0351,1.5/H):
        d=np.round(m*(y-h/2)*s).astype(int);M=np.zeros(W,np.float32);N=np.zeros(W,np.float32)
        for i in range(h):
            a=d[i];x0,x1=max(0,-a),min(W,W-a);M[x0:x1]+=J[i,x0+a:x1+a];N[x0:x1]+=1-Z[i,x0+a:x1+a]
        g=M/np.maximum(N,1);
        for x in np.flatnonzero((M>.3*h)&(g>.45)):F.append((float(M[x]),int(x),float(m)))
    F.sort(reverse=True)
    for w,x,m in F:
        if any(abs((x+m*t)-(a+n*t))<.6*q for a,n,_,_ in aus for t in(-H/3,0,H/3)):continue
        xs=np.round(x+m*(y-h/2)*s).astype(int);g=(xs>=0)&(xs<W);t=np.zeros(h,bool);z=np.zeros(h,bool);t[g]=ja[y[g],xs[g]];z[g]=zu[y[g],xs[g]]
        # laengster Abschnitt ohne groessere Luecke (3 q), Verdecktes zaehlt nicht
        L=int(3*q/s);best=(0,0);a=None;fehl=0;letzt=0
        for i in range(h):
            if t[i]:
                if a is None:a=i
                fehl=0;letzt=i
            elif not z[i] and a is not None:
                fehl+=1
                if fehl>L:
                    if letzt-a>best[1]-best[0]:best=(a,letzt)
                    a=None;fehl=0
        if a is not None and letzt-a>best[1]-best[0]:best=(a,letzt)
        a,e=best;fr=~z[a:e+1]
        if (e-a)*s<.42*H or fr.sum()*s<.2*H or t[a:e+1][fr].mean()<.85:continue
        if len(systeme) and sum(min(e*s,u+2*q)-max(a*s,o-2*q)>0 for _,_,o,u in systeme)<2:continue
        aus.append((x,m,a*s,(e+1)*s))
    return aus
def entfernen(gl,orig,q,systeme):
    """nimmt nur den Kontrast des Streifens weg; Zeichen, die er kreuzt, bleiben. -> Anzahl"""
    H,W=gl.shape;G=finde(np.clip(gl,0,1),q,systeme);b=max(3,int(.2*q));wo=orig.astype(np.float32);off=np.arange(-b,b+1)
    for x,m,y0,y1 in G:
        y0,y1=max(0,y0-int(q)),min(H,y1+int(q));ys=np.arange(y0,y1);xs=np.clip(np.round(x+m*(ys-H/2)).astype(int),2*b+1,W-2*b-2);IX=xs[:,None]+off;IY=ys[:,None]
        for B,vz in((gl,1),(wo,-1)):
            P=B[IY,IX]*vz;R=np.minimum(np.median(B[IY,xs[:,None]-b-1-np.arange(3)]*vz,1),np.median(B[IY,xs[:,None]+b+1+np.arange(3)]*vz,1))[:,None];D=np.maximum(P-R,0);grenz=.5 if vz==1 else 110;still=(P.max(1)-R[:,0])<grenz
            f=int(6*q);J=np.zeros_like(D)
            for i in range(0,len(ys),f//2):
                w=slice(max(0,i-f),i+f);st=still[w]
                if st.sum()>8:J[i:i+f//2]=np.quantile(D[w][st],.9,axis=0)
            B[IY,IX]-=vz*np.where(still[:,None],np.maximum(J,D*(J>0)),J)
    if G:orig[:]=np.clip(wo,0,255).astype(np.uint8);np.clip(gl,0,None,out=gl)
    # Walzenspuren: hohe schmale Flecken seitlich neben allen Systemen am Blattrand
    if len(systeme):
        l,r=min(t[0] for t in systeme),max(t[1] for t in systeme);n,la,st,_=cv2.connectedComponentsWithStats(cv2.dilate((gl>.3).astype(np.uint8),np.ones((5,5),np.uint8)))
        for j in range(1,n):
            a,o,w,h,_=st[j]
            if h>1.2*q and h>2.5*w and (a+w<l-2.5*q and a+w<.06*W or a>r+.8*q and a>.94*W):fl=(slice(o,o+h),slice(a,a+w));mk=la[fl]==j;gl[fl][mk]=0;orig[fl][mk]=np.maximum(orig[fl][mk],245);G.append((a,0,o,o+h))
    return len(G)
