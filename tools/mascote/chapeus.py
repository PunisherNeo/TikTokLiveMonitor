from motor import *
from corpo import partes
CABECA=partes()[2]
def rot(cx,cy,g):                                                    # coordenadas do chapéu -> desenho
    a=math.radians(g); c,s=math.cos(a),math.sin(a); return lambda P:[(cx+x*c-y*s,cy+x*s+y*c) for x,y in P]
def pelo_na_borda(t,borda,prof=(1,9),alt=(3,13),n=230,abre=.75,topo=.55):   # pelo do próprio gato por cima da borda
    b=curva(borda,False,20); L=[]; x0,x1=b[0][0],b[-1][0]
    for _ in range(n):
        x,y=b[rng.integers(0,len(b))]; k=(x-(x0+x1)/2)/((x1-x0)/2); p=rng.uniform(*prof)
        L.append((x+rng.normal(0,1.5),y+p,-math.pi/2+k*abre+rng.normal(0,.22),p+rng.uniform(*alt),rng.uniform(2.2,4.6),rng.normal(.1,.25)))
    m=cv2.GaussianBlur(t.tufos(L),(0,0),.8); g=t.amostra(CABECA); t.over(g[...,:3]/np.maximum(g[...,3:],.02)*.9,m*ss(.2,.9,g[...,3])*ss(0,.15,cv2.GaussianBlur(t.o[...,3],(0,0),S*1.5)))
def sombra_na_testa(t,m,op=.55): g=t.amostra(CABECA)[...,3]; k=cv2.GaussianBlur(np.roll(m,(9*S,4*S),(0,1)),(0,0),7*S)*op; t.over(np.zeros(3,np.float32),k*g)
def pompom(t,px,py,r,cor,n=950,seed=5):
    q=np.random.default_rng(seed); T=[]
    for cam in range(3):
        for _ in range(n//3):
            a=q.uniform(0,2*math.pi); d=q.uniform(0,1)**.6*(1-cam*.27)*r*.62; x,y=px+math.cos(a)*d*.85,py+math.sin(a)*d*.85
            T.append((fio(x,y,a+q.normal(0,.35),q.uniform(.4,.62)*r*(1-cam*.1),q.uniform(.07,.12)*r+.6,q.normal(0,.5)),.44+.13*cam-.30*(math.sin(a)*.75+math.cos(a)*.45)*d/(r*.62)+q.normal(0,.07)))
    for p,l in T:
        P=t.pts(p); x0,y0=np.maximum(P.min(0)//16-3,0); x1,y1=P.max(0)//16+4
        if x1<=x0 or y1<=y0: continue
        m=np.zeros((y1-y0,x1-x0),np.uint8); cv2.fillPoly(m,[P-np.array([x0,y0])*16],255,cv2.LINE_AA,4); z=t.o[y0:y1,x0:x1]; m=m[:z.shape[0],:z.shape[1]].astype(np.float32)[...,None]/255
        z[...,:3]=cor(np.array([[np.clip(l,.05,.86)]],np.float32))[0,0]*m+z[...,:3]*(1-m); z[...,3:]=m+z[...,3:]*(1-m)
pelucia=lambda l: rampa(l,C('#8d8aa3'),C('#dedbe8'),C('#ffffff'))
def faixa_fofa(t,p,w,cor=pelucia,seed=8):                             # barra de pelúcia
    q=np.random.default_rng(seed); c=curva(p,False,40); c=c[np.linspace(0,len(c)-1,46).astype(int)]
    m=t.traco(p,w,(.05,.05)); d,_,_=volume(m,w*.45); t.over(cor(d*.9+.05),m)
    for cam in(0,1,2):
        for i in q.permutation(len(c)):
            x,y=c[i]
            for _ in range(7):
                a=q.uniform(0,2*math.pi); d=q.uniform(0,.42)*w*(1-.2*cam); xx,yy=x+math.cos(a)*d,y+math.sin(a)*d; l=.5+.10*cam-.42*math.sin(a)*d/(w*.42)*.8-.12*math.cos(a)*d/(w*.42)+q.normal(0,.05)
                P=t.pts(fio(xx,yy,a+q.normal(0,.4),q.uniform(.14,.24)*w,q.uniform(2,3.4),q.normal(0,.6))); x0,y0=np.maximum(P.min(0)//16-3,0); x1,y1=P.max(0)//16+4
                k=np.zeros((y1-y0,x1-x0),np.uint8); cv2.fillPoly(k,[P-np.array([x0,y0])*16],255,cv2.LINE_AA,4); z=t.o[y0:y1,x0:x1]; k=k[:z.shape[0],:z.shape[1]].astype(np.float32)[...,None]/255
                z[...,:3]=cor(np.array([[np.clip(l,.08,.97)]],np.float32))[0,0]*k+z[...,:3]*(1-k); z[...,3:]=k+z[...,3:]*(1-k)
def nova(): return Tela(-90,-235,570,330)
def pinta(t,m,cor,R,k=1,gr=.02,seed=1,brilho=0,achata=1):
    d,sp,nz=volume(m,R,achata=achata); l=d*k+t.ruido(1.3,seed)*gr+t.ruido(9,seed+1)*gr*.8; rgb=cor(l)
    if brilho: rgb=np.clip(rgb+(sp**38)[...,None]*brilho,0,1)
    t.over(rgb,m); return d,sp
# ---------------------------------------------------------------- chapéus
def festa():
    t=nova(); X,Y=t.X,t.Y; bx,by,inc,R,HH,ry=259,138,math.radians(9),67,198,18; ca,sa=math.cos(inc),math.sin(inc); lx=(X-bx)*ca+(Y-by)*sa; ly=(X-bx)*sa-(Y-by)*ca; v=ly/HH
    for _ in range(12): r=np.maximum(R*(1-v),.01); u=np.clip(lx/r,-1,1); v=np.clip((ly+ry*(1-v)*np.sqrt(1-u*u))/HH,-.2,1)
    r=np.maximum(R*(1-v),.01)*(1+.03*np.sin(v*math.pi)); u=lx/r; hat=ss(1+.9/r,1-.9/r,np.abs(u))*ss(-.004,.004,v)*(v<.995); u=np.clip(u,-1,1); th=np.arcsin(u); G=t.ruido(1.5,1)*.6+t.ruido(9,3)*.7
    l=.16+.62*np.clip(np.cos(th+.62),0,1)**1.25+.10*ss(.55,1,u); l=l*(.72+.28*ss(0,.35,v))+G*.02; AZ=lambda l: rampa(l,C('#0c1030'),C('#283c92'),C('#708ce2'))
    f=(v*3.1+th/(2*math.pi)*1.15+.12)%1; W=.33; fita=ss(0,.012,f)*ss(W,W-.012,f); br=np.clip(np.cos((th+.5)*1.5),0,1)**10; OU=lambda l: rampa(l,C('#683a0e'),C('#d69630'),C('#facd68'),C('#fff4ce'))
    cor=mix(AZ(l*1.05),OU(l*.95+.10+br*.32),fita); so=np.maximum(ss(W+.07,W,f)*(f>W),ss(.93,1,f)); cor=cor*(1-.35*(so*(1-fita))[...,None])
    for t0,v0,k in((-.75,.40,6),(.25,.30,7),(.6,.50,5),(-.45,.17,5.5),(.75,.13,5)):
        g=(v0*3.1+t0/(2*math.pi)*1.15+.12)%1
        if g<W+.1 or g>.9: v0+=.13
        dx,dy=(th-t0)*r,(v-v0)*HH; a=np.arctan2(dx,dy); d=np.hypot(dx,dy); w=np.abs(((a/(2*math.pi)*5+.5)%1)-.5)*2; cor=mix(cor,OU(l+.32),ss(.5,-.5,d-k*(1-.55*w)))
    aro=ss(.105,.098,v); cor=mix(cor,OU(l*.9+.08+br*.4+.05*np.sin(v*620)),aro); cor*=(1-.45*(ss(.135,.105,v)*(1-aro)))[...,None]; cor*=(.55+.45*ss(-.01,.07,v))[...,None]
    sombra_na_testa(t,hat*(v<.5)); t.over(cor.clip(0,1),hat); B=[(bx+R*math.sin(a)*ca-ry*math.cos(a)*sa*-1*-1,by+R*math.sin(a)*sa+ry*math.cos(a)*ca) for a in np.linspace(-1.55,1.55,12)]
    pelo_na_borda(t,B); pompom(t,bx+HH*sa*.985,by-HH*ca*.985,25,OU); return t
def natal():
    t=nova(); r=rot(259,120,5); m=t.forma(r([(-92,8),(-84,-46),(-52,-104),(2,-142),(58,-140),(104,-104),(134,-52),(148,-6),(132,2),(112,-34),(96,-44),(94,-10),(90,10),(0,24)]))
    VE=lambda l: rampa(l,C('#4a0611'),C('#c0182c'),C('#ff5a5c')); sombra_na_testa(t,m*(t.Y>60)); pinta(t,m,VE,46,.95,.03,4)
    for p,w in(([(-60,-60),(-20,-92),(30,-104),(74,-92)],9),([(-30,-20),(20,-56),(66,-66),(96,-52)],8),([(60,-128),(92,-88),(112,-44)],8),([(-74,-20),(-58,-62),(-28,-96)],6)):
        k=cv2.GaussianBlur(t.traco(r(p),w),(0,0),2.4*S)*m; t.escurece(k*.42); h=cv2.GaussianBlur(t.traco(np.asarray(r(p))+[-2,-7],w*.7),(0,0),2*S)*m; t.over(C('#ff8a86'),h*.30)
    b=r([(-100,6),(-60,20),(0,27),(60,20),(100,4)]); k=cv2.GaussianBlur(np.roll(t.traco(b,38),-6*S,0),(0,0),5*S)*m; t.escurece(k*.5); sombra_na_testa(t,t.traco(b,34),.5)
    faixa_fofa(t,b,37); pelo_na_borda(t,r([(-96,22),(-50,37),(0,43),(50,37),(96,20)]),(1,6),(2,8),150); px,py=r([(142,8)])[0]; pompom(t,px,py,30,pelucia); return t
def coroa():
    t=nova(); r=rot(259,128,7); 
    tras=t.forma(r([(-74,-12),(-40,-26),(0,-30),(40,-26),(74,-12),(74,4),(-74,4)])); t.over(ouro(np.full_like(t.X,.22)),tras)
    f=[(-82,-2)]; ts=[(-88,-74),(-46,-88),(0,-100),(46,-88),(88,-74)]; vs=[(-62,-34),(-22,-40),(22,-40),(62,-34)]
    for i,p in enumerate(ts): f.append(p); f+= [vs[i]] if i<4 else []
    f+=[(82,-2),(76,18),(44,28),(0,32),(-44,28),(-76,18)]; m=t.forma(r(f),False); m=np.maximum(m*0,cv2.GaussianBlur(m,(0,0),1.2)); m=ss(.35,.65,m); sombra_na_testa(t,m)
    d,sp=pinta(t,m,ouro,13,.92,.015,3,.5); 
    X=((t.X-259)*math.cos(math.radians(7))+(t.Y-128)*math.sin(math.radians(7)))/84; t.escurece(m*(.42*np.clip(np.abs(X)-.35,0,1)+.10*np.clip(X,0,1)))
    for y,w in((-4,4),(24,5)):
        p=r([(-80,y-18 if y>0 else y),(-42,y-3),(0,y+2),(42,y-3),(80,y-18 if y>0 else y)]); k=t.traco(p,w)*m; t.over(C('#7a4a0c'),k*.6); t.over(C('#fff2bd'),t.traco(np.asarray(p)+[0,-2.6],2)*m*.8)
    for (x,y),c in zip(ts,('#ff5a7e','#5aa8ff','#ff5a7e','#5aa8ff','#ff5a7e')):
        px,py=r([(x,y-7)])[0]; b=t.elipse(px,py,9.5,9.5); d,sp,_=volume(b,9); t.over(ouro(d),b)
    for x,y,rx,ry,c in((0,12,13,10,'#e0244e'),(-42,8,9,8,'#2f6fe0'),(42,8,9,8,'#2f6fe0'),(-68,-1,6,6,'#25a56a'),(68,-1,6,6,'#25a56a')):
        px,py=r([(x,y)])[0]; t.over(C('#6b3f08'),t.elipse(px,py,rx+3,ry+3)); g=t.elipse(px,py,rx,ry); d,sp,_=volume(g,min(rx,ry)); t.over(tecido(c,d*1.05),g); t.over(np.ones(3,np.float32),t.elipse(px-rx*.32,py-ry*.38,rx*.28,ry*.2,-.5)*.9)
    pelo_na_borda(t,r([(-78,16),(-44,28),(0,33),(44,28),(78,16)])); return t
def bone():
    t=nova(); r=rot(256,140,5); V=lambda l: tecido('#e23b4e',l); 
    dom=t.forma(r([(-104,14),(-104,-34),(-78,-82),(-30,-108),(28,-108),(76,-84),(104,-36),(104,12),(60,26),(0,32),(-60,28)])); sombra_na_testa(t,dom); d,_=pinta(t,dom,V,72,.98,.022,6)
    for p in([(0,-110),(-6,-60),(-8,24)],[(-20,-108),(-58,-66),(-70,20)],[(20,-108),(56,-66),(64,20)]):
        q=r(p); t.escurece(cv2.GaussianBlur(t.traco(q,3,(.02,.02)),(0,0),.7*S)*dom*.55); t.over(C('#ffb3b6'),t.traco(np.asarray(q)+[-3,0],1.4,(.02,.02))*dom*.45)
    px,py=r([(0,-109)])[0]; b=t.elipse(px,py,11,6); d,_,_=volume(b,6); t.over(V(d+.1),b)
    p=t.elipse(*r([(-6,-34)])[0],25,21); d,_,_=volume(p,9); t.over(pelucia(d*.9+.1),p); 
    for x,y,a,bb in((-34,-62,8,11),(-16,-74,8.5,12),(5,-73,8.5,12),(23,-60,8,11)): e=t.elipse(*r([(x,y)])[0],a,bb,.0); d,_,_=volume(e,8); t.over(pelucia(d*.9+.1),e)
    ab=t.forma(r([(-108,10),(-60,22),(-6,27),(52,22),(106,8),(112,26),(84,52),(36,66),(-8,69),(-52,66),(-98,50),(-118,28)])); t.sombra(ab,2,9,6,.5); d,_=pinta(t,ab,lambda l:tecido('#c92c42',l),20,.96,.02,8,0,.8)
    for k in(.62,.80):
        q=r([(-104*k-8,30),(-60*k-6,26+34*k),(-6,28+38*k),(50*k,26+34*k),(104*k,28)]); t.over(C('#ffc4c6'),t.traco(q,1.5,(.02,.02))*ab*.5)
    t.escurece(cv2.GaussianBlur(t.traco(r([(-106,12),(-60,24),(-6,29),(52,24),(104,10)]),7,(.02,.02)),(0,0),2*S)*np.maximum(ab,dom)*.55); return t
def bruxa():
    t=nova(); r=rot(259,122,6); RX=lambda l: rampa(l,C('#1c0b38'),C('#5a2d9c'),C('#a984ee'))
    aba=t.elipse(*r([(0,6)])[0],150,31,math.radians(6)); sombra_na_testa(t,aba,.6); d,_=pinta(t,aba,RX,15,.95,.025,3); 
    m=t.forma(r([(-82,4),(-62,-52),(-38,-110),(-10,-164),(22,-204),(70,-222),(98,-206),(66,-192),(56,-160),(60,-108),(72,-50),(84,2),(44,14),(0,18),(-44,14)])); t.escurece(cv2.GaussianBlur(np.roll(m,5*S,0),(0,0),4*S)*aba*.55); pinta(t,m,RX,52,.96,.025,5)
    for p in([(-50,-84),(-10,-100),(40,-92)],[(-22,-146),(8,-150),(44,-138)],[(24,-198),(48,-190),(64,-196)],[(10,-40),(44,-54),(66,-46)]): q=r(p); t.escurece(cv2.GaussianBlur(t.traco(q,7),(0,0),2*S)*m*.45); t.over(C('#c9adff'),cv2.GaussianBlur(t.traco(np.asarray(q)+[-1,-6],5),(0,0),1.6*S)*m*.35)
    F=[(-79,-6),(-74,-32),(-36,-21),(0,-18),(38,-21),(75,-32),(82,-6),(42,8),(0,12),(-42,8)]; f=t.forma(r(F))*np.maximum(m,0); pinta(t,f,lambda l:rampa(l,C('#5a2b06'),C('#e88a1e'),C('#ffc46a')),14,.95,.02,9)
    cx,cy=r([(-4,-5)])[0]; b=t.forma([(cx-20,cy-17),(cx+20,cy-14),(cx+18,cy+18),(cx-22,cy+15)],False); b2=t.forma([(cx-11,cy-8),(cx+11,cy-6),(cx+10,cy+9),(cx-12,cy+7)],False); a=np.clip(b-b2,0,1); d,_,_=volume(a,5); t.over(ouro(d),a)
    pelo_na_borda(t,r([(-96,30),(-50,36),(0,38),(50,36),(96,30)]),(1,6),(2,8),150); return t
def cartola():
    t=nova(); r=rot(259,118,8); P=lambda l: rampa(l,C('#240a1e'),C('#8a1f4e'),C('#e76f9c'))
    aba=t.elipse(*r([(0,8)])[0],122,25,math.radians(8)); sombra_na_testa(t,aba,.6); pinta(t,aba,P,13,.95,.015,3,.25)
    m=t.forma(r([(-74,6),(-76,-40),(-82,-92),(-90,-136),(-46,-148),(0,-151),(46,-148),(90,-136),(82,-92),(76,-40),(74,6),(38,15),(0,18),(-38,15)])); t.escurece(cv2.GaussianBlur(np.roll(m,5*S,0),(0,0),4*S)*aba*.6)
    a=math.radians(8); u=np.clip(((t.X-259)*math.cos(a)+(t.Y-118)*math.sin(a))/84,-1,1); th=np.arcsin(u); l=.18+.58*np.clip(np.cos(th+.6),0,1)**1.2+.12*ss(.6,1,u)+.30*np.exp(-((th+.62)/.16)**2)+t.ruido(1.5,4)*.015; t.over(P(l),m)
    tp=t.elipse(*r([(0,-137)])[0],88,16,a); t.over(P(l*.35+.42),tp); t.over(C('#ffd0e0'),np.clip(t.elipse(*r([(0,-137)])[0],89,17,a)-t.elipse(*r([(0,-136)])[0],86,14.5,a),0,1)*.6)
    f=t.forma(r([(-76,-6),(-77,-36),(-38,-26),(0,-23),(38,-26),(77,-36),(76,-6),(38,5),(0,8),(-38,5)]))*m; t.over(ouro(l*.95+.06),f); pelo_na_borda(t,r([(-88,26),(-46,31),(0,33),(46,31),(88,26)]),(1,6),(2,8),150); return t
def fones():
    t=nova(); arco=[(20,236),(38,176),(92,112),(168,78),(255,68),(338,84),(410,126),(458,190),(470,250)]; F=lambda l: rampa(l,C('#5e1642'),C('#f0549b'),C('#ffb3d6'))
    b=t.traco(arco,30,(.01,.01)); t.sombra(b,2,8,6,.45); d,sp,_=volume(b,14); t.over(np.clip(F(d*.95)+(sp**30)[...,None]*.35,0,1),b); f=t.traco(np.asarray(arco)[1:-1]+[0,3],9,(.1,.1)); d,_,_=volume(f,4); t.over(C('#ffe3f0'),f*.85)
    for cx,cy,g in((30,248,.10),(464,262,-.10)):
        e=t.elipse(cx,cy,33,47,g); t.sombra(e,3,6,6,.45); d,sp,_=volume(e,24); t.over(rampa(d,C('#17131f'),C('#3a3446'),C('#7b7389')),e); e2=t.elipse(cx+(-6 if cx<200 else 6),cy,25,38,g); d,sp,_=volume(e2,22); t.over(np.clip(F(d*.95+.04)+(sp**40)[...,None]*.6,0,1),e2)
        t.over(np.ones(3,np.float32),coracao(t,cx+(-6 if cx<200 else 6),cy+1,13)*.95)
    return t
def coracao(t,cx,cy,r):
    a=np.linspace(0,2*math.pi,60,endpoint=False); return t.forma(np.stack([cx+16*np.sin(a)**3*r/17,cy-(13*np.cos(a)-5*np.cos(2*a)-2*np.cos(3*a)-np.cos(4*a))*r/17],1),False)
def laco_em(t,cx,cy,k,g,cor,sombra=True):                             # laço de cetim
    r=rot(cx,cy,g); q=lambda P: r([(x*k,y*k) for x,y in P]); pecas=[]
    for sg in(-1,1): pecas.append((t.forma(q([(sg*6,4),(sg*18,30),(sg*34,58),(sg*44,50),(sg*52,56),(sg*40,28),(sg*16,2)])),9,.82))
    for sg in(-1,1): pecas.append((t.forma(q([(sg*4,-3),(sg*26,-28),(sg*60,-36),(sg*76,-20),(sg*76,8),(sg*64,28),(sg*32,20),(sg*4,6)])),22,1))
    tudo=np.clip(sum(p[0] for p in pecas),0,1); 
    if sombra: t.sombra(tudo,1,7*k,5,.5)
    for i,(m,R,f) in enumerate(pecas):
        d,sp,_=volume(m,R*k); 
        if i==2: t.escurece(cv2.GaussianBlur(tudo,(0,0),3*S)*0)
        t.over(cor(d*f+t.ruido(6,3)*.02),m)
        if i>1:
            sg=-1 if i==2 else 1
            for a,b,c in(((10,-4),(34,-14),(60,-16)),((10,3),(36,7),(62,10))): s=q([(sg*a[0],a[1]),(sg*b[0],b[1]),(sg*c[0],c[1])]); t.escurece(cv2.GaussianBlur(t.traco(s,6*k,(.1,.5)),(0,0),1.6*S*k)*m*.5)
            t.escurece(cv2.GaussianBlur(t.elipse(cx,cy,17*k,18*k),(0,0),4*S*k)*m*.6)
    n=t.forma(q([(-13,-12),(0,-16),(13,-12),(15,2),(12,15),(0,18),(-12,15),(-15,2)])); d,sp,_=volume(n,12*k); t.over(cor(d+.05),n)
def laco():
    t=nova(); laco_em(t,352,110,.86,16,lambda l: rampa(l,C('#7a1140'),C('#f2559a'),C('#ffc2dc'))); return t
def flores():
    t=nova(); base=curva([(150,150),(195,118),(255,106),(318,114),(368,152)],False,30); P=[base[int(i)] for i in np.linspace(4,len(base)-5,7)]; q=np.random.default_rng(4)
    ramo=t.traco([(146,154),(195,120),(255,108),(318,116),(372,156)],9); t.sombra(ramo,0,8,6,.5); d,_,_=volume(ramo,4); t.over(tecido('#3f8f4e',d),ramo)
    for i in range(26):
        x,y=base[q.integers(0,len(base))]; a=q.uniform(0,2*math.pi); L=q.uniform(17,25); c,s=math.cos(a),math.sin(a); f=t.forma([(x,y),(x+c*L*.5-s*6,y+s*L*.5+c*6),(x+c*L,y+s*L),(x+c*L*.5+s*6,y+s*L*.5-c*6)]); d,_,_=volume(f,6); t.over(tecido('#4ba35a',d*.9+.05),f); t.escurece(t.traco([(x,y),(x+c*L*.9,y+s*L*.9)],1.4)*.4)
    cs=['#ff7fae','#ffd45c','#b58cff','#ff8f6b','#7fc8ff','#ffffff','#ff7fae']
    for (x,y),c,k in sorted(zip(P,cs,(19,20,22,26,22,20,19)),key=lambda z:z[2]):
        g=t.elipse(x,y+2,k*1.05,k*1.0); t.sombra(g,0,5,4,.4); a0=q.uniform(0,1)
        for j in range(5): a=a0+j*2*math.pi/5; e=t.elipse(x+math.cos(a)*k*.56,y+math.sin(a)*k*.56,k*.52,k*.42,a); d,_,_=volume(e,k*.38); t.over(C('#000000'),np.clip(cv2.dilate(e,np.ones((3,3)))-e,0,1)*.25); t.over(tecido(c,d*.85+.12,.45),e); t.escurece(np.exp(-(np.hypot(t.X-x,t.Y-y)/(k*.42))**2)*e*.35)
        m=t.elipse(x,y,k*.30,k*.30); d,_,_=volume(m,k*.3); t.over(rampa(d,C('#8a4c06'),C('#f5b52e'),C('#fff0a8')) if c!='#ffd45c' else tecido('#b0602a',d),m)
    return t
def caveira(t,cx,cy,k,g=0):                                          # caveirinha com orelhas de gato, sobre dois ossos cruzados
    r=rot(cx,cy,g); q=lambda P:r([(x*k,y*k) for x,y in P]); OS=lambda l: rampa(l,C('#8f8470'),C('#efe6d2'),C('#fffdf5')); osso=t.zero()
    for s in(-1,1):
        osso=np.maximum(osso,t.traco(q([(-34*s,-1),(34*s,29)]),8.5*k,(.01,.01)))
        for u in(-1,1):
            x,y=34*s*u,14+15*u
            for dx,dy in((3*s*u,-5.5),(-.5*s*u,6)): osso=np.maximum(osso,t.elipse(*q([(x+dx,y+dy)])[0],6.2*k,6.2*k))
    cr=np.maximum(t.elipse(*q([(0,-7)])[0],25*k,21.5*k,math.radians(g)),t.forma(q([(-14,4),(14,4),(12.5,19),(6,21.5),(0,22),(-6,21.5),(-12.5,19)])))
    for s in(-1,1): cr=np.maximum(cr,t.forma(q([(s*24,-11),(s*24.5,-36),(s*4,-25)]),False))
    cr=ss(.3,.7,cv2.GaussianBlur(cr,(0,0),1.1*S))
    for m,R in((osso,4*k),(cr,13*k)): t.sombra(m,1,3,2.2,.6); d,_,_=volume(m,R); t.over(OS(d*.80+.16+t.ruido(3,8)*.012),m)
    esc=t.zero()
    for s in(-1,1): esc=np.maximum(esc,t.elipse(*q([(s*10,-5)])[0],7.4*k,8.2*k,s*.12))
    esc=np.maximum(esc,t.forma(q([(-3,5.5),(3,5.5),(0,9.5)]),False))
    for x in(-6,0,6): esc=np.maximum(esc,t.traco(q([(x,14.5),(x,21)]),1.7*k,(.1,.1)))
    t.over(C('#1c1418'),esc*cr)
def pluma(t,p,larg,cor,seed=6,n=520):                                 # pluma: barbas que saem de uma haste curva
    q=np.random.default_rng(seed); c=curva(p,False,40); d=np.gradient(c,axis=0); d/=np.maximum(np.linalg.norm(d,axis=1,keepdims=True),1e-6); F=[]
    for i in range(n):
        u=q.uniform(.04,1)**.9; j=min(len(c)-1,int(u*(len(c)-1))); lado=q.choice([-1,1]); a=math.atan2(d[j][1],d[j][0])+lado*q.uniform(.55,.95)*(1-.45*u); L=larg*(.35+.95*math.sin(math.pi*min(1,.16+u*.80))**.8)*q.uniform(.75,1.1)
        F.append((q.uniform(),fio(c[j][0],c[j][1],a,L,q.uniform(4,7),-lado*q.uniform(.5,1.0)),.42-.22*(math.sin(a)*.8+math.cos(a)*.4)+q.normal(0,.09)))
    tudo=t.zero()
    for _,f,_l in F: m=np.zeros((t.h,t.w),np.uint8); cv2.fillPoly(m,[t.pts(f)],255,cv2.LINE_AA,4); tudo=np.maximum(tudo,m.astype(np.float32)/255)
    t.sombra(tudo,2,5,4,.35)
    for _,f,l in sorted(F,key=lambda z:z[0]):
        P=t.pts(f); x0,y0=np.maximum(P.min(0)//16-3,0); x1,y1=P.max(0)//16+4
        if x1<=x0 or y1<=y0: continue
        m=np.zeros((y1-y0,x1-x0),np.uint8); cv2.fillPoly(m,[P-np.array([x0,y0])*16],255,cv2.LINE_AA,4); z=t.o[y0:y1,x0:x1]; m=m[:z.shape[0],:z.shape[1]].astype(np.float32)[...,None]/255
        z[...,:3]=cor(np.array([[np.clip(l,.08,.95)]],np.float32))[0,0]*m+z[...,:3]*(1-m); z[...,3:]=m+z[...,3:]*(1-m)
    h=t.traco(p,3.4,(.02,.5)); t.over(cor(np.full_like(t.X,.93)),h*.9)
COURO=('#0b0812','#2d2442','#7a6ba6')                                 # roxo quase preto: aparece no pelo e, ao trocar a cor, não arrasta a caveira nem o dourado
def pirata(cor=COURO):
    t=nova(); r=rot(259,124,4); L=lambda l: rampa(l,*map(C,cor)); espelha=lambda P: [(-x,y) for x,y in P[::-1]]
    cima=[(-172,-34),(-146,-46),(-112,-58),(-78,-80),(-42,-108),(0,-120)]; baixo=[(150,-2),(112,16),(58,28),(0,32),(-58,28),(-112,16),(-150,-2)]; topo=cima+espelha(cima)[1:]
    atras=t.forma(r([(x*.90,y-15) for x,y in topo]+[(120,-20),(0,0),(-120,-20)])); pluma(t,r([(66,-70),(104,-128),(156,-158),(206,-146),(226,-112)]),36,lambda l: rampa(l,C('#6d0c1c'),C('#d8263e'),C('#ff8b8b')))
    pinta(t,atras,lambda l:L(l*.62),20,.9,.02,5); t.over(ouro(np.full_like(t.X,.30)),t.traco(r([(x*.90,y-15) for x,y in topo]),6,(.03,.03)))
    aba=t.forma(r(topo+baixo)); sombra_na_testa(t,aba,.6); t.escurece(cv2.GaussianBlur(np.roll(aba,-5*S,0),(0,0),4*S)*atras*(1-aba)*.55); d,sp=pinta(t,aba,L,34,.97,.026,3)
    a=math.radians(4); u=((t.X-259)*math.cos(a)+(t.Y-124)*math.sin(a)); v=-(t.X-259)*math.sin(a)+(t.Y-124)*math.cos(a)
    bojo=np.exp(-(u/92)**2)*ss(-122,-40,v); t.over(L(np.full_like(t.X,.86)),aba*bojo*.30); t.escurece(aba*(.40*ss(80,168,np.abs(u))+.28*ss(6,34,v)))      # a copa empurra o meio da aba para a frente
    for s in(-1,1):
        for P,w,f in(([(s*96,8),(s*112,-22),(s*104,-54)],10,.42),([(s*132,2),(s*142,-20),(s*140,-42)],8,.36),([(s*60,20),(s*72,-8),(s*68,-40)],9,.22)):
            q=r(P); t.escurece(cv2.GaussianBlur(t.traco(q,w),(0,0),3*S)*aba*f); t.over(L(np.full_like(t.X,.95)),cv2.GaussianBlur(t.traco(np.asarray(q)+[-7,-3],w*.7),(0,0),2.6*S)*aba*f*.8)
    galao=t.traco(r(topo),11,(.02,.02)); t.sombra(galao*aba,0,3,2.5,.5); d,sp,_=volume(galao,5.5); c=np.arctan2(v+300,u)*120; t.over(np.clip(ouro(d*.92+.04+.07*np.cos(c*2*math.pi/7.5))+(sp**30)[...,None]*.35,0,1),galao)
    f=t.traco(r([(-140,-9),(-106,7),(-56,19),(0,23),(56,19),(106,7),(140,-9)]),5,(.04,.04))*aba; d,_,_=volume(f,2.5); t.over(ouro(d*.9+.02),f)
    caveira(t,*r([(0,-46)])[0],1.16,4); pelo_na_borda(t,r([(-112,17),(-56,29),(0,33),(56,29),(112,17)]),(1,6),(2,8),150); return t
CHAPEUS=dict(festa=festa,natal=natal,coroa=coroa,bone=bone,bruxa=bruxa,cartola=cartola,fones=fones,laco=laco,flores=flores,pirata=pirata)
