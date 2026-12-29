from test_link import *
def val(n): return get(D+sym(n))
def clock(t): put(STUB+16,t & 0xffffffff)
def verdict():
    n=val('decisions')
    return struct.unpack('<6I3H2B',u.mem_read(D+sym('verdicts')+32*((n-1)%24),32))
def watch(dead,count):
    put(ini+84,count)
    put(ini+243,dead)
    before=bytes(u.mem_read(ini,256))
    run('W')
    assert bytes(u.mem_read(ini,256))==before
def packet(i):
    p.pkt=v.pkt=pkt+i*256
def case(mode,expected,head=120,start=1300):
    select(0)
    run('B')
    put(D+sym('ps4_epoch'),11)
    put(sta+211,1)
    put(ini+238,0)
    put(ini+90,head)
    clock(start-95)
    release(head)
    ps4('Q')
    clock(start)
    watch(0,1)
    clock(start+104)
    if mode=='office':
        packet(1)
        release(head+1)
        ps4('Q')
        packet(0)
    watch(1,2 if mode=='office' else 1)
    clock(start+(300 if mode=='late' else 208))
    if mode!='missing':
        if mode!='unmatched': ps4('X')
        run('F',residual=int(mode=='office'))
        if mode=='duplicate': run('F')
    for i in range(2 if mode=='office' else 1,4):
        packet(i)
        release((head+i)&4095)
        if mode!='noqueue' or i!=2: ps4('Q')
        if i==2 and mode in ['X','D','J','Z','Q']: ps4(mode)
    if mode=='tick': clock(start+209)
    if mode=='epoch': put(D+sym('ps4_epoch'),12)
    if mode=='awake': put(sta+211,0)
    if mode=='moved': put(ini+90,(head+1)|(((head+3)&4095)<<16))
    if mode=='collision':
        p.pkt=v.pkt=pkt+512+8224
        ps4('Q')
    if mode=='progress': put(ini+238,1)
    n=val('decisions')
    yes=val('would_defer')
    watch(2,3)
    r=verdict()
    assert val('decisions')==n+1 and r[-1]==expected,(mode,r)
    assert val('would_defer')==yes+(expected==0)
    if mode=='office': assert r[5] and r[7]==1 and r[9]==2
    if mode=='clean':
        watch(2,3)
        assert verdict()[-1]==1 and val('would_defer')==yes+1
    run('E')
    print(mode,expected)
for mode,reason in [('clean',0),('office',4),('missing',3),('unmatched',3),
                    ('late',2),('awake',2),('progress',2),('moved',1),
                    ('tick',5),('epoch',1),('duplicate',3),('noqueue',6),
                    ('X',6),('D',6),('J',6),('Q',6),('Z',6),('collision',6)]:
    case(mode,reason)
for i in range(10): case('clean',0,4095,2**32-150)
print('Shadow verdicts, watchdog input integrity, wrap and ring reuse passed')
