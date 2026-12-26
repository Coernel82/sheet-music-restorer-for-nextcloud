"""Kuenstliche Seite: Pausen in verschiedenen Hoehen, daneben alles, was ihnen aehnlich sieht (Faehnchen, 7, 3, Vorzeichen)."""
import sys,os,time,cv2,numpy as np
from PIL import Image,ImageDraw,ImageFont
HIER=os.path.dirname(os.path.abspath(__file__));sys.path.insert(0,HIER)
import pausen
def seite(q=24,schrift='Leland'):
    B=Image.new('L',(52*q,30*q),0);D=ImageDraw.Draw(B);F=ImageFont.truetype(os.path.join(pausen.ORT,schrift+'.otf'),4*q);T=ImageFont.truetype(os.path.join(pausen.ORT,'Edwin-Roman.otf'),int(2.2*q));d=max(2,int(round(.12*q)));li=[]
    for o in(6*q,19*q):
        ys=[float(o+i*q) for i in range(5)];li.append((2*q,50*q,ys,float(q)))
        for y in ys:D.rectangle([2*q,y-d/2,50*q,y+d/2-1],fill=255)
    def z(code,x,y):D.text((x*q,y),chr(code),font=F,fill=255,anchor='ls')
    soll=[]
    for i,(art,x,k) in enumerate([('viertel',5,0),('achtel',9,0),('sechzehntel',13,0),('zweiunddreissigstel',17,0),('achtel',21,2),('achtel',25,-4),('viertel',29,-1),('sechzehntel',33,3)]):
        for j,l in enumerate(li):
            y=l[2][2]+k*q;z(pausen.ZEICHEN[art],x+j,y);soll.append((art,(x+j)*q,y))
    y=li[0][2][2]
    # Stoerer: Faehnchennote, 16tel-Note, Kreuz, Aufloesung, b, Akkordziffern, Text, ganze Pause
    for c,x in((0xE262,37),(0xE261,39),(0xE260,41),(0xE4E3,43)):z(c,x,y)
    for code,x in((0xE241,45),(0xE243,48)):
        yy=li[0][2][3]+q/2;z(0xE0A4,x,yy);D.rectangle([x*q+1.18*q-d,yy-3.5*q,x*q+1.18*q,yy],fill=255);z(code,x+1.18-d/q,yy-3.5*q)
    for t,x,yy in(('C7',8,3.4),('G7',20,3.4),('3',28,3.6),('77',36,3.4),('17.',44,11.5)):D.text((x*q,yy*q),t,font=T,fill=255,anchor='ls')
    return cv2.GaussianBlur(np.asarray(B,np.float32)/255,(0,0),.7),li,d,soll,float(q)
def pruefe(q,schrift):
    O,li,d,soll,q=seite(q,schrift);t=time.time();G=pausen.finde(O,q,li,d/q);t=time.time()-t
    offen=list(soll);falsch=[]
    for g in G:
        w=next((s for s in offen if s[0]==g['art'] and abs(s[1]-g['x'])<.5*q and abs(s[2]-g['y'])<.3*q),None)
        if w:offen.remove(w)
        else:falsch.append((g['art'],round(g['x']/q,1),round(g['y']/q,1),round(g['guete'],2)))
    print(schrift,int(q),'gefunden',len(soll)-len(offen),'von',len(soll),'fehlt',[(a,int(x/q),int(y/q)) for a,x,y in offen],'falsch',falsch,round(t,1),'s')
    return len(offen),len(falsch),G,O,q
def test_pausen():
    for q,s in((24,'Leland'),(14,'Bravura'),(30,'MScore')):
        fehlt,falsch,G,O,q_=pruefe(q,s);assert falsch==0 and fehlt<=2
        for g in G:
            m=pausen.maske(g,q_,O.shape);assert O[m].sum()>0 and len(pausen.formen(g))>=1
def test_notenkopf_ist_keine_pause():
    """ein Kopf deckt den Kopf der Achtelpause; ohne gedruckten Strich darunter ist es keine"""
    O,li,d,soll,q=seite(24,'Leland');z=next(g for g in pausen.finde(O,q,li,d/q) if g['art']=='achtel')
    A=np.vstack(pausen.formen(z));ya,yb=A[:,1].min(),A[:,1].max();V=O.copy();V[int(ya+.45*(yb-ya)):int(yb)+3,int(A[:,0].min())-3:int(A[:,0].max())+4]=0
    assert z['teil']>.8 and pausen.pruefe(V,z,li,d/q)['teil']<.2
if __name__=='__main__':test_notenkopf_ist_keine_pause();test_pausen();print('ok')
