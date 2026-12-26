"""Blick auf die Faehnchen der fuenf Schriften: Lage zum Bezugspunkt (Kreuz), in q."""
import os,cv2,numpy as np
from PIL import Image,ImageDraw,ImageFont
HIER=os.path.dirname(os.path.abspath(__file__));ORT=os.path.join(HIER,'..','..','..','restorer','aufbereitung','schriften')
T=60;Z=[]
for s in('Bravura','Leland','FinaleMaestro','MScore','Gootville'):
    F=ImageFont.truetype(os.path.join(ORT,s+'.otf'),4*T);R=[]
    for c in range(0xE240,0xE246):
        B=Image.new('L',(3*T,9*T),0);ImageDraw.Draw(B).text((T,int(4.5*T)),chr(c),font=F,fill=255,anchor='ls');a=255-np.asarray(B);a=cv2.cvtColor(a,8)
        cv2.drawMarker(a,(T,int(4.5*T)),(0,0,255),0,14,1);R.append(a);x0,y0,x1,y1=F.getbbox(chr(c),anchor='ls');A=np.asarray(B)[:,T:T+int(.12*T)];y=np.flatnonzero(A.max(1)>128)
        print(s,hex(c),'box',[round(v/T,2) for v in(x0,y0,x1,y1)],'saum',[round((v-4.5*T)/T,2) for v in(y[0],y[-1])] if len(y) else None)
    Z.append(np.hstack(R))
cv2.imwrite(os.path.join(HIER,'glyphen.png'),np.vstack(Z))
