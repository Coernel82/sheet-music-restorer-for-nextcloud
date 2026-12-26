"""Gestrichelte Linien (8va, 8vb, cresc. - - -): kurze waagerechte Striche in regelmaessigem Abstand als gleich dicke Rechtecke zeichnen"""
import cv2,numpy as np
def finde(b,q,linien=(),mind=4):
    """b: Tinte ohne Notenlinien; -> [[(x0,x1,y,dicke),...], ...] je gestrichelter Linie von links nach rechts"""
    m=(b>.4).astype(np.uint8);n,l,st,ce=cv2.connectedComponentsWithStats(m);T=[]
    for j in range(1,n):
        x,y,w,h,a=st[j]
        if not .25*q<w<2.6*q or h>.5*q or a<.02*q*q or w<1.7*a/w:continue
        if any(x0-q<x<x1+q and v[0]-.35*q<ce[j][1]<v[-1]+.35*q for x0,x1,v,_ in linien):continue      # im System: Reste, keine Strichelung
        T.append((x,x+w,ce[j][1],a/w,h))
    T.sort();frei=[True]*len(T);aus=[]
    for i,t in enumerate(T):
        if not frei[i]:continue
        K=[i]
        while 1:
            u=T[K[-1]];s=0 if len(K)<3 else (u[2]-T[K[-3]][2])/max(1,u[0]-T[K[-3]][0]);kand=[]
            for j in range(K[-1]+1,len(T)):
                v=T[j]
                if v[0]>u[1]+2.4*q:break
                if frei[j] and v[0]>u[1]+.12*q and abs(v[2]-u[2]-np.clip(s,-.03,.03)*(v[0]-u[0]))<.14*q and abs(v[3]-u[3])<.6*max(v[3],u[3]):kand.append(j)
            if not kand:break
            K.append(kand[0])
        if len(K)<mind:continue
        L=[T[j] for j in K];P=np.diff([(a[0]+a[1])/2 for a in L]);w=np.array([a[1]-a[0] for a in L]);md=np.median(P)
        gut=np.abs(P-md)<.28*md
        if gut.mean()<.7 or np.mean(np.abs(w-np.median(w))<.35*np.median(w))<.65:continue
        for j in K:frei[j]=False
        aus.append([(a[0],a[1],float(a[2]),float(a[3])) for a in L])
    return aus
def formen(L):
    """gleich dicke Rechtecke auf einer Ausgleichsgeraden; Laenge im Druck +-1/4 -> Median"""
    A=np.array(L,float);c=(A[:,0]+A[:,1])/2;k=np.polyfit(c,A[:,2],1) if len(A)>3 else (0,np.median(A[:,2]));d=float(np.median(A[:,3]));w=np.median(A[:,1]-A[:,0]);aus=[]
    for (x0,x1,y,_),m in zip(A,c):
        h=(x1-x0)/2
        if abs(2*h-w)<.25*w:h=w/2
        a,b=np.polyval(k,m-h),np.polyval(k,m+h);aus.append(np.float32([[m-h,a-d/2],[m+h,b-d/2],[m+h,b+d/2],[m-h,a+d/2]]))
    return aus
