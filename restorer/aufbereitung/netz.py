"""kleines Faltnetz in reinem numpy: 2x32x32 (Tinte, Notenlinien) -> [Wert hohl, Wert voll]"""
import numpy as np
def init(r):
    f=lambda *s,n:(r.standard_normal(s)*np.sqrt(2/n)).astype(np.float32)
    return [f(50,12,n=50),np.zeros(12,np.float32),f(108,24,n=108),np.zeros(24,np.float32),f(864,48,n=864),np.zeros(48,np.float32),f(48,2,n=48),np.zeros(2,np.float32)]
def _idx(g,k,s):
    n=(g-k)//s+1;o=np.arange(n)*s;return (o[:,None,None,None]+np.arange(k)[None,None,:,None])*g+(o[None,:,None,None]+np.arange(k)[None,None,None,:]),n
I1,n1=_idx(32,5,2);I1=I1.reshape(n1*n1,25)                   # 14x14
I2,n2=_idx(14,3,2);I2=I2.reshape(n2*n2,9)                    # 6x6
def vor(W,x,lernen=False):
    B=len(x);a=x.reshape(B,2,1024)[:,:,I1].transpose(0,2,1,3).reshape(B,196,50);z1=a@W[0]+W[1];h1=np.maximum(z1,.05*z1)
    b=h1[:,I2].reshape(B,36,108);z2=b@W[2]+W[3];h2=np.maximum(z2,.05*z2);c=h2.reshape(B,864);z3=c@W[4]+W[5];h3=np.maximum(z3,.05*z3);o=h3@W[6]+W[7]
    return (o,(a,z1,b,z2,c,z3,h3)) if lernen else o
def zurueck(W,c_,go):
    a,z1,b,z2,c,z3,h3=c_;B=len(a);g=[None]*8;g[6]=h3.T@go;g[7]=go.sum(0);d=(go@W[6].T)*np.where(z3>0,1,.05);g[4]=c.T@d;g[5]=d.sum(0)
    d2=(d@W[4].T).reshape(B,36,24)*np.where(z2>0,1,.05);g[2]=b.reshape(-1,108).T@d2.reshape(-1,24);g[3]=d2.sum((0,1))
    db=(d2@W[2].T).reshape(B,36,9,12);d1=np.zeros((B,196,12),np.float32)
    for j in range(9):d1[:,I2[:,j]]+=db[:,:,j]
    d1*=np.where(z1>0,1,.05);g[0]=a.reshape(-1,50).T@d1.reshape(-1,12);g[1]=d1.sum((0,1));return g
