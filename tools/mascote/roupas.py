from chapeus import *
from caras import OLHOS
_R,CORPO,_C=partes()
# ------------------------------------------------------------------ rosto
def janela(): return Tela(-20,170,500,400)
def oculos(t,forma,vidro,aro,larg,brilho=.5,hastes=True,claro=True):
    ms=[]
    for i,(cx,cy) in enumerate(((150,279),(333,292))): ms.append((forma(t,cx,cy,1.0,i),forma(t,cx,cy,1-larg/60,i),cx,cy))
    fora=np.maximum(ms[0][0],ms[1][0]); 
    pte=t.traco([(196,268),(222,258),(262,261),(288,275)],9,(.02,.02)); hs=np.maximum(t.traco([(94,268),(60,262),(28,268)],9,(.02,.3)),t.traco([(390,284),(424,284),(458,294)],9,(.02,.3))) if hastes else t.zero()
    t.sombra(np.maximum(np.maximum(fora,pte),hs),3,7,5,.5)
    for m in(hs,pte): d,sp,_=volume(m,4.5); t.over(np.clip(aro(d*.95+.05)+(sp**30)[...,None]*.3,0,1),m)
    for a,b,cx,cy in ms:
        if claro: t.o*=(1-b*.96)[...,None]                             # lente clara: os olhos aparecem
        vidro(t,b,cx,cy); k=cv2.GaussianBlur(a-b,(0,0),1.4*S); t.over(np.zeros(3,np.float32),k*b*.5); an=np.clip(a-b,0,1); d,sp,_=volume(an,larg*.5); t.over(np.clip(aro(d*.95+.05)+(sp**24)[...,None]*brilho,0,1),an)
def reflexo(t,b,cx,cy,op=.35):
    for dx,w in((-26,15),(-2,6)): t.over(np.ones(3,np.float32),t.forma([(cx+dx+26,cy-64),(cx+dx+26+w,cy-64),(cx+dx-22+w,cy+64),(cx+dx-22,cy+64)],False)*b*op*ss(cy+50,cy-50,t.Y))
def escuros():
    t=janela()
    def f(t,cx,cy,k,i):
        s=1 if i==0 else -1; return t.forma([(cx+s*x*k,cy+y*k) for x,y in((-66,-44),(-30,-50),(20,-49),(54,-42),(60,-20),(52,18),(26,48),(-6,55),(-40,46),(-62,12),(-70,-22))])
    def v(t,b,cx,cy): t.over(mix(C('#101424'),C('#4b5c94'),ss(cy-10,cy+60,t.Y)),b*.96); reflexo(t,b,cx,cy,.32)
    oculos(t,f,v,ouro,9,claro=False); return t
def redondos():
    t=janela(); oculos(t,lambda t,cx,cy,k,i:t.elipse(cx,cy,66*k,63*k),lambda t,b,cx,cy:(t.over(C('#bfe4ff'),b*.12),reflexo(t,b,cx,cy,.22)),ouro,8); return t
def coracoes():
    t=janela(); aro=lambda l: rampa(l,C('#8c0f45'),C('#ff4d94'),C('#ffc0da'))
    def v(t,b,cx,cy): t.over(mix(C('#ff2f7c'),C('#ff9ac4'),ss(cy-40,cy+60,t.Y)),b*.42); reflexo(t,b,cx,cy,.4)
    oculos(t,lambda t,cx,cy,k,i:coracao(t,cx,cy+2,74*k),v,aro,10); return t
def estrelas():
    t=janela()
    def f(t,cx,cy,k,i):
        P=[]
        for j in range(10): a=-math.pi/2+j*math.pi/5; q=(80 if j%2==0 else 47)*k; P.append((cx+math.cos(a)*q,cy+4+math.sin(a)*q))
        return ss(.3,.7,cv2.GaussianBlur(t.forma(P,False),(0,0),3*S))
    def v(t,b,cx,cy): t.over(mix(C('#ffb01f'),C('#fff09a'),ss(cy-40,cy+60,t.Y)),b*.34); reflexo(t,b,cx,cy,.4)
    oculos(t,f,v,lambda l: rampa(l,C('#8a4a02'),C('#ffc02e'),C('#fff3b0')),11); return t
def balaclava():
    t=Tela(-40,60,520,460); cab=t.amostra(CABECA)[...,3]
    LA=lambda l: rampa(l,C('#0b0b0e'),C('#2f2f36'),C('#6f6f7b'),C('#a9a9b5'))
    # contorno: a cabeça sem as orelhas, com o tecido um pouco por cima do pelo
    M=lambda P:[(x-130,y-240) for x,y in P]
    corpo=t.forma(M([(150,470),(171,440),(214,404),(268,368),(322,340),(370,332),(420,338),(474,356),(520,392),(562,430),(590,472),(606,520),(609,566),(594,612),(552,646),(480,668),(400,680),(330,679),(250,668),(182,640),(141,600),(128,556),(134,508)]))
    fura=t.forma(M([(196,500),(214,462),(262,442),(320,440),(371,446),(424,444),(482,448),(534,470),(557,516),(546,562),(500,588),(450,584),(408,566),(371,557),(334,558),(296,574),(250,580),(210,554)]))
    m=np.clip(corpo-fura,0,1)
    cx,cy=238,300; nx=(t.X-cx)/262; ny=(t.Y-cy)/196; q=np.sqrt(np.maximum(1-nx*nx-ny*ny,.02)); L=np.array([-.36,-.60,.71]); dif=np.clip(nx*L[0]+ny*L[1]+q*L[2],0,1)
    foc=np.exp(-(((t.X-240)/62)**2+((t.Y-352)/46)**2)); gy=np.gradient(foc,axis=0)*S*38; gx=np.gradient(foc,axis=1)*S*38; dif=np.clip(dif-(gx*L[0]+gy*L[1])*1.0,0,1)                    # volume do focinho
    malha=np.sin((t.X*.92+t.Y*.12)*2.15)*np.sin((t.Y*.95-t.X*.05)*1.5)
    l=.06+.60*dif**1.25+malha*.018+t.ruido(1.2,3)*.018+t.ruido(14,7)*.03
    t.over(LA(l),m)
    def dobra(p,w=8,f=.5,c=.4): t.escurece(cv2.GaussianBlur(t.traco(M(p),w,(.25,.25)),(0,0),1.9*S)*m*f); t.over(C('#8f8f9c'),cv2.GaussianBlur(t.traco(np.asarray(M(p))+[0,-w*.72],w*.7,(.3,.3)),(0,0),1.5*S)*m*c*.62)
    for p,w,f in(([(166,548),(212,590),(268,604),(322,592)],9,.55),([(158,590),(214,622),(282,628)],8,.45),([(586,556),(540,602),(484,616),(428,602)],9,.55),([(590,598),(532,634),(468,640)],8,.45),([(196,640),(270,656),(340,652)],7,.35),([(552,650),(478,664),(410,656)],7,.35),([(326,606),(368,596),(412,608)],6,.4),
        ([(190,440),(236,410),(300,398)],8,.4),([(566,450),(516,414),(446,400)],8,.4),([(280,376),(340,366),(400,368)],6,.3)): dobra(p,w,f)
    cost=M([(371,566),(369,600),(368,640),(369,676)]); t.escurece(cv2.GaussianBlur(t.traco(cost,5,(.02,.02)),(0,0),1.1*S)*m*.6); t.over(C('#8a8a96'),cv2.GaussianBlur(t.traco(np.asarray(cost)+[3.4,0],2,(.2,.2)),(0,0),.7*S)*m*.22)
    
    # barra da abertura
    A=np.asarray(M([(196,500),(214,462),(262,442),(320,440),(371,446),(424,444),(482,448),(534,470),(557,516),(546,562),(500,588),(450,584),(408,566),(371,557),(334,558),(296,574),(250,580),(210,554)])); c=curva(A,True,16)
    k=np.zeros((t.h,t.w),np.uint8); cv2.polylines(k,[t.pts(c)],True,255,int(20*S),cv2.LINE_AA,4); k=k.astype(np.float32)/255*(1-fura)*m
    dentro=cv2.GaussianBlur(m,(0,0),5*S)*fura; t.over(np.zeros(3,np.float32),np.clip(dentro*1.5,0,.8)*.75)       # sombra do tecido no pelo
    t.escurece(cv2.GaussianBlur(k,(0,0),2*S)*(m-k).clip(0,1)*.55); d,sp,_=volume(k,4,achata=.8); t.over(LA(l*.82+d*.26-.09),k)
    n=np.gradient(c,axis=0); n/=np.maximum(np.linalg.norm(n,axis=1,keepdims=True),1e-6); nn=np.stack([-n[:,1],n[:,0]],1)
    P=c-nn*7; seg=np.concatenate([[0],np.cumsum(np.linalg.norm(np.diff(P,axis=0),axis=1))]); 
    for s0 in np.arange(0,seg[-1]-4,9.5):
        X=[np.interp(s0+z,seg,P[:,0]) for z in(0,2.5,5)]; Y=[np.interp(s0+z,seg,P[:,1]) for z in(0,2.5,5)]; t.over(C('#8a8a97'),t.traco(list(zip(X,Y)),1.3,(.01,.01),False)*.5)
    # furos das orelhas: barra fina na base
    for p in([(148,476),(172,440),(214,404),(268,368),(322,341)],[(420,338),(474,356),(520,392),(562,430),(592,476)]):
        k=t.traco(M(p),9,(.12,.12)); d,_,_=volume(k,4.5); t.over(LA(d*.8+.04),k)
    borda=np.clip(corpo-cv2.erode(corpo,np.ones((3,3)),iterations=int(5*S/1.5)),0,1); t.escurece(cv2.GaussianBlur(borda,(0,0),2*S)*.25)
    return t
def tapaolho():                                                      # no olho que não pisca na "Piscadinha": coberto o outro, a piscada sumiria
    t=Tela(-40,60,520,430); cab=t.amostra(CABECA)[...,3]; LA=lambda l: rampa(l,*map(C,COURO),C('#cdbfee'))
    cx,cy=150,281; B=[(-74,-34),(-44,-58),(2,-66),(50,-54),(76,-24),(72,20),(44,56),(4,72),(-36,60),(-68,24)]; m=t.forma([(cx+x,cy+y) for x,y in B])
    for p in([(cx-66,cy-30),(56,262),(18,284),(-10,306)],[(cx+58,cy-46),(258,192),(322,138),(384,84)]):                     # tira
        f=t.traco(p,12,(.01,.01))*cab; t.sombra(f,1,5,4,.6); d,sp,_=volume(f,5.5); t.over(np.clip(LA(d*.88+.06)+(sp**26)[...,None]*.14,0,1),f)
    t.sombra(m,2,8,6,.7); d,sp,_=volume(m,40,.3); l=d*.80+.05+t.ruido(1.2,3)*.022+t.ruido(9,7)*.03; t.over(np.clip(LA(l)+(sp**22)[...,None]*.16,0,1),m)
    borda=np.clip(m-cv2.erode(m,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(2*int(7*S)+1,)*2)),0,1); d,sp,_=volume(borda,3.6); t.over(LA(d*.9+.10),borda)
    c=curva([(cx+x*.83,cy+3+y*.83) for x,y in((x,y-3) for x,y in B)],True,16); seg=np.concatenate([[0],np.cumsum(np.linalg.norm(np.diff(c,axis=0),axis=1))])
    for s0 in np.arange(0,seg[-1]-6,13): t.over(C('#f2dfb8'),t.traco([(np.interp(s0+z,seg,c[:,0]),np.interp(s0+z,seg,c[:,1])) for z in(0,3.5,7)],2.6,(.05,.05),False)*.92)
    caveira(t,cx+1,cy+3,.74,2); return t
ROSTO=dict(escuros=escuros,redondos=redondos,coracoes=coracoes,estrelas=estrelas,balaclava=balaclava,tapaolho=tapaolho)
# ------------------------------------------------------------------ pescoço (fica embaixo do queixo: a cabeça vem por cima)
def peito(): return Tela(60,395,420,660)
def queixo_sombra(t,m,op=.55): q=ss(34,-4,t.Y-(425-((t.X-238)/150)**2*17)); t.escurece(q*m*op)
def coleira(t,cor,w=17,desce=26,gr=.02):
    p=[(238+130*u,452-desce*abs(u)**2.2) for u in np.linspace(-1,1,13)]; m=t.traco(p,w,(.01,.01)); t.sombra(m,0,5,4,.55); d,_,_=volume(m,w/2); d=d*(1-.45*np.clip(np.abs(t.X-238)/130-.35,0,1)); t.over(cor(d+t.ruido(2,2)*gr),m); return m,p
def borboleta(cor=None,fita=True):
    t=peito(); X,Y=t.X,t.Y; cor=cor or (lambda l: rampa(l,C('#683a0e'),C('#d69630'),C('#facd68'),C('#fff4ce'))); G=t.ruido(1.5,1)*.6+t.ruido(9,3)*.7
    kx,ky,gi=238,457,math.radians(2); dx=(X-kx)*math.cos(gi)+(Y-ky)*math.sin(gi); dy=-(X-kx)*math.sin(gi)+(Y-ky)*math.cos(gi)
    cy=-31*(np.abs(dx)/128)**2.2; ft=(dy-cy)/8.5; fa=ss(1.05,.95,np.abs(ft))*ss(131,124,np.abs(dx)); fl=.42-.26*np.abs(ft)-.24*(np.abs(dx)/128)+G*.02
    asa=np.abs(dx); s=np.clip((asa-8)/70,0,1); lado=np.sign(dx); meia=(9+25*ss(0,.75,s)+1.5*np.sin(s*7))*np.sqrt(np.clip(1-np.clip((s-.80)/.2,0,1)**2.6,0,1)); eixo=-1.5+5*s*s
    q=(dy-eixo)/np.maximum(meia,.1); la=ss(1+.8/np.maximum(meia,1),1-.8/np.maximum(meia,1),np.abs(q))*(asa>4)*(s<1); dob=np.cos(q*math.pi*2.3+.5*lado+s*1.3)*(1-s)**1.1
    ll=.50+.20*dob-.20*q-.22*(1-ss(0,.32,s))+.16*np.exp(-((q+.42-.12*s)/.20)**2)*ss(.25,.6,s)-.14*ss(.55,1,np.abs(q))-.16*ss(.86,1,s)+G*.02-.05*lado
    nx,ny=dx/14.5,dy/17.5; nd=(np.abs(nx)**2.6+np.abs(ny)**2.6)**(1/2.6); na=ss(1.05,.96,nd); nl=.50-.26*nx-.24*ny+.08*np.cos(nx*8+ny)-.25*ss(.65,1,nd)+G*.02
    lm=np.maximum(la,na)
    if fita: t.sombra(fa,0,4,4,.5); t.over(cor(fl),fa)
    t.sombra(lm,0,8,7,.65); t.sombra(lm,0,2,2,.45); t.over(cor(ll),la); t.escurece(cv2.GaussianBlur(na,(0,0),3*S)*la*(1-na)*.45); t.over(cor(nl),na); queixo_sombra(t,np.maximum(fa,lm)); return t
def guizo():
    t=peito(); V=lambda l: rampa(l,C('#4d0713'),C('#d02238'),C('#ff7a7a')); m,p=coleira(t,V,20); 
    for k in(-6,6): t.over(C('#ffd9a0'),t.traco(np.asarray(p)+[0,k],1.5,(.02,.02))*m*.7)
    queixo_sombra(t,m); cx,cy=238,480; b=t.elipse(cx,cy,25,24); t.sombra(b,1,7,6,.6); a=t.elipse(cx,cy-25,8,7); d,_,_=volume(np.clip(a-t.elipse(cx,cy-25,4,3.5),0,1),3); t.over(ouro(d+.1),np.clip(a-t.elipse(cx,cy-25,4,3.5),0,1))
    d,sp,_=volume(b,24); l=d*.95+t.ruido(4,4)*.012; t.over(np.clip(ouro(l)+(sp**60)[...,None]*.7,0,1),b); f=t.traco([(cx-25,cy-2),(cx,cy+5),(cx+25,cy-2)],7,(.02,.02))*b; d2,_,_=volume(f,3.5); t.over(ouro(d2*.9),f); t.escurece(cv2.GaussianBlur(np.roll(f,4*S,0),(0,0),1.5*S)*b*(1-f)*.5)
    t.over(C('#3a1d04'),t.elipse(cx,cy+13,4,4)); t.over(C('#3a1d04'),t.traco([(cx,cy+13),(cx,cy+23)],3)*b); t.over(np.ones(3,np.float32),t.elipse(cx-9,cy-12,6,4,-.6)*.85); return t
def cachecol():
    t=peito(); q=np.random.default_rng(2)
    def malha(m,R,ang,passo=15,cs=('#d8344a','#fff3e2'),orig=(238,450),radial=False):
        d,sp,_=volume(m,R); c,s=math.cos(ang),math.sin(ang); u=((t.X-orig[0])*c+(t.Y-orig[1])*s); v=(-(t.X-orig[0])*s+(t.Y-orig[1])*c)
        if radial: u=np.arctan2(t.X-238,t.Y-330)*150; v=np.hypot(t.X-238,t.Y-330)
        fx=ss(-.08,.08,np.sin(2*math.pi*u/(passo*2.6))); pt=.5+.5*np.cos(2*math.pi*(u/7+np.abs(((v/6)%1)-.5)*1.1)); l=d*.95+.02+(pt-.5)*.13+t.ruido(1.2,6)*.02
        t.over(mix(tecido(cs[0],l),tecido(cs[1],l,.45),fx),m)
    pt=t.forma([(150,470),(196,480),(200,520),(198,566),(196,592),(148,590),(144,560),(146,515)]); t.sombra(pt,3,6,6,.5)
    for x in np.linspace(151,194,11): f=t.traco([(x,586),(x+q.normal(0,1.5),603),(x+q.normal(0,3),618)],4.6,(.05,.3)); d,_,_=volume(f,2.3); t.over(tecido('#d8344a' if int(x)%2 else '#fff3e2',d),f)
    malha(pt,18,math.pi/2,12); t.escurece(cv2.GaussianBlur(t.forma([(120,455),(240,470),(240,497),(120,488)]),(0,0),6*S)*pt*.55)
    m=t.forma([(100,414),(108,452),(140,482),(190,497),(238,501),(288,497),(338,480),(368,452),(377,414),(340,405),(238,415),(136,405)]); t.sombra(m,0,8,7,.5); malha(m,30,0,radial=True)
    k=t.traco([(112,436),(160,462),(238,473),(316,462),(366,436)],5,(.1,.1)); t.escurece(cv2.GaussianBlur(k,(0,0),2.4*S)*m*.5); queixo_sombra(t,m,.6); return t
def bandana():
    t=peito(); m=t.forma([(102,416),(120,440),(150,470),(196,520),(230,556),(240,560),(250,555),(286,516),(330,468),(358,440),(376,416),(330,430),(238,440),(146,430)]); t.sombra(m,1,8,7,.55); d,_,_=volume(m,26); X,Y=t.X,t.Y; AZ=lambda l: tecido('#2f7de0',l)
    l=d*.9+.03+t.ruido(1.4,3)*.018
    for p in([(238,560),(214,500),(170,452)],[(240,560),(250,500),(300,452)],[(238,556),(234,500),(238,448)]): k=cv2.GaussianBlur(t.traco(p,9,(.6,.1)),(0,0),3*S); l=l-k*.16; l=l+cv2.GaussianBlur(t.traco(np.asarray(p)+[-9,0],7,(.6,.1)),(0,0),3*S)*.12
    rgb=AZ(l); u=(X-238)/21; v=(Y-440)/19; lin=np.floor(v); uu=u+.5*(lin%2); r=np.hypot((uu%1-.5)*21,(v%1-.5)*19); b=ss(5.2,4.2,r); rgb=mix(rgb,tecido('#ffffff',l,.5),b); t.over(rgb,m)
    e=np.clip(m-t.forma([(112,418),(126,440),(156,468),(200,514),(230,545),(240,549),(249,544),(281,510),(324,466),(350,440),(366,418),(330,425),(238,434),(146,425)]),0,1); t.over(AZ(d*.6),e*.6)
    dob=t.forma([(100,412),(118,436),(160,455),(238,464),(316,454),(360,436),(377,412),(330,424),(238,436),(146,424)]); t.escurece(cv2.GaussianBlur(np.roll(dob,5*S,0),(0,0),3*S)*m*.45); d,_,_=volume(dob,11); t.over(AZ(d*.95),dob); queixo_sombra(t,np.maximum(m,dob),.6); return t
def medalha():
    t=peito(); 
    for sg in(-1,1):
        P=[(238+sg*122,420),(238+sg*98,430),(238+sg*4,544),(238+sg*22,552),(238+sg*112,446)]; m=t.forma(P,False); t.sombra(m,1,5,5,.5); d,_,_=volume(m,8); a=(np.abs(t.X-238)-(554-t.Y)*.86); t.over(mix(tecido('#2457c5',d*.9+.1),tecido('#ffffff',d*.9+.1,.5),ss(-1,1,a+16)*ss(1,-1,a+7)),m); queixo_sombra(t,m,.6)
    cx,cy=238,573; an=t.elipse(cx,cy-37,9,9); t.over(ouro(np.full_like(t.X,.5)),np.clip(an-t.elipse(cx,cy-37,5,5),0,1)); b=t.elipse(cx,cy,36,36); t.sombra(b,1,7,6,.6); d,sp,_=volume(b,9); l=d*.9+.06+.10*np.sin((t.X+t.Y)*.05); t.over(np.clip(ouro(l)+(sp**40)[...,None]*.4,0,1),b)
    k=np.clip(t.elipse(cx,cy,28,28)-t.elipse(cx,cy,26,26),0,1); t.over(C('#7a4a0c'),k*.8); P=[]
    for j in range(10): a=-math.pi/2+j*math.pi/5; q=(20 if j%2==0 else 9); P.append((cx+math.cos(a)*q,cy+1+math.sin(a)*q))
    e=t.forma(P,False); t.escurece(cv2.GaussianBlur(np.roll(e,2*S,0),(0,0),1.5*S)*b*.5); d,_,_=volume(e,6); t.over(ouro(d*.8+.28),e); t.over(np.ones(3,np.float32),t.forma([(cx-34,cy+2),(cx+2,cy-34),(cx+10,cy-34),(cx-34,cy+12)],False)*b*.28); return t
PESCOCO=dict(borboleta=borboleta,guizo=guizo,cachecol=cachecol,bandana=bandana,medalha=medalha)
# ------------------------------------------------------------------ roupas (vestidas no corpo, com mangas nas patas da frente)
def fonte(tam):
    import io; from fontTools.ttLib import TTFont; import PIL.ImageFont as F
    f=TTFont(RAIZ/'assets/overlay/fredoka.woff2'); f.flavor=None; b=io.BytesIO(); f.save(b); b.seek(0); return F.truetype(b,tam)
def corpo_t(): return Tela(70,395,440,740)
TRONCO=[(101,418),(98,452),(103,492),(110,528),(118,566),(128,598),(140,622),(236,626),(240,600),(246,626),(336,622),(350,596),(364,562),(378,518),(388,478),(386,446),(376,418),(320,412),(238,418),(158,412)]
def pernas(fim,larg=0): f=fim; return [(118,540),(127,590),(139,630),(149,f),(192,f+7),(236,f+1),(238,640),(240,596),(200,545)],[(243,596),(243,640),(243,f+1),(286,f+7),(330,f-2),(340,630),(356,586),(372,536),(290,540)]
def veste(t,cor,fim=664,tex=None,punho=None,gola=None,seed=3):
    tr=t.forma(TRONCO)*ss(fim-4,fim-10,t.Y); pe,pd=pernas(fim); e,d_=t.forma(pe),t.forma(pd); tudo=np.maximum(np.maximum(tr,e),d_); g=t.amostra(CORPO)[...,3]
    t.sombra(tudo,2,5,6,.45); t.o*=ss(.02,.6,cv2.GaussianBlur(g,(0,0),2*S))[...,None]                     # a sombra só cai no gato
    dt,_,_=volume(tr,78,.42,.8); l=cv2.GaussianBlur(dt,(0,0),5*S)*.72+.20
    for p,w,k in(([(238,600),(212,566),(170,530)],14,.20),([(242,600),(272,566),(322,528)],14,.20),([(130,560),(128,510),(142,470)],13,.13),([(362,556),(364,508),(344,468)],13,.15),([(206,520),(238,532),(276,520)],10,.09)):
        l=l-cv2.GaussianBlur(t.traco(p,w),(0,0),4.5*S)*k; l=l+cv2.GaussianBlur(t.traco(np.asarray(p)+[-3,-13],w),(0,0),4.5*S)*k*.6
    gr=t.ruido(1.3,seed)*.010+t.ruido(12,seed+1)*.010; t.over(cor(l+gr,t.X,t.Y),tr)
    for m,sx in((e,-1),(d_,1)):
        so=cv2.GaussianBlur(np.roll(m,(0,0),(0,1)),(0,0),6*S); t.escurece(so*tr*(1-m)*ss(560,620,t.Y)*.30)
        dm,_,_=volume(m,44,.36,.9); up=ss(556,628,t.Y); l2=cv2.GaussianBlur(dm,(0,0),3*S)*.74+.19
        for y in(fim-26,fim-48): q=[(150 if sx<0 else 250,y+4),(190 if sx<0 else 290,y+10),(232 if sx<0 else 330,y)]; l2=l2-cv2.GaussianBlur(t.traco(q,6),(0,0),2.4*S)*.13; l2=l2+cv2.GaussianBlur(t.traco(np.asarray(q)+[0,-7],6),(0,0),2.4*S)*.09
        t.over(cor(l2+gr,t.X,t.Y),m*up*ss(fim+7,fim+3,t.Y))
        if punho:
            a,b=143-(664-fim)*.26,334+(664-fim)*.26; c=t.forma([(a-2,fim-14),(190,fim-7),(239,fim-13),(240,fim+3),(190,fim+12),(a+2,fim+6)] if sx<0 else [(240,fim-13),(286,fim-7),(b+2,fim-16),(b-1,fim+5),(286,fim+12),(240,fim+3)]); t.sombra(c,0,4,3,.35); t.o*=1; dc,_,_=volume(c,10); t.over(punho(dc*.95+.05+.09*np.cos(t.X*2*math.pi/6.2),t.X,t.Y),c)
    vao=t.traco([(240,592),(240,630),(240,fim)],7,(.5,.02)); t.escurece(cv2.GaussianBlur(vao,(0,0),2.5*S)*tudo*.6)
    return tudo
def gola_rib(t,cor,alt=18): 
    m=t.forma([(103,408),(108,430),(150,452),(238,462),(326,452),(368,430),(374,408),(238,418)]); t.sombra(m,0,5,4,.4); d,_,_=volume(m,alt*.7); t.over(cor(d*.95+.05+.08*np.cos(np.arctan2(t.X-238,t.Y-300)*92),t.X,t.Y),m); return m
def moletom():
    t=corpo_t(); R=lambda l,X,Y: tecido('#b98be8',l); tudo=veste(t,R,punho=lambda l,X,Y:tecido('#a273d8',l))
    c=coracao(t,238,540,27); t.over(C('#ffffff'),c*.92*1); t.escurece(cv2.GaussianBlur(np.clip(c-coracao(t,236,538,25),0,1),(0,0),1*S)*c*.25)
    g=t.forma([(92,408),(90,436),(112,462),(168,478),(212,474),(238,466),(264,474),(310,478),(366,462),(388,436),(386,408),(330,420),(238,424),(146,420)]); t.sombra(g,0,8,6,.45); d,_,_=volume(g,24); t.over(R(d*.96+.03+t.ruido(1.3,9)*.018,0,0),g)
    d1=t.forma([(140,424),(196,440),(238,446),(280,440),(336,424),(290,456),(238,464),(186,456)]); t.escurece(cv2.GaussianBlur(d1,(0,0),4*S)*g*.45)
    for sg in(-1,1):
        p=[(238+sg*22,466),(238+sg*27,490),(238+sg*24,514 if sg<0 else 508)]; q=t.traco(p,5.5,(.02,.02)); t.sombra(q,1,3,2,.4); d,_,_=volume(q,2.7); t.over(tecido('#ffffff',d,.5),q); e=t.elipse(p[-1][0],p[-1][1]+5,4,7); d,_,_=volume(e,4); t.over(tecido('#f5edff',d,.45),e); t.over(ouro(np.full_like(t.X,.55)),t.elipse(238+sg*22,466,5,5)); t.over(C('#5c3a86'),t.elipse(238+sg*22,466,2.4,2.4))
    queixo_sombra(t,g,.6); return t
def sueter():
    t=corpo_t()
    def M(l,X,Y):
        u=X/7.2; v=Y/6.6; tr=np.abs((u%1)-.5)*2; pt=.5+.5*np.cos(2*math.pi*(v+tr*.55)); l=l+(pt-.5)*.15-.10*ss(.86,1,tr)
        r=tecido('#c8283c',l); br=tecido('#fff4e6',l,.45); f=(np.floor(v)%1)*0; y=Y; b=ss(-.5,.5,np.minimum(y-508,560-y)/2.2); r=mix(r,br,b)
        i=np.floor(u); j=np.floor((Y-508)/6.6); cel=(i%10); H=np.array([[0,1,1,0,0,1,1,0],[1,1,1,1,1,1,1,1],[1,1,1,1,1,1,1,1],[0,1,1,1,1,1,1,0],[0,0,1,1,1,1,0,0],[0,0,0,1,1,0,0,0]],np.float32)
        ok=(cel<8)&(j>=1)&(j<7); h=np.zeros_like(l); h[ok]=H[(j[ok]-1).astype(int),cel[ok].astype(int)]; r=mix(r,tecido('#c8283c',l),h*b)
        for yy in(498,570): r=mix(r,br,ss(-.5,.5,(3.3-np.abs(Y-yy))/1.2))
        return r
    veste(t,M,punho=lambda l,X,Y:tecido('#fff4e6',l,.45)); g=gola_rib(t,lambda l,X,Y:tecido('#fff4e6',l,.45),24); queixo_sombra(t,g,.6); return t
def camisa():
    t=corpo_t(); A=lambda l,X,Y: tecido('#ffd21f',l,.42); V=lambda l,X,Y: tecido('#12904a',l); veste(t,A,fim=618,punho=V)
    import PIL.ImageDraw as D
    im=Image.new('L',(t.w,t.h)); f=fonte(int(74*S)); D.Draw(im).text(((238-t.x0)*S,(524-t.y0)*S),'10',font=f,fill=255,anchor='mm'); n=np.asarray(im).astype(np.float32)/255; n2=cv2.dilate(n,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(4*S+1,4*S+1)))
    d=np.full_like(t.X,.72); t.over(tecido('#ffffff',d,.6),n2); t.over(tecido('#12904a',d*.8),n)
    g=t.forma([(100,408),(106,428),(150,450),(200,462),(238,482),(276,462),(326,450),(370,428),(376,408),(330,420),(276,440),(238,458),(200,440),(146,420)]); t.sombra(g,0,4,4,.35); d,_,_=volume(g,9); t.over(V(d*.95+.04+.05*np.cos(t.X*1.3),0,0),g); queixo_sombra(t,np.ones_like(t.X)*(t.o[...,3]>.9),.55); return t
def smoking():
    t=corpo_t(); N=lambda l,X,Y: rampa(l,C('#0d1226'),C('#34487e'),C('#8398d4')); veste(t,N,punho=None); X,Y=t.X,t.Y
    for c in([(146,652),(190,660),(235,653),(236,666),(190,674),(149,667)],[(244,653),(286,660),(331,650),(330,663),(286,674),(244,666)]): m=t.forma(c); d,_,_=volume(m,8); t.over(tecido('#ffffff',d*.9+.08,.5),m)
    p=t.forma([(150,408),(168,446),(205,520),(238,590),(271,520),(308,446),(328,408),(238,412)]); d,_,_=volume(p,40,.3); t.over(tecido('#ffffff',d*.9+.10,.5),p); 
    for k in(-22,-11,11,22): t.escurece(cv2.GaussianBlur(t.traco([(238+k*1.3,440),(238+k,500),(238+k*.35,575)],1.6,(.02,.3)),(0,0),.5*S)*p*.35)
    for y in(486,512,538): b=t.elipse(238,y,4.6,4.6); t.sombra(b,0,2,1.5,.4); d,sp,_=volume(b,4.5); t.over(rampa(d,C('#0a0a12'),C('#3b3f55'),C('#c7cbe0')),b)
    CE=lambda l: rampa(l,C('#0a0d1c'),C('#1b2546'),C('#7f93d6'))
    for sg in(-1,1):
        q=lambda P:[(238+sg*(x-238),y) for x,y in P]; m=t.forma(q([(142,408),(118,432),(124,470),(150,482),(140,502),(190,556),(236,600),(204,524),(172,450),(156,410)]),True,10); t.sombra(m,0,4,4,.45); d,sp,_=volume(m,14); t.over(np.clip(CE(d*.95+.02)+(sp**14)[...,None]*.16,0,1),m); t.escurece(cv2.GaussianBlur(t.traco(q([(150,482),(172,478)]),3),(0,0),.8*S)*m*.6)
    t.escurece(cv2.GaussianBlur(t.traco([(238,592),(239,606),(240,620)],5),(0,0),1.5*S)*.5); 
    l=t.forma([(304,508),(318,498),(334,500),(330,520),(312,524)]); d,_,_=volume(l,6); t.over(tecido('#e0304e',d,.4),l); queixo_sombra(t,t.o[...,3],.55); return t
def pirata():                                                        # casaco de capitão aberto sobre a camisa listrada
    t=corpo_t(); X,Y=t.X,t.Y; R=lambda l,X=0,Y=0: rampa(l,C('#2c0514'),C('#a81c40'),C('#f0688a')); BR=lambda l: tecido('#fff6e6',l,.45); ES=lambda P:[(476-x,y) for x,y in P]
    tudo=veste(t,R,fim=658)
    for pe in([(142,634),(190,644),(238,635),(238,660),(190,670),(145,661)],[(242,635),(286,643),(334,631),(332,658),(286,669),(242,660)]):       # punhos virados, com renda embaixo
        q=np.asarray(pe,float); x0,x1=q[:,0].min(),q[:,0].max()
        for i,x in enumerate(np.linspace(x0+7,x1-7,8)): b=t.elipse(x,668+5*math.sin((x-x0)/(x1-x0)*math.pi),8,9); t.sombra(b,0,2,2,.35); d,_,_=volume(b,7); t.over(BR(d*.9+.08),b)
        m=t.forma(pe); t.sombra(m,0,4,3,.4); d,_,_=volume(m,12); t.over(R(d*.92+.08),m)
        for a,b,c_,dy in((0,1,2,3.5),(5,4,3,-3.5)): g=t.traco([q[a]+[0,dy],q[b]+[0,dy],q[c_]+[0,dy]],5,(.02,.02)); d,sp,_=volume(g,2.5); t.over(ouro(d*.95+.04),g)
    cam=t.forma([(170,404),(172,452),(180,505),(185,556),(238,562),(291,556),(296,505),(304,452),(306,404),(238,412)]); d,_,_=volume(cam,54,.3)
    l=d*.72+.20-cv2.GaussianBlur(t.traco([(238,440),(234,500),(238,560)],9),(0,0),4*S)*.12+t.ruido(1.3,4)*.014; f=ss(-.10,.10,np.sin((Y-6*((X-238)/60)**2-420)*2*math.pi/27)); t.over(mix(BR(l),tecido('#22335f',l,.35),f),cam)
    dec=t.forma([(196,404),(214,440),(238,462),(262,440),(280,404),(238,410)]); t.over(np.zeros(3,np.float32),dec*0)
    for lado in(0,1):                                                 # lapelas com galão dourado
        q=(lambda P:P) if lado==0 else ES
        lp=t.forma(q([(128,404),(108,434),(116,470),(134,492),(168,530),(190,566),(196,540),(186,490),(178,446),(176,404)])); t.sombra(lp,0,4,5,.55); d,sp,_=volume(lp,17,.24,.8); t.over(np.clip(R(d*.92+.07+t.ruido(1.3,6)*.014)+(sp**20)[...,None]*.10,0,1),lp)
        g=t.traco(q([(177,408),(180,448),(188,492),(197,540),(193,566)]),6.5,(.02,.02)); g2=t.traco(q([(112,432),(119,468),(137,490),(170,528),(191,563)]),5,(.02,.02))
        for k,w in((g,3.2),(g2,2.5)): t.sombra(k,0,2,2,.4); d,sp,_=volume(k,w); t.over(np.clip(ouro(d*.94+.03)+(sp**30)[...,None]*.3,0,1),k)
        for x,y in((146,452),(156,484),(172,514)): x,y=q([(x,y)])[0]; b=t.elipse(x,y,7.6,7.6); t.sombra(b,0,3,2.2,.5); d,sp,_=volume(b,7); t.over(np.clip(ouro(d+.04)+(sp**40)[...,None]*.5,0,1),b); t.over(C('#7a4a0c'),np.clip(t.elipse(x,y,4.8,4.8)-t.elipse(x,y,3.6,3.6),0,1)*.6)
    ci=[(108,536),(140,548),(190,556),(238,558),(286,556),(336,547),(374,533)]; c=t.traco(ci,27,(.01,.01))*tudo; t.sombra(c,0,5,4,.55); d,sp,_=volume(c,12); CO=lambda l: rampa(l,C('#15100c'),C('#463a2c'),C('#a28f70')); t.over(np.clip(CO(d*.9+.06+t.ruido(1.2,9)*.03)+(sp**26)[...,None]*.12,0,1),c)
    for dy in(-8.6,8.6):
        P=curva(np.asarray(ci,float)+[0,dy],False,14); s=np.concatenate([[0],np.cumsum(np.linalg.norm(np.diff(P,axis=0),axis=1))])
        for z in np.arange(4,s[-1]-6,9): t.over(C('#e8c892'),t.traco([(np.interp(z+k,s,P[:,0]),np.interp(z+k,s,P[:,1])) for k in(0,2.5,5)],1.5,(.05,.05),False)*c*.75)
    bx,by=238,557; fo=ss(.35,.65,cv2.GaussianBlur(t.forma([(bx-27,by-23),(bx+27,by-23),(bx+27,by+23),(bx-27,by+23)],False),(0,0),2.4*S)); de=ss(.35,.65,cv2.GaussianBlur(t.forma([(bx-16,by-12.5),(bx+16,by-12.5),(bx+16,by+12.5),(bx-16,by+12.5)],False),(0,0),1.4*S)); a=np.clip(fo-de,0,1)
    t.sombra(fo,0,4,3.5,.55); t.over(CO(np.full_like(X,.30)),de); d,sp,_=volume(a,5.4); t.over(np.clip(ouro(d*.95+.05)+(sp**34)[...,None]*.5,0,1),a); pn=t.traco([(bx-15,by),(bx+20,by)],5.5,(.02,.2)); t.sombra(pn,0,2,1.6,.5); d,_,_=volume(pn,2.6); t.over(ouro(d+.05),pn)
    queixo_sombra(t,t.o[...,3],.55); return t
ROUPA=dict(moletom=moletom,sueter=sueter,camisa=camisa,smoking=smoking,pirata=pirata)
# ------------------------------------------------------------------ costas (atrás do corpo)
def capa():
    t=Tela(-120,380,620,765); m=t.forma([(110,410),(74,470),(38,560),(2,660),(-34,742),(30,752),(80,738),(130,750),(238,744),(330,752),(392,738),(440,752),(500,742),(548,748),(500,650),(452,560),(410,470),(368,410),(238,400)]); d,_,_=volume(m,60,.25); l=d*.75+.12
    for x0,x1 in((104,-2),(108,40),(114,92),(368,398),(374,450),(376,508)): p=[(x0,440),((x0*1.2+x1*.8)/2,560),(x1,748)]; l=l-cv2.GaussianBlur(t.traco(p,16,(.5,.02)),(0,0),6*S)*.36; l=l+cv2.GaussianBlur(t.traco(np.asarray(p)+[-20,0],14,(.5,.02)),(0,0),6*S)*.26
    t.over(rampa(l+t.ruido(1.5,2)*.012,C('#4a0410'),C('#d3192f'),C('#ff6d64')),m); return t
def capa_frente():
    t=peito(); m,p=coleira(t,ouro,13); queixo_sombra(t,m); 
    for sg in(-1,1): e=t.elipse(238+sg*58,447,12,12); t.sombra(e,0,4,4,.5); d,sp,_=volume(e,10); t.over(np.clip(ouro(d)+(sp**40)[...,None]*.5,0,1),e); t.over(tecido('#d3192f',d),t.elipse(238+sg*58,447,6.5,6.5))
    return t
def asas():
    t=Tela(-128,330,725,700); B=lambda l: rampa(l,C('#8f93b8'),C('#e6e8f6'),C('#ffffff'))
    for sg in(-1,1):
        bx,by=(128,520) if sg<0 else (352,520); q=lambda x,y:(bx+sg*x,by+y)
        for fila,(n,L,w,a0,a1) in enumerate(((8,205,34,-68,26),(7,150,32,-66,20),(6,98,30,-62,14))):
            for i in range(n):
                a=math.radians(a0+(a1-a0)*i/(n-1)); k=1-.42*(i/(n-1))**1.3; c,s=math.cos(a),math.sin(a); o=(6+i*2,-4+i*3); P=[(0,-w*.25),(L*k*.5,-w*.52),(L*k*.9,-w*.34),(L*k,0),(L*k*.9,w*.34),(L*k*.5,w*.48),(0,w*.25)]
                m=t.forma([q(o[0]+x*c-y*s,o[1]+x*s+y*c) for x,y in P]); t.sombra(m,0,3,3,.28); d,_,_=volume(m,14); t.over(B(d*.92+.10+t.ruido(5,i+fila)*.012),m); r=[q(o[0]+x*c,o[1]+x*s) for x in(0,L*k*.5,L*k*.9)]; t.escurece(cv2.GaussianBlur(t.traco(r,2,(.1,.4)),(0,0),.7*S)*m*.22)
    return t
COSTAS=dict(capa=capa,asas=asas)
