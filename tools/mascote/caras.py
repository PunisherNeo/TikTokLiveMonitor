from corpo import *
RABO,CORPO,CAB=partes()
OLHOS=((150,278,59,54),(333,291,57,53))
T=(20,150,460,430)                                                   # janela do rosto
def limpa(cab):                                                      # rosto sem a boca
    x0,y0,x1,y1=OX+203,OY+345,OX+272,OY+382; u=(cab[y0-20:y1+20,x0-20:x1+20,:3].clip(0,1)*255).astype(np.uint8); g=cv2.GaussianBlur(u,(0,0),6).astype(int).mean(2)-u.mean(2)
    m=np.zeros(u.shape[:2],np.uint8); m[20:-20,20:-20]=(g[20:-20,20:-20]>7)*255; m=cv2.dilate(m,np.ones((4,4),np.uint8)); r=cv2.inpaint(u,m,5,cv2.INPAINT_TELEA).astype(np.float32)/255
    n=np.random.default_rng(3).normal(0,.012,u.shape[:2]).astype(np.float32); n=cv2.GaussianBlur(n,(0,0),.7); r+=(n*(m>0))[...,None]; o=cab.copy(); o[y0-20:y1+20,x0-20:x1+20,:3]=r; return o
LIMPA=limpa(CAB)
class Rosto:
    def __init__(s):
        s.base=LIMPA; s.t=Tela(*T); s.t.o=s.t.amostra(s.base)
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
    def fechado(s,i):
        s.palpebra(i,np.ones_like(s.t.X),fora=1.34)
