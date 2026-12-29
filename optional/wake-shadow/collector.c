#define _DEFAULT_SOURCE
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include <stdlib.h>
#include <unistd.h>
#include <time.h>
#include <stddef.h>
#include <fcntl.h>
#include <assert.h>

typedef uint32_t U;
typedef uint64_t L;
struct ba { U tick,gen,serial; uint16_t seq,pending,head,last; uint8_t tid,ps,progress,dead,op; U epoch,cookie; };
struct ps { U serial,tick,epoch,id,age; uint16_t seq; uint8_t tid,op,origin; U gen; };
_Static_assert(sizeof(struct ba)==36 && offsetof(struct ba,epoch)==28 && sizeof(struct ps)==32 && offsetof(struct ps,gen)==28,"ABI");
struct channel { char kind; U cap,width,pos; L received,lost,errors,retries; };
static struct channel channels[]={{.kind='b',.cap=128,.width=36},{.kind='p',.cap=256,.width=32},{.kind='x',.cap=64,.width=32}};
static struct ba recent[1024];
static struct ps rows[512], expired[256];
static L hist,psn,xn,counts[256],wake,ack,checks,triggers;
static U peak,dirty,errors,shadow_errors;
static const char *root="/sys/module/wl/parameters";
static int read_attr(const char *name, void *data, size_t cap){
    char path[256];
    snprintf(path,sizeof path,"%s/ps4_%s",root,name);
    int fd=open(path,O_RDONLY|O_CLOEXEC);
    if(fd<0) return -1;
    int n=read(fd,data,cap);
    close(fd);
    return n;
}
static void consume(char k,const unsigned char *ptr){
    if(k=='b'){
        struct ba b;
        memcpy(&b,ptr,sizeof b);
        recent[hist++%1024]=b;
        if(b.op=='W'){
            checks++;
            if(b.dead>peak) peak=b.dead;
            if(b.dead) dirty=1;
        }
        if(b.op=='E'||b.op=='F') dirty=1;
    }else{
        struct ps p;
        memcpy(&p,ptr,sizeof p);
        if(k=='x'){ expired[xn++%256]=p; return; }
        rows[psn++%512]=p;
        counts[p.op]++;
        if(p.origin=='W'){
            wake+=p.op=='D'||p.op=='J';
            ack+=p.op=='A'||p.op=='K';
        }
    }
}
/* Process a fixed snapshot target. Never follow a moving producer forever. */
static void drain(struct channel *c,U goal){
    unsigned char page[4096];
    for(U round=0; goal!=c->pos && round<=c->cap/64;round++){
        U delta=goal-c->pos;
        if(delta>c->cap){ c->lost+=delta-c->cap; c->pos=goal-c->cap; }
        U slot=c->pos%c->cap;
        char name[]={c->kind,(char)('0'+slot/64),0};
        int want=5+64*c->width;
        int n=read_attr(name,page,sizeof page);
        if(n!=want || page[want-1]!='\n'){
            c->retries++;
            n=read_attr(name,page,sizeof page);
        }
        if(n!=want || page[want-1]!='\n'){ c->errors++; return; }
        U end;
        memcpy(&end,page,4);
        if(end-c->pos>c->cap){
            /* Overrun during copy. Next head poll accounts for it exactly. */
            c->retries++;
            return;
        }
        U take=64-slot%64;
        if(take>goal-c->pos) take=goal-c->pos;
        if(take>end-c->pos){ c->errors++; return; }
        for(U j=0;j<take;j++){
            const unsigned char *p=page+4+(slot%64+j)*c->width;
            U serial;
            memcpy(&serial,p+(c->kind=='b'?8:0),4);
            /* X retains the original PS serial for joins. Its private cursor
             * is validated by bank head under the same lock as the copy. */
            if(c->kind!='x' && serial!=c->pos+1){ c->errors++; return; }
            consume(c->kind,p);
            c->pos++;
            c->received++;
        }
    }
}
static FILE *begin(void){
    FILE *f=fopen(".next-buffered","w");
    if(!f){perror("open");exit(2);}
    return f;
}
static void finish(FILE *f,const char *name){
    if(ferror(f)||fclose(f)||rename(".next-buffered",name)){perror("snapshot");exit(2);}
}
static void psfile(const char *name,struct ps *data,L total,U cap){
    FILE *f=begin();
    for(L j=total>cap?total-cap:0;j<total;j++){
        struct ps *p=&data[j%cap];
        fprintf(f,"%u %u %u %u %u %c %c %d %d %u\n",p->serial,p->tick,p->epoch,p->id,p->age,p->op,p->origin,p->tid==255?-1:p->tid,p->seq==65535?-1:p->seq,p->gen);
    }
    finish(f,name);
}
static void snapshot(U *h){
    static L prev_p,prev_x;
    char buf[4096];
    int n=read_attr("shadow",buf,sizeof buf);
    if(n<=0) shadow_errors++;
    else { FILE *s=begin(); fwrite(buf,1,n,s); finish(s,"shadow4"); }
    if(psn!=prev_p){psfile("rows4",rows,psn,512);prev_p=psn;}
    if(xn!=prev_x){psfile("expiry4",expired,xn,256);prev_x=xn;}
    if(dirty){
        char name[24];
        snprintf(name,sizeof name,"event-%u",(U)(triggers++%8));
        FILE *f=begin();
        for(L j=hist>1024?hist-1024:0;j<hist;j++){
            struct ba *b=&recent[j%1024];
            fprintf(f,"%u %u %u %c %u %d %u %u %u %d %u %u %u %u\n",b->serial,b->tick,b->gen,b->op,b->tid,b->seq==65535?-1:b->seq,b->pending,b->head,b->last,b->ps==255?-1:b->ps,b->progress,b->dead,b->epoch,b->cookie);
        }
        finish(f,name);dirty=0;
    }
    FILE *f=begin();
    fprintf(f,"updated=%lld epoch=%u errors=%u shadowErrors=%u samples=%llu peak=%u snapshots=%llu omittedR=%u omittedC_enabled=%u displaced=%u partial=%u missed=%u\n",(long long)time(NULL),h[8],errors,shadow_errors,(unsigned long long)checks,peak,(unsigned long long)triggers,h[3],h[4],h[5],h[6],h[7]);
    for(int i=0;i<3;i++){
        struct channel *c=channels+i;
        fprintf(f,"%c produced32=%u read=%llu overruns=%llu failures=%llu retries=%llu\n",c->kind,h[i],(unsigned long long)c->received,(unsigned long long)c->lost,(unsigned long long)c->errors,(unsigned long long)c->retries);
    }
    fprintf(f,"Q=%llu W=%llu ackWake=%llu Z=%llu X_bulk=%llu X_priority=%llu\n",(unsigned long long)counts['Q'],(unsigned long long)wake,(unsigned long long)ack,(unsigned long long)counts['Z'],(unsigned long long)counts['X'],(unsigned long long)xn);
    finish(f,"status");
}
static void fixture(U end){
    for(U bank=0;bank<4;bank++){
        char name[16];
        snprintf(name,sizeof name,"ps4_p%u",bank);
        FILE *f=fopen(name,"wb");
        assert(f);
        fwrite(&end,4,1,f);
        for(U j=0;j<64;j++){
            U seq=end-((end-1-bank*64-j)&255);
            struct ps rec={.serial=seq,.op='Q',.tick=seq,.epoch=1};
            fwrite(&rec,sizeof rec,1,f);
        }
        fputc('\n',f);
        assert(!fclose(f));
    }
}
static void selftest(void){
    root=".";
    struct channel *c=channels+1;
    fixture(196);
    drain(c,196);
    assert(c->received==196 && !c->lost && rows[195].serial==196);
    drain(c,196);
    assert(c->received==196);
    fixture(500);
    drain(c,500);
    assert(c->lost==48 && c->received==452 && c->pos==500);
    c->pos=UINT32_MAX-40;
    fixture(15);
    drain(c,15);
    assert(c->pos==15 && c->received==508 && c->lost==48);
    fixture(300);
    drain(c,16);
    assert(c->pos==15 && c->retries==1);
    drain(c,300);
    assert(c->pos==300 && c->lost==77);
    assert(!remove("ps4_p0"));
    drain(c,301);
    assert(c->errors==1 && c->pos==300);
    fixture(301);
    drain(c,301);
    assert(c->pos==301 && c->received==765);
    puts("PASS 196-row burst, duplicate poll, exact overrun, wrap, race and retry");
}
int main(int argc,char **argv){
    if(argc==2 && !strcmp(argv[1],"--test")){
        char dir[]="/tmp/ps4check.XXXXXX";
        assert(mkdtemp(dir) && !chdir(dir));
        selftest();
        for(int i=0;i<4;i++){char file[]="ps4_p0";file[5]+=(char)i;remove(file);}
        assert(!chdir("/") && !rmdir(dir));
        return 0;
    }
    if(argc!=1 || chdir("/tmp/ba3mon")) return 2;
    U h[9]={0},epoch=0;
    while(access("stop",F_OK)){
        for(int j=0;j<10;j++){
            char s[256];
            U tmp[9];
            int n=read_attr("heads",s,sizeof s-1);
            if(n>0) s[n]=0;
            if(n<=0 || sscanf(s,"v1 %u %u %u %u %u %u %u %u %u",tmp,tmp+1,tmp+2,tmp+3,tmp+4,tmp+5,tmp+6,tmp+7,tmp+8)!=9){
                errors++;
                if(!epoch) return 3;
            }else{
                if(!tmp[8] || (epoch && tmp[8]!=epoch)) return 4;
                epoch=tmp[8];
                memcpy(h,tmp,sizeof h);
                drain(channels,h[0]);
                drain(channels+2,h[2]);
                drain(channels+1,h[1]);
            }
            usleep(100000);
        }
        snapshot(h);
    }
    return 0;
}
