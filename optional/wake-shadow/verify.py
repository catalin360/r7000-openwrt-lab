from hooks import *
from watchdog_emu import Uc,UC_ARCH_ARM,UC_MODE_ARM
from unicorn.arm_const import *
m=Module('wl.ko')
u=Uc(UC_ARCH_ARM,UC_MODE_ARM)
u.mem_map(0x10000,0x800000)
RO=0x810000
ro=m.elf.get_section_by_name('.rodata').data()
u.mem_map(RO,(len(ro)+4095)&~4095)
u.mem_write(RO,ro)
T=0x10000
F=0x300000
D=0x400000
STUB=0x500000
u.mem_write(STUB,bytes.fromhex('1eff2fe1'))
def put(a,v): u.mem_write(a,struct.pack('<I',v))
def get(a): return int.from_bytes(u.mem_read(a,4),'little')
def sym(name): return m.named(name)[0]['st_value']
event=T+sym('lab_ba_event')
ranges=[(T+sym(n),T+sym(n)+m.named(n)[0]['st_size']) for n in ('lab_ba_event','lab_ps_event')]
for sec,b in [('.text',T),('.text.fastpath',F)]:
    u.mem_write(b,m.elf.get_section_by_name(sec).data())
    for o,t,k in m.relocs(sec):
        a=b+o
        if k.name in ('lab_ba_event','lab_ps_event'):
            u.mem_write(a,branch(a,T+sym(k.name))[:3]+b'\xeb')
        elif any(lo<=a<hi for lo,hi in ranges):
            if t in (28,29):
                assert 'spin_' in k.name
                u.mem_write(a,branch(a,STUB)[:3]+bytes([0xeb if t==28 else 0xea]))
            elif t==2:
                assert m.section(k).name in ('.bss','.rodata')
                put(a,(RO if m.section(k).name=='.rodata' else D)+get(a)+k['st_value'])
            else:
                assert t in (43,44)
                v=(D+k['st_value']) if k.name!='jiffies' else STUB+16
                v=(v if t==43 else v>>16)&65535
                put(a,(get(a)&0xfff0f000)|((v&0xf000)<<4)|(v&4095))
ini=0x600000
pkt=ini+4096
sta=pkt+4096
sp=0x700000
put(sta+211,1)
put(pkt+44,4095)
put(ini+84,1)
put(ini+243,2)
put(sp+52,sta)
regs=[UC_ARM_REG_R0+i for i in range(13)]+[UC_ARM_REG_SP,UC_ARM_REG_LR,UC_ARM_REG_CPSR]
def run(op,seq=4095,residual=0):
    _,name,size,off,word,ir,pr,_=next(x for x in sites if x[0]==op)
    s=m.find(name,size)
    a=(T if m.section(s).name=='.text' else F)+s['st_value']+off
    for i,r in enumerate(regs[:-1]): u.reg_write(r,0x1100+i)
    u.reg_write(UC_ARM_REG_SP,sp)
    u.reg_write(UC_ARM_REG_CPSR,0xa80f0013)
    u.reg_write(UC_ARM_REG_R0+int(ir[1:]),ini)
    if pr!='#0': u.reg_write(UC_ARM_REG_R0+int(pr[1:]),pkt)
    if op=='V':
        u.reg_write(UC_ARM_REG_R1,sta)
        u.reg_write(UC_ARM_REG_R12,39)
        put(sp,0)
    if op=='F': u.reg_write(UC_ARM_REG_R2,residual)
    if op=='R': u.reg_write(UC_ARM_REG_R3,seq)
    before=[u.reg_read(r) for r in regs]
    u.emu_start(a,a+4,count=5000)
    assert u.reg_read(UC_ARM_REG_PC)==a+4
    if op=='W': before[2]=get(ini+240)&255
    if op=='V': assert get(sp)==39
    if op=='E': before[6]=0
    assert before==[u.reg_read(r) for r in regs],op
run('B')
assert get(D+sym('serial'))==0
put(D+sym('enabled'),1)
for op in 'RWFCWEBW': run(op)
assert get(D+sym('serial'))==8
for i in range(8):
    r=struct.unpack('<IIIHHHHBBBBB',u.mem_read(D+sym('ring')+36*i,25))
    print(chr(r[-1]),r[1],r[3:7],r[8:11])
    assert chr(r[-1])=='RWFCWEBW'[i] and r[1]==1+(i>=6)
    if i in (0,2): assert r[3]==4095
    if i in (1,4,7): assert r[8]==1 and r[10]==2
    if i==2: assert r[4]==0
print('PASS')
for i in range(50): run('W')
assert get(D+sym('serial'))==58
assert sorted(get(D+sym('ring')+36*i+8) for i in range(40))==list(range(19,59))
put(D+sym('enabled'),0)
run('W')
assert get(D+sym('serial'))==58
print('Ring and disable PASS')
