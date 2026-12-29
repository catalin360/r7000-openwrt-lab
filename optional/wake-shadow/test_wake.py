from test_sizes import *
from watchdog_emu import Watchdog, MODULES, recovered,CODE,UC_HOOK_CODE
MODULES['wake']=here/'base.ko'
for verbose in [0,1]:
 for ps in [0,1]:
    w=Watchdog('wake',verbose=verbose)
    w.station(ps=ps)
    w.set(0,0,pending=1,count=1+ps)
    called=[]
    def inspect(uc,a,z,x):
        assert uc.reg_read(UC_ARM_REG_R4)==w.get(w.slot(0,0))
        assert uc.reg_read(UC_ARM_REG_R1)==w.stations[0]
        assert uc.reg_read(UC_ARM_REG_R12)==39
        called.append(a)
    w.uc.hook_add(UC_HOOK_CODE,inspect,begin=CODE+0x560,end=CODE+0x560)
    assert recovered(w.tick())==[(0,0)] and len(called)==1

def counters():
    return [val('wake_'+x) for x in ('checks','matches','delba','linked','late_ack')]
def trial_wake(mode,now=166937):
    select(0)
    run('B')
    start=counters()
    put(D+sym('ps4_epoch'),22)
    put(D+sym('enabled'),0)
    put(ini+238,0)
    put(ini+90,1937)
    put(sta+211,1)
    clock(now-163)
    release(1936)
    ps4('Q')
    clock(now-104)
    ps4('M')
    check(0,1)
    clock(now-(6 if mode=='old' else 1))
    ps4('D',mode!='ordinary')
    if mode=='double': ps4('D',True)
    if mode=='early': ps4('K',True)
    if mode=='free': ps4('Z')
    if mode=='epoch': put(D+sym('ps4_epoch'),23)
    if mode=='reuse': run('E');run('B')
    if mode=='bar': put(ini+240,50)
    if mode=='progress': put(ini+238,1)
    put(sta+211,0)
    clock(now)
    check(1,1)
    if mode=='late':
        clock(now+2)
        ps4('K',True)
    clock(now+5)
    put(ini+243,2)
    snap=bytes(u.mem_read(ini,256))
    run('V')
    assert bytes(u.mem_read(ini,256))==snap
    delta=[a-b for a,b in zip(counters(),start)]
    yes=mode in ('field','late')
    assert delta==[mode not in ('reuse','epoch'),yes,1,yes,mode=='late'],(mode,delta)
    run('E')
for t in (166937,0,2**32-1,2**32-2):
    for mode in ('field','late','ordinary','old','double','early','free','epoch','reuse','bar','progress'):
        trial_wake(mode,t)
print('PASS: 4 DELBA call-site checks, 44 Wake cases including wrap and no writes to the session')
