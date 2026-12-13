"""Core Semantic Versioning (SemVer 2.0.0) parsing and constraint logic.

Pure standard library. Implements precedence exactly as specified at
semver.org: build metadata is ignored for ordering, a prerelease version
has lower precedence than the associated normal version, numeric
prerelease identifiers compare numerically and rank below alphanumeric
ones, and a shorter prerelease list ranks below a longer one when all
preceding identifiers are equal.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import total_ordering

# Official SemVer 2.0.0 grammar (semver.org), with an optional leading "v".
_SEMVER_RE = re.compile(
    r"^v?"
    r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-((?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*)"
    r"(?:\.(?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*))*))?"
    r"(?:\+([0-9a-zA-Z-]+(?:\.[0-9a-zA-Z-]+)*))?$"
)

_IDENT_RE = re.compile(r"^[0-9a-zA-Z-]+$")


class VersionError(ValueError):
    """Raised when a version string or constraint cannot be parsed."""


@total_ordering
@dataclass(frozen=True)
class Version:
    major: int
    minor: int
    patch: int
    prerelease: tuple[str, ...] = ()
    build: tuple[str, ...] = ()

    @classmethod
    def parse(cls, text: str) -> "Version":
        if not isinstance(text, str):
            raise VersionError(f"not a version string: {text!r}")
        match = _SEMVER_RE.match(text.strip())
        if not match:
            raise VersionError(f"invalid semantic version: {text!r}")
        major, minor, patch, pre, build = match.groups()
        return cls(
            int(major),
            int(minor),
            int(patch),
            tuple(pre.split(".")) if pre else (),
            tuple(build.split(".")) if build else (),
        )

    @property
    def is_prerelease(self) -> bool:
        return bool(self.prerelease)

    def _precedence_key(self):
        # A release outranks any prerelease of the same core version, so
        # encode "no prerelease" as a flag that sorts after prereleases.
        if not self.prerelease:
            pre_key = (1,)
        else:
            # Numeric identifiers: (0, value, ""); alphanumeric: (1, 0, text).
            # Tuple comparison then gives: numeric < alphanumeric, numeric
            # compared by value, alphanumeric compared lexically, and a
            # strict prefix sorts before the longer list.
            pre_key = (0,) + tuple(
                (0, int(ident), "") if ident.isdigit() else (1, 0, ident)
                for ident in self.prerelease
            )
        return (self.major, self.minor, self.patch, pre_key)

    def __lt__(self, other):
        if not isinstance(other, Version):
            return NotImplemented
        return self._precedence_key() < other._precedence_key()

    def __eq__(self, other):
        # Precedence equality: build metadata does not count (SemVer §10).
        if not isinstance(other, Version):
            return NotImplemented
        return self._precedence_key() == other._precedence_key()

    def __hash__(self):
        return hash(self._precedence_key())

    def __str__(self) -> str:
        text = f"{self.major}.{self.minor}.{self.patch}"
        if self.prerelease:
            text += "-" + ".".join(self.prerelease)
        if self.build:
            text += "+" + ".".join(self.build)
        return text

    def bump(self, kind: str) -> "Version":
        """Return the next version after bumping ``kind``.

        kind is one of: major, minor, patch, prerelease, release.
        ``release`` drops prerelease/build metadata. ``prerelease``
        increments a trailing numeric identifier, or appends ``.1``.
        """
        if kind == "major":
            return Version(self.major + 1, 0, 0)
        if kind == "minor":
            return Version(self.major, self.minor + 1, 0)
        if kind == "patch":
            # Bumping patch on a prerelease just promotes it to release.
            if self.is_prerelease:
                return Version(self.major, self.minor, self.patch)
            return Version(self.major, self.minor, self.patch + 1)
        if kind == "release":
            return Version(self.major, self.minor, self.patch)
        if kind == "prerelease":
            if not self.prerelease:
                return Version(self.major, self.minor, self.patch + 1, ("0",))
            pre = list(self.prerelease)
            if pre[-1].isdigit():
                pre[-1] = str(int(pre[-1]) + 1)
            else:
                pre.append("1")
            return Version(self.major, self.minor, self.patch, tuple(pre))
        raise VersionError(
            f"unknown bump kind: {kind!r} "
            "(expected major, minor, patch, prerelease, or release)"
        )


def _parse_partial(text: str) -> tuple[list[int | None], tuple[str, ...]]:
    """Parse a possibly partial/wildcard version used inside constraints.

    Returns ([major, minor, patch] with None for wildcards/missing parts,
    prerelease identifiers).
    """
    text = text.strip().lstrip("v")
    if not text:
        raise VersionError("empty version in constraint")
    core, sep, build = text.partition("+")
    core, dash, pre = core.partition("-")
    parts = core.split(".")
    if len(parts) > 3:
        raise VersionError(f"invalid version in constraint: {text!r}")
    numbers: list[int | None] = []
    seen_wildcard = False
    for part in parts:
        if part in ("x", "X", "*"):
            seen_wildcard = True
            numbers.append(None)
        elif part.isdigit() and not seen_wildcard:
            if len(part) > 1 and part.startswith("0"):
                raise VersionError(f"leading zero in version: {text!r}")
            numbers.append(int(part))
        else:
            raise VersionError(f"invalid version in constraint: {text!r}")
    while len(numbers) < 3:
        numbers.append(None)
    prerelease: tuple[str, ...] = ()
    if dash:
        prerelease = tuple(pre.split("."))
        if any(not _IDENT_RE.match(p) for p in prerelease):
            raise VersionError(f"invalid prerelease in constraint: {text!r}")
        if any(p is None for p in numbers):
            raise VersionError(
                f"prerelease needs a full version in constraint: {text!r}"
            )
    if sep and any(not _IDENT_RE.match(b) for b in build.split(".")):
        raise VersionError(f"invalid build metadata in constraint: {text!r}")
    return numbers, prerelease


def _floor(numbers, prerelease=()) -> Version:
    return Version(
        numbers[0] or 0, numbers[1] or 0, numbers[2] or 0, prerelease
    )


def _comparator_bounds(op: str, numbers, prerelease):
    """Expand one comparator into (low, low_inclusive, high, high_inclusive).

    Either bound may be None for unbounded. Wildcards, ``^`` and ``~``
    become half-open ranges, matching npm-style range semantics.
    """
    major, minor, patch = numbers
    full = None not in numbers
    base = _floor(numbers, prerelease)

    if op in ("", "=", "=="):
        if full:
            return (base, True, base, True)
        if major is None:
            return (None, True, None, True)
        if minor is None:
            return (Version(major, 0, 0), True, Version(major + 1, 0, 0), False)
        return (Version(major, minor, 0), True,
                Version(major, minor + 1, 0), False)

    if op == "!=":
        # Handled by the caller as a negation of equality/range.
        raise VersionError("internal: != handled separately")

    if op == "^":
        if major is None:
            return (None, True, None, True)
        if major > 0 or minor is None:
            high = Version(major + 1, 0, 0)
        elif minor > 0 or patch is None:
            high = Version(0, minor + 1, 0)
        else:
            high = Version(0, 0, patch + 1)
        return (base, True, high, False)

    if op == "~":
        if major is None:
            return (None, True, None, True)
        if minor is None:
            high = Version(major + 1, 0, 0)
        else:
            high = Version(major, minor + 1, 0)
        return (base, True, high, False)

    if op == ">=":
        return (base, True, None, True)
    if op == ">":
        if full:
            return (base, False, None, True)
        if major is None:
            raise VersionError("'>*' is not a meaningful constraint")
        if minor is None:
            return (Version(major + 1, 0, 0), True, None, True)
        return (Version(major, minor + 1, 0), True, None, True)
    if op == "<=":
        if full:
            return (None, True, base, True)
        if major is None:
            return (None, True, None, True)
        if minor is None:
            return (None, True, Version(major + 1, 0, 0), False)
        return (None, True, Version(major, minor + 1, 0), False)
    if op == "<":
        if major is None:
            raise VersionError("'<*' is not a meaningful constraint")
        return (None, True, base, False)
    raise VersionError(f"unknown operator: {op!r}")


def _within(version: Version, bounds) -> bool:
    low, low_inc, high, high_inc = bounds
    if low is not None and (version < low or (version == low and not low_inc)):
        return False
    if high is not None and (version > high or (version == high and not high_inc)):
        return False
    return True


_COMPARATOR_RE = re.compile(r"^(>=|<=|!=|==|>|<|=|\^|~)?\s*(\S+)$")
_HYPHEN_RE = re.compile(r"^(\S+)\s+-\s+(\S+)$")


def _prerelease_allowed(version: Version, comparator_cores) -> bool:
    """npm rule: a prerelease version only satisfies a comparator set if
    at least one comparator in the set names a prerelease of the same
    [major, minor, patch] tuple. This keeps e.g. 2.0.0-rc.1 out of
    ^1.0.0 even though it sorts below 2.0.0."""
    if not version.is_prerelease:
        return True
    return (version.major, version.minor, version.patch) in comparator_cores


def _satisfies_group(version: Version, group: str) -> bool:
    group = group.strip()
    if not group or group in ("*", "x", "X"):
        return not version.is_prerelease
    hyphen = _HYPHEN_RE.match(group)
    if hyphen:
        lo_nums, lo_pre = _parse_partial(hyphen.group(1))
        hi_nums, hi_pre = _parse_partial(hyphen.group(2))
        cores = {tuple(n) for n, pre in ((lo_nums, lo_pre), (hi_nums, hi_pre))
                 if pre and None not in n}
        if not _prerelease_allowed(version, cores):
            return False
        low = _floor(lo_nums, lo_pre)
        if version < low:
            return False
        if None not in hi_nums:
            return version <= _floor(hi_nums, hi_pre)
        # Partial upper bound: 1.2 - 2.3  means  < 2.4.0
        if hi_nums[0] is None:
            return True
        if hi_nums[1] is None:
            return version < Version(hi_nums[0] + 1, 0, 0)
        return version < Version(hi_nums[0], hi_nums[1] + 1, 0)

    # Comparators are separated by commas and/or whitespace. Re-join an
    # operator separated from its version by a space (">= 1.2.3").
    words = [t for t in re.split(r"[,\s]+", group) if t]
    comparators: list[str] = []
    i = 0
    while i < len(words):
        tok = words[i]
        if tok in (">=", "<=", "!=", "==", ">", "<", "=", "^", "~"):
            if i + 1 >= len(words):
                raise VersionError(f"dangling operator in constraint: {group!r}")
            comparators.append(tok + words[i + 1])
            i += 2
        else:
            comparators.append(tok)
            i += 1

    parsed = []
    for comp in comparators:
        match = _COMPARATOR_RE.match(comp)
        if not match:
            raise VersionError(f"invalid comparator: {comp!r}")
        op = match.group(1) or ""
        numbers, prerelease = _parse_partial(match.group(2))
        parsed.append((numbers, prerelease))
        if op == "!=":
            if _within(version, _comparator_bounds("=", numbers, prerelease)):
                return False
            continue
        if not _within(version, _comparator_bounds(op, numbers, prerelease)):
            return False
    cores = {tuple(n) for n, pre in parsed if pre and None not in n}
    return _prerelease_allowed(version, cores)


def satisfies(version: Version, constraint: str) -> bool:
    """True if ``version`` satisfies an npm-style range expression.

    Supports ``>= <= > < = !=``, caret (``^1.2.3``), tilde (``~1.2.3``),
    wildcards (``1.2.x``, ``1.x``, ``*``), hyphen ranges
    (``1.2.3 - 2.3.4``), comma/space AND, and ``||`` OR.
    """
    if not isinstance(constraint, str) or not constraint.strip():
        raise VersionError("empty constraint")
    results = [_satisfies_group(version, group)
               for group in constraint.split("||")]
    return any(results)


def sort_versions(versions, reverse: bool = False):
    return sorted(versions, reverse=reverse)
