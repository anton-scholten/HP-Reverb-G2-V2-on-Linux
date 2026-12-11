"""Listen on a hidraw node for N seconds and print the input reports seen. Sends nothing.

usage: hid-listen.py /dev/hidrawN SECONDS
"""
import os, sys, time, select
fd = os.open(sys.argv[1], os.O_RDONLY | os.O_NONBLOCK)
end = time.time() + float(sys.argv[2]); seen = {}
while time.time() < end:
    r,_,_ = select.select([fd],[],[],0.2)
    if r:
        d = os.read(fd, 512)
        k = d[0]; seen.setdefault(k, []).append(d.hex(' '))
for k,v in sorted(seen.items()):
    print(f"report {k:#04x}: {len(v)} msgs, len {len(bytes.fromhex(v[-1].replace(' ','')))}")
    for s in v[-3:]: print("  ", s)
