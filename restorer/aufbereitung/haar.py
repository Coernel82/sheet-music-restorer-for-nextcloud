"""Blasse Haarstriche (Faehnchen, Pausen, Bogenenden): vom gedruckten Rest aus der Spur im Graubild folgen."""
import cv2,numpy as np
def spur(O,q):
    """geglaettete Tinte, Kontrast schmaler Striche und der Kontrast, den leeres Papier fast nie erreicht"""
    O=np.clip(O,0,1).astype(np.float32);S=cv2.GaussianBlur(O,(0,0),max(.8,.04*q));k=int(.5*q)|1
    grund=cv2.morphologyEx(S,cv2.MORPH_OPEN,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(k,k)));g=S-grund          # nur schmale Striche
    leer=g[~cv2.dilate((S>.3).astype(np.uint8),np.ones((k,k),np.uint8)).astype(bool)];return S,g,max(.10,3*float(np.quantile(leer,.98)) if leer.size else .1)
def blass(roh,O,q):
    """Tinte samt blasser schmaler Striche"""
    _,g,t=spur(O,q);return roh if t>.3 else np.maximum(roh,np.where(g>t,.5,0).astype(roh.dtype))
def ergaenzen(x,O,q,linien,gezeichnet,d):
    """x: uebrige Zeichen 0..1, O: Tinte im Scan 0..1, gezeichnet: Maske der nachgezeichneten Formen, d: Dicke der Notenlinien -> x, Zahl der Stuecke"""
    S,g,t=spur(O,q)
    band=np.zeros(x.shape,bool)
    for a,z,ys,_ in linien:
        for v in ys:band[max(0,int(round(v-d/2-.05*q))):int(round(v+d/2+.05*q))+1,max(0,int(a)):int(z)+1]=True
    if t>.3:return x,0
    fest=(x>.45)&~band;ja=(g>t)&~band&~gezeichnet
    # ueber eine Notenlinie hinweg gehoert zusammen, was sich senkrecht gegenueberliegt
    br=band&(cv2.dilate(ja.astype(np.uint8),np.ones((int(d+.25*q)|1,3),np.uint8))>0)&(O>.2)
    m=(ja|br|fest).astype(np.uint8);n,l,st,_=cv2.connectedComponentsWithStats(m,connectivity=8);kern=np.bincount(l[fest],minlength=n)
    neu=ja&~(cv2.dilate(fest.astype(np.uint8),np.ones((3,3),np.uint8))>0);zu=np.bincount(l[neu],minlength=n)
    ok=(kern>.05*q*q)&(zu>.03*q*q)&(st[:,2]<4*q)&(st[:,3]<4*q);ok[0]=False
    a=(ja&ok[l]).astype(np.uint8);na,la,sa,_=cv2.connectedComponentsWithStats(a);gross=sa[:,4]>.02*q*q;gross[0]=False;a=a&gross[la]
    r=np.clip(S/np.maximum(cv2.dilate(S,np.ones((int(.3*q)|1,)*2,np.uint8)),.12)*1.3-.15,0,1)*(cv2.dilate(a.astype(np.uint8),np.ones((3,3),np.uint8))>0)
    r[gezeichnet|(r<.35)]=0;return np.maximum(x,r).astype(np.float32),int(ok.sum())
def maske(form,formen,kaesten,q):
    """nachgezeichnete Formen samt Saum und nachgezeichneter Text: dort nichts ergaenzen"""
    S=np.zeros(form,np.uint8)
    for f in formen:cv2.fillPoly(S,[np.round(k*16).astype(np.int32) for k in f],1,cv2.LINE_8,4)
    S=cv2.dilate(S,np.ones((2*int(.08*q)+1,)*2,np.uint8))
    for x,y,w,h in kaesten:p=int(.2*h);S[max(0,int(y)-p):int(y+h)+p,max(0,int(x)-p):int(x+w)+p]=1
    return S>0
if __name__=='__main__':
    import sys,pickle,putzen
    A=[]
    for a in sys.argv[2:]:
        k,cx,cy=a.split(',');cx,cy=int(cx),int(cy);z=np.load(f'roh/{k}.npz',allow_pickle=True);O=putzen.hintergrund(z['orig']);li=[tuple(v) for v in z['l']];q=float(np.median([v[3] for v in li]))
        x=1-cv2.imread(f'roh/{k}_rest.png',0)/255.;n=1-cv2.imread(f'roh/{k}_nach.png',0)/255.;n=cv2.resize(n,(x.shape[1],x.shape[0])) if n.shape!=x.shape else n
        gz=(n>.5)&(x<.2);y,zahl=ergaenzen(x.astype(np.float32),O,q,li,gz,float(z['d']));print(k,zahl,'neue Tinte',int(((y>.5)&(n<.3)).sum()))
        f=(slice(max(0,cy-65),cy+65),slice(max(0,cx-100),cx+100));A.append(np.hstack([cv2.copyMakeBorder(cv2.resize(((1-np.clip(v[f],0,1))*255).astype(np.uint8),(520,339)),3,3,3,3,cv2.BORDER_CONSTANT,value=0) for v in(O,n,np.maximum(n,y))]))
    if len(A)%2:A.append(A[0]*0)
    cv2.imwrite(sys.argv[1],np.vstack([np.hstack(A[i:i+2]) for i in range(0,len(A),2)]))
