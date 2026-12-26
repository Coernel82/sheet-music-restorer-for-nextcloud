"""Kuenstliche Faelle fuer flachbogen.schliessen, je fuer mehrere Linienabstaende. Aufruf: test_flachbogen.py [bild]"""
import sys,os,cv2,numpy as np
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)));import flachbogen as FB
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)),'r16'));sys.dont_write_bytecode=True
def seite(q):
    O=np.zeros((int(14*q),int(40*q)),np.float32);ys=[5*q+i*q for i in range(5)];d=.11*q
    for v in ys:O[int(round(v-d/2)):int(round(v+d/2))+1]=1
    return O,[(0.,40*q,ys,q)],max(1.,d)
def bogen(O,q,x0,x1,y,h,ri=1,form=.5):
    """Enden auf y, Scheitel um h darueber (ri=1) oder darunter; form<1: flache Mitte"""
    x=np.arange(x0*q,x1*q+1);u=(x-x0*q)/((x1-x0)*q);k=4*u*(1-u);Y=y-ri*h*q*(k if form==1 else (1-form)*k+form*(1-(2*u-1)**4));D=q*(.07+.1*np.abs(np.sin(np.pi*u))**.6)
    z=np.zeros((O.shape[0]*4,O.shape[1]*4),np.uint8);cv2.fillPoly(z,[np.round(np.concatenate([np.stack([x,Y-D/2],1),np.stack([x,Y+D/2],1)[::-1]])*4).astype(np.int32)],255)
    np.maximum(O,cv2.resize(z,(O.shape[1],O.shape[0]),interpolation=cv2.INTER_AREA)/255.,out=O);return x,Y,D
def stuecke(B,linien,q,nr0=0,ab=.24):
    """was die bisherige Verfolgung findet: die Strecken abseits der Linien"""
    x,Y,D=B;frei=np.ones(len(x),bool)
    for v in linien[0][2]:frei&=np.abs(Y-v)>ab*q
    i=np.flatnonzero(frei);g=np.split(i,np.flatnonzero(np.diff(i)>1)+1) if len(i) else []
    return [(x[j],Y[j],D[j],nr0+n) for n,j in enumerate(g) if len(j)>q]
def faelle(q):
    ys=seite(q)[1][0][2]
    # Halteboegen: Scheitel knapp ueber, Enden unter der Linie
    for name,x0,x1,y,h,ri,form in[('scheitel auf linie',5,25,ys[1]+.55*q,.62,1,.5),('unten, enden auf linie',5,27,ys[4]+.05*q,.55,-1,.5),('sehr lang',3,37,ys[0]+.6*q,.75,1,.6),('schneidet flach',6,20,ys[2]+.45*q,.9,1,.2),('nur mitte gefunden',5,25,ys[2]+.1*q,.6,1,.6)]:
        O,li,d=seite(q);B=bogen(O,q,x0,x1,y,h,ri,form);S=stuecke(B,li,q)
        if name=='nur mitte gefunden' and S:S=[max(S,key=lambda s:len(s[0]))]
        yield name,O,li,d,S,[],[(x0,x1,B)]
    # Stoerfaelle: hier darf nichts verbunden werden
    for name,mit_kopf in(('zwei halteboegen an einer note',True),('zwei boegen ohne kopf',False)):
        O,li,d=seite(q);y=ys[1]+.5*q;A=bogen(O,q,5,15,y,.7);B=bogen(O,q,15.3 if mit_kopf else 15,26,y,.7)
        koepfe=[(15.1*q,y+.35*q)] if mit_kopf else []
        yield name,O,li,d,stuecke(A,li,q)+stuecke(B,li,q,10),koepfe,'getrennt'
    O,li,d=seite(q);S=[]
    for n,(y1,y2) in enumerate(((ys[2]-.1*q,ys[2]-.9*q),(ys[2]+.1*q,ys[2]+.9*q))):
        cv2.line(O,(int(5*q),int(y1)),(int(25*q),int(y2)),1.,max(1,int(.11*q)),cv2.LINE_AA)
        x=np.arange(5*q,25*q);Y=y1+(y2-y1)*(x-5*q)/(20*q);S+=stuecke((x,Y,x*0+.11*q),li,q,10*n)
    yield 'crescendogabel',O,li,d,S,[],'nichts'
    O,li,d=seite(q);A=bogen(O,q,4,12,ys[0]-1.0*q,.7);B=bogen(O,q,18,26,ys[0]-1.0*q,.7)
    yield 'zwei boegen mit luft',O,li,d,[(*A,1),(*B,2)],[],'nichts'
    O,li,d=seite(q);A=bogen(O,q,4,14,ys[1]+.1*q,.8);B=bogen(O,q,17,30,ys[1]+.1*q,.8)
    yield 'zwei boegen auf gleicher linie',O,li,d,stuecke(A,li,q)+stuecke(B,li,q,10),[],'getrennt'
    O,li,d=seite(q)
    yield 'leere linien',O,li,d,[(np.arange(5*q,15*q),np.full(int(10*q),ys[2]-.05*q),np.full(int(10*q),.12*q),1)],[],'nichts'
def pruefe(name,q,soll,S,R):
    if soll=='nichts':return not R,'nichts' if not R else f'{len(R)} Kurven'
    if soll=='getrennt':
        nr=lambda n:n//10
        gut=all(len({nr(n) for n in e})<2 and (x[-1]-x[0])<15*q for x,y,D,e in R);return gut,f'{len(R)} Kurven, getrennt' if gut else 'VERSCHMOLZEN'
    (x0,x1,B),=soll
    if not S:return True,'keine Stuecke (nicht geprueft)'
    if len(R)!=1:return False,f'{len(R)} Kurven'
    x,y,D,e=R[0];f=np.abs(y-np.interp(x,B[0],B[1]))/q;deck=(x[-1]-x[0])/((x1-x0)*q)
    return f.max()<.2 and x[0]>x0*q-.3*q and x[-1]<x1*q+.3*q and deck>.8,f'deckt {deck:.0%}, Abw. max {f.max():.2f} q, Stuecke {len(S)}'
if __name__=='__main__':
    T=[];falsch=fehlt=0;n=0
    for q in(14,21,30,44):
        for name,O,li,d,S,koepfe,soll in faelle(q):
            R=FB.schliessen(O,q,li,d,S,koepfe);ok,t=pruefe(name,q,soll,S,R);n+=1
            if not ok:
                if isinstance(soll,str):falsch+=1
                else:fehlt+=1
            print(f'q={q:2d} {"ok    " if ok else "FEHLER"} {name}: {t}')
            if q==21:
                g=(255-O*255).astype(np.uint8);a=cv2.cvtColor(g,cv2.COLOR_GRAY2BGR);b=a.copy();c=a.copy()
                for x,y,D,_ in S:cv2.polylines(b,[np.stack([x,y],1).astype(np.int32)],False,(0,0,255),2)
                for x,y,D,_ in R:cv2.polylines(c,[np.stack([x,y],1).astype(np.int32)],False,(0,160,0),2)
                z=np.hstack([a,b,c]);cv2.putText(z,name,(5,20),0,.6,(0,0,0),1);T.append(z)
    print(f'{n} Faelle, {falsch} falsch verbunden, {fehlt} nicht geschlossen')
    if 'bild' in sys.argv:cv2.imwrite(os.path.join(os.path.dirname(os.path.abspath(__file__)),'kunst.png'),np.vstack(T))
    sys.exit(bool(falsch))
