import unittest,numpy as np,cv2
import hohl
Q=22.
def bild():return np.zeros((200,500),np.float32)
def strich(b,x0,x1,f,d):
    for x in range(x0,x1):
        t=d(x);m=f(x);b[int(round(m-t/2)):int(round(m+t/2)),x]=1
def punkte(b,x0,x1,o,u):
    X=[];Y=[];T=[]
    for x in range(x0,x1):
        z=np.flatnonzero(b[o:u,x]>.4)
        if len(z):X.append(x);Y.append(o+z.mean());T.append(len(z))
    return np.array(X,float),np.array(Y),np.array(T,float)
class Zweiter(unittest.TestCase):
    def test_balken_mit_haltebogen(self):
        b=bild();strich(b,100,180,lambda x:100,lambda x:7);strich(b,100,180,lambda x:116,lambda x:7);strich(b,195,255,lambda x:100-.006*(x-170)**2/2,lambda x:4)
        self.assertTrue(hohl.zweiter_balken(b,*punkte(b,100,255,60,108),Q))
    def test_schraeg(self):
        b=bild();strich(b,100,180,lambda x:100+.1*(x-100),lambda x:7);strich(b,100,180,lambda x:84+.1*(x-100),lambda x:7)
        x,y,t=punkte(b,100,180,0,200);x=np.arange(100,180.);self.assertTrue(hohl.zweiter_balken(b,x,100+.1*(x-100),np.full(80,7.),Q))
    def test_bogen_neben_balken(self):
        b=bild();strich(b,100,220,lambda x:120,lambda x:9);f=lambda x:104-22*np.sin(np.pi*(x-100)/120);strich(b,100,220,f,lambda x:2+5*np.sin(np.pi*(x-100)/120))
        self.assertFalse(hohl.zweiter_balken(b,*punkte(b,100,220,60,110),Q))
    def test_flacher_bogen_parallel(self):
        b=bild();strich(b,100,260,lambda x:120,lambda x:9);strich(b,100,260,lambda x:104-4*np.sin(np.pi*(x-100)/160),lambda x:2+5*np.sin(np.pi*(x-100)/160)**.6)
        self.assertFalse(hohl.zweiter_balken(b,*punkte(b,100,260,60,113),Q))
    def test_bogen_allein(self):
        b=bild();strich(b,100,220,lambda x:104-20*np.sin(np.pi*(x-100)/120),lambda x:6)
        self.assertFalse(hohl.zweiter_balken(b,*punkte(b,100,220,60,115),Q))
if __name__=='__main__':unittest.main()
