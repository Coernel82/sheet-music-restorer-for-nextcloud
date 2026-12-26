"""Staubpunkte: winzige Flecken, auf deren Hoehe ueber die ganze Blattbreite nichts Groesseres steht (Rand, leere Streifen zwischen den Systemen).
Punkte neben Noten, Text, Linien und Seitenzahlen teilen sich ihre Hoehe immer mit groesseren Zeichen und bleiben; ebenso gleichmaessige Punkt- und Strichreihen
und Haeufchen vieler Kruemel (zerfallene blasse Schrift)."""
import cv2,numpy as np
GROSS=.55;ABSTAND=1.5;HAUFEN=.8;VERRAUSCHT=200                                                # in Notenlinienabstaenden
def maske(V,q):
    """V = Schwaerzung 0..1 -> (Maske der Staubflecken, Anzahl)"""
    m=(V>.12).astype(np.uint8);n,l,st,ce=cv2.connectedComponentsWithStats(m,connectivity=8);S=st[1:]
    if n<2:return np.zeros(V.shape,bool),0
    klein=(S[:,2]<GROSS*q)&(S[:,3]<GROSS*q);H=V.shape[0];belegt=np.zeros(H+1,int)
    W=V.shape[1];rand=(S[:,2]<q)&((S[:,0]<.015*W)|(S[:,0]+S[:,2]>.985*W))                  # Streifen der Blattkante sagen nichts ueber den Inhalt der Zeile
    gr=~klein&~rand;mitte=gr&(S[:,2]<q)&(S[:,3]<q);G=S[gr]           # ein einzelner Kruemel von Buchstabengroesse ist noch keine Textzeile: er braucht einen Nachbarn
    for i in np.flatnonzero(mitte):
        x,y,w,h=S[i,:4];gr[i]=((G[:,0]<x+w+3*q)&(G[:,0]+G[:,2]>x-3*q)&(G[:,1]<y+h+q)&(G[:,1]+G[:,3]>y-q)).sum()>1
    for y,h in S[gr][:,[1,3]]:belegt[y]+=1;belegt[y+h]-=1
    belegt=np.cumsum(belegt)[:H]>0;k=int(ABSTAND*q);frei=np.convolve(belegt,np.ones(2*k+1),'same')==0 if H>2*k+1 else np.zeros(H,bool)
    K=[i for i in np.flatnonzero(klein) if frei[S[i,1]:S[i,1]+S[i,3]].all()];weg=[]
    if not K:return np.zeros(V.shape,bool),0
    u=int((1. if len(K)<=VERRAUSCHT else .35)*q)|1;N2,l2,s2,_=cv2.connectedComponentsWithStats(cv2.dilate(m,np.ones((u,u),np.uint8)),connectivity=8)          # nahe beieinander liegende Flecken gelten als ein Zeichen
    ein=[l2[int(ce[i+1,1]),int(ce[i+1,0])] for i in K];K=[i for i,g in zip(K,ein) if g and max(s2[g,2],s2[g,3])-u<HAUFEN*q]
    C=ce[1:];mass=np.maximum(S[:,2],S[:,3]).astype(float)
    for i in K:                                                      # Reihe gleich grosser Zeichen auf einer Hoehe: Fuehrungspunkte, Trennlinie
        r=[j for j in K if abs(C[j,1]-C[i,1])<.12*q and .65<mass[j]/mass[i]<1.55]
        g=np.diff(np.sort(C[r,0])) if len(r)>3 else np.zeros(0)       # nur bei gleichmaessigen Abstaenden ist es eine Reihe, sonst Zufall
        if len(r)<4 or mass[i]<.12*q or (np.abs(g-np.median(g))<.25*np.median(g)).mean()<.6:weg.append(i+1)
    w=np.zeros(n,bool);w[weg]=True;M=w[l];return (cv2.dilate(M.astype(np.uint8),np.ones((3,3),np.uint8))>0)&~((m>0)&~M),len(weg)
