"""Parse a HID report descriptor (sysfs) into a per-report-ID table. Read only."""
import sys
from collections import defaultdict

def parse(desc):
    i = 0
    g = dict(page=0, lmin=0, lmax=0, pmin=None, pmax=None, size=0, count=0, rid=0, exp=0, unit=0)
    stack = []
    usages = []
    reports = defaultdict(lambda: {"input": [], "output": [], "feature": []})
    while i < len(desc):
        b = desc[i]
        if b == 0xFE:  # long item
            i += 3 + desc[i + 1]
            continue
        sz = [0, 1, 2, 4][b & 3]
        typ = (b >> 2) & 3
        tag = b >> 4
        raw = desc[i + 1:i + 1 + sz]
        u = int.from_bytes(raw, "little") if sz else 0
        s = int.from_bytes(raw, "little", signed=True) if sz else 0
        i += 1 + sz
        if typ == 1:  # global
            if tag == 0: g["page"] = u
            elif tag == 1: g["lmin"] = s
            elif tag == 2: g["lmax"] = s if g["lmin"] < 0 else u
            elif tag == 3: g["pmin"] = s
            elif tag == 4: g["pmax"] = s
            elif tag == 5: g["exp"] = s
            elif tag == 6: g["unit"] = u
            elif tag == 7: g["size"] = u
            elif tag == 8: g["rid"] = u
            elif tag == 9: g["count"] = u
            elif tag == 10: stack.append(dict(g))
            elif tag == 11: g = stack.pop()
        elif typ == 2:  # local
            if tag in (0, 1, 2):
                full = u if sz == 4 else (g["page"] << 16) | u
                usages.append((["u", "min", "max"][tag], full))
        elif typ == 0:  # main
            kind = {8: "input", 9: "output", 11: "feature"}.get(tag)
            if kind:
                flags = u
                us = [f"{x[1] >> 16:04x}:{x[1] & 0xffff:04x}" + ("" if x[0] == "u" else f"({x[0]})") for x in usages]
                reports[g["rid"]][kind].append(dict(
                    bits=g["size"], count=g["count"], const=bool(flags & 1),
                    usages=us, lmin=g["lmin"], lmax=g["lmax"],
                    pmin=g["pmin"], pmax=g["pmax"], exp=g["exp"], unit=g["unit"]))
            usages = []
    return reports

path = sys.argv[1]
reps = parse(open(path, "rb").read())
for rid in sorted(reps):
    for kind, fields in reps[rid].items():
        if not fields:
            continue
        nbytes = sum(f["bits"] * f["count"] for f in fields) // 8
        print(f"report {rid:#04x} {kind:7s} {nbytes:3d} bytes payload (+1 id)")
        for f in fields:
            extra = ""
            if f["pmin"] is not None and f["pmax"] is not None and (f["pmin"], f["pmax"]) != (0, 0):
                extra = f" phys {f['pmin']}..{f['pmax']}"
            print(f"    {f['count']:3d} x {f['bits']:2d}b {'const' if f['const'] else 'data '}"
                  f" log {f['lmin']}..{f['lmax']}{extra} exp {f['exp']} usages {' '.join(f['usages'][:6])}"
                  f"{' ...' if len(f['usages']) > 6 else ''}")
