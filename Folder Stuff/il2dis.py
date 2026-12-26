"""Disassemble an il2cpp method range; names BL targets from script.json.
usage: python re/dis.py <va_hex> <end_va_hex>"""
import sys, json, capstone
so = open('build/decoded/lib/arm64-v8a/libil2cpp.so', 'rb').read()
sj = json.load(open('re/il2cpp_dump/script.json', encoding='utf-8'))
names = {m['Address']: m['Name'] for m in sj['ScriptMethod']}
meta = {m['Address']: m.get('Name') or m.get('Value') for m in sj.get('ScriptMetadata', [])}
mm = {m['Address']: m.get('Name') for m in sj.get('ScriptMetadataMethod', [])}
start, end = int(sys.argv[1], 16), int(sys.argv[2], 16)
off = start - 0x1000  # VA -> file offset (dump: VA 0x205EAAC = Offset 0x205DAAC)
md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
adrp = {}
for ins in md.disasm(so[off:off + (end - start)], start):
    extra = ''
    if ins.mnemonic in ('bl', 'b') and ins.op_str.startswith('#'):
        t = int(ins.op_str[1:], 16); extra = names.get(t, '')
    if ins.mnemonic == 'adrp':
        r, v = ins.op_str.split(', #'); adrp[r] = int(v, 16)
    if ins.mnemonic == 'ldr' and '[x' in ins.op_str:
        try:
            dst, rest = ins.op_str.split(', [', 1); base, imm = rest.rstrip(']!').split(', #')
            if base in adrp:
                a = adrp[base] + int(imm, 16); extra = meta.get(a) or mm.get(a) or ''
        except ValueError:
            pass
    print('%x: %-7s %-40s %s' % (ins.address, ins.mnemonic, ins.op_str, extra))
