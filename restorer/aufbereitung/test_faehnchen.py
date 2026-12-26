"""Kuenstliche Seite: Noten mit Faehnchen in beiden Richtungen, daneben alles, was aehnlich aussieht (Balken, Stummel, Bogen, Pause, Kreuz, Text)."""
import sys,os,time,cv2,numpy as np
from PIL import Image,ImageDraw,ImageFont
HIER=os.path.dirname(os.path.abspath(__file__));sys.path.insert(0,HIER)
import faehnchen,test_haelse_hilfe as haelse
def seite(q=24,schrift='Leland',rau=False):
    B=Image.new('L',(64*q,32*q),0);D=ImageDraw.Draw(B);F=ImageFont.truetype(os.path.join(faehnchen.ORT,schrift+'.otf'),4*q);T=ImageFont.truetype(os.path.join(faehnchen.ORT,'Edwin-Roman.otf'),int(2.2*q));d=max(2,int(round(.12*q)));li=[]
    for o in(7*q,21*q):
        ys=[float(o+i*q) for i in range(5)];li.append((2*q,62*q,ys,float(q)))
        for y in ys:D.rectangle([2*q,y-d/2,62*q,y+d/2-1],fill=255)
    def z(code,x,y):D.text((x,y),chr(code),font=F,fill=255,anchor='ls')
    ws=max(2,int(round(.12*q)));soll=[]
    def note(x,yk,ri,lang=3.5):
        """Kopf links bei x, Kopfmitte yk -> linke Halskante, Halsende"""
        z(0xE0A4,x,yk);xl=int(x+1.18*q-ws) if ri=='auf' else int(x);e=int(yk-lang*q) if ri=='auf' else int(yk+lang*q)
        D.rectangle([xl,min(e,yk),xl+ws-1,max(e,yk)],fill=255);return xl,e
    i=0
    for art in faehnchen.ART:
        for ri in('auf','ab'):
            for j,l in enumerate(li):
                x=(4+i*5+j)*q;yk=int(l[2][3 if ri=='auf' else 1]+(q/2 if (i+j)%2 else 0));lang=3.5 if art!='zweiunddreissigstel' else 4.
                xl,e=note(x,yk,ri,lang);code=faehnchen.ZEICHEN[art,ri]
                G,gx,gy=faehnchen.glyph(schrift,code,q);a,b=int(round(xl-gx)),int(round(e-gy));A=Image.fromarray((G*255).astype(np.uint8));B.paste(255,(a,b),A)
                soll.append((art,ri,xl,e))
            i+=1
    y=li[0][2][3]
    # Stoerer: Viertel, Balkenpaar, Balkenstummel, Bogen am Halsende, Achtelpause am Hals, Kreuz am Hals, Text, Vorschlagsstrich
    x=34*q;note(x,y,'auf')
    a=note(37*q,y,'auf');b=note(40*q,y,'auf');D.rectangle([a[0],a[1],b[0]+ws,a[1]+int(.5*q)],fill=255)
    a=note(43*q,y,'auf');D.rectangle([a[0],a[1],a[0]+int(1.1*q),a[1]+int(.5*q)],fill=255)
    a=note(46*q,y,'auf');D.arc([a[0]+ws,a[1]-int(.2*q),a[0]+4*q,a[1]+2*q],180,300,fill=255,width=max(2,int(.2*q)))
    a=note(49*q,y,'auf');z(0xE4E6,a[0]+int(.35*q),a[1]+int(1.5*q))
    a=note(52*q,y,'auf');z(0xE262,a[0]+int(.25*q),a[1]+q)
    a=note(55*q,y,'auf');D.text((a[0]+ws+int(.2*q),a[1]+int(1.5*q)),'poco',font=T,fill=255,anchor='ls')
    a=note(58*q,y,'auf');D.line([a[0]-int(.8*q),a[1]+2*q,a[0]+q,a[1]+int(.6*q)],fill=255,width=ws)
    O=cv2.GaussianBlur(np.asarray(B,np.float32)/255,(0,0),.7)
    if rau:                                                          # ausgefranst und blass
        rng=np.random.default_rng(3);O=O*.85+.5*(cv2.GaussianBlur(rng.standard_normal(O.shape).astype(np.float32),(0,0),1.))*(cv2.dilate(O,np.ones((3,3)))>.1);O=np.clip(O,0,1).astype(np.float32)
    return O,li,d,soll,float(q)
def pruefe(q,schrift,rau=False):
    O,li,d,soll,q=seite(q,schrift,rau);H=haelse.haelse(O,q,li);t=time.time();G=faehnchen.finde(O,q,li,H,d/q,alle=True);t=time.time()-t
    offen=list(soll);falsch=[]
    for g in G:
        if not g['sicher']:continue
        w=next((s for s in offen if s[0]==g['art'] and s[1]==g['richtung'] and abs(s[2]-g['x'])<.25*q and abs(s[3]-g['y'])<.3*q),None)
        if w:offen.remove(w)
        else:falsch.append((g['art'],g['richtung'],round(g['x']/q,1),round(g['y']/q,1),round(g['guete'],2),g['schrift']))
    print(schrift,int(q),'rau' if rau else '','haelse',len(H),'gefunden',len(soll)-len(offen),'von',len(soll),'fehlt',[(a[:2],r,int(x/q)) for a,r,x,y in offen],'falsch',falsch,{(g['schrift'],g['g']) for g in G},round(t,1),'s')
    return offen,falsch,G,O,q,H
def test_faehnchen():
    for q,s,rau in((24,'Leland',False),(14,'Bravura',False),(30,'MScore',False),(20,'Bravura',True)):
        offen,falsch,G,O,q_,H=pruefe(q,s,rau);assert not falsch and len(offen)<=(4 if rau or q<16 else 2)
        for g in G:
            if not g['sicher']:continue
            m=faehnchen.maske(g,q_,O.shape);assert O[m].sum()>0 and len(faehnchen.formen(g))>=1
            assert not m[:,:int(g['xl']+g['ws']*q_)+1].any()                            # Hals bleibt
            assert min(f[:,0].min() for f in faehnchen.formen(g))<=g['xl']+g['ws']*q_   # keine Fuge
if __name__=='__main__':test_faehnchen();print('ok')
