#include <linux/module.h>
#include <linux/kernel.h>
#include <linux/jiffies.h>
#include <linux/spinlock.h>

static unsigned int enabled;
module_param_named(lab_ba_enable, enabled, uint, 0600);
static DEFINE_SPINLOCK(guard);
struct session { const void *ini; u32 id, since; u8 phase, multi, moved; u16 head; };
static unsigned int deferred, cleared, expired, interrupted;
module_param_named(ps3_deferred, deferred, uint, 0400);
module_param_named(ps3_cleared, cleared, uint, 0400);
module_param_named(ps3_expired, expired, uint, 0400);
module_param_named(ps3_interrupted, interrupted, uint, 0400);
static struct session sessions[128];
static unsigned int ps4_epoch;
static u32 id4;
struct binding {
    const u8 *ptr;
    struct session *session;
    u32 epoch, id, gen;
    u16 seq;
    u8 tid, queued, expired;
};
static struct binding links4[1024];
static inline struct binding *binding4(const u8 *pkt)
{
    unsigned long k=(unsigned long)pkt;
    return &links4[((k>>5)^(k>>13))&1023];
}
struct sample {
    u32 tick, gen, serial;
    u16 seq, pending, head, last;
    u8 tid, ps, progress, dead, op;
    u32 epoch, cookie;
};
static struct sample ring[40];
/* All storage is static and contains only scalar fields. Guard also protects
 * the counters. Export independent sequence spaces for each channel. */
static struct sample priority_ba[128];
static u32 priority_count, omitted_r, omitted_c;
static u8 release_budget[128];
static unsigned int serial, generation, missed;
void lab_ba_event(u8 *ini, unsigned int op, const u8 *pkt, const u8 *sta);
static inline u16 half(const u8 *p) { u16 v; memcpy(&v,p,2); return v; }

struct life {
    const u8 *ptr;
    u32 epoch, id, first;
    u8 origin;
};
static struct life lives[256];

/* Observation only. All calls run under guard. No packet dereferences here. */
struct shadow_state {
    u32 epoch, tick, adjusted, ids[3];
    const u8 *ptrs[3];
    u16 remaining;
    u8 stage, seen, releases, invalid;
};
struct verdict {
    u32 serial, tick, epoch, gen, elapsed, adjusted;
    u16 head, remaining, pending;
    u8 releases, reason;
};
static struct shadow_state shadows[128];
static struct verdict verdicts[24];
static u32 decisions, would_defer;
struct size_totals { u32 checks, matches, spent; };
static struct size_totals sizes[3];

static __always_inline void observe4(const struct session *s, const u8 *ini,
        unsigned int op, const u8 *pkt, const u8 *sta, u32 epoch, u32 cookie)
{
    struct shadow_state *a=&shadows[s-sessions];
    const struct binding *b;
    const struct life *c;
    struct verdict *r;
    u32 now=(u32)jiffies, age=now-s->since, i, reason=0;
    u16 head=half(ini+90), pending=half(ini+84);
    if (op=='B' || op=='E' || !epoch || !s->id) {
        a->stage=0;
        return;
    }
    if (op=='W' && !ini[0xf3]) {
        a->epoch=epoch;
        a->stage=1;
        a->seen=a->releases=a->invalid=0;
        a->remaining=65535;
        a->adjusted=0;
        return;
    }
    if (a->epoch!=epoch) a->stage=0;
    if (op=='W' && ini[0xf3]==1) {
        a->stage=(a->stage==1 && s->phase==1 && head==s->head)?2:0;
        return;
    }
    if (a->stage==2 && op=='F') {
        if (a->seen || !cookie || !pkt || half(pkt+44)!=s->head) a->invalid=1;
        a->seen=1;
        a->adjusted=cookie;
        a->remaining=pending;
        a->tick=now;
        return;
    }
    if (a->stage==2 && a->seen && op=='R') {
        i=a->releases;
        if (i<255) a->releases++;
        if (i>=3 || !cookie || !pkt || now!=a->tick ||
            half(pkt+44)!=((s->head+i+1)&4095)) {
            a->invalid=1;
            return;
        }
        a->ids[i]=cookie;
        a->ptrs[i]=pkt;
        return;
    }
    if (op!='W') return;
    if (ini[0xf3]!=2 || ini[2]!=0 || !pending || pending>3) {
        a->stage=0;
        return;
    }
    /* Phase 3 is the check following real PS3b grace. Never grant twice. */
    if (s->phase==3) reason=7;
    else if (a->stage!=2 || s->phase!=2 || s->moved || head!=s->head || head>=4096)
        reason=1;
    else if (!sta || !sta[0xd3] || ini[0xee] || ini[0xf0]>49 || !age || age>=3*HZ)
        reason=2;
    else if (!a->seen || !a->adjusted) reason=3;
    else if (a->remaining) reason=4;
    else if (a->invalid || a->tick!=now || a->releases!=pending ||
             half(ini+92)!=((head+pending)&4095)) reason=5;
    else for (i=0;i<pending;i++) {
        b=binding4(a->ptrs[i]);
        c=&lives[(b-links4)&255];
        if (b->ptr!=a->ptrs[i] || b->session!=s || b->gen!=s->id ||
            b->epoch!=epoch || b->id!=a->ids[i] || !b->queued || b->expired ||
            b->tid || b->seq!=((head+i+1)&4095) || c->ptr!=b->ptr ||
            c->epoch!=epoch || c->id!=b->id || c->origin!='-' || c->first!=now) {
            reason=6;
            break;
        }
    }
    r=&verdicts[decisions%ARRAY_SIZE(verdicts)];
    r->serial=++decisions;
    r->tick=now; r->epoch=epoch; r->gen=s->id;
    r->elapsed=age; r->head=head; r->pending=pending;
    r->adjusted=a->stage==2?a->adjusted:0;
    r->remaining=a->stage==2?a->remaining:65535;
    r->releases=a->stage==2?a->releases:0;
    r->reason=reason;
    sizes[pending-1].checks++;
    if (reason==7) sizes[pending-1].spent++;
    if (!reason) {
        sizes[pending-1].matches++;
        /* Sizes 1 and 2 already fall under the existing grace policy.
         * Count only incremental hypothetical deferrals in would_defer. */
        if (pending==3) would_defer++;
    }
    a->stage=0;
}

/* Wake Shadow observes the last linked wake and the actual DELBA site.
 * All state is private, under guard. No stores to driver state or packets. */
struct wake_slot {
    u32 epoch, prev, wake, cookie, ack, at, selected;
    u16 head,last,seq;
    u8 prior, multiple, transition, acknowledged;
    const u8 *ptr;
};
struct wake_row {
    u32 serial,tick,epoch,gen,cookie,wake,ack,entry;
    u16 head,last,seq,pending;
    u8 op,match,ps,progress,dead,bar;
};
static struct wake_slot wakes[128];
static struct wake_row wake_rows[24];
static u32 wake_serial, wake_checks, wake_matches, wake_delba, wake_linked, wake_late_ack;

static __always_inline void inspect_wake(const struct session *s,const u8 *ini,
        unsigned int op,const u8 *sta,u32 epoch)
{
    struct wake_slot *w=&wakes[s-sessions];
    struct wake_row *row;
    const struct binding *b;
    u32 now=(u32)jiffies, interval=now-w->prev;
    u16 head=half(ini+90), last=half(ini+92), pending=half(ini+84);
    bool match=false;
    if (op=='B' || op=='E' || !epoch || !s->id || !sta || ini[2]) {
        w->epoch=0;
        return;
    }
    if (w->epoch!=epoch) {
        w->prior=w->transition=w->multiple=w->acknowledged=0;
        w->selected=w->cookie=w->wake=w->ack=w->at=0;
        w->seq=65535;
        w->epoch=epoch;
    }
    if (op=='W') {
        w->transition=w->prior && !sta[0xd3] && ini[0xf3]==1 && pending==1;
        w->selected=0;
        w->at=now;
        if (w->transition && w->cookie && !w->multiple && !w->acknowledged &&
            now-w->wake<=5 && interval>=90 && interval<=120 &&
            !ini[0xee] && ini[0xf0]<=49 && s->phase==1 &&
            w->head==head && w->last==last && last==w->seq &&
            last<4096 && head==((last+1)&4095)) {
            b=binding4(w->ptr);
            if (b->ptr==w->ptr && b->session==s && b->gen==s->id &&
                b->epoch==epoch && b->id==w->cookie && b->queued &&
                !b->expired && b->seq==last && b->tid==0) {
                w->selected=w->cookie;
                match=true;
            }
        }
        w->prior=sta[0xd3] && !ini[0xf3] && pending==1 && !ini[0xee] && ini[0xf0]<=49;
        w->head=head; w->last=last; w->prev=now;
        if (!w->transition) {
            w->cookie=w->wake=w->ack=w->multiple=w->acknowledged=0;
            w->seq=65535;
            return;
        }
        wake_checks++;
        if (match) wake_matches++;
    } else {
        wake_delba++;
        match=w->transition && w->selected && w->selected==w->cookie &&
              w->head==head && w->last==last && now-w->at<=100 && !w->multiple;
        if (match) {
            wake_linked++;
            if (w->acknowledged) wake_late_ack++;
        }
    }
    row=&wake_rows[wake_serial%ARRAY_SIZE(wake_rows)];
    row->serial=++wake_serial; row->tick=now; row->epoch=epoch; row->gen=s->id;
    row->cookie=w->cookie; row->wake=w->wake; row->ack=w->ack; row->entry=w->at;
    row->head=head; row->last=last; row->seq=w->seq; row->pending=pending;
    row->op=op; row->match=match; row->ps=sta[0xd3]; row->progress=ini[0xee];
    row->dead=ini[0xf3]; row->bar=ini[0xf0];
}

void lab_ba_event(u8 *ini, unsigned int op, const u8 *pkt, const u8 *sta)
{
    struct session *s=NULL;
    struct sample *r;
    unsigned long flags;
    unsigned int i;
    struct binding *link=NULL;
    u32 epoch, cookie=0;
    if (!ini) return;
    if (op!='B' && op!='E' && op!='W' && op!='V' && !READ_ONCE(enabled) &&
        !(pkt && READ_ONCE(ps4_epoch))) return;
    spin_lock_irqsave(&guard,flags);
    for (i=0;i<ARRAY_SIZE(sessions);i++) {
        if (sessions[i].ini==ini) { s=&sessions[i]; break; }
        if (!sessions[i].ini && !s) s=&sessions[i];
    }
    if (!s) { missed++; goto done; }
    if (op=='B') {
        s->ini=ini;
        s->id=++generation; s->phase=0;
    }
    if (!s->ini) { if (op!='E') missed++; goto done; }
    epoch=READ_ONCE(ps4_epoch);
    if (op=='V'||op=='B'||op=='E'||op=='W')
        inspect_wake(s,ini,op,sta,epoch);
    if (op=='V') goto done;
    if (epoch && pkt && (op=='R'||op=='F')) {
        u32 tag,tid;
        u16 seq=half(pkt+44);
        memcpy(&tag,pkt+40,4);
        memcpy(&tid,pkt+136,4);
        link=binding4(pkt);
        if (op=='R') {
            link->ptr=NULL;
            if ((tag&1024) && seq<4096 && tid<8 && tid==ini[2] && seq==half(ini+92)) {
                link->ptr=pkt;
                link->session=s;
                link->id=++id4;
                link->epoch=epoch;
                link->gen=s->id;
                link->seq=seq;
                link->tid=tid;
                link->queued=link->expired=0;
                cookie=link->id;
            }
        } else if (link->ptr==pkt) {
            if (link->session==s && link->gen==s->id && link->epoch==epoch &&
                link->expired && link->queued && link->tid==tid && tid==ini[2] &&
                (tag&1024) && link->seq==seq) cookie=link->id;
            link->ptr=NULL;
        }
    }
    if (epoch) {
        u8 *budget=&release_budget[s-sessions];
        if (op=='F') *budget=3;
        if (op=='B' || op=='E' || op=='W') *budget=0;
        if (op=='C') omitted_c++;
        else if (op=='R' && !*budget) omitted_r++;
        else {
            if (op=='R') (*budget)--;
            r=&priority_ba[priority_count & 127];
            r->serial=++priority_count;
            r->tick=(u32)jiffies;
            r->gen=s->id;
            r->op=op;
            r->tid=ini[2];
            r->seq=pkt ? half(pkt+44) : 65535;
            r->pending=half(ini+84);
            r->head=half(ini+90);
            r->last=half(ini+92);
            r->ps=sta ? sta[0xd3] : 255;
            r->progress=ini[0xee];
            r->dead=ini[0xf3];
            r->epoch=cookie?epoch:0;
            r->cookie=cookie;
        }
    }
    if (READ_ONCE(enabled)) {
        r=&ring[serial%ARRAY_SIZE(ring)];
        r->serial=++serial;
        r->tick=(u32)jiffies;
        r->gen=s->id;
        r->op=op;
        r->tid=ini[2];
        r->seq=pkt ? half(pkt+44) : 65535;
        r->pending=half(ini+84);
        r->head=half(ini+90);
        r->last=half(ini+92);
        r->ps=sta ? sta[0xd3] : 255;
        r->progress=ini[0xee];
        r->dead=ini[0xf3];
        r->epoch=cookie?epoch:0; r->cookie=cookie;
    }
    observe4(s,ini,op,pkt,sta,epoch,cookie);
    /* Watchdog entry, before the stock increment. No synthetic ACK. */
    if (op=='W') {
        u32 now=(u32)jiffies;
        u8 dead=ini[0xf3];
        bool idle=ini[0xee] || !half(ini+84);
        u16 pending=half(ini+84), head=half(ini+90);
        bool eligible=sta && sta[0xd3] && ini[2]==0 && pending<=2 &&
                      !idle && ini[0xf0]<=49;
        if (s->phase==3) {
            if (idle) cleared++;
            else if (eligible && dead==2) expired++;
            else interrupted++;
            s->phase=0;
        }
        /* A moving tail does not clear a stalled BA window. */
        if (!dead) {
            s->head=head;
            s->multi=0;
            s->moved=0;
        }
        if (head!=s->head || head>=4096) s->moved=1;
        if (pending==2) s->multi=1;
        if (!eligible || (s->multi && s->moved)) s->phase=0;
        else if (!dead) {
            s->since=now;
            s->phase=1;
        } else if (dead==1 && s->phase==1) {
            s->phase=2;
        } else if (dead==2 && s->phase==2 && (u32)(now-s->since)<3*HZ) {
            WRITE_ONCE(ini[0xf3],1);
            s->phase=3;
            deferred++;
        } else s->phase=0;
    }
    if (op=='E') {
        if (s->phase==3) interrupted++;
        s->ini=NULL;
    }
done:
    spin_unlock_irqrestore(&guard,flags);
}
static int read_ba(char *buf,const struct kernel_param *kp)
{
    unsigned long flags;
    unsigned int i,end,count,lost;
    int n;
    struct sample r;
    spin_lock_irqsave(&guard,flags);
    end=serial;
    lost=missed;
    spin_unlock_irqrestore(&guard,flags);
    count=min_t(unsigned int,end,ARRAY_SIZE(ring));
    n=scnprintf(buf,PAGE_SIZE,"missed=%u overwritten=%u hz=%u\nserial tick gen op tid seq pending head last ps progress dead epoch cookie\n",lost,end-count,HZ);
    for (i=end-count;i!=end;i++) {
        spin_lock_irqsave(&guard,flags);
        r=ring[i%ARRAY_SIZE(ring)];
        spin_unlock_irqrestore(&guard,flags);
        if (r.serial!=i+1) return -EAGAIN;
        n+=scnprintf(buf+n,PAGE_SIZE-n,"%u %u %u %c %u %d %u %u %u %d %u %u %u %u\n",
            r.serial,r.tick,r.gen,r.op,r.tid,r.seq<4096?r.seq:-1,r.pending,r.head,r.last,
            r.ps==255?-1:r.ps,r.progress,r.dead,r.epoch,r.cookie);
    }
    return n;
}
static const struct kernel_param_ops ba_ops={.get=read_ba};
module_param_cb(lab_ba_trace,&ba_ops,NULL,0400);

/* PS4 observation only. A fresh nonzero epoch starts a distinct capture. */

module_param_named(ps4_epoch, ps4_epoch, uint, 0600);

struct row4 {
    u32 serial, tick, epoch, id, age;
    u16 seq;
    u8 tid, op, origin;
    u32 gen;
};
static struct row4 history[36];
static struct row4 ps_bulk[256], ps_expiry[64];
static u32 expiry_count;
static u32 total4, collision4, unknown4;
void lab_ps_event(const u8 *pkt, unsigned int op, unsigned int wake, unsigned int unused);
void lab_ps_event(const u8 *pkt, unsigned int op, unsigned int wake, unsigned int unused)
{
    unsigned long flags;
    u32 epoch=READ_ONCE(ps4_epoch), now, pri, tag;
    struct life *c;
    struct row4 *r;
    struct binding *link;
    unsigned long key=(unsigned long)pkt;
    if (!epoch || !pkt) return;
    c=&lives[((key>>5)^(key>>13))&255];
    link=binding4(pkt);
    if ((op=='A'||op=='K'||op=='Z') && READ_ONCE(c->ptr)!=pkt && READ_ONCE(link->ptr)!=pkt) return;
    spin_lock_irqsave(&guard,flags);
    now=(u32)jiffies;
    if (link->ptr==pkt && (link->epoch!=epoch || !link->session->ini ||
        link->session->id!=link->gen || (op=='Q' && link->queued))) link->ptr=NULL;
    if (op=='Z' || op=='A' || op=='K') {
        if (link->ptr==pkt && (c->ptr!=pkt || c->epoch!=epoch || c->id!=link->id))
            link->ptr=NULL;
    }
    if (op=='Q' || c->ptr!=pkt || c->epoch!=epoch) {
        if (op=='A'||op=='K'||op=='Z') goto done;
        if (c->ptr && c->epoch==epoch) collision4++;
        c->ptr=pkt;
        c->epoch=epoch;
        c->id=++id4;
        c->first=now;
        c->origin='-';
        if (op!='Q') unknown4++;
    }
    if (op=='D'||op=='J') c->origin=wake?'W':'D';
    if (op=='A'||op=='K') {
        if (c->origin=='-') goto done;
    }
    r=&history[total4%ARRAY_SIZE(history)];
    r->serial=++total4;
    r->tick=now;
    r->epoch=epoch;
    r->id=c->id;
    r->age=now-c->first;
    r->op=op;
    r->origin=c->origin;
    r->seq=65535;
    r->tid=255;
    if (op!='Z') {
        memcpy(&tag,pkt+40,4);
        memcpy(&pri,pkt+136,4);
        if (pri<8) r->tid=pri;
        if ((tag&1024) && half(pkt+44)<4096) r->seq=half(pkt+44);
    }
    r->gen=0;
    if (link->ptr==pkt) {
        if (op=='Z' || link->tid!=r->tid || link->seq!=r->seq) {
            link->ptr=NULL;
        } else {
            if (op=='Q') {
                c->id=r->id=link->id;
                link->queued=1;
            }
            if (link->queued && link->id==c->id) {
                struct wake_slot *ws=&wakes[link->session-sessions];
                r->gen=link->gen;
                if (ws->epoch==epoch && !r->tid && r->origin=='W') {
                    if (op=='D'||op=='J') {
                        if (ws->cookie) ws->multiple=1;
                        ws->ptr=pkt; ws->cookie=r->id; ws->wake=now;
                        ws->seq=r->seq; ws->ack=0; ws->acknowledged=0;
                    } else if ((op=='A'||op=='K') && ws->cookie==r->id &&
                               ws->ptr==pkt && ws->seq==r->seq) { ws->ack=now; ws->acknowledged=1; }
                }
                if (op=='X') link->expired=1;
            }
            if (op=='A'||op=='K') link->ptr=NULL;
        }
    }
    ps_bulk[(total4-1)&255]=*r;
    if (op=='X') {
        ps_expiry[expiry_count&63]=*r;
        expiry_count++;
    }
    if (op=='Z'||op=='X'||op=='A'||op=='K') c->ptr=NULL;
done:
    spin_unlock_irqrestore(&guard,flags);
}
static int read_ps4(char *buf,const struct kernel_param *kp)
{
    unsigned long flags;
    unsigned int i,end,count,collisions,unknown;
    struct row4 r;
    int n;
    spin_lock_irqsave(&guard,flags);
    end=total4;
    collisions=collision4;
    unknown=unknown4;
    spin_unlock_irqrestore(&guard,flags);
    count=min_t(unsigned int,end,ARRAY_SIZE(history));
    n=scnprintf(buf,PAGE_SIZE,"overwritten=%u displaced=%u partial=%u hz=%u\nserial tick epoch id age op origin tid seq gen\n",end-count,collisions,unknown,HZ);
    for (i=end-count;i!=end;i++) {
        spin_lock_irqsave(&guard,flags);
        r=history[i%ARRAY_SIZE(history)];
        spin_unlock_irqrestore(&guard,flags);
        if (r.serial!=i+1) return -EAGAIN;
        n+=scnprintf(buf+n,PAGE_SIZE-n,"%u %u %u %u %u %c %c %d %d %u\n",
            r.serial,r.tick,r.epoch,r.id,r.age,r.op,r.origin,r.tid==255?-1:r.tid,r.seq==65535?-1:r.seq,r.gen);
    }
    return n;
}
static const struct kernel_param_ops ps4_ops={.get=read_ps4};
module_param_cb(ps4_trace,&ps4_ops,NULL,0400);

static int read_shadow(char *buf,const struct kernel_param *kp)
{
    unsigned long flags;
    u32 end,yes,i;
    struct size_totals stats[3];
    int n;
    struct verdict r;
    spin_lock_irqsave(&guard,flags);
    end=decisions; yes=would_defer;
    memcpy(stats,sizes,sizeof(stats));
    spin_unlock_irqrestore(&guard,flags);
    n=scnprintf(buf,PAGE_SIZE,"decisions=%u would_defer=%u hz=%u checks123=%u,%u,%u matches123=%u,%u,%u spent123=%u,%u,%u\nserial tick epoch gen elapsed adjusted head remaining pending releases reason\n",end,yes,HZ,
        stats[0].checks,stats[1].checks,stats[2].checks,
        stats[0].matches,stats[1].matches,stats[2].matches,
        stats[0].spent,stats[1].spent,stats[2].spent);
    for (i=end-min_t(u32,end,ARRAY_SIZE(verdicts));i!=end;i++) {
        spin_lock_irqsave(&guard,flags);
        r=verdicts[i%ARRAY_SIZE(verdicts)];
        spin_unlock_irqrestore(&guard,flags);
        if (r.serial!=i+1) return -EAGAIN;
        n+=scnprintf(buf+n,PAGE_SIZE-n,"%u %u %u %u %u %u %u %u %u %u %u\n",
            r.serial,r.tick,r.epoch,r.gen,r.elapsed,r.adjusted,r.head,r.remaining,
            r.pending,r.releases,r.reason);
    }
    return n;
}
static const struct kernel_param_ops shadow_ops={.get=read_shadow};
module_param_cb(ps4_shadow,&shadow_ops,NULL,0400);

/* Private laboratory ABI v1. A fixed bank carries 64 native LE records.
 * Userspace verifies the serial and maintains its own cursor. No shared
 * selector, destructive reads or page-sized text formatting on the hot path. */
static int get_heads(char *buf,const struct kernel_param *kp)
{
    unsigned long flags;
    u32 a,b,c,d,e,f,g,h,i;
    spin_lock_irqsave(&guard,flags);
    a=priority_count; b=total4; c=expiry_count; d=omitted_r; e=omitted_c;
    f=collision4; g=unknown4; h=missed; i=READ_ONCE(ps4_epoch);
    spin_unlock_irqrestore(&guard,flags);
    return scnprintf(buf,PAGE_SIZE,"v1 %u %u %u %u %u %u %u %u %u\n",a,b,c,d,e,f,g,h,i);
}
static const struct kernel_param_ops head_ops={.get=get_heads};
module_param_cb(ps4_heads,&head_ops,NULL,0400);
#define BANK(name,array,index,counter) \
static int get_##name(char *buf,const struct kernel_param *kp) \
{ \
    unsigned long flags; \
    u32 end; \
    size_t bytes=64*sizeof(array[0]); \
    BUILD_BUG_ON(64*sizeof(array[0])+8>=PAGE_SIZE); \
    spin_lock_irqsave(&guard,flags); \
    end=counter; \
    memcpy(buf+4,&array[(index)*64],bytes); \
    spin_unlock_irqrestore(&guard,flags); \
    memcpy(buf,&end,4); \
    buf[bytes+4]='\n'; \
    return bytes+5; \
} \
static const struct kernel_param_ops ops_##name={.get=get_##name}; \
module_param_cb(name,&ops_##name,NULL,0400)
BANK(ps4_b0,priority_ba,0,priority_count);
BANK(ps4_b1,priority_ba,1,priority_count);
BANK(ps4_p0,ps_bulk,0,total4);
BANK(ps4_p1,ps_bulk,1,total4);
BANK(ps4_p2,ps_bulk,2,total4);
BANK(ps4_p3,ps_bulk,3,total4);
BANK(ps4_x0,ps_expiry,0,expiry_count);

static int read_wake(char *buf,const struct kernel_param *kp)
{
    unsigned long flags;
    struct wake_row r;
    u32 end,i,a,b,c,d,e;
    int n;
    spin_lock_irqsave(&guard,flags);
    end=wake_serial; a=wake_checks; b=wake_matches; c=wake_delba;
    d=wake_linked; e=wake_late_ack;
    spin_unlock_irqrestore(&guard,flags);
    n=scnprintf(buf,PAGE_SIZE,"checks=%u candidates=%u delba0=%u linked=%u late_ack=%u hz=%u\nserial tick epoch gen cookie wake ack entry head last seq pending op match ps progress dead bar\n",a,b,c,d,e,HZ);
    for(i=end-min_t(u32,end,ARRAY_SIZE(wake_rows));i!=end;i++){
        spin_lock_irqsave(&guard,flags);
        r=wake_rows[i%ARRAY_SIZE(wake_rows)];
        spin_unlock_irqrestore(&guard,flags);
        if(r.serial!=i+1) return -EAGAIN;
        n+=scnprintf(buf+n,PAGE_SIZE-n,"%u %u %u %u %u %u %u %u %u %u %u %u %c %u %u %u %u %u\n",
            r.serial,r.tick,r.epoch,r.gen,r.cookie,r.wake,r.ack,r.entry,r.head,r.last,r.seq,r.pending,
            r.op,r.match,r.ps,r.progress,r.dead,r.bar);
    }
    return n;
}
static const struct kernel_param_ops wake_ops={.get=read_wake};
module_param_cb(ps4_wake,&wake_ops,NULL,0400);
