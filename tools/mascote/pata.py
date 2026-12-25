"""Arte da pata erguida do mascote V2 (não faz parte do programa). Rode depois do gatinho.py, uma vez só.

palma.webp: a patinha vista por baixo, com as almofadinhas. bracos.webp: máscaras felpudas do antebraço (R) e das patas
(G e B). tronco.webp: fecha a barriga até o chão e completa as patas de trás, que as da frente escondiam.
Precisa de numpy, opencv-python e Pillow."""
import os
from pathlib import Path
import math, random
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFilter
SA=V=str(Path(__file__).resolve().parents[2]/'assets/overlay/mascote/v2')+'/'
random.seed(4); np.random.seed(4)
sm=lambda a,b,x: (lambda t:t*t*(3-2*t))(np.clip((x-a)/(b-a),0,1))
# ------------------------------------------------------------------ palma
K=8; PW,PH=112,116; W,H=PW*K,PH*K
yy,xx=np.mgrid[0:H,0:W].astype(np.float32)/K
def elipse(cx,cy,rx,ry,g=0): c,s=math.cos(g),math.sin(g); u=(xx-cx)*c+(yy-cy)*s; v=-(xx-cx)*s+(yy-cy)*c; return 1-np.hypot(u/rx,v/ry)       # >0 dentro (unidade: raio)
def uni(fs,k=.10):                                                # junção macia
    r=fs[0]
    for f in fs[1:]: h=np.clip(.5+.5*(r-f)/k,0,1); r=f*(1-h)+r*h+k*h*(1-h)
    return r
dedos=[(24,46,15.5,17,-.30),(43,30,16,18.5,-.10),(69,30,16,18.5,.10),(88,46,15.5,17,.30)]
corpo=uni([elipse(56,72,40,36),elipse(56,92,30,26)]+[elipse(*d) for d in dedos],.10)
forma=np.clip(corpo*40+.5,0,1)                                      # contorno liso
im=Image.fromarray((forma*255).astype(np.uint8)); d=ImageDraw.Draw(im)
cont=max(cv2.findContours((forma>.5).astype(np.uint8),cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_NONE)[0],key=len)[:,0,:].astype(float)
def fios(d,pts,comp,larg,cor,passo,vies=(0,0),aberto=.5):
    n=len(pts)
    for i in range(0,n,passo):
        a=pts[(i-6)%n]; b=pts[(i+6)%n]; p=pts[i]; t=np.array([b[0]-a[0],b[1]-a[1]]); t/=np.hypot(*t)+1e-6; nrm=np.array([t[1],-t[0]])*FORA
        L=comp*random.uniform(.45,1.1)*K; dr=nrm*random.uniform(.55,.9)+t*random.uniform(-aberto,aberto)+np.array(vies); dr/=np.hypot(*dr); w=larg*K*random.uniform(.6,1)
        q=p-nrm*1.5*K; d.polygon([tuple(q-t*w),tuple(q+t*w),tuple(p+dr*L)],fill=cor)
area=0.5*np.sum(cont[:,0]*np.roll(cont[:,1],-1)-np.roll(cont[:,0],-1)*cont[:,1]); FORA=1 if area>0 else -1
fios(d,cont,3.2,.9,255,5)
alfa=np.asarray(im.filter(ImageFilter.GaussianBlur(K*.28)),np.float32)/255
base=np.zeros((H,W,3),np.float32)+np.array([54,54,56],np.float32)
luz=sm(-.05,.55,corpo)*.55+.62; luz*=1.10-.0030*(yy-20); base*=luz[...,None]
pel=Image.fromarray(np.clip(base,0,255).astype(np.uint8)); dp=ImageDraw.Draw(pel,'RGBA')
for _ in range(5200):                                             # pelo: abre do meio para fora
    x,y=random.uniform(6,106),random.uniform(6,114); ang=math.atan2(y-70,x-56)+random.uniform(-.45,.45); L=random.uniform(3,7.5); c=random.choice([(18,18,20,95),(26,26,28,90),(74,73,79,70),(92,91,98,52),(112,110,118,30)])
    x2,y2=x+math.cos(ang)*L,y+math.sin(ang)*L; dp.line([(x*K,y*K),((x+x2)/2*K+random.uniform(-3,3),(y+y2)/2*K),(x2*K,y2*K)],fill=c,width=random.choice([2,3,4]))
cor=np.asarray(pel.filter(ImageFilter.GaussianBlur(K*.10)),np.float32)
# vãos entre os dedos
for (x0,y0,x1,y1) in [(33,30,37,55),(56,20,56,47),(79,30,75,55)]:
    m=Image.new('L',(W,H)); ImageDraw.Draw(m).line([(x0*K,y0*K),(x1*K,y1*K)],fill=255,width=int(2.6*K)); m=np.asarray(m.filter(ImageFilter.GaussianBlur(K*1.3)),np.float32)/255; cor*=(1-.85*m)[...,None]
borda=1-sm(.0,.16,corpo); cor*=(1-.45*borda)[...,None]
# almofadinhas
alm=[(25.5,49,7.3,9.4,-.34),(44,34,7.8,10.2,-.10),(68,34,7.8,10.2,.10),(86.5,49,7.3,9.4,.34)]
def almofada(campo,cx,cy,ry):
    global cor
    a=np.clip(campo*60+.5,0,1); funda=np.clip(sm(-.34,.02,campo),0,1)
    cor*=(1-.62*funda)[...,None]                                    # o pelo afunda em volta
    t=np.clip((yy-(cy-ry))/(2*ry),0,1); rosa=np.stack([np.interp(t,[0,.45,1],v) for v in ([222,200,148],[142,113,74],[126,99,70])],-1).astype(np.float32)
    rosa*=(.80+.20*sm(0,.30,campo))[...,None]; rosa+=cv2.GaussianBlur(np.random.randn(H,W).astype(np.float32),(0,0),K*.35)[...,None]*14
    br=np.exp(-(((xx-(cx-ry*.22))/(ry*.42))**2+((yy-(cy-ry*.42))/(ry*.26))**2)); rosa+=(br*54)[...,None]
    cor=cor*(1-a[...,None])+rosa*a[...,None]
for c in alm: almofada(elipse(*c),c[0],c[1],c[3])
almofada(uni([elipse(56,69,15,12),elipse(43,79,11,9.5,.35),elipse(69,79,11,9.5,-.35),elipse(56,80,14,9)],.16),56,74,15)
pel=Image.fromarray(np.clip(cor,0,255).astype(np.uint8)); dp=ImageDraw.Draw(pel,'RGBA')
def franja(cx,cy,rx,ry,g,n,L0):
    for k in range(n):
        a=2*math.pi*k/n+random.uniform(-.08,.08); c,s=math.cos(g),math.sin(g); e=1.13; u,v=math.cos(a)*rx*e,math.sin(a)*ry*e; x,y=cx+u*c-v*s,cy+u*s+v*c; an=math.atan2(cy-y,cx-x)+random.choice([-1,1])*random.uniform(.5,1.35); L=random.uniform(.5,1)*L0
        dp.line([(x*K,y*K),((x+math.cos(an)*L)*K,(y+math.sin(an)*L)*K)],fill=random.choice([(24,23,25,110),(40,39,42,100),(66,64,70,70)]),width=random.choice([3,4,5]))
for c in alm: franja(*c,46,2.9)
franja(56,75,25,17,0,96,3.4)
cor=np.asarray(pel.filter(ImageFilter.GaussianBlur(K*.09)),np.float32)
alfa*=1-sm(100,114,yy)                                            # embaixo some dentro do braço
out=np.dstack([np.clip(cor,0,255),alfa*255]).astype(np.uint8); P=Image.fromarray(out,'RGBA')
pre=np.asarray(P,np.float32); pre[...,:3]*=pre[...,3:]/255; pre=cv2.resize(pre,(280,290),interpolation=cv2.INTER_AREA); pre[...,:3]/=np.maximum(pre[...,3:],1)/255
Image.fromarray(np.clip(pre,0,255).astype(np.uint8),'RGBA').save(SA+'palma.webp',quality=92,alpha_quality=100,method=6)
# ------------------------------------------------------------------ máscaras: R = antebraço (cotovelo redondo), G = pata (some no punho)
LW,LH=860,1010; Q=4; perna=np.asarray(Image.open(V+'pernas.webp').convert('RGB'),np.float32)/255
R=Image.new('L',(LW*Q,LH*Q)); d=ImageDraw.Draw(R); 
def faixa(pts):                                                   # [(y, x esquerda, x direita)]
    ys=np.linspace(pts[0][0],pts[-1][0],160); a=np.array(pts); return ys,np.interp(ys,a[:,0],a[:,1]),np.interp(ys,a[:,0],a[:,2])
for pts in ([(804,316,318),(808,300,334),(816,286,349),(828,276,359),(842,271,364),(860,273,365),(880,279,364),(905,288,363),(930,292,362),(948,294,360)],[(804,426,428),(808,410,444),(816,395,459),(828,385,470),(842,379,475),(860,377,473),(880,375,467),(905,374,460),(930,374,457),(948,376,455)]):
    ys,e,dd=faixa(pts); K=Q; c=np.concatenate([np.stack([e,ys],1),np.stack([dd,ys],1)[::-1]])*Q; d.polygon([tuple(p) for p in c],fill=255)
    dens=[]; 
    for i in range(len(c)): a,b=c[i],c[(i+1)%len(c)]; n=max(1,int(np.hypot(*(b-a)))); dens+= [a+(b-a)*t/n for t in range(n)]
    dens=np.array(dens); ar=0.5*np.sum(dens[:,0]*np.roll(dens[:,1],-1)-np.roll(dens[:,0],-1)*dens[:,1]); FORA=1 if ar>0 else -1
    fios(d,dens,4.2,1.1,255,6,vies=(0,.5),aberto=.35)
R=np.asarray(R.filter(ImageFilter.GaussianBlur(1.2)).resize((LW,LH),Image.LANCZOS),np.float32)/255
y=np.mgrid[0:LH,0:LW][0]; R=R*(1-sm(934,946,y))
punho=sm(916,936,y); xg=np.mgrid[0:LH,0:LW][1]; canto=lambda y0,y1:np.clip(np.abs((y-(y0+y1)/2)/((y1-y0)/2)),0,1)**3.2   # entre as duas patas o desenho é reto: arredonda
GE=perna[...,0]*punho*(1-sm(-1,1,xg-(361.5-13*canto(934,986)))); GD=perna[...,1]*punho*sm(-1,1,xg-(362.5+13*canto(934,990))); oval=lambda cx,cy,rx,ry:np.clip((1-(np.abs((xg-cx)/rx)**2.8+np.abs((y-cy)/ry)**2.8)**(1/2.8))*16+.5,0,1); GE*=np.where(y<950,oval(322,956,44,40),1); GD*=np.where(y<950,oval(410,958,53,41),1); R[:120,:120]=1          # o canto cheio serve para a palma
Image.fromarray((np.dstack([R,GE,GD])*255).round().astype(np.uint8)).save(SA+'bracos.webp',lossless=True,method=6)
# ------------------------------------------------------------------ barriga: o vão entre as patas de trás fecha até perto do chão
t=np.asarray(Image.open(V+'tronco.webp').convert('RGBA'),np.float32).copy(); x=np.mgrid[0:LH,0:LW][1]
novo=t.copy(); ref=t[880:935,270:475]; h=976-930
M=Image.new('L',(LW*Q,LH*Q)); d=ImageDraw.Draw(M); topo=[(262,926),(482,926)]; px=482.; base=[]
arco_=lambda q:970-5*((q-372)/95.)**2
while px>262: L=random.uniform(1.5,6); w=random.uniform(7,17); base+=[(px,arco_(px)-2),(px-w*random.uniform(.3,.7),arco_(px)+L*.6)]; px-=w
d.polygon([(a*Q,b*Q) for a,b in topo+base],fill=255); mask=np.asarray(M.filter(ImageFilter.GaussianBlur(4.4)).resize((LW,LH),Image.LANCZOS),np.float32)/255*sm(926,934,y)
src=np.zeros((LH,LW,3),np.float32)+np.array([12,12,13]); esp=t[930-(np.clip(y,930,976)-930)-2,x][...,:3]; src=esp*.75
a0=t[...,3:]/255; a1=np.maximum(a0,mask[...,None]); novo[...,:3]=t[...,:3]*a0+src*(1-a0); novo[...,3:]=a1*255
# as patas de trás estavam cortadas onde as da frente cobriam: completa com os dedos da própria pata da frente
C0=np.asarray(Image.open(V+'corpo.webp').convert('RGBA'),np.float32); pn=np.asarray(Image.open(SA+'bracos.webp').convert('RGB'),np.float32)/255
for (x0,x1,ch,ddx,ddy,corta,eli) in ((322,364,1,-58,-12,(268,1),(278,951,27,25)),(360,414,2,62,-12,(472,-1),(463,951,28,26))):
    a=np.zeros((LH,LW,1),np.float32); a[934:990,x0:x1,0]=np.minimum(pn[934:990,x0:x1,ch],C0[934:990,x0:x1,3]/255)*(sm(934,942,y[934:990,x0:x1])); cc=C0[...,:3]*a
    a=np.roll(a,(ddy,ddx),(0,1)); cc=np.roll(cc,(ddy,ddx),(0,1))*.80; lado=np.clip((x-corta[0])*corta[1]/3+.5,0,1)[...,None]; lado*=np.clip((1-np.hypot((x-eli[0])/eli[2],(y-eli[1])/eli[3]))*12+.5,0,1)[...,None]; a*=lado; cc*=lado
    pe=(t[...,3:]/255)*(sm(918,926,y)*((1-sm(272,281,x)) if ch==1 else sm(458,468,x)))[...,None]   # o que já era pata de trás fica por cima
    na=novo[...,3:]/255; novo[...,:3]=np.where(na+a>0,cc*(1-pe)+novo[...,:3]*(1-a*(1-pe)),0); novo[...,3:]=np.maximum(na,a)*255
n,lb,st,_=cv2.connectedComponentsWithStats((novo[...,3]>20).astype(np.uint8)); novo[(lb!=1+np.argmax(st[1:,4]))&(novo[...,3]>0)&(y>940)]*=np.array([1,1,1,0])          # e some o cisco solto
Image.fromarray(np.clip(novo,0,255).astype(np.uint8),'RGBA').save(SA+'tronco.webp',quality=92,alpha_quality=100,method=6)
for n in ('palma','bracos','tronco'): print(n,os.path.getsize(SA+n+'.webp')//1024,'KB')
