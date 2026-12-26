"""kuenstliche Bilder; Aufruf mit PYTHONPATH auf den Aufbereitungs-Ordner und diesen Ordner"""
import numpy as np,cv2
import blasshals,hohl as Z
q=25.;F=(.62*q,.45*q,-.37);A=F[0];LIN=[(20,780,[200.+i*q for i in range(5)],1.)]
CX,CY=400,int(200+1.5*q)

def seite():
    V=np.zeros((500,800),np.float32)
    for y in LIN[0][2]:V[int(y)-1:int(y)+2,20:780]=.8
    return V
def halbe(V,cx=CX,cy=CY):
    a,c,t=F;P=(a,c,t,.80*a,.42*c,t-.08);g=int(max(a,c)*1.4)+1;f=V[cy-g:cy+g+1,cx-g:cx+g+1];np.maximum(f,Z.soll(P,g).astype(np.float32),out=f)
def reste(V,x,y0,y1,an=14,aus=2):                                    # gestrichelt wie die Reste: Luecken unter .1 q
    for y in range(int(y0),int(y1),an+aus):V[y:min(y+an,int(y1)),x-1:x+2]=.8
def lauf(V,lose=(),halb=(),ganz=(),sperr=(),se=()):
    return blasshals.finde(V,q,F,LIN,list(se),list(lose),[],list(halb),list(ganz),list(sperr))
XL=int(round(CX-.93*A));XR=int(round(CX+.93*A))

def test_verworfener_strich_am_kopf_wird_hals():
    V=seite();halbe(V);reste(V,XL,CY,CY+3*q)
    r=lauf(V,lose=[(XL,CY,XL,CY+3*q,4)]);assert len(r)==1,r
    x,o,u=r[0];assert abs(x-XL)<=2 and abs(o-CY)<4 and u>=CY+2.7*q
def test_erkannter_kopf_mit_resten_bekommt_hals_nach_oben():
    V=seite();halbe(V);reste(V,XR,CY-3.2*q,CY)
    r=lauf(V,halb=[(CX,CY)]);assert len(r)==1 and r[0][1]<CY-2.8*q,r
def test_ganze_note_bleibt_ohne_hals():
    V=seite();cv2.ellipse(V,(CX,CY),(int(.8*q),int(.5*q)),0,0,360,.9,5)
    assert lauf(V,halb=[],ganz=[(CX,CY)])==[]
    assert lauf(V,halb=[(CX,CY)],ganz=[(CX,CY)])==[]
def test_strich_ohne_kopf_bleibt():
    V=seite();reste(V,XL,CY,CY+3*q);assert lauf(V,lose=[(XL,CY,XL,CY+3*q,4)])==[]
def test_vorzeichen_neben_kopf_bleibt():
    V=seite();halbe(V);x=int(CX-2*A)
    reste(V,x,CY-1.4*q,CY+1.4*q,30,0);reste(V,x+8,CY-1.1*q,CY+1.7*q,30,0)
    assert lauf(V,lose=[(x,CY-1.4*q,x,CY+1.4*q,4)],halb=[(CX,CY)],sperr=[(x-8,CY-1.5*q,x+14,CY+1.8*q)])==[]
def test_taktstrich_neben_kopf_bleibt():
    V=seite();cy=int(200+q);halbe(V,CX,cy);reste(V,XL,200,200+4*q)
    assert lauf(V,halb=[(CX,cy)])==[]
    assert lauf(V,lose=[(XL,200,XL,200+4*q,4)],halb=[(CX,cy)])==[]
def test_kein_zweiter_strich():
    V=seite();halbe(V);reste(V,XL,CY,CY+3*q,75,0)
    assert lauf(V,halb=[(CX,CY)],se=[(XL,CY,XL,CY+3*q,4)])==[]

if __name__=='__main__':
    n=0
    for k,f in list(globals().items()):
        if k.startswith('test_'):
            try:f();print('ok',k)
            except AssertionError as e:n+=1;print('FEHLER',k,e)
    raise SystemExit(n)
