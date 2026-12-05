"""Offline lookalike-domain detection (no network, no engine imports)."""

from __future__ import annotations

from dataclasses import dataclass

# Multi-character confusables first, then single characters. Both sides are
# mapped to a "skeleton" so the comparison is symmetric.
MULTI_CONFUSABLES: list[tuple[str, str]] = [
    ("rn", "m"),
    ("vv", "w"),
    ("cl", "d"),
    ("nn", "m"),
]
SINGLE_CONFUSABLES: dict[str, str] = {
    "0": "o",
    "1": "l",
    "i": "l",
    "|": "l",
    "5": "s",
    "3": "e",
    "8": "b",
}


@dataclass(frozen=True)
class LocalFinding:
    status: str  # match | mismatch | unknown
    lookalike: bool | None  # None when no signal should be emitted
    reason: str


def skeleton(label: str) -> str:
    s = label.lower()
    for src, dst in MULTI_CONFUSABLES:
        s = s.replace(src, dst)
    return "".join(SINGLE_CONFUSABLES.get(ch, ch) for ch in s)


def _confusable_rules_used(claimed: str, on_file: str) -> list[str]:
    used: list[str] = []
    for src, dst in MULTI_CONFUSABLES:
        n = claimed.count(src) - on_file.count(src)
        used.extend([f"{src}->{dst}"] * max(n, 0))
    for src, dst in SINGLE_CONFUSABLES.items():
        n = claimed.count(src) - on_file.count(src)
        used.extend([f"{src}->{dst}"] * max(n, 0))
    return used


def edit_distance(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def _split(domain: str) -> tuple[str, str, list[str]]:
    """Return (registrable label, tld, all labels). Simple: last label is the TLD."""
    labels = [p for p in domain.split(".") if p]
    if len(labels) < 2:
        return (labels[0] if labels else ""), "", labels
    return labels[-2], labels[-1], labels


def analyze(claimed: str | None, on_file: str) -> LocalFinding:
    """Compare a claimed sender domain with the vendor's domain on file."""
    if claimed is None:
        return LocalFinding("unknown", None, "local: no claimed domain")
    claimed = claimed.strip().lower().rstrip(".")
    on_file = on_file.strip().lower().rstrip(".")

    if claimed == on_file:
        return LocalFinding("match", False, "local: claimed domain equals domain on file")

    def hit(reason: str) -> LocalFinding:
        return LocalFinding("mismatch", True, f"local: {reason}")

    if not claimed.isascii():
        return hit("non-ASCII (IDN) characters in claimed domain")
    if "xn--" in claimed and "xn--" not in on_file:
        return hit("punycode (xn--) label in claimed domain")

    # Subdomain of the domain on file: owned by the vendor's zone, not a lookalike,
    # but local checks cannot prove the mailbox is the vendor's.
    if claimed.endswith("." + on_file):
        return LocalFinding("unknown", False, "local: subdomain of domain on file; ownership not proven")

    if claimed.startswith(on_file + "."):
        return hit("domain on file used as prefix of a different domain")

    c_label, c_tld, c_labels = _split(claimed)
    f_label, f_tld, _ = _split(on_file)
    if not f_label or not c_label:
        return LocalFinding("unknown", False, "local: no confusable or near-miss match with domain on file")

    if c_label == f_label and c_tld != f_tld:
        return hit(f"same name, different TLD (.{f_tld} -> .{c_tld})")

    if f_label in c_labels[:-2] and len(f_label) >= 4:
        return hit("vendor name used as a subdomain of another domain")

    if len(f_label) >= 4 and f_label in c_label and c_label != f_label:
        return hit(f"vendor name embedded with additions ({c_label})")

    if c_label.replace("-", "") == f_label.replace("-", "") and c_label != f_label:
        return hit("hyphenation variant of vendor name")

    if skeleton(c_label) == skeleton(f_label):
        rules = _confusable_rules_used(c_label, f_label) or ["skeleton"]
        return hit(f"confusable-character distance {len(rules)} ({', '.join(rules)})")

    threshold = 2 if len(f_label) >= 6 else 1
    dist = edit_distance(c_label, f_label)
    sk_dist = edit_distance(skeleton(c_label), skeleton(f_label))
    best = min(dist, sk_dist)
    if 0 < best <= threshold:
        return hit(f"edit distance {best} from vendor name ({c_label} vs {f_label})")

    return LocalFinding("unknown", False, "local: no confusable or near-miss match with domain on file")
