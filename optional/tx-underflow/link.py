"""Retarget one call in the linked module and check that nothing else changed."""
import sys, struct, hashlib
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'wake-shadow'))
from module_reader import Module
if not __debug__:
    raise SystemExit('Python assertions must be enabled')

base, linked = Module('base.ko'), Module('linked.ko')
assert hashlib.sha256(base.raw).hexdigest() == '73089d7877f1e01407435d44a8c808122494708ec6c4ee69684cad2ee544b1e1', 'Unexpected BA2048 module'
SITE = 0x3bc
f, = linked.named('wlc_bmac_txstatus')
old, = linked.named('wlc_dotxstatus')
new, = linked.named('lab_dotxstatus')
off = f['st_value'] + SITE
rel = linked.elf.get_section_by_name('.rel' + linked.section(f).name)
out = bytearray(linked.raw)
hits = 0
for i, r in enumerate(rel.iter_relocations()):
    if r['r_offset'] == off:
        assert r['r_info_type'] == 28 and linked.syms[r['r_info_sym']].name == 'wlc_dotxstatus'
        idx = [n for n, s in enumerate(linked.syms) if s.name == 'lab_dotxstatus']
        assert len(idx) == 1
        struct.pack_into('<I', out, rel['sh_offset'] + 8 * i + 4, idx[0] << 8 | 28)
        hits += 1
assert hits == 1
target = Path('wl.ko')
if target.exists():
    raise SystemExit('Refusing to overwrite wl.ko')
with open('rc1.pending.ko', 'xb') as tmp:
    tmp.write(out)
m = Module('rc1.pending.ko')

und = lambda x: {s.name for s in x.syms if s['st_shndx'] == 'SHN_UNDEF'}
print('new undefined symbols:', und(m) - und(base))
assert und(m) <= und(base)
n = '.gnu.linkonce.this_module'
assert m.elf.get_section_by_name(n).data() == base.elf.get_section_by_name(n).data()
a, b = (x.elf.get_section_by_name('.modinfo').data() for x in (base, m))
assert b.startswith(a)
print('added modinfo:', b[len(a):])


def key(mod, s):
    return s.name or mod.name_of(s)


# Every code section of the base must be an unchanged prefix, with the same relocations.
changes = []
for s in base.elf.iter_sections():
    if s['sh_type'] != 'SHT_PROGBITS' or not s['sh_flags'] & 4:
        continue
    t = m.elf.get_section_by_name(s.name)
    assert t.data()[:s['sh_size']] == s.data(), s.name
    x = [(o, k, key(base, y), y['st_value']) for o, k, y in base.relocs(s.name)]
    y = [(o, k, key(m, z), z['st_value']) for o, k, z in m.relocs(s.name) if o < s['sh_size']]
    diff = [(p, q) for p, q in zip(x, y) if p[:3] != q[:3]]
    assert len(x) == len(y), s.name
    changes.extend((s.name, p[:3], q[:3]) for p, q in diff)
    print(s.name, len(s.data()), len(t.data()), 'relocs', len(x), 'changed', diff)
assert changes == [(linked.section(f).name, (off, 28, 'wlc_dotxstatus'), (off, 28, 'lab_dotxstatus'))]
m.close()
Path('rc1.pending.ko').rename(target)
print(hashlib.sha256(out).hexdigest(), len(out))
