"""Pincéis do mascote: tudo em cima do desenho original do gatinho (601 x 760)."""
import math
from pathlib import Path
import cv2, numpy as np
from PIL import Image
RAIZ=Path(__file__).resolve().parents[2]; SAIDA=RAIZ/'assets/overlay/mascote'
S=3; OX,OY,LW,LH=130,240,860,1010           # tela final: o gato fica em (130, 240)
rng=np.random.default_rng(27)
_g=np.asarray(Image.open(RAIZ/'assets/overlay/fofo/fofo-neon.webp').convert('RGBA')).astype(np.float32)/255
GATO=np.zeros((LH,LW,4),np.float32); GATO[OY:OY+760,OX:OX+601]=_g; GATO[...,:3]*=GATO[...,3:]     # pré-multiplicado
def ss(a,b,x):
    t=np.clip((x-a)/(b-a),0,1); return t*t*(3-2*t)
def C(h): return np.array([int(h[i:i+2],16) for i in(1,3,5)],np.float32)/255
def mix(a,b,t): return a+(b-a)*(t[...,None] if isinstance(t,np.ndarray) else t)
class Tela:
    def __init__(s,x0,y0,x1,y1):
        s.x0,s.y0,s.x1,s.y1=x0,y0,x1,y1; s.w,s.h=int((x1-x0)*S),int((y1-y0)*S)
        yy,xx=np.mgrid[0:s.h,0:s.w].astype(np.float32); s.X=(xx+.5)/S+x0; s.Y=(yy+.5)/S+y0
        s.o=np.zeros((s.h,s.w,4),np.float32)
    def zero(s): return np.zeros((s.h,s.w),np.float32)
    def ruido(s,t,seed=1):
        n=np.random.default_rng(seed).normal(size=(int(s.h/S/t)+3,int(s.w/S/t)+3)).astype(np.float32)
        n=cv2.resize(n,(s.w,s.h),interpolation=cv2.INTER_CUBIC); return n/max(n.std(),1e-6)
    def amostra(s,img=None,dx=0,dy=0):       # pedaço do gato (ou de outra imagem da tela final) ampliado para esta tela
        img=GATO if img is None else img
        M=np.float32([[1/S,0,s.x0+OX+dx+.5/S-.5],[0,1/S,s.y0+OY+dy+.5/S-.5]])
        return cv2.warpAffine(img,M,(s.w,s.h),flags=cv2.INTER_CUBIC|cv2.WARP_INVERSE_MAP).clip(0,1)
    def over(s,rgb,a):
        a=np.clip(a,0,1)[...,None]; s.o[...,:3]=rgb*a+s.o[...,:3]*(1-a); s.o[...,3:]=a+s.o[...,3:]*(1-a)
    def escurece(s,k): s.o[...,:3]*=1-np.clip(k,0,1)[...,None]      # sombra só no que já está pintado
    def sombra(s,m,dx,dy,b,op):                                     # sombra solta (vira transparência preta)
        k=cv2.GaussianBlur(np.roll(m,(int(dy*S),int(dx*S)),(0,1)),(0,0),b*S)*op; s.over(np.zeros(3,np.float32),k)
    def pts(s,p): return ((np.asarray(p,np.float64)-[s.x0,s.y0])*S*16).round().astype(np.int32)
    def forma(s,p,suave=True,n=14):
        p=curva(p,True,n) if suave else np.asarray(p,np.float64)
        m=np.zeros((s.h,s.w),np.uint8); cv2.fillPoly(m,[s.pts(p)],255,cv2.LINE_AA,4); return m.astype(np.float32)/255
    def traco(s,p,w,pontas=(.15,.15),suave=True):                    # linha que afina nas pontas
        p=curva(p,False,14) if suave else np.asarray(p,np.float64); d=np.gradient(p,axis=0); d/=np.maximum(np.linalg.norm(d,axis=1,keepdims=True),1e-6)
        t=np.linspace(0,1,len(p)); k=np.minimum(1,np.minimum(t/max(pontas[0],1e-3)+.12,(1-t)/max(pontas[1],1e-3)+.12))**.7*w/2
        n=np.stack([-d[:,1],d[:,0]],1)*k[:,None]; m=np.zeros((s.h,s.w),np.uint8)
        cv2.fillPoly(m,[s.pts(np.concatenate([p+n,(p-n)[::-1]]))],255,cv2.LINE_AA,4)
        for q,kk in((p[0],k[0]),(p[-1],k[-1])): cv2.circle(m,tuple(s.pts(q)),int(kk*S*16),255,-1,cv2.LINE_AA,4)
        return m.astype(np.float32)/255
    def tufos(s,L):
        m=np.zeros((s.h,s.w),np.uint8)
        for x,y,ang,l,w,cv in L: cv2.fillPoly(m,[s.pts(fio(x,y,ang,l,w,cv))],255,cv2.LINE_AA,4)
        return m.astype(np.float32)/255
    def elipse(s,cx,cy,rx,ry,ang=0):
        c,n=math.cos(ang),math.sin(ang); u=((s.X-cx)*c+(s.Y-cy)*n)/rx; v=(-(s.X-cx)*n+(s.Y-cy)*c)/ry; d=np.hypot(u,v); e=1/min(rx,ry)
        return ss(1+.5*e,1-.5*e,d)
    def final(s):                                                    # devolve na tela final, 1:1
        f=np.zeros((LH,LW,4),np.float32); p=cv2.resize(s.o,(s.w//S,s.h//S),interpolation=cv2.INTER_AREA)
        y,x=s.y0+OY,s.x0+OX; f[max(y,0):y+p.shape[0],max(x,0):x+p.shape[1]]=p[max(-y,0):max(-y,0)+LH-max(y,0),max(-x,0):max(-x,0)+LW-max(x,0)]; return f
def curva(p,fechada,n=14):                                           # Catmull-Rom
    p=np.asarray(p,np.float64); N=len(p); q=[]
    idx=(lambda i:p[i%N]) if fechada else (lambda i:p[min(max(i,0),N-1)])
    for i in range(N if fechada else N-1):
        a,b,c,d=idx(i-1),idx(i),idx(i+1),idx(i+2)
        for t in np.linspace(0,1,n,endpoint=False): q.append(.5*((2*b)+(c-a)*t+(2*a-5*b+4*c-d)*t*t+(3*b-a-3*c+d)*t**3))
    if not fechada: q.append(p[-1])
    return np.array(q)
def fio(x,y,ang,l,w,cv=0.):
    p,q=[],[]
    for i in range(7):
        t=i/6; a=ang+cv*t
        if i: x+=math.cos(a)*l/6; y+=math.sin(a)*l/6
        k=w*(1-t)**.8/2; nx,ny=-math.sin(a)*k,math.cos(a)*k; p.append((x+nx,y+ny)); q.append((x-nx,y-ny))
    return p+q[::-1]
LUZ=np.array([-.42,-.62,.66]); LUZ/=np.linalg.norm(LUZ)
def volume(m,R,suave=.22,achata=1.):                                 # dá barriga a qualquer forma chapada
    d=np.minimum(cv2.distanceTransform((m>.5).astype(np.uint8),cv2.DIST_L2,5)/S,R); z=np.sqrt(np.maximum(R*R-(R-d)**2,0))*achata
    z=cv2.GaussianBlur(z,(0,0),max(R*suave*S,.8)); gy,gx=np.gradient(z*S/S); gx*=S; gy*=S; n=np.sqrt(gx*gx+gy*gy+1)
    nx,ny,nz=-gx/n,-gy/n,1/n; dif=nx*LUZ[0]+ny*LUZ[1]+nz*LUZ[2]; h=LUZ+[0,0,1]; h/=np.linalg.norm(h); sp=np.clip(nx*h[0]+ny*h[1]+nz*h[2],0,1)
    return np.clip(dif,0,1),sp,nz
def rampa(l,esc,meio,claro,br=None):
    l=np.clip(l,0,1); r=mix(np.broadcast_to(esc,l.shape+(3,)),meio,ss(.05,.55,l)); r=mix(r,claro,ss(.5,.92,l)); return r if br is None else mix(r,br,ss(.9,1.02,l))
def tecido(hexa,l,fundo=.30):
    c=C(hexa); return rampa(l,c*fundo+C('#0a0818')*.12,c,np.clip(c*1.08+.16,0,1))
def ouro(l): return rampa(l,C('#5c330a'),C('#d6972f'),C('#ffd873'),C('#fffbe0'))
def salva(nome,f,q=90):
    a=f[...,3:]; r=f.copy(); r[...,:3]/=np.maximum(a,.004); Image.fromarray((r.clip(0,1)*255).round().astype(np.uint8)).save(SAIDA/f'{nome}.webp',quality=q,method=6)
    return f
def junta(*fs,fundo='#6d5a8c'):
    o=np.ones((LH,LW,4),np.float32); o[...,:3]=C(fundo)
    for f in fs: o=f+o*(1-f[...,3:])
    return Image.fromarray((o[...,:3].clip(0,1)*255).astype(np.uint8))
