from pathlib import Path
import sys,struct,hashlib,runpy
here=Path(__file__).resolve().parent
from module_reader import Module
if not __debug__:
    raise RuntimeError("Enable Python assertion checks")
sites=[
('V','wlc_ampdu_watchdog',2492,0x560,None,'r4','#0','r1'),
('B','wlc_ampdu_recv_addba_resp',944,0x194,None,'r8','#0','#0'),
('E','ampdu_cleanup_tid_ini',1624,0x64,None,'r4','#0','#0'),
('W','wlc_ampdu_watchdog',2492,0x24c,None,'r4','#0','r9'),
('F','wlc_ampdu_ini_adjust',272,0x104,None,'r3','r1','#0'),
('R','wlc_ampdu_release_pkts_loop',956,0x154,None,'r5','r4','#0'),
('C','wlc_ampdu_dotxstatus',11444,0x20a8,None,'r7','#0','#0')]
extra=[
('Q','wlc_apps_psq',172,0x58,None,'r2'),
('M','wlc_apps_psq_ageing',628,0x160,None,'r3'),
('X','wlc_apps_psq_ageing',628,0x220,None,'r3'),
('D','wlc_apps_ps_send',560,0x3c,None,'r4'),
('J','wlc_apps_ps_send',560,0x140,None,'r4'),
('A','wlc_ampdu_dotxstatus',11444,0xad0,None,'r8'),
('K','wlc_ampdu_dotxstatus',11444,0x13d0,None,'r8'),
('Z','osl_pktfree',524,0x140,None,'r4')]
def branch(a,b):
    d=b-a-8
    assert d%4==0 and -(1<<25)<=d<1<<25
    return struct.pack('<I',0xea000000|((d//4)&0xffffff))
def build(link):
    raw=(here/'base.ko').read_bytes()
    assert hashlib.sha256(raw).hexdigest()=='472f4c7a70759d5ca4504207ff4c519ce28a7aeb1a5309c14a42abbb8a40f9e6'
    original=Module(here/'base.ko')
    m=Module(here/('linked.ko' if link else 'base.ko'))
    out=bytearray(m.raw)
    asm='.syntax unified\n.arm\n'
    for op,name,size,off,word,ini,pkt,sta in sites+[( *x,'#0','#0') for x in extra]:
        wake=op in 'DJ'
        arg='mov r2, '+pkt
        if wake:
            arg=f'''ldr r2, [r11, #100]
adr r3, ba_back_{op}
sub r2, r2, r3
ldr r3, [r3, #4]
cmp r2, r3
moveq r2, #1
movne r2, #0'''
        s=m.find(name,size)
        sec=m.section(s)
        a=s['st_value']+off
        word=original.code(original.find(name,size))[off:off+4].hex()
        assert m.code(s)[off:off+4]==bytes.fromhex(word)
        assert not any(x[0]==off for x in m.func_relocs(s))
        if not link:
            asm+=f"""
.section {sec.name},"ax",%progbits
.balign 4
.global ba_enter_{op}
ba_enter_{op}:
.inst 0x{int.from_bytes(bytes.fromhex(word),'little'):08x}
push {{r0-r12,lr}}
mrs r12, apsr
mov r11, sp
bic r10, r11, #7
mov sp, r10
push {{r11,r12}}
{arg}
{'ldr r0, [r11, #8]' if op=='Q' else 'mov r0, '+ini}
{'ldr r3, [r11, #108]' if op=='W' else 'mov r3, '+sta}
mov r1, #{ord(op)}
bl {"lab_ps_event" if op in 'QMXDJAKZ' else "lab_ba_event"}
pop {{r11,r12}}
mov sp, r11
msr APSR_nzcvqg, r12
pop {{r0-r12,lr}}
.global ba_back_{op}
ba_back_{op}:
.inst 0xe7f000f0
{'.word 0' if wake else ''}
"""
        else:
            enter,=m.named('ba_enter_'+op)
            back,=m.named('ba_back_'+op)
            assert enter['st_shndx']==back['st_shndx']==s['st_shndx']
            b,c=enter['st_value'],back['st_value']
            pos=sec['sh_offset']
            assert out[pos+b:pos+b+4]==bytes.fromhex(word)
            assert out[pos+c:pos+c+4]==bytes.fromhex('f000f0e7')
            if wake:
                caller=m.find('wlc_apps_scb_ps_off',476)
                assert caller['st_shndx']==s['st_shndx']
                ret=caller['st_value']+0x168
                assert m.code(caller)[0x164:0x168]==branch(ret-4,s['st_value'])[:3]+bytes([0xeb])
                out[pos+c+4:pos+c+8]=struct.pack('<i',ret-c)
            out[pos+a:pos+a+4]=branch(a,b)
            out[pos+c:pos+c+4]=branch(c,a+4)
    if link:
        ref=Module(here/'base.ko')
        assert {s.name for s in m.syms if s['st_shndx']=='SHN_UNDEF'} <= {s.name for s in ref.syms if s['st_shndx']=='SHN_UNDEF'}
        assert m.elf.get_section_by_name('.modinfo').data()==ref.elf.get_section_by_name('.modinfo').data()+b''.join(b'parmtype='+x+b':uint\0' for x in [b'ps4_epoch',b'ps3_interrupted',b'ps3_expired',b'ps3_cleared',b'ps3_deferred',b'lab_ba_enable'])
        for n in ['.gnu.linkonce.this_module']:
            assert m.elf.get_section_by_name(n).data()==ref.elf.get_section_by_name(n).data()
        ref.close()
        (here/'wl.ko').write_bytes(out)
        print(hashlib.sha256(out).hexdigest())
    else:
        (here/'entry.S').write_bytes((asm+'.section .note.GNU-stack,"",%progbits\n').encode())
    original.close()
    m.close()
if __name__=='__main__':
    build('link' in sys.argv)
