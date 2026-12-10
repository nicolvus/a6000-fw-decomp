/* memhex r PID ADDR LEN -> hex por stdout ; memhex w PID ADDR HEX -> escribe y relee. ARM EABI, sin libc (el busybox de la cámara no trae od/hexdump).
   clang --target=armv7-linux-gnueabi -marm -march=armv7-a -Os -ffreestanding -fno-builtin -fno-stack-protector -fomit-frame-pointer -nostdlib -static -fuse-ld=lld -Wl,-e,_start -Wl,--build-id=none -o memhex memhex.c && llvm-strip memhex */
typedef unsigned long u32; typedef long long s64;
static long sys3(long n,long a,long b,long c){register long r7 asm("r7")=n;register long r0 asm("r0")=a;register long r1 asm("r1")=b;register long r2 asm("r2")=c;
  asm volatile("svc 0":"+r"(r0):"r"(r7),"r"(r1),"r"(r2):"memory");return r0;}
static long llseek(int fd,u32 off){register long r7 asm("r7")=140;register long r0 asm("r0")=fd;register long r1 asm("r1")=0;register long r2 asm("r2")=off;
  s64 res;register long r3 asm("r3")=(long)&res;register long r4 asm("r4")=0;asm volatile("svc 0":"+r"(r0):"r"(r7),"r"(r1),"r"(r2),"r"(r3),"r"(r4):"memory");return r0;}
static u32 num(const char*s){u32 v=0;int b=10;if(s[0]=='0'&&(s[1]=='x'||s[1]=='X')){b=16;s+=2;}
  for(;*s;s++){int d=*s>='a'?*s-'a'+10:*s>='A'?*s-'A'+10:*s-'0';v=v*b+d;}return v;}
static int hx(char c){return c>='a'?c-'a'+10:c>='A'?c-'A'+10:c-'0';}
static void die(const char*m){int n=0;while(m[n])n++;sys3(4,2,(long)m,n);sys3(1,1,0,0);}
static unsigned char buf[4096];static char out[8194];
int main(int argc,char**argv){
  if(argc<5)die("uso\n");
  char path[32]="/proc/";int i=6;const char*p=argv[2];while(*p)path[i++]=*p++;const char*m="/mem";while(*m)path[i++]=*m++;path[i]=0;
  int w=argv[1][0]=='w';int fd=sys3(5,(long)path,w?2:0,0);if(fd<0)die("open\n");
  u32 a=num(argv[3]);u32 n;
  if(w){const char*h=argv[4];n=0;while(h[2*n]&&n<sizeof buf){buf[n]=hx(h[2*n])<<4|hx(h[2*n+1]);n++;}
    if(llseek(fd,a)<0)die("seek\n");if(sys3(4,fd,(long)buf,n)!=(long)n)die("write\n");}
  else n=num(argv[4]);
  if(n>sizeof buf)n=sizeof buf;
  static unsigned char rb[4096];if(llseek(fd,a)<0)die("seek\n");if(sys3(3,fd,(long)rb,n)!=(long)n)die("read\n");
  if(w){for(u32 k=0;k<n;k++)if(rb[k]!=buf[k])die("verify\n");}
  const char*H="0123456789abcdef";for(u32 k=0;k<n;k++){out[2*k]=H[rb[k]>>4];out[2*k+1]=H[rb[k]&15];}out[2*n]='\n';
  sys3(4,1,(long)out,2*n+1);sys3(1,0,0,0);return 0;}
void _start(void){asm volatile("ldr r0,[sp]\n add r1,sp,#4\n bl main\n mov r7,#1\n svc 0");}
