"""Exercise the compiled observer and check every byte of the watchdog input."""
from test_shadow import *

def totals(size):
    return struct.unpack('<III', u.mem_read(D+sym('sizes')+12*(size-1),12))

def check(dead, pending, grace=False):
    put(ini+84,pending)
    put(ini+243,dead)
    expected=bytearray(u.mem_read(ini,256))
    if grace: expected[243]=1
    run('W')
    assert bytes(u.mem_read(ini,256))==bytes(expected)

def trial(size, mode, head=4095, start=2**32-150):
    select(0)
    run('B')
    put(D+sym('ps4_epoch'),17)
    put(sta+211,1)
    put(ini+238,0)
    put(ini+90,head)
    clock(start-10)
    release(head)
    ps4('Q')
    clock(start)
    ps4('M')
    check(0,1)
    clock(start+103)
    check(1,1)
    clock(start+207)
    if mode!='missing':
        ps4('X')
        run('F',residual=int(mode=='residual'))
    for i in range(1,size+1):
        packet(i)
        release((head+i)&4095)
        ps4('Q')
        ps4('M')
    if mode=='wake': ps4('D',True)
    if mode=='epoch': put(D+sym('ps4_epoch'),18)
    if mode=='late': clock(start+300)
    if mode=='awake': put(sta+211,0)
    n,m,g=totals(size)
    extra=val('would_defer')
    deferred=val('deferred')
    grace=size<3 and mode not in ('late','awake')
    check(2,size,grace)
    r=verdict()
    reason={'match':0,'missing':3,'residual':4,'wake':6,'epoch':1,'late':2,'awake':2}[mode]
    assert r[8]==size and r[-1]==reason,(size,mode,r)
    assert totals(size)==(n+1,m+(reason==0),g)
    assert val('deferred')==deferred+grace
    assert val('would_defer')==extra+(size==3 and reason==0)
    if reason==0:
        assert r[5] and r[6:10]==(head,0,size,size) and r[4]==207
    clock(start+312)
    check(2,size)
    assert verdict()[-1]==(7 if grace else 1)
    assert totals(size)==(n+2,m+(reason==0),g+grace)
    assert val('deferred')==deferred+grace
    assert val('would_defer')==extra+(size==3 and reason==0)
    run('E')

for size in (1,2,3):
    for mode in ('match','missing','residual','wake','epoch','late','awake'):
        trial(size,mode)
    print('Size',size,'passed with wrap, PS3b overlap and no rearm')
for count,tid in [(0,0),(4,0),(65535,0),(1,6),(2,7)]:
    run('B')
    n=val('decisions')
    put(ini+2,tid)
    check(2,count)
    assert val('decisions')==n
    run('E')
print('Out-of-scope filters passed')
