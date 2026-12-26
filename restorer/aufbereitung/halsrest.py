"""Halbe aus blassen Scans, deren Hals nur noch als Kette von Druckresten dasteht. Kopf und Hals belegen sich gegenseitig: die Kopfsuche verlangt
sonst den Hals und die Halssuche den Kopf, dann bleibt beides als Druckrest stehen. Im Zweifel nichts."""
import numpy as np,cv2
import hohl as Z
LUECKE=.45           # groesste Unterbrechung in q; ab .6 q gilt weisses Papier (weissstrich), darunter bleiben
DECKUNG=.8          # Anteil der Zeilen ausserhalb der Notenlinien mit Druckrest; Scanpunkte untereinander liegen weit darunter
HALS=(2.5,4.3)       # Halslaenge ab Kopfmitte in q: gestochen sind es 3.5, kuerzer ist kein Beleg
GUETE=.52;RING=.35;LOCH=.3      # Kopf: Aehnlichkeit mit der hohlen Form, gedruckter Rand, helles Inneres (Anteil des Rands)
def kette(V,cx,cy,ri,A,q,band,t):
    """Hals rechts nach oben (ri=1) oder links nach unten (ri=-1) -> (Deckung, Laenge in q, x) oder None.
    Je Zeile zaehlt, was dunkler ist als links UND rechts daneben; Zeilen der Notenlinien sagen nichts."""
    H,W=V.shape;s=max(2,int(round(.25*q)));best=None
    for x in range(int(round(cx+ri*.93*A-.22*q)),int(round(cx+ri*.93*A+.22*q))+1):
        if x-s-1<0 or x+s+2>W:continue
        y=np.arange(int(cy-ri*.35*q),int(cy-ri*5.2*q),-ri);y=y[(y>=0)&(y<H)]
        if len(y)<HALS[0]*q:continue
        m=V[y,x-1:x+2].max(1);n=np.maximum(V[y,x-s-1:x-s+2].max(1),V[y,x+s-1:x+s+2].max(1));ja=m-n>t;frei=~band[y,x]
        leer=0;ende=-1
        for i in range(len(y)):
            if not frei[i]:continue
            if ja[i]:leer=0;ende=i
            else:
                leer+=1
                if leer>LUECKE*q:break
        if ende<0:continue
        l=abs(y[ende]-cy)/q;f=frei[:ende+1];d=float(ja[:ende+1][f].mean()) if f.sum()>q else 0.
        if HALS[0]<=l<=HALS[1] and d>=DECKUNG and (best is None or d>best[0]):best=(d,float(l),x)
    if best is None:return None
    x=best[2];y=np.arange(int(cy+ri*.7*q),int(cy+ri*2.2*q),ri);y=y[(y>=0)&(y<H)];y=y[~band[y,x]]          # Gegenseite: Taktstriche und Kreuze laufen weiter
    if len(y) and (V[y,x-1:x+2].max(1)-np.maximum(V[y,x-s-1:x-s+2].max(1),V[y,x+s-1:x+s+2].max(1))>t).mean()>.4:return None
    return best
def kopfguete(S,form,band,cx,cy,weit):
    """beste Aehnlichkeit mit der Form nahe (cx,cy), ohne die Notenlinien -> (Guete, x, y, Rand, Loch)"""
    T,d,i,g=form;H,W=S.shape;best=None;innen=i<.75;ring=(d<.95)&(i>1.1);nah=d<1.35
    for y in range(cy-weit,cy+weit+1):
        for x in range(cx-weit,cx+weit+1):
            if x<g or y<g or x+g>=W or y+g>=H:continue
            a=S[y-g:y+g+1,x-g:x+g+1];m=~band[y-g:y+g+1,x-g:x+g+1]&nah
            if m.sum()<40 or (ring&m).sum()<10 or (innen&m).sum()<4:continue
            u=a[m];u=u-u.mean();v=T[m];v=v-v.mean();r=float((u*v).sum()/max(float(np.sqrt((u*u).sum()*(v*v).sum())),1e-6))
            if best is None or r>best[0]:best=(r,x,y,float(a[ring&m].mean()),float(a[innen&m].mean()))
    return best
def taktstrich(V,cy,ri,x,l,q,band,linien,t):
    """Das ferne Ende liegt auf einer aeusseren Linie und der Strich laeuft am Kopf vorbei bis zur anderen: ein Taktstrich, kein Hals"""
    e=cy-ri*l*q;H,W=V.shape;s=max(2,int(round(.25*q)))
    for a,z,v,_ in linien:
        if not a-q<x<z+q:continue
        nah,fern=(v[0],v[-1]) if ri>0 else (v[-1],v[0])
        if abs(e-nah)>.4*q:continue
        if abs(fern-cy)<.6*q:return True
        if ri*(fern-cy)<0:continue
        y=np.arange(int(cy+ri*.55*q),int(fern)+ri,ri);y=y[(y>=0)&(y<H)];y=y[~band[y,x]]
        if len(y)>2 and (V[y,x-1:x+2].max(1)-np.maximum(V[y,x-s-1:x-s+2].max(1),V[y,x+s-1:x+s+2].max(1))>t).mean()>.7:return True
    return False
def finde(vorlage,q,F,linien,se,halbe,andere,sperr,t=.06):
    """halbe: schon sichere Koepfe Halber; andere: alle uebrigen Koepfe; sperr: Maske erkannter anderer Zeichen
    -> (neue Koepfe [(x,y)], Striche [(x,oben,unten)], Form)"""
    A,C,T=F;P=(A,C,T,.80*A,.42*C,T-.08);V=np.clip(vorlage,0,1).astype(np.float32);H,W=V.shape;band=Z.linienband(linien,H,W,q);t=max(t,.06)
    def hat_hals(cx,cy):
        for x0,y0,x1,y1,*_ in se:
            x=(x0+x1)/2
            if .45*A<abs(x-cx)<1.45*A and y0-.6*q<cy<y1+.6*q and y1-y0>2.*q:return True
        return False
    def strich(cx,cy):
        """genau eine der beiden Halsrichtungen belegt -> (x, oben, unten)"""
        K=[(ri,k) for ri in(1,-1) if (k:=kette(V,cx,cy,ri,A,q,band,t))]
        if len(K)!=1:return None
        ri,(d,l,x)=K[0];e=cy-ri*l*q;o,u=min(cy,e),max(cy,e)
        if taktstrich(V,cy,ri,x,l,q,band,linien,t):return None
        if any(abs((s[0]+s[2])/2-x)<.3*q and min(s[3],u)-max(s[1],o)>.8*(u-o) for s in se):return None
        return (float(x),float(o),float(u))
    neu=[];striche=[]
    for c in halbe:                                                  # sicherer Kopf, Hals nur in Resten
        if not hat_hals(*c[:2]) and (s:=strich(*c[:2])):striche.append(s)
    g=int(max(P[0],P[1])*1.4)+1;S=cv2.GaussianBlur(V,(0,0),.05*q);Tm=cv2.GaussianBlur(Z.soll(P,g).astype(np.float32),(0,0),.05*q);form=(Tm,*Z.maske(P,g),g)
    r=cv2.matchTemplate(S,Tm,cv2.TM_CCOEFF_NORMED);r=cv2.copyMakeBorder(r,g,g,g,g,cv2.BORDER_CONSTANT,value=-1)[:H,:W]
    ys,xs=np.nonzero((r>.4)&(r>=cv2.dilate(r,np.ones((int(.5*q)|1,int(.7*q)|1)))))
    bekannt=list(halbe)+list(andere);K=[]
    for x,y in zip(xs,ys):
        # nur im System und eine Hilfslinie weit: darunter und darueber stehen Buchstaben, die wie p, d oder q Kopf und Hals haben
        if not any(a+2.3*q<x<z+q and v[0]-1.2*q<y<v[-1]+1.2*q for a,z,v,_ in linien) or sperr[y,x]:continue
        if any(abs(x-o[0])<1.6*A and abs(y-o[1])<.7*q for o in bekannt):continue
        b=kopfguete(S,form,band,int(x),int(y),3)
        if b and b[0]>=GUETE and b[3]>=RING and b[4]<=LOCH*b[3]:K.append(b)
    for v,x,y,*_ in sorted(K,reverse=True):
        if any(abs(x-o[0])<1.6*A and abs(y-o[1])<.7*q for o in bekannt+neu) or hat_hals(x,y):continue
        if s:=strich(x,y):neu.append((float(x),float(y)));striche.append(s)
    return neu,striche,P
