"""Independently constructed synthetic ordinary frames; never real traffic."""

IDENTITY = "020000000001"
OTHER_IDENTITY = "020000000002"


def status(
    *,
    seq=42,
    kind=2,
    identity=IDENTITY,
    ambient=19,
    byte15=42,
    mode=2,
    fan=1,
    swing=3,
    flags=1,
    extra=0,
    word11=0,
    target=25,
):
    """Build a fixture from the documented word offsets, not runtime encoder."""
    inner = bytearray(37)
    inner[0:4] = bytes.fromhex("ffff2200")
    inner[9] = kind
    inner[10:12] = bytes.fromhex("6d01")
    for offset, word in (
        (12, ambient),
        (14, byte15),
        (22, mode),
        (24, fan),
        (26, swing),
        (28, flags),
        (30, extra),
        (32, word11),
        (34, target - 16),
    ):
        inner[offset : offset + 2] = word.to_bytes(2, "big")
    inner[36] = sum(inner[i] for i in range(2, 36)) % 256
    outer = bytearray(80)
    outer[:4] = bytes.fromhex("00002715")
    outer[40:52] = identity.encode("ascii")
    outer[75] = seq
    outer[79] = 37
    return bytes(outer + inner)


def auxiliary_report(*, identity=IDENTITY, seq=0, payload=bytes(6)):
    """Synthetic 19-byte report matching the observed startup class."""
    assert len(payload) == 6
    inner = bytearray.fromhex("ffff10000000000000040f5a")
    inner.extend(payload)
    inner.append(sum(inner[2:]) & 255)
    outer = bytearray(80)
    outer[:4] = bytes.fromhex("00002715")
    outer[40:52] = identity.encode("ascii")
    outer[75] = seq
    outer[79] = len(inner)
    return bytes(outer + inner)


def changed(frame, offset, value, *, repair_checksum=False):
    """Mutate a synthetic fixture; optionally recompute inner checksum."""
    data = bytearray(frame)
    data[offset] = value
    if repair_checksum:
        data[-1] = sum(data[82:-1]) % 256
    return bytes(data)
