"""Zwei Stimmen in einer Kopfspalte: Oberstimme mit Hals rechts nach oben, Unterstimme mit Hals links nach unten.
Jeder Kopf gehoert zu genau einem der beiden Haelse. Wo die Stimmen sich trennen, zeigt der Druck: Zwischen zwei Koepfen,
an denen ein Hals entlanglaeuft, ist die Seite schwarz; ohne Hals bleibt dort eine weisse Kerbe."""
import numpy as np
def _kerbe(v,x,a,e,q):
    """Hoehe des Weissen auf der Halsspur zwischen zwei Koepfen, in Notenlinienabstaenden"""
    x=int(round(x));r=max(1,int(.08*q));s=v[max(0,int(a)):int(e)+1,max(0,x-r):x+r+1];return float((s.max(1)<.45).sum())/q if s.size else 0.
def trennen(se,q,koepfe,F,vorlage,sperre=()):
    """se: Haelse (x0,y0,x1,y1,t); koepfe: gefuellte und hohle Koepfe (cx,cy). Gibt die Haelse mit berichtigten Enden zurueck und die Zahl der getrennten Spalten"""
    if not F:return se,0
    A,C,T=F[:3];xe=float(np.hypot(A*np.cos(T),C*np.sin(T)));ye=float((A*A-C*C)*np.sin(T)*np.cos(T)/xe);se=list(se);n=0
    mx=lambda s:(s[0]+s[2])/2
    for i,r in enumerate(se):
        if r[0] in sperre:continue
        for j,l in enumerate(se):
            if i==j or l[0] in sperre or not 1.2*A<mx(r)-mx(l)<2.5*A:continue
            m=(mx(r)+mx(l))/2;K=sorted({(float(c[0]),float(c[1])) for c in koepfe if abs(c[0]-m)<.45*A and r[1]<c[1]<l[3]},key=lambda c:c[1])
            K=[c for k_,c in enumerate(K) if not k_ or c[1]-K[k_-1][1]>.6*q]
            if len(K)<2 or K[0][1]-r[1]<1.4*q or l[3]-K[-1][1]<1.4*q:continue          # beide Haelse muessen ueber ihren Akkord hinausragen
            if r[3]<K[0][1]-.9*q or l[1]>K[-1][1]+.9*q or max(b[1]-a[1] for a,b in zip(K,K[1:]))>4.5*q:continue          # weiter auseinander: schon die naechste Notenzeile
            re=[_kerbe(vorlage,mx(r),a[1]+ye,b[1]+ye,q) for a,b in zip(K,K[1:])];li=[_kerbe(vorlage,mx(l),a[1]-ye,b[1]-ye,q) for a,b in zip(K,K[1:])]
            kosten=[sum(re[:t])+sum(li[t+1:]) for t in range(len(re))];o=np.argsort(kosten,kind='stable')
            if len(kosten)>1 and kosten[o[1]]-kosten[o[0]]<.12:continue                 # der Druck entscheidet nicht: nichts aendern
            t=int(o[0])
            if max([0,*re[:t],*li[t+1:]])>.3:continue                                   # ein Hals laeuft nie ueber weisses Papier
            if re[t]<.12 and li[t]<.12:continue                                        # beide Seiten durchgehend schwarz: ein gemeinsamer Akkord mit zwei Haelsen
            r=(r[0],r[1],r[2],K[t][1]+ye,*r[4:]);l=(l[0],K[t+1][1]-ye,l[2],l[3],*l[4:]);se[i]=r;se[j]=l;n+=1
    return se,n
