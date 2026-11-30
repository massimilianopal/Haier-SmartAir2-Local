"""Offline, local-only PCAP summary for Phase 1 SmartAir2 evidence.

Supports classic PCAP / Linux SLL2 / unfragmented IPv4 TCP.
No device connections, raw frame export, addresses or device identifiers in output.
Frame validity describes ordinary wire structure, not proof of device execution.
"""
import collections, ipaddress, re, struct, sys
from pathlib import Path

if len(sys.argv) != 3:
    sys.exit("Uso: python3 pcap_summary.py FILE_PCAP IP_CLIMA")
path = Path(sys.argv[1])
target = ipaddress.IPv4Address(sys.argv[2]).packed
if path.stat().st_size > 10_000_000:
    sys.exit("PCAP troppo grande per questa analisi")
data = path.read_bytes()
formats = {b"\xd4\xc3\xb2\xa1": ("<", 1e6), b"\xa1\xb2\xc3\xd4": (">", 1e6),
           b"\x4d\x3c\xb2\xa1": ("<", 1e9), b"\xa1\xb2\x3c\x4d": (">", 1e9)}
if len(data) < 24 or data[:4] not in formats:
    sys.exit("Formato PCAP non supportato")
endian, scale = formats[data[:4]]
if struct.unpack_from(endian+"I", data, 20)[0] & 65535 != 276:
    sys.exit("Link type diverso da LINUX_SLL2")
streams, counts, sessions = {}, collections.Counter(), {}
syns = collections.defaultdict(set)
i = 24
start = None
while i + 16 <= len(data):
    sec, frac, caplen, origlen = struct.unpack_from(endian+"4I", data, i)
    i += 16
    pkt = data[i:i+caplen]
    i += caplen
    counts["pacchetti"] += 1
    if len(pkt) < 20 or len(pkt) != caplen:
        counts["troncati"] += 1
        continue
    t = sec + frac/scale
    if start is None:
        start = t
    proto, pos = int.from_bytes(pkt[:2], "big"), 20
    while proto in (0x8100, 0x88a8) and pos+4 <= len(pkt):
        proto, pos = int.from_bytes(pkt[pos+2:pos+4], "big"), pos+4
    ip = pkt[pos:]
    if proto != 0x0800 or len(ip) < 20 or ip[0] >> 4 != 4 or ip[9] != 6:
        continue
    ihl, total = 4*(ip[0]&15), int.from_bytes(ip[2:4], "big")
    if ihl < 20 or total > len(ip) or total < ihl+20 or int.from_bytes(ip[6:8], "big") & 0x3fff:
        counts["IP_non_analizzabile"] += 1
        continue
    src, dst = ip[12:16], ip[16:20]
    tcp = ip[ihl:total]
    sport, dport, seq = struct.unpack_from("!HHI", tcp)
    thl = 4*(tcp[12]>>4)
    if thl < 20 or thl > len(tcp):
        continue
    if dst == target and dport == 56800:
        key, direction = (src, sport), "TX"
    elif src == target and sport == 56800:
        key, direction = (dst, dport), "RX"
    else:
        continue
    sid = sessions.setdefault(key, len(sessions)+1)
    if tcp[13] & 0x02:
        counts["SYN"] += 1
        syns[sid,direction].add(seq)
    payload = tcp[thl:]
    if not payload:
        continue
    counts["con_payload"] += 1
    seq = (seq + bool(tcp[13] & 0x02)) & 0xffffffff
    base, octets, conflicts = streams.setdefault((sid,direction), (seq, {}, set()))
    offset = ((seq-base+2**31) % 2**32) - 2**31
    for n, val in enumerate(payload, offset):
        if n in octets:
            if octets[n][0] != val:
                conflicts.add(n)
            counts["byte_duplicati"] += 1
        else:
            octets[n] = (val, t)

frames = []
markers = {b"\x00\x00\x27\x14":"TX", b"\x00\x00\x27\x15":"RX"}
for (sid, direction), (_, octets, conflicts) in streams.items():
    if len(syns[sid,"TX"]) > 1 or len(syns[sid,"RX"]) > 1:
        counts["tuple_riutilizzate"] += 1
        continue
    if conflicts:
        counts["flussi_conflitto"] += 1
        continue
    runs = []
    for n in sorted(octets):
        if not runs or n != runs[-1][-1]+1:
            runs.append([])
        runs[-1].append(n)
    counts["buchi_TCP"] += max(0,len(runs)-1)
    for run in runs:
        buf = bytes(octets[n][0] for n in run)
        j = 0
        while j+4 <= len(buf):
            marker = markers.get(buf[j:j+4])
            if not marker:
                j += 1
                continue
            if j+80 > len(buf):
                counts["frame_incompleti"] += 1
                break
            h = buf[j:j+80]
            length = int.from_bytes(h[76:80],"big")
            if not 13 <= length <= 255:
                counts["lunghezze_non_supportate"] += 1
                j += 1
                continue
            if j+80+length > len(buf):
                counts["frame_incompleti"] += 1
                break
            p = buf[j+80:j+80+length]
            t = octets[run[j]][1]
            checksum = sum(p[2:-1]) & 255
            ordinary = p[:2] == b"\xff\xff" and p[2]+3 == len(p) and p[3] == 0
            valid = ordinary and p[-1] == checksum and marker == direction
            frames.append((t,sid,direction,h,p,checksum,valid))
            j += 80+length

print("Acquisizione:", dict(counts))
print("Sessioni TCP:", len(sessions), "| Frame candidati:", len(frames))
last = {}
latest_02 = {}
session_ident = {}
last_status = {}
for t,sid,direction,h,p,checksum,valid in sorted(frames):
    seq = int.from_bytes(h[72:76],"big")
    typ, op = p[9], int.from_bytes(p[10:12],"big")
    mac_ok = bool(re.fullmatch(b"[0-9A-Fa-f]{12}", h[40:52]))
    ident = h[40:52].upper()
    command = valid and direction=="TX" and typ==1 and mac_ok
    if command:
        session_ident[sid] = ident
        last[sid,seq] = (t,ident,op)
    status = valid and direction=="RX" and typ in (2,6) and op==0x6d01 and len(p)==37
    print(f"S{sid} +{t-start:.3f}s {direction} seq={seq} marker={h[2:4].hex()} len={len(p)} "
          f"inner_len={p[2]} flags={p[3]:02x} type={typ:02x} op={op:04x} "
          f"chk={p[-1]:02x}/{checksum:02x} wire_valid={valid} mac_format={mac_ok} seq_hi_zero={seq<=255}")
    if direction == "RX":
        known_ident = session_ident.get(sid)
        print(f"  session_MAC_match={ident==known_ident if known_ident is not None else None}")
        if valid and typ == 2:
            prev = last.pop((sid,seq),None)
            print("  stessa_seq:", (f"TX {prev[2]:04x} +{(t-prev[0])*1000:.1f} ms MAC_match={ident==prev[1]}"
                                      if prev else "nessun TX visibile con stessa seq"))
    if command and op == 0x4d5f and len(p) == 37:
        word = lambda n: int.from_bytes(p[n:n+2],"big")
        print(f"  group_set_candidate mode={word(22)} fan={word(24)} swing={word(26):04x} "
              f"flags9={word(28):04x} flags10={word(30):04x} "
              f"word11={word(32):04x} setpoint={word(34)+16} power={word(28)&1}")
    if status:
        prior = last_status.get((sid,ident))
        changed = [i for i in range(12,36) if prior is not None and p[i] != prior[i]]
        if prior is None:
            print("  status_data_diff: baseline")
        elif changed:
            print(f"  status_data_diff_offsets={changed}")
        last_status[sid,ident] = p
        if typ == 2:
            latest_02[sid] = (t,seq,ident,p)
        else:
            prev02 = latest_02.pop(sid,None)
            if prev02:
                t02,seq02,mac02,p02 = prev02
                diffs = [i for i in range(36) if p[i] != p02[i]]
                print(f"  precedente_02: seq={seq02} +{(t-t02)*1000:.1f} ms "
                      f"MAC_match={ident==mac02} data_equal={p[12:36]==p02[12:36]} diff_offsets={diffs}")
            else:
                print("  precedente_02: non visibile")
        word = lambda n: int.from_bytes(p[n:n+2],"big")
        print(f"  ambiente_word={word(12)} byte13={p[13]} byte15={p[15]} "
              f"mode={word(22)} fan={word(24)} swing={word(26):04x} "
              f"flags9={word(28):04x} flags10={word(30):04x} "
              f"setpoint={word(34)+16} power={word(28)&1}")
