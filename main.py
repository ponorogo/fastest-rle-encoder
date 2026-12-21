import os

# Digit tables for a masked run-length byte (0 = not a run end, or a count
# handled elsewhere): the byte becomes its digit, or 0 so the final
# zero-delete removes the slot.
_DIGIT8 = bytes([48 + i if 1 <= i < 8 else 0 for i in range(256)])
_DIGIT16 = bytes([48 + i if 1 <= i < 10 else 0 for i in range(256)])
_TENS = bytes([48 + i // 10 if 10 <= i <= 99 else 0 for i in range(256)])
_ONES = bytes([48 + i % 10 if 1 <= i <= 99 else 0 for i in range(256)])
_EIGHT = [bytes([c]) * 8 for c in range(97, 123)]
_TEN = [bytes([c]) * 10 for c in range(97, 123)]


def _plain(d):
    out = []
    prev = d[0]
    cnt = 1
    for c in d[1:]:
        if c == prev:
            cnt += 1
        else:
            out.append(bytes((prev,)) + str(cnt).encode())
            prev = c
            cnt = 1
    out.append(bytes((prev,)) + str(cnt).encode())
    return b"".join(out)


def _periodic(d, p):
    n = len(d)
    if p == 1:
        return d[:1] + str(n).encode()
    pat = d[:p]
    runs = []
    prev = pat[0]
    cnt = 1
    for c in pat[1:]:
        if c == prev:
            cnt += 1
        else:
            runs.append((prev, cnt))
            prev = c
            cnt = 1
    runs.append((prev, cnt))
    cycles, rem = divmod(n, p)
    enc = lambda r: b"".join(bytes((c,)) + str(k).encode() for c, k in r)
    if runs[0][0] != runs[-1][0]:
        return enc(runs) * cycles + (_plain(pat[:rem]) if rem else b"")
    head = enc(runs[:1])
    middle = enc(runs[1:-1])
    merged = bytes((runs[0][0],)) + str(runs[-1][1] + runs[0][1]).encode()
    out = head + (middle + merged) * (cycles - 1) + middle
    if rem == 0:
        return out + enc(runs[-1:])
    if rem <= runs[0][1]:
        return out + bytes((runs[0][0],)) + str(runs[-1][1] + rem).encode()
    return out + merged + _plain(pat[runs[0][1]:rem])


def _sample_big_counts(d):
    # Estimated numbers of runs of length >= 8 and >= 10 in the whole
    # input, counted exactly (byte-parallel) on a 4096-letter window from
    # the middle. Unlike counting ten-in-a-row blocks, one very long run
    # counts once, so a sample that lands inside a long run does not
    # inflate the estimate and misroute the layout choice.
    n = len(d)
    s = d[n // 2:n // 2 + 4096]
    m = len(s)
    ones = int.from_bytes(b"\x01" * m, "little")
    x = int.from_bytes(s, "little")
    diff = x ^ (x >> 8)
    t = diff | (diff >> 4)
    t |= t >> 2
    t |= t >> 1
    e = t & ones  # low bit of each byte set iff a run ends there
    a = e | (e << 8)
    a |= a << 16  # a marks positions with a run end 0..3 bytes earlier
    # A run of length >= k ends where a run ends with no run end in the
    # previous k-1 positions; the trailing masks drop the first k-1
    # positions, which have no predecessors inside the window.
    ge8 = (e & ~((a | (a << 24)) << 8) & ~((1 << 56) - 1)).bit_count()
    ge10 = (e & ~(((a | (a << 32)) << 16) | (e << 8))
            & ~((1 << 72) - 1)).bit_count()
    return ge8 * n // m, ge10 * n // m


def _splice_big(out, start_b, big_b, extra_b):
    # Insert full counts after the letters of big runs (whose digit slots
    # were zeroed). extra_b marks runs contributing one extra output byte
    # (a tens digit), or is None. Per-run output bytes before splicing:
    # 2 + extra, except a big run contributes just its letter. Between
    # the previous big run's end (scan) and this big run's start (s)
    # there is no other big run, so the offset only needs the start and
    # extra counts of that segment; segment bytes are 0/1, so bit_count
    # of the segment as an int is its sum.
    pieces = []
    prev_pos = 0
    out_off = 0
    scan = 0
    e = big_b.find(1)
    while e != -1:
        s = start_b.rfind(1, 0, e + 1)
        out_off += 2 * int.from_bytes(start_b[scan:s], "little").bit_count()
        if extra_b is not None:
            out_off += int.from_bytes(extra_b[scan:s], "little").bit_count()
        pieces.append(out[prev_pos:out_off + 1])
        pieces.append(str(e - s + 1).encode())
        prev_pos = out_off + 1
        out_off += 1
        scan = e + 1
        e = big_b.find(1, e + 1)
    pieces.append(out[prev_pos:])
    return b"".join(pieces)


def encode(d):
    n = len(d)
    if n <= 48:
        return _plain(d)
    if n >= 2048:
        sample = d[:2048]
        s0 = sample[0]
        for p in range(1, 33):
            if (sample[p] == s0 and sample[p:] == sample[:-p]
                    and d[p:] == d[:-p]):
                return _periodic(d, p)
    # Pick the layout from a sample. Counting ten-in-a-row blocks is the
    # cheap first estimate; when it says "many long runs" it may just be
    # one long run inside the sample, so recount runs on a middle window
    # before committing to the wide layout (routing only -- every layout
    # is exact regardless of the estimate).
    sample = d[:2048]
    c10 = 0
    for pat in _TEN:
        c10 += sample.count(pat)
        if c10 * n >= 6000 * 2048:
            break
    wide = c10 * n >= 6000 * 2048
    counts = None
    if wide:
        counts = _sample_big_counts(d)
        wide = counts[1] >= 6000

    ones = int.from_bytes(b"\x01" * n, "little")
    allb = ones * 255
    x = int.from_bytes(d, "little")
    diff = x ^ (x >> 8)
    t = diff | (diff >> 4)
    t |= t >> 2
    t |= t >> 1
    end01 = t & ones
    if end01 == ones:
        out = bytearray(2 * n)
        out[0::2] = d
        out[1::2] = b"1" * n
        return out
    start01 = ((end01 << 8) & allb) | 1
    runs = end01.bit_count()
    if runs <= 20000 and runs * 20 <= n:
        start_b = start01.to_bytes(n, "little")
        pieces = []
        prev_s = 0
        s = start_b.find(1, 1)
        while s != -1:
            pieces.append(d[prev_s:prev_s + 1] + str(s - prev_s).encode())
            prev_s = s
            s = start_b.find(1, s + 1)
        pieces.append(d[prev_s:prev_s + 1] + str(n - prev_s).encode())
        return b"".join(pieces)

    # Segmented run-length-so-far, byte-parallel. After steps k=1..K the
    # byte at i is min(run length ending at i, 2K); no cap needed since
    # the value never exceeds the window size (<=128 < 256, so no byte
    # carry). Assembly masks the letters down to run starts and the
    # lengths down to run ends, interleaves them, and deletes the zero
    # slots -- no separate keep-mask array or wide-integer AND.
    start_ff = start01 * 255
    nb = allb ^ start_ff
    r = ones
    if not wide:
        # With few runs of length >= 8 the scan can stop at cap 8 (one
        # doubling step saved) and splice those runs' counts instead.
        c8 = 0
        for pat in _EIGHT:
            c8 += sample.count(pat)
            if c8 * n >= 200 * 2048:
                break
        cap8 = c8 * n < 200 * 2048
        if not cap8:
            if counts is None:
                counts = _sample_big_counts(d)
            cap8 = counts[0] < max(200, n // 1024)
        for k in (1, 2, 4) if cap8 else (1, 2, 4, 8):
            r += (r << (8 * k)) & nb
            nb &= nb << (8 * k)
        e = bytearray(2 * n)
        e[0::2] = (x & start_ff).to_bytes(n, "little")
        e[1::2] = (r & (end01 * 255)).to_bytes(n, "little").translate(
            _DIGIT8 if cap8 else _DIGIT16)
        out = e.translate(None, b"\x00")
        # r <= 16: r + 120 >= 128 iff r >= 8; r + 118 >= 128 iff r >= 10.
        big01 = end01 & (((r + ones * (120 if cap8 else 118)) >> 7) & ones)
        if big01:
            out = _splice_big(out, start01.to_bytes(n, "little"),
                              big01.to_bytes(n, "little"), None)
        return out
    for k in (1, 2, 4, 8, 16, 32, 64):
        r += (r << (8 * k)) & nb
        nb &= nb << (8 * k)
    r_b = (r & (end01 * 255)).to_bytes(n, "little")
    e = bytearray(3 * n)
    e[0::3] = (x & start_ff).to_bytes(n, "little")
    e[1::3] = r_b.translate(_TENS)
    e[2::3] = r_b.translate(_ONES)
    out = e.translate(None, b"\x00")
    ge100 = ((r + ones * 28) >> 7) & ones  # r<=128: r+28>=128 iff r>=100
    big01 = end01 & ge100
    if big01:
        ge10 = ((r + ones * 118) >> 7) & ones  # r<=128: iff r>=10
        tens01 = end01 & ge10 & ~ge100
        out = _splice_big(out, start01.to_bytes(n, "little"),
                          big01.to_bytes(n, "little"),
                          tens01.to_bytes(n, "little"))
    return out


def main():
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    name = os.listdir(in_dir)[0]
    with open(os.path.join(in_dir, name), "rb") as f:
        d = f.read()
    if d.endswith(b"\n"):
        d = d[:-1]
        if d.endswith(b"\r"):
            d = d[:-1]
    stem = name[:-3] if name.endswith(".in") else name.rsplit(".", 1)[0]
    with open(os.path.join(out_dir, stem + ".out"), "wb") as f:
        f.write(encode(d))
        f.write(b"\n")


if __name__ == "__main__":
    main()
