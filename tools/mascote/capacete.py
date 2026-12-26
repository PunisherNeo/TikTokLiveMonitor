"""Capacete tático: o casco é modelado em 3D (capacete.c, precisa do gcc); aqui entram a correia, a sombra no rosto e as
orelhas que passam pelas aberturas."""
import subprocess, tempfile
from chapeus import *
SOBE=60                                                              # quanto as orelhas sobem (o mesmo SOBE de services/mascot_rig.py)
def compoe(raw,L,larg=9):
    H_=int(L*1010/860+.5); a=np.fromfile(raw,np.float32); den=a[L*H_*4:].reshape(H_,L); a=a[:L*H_*4].reshape(H_,L,4)
    t=Tela(-120,-235,620,470); im=np.zeros((LH,LW,4),np.float32); im[:]=cv2.resize(a,(LW,LH),interpolation=cv2.INTER_AREA if L>LW else cv2.INTER_CUBIC)
    di=np.zeros((LH,LW,4),np.float32); di[...,0]=cv2.resize(den,(LW,LH),interpolation=cv2.INTER_AREA); di=t.amostra(di)[...,0]
    m=t.amostra(im); g0=t.amostra(CABECA)[...,3]; mask=ss(140,175,t.Y+40*((t.X-245)/240)**2)
    fica=1-np.clip(di*1.2,0,1)*g0*mask; m=m*fica[...,None]; al=m[...,3]    # o pelo passa na frente do lado de dentro
    k=cv2.GaussianBlur(np.roll(al,(13*S,3*S),(0,1)),(0,0),8*S)*.75+cv2.GaussianBlur(np.roll(al,(4*S,0),(0,1)),(0,0),3*S)*.45; t.over(np.zeros(3,np.float32),np.clip(k,0,.85)*g0*mask)
    COR=lambda l: rampa(l,C('#070708'),C('#1f2023'),C('#55575d'))
    fita=[(14,290),(38,338),(84,382),(154,415),(240,427),(328,418),(394,392),(442,352),(466,312)]
    f=t.traco(fita,larg,(.01,.01)); t.over(np.zeros(3,np.float32),cv2.GaussianBlur(np.roll(f,(4*S,1*S),(0,1)),(0,0),3*S)*.55*g0); d,sp,_=volume(f,larg*.8,achata=.7); t.over(COR(d*.80+.02+t.ruido(1.1,4)*.03),f)
    bx,by=402,387; rb=rot(bx,by,-36); b=t.forma(rb([(-13,-8),(13,-8),(13,8),(-13,8)]),False); b=ss(.3,.7,cv2.GaussianBlur(b,(0,0),1.6*S)); t.sombra(b*g0,1,3,2.5,.6); d,sp,_=volume(b,5); t.over(np.clip(rampa(d*.85,C('#060607'),C('#212226'),C('#6d7078'))+(sp**20)[...,None]*.10,0,1),b)
    for s in(-4.5,4.5): t.escurece(t.traco(rb([(s,-5),(s,5)]),2,(.01,.01),False)*b*.7)
    t.over(m[...,:3]/np.maximum(m[...,3:],.004),al); return t.final()
def so_orelhas(A):                                                   # A: contorno das duas aberturas
    im=np.asarray(Image.open(SAIDA/'v2/cabeca.webp').convert('RGBA')).astype(np.float32)/255; im[...,:3]*=im[...,3:]
    t=Tela(-120,-235,620,470); g=t.amostra(im,dy=SOBE); M=t.zero(); esc=t.zero()
    for k,p in enumerate(A):
        c=np.mean(p,0); q=[(c[0]+(x-c[0])*.90,c[1]+(y-c[1])*.80) for x,y in p]; dx=-.33 if k==0 else .50                     # dentro do anel e tudo que está acima, na direção da orelha
        h=np.concatenate([q,[(x+dx*300,y-300) for x,y in q]]).astype(np.float32); h=cv2.convexHull(h)[:,0]; m=t.forma(h,False); m=ss(.25,.75,cv2.GaussianBlur(m,(0,0),1*S))
        # o cone fica largo em cima para a orelha poder girar
        M=np.maximum(M,m); baixo=t.forma(q,False); esc=np.maximum(esc,cv2.GaussianBlur(np.roll(baixo,(5*S),0),(0,0),7*S))
    rgb=g[...,:3]/np.maximum(g[...,3:],.004)*(1-.72*np.clip(esc*1.5,0,1))[...,None]; t.over(rgb,g[...,3]*M)
    return t.final()
def desenha(L=860,amostras=3):
    with tempfile.TemporaryDirectory() as d:
        d=Path(d); subprocess.run(["gcc","-O3","-march=native","-ffast-math","-fopenmp","-o",d/"capacete",Path(__file__).with_name("capacete.c"),"-lm"],check=True)
        roda=lambda n,*x: subprocess.run([d/"capacete",d/n,str(L),str(amostras),*x],check=True,capture_output=True,text=True).stdout
        roda("f"); A=[[],[]]
        for l in roda("o","orelhas").splitlines(): k,x,y=l.split(); A[int(k)].append((float(x),float(y)))
        return {"cabeca-capacete":compoe(d/"f",L),"cabeca-capacete-orelhas":compoe(d/"o",L),"capacete-so-orelhas":so_orelhas(A)}
