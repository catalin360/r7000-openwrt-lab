from verify import *
def sample(t,dead,ps=1,tid=0,pending=1,progress=0):
    put(STUB+16,t%2**32)
    put(ini+243,dead)
    put(ini+84,pending)
    put(ini+238,progress)
    put(sta+211,ps)
    put(ini+2,tid)
    run('W')
    return get(ini+243)&255
def counter(k): return get(D+sym(k))
from itertools import product
put(ini+90,9)
n=0
for start,elapsed,tid,ps,pend,progress in product([123,2**32-150],[208,299,300,301,410],[0,6],[0,1],[0,1,2,3,4,65535],[0,1]):
    run('B')
    assert sample(start,0,ps,tid,pend)==0
    assert sample(start+104,1,ps,tid,pend)==1
    expect=elapsed<300 and not tid and ps and pend in (1,2) and not progress
    assert sample(start+elapsed,2,ps,tid,pend,progress)==(1 if expect else 2)
    assert sample(start+elapsed+1,2,ps,tid,pend)==2
    run('E')
    n+=1
print(n,'boundary cases passed')
for how in ['cleared','expired','interrupted']:
    run('B')
    v=counter(how)
    assert [sample(104*i,i) for i in range(3)]==[0,1,1]
    if how=='interrupted': run('E')
    else: assert sample(312,2,progress=int(how=='cleared'))==2
    assert counter(how)==v+1
print('accounting passed')
from watchdog_emu import Watchdog, MODULES, recovered
MODULES['ps2']=here/'base.ko'
for ps,tid,interval,ack,expected in [(1,0,104,False,4),(1,0,104,True,None),(0,0,104,False,2),(1,6,104,False,3),(1,0,155,False,3)]:
    w=Watchdog('ps2',verbose=0)
    w.station(tids=(tid,),ps=ps)
    run('B')
    result=None
    for i in range(4):
        progress=int(ack and i==3)
        count=sample(i*interval,w.count(0,tid),ps,tid,1,progress)
        w.set(0,tid,pending=1,count=count,progress=progress)
        if recovered(w.tick()):
            result=i+1
            break
    assert result==expected,(ps,tid,result)
print('PS3 hook + PS2 watchdog checks passed')
for values in product([1,2,3],repeat=3):
    for heads in [(9,9,9),(9,10,10),(4095,0,0),(9,10,9)]:
        run('B')
        for idx,(v,h) in enumerate(zip(values,heads)):
            put(ini+90,h)
            got=sample(104*idx,idx,pending=v)
        expect=max(values)==1 or (max(values)==2 and len(set(heads))==1)
        assert got==(1 if expect else 2),(values,heads,got)
        assert sample(312,2,pending=2)==2
        run('E')
print('108 queue and window paths passed')
