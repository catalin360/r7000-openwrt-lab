"""Read a local ARM ELF object for the lab hook tests."""
from pathlib import Path
from elftools.elf.elffile import ELFFile

class Module:
    def __init__(self, path):
        self.path = Path(path)
        self.raw = self.path.read_bytes()
        self._f = self.path.open('rb')
        self.elf = ELFFile(self._f)
        self.symtab = self.elf.get_section_by_name('.symtab')
        self.syms = list(self.symtab.iter_symbols())
        self._rel = {}

    def close(self):
        self._f.close()

    def named(self, name):
        return [s for s in self.syms if s.name == name]

    def find(self, name, size):
        x, = [s for s in self.named(name) if s['st_size'] == size]
        return x

    def section(self, sym):
        return self.elf.get_section(sym['st_shndx'])

    def relocs(self, secname):
        if secname not in self._rel:
            rs = self.elf.get_section_by_name('.rel' + secname)
            self._rel[secname] = sorted(
                ((r['r_offset'], r['r_info_type'], self.syms[r['r_info_sym']])
                 for r in rs.iter_relocations()), key=lambda t: t[0]) if rs else []
        return self._rel[secname]

    def name_of(self, sym):
        if sym.name:
            return sym.name
        if sym['st_info']['type'] == 'STT_SECTION':
            return self.elf.get_section(sym['st_shndx']).name
        return '?'

    def code(self, sym):
        sec = self.section(sym)
        a = sec['sh_offset'] + sym['st_value']
        return self.raw[a:a + sym['st_size']]

    def func_relocs(self, sym):
        lo, hi = sym['st_value'], sym['st_value'] + sym['st_size']
        return [(o - lo, t, s) for o, t, s in self.relocs(self.section(sym).name) if lo <= o < hi]
