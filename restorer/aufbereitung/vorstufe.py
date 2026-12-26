"""vorstufe.py stueck:seite:dpi ... : Seite rendern, entzerren, reinigen und als roh/<stueck>_<seite>.npz merken (danach schnell.py, dann ablegen.py)"""
import sqlite3,sys,pathlib,cv2,numpy as np,pypdfium2 as P
import putzen
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[2]/"restorer"))
def seite(i,n,dpi):
    # n = 4 ganze Seite, 4a/4b linke/rechte Haelfte einer Doppelseite
    import buch,buchschatten,doppelseite;halb=str(n)[-1] if str(n)[-1] in 'ab' else '';n=int(str(n).rstrip('ab'))
    import foto
    d=foto.aufrecht(foto.dokument(i));u=blattmass(*d[n-1].get_size(),halb);r=lambda z:np.squeeze(d[n-1].render(scale=u*z*dpi/72,grayscale=True).to_numpy()).copy()
    if halb:
        s=d[n-1];f=max(1.,min(2.,11.69*72/(u*s.get_height())));g=r(f);t=doppelseite.trennstelle(g);h,_=buch.haelften(g,dpi,t)['ab'.index(halb)] if t else(g,0);h=buchschatten.weg(h,dpi*f);z=f
    else:
        # erst reinigen, dann beschneiden: Scanraender und Lochreihen zaehlen nicht zum Inhalt
        h,z=beschnitt(lambda v:buchschatten.weg(buch.reinigen(r(v),dpi*v)[0],dpi*v),dpi)
    import wolken;putzen.RASTER=raster(d[n-1],u*z*dpi)*400/dpi;e=einbit(d[n-1]);d.close();return wolken.weg(h,dpi,e)[0]
def blattmass(b,h,doppelt=''):
    """Manche PDFs nennen eine falsche Blattgroesse (Briefmarke, oder ein Bildpunkt = ein Punkt): dann auf A4 bringen, eine Doppelseite auf A3. Echte Formate bleiben."""
    l=max(b,h);return (1190.6 if doppelt else 841.9)/l if l<600 or l>1300 else 1.
def seiten(i,anzahl):
    """Seitenliste eines Stuecks: Doppelseiten als 4a, 4b"""
    import doppelseite,foto
    d=foto.aufrecht(foto.dokument(i));L=[]
    for n in range(1,min(anzahl,len(d))+1):
        t=None
        if d[n-1].get_width()>1.2*d[n-1].get_height():t=doppelseite.trennstelle(np.squeeze(d[n-1].render(scale=1.6,grayscale=True).to_numpy()).copy())
        L+=[f'{n}a',f'{n}b'] if t else[str(n)]
    d.close();return L
def einbit(s):
    """reiner Schwarzweissscan?"""
    if hasattr(s,'einbit'):return s.einbit                          # Bildseite (foto.py)
    import pypdfium2.raw as R;L=[o.get_metadata().bits_per_pixel for o in s.get_objects(filter=[R.FPDF_PAGEOBJ_IMAGE],max_depth=3) if o.get_px_size()[0]>300]
    return bool(L) and max(L)==1
def raster(s,dpi):
    if hasattr(s,'raster'):return s.raster(dpi)
    import pypdfium2.raw as R;b=[]
    for o in s.get_objects(filter=[R.FPDF_PAGEOBJ_IMAGE],max_depth=3):
        x0,y0,x1,y1=o.get_bounds();w=x1-x0
        if w*(y1-y0)>.2*s.get_width()*s.get_height() and min(o.get_px_size())>=200:b.append(dpi*w/72/o.get_px_size()[0])
    return max(b,default=1.)
def beschnitt(r,dpi):
    # Raender deutlich breiter als auf A4 ueblich: abschneiden und den Inhalt auf A4 vergroessern (neu gerendert, nicht hochgerechnet)
    g=r(1.);H,W=g.shape;k=cv2.resize(g,(620,max(1,round(620*H/W))),interpolation=cv2.INTER_AREA);m=(k.astype(int)<cv2.GaussianBlur(k,(0,0),25).astype(int)-40).astype(np.uint8)
    n,_,st,_=cv2.connectedComponentsWithStats(cv2.morphologyEx(m,cv2.MORPH_CLOSE,np.ones((5,5),np.uint8)));st=st[1:][st[1:,4]>=40]
    if not len(st):return g,1.
    f=W/620;x0,y0,x1,y1=st[:,0].min()*f,st[:,1].min()*f,(st[:,0]+st[:,2]).max()*f,(st[:,1]+st[:,3]).max()*f
    if x1-x0>.74*W or min(x0,W-x1)<.11*W:return g,1.
    a=.05*W;x0,y0,x1,y1=max(0,x0-a),max(0,y0-a),min(W,x1+a),min(H,y1+a);z=min(8.27*dpi/(x1-x0),11.69*dpi/(y1-y0),2.);h=r(z);v=h.shape[1]/W;return h[int(y0*v):int(y1*v),int(x0*v):int(x1*v)].copy(),z
def eins(a):
    i,n,d=a.split(':');i=int(i);d=int(d);cv2.setNumThreads(1);putzen.MERK=f'roh/{i}_{n}.npz';g=seite(i,n,d);f=putzen.putzen(g,d,form=False)[2];return a,'kratzer',f.get('kratzer'),f.get('papier'),'raster',round(putzen.RASTER,1),f.get('systeme'),f.get('winkel'),f.get('kein_system'),f.get('systeme_verbunden')
if __name__=='__main__':
    pathlib.Path('roh').mkdir(exist_ok=True)
    with ProcessPoolExecutor(3) as p:
        for r in p.map(eins,sys.argv[1:]):print(r,flush=True)
