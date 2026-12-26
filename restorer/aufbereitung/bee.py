"""Be-Vorzeichen als Ganzes: senkrechter Strich und Bauch. Nur vor einem Notenkopf oder in der Vorzeichnung, Form je Seite als Median."""
import cv2,numpy as np
# alles in q, Nullpunkt: Strichmitte auf Hoehe der Bauchmitte. bx/by Bauchgroesse, st Strichhoehe ueber der Mitte, vt Strichdicke, fu Fuss, dk Staerke des Bauchs
START=dict(bx=.8,by=1.0,st=1.75,vt=.12,fu=.6,dk=1.)
GR=dict(bx=(.55,1.15),by=(.75,1.35),st=(1.2,2.3),vt=(.07,.22),fu=(.4,.8),dk=(.6,1.5));SW=dict(bx=.08,by=.08,st=.12,vt=.03,fu=.05,dk=.15)
_T=np.linspace(0,1,14)[:,None];_BEZ=((1-_T)**3,3*(1-_T)**2*_T,3*(1-_T)*_T*_T,_T**3)   # Gewichte einmal statt je Bogen
def _bez(p):
    a,b,c,d=_BEZ;p=[np.array(v,float) for v in p];return a*p[0]+b*p[1]+c*p[2]+d*p[3]
def _bauch(p):
    X,Y,d=p['bx'],p['by']/2,p['dk'];v=p['vt']/2
    a=np.vstack([_bez([(v,-.62*Y),(.3*X,-1.15*Y),(1.02*X,-1.1*Y),(1.0*X,-.35*Y)]),_bez([(X,-.35*Y),(.97*X,.35*Y),(.5*X,.7*Y),(-v,p['fu'])])])
    i=np.vstack([_bez([(v,p['fu']-.2),(.38*X,.35*Y),((1-.36*d)*X,.2*Y),((1-.36*d)*X,-.35*Y)]),_bez([((1-.36*d)*X,-.35*Y),((1-.4*d)*X,-.85*Y),(.3*X,-.75*Y),(v,-.38*Y)])])
    return np.vstack([a,i])
def formen(z,q):
    p=z['p'];o=np.array([z['x'],z['y']]);v=max(p['vt'],.1)/2;return [_bauch(p)*q+o,np.array([[-v,-p['st']],[v,-p['st']],[v,p['fu']],[-v,p['fu']]])*q+o]
def _mal(p,q,dx,dy,form):
    m=np.zeros(form,np.uint8)
    for f in formen(dict(p=p,x=dx,y=dy),q):cv2.fillPoly(m,[np.round(f*16).astype(np.int32)],255,cv2.LINE_AA,4)
    return m.astype(np.float32)/255
def einpassen(O,cx,cy,q,zeilen,p,frei=(),runden=3):
    l,r,o,u=int(.45*q),int(1.35*q),int(2.4*q),int(1.0*q);x0,y0=int(round(cx))-l,int(round(cy))-o
    if x0<0 or y0<0 or x0+l+r>=O.shape[1] or y0+o+u>=O.shape[0]:return None
    F=np.minimum(O[y0:y0+o+u,x0:x0+l+r],1);w0=~zeilen[y0:y0+o+u,x0:x0+l+r];xx=np.arange(l+r)[None,:];p=dict(p);dx,dy=cx-x0,cy-y0
    alt_={}
    def wert(p,dx,dy):                                               # die Suche prueft viele Lagen mehrfach (wie kreuz.einpassen)
        k=(dx,type(dx),dy,type(dy),*p.values(),*map(type,p.values()));e=alt_.get(k)
        if e is None:e=alt_[k]=_wert(p,dx,dy)
        return e
    def _wert(p,dx,dy):
        w=w0&(xx<dx+(p['bx']+.1)*q)&(xx>dx-.35*q);M=_mal(p,q,dx,dy,F.shape)[w];y=F[w];s=M@M
        if s<1:return -1,0
        a=min(1.1,float(M@y/s));e=y-a*M;v=y-y.mean();return (1-float(e@e/max(v@v,1e-6)),a) if a>.3 else (-1,a)
    be,a=wert(p,dx,dy);sch=.16*q
    for r_ in range(runden):
        for _ in range(4):
            alt=be
            for ax in(0,1):
                for d in(-sch,sch):
                    n=wert(p,dx+d*(ax==0),dy+d*(ax==1))
                    if n[0]>be+1e-4:be,a=n;dx+=d*(ax==0);dy+=d*(ax==1)
            for k in frei:
                for d in(-SW[k],SW[k]):
                    z=dict(p);z[k]=float(np.clip(z[k]+d/2**r_,*GR[k]));n=wert(z,dx,dy)
                    if n[0]>be+1e-4:be,a=n;p=z
            if be<alt+1e-3:break
        sch/=2
    return dict(x=x0+dx,y=y0+dy,p=p,guete=be,a=a)
def _strich(O,z,q,zeilen):
    """Anteil des freien Strichs ueber dem Bauch, der sich abhebt, und dasselbe rechts daneben (dort muss es leer sein)"""
    p=z['p'];y0,y1=int(z['y']-(p['st']-.1)*q),int(z['y']-.62*p['by']*q);x=int(round(z['x']));k=int(.3*q)
    if y1-y0<4:return 0.
    m=O[y0:y1,x-1:x+2].max(1);s=np.maximum(O[y0:y1,x-k],O[y0:y1,x+k]);f=~zeilen[y0:y1,x];return float(((m-s)[f]>.06).mean()) if f.sum()>2 else 0.
def bauchtinte(O,z,q,zeilen):
    """Anteil des gezeichneten Bauchs, der wirklich gedruckt ist, ohne Strich und Notenlinien; ein Taktstrich hat keinen"""
    l,r,o,u=int(.45*q),int(1.35*q),int(1.2*q),int(1.0*q);x0,y0=int(round(z['x']))-l,int(round(z['y']))-o
    if x0<0 or y0<0 or x0+l+r>=O.shape[1] or y0+o+u>=O.shape[0]:return 0.
    F=O[y0:y0+o+u,x0:x0+l+r];m=np.zeros(F.shape,np.uint8);cv2.fillPoly(m,[np.round(_bauch(z['p'])*q+[z['x']-x0,z['y']-y0]).astype(np.int32)],1);w=(m>0)&~zeilen[y0:y0+o+u,x0:x0+l+r]&(np.arange(l+r)[None]>z['x']-x0+.25*q)
    return float((F[w]>.2).mean()) if w.sum()>5 else 0.
def finde(O,b,q,linien,koepfe,andere=()):
    zeilen=np.zeros(O.shape,bool)
    for x0,x1,ys,_ in linien:
        for v in ys:zeilen[int(v-.1*q):int(v+.1*q)+2,int(x0):int(x1)]=True
    f_=min(1.,12/q);B=cv2.resize(np.minimum(b,1).astype(np.float32),(round(b.shape[1]*f_),round(b.shape[0]*f_)),interpolation=cv2.INTER_AREA);g=q*f_;K=[]
    for bx,by in((.7,.9),(.8,1.05),(.95,1.2)):
        T=_mal(dict(START,bx=bx,by=by),g,.35*g,2.0*g,(int(2.8*g),int(1.45*g)));R=cv2.matchTemplate(B,T,cv2.TM_CCOEFF_NORMED);m=(R==cv2.dilate(R,np.ones((9,9),np.uint8)))&(R>.5)
        K+=[((x+.35*g)/f_,(y+2.0*g)/f_,float(R[y,x])) for y,x in np.argwhere(m)]
    ko=np.array(koepfe,float).reshape(-1,2);aus=[]
    def ort(x,y):
        d=ko-[x,y]
        if len(ko) and ((d[:,0]>.9*q)&(d[:,0]<3.6*q)&(abs(d[:,1])<.4*q)).any():return 'kopf'
        for a,_,v,_ in linien:
            if v[0]-1.2*q<y<v[-1]+1.2*q and a+2.*q<x<a+11*q:return 'schluessel'
        return ''
    Z=[]
    for x,y,s in sorted(K,key=lambda k:-k[2]):
        if any(abs(x-z['x'])<.5*q and abs(y-z['y'])<.7*q for z in Z) or any(abs(x-w['x'])<.7*q and abs(y-w['y'])<1.2*q for w in andere):continue
        if not any(v[0]-3.3*q<y<v[-1]+3.3*q and a<x<e for a,e,v,_ in linien) or not ort(x,y):continue
        z=einpassen(O,x,y,q,zeilen,START,(),2)
        if z is None or z['guete']<.3:continue
        z=einpassen(O,z['x'],z['y'],q,zeilen,START,tuple(START))
        if z['guete']>.55 and bauchtinte(O,z,q,zeilen)>.3:z['ort']=ort(z['x'],z['y']);z['strich']=_strich(O,z,q,zeilen);Z.append(z)
    klar=[z for z in Z if z['guete']>.75 and z['strich']>.6 and z['ort']]
    if not klar:return []
    P={k:float(np.median([z['p'][k] for z in klar])) for k in START}
    for z in Z:
        n=einpassen(O,z['x'],z['y'],q,zeilen,P,());n['frei']=z['guete'];n['ort']=z['ort'];n['strich']=_strich(O,n,q,zeilen);n['sicher']=bool(bauchtinte(O,n,q,zeilen)>.3 and n['guete']>.57 and n['strich']>.35 and n['ort']);n['bee']=True;aus.append(n)
    # Vorzeichnung: was in einem System steht, wird in den anderen an derselben Stelle gezielt gesucht
    S=[(z,l) for z in aus if z['sicher'] and z['ort']=='schluessel' for l in linien if l[0]<z['x']<l[1] and l[2][0]-1.5*q<z['y']<l[2][-1]+1.5*q][:60]
    for l in linien:
        for z,m in S:
            x,y=l[0]+z['x']-m[0],l[2][0]+z['y']-m[2][0]
            if any(abs(x-u['x'])<.6*q and abs(y-u['y'])<.6*q and u['sicher'] for u in aus) or any(abs(x-w['x'])<.6*q and abs(y-w['y'])<q for w in andere):continue
            n=einpassen(O,x,y,q,zeilen,P,(),3)
            if n is None or n['guete']<.55 or abs(n['x']-x)>.6*q or abs(n['y']-y)>.35*q:continue
            n['strich']=_strich(O,n,q,zeilen)
            if n['strich']<.3 or bauchtinte(O,n,q,zeilen)<.3 or any(abs(n['x']-u['x'])<.6*q and abs(n['y']-u['y'])<.8*q and u['sicher'] for u in aus):continue
            n.update(frei=n['guete'],ort='schluessel',sicher=True,bee=True);aus=[u for u in aus if u['sicher'] or abs(n['x']-u['x'])>.6*q or abs(n['y']-u['y'])>.8*q]+[n]
    return aus
def maske(z,q,form,rand=.14):
    m=np.zeros(form,np.uint8);F=formen(z,q)
    for f in F:cv2.fillPoly(m,[np.round(cv2.convexHull(f.astype(np.float32))).astype(np.int32)],1)
    r=2*int(round(rand*q))+1;y0,y1,x0,x1=[int(max(0,w)) for w in(z['y']-2.8*q,z['y']+1.4*q,z['x']-.8*q,z['x']+1.8*q)];m[y0:y1,x0:x1]=cv2.dilate(m[y0:y1,x0:x1],np.ones((r,r),np.uint8));return m>0
def _eins(k):
    import putzen,geometrie,time
    cv2.setNumThreads(1);t=time.time();z=np.load(f'roh/{k}.npz',allow_pickle=True);o=z['orig'];li=[tuple(x) for x in z['l']];q=float(np.median([x[3] for x in li]));O=putzen.hintergrund(o);kk=geometrie.koepfe(z['b'],q)[0];G=finde(O,z['b'],q,li,kk);A=[]
    txt=(k,len(G),'sicher',sum(g['sicher'] for g in G),round(time.time()-t,1),[round(v,2) for v in G[0]['p'].values()] if G else '')
    for g in [g for g in G if not g['sicher']][:9]+[g for g in G if g['sicher']][:18]:
        X,Y=int(g['x']),int(g['y']);R=int(2.2*q);c=cv2.copyMakeBorder(o,R,R,R,R,cv2.BORDER_REPLICATE)[Y:Y+2*R,X:X+2*R];n=np.full((R*6,R*6),255,np.uint8)
        for f in formen(g,q):cv2.fillPoly(n,[np.round((f-[X-R,Y-R])*3*8).astype(np.int32)],0,cv2.LINE_AA,3)
        j=np.hstack([cv2.resize(c,(90,90)),cv2.resize(n,(90,90),interpolation=cv2.INTER_AREA)]);j=cv2.copyMakeBorder(j,16,2,2,2,0,value=255 if g['sicher'] else 150);cv2.putText(j,f"{k} {g['guete']:.2f} {g['strich']:.1f} {g['ort'][:1]}",(2,12),0,.36,0,1);A.append(j)
    return txt,A
if __name__=='__main__':
    import sys
    from concurrent.futures import ProcessPoolExecutor
    A=[]
    with ProcessPoolExecutor(4) as p:
        for t,a in p.map(_eins,sys.argv[1:]):print(*t,flush=True);A+=a
    while len(A)%9:A.append(np.full_like(A[0],255))
    cv2.imwrite('bee.png',np.vstack([np.hstack(A[i:i+9]) for i in range(0,len(A),9)]))
