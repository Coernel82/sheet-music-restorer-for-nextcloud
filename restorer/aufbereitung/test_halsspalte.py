"""auf_tinte zieht den Hals nicht auf die Flanke eines Faehnchens oder Kopfes. Aufruf: python test_halsspalte.py"""
import numpy as np
import geometrie as G
q=25.4
def lauf(V,x):
    G.STRICHE[:]=[];G.BALKEN.clear();s=G.auf_tinte([(x,100.,x,220.,3)],q,V,[],.66*q,np.zeros_like(V));return (s[0][0]+s[0][2])/2
def blatt():return np.zeros((320,320),np.float32)
def test_versetzter_hals_wird_geholt():
    V=blatt();V[100:221,99:102]=.8
    assert abs(lauf(V,106.)-100)<=1
def test_faehnchenflanke_zieht_nicht():
    V=blatt();V[100:221,99:102]=.3                                  # blasser Hals
    for y in range(150,221):V[y,106:114]=.9                         # dunkles Faehnchen daneben, nur auf 60 % der Laenge
    assert lauf(V,100.)==100.
def test_kopfmasse_am_fensterrand_zieht_nicht():
    V=blatt();V[100:221,99:102]=.3;V[100:221,108:125]=.9            # Anstieg bis ueber den Fensterrand: kein Grat
    assert lauf(V,100.4)==100.4
if __name__=='__main__':
    for n,f in list(globals().items()):
        if n.startswith('test_'):f();print('ok',n)
