"""Bereitet nach und nach alle gescannten Einzelstuecke auf und legt sie im Pruefbereich ab. Dateien im Notenordner werden nicht angefasst.
Wird vom Arbeitsprozess gestartet und endet mit ihm. Neue Seiten beginnen nur, wenn niemand am PC arbeitet und genug Arbeitsspeicher frei ist."""
import ctypes,io,json,logging,msvcrt,os,pathlib,shutil,subprocess,sys,time
HIER=pathlib.Path(__file__).resolve().parent;sys.path.insert(0,str(HIER.parent if (HIER.parent/'konfig.py').is_file() else HIER.parents[1]/'restorer'))
import konfig as K,db,leerlauf,auswahl as A
from auswahl import GILT_AB                                             # steht dort, weil die Statusseite damit zaehlt
from concurrent.futures import ThreadPoolExecutor
GLEICHZEITIG=3
FASSUNG=19                                                           # Stand des Codes, wird je Stueck gemerkt
ARBEIT=pathlib.Path(os.environ.get('NOTEN_AUFARBEIT',K.TEMP/'aufbereitung'));ZIEL=pathlib.Path(os.environ.get('NOTEN_AUFBEREITET',K.TEMP/'aufbereitet'));FRIST=3600;PY=sys.executable.replace('pythonw','python');log=logging.getLogger('aufbereiter')
def naechstes(c):
    return c.execute(f"""SELECT s.* {A.AUFBEREITUNG_VON}
        WHERE {A.SCAN} AND {A.AUFBEREITUNG_OFFEN} AND {A.OHNE_OFFENES_DUPLIKAT}
        ORDER BY s.prio<2, coalesce(s.dpi,0)<110, s.seiten>12, s.titel COLLATE NOCASE, s.id LIMIT 1""",(GILT_AB,)).fetchone()
def darf(c,eltern):
    """sofortige Antwort ohne Warten: darf eine weitere Seite beginnen?"""
    m=(db.hole(c,'steuerung') or {}).get('modus','auto')
    return (not eltern or lebt(eltern)) and db.hole(c,'aufbereiten',False) and m!='pause' and not leerlauf.gedrosselt(m)
def frei(c,eltern):
    """wartet, bis gerechnet werden darf; False = Schluss"""
    while True:
        if eltern and not lebt(eltern):return False
        if not db.hole(c,'aufbereiten',False):return False
        m=(db.hole(c,'steuerung') or {}).get('modus','auto');g=leerlauf.gedrosselt(m) if m!='pause' else 'Pause'
        if not g and leerlauf.ram_frei_mb()>=2500:return True
        melde(c,warten=g or 'Zu wenig freier Arbeitsspeicher');time.sleep(15)
def lebt(pid):
    h=ctypes.windll.kernel32.OpenProcess(0x100000,False,pid)
    if not h:return False
    r=ctypes.windll.kernel32.WaitForSingleObject(h,0);ctypes.windll.kernel32.CloseHandle(h);return r==258
_stand={}
def melde(c,**w):
    _stand.pop('warten',None);_stand.update(w,am=time.time());db.setze(c,'auf_stand',_stand);c.commit()
GRUND=getattr(sys,'_base_executable',PY).replace('pythonw','python')          # ohne den Zwischenstarter der venv: ein Prozess, dessen Zeit messbar ist
def rechenzeit(f):
    """bisher verbrauchte Prozessorzeit in Sekunden"""
    from ctypes import wintypes as W
    t=[W.FILETIME() for _ in range(4)]
    if not ctypes.windll.kernel32.GetProcessTimes(W.HANDLE(int(f._handle)),*map(ctypes.byref,t)):return 0.
    return sum((x.dwHighDateTime<<32)+x.dwLowDateTime for x in t[2:])/1e7
def ruf(*a,frist=FRIST):
    """frist zaehlt Prozessorzeit: bei ausgelastetem PC steht dieser Prozess (niedrigste Prioritaet) lange still, ohne zu haengen"""
    cmd=[GRUND,*map(str,a)];t0=time.time();f=subprocess.Popen(cmd,cwd=ARBEIT,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding='utf-8',errors='replace',creationflags=0x08000000|0x40,env=dict(os.environ,PYTHONUTF8='1',__PYVENV_LAUNCHER__=PY,PYTHONPATH=str(HIER)+os.pathsep+os.environ.get('PYTHONPATH','')+os.pathsep+os.path.dirname(K.__file__)))
    while True:
        try:o,e=f.communicate(timeout=20);return subprocess.CompletedProcess(cmd,f.returncode,o,e)
        except subprocess.TimeoutExpired:
            if rechenzeit(f)>frist or time.time()-t0>12*frist:f.kill();f.communicate();raise
def stueck(c,s,eltern):
    """-> (stand, grund) oder None = unterbrochen"""
    i=s['id'];r=ruf(HIER/'seitenliste.py',i,s['seiten'],frist=300)
    if r.returncode:return 'fehler',(r.stderr.strip().splitlines() or ['?'])[-1][:200]
    S=json.loads(r.stdout.splitlines()[-1]);leer=set(db.befund(c,i,False)['leer']);S=[n for n in S if int(n.rstrip('ab')) not in leer]
    if not S:return 'ausgelassen','nur leere Seiten'
    if db.befund(c,i,False)['defekt']:return 'ausgelassen','Datei ist beschädigt'
    # mehrere Seiten zugleich, soweit der Arbeitsspeicher reicht
    st=lambda n:ARBEIT/'roh'/f'{i}_{n}_stand.json';offen=[n for n in S if not st(n).is_file()];fehler=None
    sanft={r[0] for r in c.execute('SELECT seite FROM auf_sanft WHERE stueck=? AND sha1=?',(i,s['sha1']))}      # aus der Notenprobe
    def eine(n):
        try:r=ruf(HIER/'einzeln.py',i,n,*(['Notenwerte beim Nachzeichnen unsicher'] if n in sanft else []))
        except subprocess.TimeoutExpired:return f'Seite {n}: dauert zu lange'
        if r.returncode or not st(n).is_file():return f'Seite {n}: '+(r.stderr.strip().splitlines() or [f'Abbruch {r.returncode}'])[-1][:180]
    halt=False
    with ThreadPoolExecutor(GLEICHZEITIG) as pool:
        lauf={};t_start=0
        while (offen and not halt and not fehler) or lauf:
            for f in [f for f in lauf if f.done()]:lauf.pop(f);fehler=fehler or f.result()
            if offen and not halt and not fehler and len(lauf)<GLEICHZEITIG and (not lauf or time.time()-t_start>45 and leerlauf.ram_frei_mb()>=3200):      # eine laufende Seite zeigt ihren Bedarf erst nach einer Weile
                if frei(c,eltern) if not lauf else darf(c,eltern):
                    n=offen.pop(0);lauf[pool.submit(eine,n)]=n;t_start=time.time();melde(c,stueck=i,titel=s['titel'],seite=len(S)-len(offen),seiten=len(S));continue
                elif not lauf:halt=True
            time.sleep(1)
            if time.time()-_stand.get('am',0)>300:melde(c)
    if halt:return None
    if fehler:return 'fehler',fehler
    A=[json.loads(st(n).read_text('utf-8')) for n in S]
    hand=sum(a.get('grund')=='handgeschrieben' for a in A);noten=[j for j,a in enumerate(A) if a['art']=='neu']
    if noten and hand>len(noten)/2:                                  # ein Manuskript: auch ordentlich geschriebene Seiten nicht nachzeichnen
        for j in noten:
            if not frei(c,eltern):return None
            r=ruf(HIER/'einzeln.py',i,S[j],'handgeschrieben')
            if r.returncode:return 'fehler',f'Seite {S[j]}: '+(r.stderr.strip().splitlines() or ['?'])[-1][:180]
            A[j]=json.loads((ARBEIT/'roh'/f'{i}_{S[j]}_stand.json').read_text('utf-8'))
    if f:=[a.get('fehler') for a in A if a.get('grund')=='Nachzeichnen fehlgeschlagen']:
        if any(x and x.startswith(('AttributeError: module','ImportError','ModuleNotFoundError','NameError')) for x in f):return 'fehler','Programmfehler: '+f[0]      # kaputter Code: nichts Halbfertiges ablegen
    arten=[a['art'] for a in A]
    if 'neu' not in arten and 'sanft' not in arten:return 'ausgelassen',' und '.join(sorted({a.get('grund') or 'Farbe auf der Seite' for a in A}))
    try:r=ruf(HIER/'ablegen.py',i,s['seiten'],ZIEL,K.DB,frist=2400)
    except subprocess.TimeoutExpired:return 'fehler','Ablegen dauert zu lange'
    if r.returncode:return 'fehler','Ablegen: '+(r.stderr.strip().splitlines() or ['?'])[-1][:180]
    g={}
    for a in A:
        if a['art']!='neu':g[a['grund']]=g.get(a['grund'],0)+1
    return 'fertig',', '.join(f'{v}× {k}' for k,v in g.items())
def spielen(c,eltern):
    """saubere, digitale Stuecke im Wechsel mit der Aufbereitung: nur Seiten und Lage fuer den Player messen, lesen tut der Arbeitsprozess"""
    import spielquelle as Q
    s=Q.naechstes(c)
    if s is None:return False
    melde(c,stueck=s['id'],titel=s['titel'],warten=None)          # der Pruefbereich hat damit nichts zu tun
    try:
        r=ruf(HIER/'spielquelle.py',s['id'],Q.ORDNER)
        stand,grund=json.loads(r.stdout.splitlines()[-1]) if not r.returncode else ('fehler',(r.stderr.strip().splitlines() or ['?'])[-1][:200])
    except (subprocess.TimeoutExpired,OSError,ValueError,IndexError) as e:stand,grund='fehler',f'{type(e).__name__}: {e}'[:200]
    Q.merken(c,s['id'],s['sha1'],stand,grund);log.info('Player %s %s: %s %s',s['id'],s['titel'],stand,grund);return True
def main():
    ARBEIT.joinpath('roh').mkdir(parents=True,exist_ok=True);sp=open(ARBEIT/'lauf.lock','a+')
    try:sp.seek(0);msvcrt.locking(sp.fileno(),msvcrt.LK_NBLCK,1)
    except OSError:return
    fa=ARBEIT/'fassung.txt'                                          # angefangene Stuecke einer frueheren Fassung nicht weiterverwenden
    if not fa.is_file() or fa.read_text().strip()!=str(GILT_AB):
        for p in (ARBEIT/'roh').glob('*_stand.json'):p.unlink(missing_ok=True)
        fa.write_text(str(GILT_AB))
    import logging.handlers
    logging.basicConfig(level=logging.INFO,handlers=[logging.handlers.RotatingFileHandler(K.DB.parent/'aufbereiter.log',maxBytes=1_000_000,backupCount=1,encoding='utf-8')],format='%(asctime)s %(levelname)s %(message)s')
    ctypes.windll.kernel32.SetPriorityClass(ctypes.c_void_p(-1),0x40);eltern=int(sys.argv[1]) if len(sys.argv)>1 else 0;c=db.verbinden();log.info('Start')
    dran=False                                                      # im Wechsel: ein Stueck aufbereiten, ein sauberes fuer den Player messen
    while frei(c,eltern):
        if dran:
            dran=False;spielen(c,eltern);continue
        s=naechstes(c);dran=s is not None
        if s is None:
            if not spielen(c,eltern):melde(c,stueck=None,titel=None,warten='Alles aufbereitet');time.sleep(60)
            continue
        t=time.time()
        try:r=stueck(c,s,eltern)
        except (OSError,ValueError,KeyError) as e:r=('fehler',f'{type(e).__name__}: {e}'[:200])
        if r is None:break
        sha=(c.execute('SELECT sha1 FROM stueck WHERE id=?',(s['id'],)).fetchone() or [None])[0]      # nur Raender ausgeblendet: das Bild ist dasselbe
        if sha!=s['sha1'] and not c.execute('SELECT 1 FROM zuschnitt WHERE stueck=? AND sha_alt=? AND sha_neu=?',(s['id'],s['sha1'],sha)).fetchone():continue      # inzwischen geaendert
        c.execute('INSERT OR REPLACE INTO auf_lauf VALUES(?,?,?,?,?,?)',(s['id'],sha,FASSUNG,r[0],r[1],time.time()));c.commit();log.info('%s %s: %s %s (%.0f s)',s['id'],s['titel'],*r,time.time()-t)
        for p in (ARBEIT/'roh').glob(f"{s['id']}_*"):p.unlink(missing_ok=True)      # Zwischenstand dieses Stuecks
if __name__=='__main__':main()
