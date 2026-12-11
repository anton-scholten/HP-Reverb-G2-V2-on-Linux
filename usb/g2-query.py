"""Read-only queries of the HP Reverb G2.

control  <hidraw>  GET_FEATURE on the reports the descriptor marks constant (no SET_FEATURE).
config   <hidraw>  Monado's config read on the HoloLens Sensors device: output report 0x02
                   with commands 0x0b / 0x06 / 0x04 / 0x08, the same sequence every Linux WMR
                   driver uses. Writes the raw block, header fields and de-XORed JSON to outdir.
"""
import fcntl, os, re, select, struct, sys, json

def HIDIOCGFEATURE(n):
    return (3 << 30) | (n << 16) | (ord('H') << 8) | 0x07

def get_feature(fd, rid, n=64):
    buf = bytearray(n)
    buf[0] = rid
    r = fcntl.ioctl(fd, HIDIOCGFEATURE(n), buf)
    return bytes(buf[:r])

def control(path):
    fd = os.open(path, os.O_RDWR)
    for rid in (0x03, 0x08, 0x09, 0x0a, 0x0b, 0x0c, 0x0d, 0x11, 0x12):
        try:
            d = get_feature(fd, rid)
            txt = re.sub(rb'[^\x20-\x7e]', b'.', d[1:]).decode()
            print(f"{rid:#04x} len {len(d):2d}: {d.hex(' ')}\n       ascii: {txt}")
        except OSError as e:
            print(f"{rid:#04x}: error {e}")
    os.close(fd)

def cmd_sync(fd, typ):
    out = bytearray(64); out[0] = 0x02; out[1] = typ
    os.write(fd, bytes(out))
    while True:
        r, _, _ = select.select([fd], [], [], 0.1)
        if not r:
            return None
        d = os.read(fd, 512)
        if d and d[0] == 0x02:
            return d

def read_part(fd, typ, limit):
    for t in (0x0b, typ):
        d = cmd_sync(fd, t)
        if d is None or len(d) != 33:
            raise RuntimeError(f"command {t:#04x} failed: {d and d[:4].hex()}")
    out = b''
    while True:
        d = cmd_sync(fd, 0x08)
        if d is None or len(d) != 33 or d[1] not in (1, 2):
            raise RuntimeError("command 0x08 failed")
        if d[1] != 1:
            return out
        out += d[3:3 + d[2]]
        if len(out) > limit:
            raise RuntimeError("too much data")

def load_key(monado_key_h):
    src = open(monado_key_h).read()
    body = src[src.index('{') + 1:src.index('};')]
    return bytes(int(x, 16) for x in re.findall(r'0x([0-9A-Fa-f]{2})', body))

def config(path, outdir, key_h):
    fd = os.open(path, os.O_RDWR | os.O_NONBLOCK)
    meta = read_part(fd, 0x06, 84)
    size = meta[0] | meta[1] << 8
    print(f"meta ({len(meta)} bytes): {meta.hex(' ')}\nconfig size {size}")
    data = read_part(fd, 0x04, size)
    os.close(fd)
    open(os.path.join(outdir, 'g2-config-raw.bin'), 'wb').write(data)
    start, jsize = struct.unpack_from('<II', data)
    off = 8
    hdr = {}
    for name, n in (('manufacturer', 0x40), ('device', 0x40), ('serial', 0x40), ('uid', 0x26),
                    ('unk', 0xd5), ('name', 0x40), ('revision', 0x20), ('revision_date', 0x20)):
        raw = data[off:off + n]; off += n
        hdr[name] = raw.hex() if name == 'unk' else raw.split(b'\0')[0].decode('latin1')
    hdr['json_start'] = start; hdr['json_size'] = jsize
    json.dump(hdr, open(os.path.join(outdir, 'g2-config-header.json'), 'w'), indent=1)
    key = load_key(key_h)
    blk = bytearray(data[start + 2:start + jsize])
    for i in range(len(blk)):
        blk[i] ^= key[i % len(key)]
    txt = blk.split(b'\0')[0].decode('utf-8', 'replace')
    open(os.path.join(outdir, 'g2-config.json'), 'w').write(txt)
    print(f"header: { {k: v for k, v in hdr.items() if k not in ('unk', 'serial', 'uid')} }")
    print(f"json {len(txt)} chars; trailing bytes after json block: {len(data) - start - jsize}")

if __name__ == '__main__':
    if sys.argv[1] == 'control':
        control(sys.argv[2])
    else:
        config(sys.argv[2], sys.argv[3], sys.argv[4])
