"""Kuenstliche Seite: Lautstaerkezeichen zwischen den Systemen, daneben Stoerer (kursiver Text, mp3, Akkorde, Noten, beruehrte Zeichen)."""
import sys,os,time,cv2,numpy as np
from PIL import Image,ImageDraw,ImageFont
HIER=os.path.dirname(os.path.abspath(__file__));sys.path.insert(0,HIER)
import dynamik
SOLL=('p','pp','mp','mf','f','ff','fp','sfz')
def seite(q=24,schrift='Leland'):
    B=Image.new('L',(62*q,44*q),0);D=ImageDraw.Draw(B);F=ImageFont.truetype(os.path.join(dynamik.ORT,schrift+'.otf'),4*q)
    T=lambda n,g:ImageFont.truetype(os.path.join(dynamik.ORT,n+'.otf'),int(g*q));d=max(2,int(round(.12*q)));li=[]
    for o in(6*q,20*q,34*q):
        ys=[float(o+i*q) for i in range(5)];li.append((2*q,60*q,ys,float(q)))
        for y in ys:D.rectangle([2*q,y-d/2,60*q,y+d/2-1],fill=255)
    soll=[]
    for i,a in enumerate(SOLL):
        x,y=(5+7*i)*q,13.5*q;D.text((x,y),dynamik.text(schrift,a),font=F,fill=255,anchor='ls');soll.append((a,x,y))
    D.text((12*q,16.5*q),dynamik.text(schrift,'mf'),font=F,fill=255,anchor='ls');soll.append(('mf',12*q,16.5*q))      # mit Vortragsangabe
    D.text((12*q+F.getlength(dynamik.text(schrift,'mf'))+.9*q,16.5*q),'espressivo',font=T('Edwin-Italic',2),fill=255,anchor='ls')
    # Stoerer
    for t,x,y,n in(('poco a poco',4,29,'Edwin-Italic'),('mp3',14,29,'Edwin-Italic'),('simile',20,29,'Edwin-Italic'),('p',28,29,'Edwin-Roman'),('F',31,29,'Edwin-Bold'),('Cmp7',34,29,'Edwin-Roman'),('most fair',41,29,'Edwin-BdIta'),('pf.',50,29,'Edwin-Italic'),('my',55,29,'Edwin-Italic')):
        D.text((x*q,y*q),t,font=T(n,2),fill=255,anchor='ls')
    for x,y,c in((5,41,0xE1D5),(9,41,0xE1D6),(13,42,0xE4E5),(17,42,0xE262),(20,42,0xE260)):D.text((x*q,y*q),chr(c),font=F,fill=255,anchor='ls')
    D.text((30*q,41.5*q),dynamik.text(schrift,'f'),font=F,fill=255,anchor='ls');D.line([29*q,41.5*q,34*q,40*q],fill=255,width=d)     # Bogen durch das Zeichen: nicht anfassen
    D.text((45*q,41.5*q),dynamik.text(schrift,'p'),font=F,fill=255,anchor='ls');D.line([46.2*q,41*q,52*q,40*q],fill=255,width=d);D.line([46.2*q,41*q,52*q,42*q],fill=255,width=d)  # Gabel beruehrt
    return cv2.GaussianBlur(np.asarray(B,np.float32)/255,(0,0),.7),li,d,soll,float(q)
def pruefe(q,schrift,rau=False):
    O,li,d,soll,q=seite(q,schrift)
    if rau:                                                          # grober Scan: Rauschen im Rand, blasser Druck
        r=np.random.RandomState(1);n=cv2.GaussianBlur(r.randn(*O.shape).astype(np.float32),(0,0),max(.8,.05*q));O=np.clip(((O+n/n.std()*.18)>.5)*.75,0,1).astype(np.float32);O=cv2.GaussianBlur(O,(0,0),.7)
    t=time.time();G=dynamik.finde(O,q,li,d/q);t=time.time()-t;offen=list(soll);falsch=[]
    for g in G:
        cx=np.vstack(dynamik.formen(g))[:,0].min()
        w=next((s for s in offen if s[0]==g['art'] and abs(s[1]-cx)<1.5*q and abs(s[2]-g['y'])<.5*q),None)
        if w:offen.remove(w)
        else:falsch.append((g['art'],round(g['x']/q,1),round(g['y']/q,1),round(g['guete'],2)))
    print(schrift,int(q),'rau' if rau else '','gefunden',len(soll)-len(offen),'von',len(soll),'fehlt',[(a,int(x/q),int(y/q)) for a,x,y in offen],'falsch',falsch,round(t,1),'s')
    return len(offen),len(falsch),G,O,q
def test_dynamik():
    for q,s in((24,'Leland'),(14,'Bravura'),(30,'FinaleMaestro')):
        fehlt,falsch,G,O,q_=pruefe(q,s);assert falsch==0 and fehlt<=1
        for g in G:
            m=dynamik.maske(g,q_,O.shape);assert O[m].sum()>0 and len(dynamik.formen(g))>=1
        assert pruefe(q,s,True)[1]==0
if __name__=='__main__':test_dynamik();print('ok')
