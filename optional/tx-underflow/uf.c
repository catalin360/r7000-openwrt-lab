/* Handles a transmit status that reports a FIFO underflow and zero
 * consumed frames. The vendor code removes the head frame and then asks for a full radio reset. */
#include <linux/module.h>
#include <linux/kernel.h>
#include <linux/jiffies.h>

extern unsigned int wlc_dotxstatus(void *wlc, u8 *txs, u32 s2, u32 r3);

static unsigned int uf_guard = 1;                   /* 0 = vendor behaviour */
module_param(uf_guard, uint, 0600);
static unsigned int uf_ignored, uf_resumed, uf_moved, uf_forced;
module_param(uf_ignored, uint, 0400);               /* statuses skipped */
module_param(uf_resumed, uint, 0400);               /* next status had the same frame id */
module_param(uf_moved, uint, 0400);                 /* next status had another frame id */
module_param(uf_forced, uint, 0400);                /* guard gave up, vendor reset requested */

struct pend { unsigned long since; u16 fid, txin; u8 on, count; };
static struct { void *wlc; struct pend q[6]; } radio[2];

#define U16(p, o) (*(const u16 *)((const u8 *)(p) + (o)))
#define PTR(p, o) (*(u8 **)((u8 *)(p) + (o)))

unsigned int lab_dotxstatus(void *wlc, u8 *txs, u32 s2, u32 r3);
unsigned int lab_dotxstatus(void *wlc, u8 *txs, u32 s2, u32 r3)
{
	struct pend *p, *q;
	u16 fid = U16(txs, 2), raw = U16(txs, 0x10);
	unsigned int i, n = fid & 7;
	u8 *di;

	for (i = 0; i < 2; i++)
		if (READ_ONCE(radio[i].wlc) == wlc || !cmpxchg(&radio[i].wlc, NULL, wlc))
			break;
	if (i == 2 || n > 5)
		goto vendor;
	q = radio[i].q;
	p = &q[n];
	if (p->on && (raw & 0x7f00)) {
		if (p->fid == fid) uf_resumed++; else uf_moved++;
		p->on = 0;
	}
	/* Another queue still reports: has a skipped frame been stuck for half a second? */
	for (i = 0; i < 6; i++) {
		if (!q[i].on || time_before(jiffies, q[i].since + HZ / 2))
			continue;
		di = ((u8 **)PTR(wlc, 0x14))[i];
		q[i].on = 0;
		if (di && U16(di, 0x48) == q[i].txin && U16(di, 0x48) != U16(di, 0x4a)) {
			uf_forced++;
			return 1;
		}
	}
	/* zero consumed (0x7f00) and suppressed because of underflow (code 6 in 0x00f0) */
	if (!READ_ONCE(uf_guard) || (raw & 0x7ff0) != 0x0060 || PTR(wlc, 0)[0x2d])
		goto vendor;
	di = ((u8 **)PTR(wlc, 0x14))[n];
	if (!di || U16(di, 0x48) == U16(di, 0x4a))
		goto vendor;
	if (!p->on) {
		p->on = 1; p->count = 0; p->fid = fid; p->since = jiffies; p->txin = U16(di, 0x48);
	}
	if (p->fid != fid || ++p->count > 8) {
		p->on = 0;
		uf_forced++;
		goto vendor;
	}
	uf_ignored++;
	return 0;
vendor:
	return wlc_dotxstatus(wlc, txs, s2, r3);
}
