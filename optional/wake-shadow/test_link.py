from test_ps4 import *
import verify as v
import test_ps4 as p

def psrow():
    row=D+sym('history')+32*((get(D+sym('total4'))-1)%36)
    return get(row+8),get(row+12),get(row+28)
def barow():
    row=D+sym('ring')+36*((get(D+sym('serial'))-1)%40)
    return get(row+28),get(row+32),get(row+4)
def release(seq):
    put(v.pkt+44,seq)
    put(v.pkt+40,1024)
    put(v.pkt+136,0)
    run('R',seq)
    return barow()
put(D+sym('ps4_epoch'),7)
put(D+sym('enabled'),1)
put(ini+2,0)
run('B')
a=release(204)
assert a[0]==7 and a[1] and a[2]
for op in 'QMX':
    ps4(op)
    assert psrow()==a,(op,psrow(),a)
run('F')
assert barow()==a
run('F')
assert barow()[1]==0
b=release(205)
assert a[1]!=b[1] and a[2]==b[2]
for op in 'QDK':
    ps4(op,True)
    assert psrow()==b
print('204 expiry and 205 wake success',a,b)
ps4('Q')
assert psrow()[2]==0
ps4('Z')
for action in ['teardown','epoch','seq','tid','duplicate','free','untag','collision']:
    a=release(4095)
    ps4('Q')
    assert psrow()==a
    if action=='teardown': run('E'); run('B')
    if action=='epoch': put(D+sym('ps4_epoch'),get(D+sym('ps4_epoch'))+1)
    if action=='seq': put(pkt+44,0)
    if action=='tid': put(pkt+136,1)
    if action=='duplicate': ps4('Q')
    if action=='free': ps4('Z')
    if action=='untag': put(pkt+40,0)
    if action=='collision':
        v.pkt=pkt+0x10100
        assert ((v.pkt>>5)^(v.pkt>>13))%1024==((pkt>>5)^(pkt>>13))%1024
        release(4095)
        v.pkt=pkt
    ps4('X')
    assert psrow()[2]==0,action
    run('F')
    assert barow()[1]==0,action
print('ambiguous and stale paths passed')
put(D+sym('enabled'),0)
release(0)
ps4('Q')
assert psrow()[2]!=0
ps4('X')
a=psrow()
put(D+sym('enabled'),1)
run('F')
assert barow()==a
print('BA logging off at release passed')

# Identical sequence numbers on separate BA initiators must stay distinct.
def select(n):
    v.ini=ini+0x200*n
    v.pkt=p.pkt=pkt+0x100*n
    put(v.ini+2,0)
refs=[]
for n in (0,1):
    select(n)
    run('B')
    refs.append(release(17))
    ps4('Q')
    assert psrow()==refs[n]
assert refs[0][1]!=refs[1][1] and refs[0][2]!=refs[1][2]
for n in (1,0):
    select(n)
    ps4('X')
    assert psrow()==refs[n]
    run('F')
    assert barow()==refs[n]
select(0)
a=release(18)
ps4('Q')
run('F')
assert barow()[1]==0
a=release(19)
ps4('Q')
ps4('X')
v.ini=ini+0x200
run('F')
assert barow()[1]==0
select(0)
print('Parallel sessions and wrong-generation adjustment passed')
from pathlib import Path
def policy(path):
    t=Path(path).read_text()
    return t[t.index('    /* Watchdog entry'):t.index('static int read_ba')]
assert hashlib.sha256(policy('ba.c').encode()).hexdigest()=='eb6746a83171c49059a9b25634cb2053665478ce4686856a87cc3e53576e522f'
print('PS3b decision source unchanged')
