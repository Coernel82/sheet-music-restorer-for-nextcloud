"""Doppelkreuz: Zeichen einer Notenschrift einpassen; nur unmittelbar vor einem Notenkopf und auf dessen Hoehe"""
import cv2,numpy as np,schluessel as S
C=0xE263
def finde(b,q,linien,koepfe,andere=()):
    """b: Tinte ohne Notenlinien"""
    if not len(koepfe):return []
    f=min(1.,14/q);B=cv2.GaussianBlur(cv2.resize(np.minimum(b,1).astype(np.float32),(round(b.shape[1]*f),round(b.shape[0]*f)),interpolation=cv2.INTER_AREA),(0,0),.9);g=q*f;M=[]
    for s in('Bravura','FinaleMaestro','Leland','MScore'):
        G,x,y=S.glyph(s,C)
        for k in(.9,1.,1.1):
            v=k*g/80;w,h=int(G.shape[1]*v)+5,int(G.shape[0]*v)+5;T=cv2.GaussianBlur(cv2.warpAffine(G,np.float32([[v,0,2.],[0,v,2.]]),(w,h),flags=cv2.INTER_AREA),(0,0),.9);M.append((s,k,T,x*v+2,y*v+2))
    aus=[]
    for hx,hy in koepfe:
        X0,X1,Y0,Y1=int((hx-3.4*q)*f),int((hx-.45*q)*f),int((hy-.95*q)*f),int((hy+.95*q)*f);F=B[max(0,Y0):Y1,max(0,X0):X1]
        if X0<0 or Y0<0:continue
        be=(0,)
        for s,k,T,ax,ay in M:
            if F.shape[0]<T.shape[0] or F.shape[1]<T.shape[1]:continue
            R=cv2.matchTemplate(F,T,cv2.TM_CCOEFF_NORMED);_,v,_,(x,y)=cv2.minMaxLoc(R)
            if v>be[0]:be=(v,s,k,(X0+x+ax)/f,(Y0+y+ay)/f,T.shape)
        if be[0]<.7:continue
        v,s,k,x,y,_=be;T=[t[2] for t in M if t[0]==s and t[1]==k][0]
        ox,oy=[int(round(w)) for w in((x*f-X0-[t[3] for t in M if t[0]==s and t[1]==k][0]),(y*f-Y0-[t[4] for t in M if t[0]==s and t[1]==k][0]))];sp=F[max(0,oy):oy+T.shape[0],max(0,ox):ox+T.shape[1]]
        if sp.shape!=T.shape or float((sp*T).sum()/(T*T).sum())<.45:continue      # Aehnlichkeit allein genuegt nicht: es muss auch wirklich Tinte da sein
        m=x+.5*S.glyph(s,C)[0].shape[1]/80*k*q
        if abs(y-hy)>.35*q or any(abs(m-(z['x']))<.8*q and abs(y-z['y'])<1.3*q for z in andere):continue
        br=.5*S.glyph(s,C)[0].shape[1]/80*k*q;xa,xb=max(0,int(m-br-.12*q)),int(m+br+.12*q)+1      # ein Doppelkreuz steht frei: laeuft die Tinte darueber oder darunter als Strich weiter, ist es ein Teil eines Aufloesungszeichens oder Kreuzes
        if any(z_.size and float(np.minimum(z_,1).mean(0).max())>.6 for z_ in(b[max(0,int(y-1.05*q)):max(0,int(y-.68*q)),xa:xb],b[int(y+.68*q):int(y+1.05*q),xa:xb])):continue
        aus.append(dict(x=x,y=y,mx=m,schrift=s,g=k,guete=float(v),sicher=bool(v>.76)))
    aus.sort(key=lambda z:-z['guete']);Z=[]
    for z in aus:
        if not any(abs(z['x']-a['x'])<.6*q and abs(z['y']-a['y'])<.6*q for a in Z):Z.append(z)
    if Z:                                                            # eine Schrift und Groesse je Seite
        s,k=max({(z['schrift'],z['g']) for z in Z},key=lambda t:sum(z['guete'] for z in Z if (z['schrift'],z['g'])==t))
        for z in Z:z['schrift'],z['g']=s,k
    return Z
def formen(z,q):return [p*z['g']*q+np.float32([z['x'],z['y']]) for p in S.umrisse(z['schrift'],C)]
def maske(z,q,form,rand=.13):
    m=np.zeros(form,np.uint8);cv2.fillPoly(m,[np.round(p).astype(np.int32) for p in formen(z,q)],1);r=2*int(round(rand*q))+1;y,x=int(z['y']),int(z['mx']);s=(slice(max(0,y-int(1.2*q)),y+int(1.2*q)),slice(max(0,x-int(1.2*q)),x+int(1.2*q)));m[s]=cv2.dilate(m[s],np.ones((r,r),np.uint8));return m>0
