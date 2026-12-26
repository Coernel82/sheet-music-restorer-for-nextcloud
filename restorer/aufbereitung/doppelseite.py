"""Doppelseiten (zwei Buchseiten auf einem Querformat) erkennen und die Trennstelle finden"""
import cv2,numpy as np
def trennstelle(g):
    """g: Graubild -> Spalte, an der getrennt wird, oder None. Quer gedruckte Noten laufen ueber die Mitte und bleiben ganz"""
    H,W=g.shape
    if not 1.2<W/H<1.75:return None
    f=1400/W;k=cv2.resize(g,None,fx=f,fy=f,interpolation=cv2.INTER_AREA);h,w=k.shape;m=(cv2.GaussianBlur(k,(0,0),20).astype(int)-k>28).astype(np.uint8)
    li=cv2.morphologyEx(m,cv2.MORPH_OPEN,np.ones((1,45),np.uint8));st=cv2.morphologyEx(m,cv2.MORPH_OPEN,np.ones((45,1),np.uint8))
    if st.sum()>1.5*li.sum():return None                                  # liegt quer: erst drehen
    a,b=int(.40*w),int(.60*w);z=li.sum(0).astype(float);l,r=np.median(z[int(.08*w):a]),np.median(z[b:int(.92*w)])
    if max(l,r)<4:return None                                             # keine Noten
    s=cv2.blur(m[int(.04*h):int(.96*h)].sum(0).astype(np.float32).reshape(1,-1),(max(3,w//150)|1,1)).ravel()   # Tinte je Spalte ohne den Falz selbst
    leer=cv2.blur(z.reshape(1,-1).astype(np.float32),(w//90|1,1)).ravel()<=.12*max(l,r)
    ink=lambda t:m[:,t].sum()
    if min(ink(slice(int(.05*w),a)),ink(slice(b,int(.95*w))))<.004*h*w*.35:return None      # eine Haelfte leer
    best=None;x=a
    while x<b:
        if leer[x]:
            y=x
            while y<b and leer[y]:y+=1
            if y-x>=.012*w and(best is None or y-x>best[1]-best[0]):best=(x,y)
            x=y
        x+=1
    if best is None:return None
    x0,y0=best;grund=np.percentile(cv2.GaussianBlur(k,(0,0),2)[int(.05*h):int(.95*h),x0:y0],90,axis=0);dunkel=np.median(grund)-grund      # Papierton, nicht Tinte: ein Systemstrich oder eine Akkolade ist kein Falz
    if dunkel.max()>12 and 0<np.argmax(dunkel)<y0-x0-1:mitte=x0+int(np.argmax(dunkel))
    else:
        # freieste Stelle: laengster Abschnitt fast ohne Tinte, Mitte davon (Klammern, Taktzahlen und Eintragungen bleiben heil)
        t=s[x0:y0];frei=t<=np.percentile(t,10)+.004*h;be=(0,(x0+y0)//2);a_=0
        for u in range(len(frei)+1):
            if u==len(frei) or not frei[u]:
                if u-a_>be[0]:be=(u-a_,x0+(a_+u)//2)
                a_=u+1
        mitte=be[1]
    return int(mitte/f)
if __name__=='__main__':
    import sys;sys.path.insert(0,'../../restorer')
    import db,bild,pypdfium2 as P
    c=db.verbinden();R=[]
    for a in sys.argv[1:]:
        i,n=map(int,a.split(':'));d=P.PdfDocument(str(bild.dateien(c,i)[0]));g=np.squeeze(d[n-1].render(scale=1.6,grayscale=True).to_numpy()).copy();t=trennstelle(g);v=cv2.cvtColor(g,8)
        if t:cv2.line(v,(t,0),(t,len(g)),(0,0,255),6)
        v=cv2.resize(v,(400,int(400*g.shape[0]/g.shape[1])));f=np.full((320,404,3),128,np.uint8);v=v[:300];f[18:18+len(v),2:402]=v;cv2.putText(f,f'{a} {t}',(3,13),0,.45,(255,255,255),1);R.append(f);print(a,g.shape,t)
    while len(R)%6:R.append(np.full((320,404,3),128,np.uint8))
    cv2.imwrite('dopp.png',np.vstack([np.hstack(R[i:i+6]) for i in range(0,len(R),6)]))
