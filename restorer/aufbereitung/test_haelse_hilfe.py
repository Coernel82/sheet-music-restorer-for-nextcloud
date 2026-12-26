"""Einfache Halssuche nur zum Messen: senkrechte Striche mit gefuelltem Kopf an genau einem Ende -> [(x,y_oben,y_unten,'auf'|'ab')]"""
import cv2,numpy as np
def haelse(O,q,linien):
    m=(O>.35).astype(np.uint8);H,W=m.shape
    ohne=m.copy();k=np.ones((1,int(2.5*q)|1),np.uint8);quer=cv2.morphologyEx(m,cv2.MORPH_OPEN,k)
    duenn=cv2.morphologyEx(quer,cv2.MORPH_OPEN,np.ones((max(3,int(.35*q))|1,1),np.uint8));ohne[(quer>0)&(duenn==0)]=0
    ohne=cv2.morphologyEx(ohne,cv2.MORPH_CLOSE,np.ones((int(.3*q)|1,1),np.uint8))
    kopf=cv2.morphologyEx(cv2.morphologyEx(ohne,cv2.MORPH_CLOSE,np.ones((3,3),np.uint8)),cv2.MORPH_OPEN,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(int(.7*q)|1,int(.55*q)|1)))
    v=cv2.morphologyEx(ohne,cv2.MORPH_OPEN,np.ones((int(1.8*q)|1,1),np.uint8));n,lab,st,_=cv2.connectedComponentsWithStats(v);aus=[]
    for j in range(1,n):
        x,y,w,h,a=st[j]
        if not(2.2*q<=h<=6*q) or w>1.6*q:continue
        C=lab[y:y+h,x:x+w]==j;laenge=C.sum(0)                          # Kern = Spalten fast voller Laenge
        kern=np.flatnonzero(laenge>=.8*laenge.max());gr=np.split(kern,np.flatnonzero(np.diff(kern)>1)+1);g=max(gr,key=lambda g_:laenge[g_].sum())
        if not .06*q<=len(g)<=.34*q or laenge.max()<2.2*q:continue
        ys=np.flatnonzero(C[:,g].any(1));o,u=y+int(ys[0]),y+int(ys[-1])+1;xm=x+float(g.mean());ws=len(g)
        if not any(l[0]-q<xm<l[1]+q and o<l[2][-1]+6*q and u>l[2][0]-6*q for l in linien):continue
        def voll(cx,cy):
            a_,b_=int(cx-.4*q),int(cx+.4*q)+1;c_,d_=int(cy-.3*q),int(cy+.3*q)+1
            if a_<0 or c_<0 or b_>W or d_>H:return 0.
            return float(kopf[c_:d_,a_:b_].mean())
        unten=max(voll(xm-ws/2-.55*q,u-dy*q) for dy in(0,.3,.6))        # Hals nach oben: Kopf links unten
        oben=max(voll(xm+ws/2+.55*q,o+dy*q) for dy in(0,.3,.6))         # Hals nach unten: Kopf rechts oben
        if (unten>.6)==(oben>.6):continue
        aus.append((xm,float(o),float(u),'auf' if unten>.6 else 'ab'))
    return aus
