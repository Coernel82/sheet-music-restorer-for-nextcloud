"""einzeln.py <Stueck> <Seite>: eine Seite ganz bearbeiten und nach roh/ schreiben; eigener Prozess, damit ein Absturz nur diese Seite trifft.
Ergebnis roh/<Stueck>_<Seite>_stand.json: art = neu (nachgezeichnet) | sanft (nur gesaeubert) | original (Farbe oder schon sauberer Druck: bleibt, wie sie ist)"""
import sys,json,pathlib,sqlite3,pickle,re,cv2,numpy as np,pypdfium2 as P
import putzen,vorstufe,vektor
import konfig
MAX_FUNDE=14                                                         # mehr Zweifel auf einer Seite: lieber nur saeubern
MAX_RASTER=3.4                                                       # Vorlage unter rund 115 dpi: dort gehen beim Nachzeichnen Vorzeichen verloren und Linien werden zu Balken
def quelle(i):
    c=sqlite3.connect(f'file:{pathlib.Path(konfig.DB).as_posix()}?mode=ro',uri=True);p=c.execute('select schluessel from stueck where id=?',(i,)).fetchone()[0];c.close();return str(pathlib.Path(konfig.NOTEN)/p)
def farbig(s):
    """echte Farbe (Textmarker, rote Eintragungen, farbiger Druck); Farbstich des Papiers und Farbsaeume der Buchstaben zaehlen nicht"""
    a=s.render(scale=100/72).to_numpy()[:,:,:3].astype(np.float32);a=cv2.GaussianBlur(a,(0,0),1.3);H,W=a.shape[:2];a=a[int(.03*H):int(.97*H),int(.04*W):int(.96*W)]
    papier=np.median(a.reshape(-1,3),0);a=a/np.maximum(papier,60)*255;sat=a.max(2)-a.min(2);m=((sat>55)&(a.max(2)>70)).astype(np.uint8);m=cv2.morphologyEx(m,cv2.MORPH_OPEN,np.ones((2,2),np.uint8))
    n,_,st,_=cv2.connectedComponentsWithStats(m,connectivity=8);return int(st[1:,4][st[1:,4]>=14].sum()) if n>1 else 0
def _pdf(k,s,H,W):
    pickle.dump(s,open(f'roh/{k}.vek','wb'));vektor.pdf(f'roh/{k}.pdf',[s])
def sanft(k,o,vor):
    """Schrift und Noten bleiben, wie sie gedruckt oder geschrieben sind; nur Papier, Schatten und Raender sind weg"""
    v=1-vor.astype(np.float32)/255;v[v<.07]=0;n,l,st,_=cv2.connectedComponentsWithStats((v>.12).astype(np.uint8),connectivity=8);weg=st[:,4]<12;weg[0]=False;v[weg[l]]=0
    cv2.imwrite(f'roh/{k}_orig.png',o);cv2.imwrite(f'roh/{k}_nach.png',255-(v*255).astype(np.uint8));_pdf(k,(*v.shape,[],[],v),*v.shape);json.dump([],open(f'roh/{k}_funde.json','w'))
def eins(i,n,nur_sanft=''):
    r=_eins(i,n,nur_sanft)
    if r['art']!='original':                                         # blasse Bleistifteintragungen bleiben erhalten
        import blei
        k=f'{i}_{n}';q=float(np.median([g[3] for g in np.load(putzen.MERK,allow_pickle=True)['l']])) if pathlib.Path(putzen.MERK).is_file() else 26.
        if z:=blei.nachtragen(k,cv2.imread(f'roh/{k}_orig.png',0),q):r['blei']=z
    return r
def _eins(i,n,nur_sanft):
    k=f'{i}_{n}';cv2.setNumThreads(1);import foto;d=foto.aufrecht(foto.dokument(i));f=farbig(d[int(n.rstrip('ab'))-1]);d.close()
    putzen.MERK=f'roh/{k}.npz';pathlib.Path(putzen.MERK).unlink(missing_ok=True);g=vorstufe.seite(i,n,400);_,vor,info=putzen.putzen(g,400,form=False);o=putzen.LETZT[0]
    if o.shape!=vor.shape:o=cv2.resize(o,vor.shape[::-1])
    if f>400:
        sanft(k,o,vor);cv2.imwrite(f'roh/{k}_nach.png',o);return dict(art='original',grund='Farbe auf der Seite',farbe=f)
    if not pathlib.Path(putzen.MERK).is_file():
        sanft(k,o,vor);return dict(art='sanft',grund='keine Notensysteme')
    import blattkante;vor,_=blattkante.anwenden(putzen.MERK,vor)         # Umrisse von Buch- und Blattkanten
    import randrest;vor,_=randrest.anwenden(putzen.MERK,vor)           # Scanreste am Blattrand
    import scankante;vor,_=scankante.anwenden(putzen.MERK,vor)         # schwarze Scankanten mit koernigem Rand
    z=np.load(putzen.MERK,allow_pickle=True)
    import sauber;m=sauber.masse(z['orig'],[tuple(g_) for g_ in z['l']],float(np.median([g_[3] for g_ in z['l']])))
    if sauber.ist(m) and putzen.RASTER<=1.7 and not nur_sanft:        # digital gesetzt: Nachzeichnen macht nichts besser
        sanft(k,o,vor);cv2.imwrite(f'roh/{k}_nach.png',o);return dict(art='original',grund='Druck ist schon sauber',mass=m)
    import hand;h=hand.handschrift(z)
    if h[0]:
        sanft(k,o,vor);return dict(art='sanft',grund='handgeschrieben',mass=h[1])
    import handtext;m=handtext.finde(putzen.hintergrund(z['orig']),float(np.median([g_[3] for g_ in z['l']])),[tuple(g_) for g_ in z['l']])
    if m.any():                                                      # gedruckte Noten, von Hand geschriebener Liedtext: die Buchstaben duerfen nicht als Noten gelesen werden
        sanft(k,o,vor);return dict(art='sanft',grund='handgeschriebener Text',flaeche=int(m.sum()))
    if nur_sanft:
        sanft(k,o,vor);return dict(art='sanft',grund=nur_sanft)
    if putzen.RASTER>MAX_RASTER:
        import groblinien;vor,_=groblinien.anwenden(putzen.MERK,vor)   # nur Notenlinien durchziehen, sonst bleibt alles
        sanft(k,o,vor);return dict(art='sanft',grund='Scan zu grob zum Nachzeichnen',raster=round(putzen.RASTER,1))
    if info.get('liniendeckung',1)<.62:                              # Linien nur stellenweise gefunden: der Linienabstand ist geraten
        sanft(k,o,vor);return dict(art='sanft',grund='Notenlinien zu blass',deckung=info['liniendeckung'])
    if info.get('nebenlinien',0)>.45:                                # neben den Linien liegt fast so viel wie auf ihnen: der Linienabstand stimmt nicht, gezogene Linien waeren erfunden
        sanft(k,o,vor);return dict(art='sanft',grund='Linienabstand unsicher',neben=info['nebenlinien'])
    import schnell
    try:r=schnell.eins(k)
    except Exception as e:
        sanft(k,o,vor);return dict(art='sanft',grund='Nachzeichnen fehlgeschlagen',fehler=f'{type(e).__name__}: {e}'[:200])
    if not pathlib.Path(f'roh/{k}_orig.png').is_file():cv2.imwrite(f'roh/{k}_orig.png',o)
    F=[x for x in json.load(open(f'roh/{k}_funde.json')) if x[4] not in('loch','griff','linie','rand','kopf')]
    if len(F)>MAX_FUNDE:
        sanft(k,o,vor);return dict(art='sanft',grund=f'{len(F)} unsichere Stellen beim Nachzeichnen')
    return dict(art='neu',funde=len(F))
if __name__=='__main__':
    i,n=int(sys.argv[1]),sys.argv[2];pathlib.Path('roh').mkdir(exist_ok=True);r=eins(i,n,*sys.argv[3:4]);json.dump(r,open(f'roh/{i}_{n}_stand.json','w',encoding='utf-8'),ensure_ascii=False);print(json.dumps(r,ensure_ascii=False))
