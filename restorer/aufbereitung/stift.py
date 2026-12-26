"""Bleistift auf gedruckten Noten: Schriftzuege, die blasser sind als selbst die Notenlinien derselben Seite. Sie werden nicht nachgezeichnet,
sondern bleiben als Grauton stehen, sonst waeren einzelne Buchstaben schwarz und andere zerrissen."""
import cv2,numpy as np
def finde(O,q,linien,koepfe,F):
    """O: Tinte 0..1 -> Maske der Bleistiftstriche. Die Schwaerze des Drucks geben die Notenlinien und die Kerne der Koepfe an"""
    H,W=O.shape;leer=np.zeros((H,W),bool)
    if len(koepfe)<8 or not F or not linien:return leer
    S=cv2.GaussianBlur(np.clip(O,0,1).astype(np.float32),(0,0),max(.6,.05*q));kopf=float(np.median([S[int(np.clip(y,0,H-1)),int(np.clip(x,0,W-1))] for x,y in koepfe]))
    L=[]
    for x0,x1,ys,_ in linien:
        for v in ys:r=max(1,int(.1*q));L.append(np.median(S[max(0,int(v)-r):int(v)+r+2,max(0,int(x0)):int(x1)].max(0)))
    satt=min(kopf,1.15*float(np.median(L)));grund=float(np.quantile(S[::7,::7],.6));t=max(.07,grund+.05)
    if .62*satt<t+.12:return leer                                     # blasse Kopie: Druck und Bleistift nicht zu trennen
    druck=cv2.dilate((S>.62*satt).astype(np.uint8),cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(2*int(.16*q)+1,)*2))>0      # samt weichem Rand
    m=((S>t)&~druck).astype(np.uint8);m=cv2.morphologyEx(m,cv2.MORPH_CLOSE,np.ones((3,3),np.uint8));sy=np.zeros((H,W),bool)
    for x0,x1,ys,_ in linien:                                        # blasse Notenlinien sind kein Bleistift
        for v in ys:m[max(0,int(v-.16*q)):int(v+.16*q)+2,max(0,int(x0-q)):int(x1+q)]=0
        sy[max(0,int(ys[0]-.3*q)):int(ys[-1]+.3*q),max(0,int(x0-q)):int(x1+q)]=True
    n,l,st,ce=cv2.connectedComponentsWithStats(m,connectivity=8);D=cv2.distanceTransform(m,cv2.DIST_L2,3)
    br=np.zeros(n,np.float32);np.maximum.at(br,l.ravel(),D.ravel());w,h,a=st[:,2],st[:,3],st[:,4]
    strich=(br>.05*q)&(br<.35*q)&(a>.05*q*q)&(a<.75*w*h+.1*q*q);strich[0]=False
    kern=strich&(np.minimum(w,h)>.45*q)&(np.maximum(w,h)<14*q);k=np.flatnonzero(kern);gut=np.zeros(n,bool)
    for i in k:                                                      # Schrift: mehrere Zeichen aehnlicher Hoehe nebeneinander
        nb=[j for j in k if j!=i and abs(ce[j][1]-ce[i][1])<1.3*q and max(st[i,0],st[j,0])-min(st[i,0]+w[i],st[j,0]+w[j])<3*q]
        if len(nb)>=2 or w[i]>3*q and h[i]>.8*q and nb:gut[i]=True
    if gut.sum()<4:return leer
    if gut.sum()>=12:                                                # sicher beschriftete Seite: auch einzelne kurze Woerter ausserhalb der Systeme
        for i in k:gut[i]|=not sy[int(ce[i][1]),int(ce[i][0])]
    zone=np.zeros((H,W),np.uint8)
    for i in np.flatnonzero(gut):x,y=st[i,0],st[i,1];r=int(.8*q);zone[max(0,y-r//2):y+h[i]+r//2,max(0,x-r):x+w[i]+r]=1
    j=np.clip(np.round(ce).astype(int),0,[W-1,H-1]);klein=(a>.012*q*q)&(br<.35*q)&(np.maximum(w,h)<3*q)&(zone[j[:,1],j[:,0]]>0);klein[0]=False      # Punkte und Reste derselben Schrift
    return (gut|klein)[l]
