"""Run lab_dotxstatus from the final wl.ko in an ARM emulator, with the vendor function stubbed."""
import sys, struct
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'wake-shadow'))
from module_reader import Module
if not __debug__:
    raise SystemExit('Python assertions must be enabled')
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import *

m = Module('wl.ko')
fn, = m.named('lab_dotxstatus')
CODE, DATA, STUB, JIF, STACK = 0x10000, 0x100000, 0x200000, 0x210000, 0x300000
MEM = 0x400000
HZ = int(sys.argv[1]) if len(sys.argv) > 1 else 100


class Box:
    def __init__(self):
        u = self.u = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        for a, n in ((CODE, 0x10000), (DATA, 0x10000), (STUB, 0x1000), (JIF, 0x1000), (STACK, 0x10000), (MEM, 0x10000)):
            u.mem_map(a, n)
        sec = m.section(fn).name
        lo, size = fn['st_value'], fn['st_size']
        u.mem_write(CODE, m.code(fn))
        self.where = {}
        for o, t, s in m.relocs(sec):
            if not lo <= o < lo + size:
                continue
            a = CODE + o - lo
            w = struct.unpack('<I', u.mem_read(a, 4))[0]
            if s.name == 'wlc_dotxstatus':
                assert t in (28, 29)
                d = (STUB - a - 8) // 4
                u.mem_write(a, struct.pack('<I', w & 0xff000000 | d & 0xffffff))
                continue
            assert t in (2, 43, 44), (hex(o), t, s.name)
            v = JIF if s.name == 'jiffies' else self.place(s)
            if t == 2:
                u.mem_write(a, struct.pack('<I', w + v & 0xffffffff))
            else:
                add = (w >> 4 & 0xf000) | w & 0xfff
                v = v + add
                v = v & 0xffff if t == 43 else v >> 16
                u.mem_write(a, struct.pack('<I', w & 0xfff0f000 | (v & 0xf000) << 4 | v & 0xfff))
        self.calls = 0
        self.ret = 0
        u.mem_write(STUB, bytes.fromhex('1eff2fe1'))
        u.hook_add(UC_HOOK_CODE, self.vendor, begin=STUB, end=STUB + 3)
        self.jiffies(1000)

    secs = {}

    def place(self, s):
        """Give each data section used by the function its own window, offset to the new objects."""
        names = [x for x in ('uf_guard', 'uf_ignored', 'uf_resumed', 'uf_moved', 'uf_forced', 'radio')]
        sec = m.section(s)
        base = self.secs.setdefault(sec.name, min(x['st_value'] for n in names for x in m.named(n)
                                                  if x['st_shndx'] == s['st_shndx'] and x['st_value'] >= 0x10) & ~7)
        slot = DATA + 0x4000 * list(self.secs).index(sec.name)
        self.where[sec.name] = slot - base
        return slot - base + s['st_value']

    def addr(self, name):
        # The base module may have another symbol called radio, so take the last one (from uf.o).
        s = m.named(name)[-1]
        return self.where[m.section(s).name] + s['st_value']

    def vendor(self, u, *_):
        self.calls += 1
        u.reg_write(UC_ARM_REG_R0, self.ret)

    def put(self, a, v, n=4):
        self.u.mem_write(a, v.to_bytes(n, 'little'))

    def get(self, name):
        return int.from_bytes(self.u.mem_read(self.addr(name), 4), 'little')

    def jiffies(self, v):
        self.now = v & 0xffffffff
        self.put(JIF, self.now)

    def radio(self, n):
        w = MEM + 0x4000 * n
        pub, tab = w + 0x1000, w + 0x1100
        self.put(w, pub)
        self.put(w + 0x14, tab)
        for q in range(6):
            self.put(tab + 4 * q, w + 0x1200 + 0x100 * q)
            self.ring(n, q, 10, 20)

    def ring(self, n, q, txin, txout):
        di = MEM + 0x4000 * n + 0x1200 + 0x100 * q
        self.put(di + 0x48, txin, 2)
        self.put(di + 0x4a, txout, 2)

    def status(self, n, fid, raw, vendor_ret=0):
        w = MEM + 0x4000 * n
        txs = w + 0x3000
        self.u.mem_write(txs, bytes(60))
        self.put(txs + 2, fid, 2)
        self.put(txs + 0x10, raw, 2)
        mem = bytes(self.u.mem_read(w, 0x3000))
        self.ret, c = vendor_ret, self.calls
        self.u.reg_write(UC_ARM_REG_R0, w)
        self.u.reg_write(UC_ARM_REG_R1, txs)
        self.u.reg_write(UC_ARM_REG_R2, 0)
        self.u.reg_write(UC_ARM_REG_R3, 0)
        self.u.reg_write(UC_ARM_REG_SP, STACK + 0xff00)
        keep = [UC_ARM_REG_R4 + i for i in range(8)]
        for i, r in enumerate(keep):
            self.u.reg_write(r, 0x5500 + i)
        self.u.reg_write(UC_ARM_REG_LR, CODE + 0xfff0)
        self.u.emu_start(CODE, CODE + 0xfff0, count=3000)
        assert self.u.reg_read(UC_ARM_REG_PC) == CODE + 0xfff0
        assert self.u.reg_read(UC_ARM_REG_SP) == STACK + 0xff00
        assert [self.u.reg_read(r) for r in keep] == [0x5500 + i for i in range(8)]
        assert bytes(self.u.mem_read(w, 0x3000)) == mem, 'driver memory changed'
        return self.u.reg_read(UC_ARM_REG_R0), self.calls - c

    def counts(self):
        return tuple(self.get('uf_' + x) for x in ('ignored', 'resumed', 'moved', 'forced'))


def box(guard=1):
    b = Box()
    b.radio(0)
    b.radio(1)
    b.put(b.addr('uf_guard'), guard)
    return b


UF, OK = 0x0063, 0x0103
b = box(0)
for raw in (UF, OK, 0x0163):
    for ret in (0, 1):
        assert b.status(1, 0x7209, raw, ret) == (ret, 1)
assert b.counts() == (0, 0, 0, 0)
print('PASS guard off is the vendor path')

b = box()
assert b.status(1, 0x7209, UF, 1) == (0, 0)
assert b.counts() == (1, 0, 0, 0)
assert b.status(1, 0x7209, OK) == (0, 1)
assert b.counts() == (1, 1, 0, 0)
print('PASS skip, then the same frame completes')

b = box()
b.status(1, 0x7209, UF)
assert b.status(1, 0x7211, OK, 1) == (1, 1)
assert b.counts() == (1, 0, 1, 0)
b.status(1, 0x7209, UF)
assert b.status(1, 0x7219, UF, 1) == (1, 1)
assert b.counts() == (2, 0, 1, 1)
print('PASS another frame id goes to the vendor reset')

b = box()
for i in range(8):
    assert b.status(1, 0x7209, UF, 1) == (0, 0)
assert b.status(1, 0x7209, UF, 1) == (1, 1)
assert b.counts() == (8, 0, 0, 1)
print('PASS ninth repeat gives up')

b = box()
b.status(1, 0x7209, UF)
b.jiffies(b.now + HZ // 2 - 1)
assert b.status(1, 0x0008, OK) == (0, 1)
b.jiffies(b.now + 1)
assert b.status(1, 0x0008, OK) == (1, 0)
assert b.counts() == (1, 0, 0, 1)
assert b.status(1, 0x0008, OK) == (0, 1)
print('PASS 0.5 s without progress forces the reset once')

b = box()
b.status(1, 0x7209, UF)
b.ring(1, 1, 0, 3)
b.jiffies(b.now + HZ)
assert b.status(1, 0x0008, OK) == (0, 1)
assert b.counts() == (1, 0, 0, 0)
print('PASS a rebuilt ring clears the stale state')

b = box()
b.status(0, 0x3409, UF)
b.status(1, 0x7209, UF)
b.status(1, 0x7208, UF)
assert b.status(0, 0x3409, OK) == (0, 1) and b.status(1, 0x7209, OK) == (0, 1) and b.status(1, 0x7208, OK) == (0, 1)
assert b.counts() == (3, 3, 0, 0)
print('PASS radios and queues are separate')

b = box()
for fid, raw in ((0x7209, 0x0053), (0x7209, 0x0163), (0x7209, 0x8063), (0x720e, UF)):
    want = (0, 0) if raw == 0x8063 else (1, 1)
    assert b.status(1, fid, raw, 1) == want, hex(raw)
b = box()
b.ring(1, 1, 5, 5)
assert b.status(1, 0x7209, UF, 1) == (1, 1)
b = box()
b.put(MEM + 0x4000 + 0x1000 + 0x2d, 1, 1)
assert b.status(1, 0x7209, UF, 1) == (1, 1)
print('PASS other codes, bad queue, empty ring and the other DMA mode stay with the vendor')

b = box()
b.jiffies(0xffffffff - HZ // 4)
b.status(1, 0x7209, UF)
b.jiffies(b.now + HZ // 2 - 1)
assert b.status(1, 0x0008, OK) == (0, 1)
b.jiffies(b.now + 1)
assert b.status(1, 0x0008, OK) == (1, 0)
print('PASS jiffies wrap')
