// Capacete tático em 3D (raymarching de distâncias): ./capacete saida.raw largura_px amostras [orelhas]
// Sai a imagem (RGBA, floats) e, depois dela, quanto de cada pixel é o lado de dentro. Com as orelhas, escreve na
// saída padrão o contorno das duas aberturas.
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef struct{float x,y,z;} V; typedef struct{float d;int m;} H;
static inline V v3(float x,float y,float z){V a={x,y,z};return a;} static inline V ad(V a,V b){return v3(a.x+b.x,a.y+b.y,a.z+b.z);} static inline V mu(V a,float k){return v3(a.x*k,a.y*k,a.z*k);}
static inline float dt(V a,V b){return a.x*b.x+a.y*b.y+a.z*b.z;} static inline V nm(V a){return mu(a,1/sqrtf(dt(a,a)+1e-12f));}
static inline float cl(float x,float a,float b){return x<a?a:x>b?b:x;} static inline float ss(float a,float b,float x){float t=cl((x-a)/(b-a),0,1);return t*t*(3-2*t);} static inline float mx(float a,float b){return a>b?a:b;} static inline float mn(float a,float b){return a<b?a:b;}
static inline float hsh(int x,int y,int z){unsigned h=x*374761393u+y*668265263u+z*2147483647u*7u+z*1274126177u;h=(h^(h>>13))*1274126177u;return ((h^(h>>16))&0xffffff)/16777216.f;}
static float ns(V p){int x=floorf(p.x),y=floorf(p.y),z=floorf(p.z);float a=p.x-x,b=p.y-y,c=p.z-z;a=a*a*(3-2*a);b=b*b*(3-2*b);c=c*c*(3-2*c);float r=0;for(int i=0;i<8;i++){int I=i&1,J=i>>1&1,K=i>>2;r+=hsh(x+I,y+J,z+K)*(I?a:1-a)*(J?b:1-b)*(K?c:1-c);}return r*2-1;}
#define D 0.017453293f
static const V R={2.50f,2.36f,2.78f}; static const float CY=-.10f; static int ORE=0;
static float borda(float a){ return .04f-.10f*ss(0,42*D,a)-1.04f*ss(33*D,64*D,a)+.30f*ss(100*D,135*D,a); }
static float poly(const float (*v)[2],int N,float x,float y){float d=1e9,s=1;for(int i=0,j=N-1;i<N;j=i,i++){float ex=v[j][0]-v[i][0],ey=v[j][1]-v[i][1],wx=x-v[i][0],wy=y-v[i][1],t=cl((wx*ex+wy*ey)/(ex*ex+ey*ey),0,1),bx=wx-ex*t,by=wy-ey*t;d=mn(d,bx*bx+by*by);int c1=y>=v[i][1],c2=y<v[j][1],c3=ex*wy>ey*wx;if((c1&&c2&&c3)||(!c1&&!c2&&!c3))s=-s;}return s*sqrtf(d);}
static inline float cx2(float x,float y,float hx,float hy,float r){float a=fabsf(x)-hx+r,b=fabsf(y)-hy+r;return mn(mx(a,b),0)+hypotf(mx(a,0),mx(b,0))-r;}
static inline float ext(float dp,float h,float h0,float h1,float r){float m=(h0+h1)/2,t=(h1-h0)/2;float a=dp+r,b=fabsf(h-m)-t+r;return mn(mx(a,b),0)+hypotf(mx(a,0),mx(b,0))-r;}
static const float SUP[][2]={{-.47f,.70f},{.47f,.70f},{.585f,.56f},{.60f,.40f},{1.01f,.04f},{.60f,-.36f},{.60f,-.62f},{.50f,-.74f},{.36f,-.74f},{.29f,-.60f},{-.29f,-.60f},{-.36f,-.74f},{-.50f,-.74f},{-.60f,-.62f},{-.60f,-.36f},{-1.01f,.04f},{-.60f,.40f},{-.585f,.56f}};
static const float TRI[][2]={{.665f,.235f},{.855f,.045f},{.665f,-.165f}};
static const float RAIL[][2]={{-.62f,.10f},{-.50f,.36f},{-.10f,.50f},{.70f,.42f},{.92f,.10f},{.80f,-.42f},{.45f,-.62f},{-.05f,-.60f},{-.30f,-.36f},{-.55f,-.14f}};
static float casca(V p,float a){ // distância até a superfície de fora (sem relevos)
  float f=borda(a),e=1+.040f*ss(.42f,-.06f,p.y-f); V q=v3(p.x/(R.x*e),(p.y-CY)/R.y,p.z/(R.z*e)); float k0=sqrtf(dt(q,q)); V g=v3(q.x/(R.x*e),q.y/R.y,q.z/(R.z*e)); float k1=sqrtf(dt(g,g)); return k0*(k0-1)/mx(k1,1e-4f); }
// abertura da orelha: elipse no casco; devolve a distância à elipse no plano dela
static V OC[2],OT[2],OB[2]; static const float ORX=.60f,ORY=.27f;
static void preparaorelhas(){ for(int k=0;k<2;k++){ float az=(k?47:-45)*D,e=(k?31:35)*D; V n=v3(sinf(az)*cosf(e),sinf(e),cosf(az)*cosf(e)); float q=1/sqrtf(n.x*n.x/(R.x*R.x)+n.y*n.y/(R.y*R.y)+n.z*n.z/(R.z*R.z)); OC[k]=ad(mu(n,q),v3(0,CY,0)); V N=nm(v3(n.x/(R.x*R.x),n.y/(R.y*R.y),n.z/(R.z*R.z)));
  V h=nm(v3(cosf(az),(k?-1:1)*.62f,-sinf(az))); h=nm(ad(h,mu(N,-dt(h,N)))); OT[k]=h; OB[k]=v3(N.y*h.z-N.z*h.y,N.z*h.x-N.x*h.z,N.x*h.y-N.y*h.x);} }
static float anel(V p,int k){ V q=ad(p,mu(OC[k],-1)); if(dt(q,q)>1.6f)return .5f; float s=dt(q,OT[k]),t=dt(q,OB[k]),a=s/ORX,b=t/ORY,k0=hypotf(a,b),k1=hypotf(a/ORX,b/ORY); return k0*(k0-1)/mx(k1,1e-3f); }
static H mapa(V p,int fino){
  float ax=fabsf(p.x),a=atan2f(ax,p.z),d0=casca(p,a); H r={d0,0}; if(d0>.60f){r.d=d0-.38f;return r;}
  float f=borda(a),y=p.y-f,sg=p.x<0?-1:1;
  // capa de tecido: painéis costurados
  float arco=(p.z-(1.42f+.05f*p.y)), lado=(ax-.66f), cima=ss(.0f,-.03f,arco);        // arco: junta do painel da frente; lado: painel do meio, em cima
  float tras=(p.z-.25f+.10f*p.y); float g1=fabsf(arco),g2=arco<0?fabsf(lado):9,g3=y>0?fabsf(y-.27f):9,g4=(arco<0&&lado>0)?fabsf(tras):9,g=mn(mn(g1,g2),mn(g3+(a>50*D?9:0),g4));
  float dc=d0-.012f*cima+.034f*expf(-g*g/(.016f*.016f))-.014f*expf(-(g-.060f)*(g-.060f)/(.032f*.032f));
  dc+=.020f*ns(v3(p.x*1.3f,p.y*1.5f,p.z*1.3f+7))+.011f*ns(v3(p.x*2.2f+4,p.y*6.1f+p.x*1.5f,p.z*2.4f))*ss(1.3f,.1f,y);
  { // aberturas das orelhas
    if(ORE&&y>0) for(int k=0;k<2;k++){ float de=anel(p,k); if(de<.5f) dc=mx(dc,-de*.8f); } }
  if(fino) dc+=.0022f*ns(v3(p.x*19,p.y*19,p.z*19));
  float casco=mx(mx(dc,-(d0+.12f)),(f-p.y)*.75f); casco=mx(casco,-p.z-1.4f); r.d=casco; r.m=1;
  #define JUNTA(e,k) {float _e=(e); if(_e<r.d){r.d=_e;r.m=k;}}
  // borda de borracha
  { float s=(borda(a+.02f)-borda(a-.02f))/(.04f*2.6f); float b=hypotf(d0+.045f,(p.y-f)/sqrtf(1+s*s)); JUNTA(mx(b-.086f,-p.z-1.4f),2) }
  if(ORE) for(int k=0;k<2;k++){ float de=anel(p,k); if(de<.45f) JUNTA(hypotf(de,d0+.005f)-.066f,2) }
  // suporte da frente
  float el=atan2f(p.y-CY,hypotf(p.x,p.z)),u=atan2f(p.x,p.z)*2.62f*cosf(el-.05f)/.93f,v=(el-.425f)*2.62f/.93f;
  if(p.z>0&&fabsf(u)<1.35f&&fabsf(v)<1.0f){
    float P=poly(SUP,18,u,v),T=poly(TRI,3,fabsf(u),v)-.012f,b=ext(P-.02f,d0,-.03f,.105f,.030f); b=mx(b,-ext(T,d0,.035f,.5f,.012f));
    float ab=cx2(u,v-.02f,.335f,.40f,.06f); float q=ext(cx2(u,v-.02f,.475f,.565f,.09f),d0,.0f,.205f,.040f); q=mx(mn(q,b),-ext(ab,d0,.045f,.6f,.025f)); JUNTA(q,3)
    float tr=ext(cx2(u,v+.33f,.335f,.05f,.02f),d0,.02f,.135f,.02f); tr=mn(tr,ext(cx2(fabsf(u)-.27f,v-.02f,.03f,.40f,.02f),d0,.02f,.10f,.015f)); JUNTA(tr,3)
    for(int i=0;i<2;i++){ float yy=i?-.655f:.60f,xx=i?.455f:.50f,c=hypotf(fabsf(u)-xx,v-yy); float t=ext(c-.070f,d0,.05f,i?.185f:.150f,.022f); t=mx(t,-ext(hypotf(fabsf(u)-xx,v-yy)-.030f,d0,i?.15f:.12f,.5f,.005f)); JUNTA(t,4) }
    float l=ext(cx2(u,v-.665f,.30f,.045f,.03f),d0,.05f,.165f,.02f); JUNTA(l,3)
  }
  // trilho do lado e fita
  if(a>38*D){ float s=(a-84*D)*2.62f,yy=p.y+.02f,P=poly(RAIL,10,s,yy)-.03f; if(P<.5f){
      float t=ext(P,d0,-.03f,.150f,.035f); float c=cx2(s-.12f,yy-.02f,.46f,.15f,.07f); t=mx(t,-ext(c,d0,.06f,.6f,.02f)); t=mn(t,ext(P+.05f,d0,.0f,.075f,.01f));
      for(int k=0;k<3;k++) t=mn(t,ext(cx2(s-(-.12f+.26f*k),yy-.02f,.035f,.17f,.02f),d0,.0f,.16f,.015f)); JUNTA(mx(t,-p.z-1.3f),3)
      float bo=mn(hypotf(s+.42f,yy-.13f),hypotf(s-.10f,yy+.42f)); float q=ext(bo-.078f,d0,.05f,.205f,.025f); q=mx(q,-ext(bo-.034f,d0,.165f,.5f,.005f)); JUNTA(q,4) }
    float S=(a-50*D)*2.62f,Y=p.y-.52f; if(fabsf(S)<.4f&&fabsf(Y)<.6f){ float t=ext(cx2(S,Y,.150f,.27f,.03f),d0,-.02f,.055f,.018f); t+=fino?.004f*sinf(p.y*62)*(fabsf(S)<.13f):0; JUNTA(t,5)
      t=ext(cx2(S,Y+.02f,.19f,.045f,.015f),d0,.0f,.090f,.018f); JUNTA(t,3) } }
  return r; }
static V normal(V p){float e=.0035f;V n=v3(0,0,0);static const float K[4][3]={{1,-1,-1},{-1,-1,1},{-1,1,-1},{1,1,1}};for(int i=0;i<4;i++){V k=v3(K[i][0],K[i][1],K[i][2]);n=ad(n,mu(k,mapa(ad(p,mu(k,e)),1).d));}return nm(n);}
static float sombra(V p,V l,float k){float t=.05f,r=1;for(int i=0;i<34&&t<3.2f;i++){float d=mapa(ad(p,mu(l,t)),0).d;r=mn(r,.5f+.5f*k*d/t);if(r<0)break;t+=cl(d*.8f,.025f,.25f);}r=cl(r,0,1);return r*r*(3-2*r);}
static float oclui(V p,V n){float o=0,s=1;static const float h[6]={.02f,.06f,.13f,.25f,.45f,.75f};for(int i=0;i<6;i++){o+=s*mx(0,h[i]-mapa(ad(p,mu(n,h[i])),0).d)/h[i]*.30f;s*=.86f;}return cl(1-o,0,1);}
static float ggx(V n,V v,V l,float r){V h=nm(ad(v,l));float a=r*r,nh=mx(dt(n,h),0),nl=mx(dt(n,l),0),nv=mx(dt(n,v),1e-3f),vh=mx(dt(v,h),0),d=nh*nh*(a*a-1)+1,k=(r+1)*(r+1)/8;return a*a/(3.14159f*d*d)*(.04f+.96f*powf(1-vh,5))*nl/(4*(nl*(1-k)+k)*(nv*(1-k)+k))*1.f;}
int main(int c,char**A){ int L=atoi(A[2]),N=atoi(A[3]),T=(int)(L*1010.f/860+.5f); float k=860.f/L; float*im=calloc(L*T*4,4),*den=calloc(L*T,4); ORE=c>4; preparaorelhas();
  float g=4*D,yw=-3*D,pt=-5*D; float cg=cosf(g),sg=sinf(g),cw=cosf(yw),sw=sinf(yw),cp=cosf(pt),sp=sinf(pt);
  #define GIRA(v) ({V a=v; a=v3(a.x*cg-a.y*sg,a.x*sg+a.y*cg,a.z); a=v3(a.x*cw-a.z*sw,a.y,a.x*sw+a.z*cw); a=v3(a.x,a.y*cp-a.z*sp,a.y*sp+a.z*cp); a;})
  V l1=nm(GIRA(v3(-.55f,.80f,.62f))),l2=nm(GIRA(v3(.95f,.42f,-.30f))),l3=nm(GIRA(v3(-.95f,.30f,-.42f))),l4=nm(GIRA(v3(.45f,.10f,.9f))),up=GIRA(v3(0,1,0));
  if(ORE){ for(int K=0;K<2;K++){ for(int u=0;u<48;u++){ float A_=u*2*3.14159f/48; V P=ad(OC[K],ad(mu(OT[K],cosf(A_)*ORX),mu(OB[K],sinf(A_)*ORY))); 
      V ex=GIRA(v3(1,0,0)),ey=GIRA(v3(0,1,0)),ez=GIRA(v3(0,0,1)); V q=v3(dt(P,ex),dt(P,ey),dt(P,ez)); float f=17/(17-q.z); float x=q.x*f,y=-.6f+(q.y+.6f)*f; printf("%d %.1f %.1f\n",K,x*100+251,196-y*100); } } }
  #pragma omp parallel for schedule(dynamic,4)
  for(int j=0;j<T;j++)for(int i=0;i<L;i++){ float s4[4]={0,0,0,0},in=0;
    for(int q=0;q<N*N;q++){ float X=(i+(q%N+.5f)/N)*k-130,Y=(j+(q/N+.5f)/N)*k-240; V alvo=v3((X-251)/100,(196-Y)/100,0),o=v3(0,-.6f,17),dir; 
      // perspectiva leve, câmera na altura dos olhos
      dir=nm(ad(alvo,mu(o,-1))); V O=GIRA(o),W=GIRA(dir); float t=12.5f; int hit=0; H h; for(int s=0;s<150;s++){h=mapa(ad(O,mu(W,t)),0); if(h.d<.0012f){hit=1;break;} t+=h.d*.72f; if(t>19.5f)break;} if(!hit)continue;
      V p=ad(O,mu(W,t)),n=normal(p),v=mu(W,-1); float ao=oclui(p,n); int m=h.m; V rad=nm(v3(p.x/(R.x*R.x),(p.y-CY)/(R.y*R.y),p.z/(R.z*R.z))); int dentro=(m==1&&dt(n,rad)<.15f)||(m==2&&dt(n,rad)<-.55f);
      V alb; float ro,es; float m1=ns(v3(p.x*2.1f,p.y*2.1f,p.z*2.1f)),m2=ns(v3(p.x*26,p.y*26,p.z*26)),m3=ns(v3(p.x*60,p.y*60,p.z*60));
      if(m==1){alb=mu(v3(.0085f,.0085f,.0093f),1+.12f*m1+.09f*m2+.12f*m3);ro=.56f;es=.62f;} else if(m==2){alb=v3(.0050f,.0050f,.0055f);ro=.44f;es=.80f;} else if(m==3){alb=mu(v3(.0056f,.0057f,.0062f),1+.12f*m2);ro=.43f;es=.85f;} else if(m==4){alb=v3(.0085f,.0087f,.0094f);ro=.34f;es=1.0f;} else {alb=mu(v3(.0105f,.0105f,.0112f),1+.25f*m3);ro=.72f;es=.5f;}
      float s1=sombra(ad(p,mu(n,.012f)),l1,5); float d1=mx(dt(n,l1),0)*s1,d2=mx(dt(n,l2),0),d3=mx(dt(n,l3),0),d4=mx(dt(n,l4),0),ce=.5f+.5f*dt(n,up);
      float amb=(.22f+.62f*ce)*ao; V luz=ad(ad(mu(v3(1.0f,.98f,.96f),5.0f*d1),mu(v3(.80f,.86f,1.0f),3.2f*d2*ao)),ad(mu(v3(.80f,.86f,1.0f),1.6f*d3*ao),mu(v3(1,1,1),.42f*d4*ao))); luz=ad(luz,mu(v3(.90f,.95f,1.08f),amb*.72f));
      float sp1=(ggx(n,v,l1,ro)*4.4f*s1+ggx(n,v,l2,ro+.05f)*3.6f*ao+ggx(n,v,l3,ro+.05f)*1.8f*ao+ggx(n,v,l4,ro+.12f)*.7f*ao)*es; float fr=powf(1-mx(dt(n,v),0),4)*.045f*ao*(.4f+.6f*ce);
      V col=v3(alb.x*luz.x,alb.y*luz.y,alb.z*luz.z); col=ad(col,mu(v3(1,1.01f,1.04f),sp1*.55f+fr)); 
      if(dentro){ col=v3(.0012f,.0012f,.0014f); in+=1; } float C[3]={col.x,col.y,col.z}; for(int z=0;z<3;z++){float x=C[z]*1.10f; x=x*x/(x+.0065f)+x*.10f; x=x/(1+x*.35f); x=x<=.0031308f?12.92f*x:1.055f*powf(x,1/2.4f)-.055f; s4[z]+=cl(x,0,1);} s4[3]+=1; }
    for(int z=0;z<4;z++)im[(j*L+i)*4+z]=s4[z]/(N*N); den[j*L+i]=in/(N*N); }
  FILE*f=fopen(A[1],"wb");fwrite(im,4,L*T*4,f);fwrite(den,4,L*T,f);fclose(f);return 0;}
