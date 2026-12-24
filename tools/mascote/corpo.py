from motor import *
queixo=lambda x: 425-((np.clip(x,104,372)-238)/150)**2*17
Yc,Xc=np.mgrid[0:LH,0:LW].astype(np.float32); Xc=Xc+.5-OX; Yc=Yc+.5-OY
def partes():
    # rabo
    r=np.zeros((LH,LW),np.uint8); cv2.fillPoly(r,[(np.array([(461,430),(461,600),(452,628),(447,660),(436,690),(424,713),(430,735),(610,735),(610,430)])+[OX,OY]).astype(np.int32)],255); r=r.astype(np.float32)/255
    r2=np.zeros((LH,LW),np.uint8); cv2.fillPoly(r2,[(np.array([(461,430),(461,600),(440,632),(405,655),(400,706),(424,713),(430,735),(610,735),(610,430)])+[OX,OY]).astype(np.int32)],255); r2=cv2.GaussianBlur(r2.astype(np.float32)/255,(0,0),1)
    rabo=GATO*r2[...,None]; resto=GATO*(1-r)[...,None]
    # corpo: tudo abaixo do queixo, com um pescoço escuro que continua por baixo da cabeça
    ab=ss(-1.5,1.5,Yc-queixo(Xc)+3); corpo=resto*ab[...,None]
    w=resto[...,:3].max(2); fios=((w>.36)&(Yc>400)&(Yc<446)&((Xc<150)|(Xc>330))&(Xc>112)&(Xc<372)).astype(np.uint8)
    u8=(corpo[...,:3].clip(0,1)*255).astype(np.uint8); u8=cv2.inpaint(u8,cv2.dilate(fios,np.ones((3,3),np.uint8)),4,cv2.INPAINT_TELEA); corpo[...,:3]=np.where(fios[...,None]>0,u8/255.,corpo[...,:3]).astype(np.float32)
    toco=np.roll(resto,-66,0); f=np.zeros((LH,LW),np.uint8); cv2.fillPoly(f,[(np.array([(122,352),(355,352),(366,432),(114,432)])+[OX,OY]).astype(np.int32)],255); f=cv2.GaussianBlur(f.astype(np.float32)/255,(0,0),2)
    toco=toco*f[...,None]; toco[...,:3]*=.5; corpo=corpo+toco*(1-corpo[...,3:])
    # cabeça: tufos de verdade na borda do queixo
    t=Tela(80,380,400,460); L=[(x,float(queixo(x))-4+rng.normal(0,1),math.pi/2-(x-238)/150*.7+rng.normal(0,.25),rng.uniform(5,12),rng.uniform(3,6),rng.normal(0,.3)) for x in rng.uniform(100,376,420)]
    t.over(np.ones(3,np.float32),t.tufos(L)); tf=t.final()[...,3]
    cab=GATO*np.clip(np.maximum(1-ab,tf*(Yc<446)),0,1)[...,None]*(1-r)[...,None]
    return rabo,corpo,cab
