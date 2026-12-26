"""Buchkante als schwarzer Streifen ueber die Blatthoehe mit Koernung dahinter. buch.finde nimmt ihn nicht: er ist schmaler als 3 mm,
haengt nicht am Bildrand, und das Schliessen mit 6 mm in buch.falz tilgt ihn. Bleibt er stehen, verlaengert die Liniensuche die
Notenzeilen in den Schatten. Laeuft auf dem Graubild nach buch.reinigen; Masse in mm, q ist hier noch unbekannt."""
import cv2,numpy as np
TIEFE=20      # so weit vom Blattrand wird ein Streifen gesucht (mm)
HOEHE=.7      # Anteil der Blatthoehe: Akkoladen und Taktstriche eines Systems reichen nie so weit
BREIT=1.2     # gedruckte Striche sind unter 0,8 mm breit
KORN=1.5      # groesste Ausdehnung eines Korns (mm); Ziffern und Buchstaben sind ab rund 1,8 mm hoch
def _streifen(k,mm):
    """linke Seite von k (Graubild bei 100 dpi): innerer Rand des Streifens je Zeile, oder None"""
    H,W=k.shape;t=int(TIEFE*mm);papier=np.percentile(k,90)
    m=(k<.65*papier).astype(np.uint8)
    z=cv2.morphologyEx(m[:,:t+int(8*mm)],cv2.MORPH_CLOSE,np.ones((int(4*mm)|1,int(.8*mm)|1),np.uint8))
    n,l,st,_=cv2.connectedComponentsWithStats(z)
    for j in sorted(range(1,n),key=lambda j:st[j][0]):
        x,y,w,h,_=st[j]
        if h<HOEHE*H or x>t:continue
        s=l==j;da=s.any(1);links=s.argmax(1);breite=np.zeros(H)
        for r in np.flatnonzero(da):                                    # erster zusammenhaengender Lauf je Zeile
            zeile=s[r,links[r]:];breite[r]=len(zeile) if zeile.all() else zeile.argmin()
        if np.median(breite[da])<BREIT*mm:continue
        rand=links+breite
        mitte=float(np.median(rand[da]))
        if mitte>t:continue
        # an einem Taktstrich setzen Notenlinien an, an der Buchkante nicht
        hor=cv2.morphologyEx(m,cv2.MORPH_OPEN,np.ones((1,int(8*mm)),np.uint8))
        a=int(mitte+.5*mm);an=hor[:,a:a+max(2,int(.8*mm))].max(1)
        if (np.diff(an.astype(int),prepend=0)==1).sum()>=5:continue
        # je Zeile der Rand, geglaettet; wo die Komponente fehlt, der Median. Ausbuchtungen (Akkolade angewachsen) nicht mitnehmen
        r=np.where(da,np.minimum(rand,mitte+2.5*mm),mitte).astype(np.float32)
        r=cv2.medianBlur(r.reshape(-1,1),5).ravel()
        return r+.3*mm
    return None
def _koernung(g,rand,mm):
    """g: Graubild (Ausschnitt ab dem Blattrand) in voller Aufloesung -> Maske der Koerner hinter dem Streifen.
    Dunkle und blasse Koerner getrennt: verkleinerte Schwarzweissscans koernen grau, und blass wachsen sie zu groesseren Flecken zusammen"""
    H,W=g.shape;aus=np.zeros((H,W),bool)
    for grenze in(160,225):
        n,l,st,ce=cv2.connectedComponentsWithStats((g<grenze).astype(np.uint8),connectivity=8)
        klein=np.maximum(st[:,2],st[:,3])<KORN*mm;klein[0]=False
        # dicht liegende Koerner: mindestens 7 in 3 x 3 mm; ein i-Punkt oder eine Punktierung steht allein
        p=np.zeros((H,W),np.float32);c=ce[klein].astype(int);np.add.at(p,(c[:,1],c[:,0]),1)
        d=int(3*mm)|1;p=cv2.boxFilter(p,-1,(d,d),normalize=False)
        weg=np.zeros(n,bool);i=np.flatnonzero(klein);q=ce[i].astype(int)
        weg[i[(p[q[:,1],q[:,0]]>=7)&(q[:,0]<rand[q[:,1]]+9*mm)]]=True
        aus|=weg[l]
        if grenze==225:fest=(~klein[l])&(l>0)                          # alles Groessere samt Saum bleibt unberuehrt
    # der hellgraue Schleier zwischen den Koernern
    k=lambda d:np.ones((int(d*mm)|1,)*2,np.uint8)
    aus|=(g>=170)&(cv2.dilate(aus.astype(np.uint8),k(1.2))>0)&(cv2.dilate((fest&(g<160)).astype(np.uint8),k(.4))==0)
    return aus
def finde(g,dpi):
    """-> (Maske in der Groesse von g, Seiten mit Streifen)"""
    H,W=g.shape;mm=dpi/25.4;aus=np.zeros((H,W),bool);seiten=[]
    if H<W:return aus,seiten
    f=100/dpi;k=cv2.resize(g,None,fx=f,fy=f,interpolation=cv2.INTER_AREA)
    for name,s in(('links',1),('rechts',-1)):
        r=_streifen(k[:,::s],100/25.4)
        if r is None:continue
        rand=np.interp(np.arange(H),np.arange(len(r))/f,r/f);b=min(W,int(rand.max()+10*mm))
        a=g[:,::s][:,:b];v=np.arange(b)[None]<rand[:,None]
        v|=_koernung(a,rand,mm)
        aus[:,::s][:,:b]|=v;seiten.append(name)
    return aus,seiten
def weg(g,dpi):
    M,seiten=finde(g,dpi)
    if not seiten:return g
    g=g.copy();g[M]=255;return g
