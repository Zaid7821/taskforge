"""Lexicographic fractional ranking (base-62).

``rank_between(a, b)`` returns a string strictly between ``a`` and ``b`` in byte order,
so reordering an item only rewrites that item's rank.
"""

DIGITS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
BASE = len(DIGITS)
_INDEX = {c: i for i, c in enumerate(DIGITS)}


def _digit(s: str, i: int, default: int) -> int:
    return _INDEX[s[i]] if i < len(s) else default


def rank_between(before: str | None, after: str | None) -> str:
    """Return a rank strictly greater than ``before`` and strictly less than ``after``.

    ``None`` means unbounded on that side.
    """
    a = before or ""
    b = after
    if b is not None and a >= b:
        raise ValueError(f"invalid rank bounds: {before!r} >= {after!r}")
    result: list[str] = []
    i = 0
    while True:
        lo = _digit(a, i, 0)
        hi = _digit(b, i, BASE) if b is not None else BASE
        if hi - lo > 1:
            result.append(DIGITS[(lo + hi) // 2])
            return "".join(result)
        # No room at this position: copy lo and continue deeper.
        result.append(DIGITS[lo])
        if hi - lo == 1:
            # From here on the upper bound no longer constrains us.
            b = None
        i += 1


WIDTH = 6
STEP = BASE**2
_MAX = BASE**WIDTH - 1


def _to_int(s: str) -> int:
    s = (s + "0" * WIDTH)[:WIDTH]
    n = 0
    for ch in s:
        n = n * BASE + _INDEX[ch]
    return n


def _from_int(n: int) -> str:
    out = []
    for _ in range(WIDTH):
        n, r = divmod(n, BASE)
        out.append(DIGITS[r])
    return "".join(reversed(out))


def rank_after(last: str | None) -> str:
    """Rank for appending after ``last`` with a fixed step, so repeated appends stay short."""
    if not last:
        return _from_int(BASE**WIDTH // 2)
    n = _to_int(last) + STEP
    if n > _MAX:
        return rank_between(last, None)
    return _from_int(n)


def rank_before(first: str | None) -> str:
    """Rank for prepending before ``first``."""
    if not first:
        return _from_int(BASE**WIDTH // 2)
    n = _to_int(first) - STEP
    if n <= 0:
        return rank_between(None, first) if first > "0" * len(first) else rank_between(None, first + "V")
    candidate = _from_int(n)
    return candidate if candidate < first else rank_between(None, first)


def initial_ranks(count: int) -> list[str]:
    """Evenly spaced ranks for bulk inserts."""
    ranks: list[str] = []
    prev: str | None = None
    for _ in range(count):
        prev = rank_after(prev)
        ranks.append(prev)
    return ranks
