"""Haelse blasser Scans, die nach dem Nachzeichnen als gestrichelter Druckrest stehen bleiben. Ursache: der Strich wird gefunden, der Kopf an
seinem Ende aber nicht, und ein kurzer Strich ohne Kopf gilt als Teil eines anderen Zeichens (er ist unter 3.2 q lang). Dasselbe geschieht
an erkannten Koepfen, deren Halsspur nur aus Resten besteht. Gezeichnet wird nur, wo Kopf UND Druckspur da sind; im Zweifel nichts."""
import numpy as np,cv2
import hohl as Z,halsrest as R
SITZ=.93             # Halsmitte neben der Kopfmitte in halben Kopfbreiten (wie halsrest)
NAH=.35              # Strichende und Kopfmitte duerfen in q so weit auseinanderliegen: unter einer halben Notenstufe
T=.06                # Tinte ueber dem Papier daneben, ab der eine Zeile als Druckrest zaehlt (wie halsrest)

def finde(vorlage,q,F,linien,se,lose,voll,halbe,ganze,sperr,wort=None):
    """se: gezeichnete Striche; lose: als kopflos verworfene; voll/halbe/ganze: erkannte Koepfe [(x,y)]; sperr: Kaesten erkannter anderer
    Zeichen [(x0,y0,x1,y1)] -> neue Haelse [(x,oben,unten)]"""
    if not F:return []
    A,C,W_=F;V=np.clip(vorlage,0,1).astype(np.float32);H,W=V.shape;band=Z.linienband(linien,H,W,q)
    verboten=np.zeros((H,W),bool) if wort is None else wort.copy()
    for x0,y0,x1,y1 in sperr:verboten[max(0,int(y0)):max(0,int(y1)+1),max(0,int(x0)):max(0,int(x1)+1)]=True
    P=(A,C,W_,.80*A,.42*C,W_-.08);g=int(max(P[0],P[1])*1.4)+1;form=None;S=None
    bekannt=[tuple(map(float,c[:2])) for c in list(voll)+list(halbe)+list(ganze)];neu=[]

    def im_system(x,y):
        # wie halsrest: Schluessel und Vorzeichnung am Anfang, Texte weit ueber und unter dem System bleiben aussen vor
        return any(a+2.3*q<x<z+q and v[0]-2.2*q<y<v[-1]+2.2*q for a,z,v,_ in linien)
    def hohlkopf(x,y):
        """hohler Kopf am Druck nahe (x,y), auch wenn die Kopfsuche ihn nicht nahm -> (x,y) oder None"""
        nonlocal form,S
        if form is None:
            S=cv2.GaussianBlur(V,(0,0),.05*q);Tm=cv2.GaussianBlur(Z.soll(P,g).astype(np.float32),(0,0),.05*q);form=(Tm,*Z.maske(P,g),g)
        b=R.kopfguete(S,form,band,int(round(x)),int(round(y)),int(.25*q))
        if b and b[0]>=R.GUETE and b[3]>=R.RING and b[4]<=R.LOCH*b[3] and abs(b[2]-y)<=NAH*q and abs(b[1]-x)<=.25*q:return float(b[1]),float(b[2])
        return None
    def hals(cx,cy,ri,xs=None):
        """ri=1: rechts nach oben, ri=-1: links nach unten -> (x,oben,unten) oder None"""
        k=R.kette(V,cx,cy,ri,A,q,band,T)
        if not k:return None
        d,l,x=k
        if xs is not None and abs(x-xs)>.2*q:return None
        x=float(x if xs is None else xs);e=cy-ri*l*q;o,u=min(cy,e),max(cy,e);xi=int(round(x))
        if R.taktstrich(V,cy,ri,xi,l,q,band,linien,T):return None
        if verboten[max(0,int(o)):int(u)+1,max(0,xi-1):xi+2].any():return None
        for hx,hy in bekannt+[(h[3],h[4]) for h in neu]:             # nie durch einen fremden Kopf: nur Koepfe desselben Akkords, seitlich am Hals
            if abs(hx-x)<.55*A and o-.3*q<hy<u+.3*q:return None
        for s in list(se)+neu:                                       # steht dort schon ein Strich, ist nichts zu tun
            if abs((s[0]+s[2 if len(s)>3 else 0])/2-x)<.4*q and min(s[3 if len(s)>3 else 2],u)-max(s[1],o)>.3*q:return None
        return x,o,u
    def hat_hals(cx,cy):
        """irgendein Strich seitlich am Kopf, auch am Nachbarn im Akkord"""
        nah=[(cx,cy)]+[c for c in bekannt if abs(c[0]-cx)<2.2*A and abs(c[1]-cy)<1.3*q]
        return any(.3*A<abs((s[0]+s[2])/2-x)<1.6*A and s[1]-.9*q<y<s[3]+.9*q for s in se for x,y in nah)

    # 1. verworfene Striche: an genau einem Ende muss ein Kopf sitzen
    for x0,y0,x1,y1,*_ in lose:
        x=(x0+x1)/2
        if not R.HALS[0]-NAH<=(y1-y0)/q<=R.HALS[1]:continue
        funde=[]
        for ri,ye,kx in((1,y1,x-SITZ*A),(-1,y0,x+SITZ*A)):
            c=next((c for c in list(voll)+list(halbe) if abs(c[0]-kx)<.3*q and abs(c[1]-ye)<NAH*q),None)
            if c is None and im_system(kx,ye) and not any(abs(o[0]-kx)<1.2*A and abs(o[1]-ye)<.7*q for o in bekannt):c=hohlkopf(kx,ye)
            if c is not None:funde.append((ri,float(c[0]),float(c[1])))
        if len(funde)!=1:continue                                    # beide Enden belegt: kein Hals, sondern Strich zwischen Zeichen
        ri,cx,cy=funde[0]
        if s:=hals(cx,cy,ri,x):neu.append((*s,cx,cy))
    # 2. erkannte Koepfe ohne jeden Hals: genau eine Richtung traegt eine Spur (ganze Noten haben nie einen)
    for cx,cy in [tuple(map(float,c[:2])) for c in list(voll)+list(halbe)]:
        if hat_hals(cx,cy) or any(abs(cx-g_[0])<A and abs(cy-g_[1])<.7*q for g_ in ganze):continue
        if any(abs(cx-n[3])<2.2*A and abs(cy-n[4])<1.3*q for n in neu) or not im_system(cx,cy):continue
        M=[s for ri in(1,-1) if (s:=hals(cx,cy,ri))]
        if len(M)==1:neu.append((*M[0],cx,cy))
    return [n[:3] for n in neu]
