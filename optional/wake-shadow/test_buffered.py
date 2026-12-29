from test_sizes import *
def data(name): return D+sym(name)
def seq(name,index,width,offset=0):
    return get(data(name)+width*index+offset)
select(0)
put(D+sym('ps4_epoch'),27)
put(D+sym('enabled'),0)
put(ini+2,0)
run('B')
first=val('priority_count')
before=val('total4')
x=val('expiry_count')
release(55)
ps4('Q')
ps4('X')
run('F')
for j in range(196):
    release((56+j)&4095)
    ps4('Q')
assert val('total4')==before+198
assert all(seq('ps_bulk',i%256,32)==i+1 for i in range(before,before+198))
assert val('expiry_count')==x+1
assert seq('ps_expiry',x%64,32)==before+2
for i in range(300): ps4('Q')
assert seq('ps_expiry',x%64,32)==before+2
assert seq('ps_bulk',(before+1)%256,32)!=before+2
clock(301)
put(ini+243,0)
run('W')
n=val('omitted_r')
for i in range(2000): release(i)
run('E')
assert val('omitted_r')==n+2000
end=val('priority_count')
ops=''.join(chr(u.mem_read(data('priority_ba')+(i%128)*36+24,1)[0]) for i in range(first,end))
assert ops=='FRRRWE',ops
assert all(seq('priority_ba',i%128,36,8)==i+1 for i in range(first,end))
print('PASS: 196 PS burst, isolated expiry, three linked releases, 2000 R and priority W/E')
put(D+sym('total4'),0xfffffffe)
for i in range(4): ps4('Q')
assert [seq('ps_bulk',i,32) for i in (254,255,0,1)]==[0xffffffff,0,1,2]
print('PASS: ARM serial rollover')
# Execute the actual ARM bank getters. Emulate only the two spin primitives
# and memcpy. Check the positions and payload, including serial wrap.
from unicorn import UC_HOOK_CODE
COPY=STUB+0x100
u.mem_write(COPY,bytes.fromhex('1eff2fe1'))
def copy_stub(cpu,address,size,unused):
    dst,src,n=[cpu.reg_read(reg) for reg in (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2)]
    cpu.mem_write(dst,bytes(cpu.mem_read(src,n)))
u.hook_add(UC_HOOK_CODE,copy_stub,begin=COPY,end=COPY)
for letter,table,counter,width,banks in [('p','ps_bulk','total4',32,4),('b','priority_ba','priority_count',36,2),('x','ps_expiry','expiry_count',32,1)]:
    for bank in range(banks):
        target=m.named('get_ps4_'+letter+str(bank))[0]
        lo=target['st_value']
        for off,typ,k in m.relocs('.text'):
            if not lo<=off<lo+target['st_size']: continue
            a=T+off
            if typ==28:
                assert 'spin_' in k.name or k.name=='memcpy'
                u.mem_write(a,branch(a,COPY if k.name=='memcpy' else STUB)[:3]+bytes([0xeb]))
            elif typ==2:
                assert m.section(k).name=='.bss'
                put(a,D+get(a)+k['st_value'])
            else:
                assert typ in (43,44)
                addr=D+k['st_value']
                imm=(addr if typ==43 else addr>>16)&65535
                put(a,(get(a)&0xfff0f000)|((imm&0xf000)<<4)|(imm&4095))
        out=0x740000
        u.mem_write(out,b'!'*4096)
        u.reg_write(UC_ARM_REG_SP,sp)
        u.reg_write(UC_ARM_REG_R0,out)
        u.reg_write(UC_ARM_REG_LR,STUB+64)
        u.emu_start(T+lo,STUB+64,count=1000)
        size=64*width
        assert u.reg_read(UC_ARM_REG_R0)==size+5
        assert get(out)==val(counter)
        assert u.mem_read(out+4,size)==u.mem_read(data(table)+bank*size,size)
        assert bytes(u.mem_read(out+4+size,2))==b'\n!'
print('PASS: all seven binary ARM getters, counters, lengths, payloads and sentinels')
