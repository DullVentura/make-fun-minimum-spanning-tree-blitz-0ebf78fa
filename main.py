"""Exact minimum spanning tree weight, built for speed.

The input format is fixed -- decimal integers separated by one space,
one LF per line -- so translating spaces and newlines to commas turns
the whole case into a JSON array that the C scanner in _json parses
far faster than splitting and calling int() per number.  Weights stay
exact Python integers throughout (they reach 2**62 - 1 and the answer
passes 2**63, so no float or 64-bit truncation anywhere).

Kruskal's algorithm does the work, with the sort trimmed to what the
graph shape needs:

* When every weight is tiny (a sampled maximum gates a full check),
  edges are bucketed by weight instead of sorted.
* When there are many more edges than vertices, a sampled quantile
  splits edges into a light part and a heavy part.  Only the light
  part is sorted and scanned first; on planted-tree shapes (a tree
  whose extra edges are all at least as heavy as the tree path they
  close) that already connects the graph, and the heavy part is
  never sorted at all.  If it does not connect, the heavy part is
  sorted and the same union-find state continues, so the answer is
  exact either way.
* Otherwise all edges are sorted by weight through an index list,
  which measured faster than packing edges into single big integers
  or sorting tuples.

The union-find uses union by size with path halving done inline, and
the scan stops the moment the tree is complete.
"""

import os
from _json import make_scanner


class _ScanCtx:
    object_hook = None
    parse_int = int
    parse_float = float
    parse_constant = None
    strict = True
    object_pairs_hook = None
    memo = {}


_scan = make_scanner(_ScanCtx())
_table = bytes.maketrans(b" \n", b",,")


def _scan_edges(order, parent, size, us, vs, ws, need, total, taken):
    for i in order:
        u = us[i]
        v = vs[i]
        if u == v:
            continue
        ru = parent[u]
        if ru != u:
            while parent[ru] != ru:
                ru = parent[ru]
            parent[u] = ru
        rv = parent[v]
        if rv != v:
            while parent[rv] != rv:
                rv = parent[rv]
            parent[v] = rv
        if ru != rv:
            if size[ru] < size[rv]:
                ru, rv = rv, ru
            parent[rv] = ru
            size[ru] += size[rv]
            total += ws[i]
            taken += 1
            if taken == need:
                break
    return total, taken


def solve(data):
    # Header first: a graph with fewer edges than a tree needs, and
    # the one-vertex graph, are settled without parsing the rest.
    head = data[:64].split()
    n = int(head[0])
    m = int(head[1])
    if n == 1:
        return "0\n"
    if m < n - 1:
        return "-1\n"

    if len(data) < 8192:
        nums = list(map(int, data.split()))
    else:
        text = b"[" + data[:-1].translate(_table) + b"]"
        nums = _scan(text.decode("ascii"), 0)[0]
    us = nums[2::3]
    vs = nums[3::3]
    ws = nums[4::3]
    need = n - 1
    parent = list(range(n))
    size = [1] * n
    total = 0
    taken = 0

    # Tiny weights: bucket by weight, no sort.  A strided sample
    # gates the full maximum scan so giant-weight cases pay almost
    # nothing for the check.
    mx = max(ws) if m >= 4096 and max(ws[::64]) <= 8192 else -1
    if 0 <= mx <= 8192:
        buckets = [[] for _ in range(mx + 1)]
        for i, w in enumerate(ws):
            buckets[w].append(i)
        for bucket in buckets:
            total, taken = _scan_edges(
                bucket, parent, size, us, vs, ws, need, total, taken
            )
            if taken == need:
                return str(total) + "\n"
        return "-1\n"

    if m > 2 * n:
        # Light/heavy split at a sampled quantile.  Dense graphs get
        # a proportionally larger light part: a few dozen edges per
        # vertex still sorts in a fraction of the full edge list,
        # and the lightest of them connect a dense graph long before
        # the heavy part would be touched.
        target = 2 * n if m <= 4 * n else 40 * n
        if target < m:
            step = m // 1024 or 1
            sample = sorted(ws[::step])
            pivot = sample[min(len(sample) - 1, len(sample) * target // m)]
            light = [i for i, w in enumerate(ws) if w <= pivot]
            total, taken = _scan_edges(
                sorted(light, key=ws.__getitem__),
                parent, size, us, vs, ws, need, total, taken,
            )
            if taken == need:
                return str(total) + "\n"
            heavy = [i for i, w in enumerate(ws) if w > pivot]
            total, taken = _scan_edges(
                sorted(heavy, key=ws.__getitem__),
                parent, size, us, vs, ws, need, total, taken,
            )
            return str(total) + "\n" if taken == need else "-1\n"

    total, taken = _scan_edges(
        sorted(range(m), key=ws.__getitem__),
        parent, size, us, vs, ws, need, total, taken,
    )
    return str(total) + "\n" if taken == need else "-1\n"


def main():
    try:
        import gc

        gc.disable()
    except Exception:
        pass
    try:
        name = os.listdir("/input")[0]
    except Exception:
        import sys

        sys.stdout.write(solve(sys.stdin.buffer.read()))
        return
    with open("/input/" + name, "rb") as f:
        data = f.read()
    out = solve(data).encode()
    fd = os.open("/output/" + name[:-3] + ".out", os.O_WRONLY | os.O_CREAT | os.O_TRUNC)
    view = memoryview(out)
    while view:
        view = view[os.write(fd, view):]
    os.close(fd)
    # The answer file is complete once the descriptor is closed, so
    # exit immediately instead of paying interpreter teardown, which
    # the CPU timing would otherwise charge to the entry.
    os._exit(0)


if __name__ == "__main__":
    main()
