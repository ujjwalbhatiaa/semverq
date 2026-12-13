# semverq — Semantic Versioning CLI

Parse, compare, sort, bump, and range-check [Semantic Versions](https://semver.org)
(SemVer 2.0.0) from the command line. Pure Python standard library — no
dependencies.

Precedence follows the spec exactly: build metadata is ignored for
ordering, a prerelease ranks below its release (`1.0.0-rc.1 < 1.0.0`),
numeric prerelease identifiers compare numerically and rank below
alphanumeric ones. Range expressions follow npm-style semantics.

## Install

```bash
pip install .
# or run without installing:
python3 -m semverq --help
```

Requires Python 3.10+.

## Usage

```bash
semverq parse 1.0.0-rc.1+build.42
semverq parse 1.0.0-rc.1 --json
semverq check 1.2.3 v2.0.0            # exit 1 if any is invalid
semverq compare 1.0.0-alpha 1.0.0     # 1.0.0-alpha < 1.0.0
semverq sort 2.0.0 1.0.0 1.5.0        # or pipe versions on stdin
semverq max 1.2.3 1.10.0 1.9.9        # 1.10.0
semverq bump 1.2.3 minor              # 1.3.0
semverq bump 1.2.3-rc.1 prerelease    # 1.2.3-rc.2
semverq satisfies 1.5.0 '^1.2.3'      # exit 0/1, -q for quiet
semverq filter '^1.0.0' 2.0.0 1.2.0 1.0.0
```

### Range syntax

| Expression        | Meaning                                             |
|-------------------|-----------------------------------------------------|
| `1.2.3`, `=1.2.3` | exactly 1.2.3 (build metadata ignored)              |
| `>=1.2.3 <2.0.0`  | comparator set (space/comma = AND)                  |
| `!=1.2.3`         | anything except 1.2.3                               |
| `^1.2.3`          | `>=1.2.3 <2.0.0` (caret: left-most non-zero fixed)  |
| `^0.2.3`          | `>=0.2.3 <0.3.0`                                    |
| `^0.0.3`          | `>=0.0.3 <0.0.4`                                    |
| `~1.2.3`          | `>=1.2.3 <1.3.0` (tilde: patch-level changes)       |
| `~1`              | `>=1.0.0 <2.0.0`                                    |
| `1.2.x`, `1.x`, `*` | wildcards (a partial version like `1.2` works too) |
| `1.2.3 - 2.3.4`   | hyphen range, inclusive                             |
| `^1.0.0 \|\| ^2.0.0` | either range (OR)                               |

`satisfies` and `filter` exit non-zero when nothing matches, so they drop
straight into shell scripts and CI checks:

```bash
if semverq satisfies "$(cat VERSION)" '^2.0.0' -q; then echo ok; fi
git tag -l 'v*' | semverq sort | tail -1
```

## Library use

```python
from semverq import Version, satisfies

Version.parse("1.0.0-rc.1") < Version.parse("1.0.0")   # True
satisfies(Version.parse("1.5.0"), "^1.2.3")             # True
str(Version.parse("1.2.3").bump("minor"))               # "1.3.0"
```

## Tests

```bash
python3 -m unittest discover -s tests -v
```

## License

MIT — see [LICENSE](LICENSE).

Note: following npm, a prerelease version only satisfies a range when a
comparator in that range names a prerelease of the same release tuple —
so `2.0.0-rc.1` is not in `^1.0.0`, but is in `>=2.0.0-alpha <2.0.0`.
