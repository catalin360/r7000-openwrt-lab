#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "wl_lab_dma.h"
typedef int atomic_t;
#define ATOMIC_INIT(x) (x)
#define READ_ONCE(v) (v)
#define ARRAY_SIZE(x) (sizeof(x)/sizeof(*x))
#define atomic_inc(p) (++*(p))
#define atomic_read(p) (*(p))
#define atomic_set(p,v) (*(p)=(v))
#define cmpxchg(p,a,b) __sync_val_compare_and_swap(p,a,b)
#define atomic_try_cmpxchg(p,a,b) __atomic_compare_exchange_n(p,a,b,0,__ATOMIC_SEQ_CST,__ATOMIC_SEQ_CST)
#include "queue-impl.inc"
int main(void) {
 char slots[33][32];
 unsigned int i;
 for(i=0;i<32;i++) {
   wl_lab_queue(slots[i],1,2,0,WLQ_IN);
   wl_lab_queue(slots[i],2,2,1,WLQ_HEAD);
   wl_lab_queue(slots[i],1,2,0,WLQ_OUT);
   wl_lab_queue(slots[i],0,2,0,WLQ_FLUSH);
 }
 for(i=0;i<32;i++) {
   struct lab_queue *q=&lab_q[i];
   assert(q->peak==2 && q->full==1 && q->prec_full==1 && q->depth==0);
   assert(q->in==1 && q->head==1 && q->out==1 && q->flush==1);
 }
 wl_lab_queue(slots[32],1,1,1,WLQ_IN);
 assert(lab_untracked==1);
 wl_lab_event("eth3",WLQ_INPUT);
 wl_lab_event("eth4",WLQ_STOP);
 wl_lab_event(NULL,WLQ_ALLOC_FAIL);
 assert(lab_ev[0][WLQ_INPUT]==1 && lab_ev[1][WLQ_STOP]==1 && lab_ev[2][WLQ_ALLOC_FAIL]==1);
 puts("PASS: 32 slots, peak, full, precedence, flush, overflow and interface accounting");
}
