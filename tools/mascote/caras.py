from corpo import *
RABO,CORPO,CAB=partes()
OLHOS=((150,278,59,54),(333,291,57,53))
T=(20,150,460,430)                                                   # janela do rosto
def limpa(cab):                                                      # rosto sem a boca
    x0,y0,x1,y1=OX+203,OY+345,OX+272,OY+382; u=(cab[y0-20:y1+20,x0-20:x1+20,:3].clip(0,1)*255).astype(np.uint8); g=cv2.GaussianBlur(u,(0,0),6).astype(int).mean(2)-u.mean(2)
    m=np.zeros(u.shape[:2],np.uint8); m[20:-20,20:-20]=(g[20:-20,20:-20]>7)*255; m=cv2.dilate(m,np.ones((4,4),np.uint8)); r=cv2.inpaint(u,m,5,cv2.INPAINT_TELEA).astype(np.float32)/255
    n=np.random.default_rng(3).normal(0,.012,u.shape[:2]).astype(np.float32); n=cv2.GaussianBlur(n,(0,0),.7); r+=(n*(m>0))[...,None]; o=cab.copy(); o[y0-20:y1+20,x0-20:x1+20,:3]=r; return o
def orelhas(cab,ang):                                                # gira as orelhas a partir da base
    if not ang: return cab
    mx,my=Xc+OX-.5,Yc+OY-.5; mx,my=mx.copy(),my.copy()
    for (px,py),(tx,ty),sg in(((122,168),(72,14),1),((392,186),(474,44),-1)):
        vx,vy=tx-px,ty-py; L2=vx*vx+vy*vy; ax,ay=Xc,Yc
        for _ in range(6):
            t=((ax-px)*vx+(ay-py)*vy)/L2; lado=np.abs((ax-px)*vy-(ay-py)*vx)/math.sqrt(L2); w=ss(-.02,.62,t)*ss(150,95,lado); a=math.radians(ang)*sg*w
            ax=px+(Xc-px)*np.cos(a)-(Yc-py)*np.sin(a); ay=py+(Xc-px)*np.sin(a)+(Yc-py)*np.cos(a)
        q=ss(-.02,.62,((ax-px)*vx+(ay-py)*vy)/L2)>0; perto=(np.abs(Xc-px)<190)&(Yc<230); z=q&perto&((Xc<240) if sg>0 else (Xc>280))
        mx=np.where(z,ax+OX-.5,mx); my=np.where(z,ay+OY-.5,my)
    return cv2.remap(cab,mx.astype(np.float32),my.astype(np.float32),cv2.INTER_CUBIC).clip(0,1)
LIMPA=limpa(CAB)
class Rosto:
    def __init__(s,orelha=0):
        s.base=orelhas(LIMPA,orelha); s.t=Tela(*T); s.t.o=s.t.amostra(s.base); s.olho0=s.t.o.copy()
    def pronto(s):
        f=s.t.final(); m=np.zeros((LH,LW,1),np.float32); m[T[1]+OY+2:T[3]+OY-2,T[0]+OX+2:T[2]+OX-2]=1; r=s.base*(1-m)+f*m; r[...,3:]=s.base[...,3:]; r[...,:3]=np.minimum(r[...,:3],1)*1; return r
    # ---- olhos
    def palpebra(s,i,cobre,linha=None,grossa=5.5,fora=1.10):                     # pelo cobrindo parte do olho
        t=s.t; cx,cy,rx,ry=OLHOS[i]; dd=np.hypot((t.X-cx)/rx,(t.Y-cy)/ry); e=ss(fora,.97 if fora<1.2 else 1.02,dd); a=np.clip(cobre,0,1)*e
        px=t.amostra(LIMPA,dx=253-cx,dy=180-cy)[...,:3]; u,v=(t.X-cx)/rx,(t.Y-cy)/ry; k=(1.0-.10*dd**2-.07*v+.05*np.exp(-((v+.45)/.35)**2)) if fora<1.2 else (.98-.05*v+.05*np.exp(-((v+.3)/.5)**2)*ss(1.1,.5,dd))
        s.sombra_olho(i,cobre,e if fora<1.2 else e*0); t.over(px*k[...,None],a)
        if linha is not None:
            dentro=ss(1.09,1.0,dd); l=t.traco(linha,grossa,(.05,.05))*dentro; al=t.traco(np.asarray(linha)+[0,-3.4],2.4,(.05,.05))*dentro; t.over(C('#8d8a96'),al*.55); t.over(C('#050407'),l)
    def sombra_olho(s,i,cobre,e): k=cv2.GaussianBlur(np.roll(np.clip(cobre,0,1),6*S,0),(0,0),5*S); s.t.escurece(k*e*.55)
    def acima(s,p):                                                     # máscara do que está acima da curva p (da esquerda para a direita)
        q=curva(p,False,20); y=np.interp(s.t.X[0],q[:,0],q[:,1]).astype(np.float32); return ss(.6,-.6,s.t.Y-y[None,:])
    def abaixo(s,p): return 1-s.acima(p)
    def fechado(s,i):
        s.palpebra(i,np.ones_like(s.t.X),fora=1.34); cx,cy,rx,ry=OLHOS[i]; return cx,cy
    def arco(s,i,alto,larg=44,w=9.5,dy=0,cor='#ffe0a0'):                # olho fechado: arco claro, para aparecer no pelo preto
        cx,cy=s.fechado(i); ang=.07; p=[(cx+x,cy+dy+alto*(1-(x/larg)**2)*-1+alto*.5+x*ang) for x in np.linspace(-larg,larg,9)]
        t=s.t; t.over(C('#070508'),t.traco(p,w+6,(.2,.2))); l=t.traco(p,w,(.28,.28)); t.over(mix(C('#c98d3c'),C(cor),ss(cy+alto,cy-alto*.6,t.Y)),l); t.over(C('#fff8e4'),t.traco(np.asarray(p)+[0,-w*.18],w*.26,(.4,.4))*.8)
    def olho_grande(s,k):                                              # arregalado
        t=s.t
        for cx,cy,rx,ry in OLHOS:
            M=np.float32([[1/k,0,((cx-t.x0)*S)*(1-1/k)],[0,1/k,((cy-t.y0)*S)*(1-1/k)]]); g=cv2.warpAffine(s.olho0,M,(t.w,t.h),flags=cv2.INTER_CUBIC|cv2.WARP_INVERSE_MAP)
            t.over(g[...,:3],ss(1.10,1.0,np.hypot((t.X-cx)/(rx*k*.96),(t.Y-cy)/(ry*k*.96))))
    def coracao(s,i):
        cx,cy=s.fechado(i); t=s.t; m=coracao(t,cx,cy+2,46); t.sombra(m,0,3,3,.6); b=coracao(t,cx,cy+2,50); t.over(C('#2a0714'),b); d,sp,_=volume(m,22)
        t.over(rampa(d*.95+.02,C('#a30f3c'),C('#ff3d74'),C('#ff9cbd')),m); t.over(np.ones(3,np.float32),t.elipse(cx-19,cy-15,9,6,-.6)*.95); t.over(np.ones(3,np.float32),t.elipse(cx-30,cy-3,3.4,3.4)*.8)
    def brilho(s,forca=1):                                             # reflexos extras: olhos marejados
        t=s.t
        for cx,cy,rx,ry in OLHOS: t.over(np.ones(3,np.float32),t.elipse(cx+4,cy+22,9,6,-.2)*.75*forca); t.over(np.ones(3,np.float32),t.elipse(cx-12,cy+10,4,4)*.7*forca)
    # ---- resto do rosto
    def sobrancelha(s,p,w=8):
        t=s.t; q=curva(p,False,30); L=[]; d=np.gradient(q,axis=0)
        for i in range(len(q)):
            for _ in range(2): L.append((q[i][0]+rng.normal(0,1.2),q[i][1]+rng.normal(0,w*.18),math.atan2(d[i][1],d[i][0])+rng.normal(0,.22),rng.uniform(9,15),rng.uniform(2.4,4),0))
        m=t.tufos(L); t.sombra(m,0,3,2.5,.5); t.over(C('#77747f'),m*.95); t.over(C('#a9a6b2'),t.tufos([(x,y-1,a,l*.7,w*.45,c) for x,y,a,l,w,c in L[::3]])*.7)
    def corado(s,f=.5):
        t=s.t
        for cx,cy in((88,338),(394,352)):
            t.over(C('#ff5f86'),np.exp(-(((t.X-cx)/30)**2+((t.Y-cy)/17)**2)*1.4)*f)
            for k in(-11,0,11): t.over(C('#ff9db4'),t.traco([(cx+k+4,cy-6),(cx+k-4,cy+6)],3,(.3,.3))*f*1.1)
    def linha_boca(s,p,w=5): t=s.t; t.over(C('#8b8792'),t.traco(np.asarray(p)+[0,3.2],w*.7,(.35,.35))*.55); t.over(C('#050306'),t.traco(p,w,(.3,.3)))
    def filtro(s,y): s.linha_boca([(237,338),(237,y)],4)
    def boca_aberta(s,lx,ty,fy,topo=8,presa=True,lingua=True):          # sorriso de gato: "w" em cima, aberta embaixo
        t=s.t; cx=237; w=[(cx-lx,ty-topo),(cx-lx*.78,ty+3),(cx-lx*.45,ty+8),(cx-lx*.16,ty+5),(cx,ty-1),(cx+lx*.16,ty+5),(cx+lx*.45,ty+8),(cx+lx*.78,ty+3),(cx+lx,ty-topo)]
        up=curva(w,False,12); lo=curva([(cx+lx*.86,ty+2),(cx+lx*.70,ty+(fy-ty)*.62),(cx+lx*.30,fy-1),(cx,fy),(cx-lx*.30,fy-1),(cx-lx*.70,ty+(fy-ty)*.62),(cx-lx*.86,ty+2)],False,12)
        lim=(up[:,0]>cx-lx*.88)&(up[:,0]<cx+lx*.88); m=t.forma(np.concatenate([up[lim],lo]),False)
        t.over(C('#8b8792'),cv2.dilate(m,np.ones((3*S,3*S)))*.35); t.over(C('#080308'),cv2.dilate(m,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(3*S,3*S))))
        t.over(mix(C('#3a0713'),C('#7d1a2c'),ss(ty,fy,t.Y)),m)
        if lingua: g=t.elipse(cx,fy+(fy-ty)*.02,lx*.50,(fy-ty)*.50)*m; d,sp,_=volume(g,14); t.over(rampa(d,C('#b03a55'),C('#f27d93'),C('#ffc0c9')),g); t.over(C('#b8435c'),t.traco([(cx,fy-(fy-ty)*.42),(cx,fy-3)],2.6)*g*.6)
        if presa:
            for sg in(-1,1): f=t.forma([(cx+sg*(lx*.52),ty+4),(cx+sg*(lx*.34),ty+5),(cx+sg*(lx*.42),ty+5+min(15,(fy-ty)*.42))],False)*m; t.over(C('#fffaf0'),f)
        s.linha_boca(w,5.2)
def coracao(t,cx,cy,r):
    a=np.linspace(0,2*math.pi,60,endpoint=False); x=16*np.sin(a)**3; y=-(13*np.cos(a)-5*np.cos(2*a)-2*np.cos(3*a)-np.cos(4*a)); return t.forma(np.stack([cx+x*r/17,cy+y*r/17],1),False)
def L_(i,ys,dx=0):                                                   # curva de pálpebra: alturas relativas (-1 topo, 1 base) de fora a fora do olho
    cx,cy,rx,ry=OLHOS[i]; return [(cx+rx*1.12*u,cy+ry*v) for u,v in zip(np.linspace(-1,1,len(ys)),ys)]
def caras():
    R={}
    r=Rosto(); r.t.o=r.t.amostra(CAB); R['normal']=r.pronto()
    r=Rosto(-3)                                                        # feliz: bochecha empurra o olho por baixo
    for i in(0,1): p=L_(i,(1.1,.66,.42,.36,.42,.66,1.1)); r.palpebra(i,r.abaixo(p),p,4.5)
    r.corado(.55); r.filtro(350); r.boca_aberta(41,352,395); R['feliz']=r.pronto()
    r=Rosto(-6)                                                        # comemorando
    for i in(0,1): r.arco(i,34,46,11,dy=2)
    r.corado(.7); r.filtro(349); r.boca_aberta(47,350,410,11); R['festa']=r.pronto()
    r=Rosto(30)                                                      # triste
    for i,ys in((0,(.55,.12,-.22,-.55,-.88)),(1,(-.88,-.55,-.22,.12,.55))): p=L_(i,ys); r.palpebra(i,r.acima(p),p,6)
    r.brilho(); r.sobrancelha([(98,232),(128,214),(166,200),(196,196)]); r.sobrancelha([(288,204),(318,209),(356,226),(384,247)])
    r.filtro(351); r.linha_boca([(203,384),(212,369),(226,360),(237,358),(248,360),(262,369),(271,384)],6.5); R['triste']=r.pronto()
    r=Rosto(24)                                                      # bravo
    for i,ys in((0,(-1.0,-.72,-.36,.0,.42)),(1,(.42,.0,-.36,-.72,-1.0))): p=L_(i,ys); r.palpebra(i,r.acima(p),p,8)
    for i in(0,1): p=L_(i,(.95,.74,.62,.60,.62,.74,.95)); r.palpebra(i,r.abaixo(p),p,4)
    r.sobrancelha([(92,206),(128,216),(164,236),(204,266)],11); r.sobrancelha([(278,272),(312,246),(348,230),(388,224)],11)
    bravo(r); R['bravo']=r.pronto()
    r=Rosto(-9); r.olho_grande(1.15); r.sobrancelha([(104,196),(134,182),(166,180),(194,190)],6); r.sobrancelha([(290,200),(318,192),(350,196),(380,212)],6); r.filtro(349)   # surpreso
    t=r.t; m=t.elipse(237,372,17,21); t.over(C('#8b8792'),t.elipse(237,373,21,25)*.4); t.over(C('#080308'),t.elipse(237,372,20,24)); t.over(mix(C('#33060f'),C('#7d1a2c'),ss(355,392,t.Y)),m); g=t.elipse(237,388,12,10)*m; t.over(C('#ef7d92'),g); R['surpreso']=r.pronto()
    r=Rosto(5); r.coracao(0); r.coracao(1); r.corado(.75); r.filtro(350); r.boca_aberta(37,352,388); R['apaixonado']=r.pronto()
    r=Rosto(15)                                                      # dormindo
    for i in(0,1): r.arco(i,-22,42,7.5,dy=12,cor='#f2cf92')
    r.corado(.25); r.filtro(352); r.linha_boca([(213,357),(220,366),(230,366),(237,355),(244,366),(254,366),(261,357)],5); R['dormindo']=r.pronto()
    r=Rosto(4); r.arco(1,30,44,10.5,dy=2); r.corado(.5); r.filtro(350)                                               # piscadinha de língua de fora
    t=r.t; g=t.forma([(222,358),(252,358),(254,378),(246,392),(237,395),(228,392),(220,378)]); t.over(C('#080308'),cv2.dilate(g,np.ones((4*S,4*S)))); d,sp,_=volume(g,13); t.over(rampa(d,C('#b03a55'),C('#f27d93'),C('#ffc3cc')),g); t.over(C('#c04d66'),t.traco([(237,364),(237,386)],3)*.7)
    r.linha_boca([(200,345),(208,358),(222,362),(237,352),(252,362),(266,358),(274,345)],5.6); R['piscadinha']=r.pronto()
    r=Rosto(); [r.arco(i,-16,42,6.5,dy=14,cor='#c9a873') for i in(0,1)]; t=r.t; f=np.zeros_like(t.X)
    for cx,cy,rx,ry in OLHOS: f=np.maximum(f,ss(1.34,1.06,np.hypot((t.X-cx)/rx,(t.Y-cy)/ry)))
    t.o*=f[...,None]; R['olhos-fechados']=t.final()                    # para piscar
    return R
def bravo(r):
    t=r.t; r.filtro(350); m=t.forma([(204,388),(209,372),(222,360),(237,357),(252,360),(265,372),(270,388),(254,383),(237,381),(220,383)])
    t.over(C('#8b8792'),cv2.dilate(m,np.ones((4*S,4*S)))*.35); t.over(C('#080308'),cv2.dilate(m,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(4*S,4*S)))); t.over(C('#4a0a18'),m)
    for p in([(215,365),(227,360),(222,381)],[(247,360),(259,365),(252,381)]): t.over(C('#fffaf0'),t.forma(p,False))
    for sg in(-1,1): r.linha_boca([(237+sg*13,316),(237+sg*21,311)],3.4); r.linha_boca([(237+sg*12,309),(237+sg*19,303)],3)
