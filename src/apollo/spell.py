"""Typo repair for sports questions. Used only as a second try: a question that parses as typed is never changed.

A word is replaced by a domain word only when it is not itself a domain word or a name from the data, and exactly one domain word is
within one edit (two for long words), counting a swap of neighbouring letters as one edit. Every change is shown to the user.
"""
from __future__ import annotations

import re
from typing import Iterable, List, Set, Tuple

VOCAB = set("""
football lacrosse record records roster rosters schedule schedules coach coaches coordinator offensive defensive success successful explosive formation
formations personnel coverage blitz sacks tackles touchdowns passing rushing receiving receptions interceptions yards points goals assists saves shots
turnovers faceoff faceoffs season seasons games players player quarterback quarterbacks linebacker linebackers receiver receivers running heaviest lightest
tallest shortest biggest closest highest lowest worst best leader leaders leading average margin home away conference against versus history predict
probability carolina heels virginia union panthers aggies chapel women mens womens lacrosse overall stats statistics scorer scoring rate percentage
conversion conversions third fourth first second short medium long down downs plays often frequently opponent opponents beat beaten champion
""".split())


def _dl(a: str, b: str) -> int:
    """Edit distance with swaps of neighbouring letters counted as one edit."""
    d = [[0] * (len(b) + 1) for _ in range(len(a) + 1)]
    for i in range(len(a) + 1):
        d[i][0] = i
    for j in range(len(b) + 1):
        d[0][j] = j
    for i in range(1, len(a) + 1):
        for j in range(1, len(b) + 1):
            c = 0 if a[i - 1] == b[j - 1] else 1
            d[i][j] = min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + c)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                d[i][j] = min(d[i][j], d[i - 2][j - 2] + 1)
    return d[-1][-1]


def correct(question: str, known: Iterable[str] = ()) -> Tuple[str, List[Tuple[str, str]]]:
    """(question with typos repaired, [(typed, replacement), ...]). `known` holds lower-case words that must never be changed (names)."""
    known_set: Set[str] = set(known)
    changes: List[Tuple[str, str]] = []

    def fix(m: "re.Match") -> str:
        w = m.group(0)
        lw = w.lower()
        if len(lw) < 4 or lw in VOCAB or lw in known_set or (w[0].isupper() and m.start() > 0 and not w.isupper()):
            return w
        tol = 1 if len(lw) <= 7 else 2
        best = sorted((_dl(lw, v), v) for v in VOCAB if abs(len(v) - len(lw)) <= tol)
        best = [b for b in best if b[0] <= tol]
        if not best or (len(best) > 1 and best[0][0] == best[1][0]):
            return w
        new = best[0][1]
        changes.append((w, new))
        return new.capitalize() if w[0].isupper() else new

    return re.sub(r"[A-Za-z]+", fix, question), changes
