"""Fuenf Zeilen Fliesstext in gleichem Abstand sehen fuer die Suche aus wie ein Notensystem; dann liefen Notenlinien quer durch die Schrift.
Entlang einer gedruckten Linie laeuft die Tinte weit durch und knapp daneben ist Papier. Entlang einer Textzeile wechselt sie von Buchstabe zu Buchstabe, und daneben sieht es genauso aus."""
import numpy as np
LAUF=.5                                                              # mittlere Laenge der Tintenstuecke in Linienabstaenden (gemessen: Text bis .47, zerrissene Linien ab .59)
NEBEN=.4                                                             # Tinte knapp neben der Linie im Verhaeltnis zu der auf ihr
def masse(G,x0,x1,ys,q):
    """-> (Laenge der Tintenstuecke / q, Tinte daneben / Tinte auf der Linie)"""
    H=len(G);a,b=max(0,int(x0)),int(x1)
    def z(y):
        o,u=int(round(y-.08*q)),int(round(y+.08*q))+1
        return G[max(0,o):u,a:b].max(0)>.3 if u>0 and o<H else np.zeros(max(0,b-a),bool)
    L=[];auf=[];neb=[]
    for y in ys:
        m=z(y);d=np.diff(np.r_[0,m.astype(np.int8),0]);w=(np.flatnonzero(d<0)-np.flatnonzero(d>0)).astype(float)
        L.append((w**2).sum()/max(1.,w.sum())/q);auf.append(m.mean() if len(m) else 0);neb+=[z(y-.27*q).mean() if len(m) else 0,z(y+.27*q).mean() if len(m) else 0]
    return float(np.median(L)),float(np.mean(neb)/max(.01,np.mean(auf)))
def ist(G,x0,x1,ys,q):
    l,n=masse(G,x0,x1,ys,q);return 0<l<LAUF and n>NEBEN
