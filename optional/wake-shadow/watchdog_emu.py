"""Runs the complete ARM TX watchdog (entry to return) with every external call stubbed.

This is independent of verify-grace.py, which only runs isolated blocks. The
module is read, never written. Cleanup and DELBA are Python models that follow
the disassembly of ampdu_cleanup_tid_ini and wlc_ampdu_tx_send_delba:
  - DELBA first calls cleanup without force.
  - cleanup marks the session PENDING_OFF; it frees the session at once when
    nothing is in transit or when forced; a missing session is ignored.
Not modeled: firmware, MMIO values, locking, power-save queues, RF.
"""
import struct
import sys
from functools import lru_cache
sys.dont_write_bytecode = True
from module_reader import Module
from unicorn import Uc, UcError, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import *

CODE, STUB, DATA, HEAP, STACK, REGS = 0x10000, 0x40000, 0x50000, 0x100000, 0x300000, 0x400000
END = STUB + 0xff00
SAVED = [UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8,
         UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11]
CUBBY, INFO = 0x480, 0x800   # pointer slot and per-station AMPDU info inside each synthetic station
MODULES = {}
OFF, ON = 3, 1


@lru_cache(maxsize=None)
def load(build):
    """Watchdog bytes, start address and relocations, parsed once per build."""
    m = Module(MODULES[build])
    s = m.find('wlc_ampdu_watchdog', 2492)
    out = m.code(s), s['st_value'], [(o, t, m.name_of(x)) for o, t, x in m.func_relocs(s)]
    m.close()
    return out


class Watchdog:
    def __init__(self, build, corerev=42, verbose=1):
        raw, start, relocs = load(build)
        code = bytearray(raw)
        self.uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        for base, size in ((CODE, 0x4000), (STUB, 0x10000), (DATA, 0x10000), (HEAP, 0x100000), (STACK, 0x10000), (REGS, 0x4000)):
            self.uc.mem_map(base, size)
        self.names, slots = {}, {}
        for off, typ, name in relocs:
            w, = struct.unpack_from('<I', code, off)
            if typ in (28, 29):
                a = STUB + 0x10 * slots.setdefault(name, len(slots) + 1)
                self.names[a] = name
                w = w & 0xff000000 | ((a - (CODE + off) - 8) >> 2) & 0xffffff
            elif typ == 2:
                w = CODE + w - start if name == '.text' else DATA + 0x8000
            else:                                   # MOVW/MOVT of a data symbol
                a = DATA + (0x10 if name == 'wl_msg_level' else 0x1000)
                v = a & 0xffff if typ == 43 else a >> 16
                w = w & 0xfff0f000 | (v & 0xf000) << 4 | v & 0xfff
            struct.pack_into('<I', code, off, w)
        self.uc.mem_write(CODE, bytes(code))
        self.uc.mem_write(STUB, struct.pack('<I', 0xe12fff1e) * 0x4000)   # bx lr
        self.uc.mem_write(DATA + 0x10, struct.pack('<I', verbose))
        # a = ampdu info, w = wlc, pub, counters, scb iterator owner, cubby handle, band info
        self.a, self.w = HEAP, HEAP + 0x1000
        pub, cnt, handle, band = HEAP + 0x3000, HEAP + 0x4000, HEAP + 0x5000, HEAP + 0x5800
        self.cfg = HEAP + 0x6000
        self.put(self.a, self.w); self.put(self.a + 4, CUBBY); self.put(self.a + 0x270, cnt)
        self.put(self.w, pub); self.put(self.w + 0xc, REGS); self.put(self.w + 0x1c, band)
        self.put(self.w + 0x144, handle); self.put(handle + 4, CUBBY)
        self.put(pub + 0x10, corerev)
        self.cnt = cnt
        self.stations = []
        self.next_free = HEAP + 0x10000
        self.events, self.trace = [], None
        self.uc.hook_add(UC_HOOK_CODE, self._stub, begin=STUB, end=STUB + 0xffff)

    def put(self, a, v): self.uc.mem_write(a, struct.pack('<I', v))
    def get(self, a): return struct.unpack('<I', self.uc.mem_read(a, 4))[0]
    def byte(self, a): return self.uc.mem_read(a, 1)[0]

    def station(self, tids=(0,), ps=0):
        scb = self.next_free
        self.next_free += 0x1000
        self.uc.mem_write(scb, bytes(0x1000))
        self.put(scb + 4, 0x40000)                  # AMPDU capable
        self.put(scb + 0x10, self.cfg)
        self.put(scb + CUBBY, scb + INFO)
        self.stations.append(scb)
        i = len(self.stations) - 1
        for t in tids:
            self.session(i, t)
        self.set_ps(i, ps)
        return i

    def session(self, st, tid):
        ini = self.next_free
        self.next_free += 0x200
        self.uc.mem_write(ini, bytes(0x200))
        self.uc.mem_write(ini, bytes([ON, 64, tid]))
        self.put(self.slot(st, tid), ini)

    def slot(self, st, tid): return self.stations[st] + INFO + 0xdc + 4 * tid
    def set_ps(self, st, ps): self.uc.mem_write(self.stations[st] + 0xd3, bytes([ps]))

    def set(self, st, tid, pending=None, count=None, progress=None):
        ini = self.get(self.slot(st, tid))
        assert ini, 'session no longer exists'
        if pending is not None: self.uc.mem_write(ini + 0x54, struct.pack('<H', pending))
        if count is not None: self.uc.mem_write(ini + 0xf3, bytes([count]))
        if progress is not None: self.uc.mem_write(ini + 0xee, bytes([progress]))

    def count(self, st, tid):
        ini = self.get(self.slot(st, tid))
        return self.byte(ini + 0xf3) if ini else None

    def _cleanup(self, scb, tid, force):
        slot = scb + INFO + 0xdc + 4 * tid
        ini = self.get(slot)
        if not ini: return
        self.uc.mem_write(ini, bytes([OFF]))
        if force or not struct.unpack('<H', self.uc.mem_read(ini + 0x54, 2))[0]:
            self.uc.mem_write(ini, b'\xdd' * 0x200)  # poison to expose use after free
            self.put(slot, 0)

    def _stub(self, uc, addr, size, _):
        if addr == END: return
        name = self.names.get(addr)
        assert name, hex(addr)
        r0, r1, r2, r3 = (uc.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3))
        ret = 0
        if name == 'wlc_scb_iterinit':
            self.it = 0
        elif name == 'wlc_scb_iternext':
            if self.it < len(self.stations):
                ret = self.stations[self.it]
                self.it += 1
        elif name in ('ampdu_cleanup_tid_ini', 'wlc_ampdu_tx_send_delba'):
            st = self.stations.index(r1)
            if name.endswith('delba'):
                reason = self.get(uc.reg_read(UC_ARM_REG_SP))
                self.events.append(('delba', st, r2, reason))
                self._cleanup(r1, r2, 0)
            else:
                self.events.append(('cleanup', st, r2, r3))
                self._cleanup(r1, r2, r3)
        elif name not in ('wlc_ampdu_txeval', 'wlc_read_shm', 'printk'):
            raise AssertionError('unexpected call ' + name)
        for r, v in ((UC_ARM_REG_R0, ret), (UC_ARM_REG_R1, 0xbad1), (UC_ARM_REG_R2, 0xbad2),
                     (UC_ARM_REG_R3, 0xbad3), (UC_ARM_REG_R12, 0xbadc)):
            uc.reg_write(r, v)                       # clobber caller-saved registers

    def tick(self):
        """One watchdog call. Returns the list of cleanup-related calls."""
        self.events = []
        for i, r in enumerate(SAVED): self.uc.reg_write(r, 0x5a000000 + i)
        self.uc.reg_write(UC_ARM_REG_SP, STACK + 0x8000)
        self.uc.reg_write(UC_ARM_REG_LR, END)
        self.uc.reg_write(UC_ARM_REG_R0, self.a)
        self.uc.emu_start(CODE, END, count=2_000_000)
        assert self.uc.reg_read(UC_ARM_REG_PC) == END, 'did not return'
        assert self.uc.reg_read(UC_ARM_REG_SP) == STACK + 0x8000
        assert [self.uc.reg_read(r) for r in SAVED] == [0x5a000000 + i for i in range(8)], 'callee-saved register lost'
        return self.events


def recovered(events):
    """(station, tid) pairs that went through DELBA reason 39 plus forced cleanup."""
    d = [(e[1], e[2]) for e in events if e[0] == 'delba' and e[3] == 39]
    c = [(e[1], e[2]) for e in events if e[0] == 'cleanup' and e[3] == 1]
    assert d == c, events
    return d
