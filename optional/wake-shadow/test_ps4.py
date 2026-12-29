from verify import *
def ps4(op,wake=False):
    _,name,size,off,word,pr=next(x for x in extra if x[0]==op)
    s=m.find(name,size)
    a=(T if m.section(s).name=='.text' else F)+s['st_value']+off
    for i,r in enumerate(regs[:-1]): u.reg_write(r,0x1100+i)
    u.reg_write(UC_ARM_REG_SP,sp)
    u.reg_write(UC_ARM_REG_CPSR,0xa80f0013)
    put(sp+44,T+sym('wlc_apps_scb_ps_off')+0x168 if wake else 0)
    if op=='Q': u.reg_write(UC_ARM_REG_R12,pkt)
    elif op=='J': u.reg_write(UC_ARM_REG_R0,pkt)
    elif op=='Z': u.reg_write(UC_ARM_REG_R8,pkt)
    else: u.reg_write(UC_ARM_REG_R0+int(pr[1:]),pkt)
    if op=='M': u.reg_write(UC_ARM_REG_R12,1025)
    if op=='K': u.reg_write(UC_ARM_REG_R6,pkt+40)
    expected=[u.reg_read(r) for r in regs]
    if op=='Q': expected[2]=pkt
    if op=='D': expected[3]=get(pkt+40)
    if op=='X': expected[1]=expected[6]+20
    if op in 'AK': expected[3]=get(pkt+48)&255
    if op in 'JZ': expected[4]=pkt
    u.emu_start(a,a+4,count=5000)
    assert u.reg_read(UC_ARM_REG_PC)==a+4
    assert expected==[u.reg_read(r) for r in regs],op
def rows():
    n=get(D+sym('total4'))
    return [struct.unpack('<IIIIIHBBB',u.mem_read(D+sym('history')+32*(i%36),25)) for i in range(max(n-36,0),n)]
put(pkt+40,1024)
put(pkt+136,0)
ps4('Q')
assert not rows()
put(D+sym('ps4_epoch'),1)
for op in 'QMDAZQMXZQJKZQDZ':
    ps4(op,op=='D')
r=rows()
print([(x[3],chr(x[7]),chr(x[8])) for x in r])
assert ''.join(chr(x[7]) for x in r)=='QMDAQMXQJKQDZ'
assert [x[3] for x in r]==[1]*4+[2]*3+[3]*3+[4]*3
assert chr(r[3][-1])=='W' and chr(r[9][-1])=='D'
assert all(x[5]==4095 for x in r[:-1])
ps4('A')
assert r==rows()
ps4('Q')
put(D+sym('ps4_epoch'),2)
ps4('K')
assert len(rows())==len(r)+1
for i in range(50):
    ps4('Q')
    ps4('X')
assert len(rows())==36 and rows()[-1][0]-rows()[0][0]==35
print('PS4 lifetime tests passed')
