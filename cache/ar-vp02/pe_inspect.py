"""Minimal read-only PE reader: machine, imports by DLL, exports. Stdlib only."""
import json, struct, sys
from pathlib import Path


def parse(path: Path):
    d = path.read_bytes()
    assert d[:2] == b"MZ"
    pe = struct.unpack_from("<I", d, 0x3C)[0]
    assert d[pe:pe + 4] == b"PE\0\0"
    machine, nsec, _ts, _sym, _nsym, optsz, chars = struct.unpack_from("<HHIIIHH", d, pe + 4)
    opt = pe + 24
    magic = struct.unpack_from("<H", d, opt)[0]
    assert magic == 0x20B, "not PE32+"
    nrva = struct.unpack_from("<I", d, opt + 108)[0]
    dirs = [struct.unpack_from("<II", d, opt + 112 + 8 * i) for i in range(nrva)]
    secs = []
    so = opt + optsz
    for i in range(nsec):
        name, vsize, va, rawsize, rawptr = struct.unpack_from("<8sIIII", d, so + 40 * i)
        secs.append((name.rstrip(b"\0").decode(), va, max(vsize, rawsize), rawptr))

    def off(rva):
        for _n, va, sz, rp in secs:
            if va <= rva < va + sz:
                return rp + (rva - va)
        raise ValueError(hex(rva))

    def cstr(o):
        e = d.index(b"\0", o)
        return d[o:e].decode("ascii")

    imports = {}
    irva, isz = dirs[1]
    if irva:
        o = off(irva)
        while True:
            oft, _t, _f, name, ft = struct.unpack_from("<IIIII", d, o)
            if name == 0:
                break
            dll = cstr(off(name)).lower()
            names = []
            t = off(oft or ft)
            while True:
                v = struct.unpack_from("<Q", d, t)[0]
                if v == 0:
                    break
                names.append(f"#ordinal{v & 0xFFFF}" if v >> 63 else cstr(off(v & 0x7FFFFFFF) + 2))
                t += 8
            imports[dll] = names
            o += 20
    exports = []
    erva, esz = dirs[0]
    if erva:
        o = off(erva)
        _c, _ts, _mj, _mn, namerva, base, nfun, nnames, afun, anames, aord = struct.unpack_from("<IIHHIIIIIII", d, o)
        for i in range(nnames):
            exports.append(cstr(off(struct.unpack_from("<I", d, off(anames) + 4 * i)[0])))
    delay = bool(dirs[13][0]) if len(dirs) > 13 else False
    sig_off, sig_size = dirs[4]
    return {"machine": hex(machine), "characteristics": hex(chars), "imports": imports, "exports": exports,
            "has_delay_imports": delay, "certificate_table_size": sig_size, "timestamp": _ts}


if __name__ == "__main__":
    r = {}
    for p in sys.argv[1:]:
        info = parse(Path(p))
        r[p] = info
    new_dll, old_dll, pyd = (r[a] for a in sys.argv[1:4])
    print("machine", {k: v["machine"] for k, v in r.items()})
    print("cert table size", {k: v["certificate_table_size"] for k, v in r.items()})
    print("exports old/new:", len(old_dll["exports"]), len(new_dll["exports"]))
    print("pyd imports of sqlite3.dll:", len(pyd["imports"].get("sqlite3.dll", [])))
    need = set(pyd["imports"]["sqlite3.dll"])
    print("needed but missing from NEW:", sorted(need - set(new_dll["exports"])))
    print("needed but missing from OLD:", sorted(need - set(old_dll["exports"])))
    print("exported by OLD, not NEW:", sorted(set(old_dll["exports"]) - set(new_dll["exports"])))
    print("exported by NEW, not OLD:", len(set(new_dll["exports"]) - set(old_dll["exports"])), sorted(set(new_dll["exports"]) - set(old_dll["exports"]))[:60])
    print("NEW dll imports:", {k: len(v) for k, v in new_dll["imports"].items()})
    print("OLD dll imports:", {k: len(v) for k, v in old_dll["imports"].items()})
    print("NEW delay imports", new_dll["has_delay_imports"], "OLD", old_dll["has_delay_imports"])
