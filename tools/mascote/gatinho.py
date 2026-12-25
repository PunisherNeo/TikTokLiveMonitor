"""Peças do mascote V2, o gatinho articulado (não faz parte do programa).

Recorta o desenho original em partes que se movem (cabeça sem olhos nem boca, tronco sem as patas da frente, rabo,
patas, íris, pupilas, branco e moldura dos olhos) e grava em assets/overlay/mascote/v2. No fim mostra as medidas dos
olhos, que ficam em EYES, em services/mascot_rig.py. Precisa de numpy, opencv-python e Pillow.
Tela de repouso: 860 x 1010, com o gato em (130, 240)."""
import json
import math
import cv2,numpy as np
from PIL import Image
from caras import *
SA=SAIDA/'v2'; SA.mkdir(exist_ok=True)
def sv(n,f,q=92):
    a=f[...,3:]; r=f.copy(); r[...,:3]/=np.maximum(a,.004); Image.fromarray((r.clip(0,1)*255).round().astype(np.uint8)).save(SA/f'{n}.webp',quality=q,method=6)
def poli(p,b=1.0,suave=True):
    q=curva(p,True,12) if suave else np.asarray(p,float); m=np.zeros((LH,LW),np.uint8); cv2.fillPoly(m,[((q+[OX,OY])*16).round().astype(np.int32)],255,cv2.LINE_AA,4); m=m.astype(np.float32)/255
    return cv2.GaussianBlur(m,(0,0),b) if b else m
# ---- cabeça sem olhos nem boca
r=Rosto(0); r.fechado(0); r.fechado(1); CABV=r.pronto(); sv('cabeca',CABV)
# ---- pernas da frente (coordenadas do gato = recorte/3 + (60,400))
P=lambda L:[(x/3+60,y/3+400) for x,y in L]
PE=P([(300,380),(210,520),(222,640),(262,745),(296,850),(292,905),(278,950),(284,1000),(330,1032),(400,1036),(475,1032),(516,1000),(520,940),(524,880),(534,760),(534,660),(528,590),(470,500),(400,400)])
PD=P([(700,380),(610,500),(560,600),(548,680),(546,780),(536,880),(520,940),(520,1000),(560,1036),(640,1050),(720,1046),(780,1020),(800,970),(792,905),(806,830),(835,740),(866,660),(890,580),(905,500),(850,400)])
mE,mD=poli(PE,.8),poli(PD,.8)
# a parte de cima da perna se dissolve no peito
topo=lambda y0,y1:ss(y0,y1,Yc)
n=cv2.resize(np.random.default_rng(5).normal(size=(LH//5,LW//4)).astype(np.float32),(LW,LH),interpolation=cv2.INTER_CUBIC)*5
mE*=ss(535,590,Yc+n); mD*=ss(535,590,Yc+n)
# ---- pescoço: o pelo do peito espelhado, para aparecer quando a cabeça sobe
yc=458; my=np.where(Yc<yc,yc+(yc-Yc)*.55,Yc)+OY-.5; mx=370+(Xc+OX-.5-370)*(1+np.clip(yc-Yc,0,120)*.0004)
esp=cv2.remap(CORPO,mx.astype(np.float32),my.astype(np.float32),cv2.INTER_CUBIC).clip(0,1); esp[...,:3]*=(1-.55*ss(452,412,Yc))[...,None]
esp*=ss(345,352,Yc)[...,None]; w=ss(446,460,Yc)[...,None]; CORPO=CORPO*w+esp*(1-w)
# ---- tronco sem as pernas da frente: pelo escuro por trás
tr=CORPO.copy(); buraco=np.maximum(poli(PE,0),poli(PD,0)); buraco=cv2.dilate(buraco,np.ones((5,5),np.uint8))*ss(560,600,Yc)
ys,xs=np.mgrid[0:LH,0:LW].astype(np.float32)
font2=cv2.remap(CORPO,(OX+352+(np.abs(((xs-OX)%160)-80))*.55).astype(np.float32),np.clip(OY+590+(ys-OY-590)*.62,0,LH-1).astype(np.float32),cv2.INTER_LINEAR)
fur=font2[...,:3]/np.maximum(font2[...,3:],.05)
esc=(.42-.20*ss(600,740,Yc))[...,None]
base=np.concatenate([fur*esc,np.ones((LH,LW,1),np.float32)],2)
t=Tela(110,680,380,750); g=np.random.default_rng(4)
arcoB=lambda x:717-11*np.clip(1-((x-238)/95)**2,0,1)
t.over(np.ones(3,np.float32),ss(3,1,t.Y-arcoB(t.X))); t.over(np.ones(3,np.float32),t.tufos([(x,float(arcoB(x))-5+g.normal(0,1.5),math.pi/2-(x-238)/110*.5+g.normal(0,.22),g.uniform(9,19),g.uniform(7,11),g.normal(0,.45)) for x in np.concatenate([g.uniform(135,365,70),np.linspace(140,360,34)])]))
al=t.final()[...,3]; al=np.where(Yc<690,1,al)[...,None]; base*=al
tr=tr*(1-buraco[...,None])+base*buraco[...,None]
sv('tronco',tr); sv('corpo',CORPO); sv('rabo',RABO)
m=np.zeros((LH,LW,4),np.float32); m[...,0]=mE; m[...,1]=mD; m[...,3]=1; Image.fromarray((m*255).round().astype(np.uint8)[...,:3]).save(SA/'pernas.webp',lossless=True,method=6)
# ================================================================ olhos, com os pixels do desenho original
g=GATO[OY:OY+760,OX:OX+601,:3].copy()                               # coordenadas do gato
OL=[dict(cx=164.0,cy=277.2,r=43.4,px=164.6,py=279.0,prx=30.4,pry=32.6,bx=(96,206),by=(222,334),s=1),
    dict(cx=320.6,cy=288.6,r=42.8,px=320.4,py=288.6,prx=29.8,pry=32.0,bx=(277,390),by=(236,346),s=-1)]
def pega(x,y,im=None): return cv2.remap(g if im is None else im,np.asarray(x,np.float32)-.5,np.asarray(y,np.float32)-.5,cv2.INTER_CUBIC).clip(0,1)
formas=[]; polar=[]
for k,o in enumerate(OL):
    x0,x1=o['bx']; y0,y1=o['by']; p=g[y0:y1,x0:x1]; sat=p.max(2)-p.min(2); lum=p.mean(2)
    m=((sat>.075)|(lum>.42)).astype(np.uint8); m=cv2.morphologyEx(m,cv2.MORPH_OPEN,np.ones((2,2),np.uint8))
    n,lb,st,_=cv2.connectedComponentsWithStats(m); keep=np.zeros_like(m)
    for i in range(1,n):
        if st[i,4]>25: keep[lb==i]=1
    pts=np.argwhere(keep)[:,::-1].astype(np.int32); extra=np.array([[(300,607),(350,622),(395,655),(425,702),(441,760),(446,820),(445,880)],[(806,890),(808,835),(820,780),(846,730),(884,690),(930,666),(975,656)]][k],float); extra=np.stack([extra[:,0]/4+85,(extra[:,1]-499)/4+206],1)
    h=cv2.convexHull(np.concatenate([pts.astype(np.float32)+[x0+.5,y0+.5],extra]).astype(np.float32))[:,0,:].astype(float)
    c=h.mean(0); h=c+(h-c)*(1+1.1/np.linalg.norm(h-c,axis=1,keepdims=True))
    hh=np.concatenate([h,h[:1]]); L_ac=np.concatenate([[0],np.cumsum(np.linalg.norm(np.diff(hh,axis=0),axis=1))]); tt=np.linspace(0,L_ac[-1],400,endpoint=False); h=np.stack([np.interp(tt,L_ac,hh[:,c_]) for c_ in(0,1)],1)
    gk=np.exp(-np.linspace(-2.5,2.5,29)**2/2); gk/=gk.sum(); h=np.stack([np.convolve(np.concatenate([h[-14:,c_],h[:,c_],h[:14,c_]]),gk,'valid') for c_ in(0,1)],1)
    o['h']=h; xa,xb=h[:,0].min(),h[:,0].max(); ya,yb=h[:,1].min(),h[:,1].max(); ex,ey,rx,ry=(xa+xb)/2,(ya+yb)/2,(xb-xa)/2,(yb-ya)/2; T_,B_=[],[]
    for u in -np.cos(np.linspace(0,math.pi,65)):
        X=ex+u*rx*.99995; a,b=h,np.roll(h,-1,0); z=((a[:,0]-X)*(b[:,0]-X)<=0)&(a[:,0]!=b[:,0]); ys=(a[:,1]+(b[:,1]-a[:,1])*(X-a[:,0])/np.where(b[:,0]==a[:,0],1,b[:,0]-a[:,0]))[z]
        T_.append((ys.min()-ey)/ry); B_.append((ys.max()-ey)/ry)
    formas.append(dict(x=round(ex,2),y=round(ey,2),rx=round(rx,2),ry=round(ry,2),topo=[round(float(v),3) for v in T_],base=[round(float(v),3) for v in B_]))
    # íris em polar (720 ângulos x 48 raios de .70 a 1.04), com o que está visível dentro do olho
    an=np.linspace(-math.pi,math.pi,720,endpoint=False); rr=np.linspace(.735,1.035,48); A,Rr=np.meshgrid(an,rr); X=o['cx']+np.cos(A)*Rr*o['r']; Y=o['cy']+np.sin(A)*Rr*o['r']
    vis=np.array([[cv2.pointPolygonTest(h.astype(np.float32).reshape(-1,1,2),(float(a),float(b)),True)>1.6 for a,b in zip(l,q)] for l,q in zip(X[::6],Y[::6])]).all(0)
    if k==0: vis=vis&~((an>.35)&(an<1.25))                             # ali aparece um pedacinho do branco
    polar.append((pega(X,Y),vis))
def completa(k):                                                    # ângulos escondidos: o mesmo lado do outro olho; o que faltar, espelhado da esquerda para a direita
    esp=(1080-np.arange(720))%720; r=np.zeros_like(polar[0][0]); s=np.zeros(720,np.float32)
    def macio(v): z=v.astype(np.float32); d=cv2.distanceTransform(np.concatenate([v]*3).astype(np.uint8)[None].repeat(3,0),cv2.DIST_L2,5)[1][720:1440]; return ss(3,40,d)*z
    for im,v in((polar[k][0],polar[k][1]),(polar[k][0][:,esp],polar[k][1][esp]),(polar[1-k][0],polar[1-k][1]),(polar[1-k][0][:,esp],polar[1-k][1][esp])):
        p=macio(v)*(1-s); r+=im*p[None,:,None]; s+=p
    ok=s>.02; r=r/np.maximum(s,.02)[None,:,None]; i=np.arange(720)
    for c in range(3):
        for j in range(48): r[j,:,c]=np.interp(i,i[ok],r[j,ok,c],period=720)
    return r
N=256
for k,o in enumerate(OL):
    P=completa(k).astype(np.float32); y,x=np.mgrid[0:N,0:N].astype(np.float32); u,v=((x+.5)/N*2-1)*1.05,((y+.5)/N*2-1)*1.05; d=np.hypot(u,v); a=np.arctan2(v,u)
    ia=((a+math.pi)/(2*math.pi)*720)%720; ir=(d-.735)/.30*47
    PP=np.concatenate([P,P[:,:2]],1); im=cv2.remap(PP,ia,np.clip(ir,0,47).astype(np.float32),cv2.INTER_LINEAR)
    # por baixo da pupila (aparece quando ela encolhe): a cor junto da pupila continua para dentro, com fibras
    r0=1/np.sqrt((np.cos(an)/(o['prx']/o['r']))**2+(np.sin(an)/(o['pry']/o['r']))**2)+.080; ii=np.clip((r0-.735)/.30*47,0,40); q_=np.arange(720)
    dentro=np.mean([P[np.clip((ii+z).astype(int),0,47),q_] for z in range(0,7)],0).astype(np.float32); R0=cv2.remap(np.concatenate([r0,r0[:2]]).astype(np.float32)[None],ia,np.zeros_like(ia),cv2.INTER_LINEAR); dentro=cv2.GaussianBlur(np.concatenate([dentro]*3)[None],(0,0),7)[0][720:1440].astype(np.float32); D=cv2.remap(np.concatenate([dentro,dentro[:2]])[None],ia,np.zeros_like(ia),cv2.INTER_LINEAR)
    gg=np.random.default_rng(3); fb=sum(np.sin(a*gg.integers(18,90)+gg.uniform(0,6.3)+d*gg.uniform(-3,3))*gg.uniform(.3,1) for _ in range(40)); fb/=fb.std()
    ouro_=C('#c98a24')*(1-.45*ss(.3,-.9,v))[...,None]; D=mix(D,ouro_,.40*ss(.8,.35,d))*(1+.09*fb*ss(.05,.5,d))[...,None]
    im=mix(D,im,ss(0,.05,d-R0+.01)); al=ss(1.012,.985,d); im=im*ss(1.02,.955,d)[...,None]; im=im*(1-.92*np.exp(-((d-.985)/.024)**2))[...,None]; sv(f'iris{k}',np.concatenate([im*al[...,None],al[...,None]],2).astype(np.float32),96)
    # pupila original, sem o brilho branco
    X,Y=o['px']+u/1.05*1.06*o['prx'],o['py']+v/1.05*1.06*o['pry']; pp=pega(X,Y); q=np.hypot(u,v)/1.05*1.06
    br=(cv2.dilate((pp.min(2)>.13).astype(np.uint8),np.ones((23,23),np.uint8))>0)&(q<1.05); pp=cv2.inpaint((pp*255).astype(np.uint8),br.astype(np.uint8),9,cv2.INPAINT_TELEA).astype(np.float32)/255; pp=mix(pp,cv2.GaussianBlur(pp,(0,0),5),.5*br)
    esp=pp[:,::-1]; escond=np.array([[cv2.pointPolygonTest(o['h'].astype(np.float32).reshape(-1,1,2),(float(a_),float(b_)),True) for a_,b_ in zip(l,m_)] for l,m_ in zip(X[::4,::4],Y[::4,::4])],np.float32); escond=cv2.resize(escond,(N,N)); pp=mix(esp,pp,ss(1.,4.,escond))
    al=ss(1.0,.965,q); pp=pp*ss(1.03,.95,q)[...,None]; sv(f'pupila{k}',np.concatenate([pp*al[...,None],al[...,None]],2).astype(np.float32),96)
    # branco do olho: os pixels de verdade, continuando por baixo da íris
    x0,x1=int(formas[k]['x'])-64,int(formas[k]['x'])+64; y0,y1=int(formas[k]['y'])-64,int(formas[k]['y'])+64; pt=g[y0:y1,x0:x1].copy(); yy,xx=np.mgrid[y0:y1,x0:x1].astype(np.float32); xx+=.5; yy+=.5
    di=np.array([[cv2.pointPolygonTest(o['h'].astype(np.float32).reshape(-1,1,2),(float(a_),float(b_)),True) for a_,b_ in zip(l,m_)] for l,m_ in zip(xx,yy)],np.float32)
    bom=((di>3.2)&(np.hypot(xx-o['cx'],yy-o['cy'])>o['r']*1.05+1)&(pt.mean(2)>.36)&((xx-o['cx'])*o['s']<0)).astype(np.uint8); bom=cv2.morphologyEx(bom,cv2.MORPH_OPEN,np.ones((3,3),np.uint8))>0; W=bom.astype(np.float32); acc=pt*W[...,None]; res=acc.copy(); w=W.copy()
    for s_ in(3,6,12,24,40,90):
        w2=cv2.GaussianBlur(W,(0,0),s_); r2=cv2.GaussianBlur(acc,(0,0),s_)/np.maximum(w2,1e-5)[...,None]; t_=(w<.5)&(w2>(.02 if s_<90 else 0)); res[t_]=r2[t_]; w[t_]=1
    res=mix(cv2.GaussianBlur(res,(0,0),2.2),res,ss(.55,.95,cv2.GaussianBlur(W,(0,0),1.4))); sv(f'branco{k}',np.concatenate([res,np.ones(res.shape[:2]+(1,),np.float32)],2).astype(np.float32),95)
    formas[k].update(bx=x0,by=y0,ix=o['cx'],iy=o['cy'],r=o['r'],px=o['px'],py=o['py'],prx=o['prx'],pry=o['pry'])
    # moldura: o contorno e as sombras do pelo em volta, como no desenho
    x0,x1=int(formas[k]['x'])-84,int(formas[k]['x'])+84; y0,y1=int(formas[k]['y'])-80,int(formas[k]['y'])+80; yy,xx=np.mgrid[y0:y1,x0:x1].astype(np.float32); xx+=.5; yy+=.5
    dd=np.hypot((xx-formas[k]['x'])/formas[k]['rx'],(yy-formas[k]['y'])/formas[k]['ry']); a_=ss(1.62,1.18,dd); alto=ss(formas[k]['y']+10,formas[k]['y']-6,yy)
    for nm,pz in(('C',alto),('B',1-alto)): sv(f'moldura{nm.lower()}{k}',np.concatenate([g[y0:y1,x0:x1]*(a_*pz)[...,None],(a_*pz)[...,None]],2).astype(np.float32),95)
    formas[k].update(mx=x0,my=y0,mw=x1-x0,mh=y1-y0)
print('EYES, em services/mascot_rig.py:'); print(json.dumps(formas,separators=(',',':')))
