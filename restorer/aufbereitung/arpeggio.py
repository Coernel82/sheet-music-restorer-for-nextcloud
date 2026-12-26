"""Arpeggio: senkrechte Wellenlinie vor einem Akkord. Sie bleibt Druck; unerkannt wuerde sie als Notenhals begradigt und ihre Rundungen als hohler Kopf
gelesen. Kennzeichen: schmal, hoch und die Mittellinie pendelt gleichmaessig hin und her (ein Hals pendelt nicht, eine Klammer nur einmal). Masse in q."""
import cv2,numpy as np
HOCH=3.4;SCHMAL=(.22,.85);HUB=.045;SCHWUNG=(.28,.95)      # Hoehe (Viertelpausen sind 3 hoch), Breite, halber Hub der Mittellinie, Laenge einer Halbwelle
SINUS=.2;DICHTE=1.55                      # Aufloesungszeichen und Haelse mit Koepfen kommen auf hoechstens 1,43 Wechsel je Abstand, Wellen auf 1,67 und mehr
GUETE=[]
def welle(M,q):
    """M: Maske eines Flecks -> Zahl der Halbwellen (0: keine Welle)"""
    v=M.any(1);y=np.flatnonzero(v)
    if len(y)<.8*M.shape[0]:return 0
    l=M.argmax(1)[y];r=M.shape[1]-1-M[:,::-1].argmax(1)[y];c=(l+r)/2.;g=max(3,int(.12*q)|1)
    c=np.convolve(np.pad(np.interp(np.arange(M.shape[0]),y,c),g//2,'edge'),np.ones(g)/g,'valid');n=np.arange(len(c));c=c-np.polyval(np.polyfit(n,c,1),n)
    zu=0;stand=0;W=[]
    for i,w in enumerate(c):                                         # Wechsel der Seite, erst ab dem Mindesthub gezaehlt
        s=1 if w>HUB*q else -1 if w<-HUB*q else 0
        if s and s!=stand:
            if stand:W.append(i)
            stand=s
    if len(W)<3:return 0
    d=np.diff(W)/q
    if np.median(d)<SCHWUNG[0] or np.median(d)>SCHWUNG[1] or d.max()>3.4*np.median(d) or (W[-1]-W[0])<.5*len(c) or (len(W)+1)*q/len(c)<DICHTE:return 0
    n=np.arange(len(c));best=0.                                      # gleichmaessige Welle: eine Sinuslinie erklaert den groessten Teil
    for T in np.arange(.6,1.9,.05)*q:
        S=np.stack([np.sin(2*np.pi*n/T),np.cos(2*np.pi*n/T),np.ones(len(c)),n/len(c)],1);r=c-S@np.linalg.lstsq(S,c,rcond=None)[0];best=max(best,1-r.var()/max(c.var(),1e-6))
    GUETE.append((round(float(best),2),len(W)+1,round((len(W)+1)*q/len(c),2)))
    return len(W)+1 if best>=SINUS else 0
def finde(b,q,linien):
    """b: Tinte -> [(x0,y0,Maske)]"""
    m=(b>.35).astype(np.uint8);r=.12*q
    for x0,x1,ys,_ in linien:                                        # Notenlinien heraus, die Welle ueber die Luecken wieder schliessen
        for y in ys:m[max(0,int(y-r)):int(y+r)+2,max(0,int(x0)-2):int(x1)+3]=0
    z=cv2.morphologyEx(m,cv2.MORPH_CLOSE,np.ones((int(.42*q)|1,1),np.uint8));n,l,st,_=cv2.connectedComponentsWithStats(z);aus=[]
    for j in range(1,n):
        x,y,w,h,_a=st[j]
        if h<HOCH*q or not SCHMAL[0]*q<=w<=SCHMAL[1]*q:continue
        M=l[y:y+h,x:x+w]==j
        if np.median(M.sum(1))>.45*q:continue
        if welle(M,q)>=6:aus.append((int(x),int(y),M))
    return aus
def maske(A,form,q):
    m=np.zeros(form,np.uint8)
    for x,y,M in A:m[y:y+M.shape[0],x:x+M.shape[1]]|=M.astype(np.uint8)
    return cv2.dilate(m,np.ones((int(.12*q)|1,)*2,np.uint8))>0
