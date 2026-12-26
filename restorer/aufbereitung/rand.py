"""Spuren vom Papier statt von der Musik: Lochung, Heftklammern, Knickkanten. Nur am Blattrand gesucht.
loch = runde, ganz ausgefuellte schwarze Scheibe in Lochgroesse (Seitenzahl im Kreis ist nicht ausgefuellt und bleibt)."""
import cv2,numpy as np
def finde(m,dpi,systeme=()):
    """m: Tinte 0/1 der ganzen Seite; systeme: [(x0,x1,oben,unten)] in Pixeln von m -> [(art,x,y,b,h,maske im Kasten)]"""
    H,W=m.shape;mm=dpi/25.4;aus=[];weg=np.zeros((H,W),np.uint8);E=lambda d:cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(int(round(d*mm))|1,)*2)
    o=cv2.morphologyEx(m,cv2.MORPH_OPEN,E(3.3));n,l,st,_=cv2.connectedComponentsWithStats(o)          # Scheiben, auch wenn sie eine Klammer oder Linie beruehren
    for j in range(1,n):
        x,y,w,h,a=st[j];cx,cy=x+w/2,y+h/2
        if not 3.8*mm<=min(w,h) or max(w,h)>8.5*mm or max(w,h)>1.2*min(w,h) or min(cx,W-cx)>24*mm:continue
        k=(l[y:y+h,x:x+w]==j).astype(np.uint8);K,_=cv2.findContours(k,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_NONE);c=max(K,key=cv2.contourArea)[:,0]+.5;r=np.linalg.norm(c-[w/2,h/2],axis=1)
        yy,xx=np.mgrid[:h,:w];kern=((xx+.5-w/2)/(w/2))**2+((yy+.5-h/2)/(h/2))**2<.8
        if np.std(r)>.075*r.mean() or a<.7*w*h or m[y:y+h,x:x+w][kern].mean()<.985:continue
        ra=max(w,h)/2+.35*mm;g=int(ra)+2;X,Y=int(cx),int(cy);s=np.zeros((H,W),np.uint8);cv2.circle(s,(X,Y),int(round(ra)),1,-1);x0,y0,x1,y1=max(0,X-g),max(0,Y-g),min(W,X+g+1),min(H,Y+g+1);weg|=s;aus.append(('loch',x0,y0,x1-x0,y1-y0,s[y0:y1,x0:x1]))
    n,l,st,_=cv2.connectedComponentsWithStats(cv2.morphologyEx(m&(1-weg),cv2.MORPH_CLOSE,E(.5)))
    for j in range(1,n):
        x,y,w,h,a=st[j];cx,cy=x+w/2,y+h/2
        if a<.5*mm*mm or min(cx,W-cx)>45*mm or min(cy,H-cy)>45*mm or any(p-4*mm<cx<q+4*mm and ob-7*mm<cy<un+7*mm for p,q,ob,un in systeme):continue
        k=(l[y:y+h,x:x+w]==j).astype(np.uint8);p=np.argwhere(k)[:,::-1].astype(np.float32);_,(b1,b2),_=cv2.minAreaRect(p);lang,kurz=max(b1,b2),min(b1,b2);v=cv2.fitLine(p,cv2.DIST_L2,0,.01,.01).ravel();wi=np.degrees(np.arctan2(abs(v[1]),abs(v[0])))
        if 7*mm<lang<16*mm and kurz<1.7*mm and a>.3*lang*max(kurz,1) and 12<wi<78 and min(cx,W-cx)<32*mm and min(cy,H-cy)<32*mm:aus.append(('klammer',x,y,w,h,k))
        elif 12*mm<lang and 25<wi<65 and kurz<max(2*mm,.08*lang) and min(x,W-x-w)<8*mm and min(y,H-y-h)<8*mm:aus.append(('knick',x,y,w,h,k))
    return aus
def entfernen(i,orig,systeme,dpi=400,klein=150):
    """i: Tinte 0..1 in dpi; loescht die Funde in i und meldet sie als Kaesten"""
    H,W=i.shape;f=klein/dpi;z=lambda a:cv2.resize(a,(int(W*f),int(H*f)),interpolation=cv2.INTER_AREA);m=(z(np.clip(i,0,1).astype(np.float32))>.45).astype(np.uint8);aus=[]
    # Lochung im unveraenderten Bild suchen: die Hintergrundberechnung hellt grosse schwarze Flaechen auf
    g=z(orig);m|=(g<90).astype(np.uint8)
    for art,x,y,w,h,k in finde(m,klein,[tuple(v*f for v in s) for s in systeme]):
        X,Y,X1,Y1=int(x/f),int(y/f),min(W,int((x+w)/f)+1),min(H,int((y+h)/f)+1);K=cv2.resize(k,(X1-X,Y1-Y),interpolation=cv2.INTER_NEAREST);K=cv2.dilate(K,np.ones((7,7),np.uint8));i[Y:Y1,X:X1][K>0]=0;aus.append([X,Y,X1-X,Y1-Y,art,0])
    return aus
