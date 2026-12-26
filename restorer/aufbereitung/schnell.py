import sys,cv2,numpy as np,geometrie,putzen,vektor,wortzone,time,pickle
# Formen ab gemerktem Zwischenstand, dann Vektorseite und Bild davon
REST=[None];TEXT=[];STAUB=[None]
def strichstaerke(x,O,q):
    """uebrige Zeichen nicht fetter als gedruckt: Kante dort, wo der Druck auf die Haelfte seiner oertlichen Staerke faellt"""
    k=2*int(.3*q)+1;sp=cv2.dilate(cv2.GaussianBlur(O.astype(np.float32),(0,0),max(.6,.03*q)),np.ones((k,k),np.uint8));r=np.clip(O/np.maximum(sp,.12)*1.05,0,1);return np.minimum(x,r).astype(np.float32)
def seite(z):
    b=z['b'];li=[tuple(x) for x in z['l']];d=float(z['d']);q=float(np.median([g[3] for g in li]));geometrie.DICKE[0]=d;V0=putzen.hintergrund(z['orig']);H=V0.copy          # einmal rechnen (und lesen), jeder bekommt seine Abschrift
    i=geometrie.glaetten(b,q,li,z['hohl'],z['dick'],z['roh'],H());F=list(geometrie.FORMEN);li=geometrie.LINIEN
    import weissstrich;F,i['weissstrich']=weissstrich.anwenden(b,F,H(),q,li,d)   # kein Hals und Bogen ueber weisses Papier
    for x0,x1,ys,_ in li:
        for v in ys:F.append([np.array([[x0,v-d/2],[x1,v-d/2],[x1,v+d/2],[x0,v+d/2]],float)])
    x=vektor.rest(b,F,q);x=strichstaerke(x,H(),q)
    import stift;BL=stift.finde(H(),q,li,geometrie.KOPF[0],geometrie.KOPF[1]);geometrie.BLEI[:]=[BL];nah_=cv2.dilate(BL.astype(np.uint8),np.ones((3,3),np.uint8))>0;x=np.where(nah_&(V0<.5),0,x).astype(np.float32)
    V_=H();UG=np.zeros(b.shape,np.float32)
    for x0,y0,x1,y1 in geometrie.UNKLAR:                             # unklares Vorzeichen: der Druck selbst, nicht das, was die Linienentfernung davon uebrig liess
        f=(slice(max(0,int(y0)),int(y1)+1),slice(max(0,int(x0)),int(x1)+1));t=np.where(V_[f]>.06,np.clip(V_[f]*1.15,0,1),0);yy=np.arange(f[0].start,f[0].start+t.shape[0])
        for a,e,ys,_ in li:
            if a<x1 and e>x0:
                for v in ys:t[np.abs(yy-v)<d/2+.5]=0                  # die Linie wird ohnehin gezeichnet
        x[f]=0;UG[f]=np.maximum(UG[f],t)                        # in Graustufen: ein harter Schnitt macht aus einem weichen Vorzeichen einen Fleck
    for x0,y0,w_,h_,*_ in geometrie.GRIFF_ALT:                       # unverstandenes Griffbild aus einem Grauscan: in Graustufen, hart geschnitten laufen Saiten und Buende zu
        f=(slice(max(0,int(y0)),int(y0+h_)),slice(max(0,int(x0)),int(x0+w_)));v=V_[f];tinte=v>.15
        if tinte.any() and (v[tinte]<.75).mean()>.35:
            t=np.where(v>.08,np.clip((v-.08)*1.25,0,1),0);yy=np.arange(f[0].start,f[0].start+t.shape[0])
            for a,e,ys,_ in li:
                if a<x0+w_ and e>x0:
                    for u in ys:t[np.abs(yy-u)<d/2+.5]=0
            x[f]=0;UG[f]=np.maximum(UG[f],t)
    import anfangsstrich;x,i['anfangsstrich']=anfangsstrich.entfernen(x,V_,q,li,geometrie.STRICHE,F,d)   # schraeg gedruckter Systemstrich: kein zweiter daneben
    REST[0]=x;import schrift;x,FT,TX=schrift.einsetzen(x,q,li);F+=FT;i['text']=[len(TX),max({a['n'] for a in TX},key=lambda n:sum(a['n']==n for a in TX)) if TX else ''];TEXT[:]=[[a['text'],*map(int,a['kasten']),a['n']] for a in TX]
    import haar;x,i['haar']=haar.ergaenzen(x,H(),q,li,haar.maske(b.shape,geometrie.FORMEN,[a['kasten'] for a in TX],q),d)
    import staub;SM,i['staub']=staub.maske(V_,q);STAUB[0]=SM;x=np.where(SM,0,x).astype(np.float32)
    import linienrest;x,i['linienspalten']=linienrest.nur_linie(x,li,d,linienrest.druckdicke(V_,li,q),q);x,i['linienrest']=linienrest.entfernen(x,li,d,q)
    um,m=vektor.umrisse(x);x,GW,i['blasse_woerter']=wortzone.nachlegen(x,m,H(),q,geometrie.WORT[0],[a['kasten'] for a in TX])
    import luecken;x,i['offen']=luecken.oeffnen(x,m,H(),q)
    if i['blasse_woerter'] or i['offen']:um,m=vektor.umrisse(x)
    kr=cv2.dilate(m,np.ones((9,9),np.uint8));kr=cv2.resize(kr,(b.shape[1],b.shape[0]),interpolation=cv2.INTER_NEAREST)
    bl=np.where((kr==0)&(x>.12),np.minimum(x,.6),0).astype(np.float32);n,l,st,_=cv2.connectedComponentsWithStats((bl>0).astype(np.uint8));w=st[:,4]<.03*q*q;w[0]=False;bl[w[l]]=0;bl=np.maximum(bl,GW);bl=np.where(nah_,np.maximum(bl,np.clip(V0*1.25,0,.8)*(V0>.05)),bl).astype(np.float32);bl=np.maximum(np.where(SM&~nah_,0,bl).astype(np.float32),UG);i['bleistift']=int(BL.sum());return (*b.shape,F,um,bl),i
def gegenprobe(k,s):
    """unabhaengige Gegenprobe jedes gezeichneten Kopfes am Druck"""
    try:
        import kopfprobe;z=np.load(f'roh/{k}.npz',allow_pickle=True);li=[tuple(x) for x in z['l']];return kopfprobe.pruefe(z['orig'],s,li,float(np.median([x[3] for x in li])))
    except Exception as e:print('kopfprobe',repr(e)[:200],file=sys.stderr);return []
SICHER=.97                                                           # ab hier gilt ein Kopf als widerlegt und die Seite wird ohne ihn noch einmal gezeichnet
def eins(k):
    cv2.setNumThreads(1);t=time.time();geometrie.VERBOTEN.clear();s,i=seite(np.load(f'roh/{k}.npz',allow_pickle=True));kp=gegenprobe(k,s);w=[(x[7],x[8],x[6]) for x in kp if x[5]>=SICHER]
    if w:geometrie.VERBOTEN[:]=w;s,i=seite(np.load(f'roh/{k}.npz',allow_pickle=True));i['koepfe_widerlegt']=len(w);kp=gegenprobe(k,s)
    pickle.dump(s,open(f'roh/{k}.vek','wb'));g=vektor.pdf(f'roh/{k}.pdf',[s]);cv2.imwrite(f'roh/{k}_rest.png',255-(np.clip(REST[0],0,1)*255).astype(np.uint8))
    import pypdfium2 as p;D=p.PdfDocument(f'roh/{k}.pdf');im=D[0].render(scale=400/72,grayscale=True).to_numpy();cv2.imwrite(f'roh/{k}_nach.png',im.reshape(im.shape[:2]));n=im.reshape(im.shape[:2])
    import kontrolle,json
    z=np.load(f'roh/{k}.npz',allow_pickle=True);o=z['orig'];n=cv2.resize(n,(o.shape[1],o.shape[0]),interpolation=cv2.INTER_AREA) if n.shape!=o.shape else n;li=[tuple(x) for x in z['l']];fu=kontrolle.pruefe(o,n,float(np.median([x[3] for x in li])),geometrie.LINIEN,geometrie.STRICHE,[list(x) for x in z['papier']])+[list(map(int,x[:4]))+x[4:5]+[int(x[5])] for x in geometrie.GRIFF_ALT];er=[list(map(int,x[:4]))+x[4:5]+[round(float(x[5]),2)] for x in geometrie.ERG];O_=putzen.hintergrund(o);q_=float(np.median([x[3] for x in li]));er=[a for a in er if a[4]=='hals' or kontrolle._spur(O_,a[0],max(0,a[1]),a[2],max(4,a[3]),q_,True)<.05];fu=[f for f in fu if not(f[4]=='neu' and any(a[4]=='ergaenzt' and abs(f[0]+f[2]/2-a[0]-3)<12 and f[1]>a[1]-15 and f[1]+f[3]<a[1]+a[3]+15 for a in er))]+er;V=geometrie.VORZ;import schluessel;KS=[np.vstack(schluessel.formen(z_)) for z_ in geometrie.SCHL if z_['sicher']];import pausen,ziffern;KS+=[np.vstack(pausen.formen(z_)) for z_ in geometrie.PAUSEN]+[np.vstack(geometrie.VZ_formen(z_)) for z_ in geometrie.TONART]+[np.vstack(__import__('dynamik').formen(z_)) for z_ in geometrie.DYN]+[np.vstack(__import__('faehnchen').formen(z_)) for z_ in geometrie.FAHNEN]+[np.vstack(ziffern.formen(t_)) for t_ in geometrie.TAKTZ if t_.get('sicher')];fu=[f for f in fu if not(f[4]=='fehlt' and max(f[2:4])<1.5*q_ and any(K_[:,0].min()-.35*q_<f[0]+f[2]/2<K_[:,0].max()+.35*q_ and K_[:,1].min()-.35*q_<f[1]+f[3]/2<K_[:,1].max()+.35*q_ for K_ in KS))];fu=[f for f in fu if not(f[4]=='neu' and f[3]<1.1*q_ and any(v[4]=='kreuz' and v[0]-3<=f[0]+f[2]/2<=v[0]+v[2]+3 and v[1]-3<=f[1]+f[3]/2<=v[1]+v[3]+3 for v in V))]+[list(map(int,v[:4]))+['zeichen',round(float(v[5]),2)] for v in V if v[4]=='zeichen'];B_=geometrie.BLEI[0];fu=[f for f in fu if f[4] not in('fehlt','neu') or B_[max(0,int(f[1])):int(f[1]+f[3])+1,max(0,int(f[0])):int(f[0]+f[2])+1].mean()<.25]
    fu=[x for x in fu if not(x[4]=='fehlt' and STAUB[0][int(x[1]):int(x[1]+x[3])+1,int(x[0]):int(x[0]+x[2])+1].any())]         # entfernter Staub fehlt nicht
    fu+=[x[:6] for x in kp]
    json.dump(fu,open(f'roh/{k}_funde.json','w'));json.dump([[[float(a),float(b),[float(v) for v in y_],float(c)] for a,b,y_,c in geometrie.LINIEN],[[float(v) for v in s[:5]]+[bool(s[5])] for s in geometrie.STRICHE]],open(f'roh/{k}_striche.json','w'));cv2.imwrite(f'roh/{k}_orig.png',o);kontrolle.bild(o,n,fu,f'roh/{k}_farbe.png')
    return k,i,'fehlt',sum(x[4]=='fehlt' for x in fu),'neu',sum(x[4]=='neu' for x in fu),g//1024,'KB',round(time.time()-t)
if __name__=='__main__':
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(3) as p:
        for r in p.map(eins,sys.argv[1:]):print(*r,flush=True)
