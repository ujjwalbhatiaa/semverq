"""Command-line interface for semverq."""

from __future__ import annotations

import argparse
import json
import sys

from .core import Version, VersionError, satisfies, sort_versions

BUMP_KINDS = ("major", "minor", "patch", "prerelease", "release")


def _read_versions(args_versions) -> list[Version]:
    texts = list(args_versions)
    if not texts or texts == ["-"]:
        texts = [line.strip() for line in sys.stdin if line.strip()]
    return [Version.parse(t) for t in texts]


def _cmd_parse(args) -> int:
    version = Version.parse(args.version)
    if args.json:
        print(json.dumps({
            "version": str(version),
            "major": version.major,
            "minor": version.minor,
            "patch": version.patch,
            "prerelease": list(version.prerelease),
            "build": list(version.build),
            "is_prerelease": version.is_prerelease,
        }, indent=2))
    else:
        print(f"version:    {version}")
        print(f"major:      {version.major}")
        print(f"minor:      {version.minor}")
        print(f"patch:      {version.patch}")
        print(f"prerelease: {'.'.join(version.prerelease) or '-'}")
        print(f"build:      {'.'.join(version.build) or '-'}")
    return 0


def _cmd_check(args) -> int:
    for text in args.versions:
        try:
            Version.parse(text)
        except VersionError:
            print(f"{text}: invalid")
            return 1
        print(f"{text}: valid")
    return 0


def _cmd_compare(args) -> int:
    a, b = Version.parse(args.a), Version.parse(args.b)
    if a < b:
        print(f"{a} < {b}")
        return -1 if args.exit_code else 0
    if a > b:
        print(f"{a} > {b}")
        return 1 if args.exit_code else 0
    print(f"{a} == {b}")
    return 0


def _cmd_sort(args) -> int:
    for version in sort_versions(_read_versions(args.versions),
                                  reverse=args.reverse):
        print(version)
    return 0


def _cmd_extreme(args, pick) -> int:
    versions = _read_versions(args.versions)
    if not versions:
        raise VersionError("no versions given")
    print(pick(versions))
    return 0


def _cmd_bump(args) -> int:
    print(Version.parse(args.version).bump(args.kind))
    return 0


def _cmd_satisfies(args) -> int:
    version = Version.parse(args.version)
    ok = satisfies(version, args.constraint)
    if not args.quiet:
        print(f"{version} {'satisfies' if ok else 'does not satisfy'} "
              f"{args.constraint!r}")
    return 0 if ok else 1


def _cmd_filter(args) -> int:
    kept = [v for v in _read_versions(args.versions)
            if satisfies(v, args.constraint)]
    for version in sort_versions(kept, reverse=args.reverse):
        print(version)
    return 0 if kept else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="semverq",
        description="Parse, compare, sort, bump, and range-check "
                    "Semantic Versions (SemVer 2.0.0).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("parse", help="show the parts of a version")
    p.add_argument("version")
    p.add_argument("--json", action="store_true", help="emit JSON")
    p.set_defaults(func=_cmd_parse)

    p = sub.add_parser("check", help="validate version strings")
    p.add_argument("versions", nargs="+")
    p.set_defaults(func=_cmd_check)

    p = sub.add_parser("compare", help="compare two versions")
    p.add_argument("a")
    p.add_argument("b")
    p.add_argument("--exit-code", action="store_true",
                   help="exit -1/0/1 style: 255 if a<b, 0 if equal, 1 if a>b")
    p.set_defaults(func=_cmd_compare)

    p = sub.add_parser("sort", help="sort versions (args or stdin, one per line)")
    p.add_argument("versions", nargs="*")
    p.add_argument("-r", "--reverse", action="store_true")
    p.set_defaults(func=_cmd_sort)

    for name, pick, help_text in (
        ("max", max, "print the highest version"),
        ("min", min, "print the lowest version"),
    ):
        p = sub.add_parser(name, help=help_text)
        p.add_argument("versions", nargs="*")
        p.set_defaults(func=lambda a, pick=pick: _cmd_extreme(a, pick))

    p = sub.add_parser("bump", help="bump a version")
    p.add_argument("version")
    p.add_argument("kind", choices=BUMP_KINDS)
    p.set_defaults(func=_cmd_bump)

    p = sub.add_parser("satisfies", help="test a version against a range")
    p.add_argument("version")
    p.add_argument("constraint",
                   help="e.g. '^1.2.3', '~1.2', '>=1.0.0 <2.0.0', '1.2.x', "
                        "'1.2.3 - 2.3.4', '^1.0.0 || ^2.0.0'")
    p.add_argument("-q", "--quiet", action="store_true",
                   help="print nothing; exit 0 if satisfied, 1 otherwise")
    p.set_defaults(func=_cmd_satisfies)

    p = sub.add_parser("filter",
                       help="print only versions satisfying a range, sorted")
    p.add_argument("constraint")
    p.add_argument("versions", nargs="*")
    p.add_argument("-r", "--reverse", action="store_true")
    p.set_defaults(func=_cmd_filter)

    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except VersionError as exc:
        print(f"semverq: error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
