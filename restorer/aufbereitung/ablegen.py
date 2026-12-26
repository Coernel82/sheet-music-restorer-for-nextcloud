# ablegen.py stueck seiten zielordner datenbank: fertige Seiten fuer den Pruefbereich ablegen
import sys,json,cv2,sqlite3,time,pathlib,pickle,numpy as np,vektor
i,n=int(sys.argv[1]),int(sys.argv[2]);z=pathlib.Path(sys.argv[3])/str(i);z.mkdir(parents=True,exist_ok=True);S=[];V=[]
leer=set()
try:leer=set(json.loads(sqlite3.connect(sys.argv[4],timeout=30).execute('select leer from befund where stueck=?',(i,)).fetchone()[0]))
except(TypeError,sqlite3.OperationalError):pass
import vorstufe;quelle=[q for q in vorstufe.seiten(i,n) if int(q.rstrip('ab')) not in leer];n=len(quelle)                      # leere Seiten entfallen in der aufbereiteten Fassung
stand=[json.load(open(f'roh/{i}_{q}_stand.json',encoding='utf-8')) if pathlib.Path(f'roh/{i}_{q}_stand.json').is_file() else dict(art='neu') for q in quelle]
for p in z.glob('*'):                                                # Reste eines frueheren Laufs (andere Seitenzahl, alte Spieldaten)
    if p.name=='spiel.json' or p.suffix in('.webp','.musicxml') or p.name.startswith(('lage_','neu_','orig_')):p.unlink()
for k,q in enumerate(quelle,1):
    f=json.load(open(f'roh/{i}_{q}_funde.json'));o=cv2.imread(f'roh/{i}_{q}_orig.png',0);H,W=o.shape;S.append(dict(name=str(q),b=W,h=H,funde=f,art=stand[k-1]['art'],grund=stand[k-1].get('grund','')));m=cv2.resize(cv2.imread(f'roh/{i}_{q}_nach.png',0),(W,H),interpolation=cv2.INTER_AREA)
    import kontrolle;kontrolle.bild(o,m,[],'roh/_f.png');t=cv2.imread('roh/_f.png')
    for a,b in(('orig',o),('neu',m),('farbe',t)):
        cv2.imwrite(str(z/f'{a}_{k}.webp'),b,[cv2.IMWRITE_WEBP_QUALITY,88])
        if k==1 and a!='farbe':cv2.imwrite(str(z/f'{a}_{k}_klein.webp'),cv2.resize(b,(320,int(320*H/W)),interpolation=cv2.INTER_AREA),[cv2.IMWRITE_WEBP_QUALITY,80])
    V.append(pickle.load(open(f'roh/{i}_{q}.vek','rb')))
    if pathlib.Path(f'roh/{i}_{q}.npz').is_file():                   # fuer den Player: wo Systeme und Koepfe liegen
        import spieldaten;m_=np.load(f'roh/{i}_{q}.npz',allow_pickle=True)
        if 'l' in m_.files and len(m_['l']):(z/f'lage_{k}.json').write_text(json.dumps(spieldaten.lage(m_['l'],V[-1],W)),'utf-8')
kb=vektor.pdf(str(z/'neu.pdf'),V)//1024
if any(a['art']=='original' for a in stand):                         # farbige Seiten unveraendert aus dem Original
    import io,pypdf,einzeln,foto;w=pypdf.PdfWriter();neu=pypdf.PdfReader(str(z/'neu.pdf'));d=foto.aufrecht(foto.dokument(i))
    alt=None if isinstance(d,foto.Bilddokument) else pypdf.PdfReader(einzeln.quelle(i))
    def original(q):
        if not alt:return pypdf.PdfReader(io.BytesIO(d[q-1].als_pdf())).pages[0]
        s,g=alt.pages[q-1],getattr(d[q-1],'drehung',0);return s.rotate(360-g) if g else s          # pypdf dreht im Uhrzeigersinn
    for k,(q,a) in enumerate(zip(quelle,stand)):w.add_page(original(int(q)) if a['art']=='original' and q.isdigit() else neu.pages[k])
    with open(z/'neu_.pdf','wb') as f_:w.write(f_)
    (z/'neu_.pdf').replace(z/'neu.pdf');kb=(z/'neu.pdf').stat().st_size//1024
print('PDF KB',kb);(z/'seiten.json').write_text(json.dumps(S),'utf-8')
c=sqlite3.connect(sys.argv[4],timeout=30);c.execute('INSERT INTO aufbereitung(stueck,seiten,funde,am) VALUES(?,?,?,?) ON CONFLICT(stueck) DO UPDATE SET seiten=excluded.seiten,funde=excluded.funde,am=excluded.am,entscheidung=NULL,entschieden=NULL',(i,n,sum(f[4]!='loch' for s in S for f in s['funde']),time.time()));c.commit();print('Funde',[len(s['funde']) for s in S])
