"""Taktangabe C (4/4) und durchgestrichenes C (2/2). Sein oberer und unterer Bogen liegt auf Notenlinien und die Kugel gleicht einer Achtelpause:
ohne eigene Suche blieben zwei Bruchstuecke oder eine Pause, die niemand spielen soll."""
import cv2,numpy as np
import schluessel as S,ziffern as Z
T=Z.T;C,CC=10,11                                                     # Codepunkte hinter den Ziffern: 0xE08A, 0xE08B
LINKS=int(3.4*T)                                                     # davor steht der Schluessel, auch er hat eine Kugel und einen Bogen
def _feld(O,l,d):
    a,z,ys,_=l;g=(ys[-1]-ys[0])/4;f=T/g;B=int((z-a)*f)+2*T
    F=cv2.warpAffine(cv2.GaussianBlur(np.minimum(O,1).astype(np.float32),(0,0),max(.4,.35/f)),np.float32([[1/f,0,a-T/f],[0,1/f,ys[0]-(T+3)/f]]),(B,6*T+7),flags=cv2.INTER_LINEAR|cv2.WARP_INVERSE_MAP)
    return Z._bruecke(F,[T+3+i*T for i in range(5)],d),g
def _strich(F,x):
    """senkrechter Strich mitten durch das C, der oben und unten herausragt"""
    m=3*T+3;w=[]
    for y0,y1 in((m-1.42*T,m-1.12*T),(m-.45*T,m-.15*T),(m+.15*T,m+.45*T),(m+1.12*T,m+1.42*T)):
        s=F[int(y0):int(y1)+1,max(0,int(x-.45*T)):int(x+.45*T)+1];w.append(float(s.mean(0).max()) if s.size else 0.)
    return min(w)>.45
def finde(O,q,linien,dicke,schwelle=.72):
    """-> [dict(x0,x1,y0,y1,guete,text,sicher,teile)] wie ziffern.einpassen. Gemessen an 317 Seiten: echte C ab .74, alles andere bis .68"""
    d=round(float(dicke),2);aus=[]
    for l in linien:
        a,z,ys,_=l;F,g=_feld(O,l,d);r=int(.2*T);o=2*T;f_=F[o-r:o+2*T+7+r,LINKS:18*T];best=None     # nur hinter Schluessel und Vorzeichen
        for n_ in(C,CC):
            for s in S.SCHRIFT:
                for gr in Z.GROESSE:
                    for br in Z.BREITE:
                        M,bx=Z._form(s,n_,d,gr,br)
                        if M.shape[1]>=f_.shape[1]:continue
                        v=cv2.matchTemplate(f_,M,cv2.TM_CCOEFF_NORMED)
                        if best is not None and v.max()<=best[0] or v.max()<schwelle:continue
                        v[cv2.matchTemplate(f_,M,cv2.TM_CCORR)<.6*float((M*M).sum())]=-1
                        _,gu,_,(x,y)=cv2.minMaxLoc(v)
                        if best is None or gu>best[0]:best=(gu,s,gr,br,x,y,bx,M.shape[1],n_)
        if best is None or best[0]<schwelle:continue
        gu,s,gr,br,x,y,bx,w,n=best;x+=LINKS;klar=_strich(F,x+w/2)==(n==CC)
        aus.append(dict(x0=a+(x-T)/T*g,x1=a+(x+w-T)/T*g,y0=ys[0]-.25*g,y1=ys[-1]+.25*g,guete=round(gu,2),text='C|' if n==CC else 'C',teile=[(n,s,gr,br,a+(x+bx-T)/T*g,ys[2]+(y-r)/T*g,g)],y=ys[2],sicher=klar))
    for t in aus:t['sicher']&=t['guete']>.74      # sonst bleibt der Druck stehen
    return aus
