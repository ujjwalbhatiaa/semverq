import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout

from semverq import Version, VersionError, satisfies, sort_versions
from semverq.cli import main


def v(text):
    return Version.parse(text)


class TestParse(unittest.TestCase):
    def test_plain(self):
        ver = v("1.2.3")
        self.assertEqual((ver.major, ver.minor, ver.patch), (1, 2, 3))
        self.assertEqual(ver.prerelease, ())
        self.assertFalse(ver.is_prerelease)

    def test_prerelease_and_build(self):
        ver = v("1.0.0-rc.1+build.42")
        self.assertEqual(ver.prerelease, ("rc", "1"))
        self.assertEqual(ver.build, ("build", "42"))
        self.assertTrue(ver.is_prerelease)
        self.assertEqual(str(ver), "1.0.0-rc.1+build.42")

    def test_leading_v_and_whitespace(self):
        self.assertEqual(str(v("  v2.0.0 ")), "2.0.0")

    def test_invalid(self):
        for bad in ["", "1", "1.2", "1.2.3.4", "01.2.3", "1.02.3",
                    "1.2.x", "a.b.c", "1.2.3-", "1.2.3+", "1.2.3-01",
                    "-1.2.3", "1.2.3 rc1"]:
            with self.assertRaises(VersionError, msg=bad):
                v(bad)


class TestPrecedence(unittest.TestCase):
    def test_semver_org_chain(self):
        # The canonical ordering example from semver.org §11.
        chain = ["1.0.0-alpha", "1.0.0-alpha.1", "1.0.0-alpha.beta",
                 "1.0.0-beta", "1.0.0-beta.2", "1.0.0-beta.11",
                 "1.0.0-rc.1", "1.0.0"]
        shuffled = [chain[i] for i in (3, 0, 7, 5, 1, 6, 2, 4)]
        self.assertEqual([str(x) for x in sort_versions(map(v, shuffled))],
                         chain)

    def test_core_ordering(self):
        self.assertLess(v("1.9.9"), v("1.10.0"))
        self.assertLess(v("1.10.0"), v("2.0.0"))
        self.assertGreater(v("0.0.10"), v("0.0.9"))

    def test_numeric_below_alphanumeric(self):
        self.assertLess(v("1.0.0-1"), v("1.0.0-alpha"))

    def test_build_metadata_ignored(self):
        self.assertEqual(v("1.0.0+aaa"), v("1.0.0+bbb"))
        self.assertEqual(hash(v("1.0.0+aaa")), hash(v("1.0.0")))
        self.assertFalse(v("1.0.0+aaa") < v("1.0.0+bbb"))

    def test_sort_reverse(self):
        got = [str(x) for x in sort_versions(
            [v("1.0.0"), v("2.0.0"), v("1.5.0")], reverse=True)]
        self.assertEqual(got, ["2.0.0", "1.5.0", "1.0.0"])


class TestBump(unittest.TestCase):
    def test_major_minor_patch(self):
        self.assertEqual(str(v("1.2.3").bump("major")), "2.0.0")
        self.assertEqual(str(v("1.2.3").bump("minor")), "1.3.0")
        self.assertEqual(str(v("1.2.3").bump("patch")), "1.2.4")

    def test_patch_promotes_prerelease(self):
        self.assertEqual(str(v("1.2.3-rc.1").bump("patch")), "1.2.3")

    def test_prerelease_bump(self):
        self.assertEqual(str(v("1.2.3").bump("prerelease")), "1.2.4-0")
        self.assertEqual(str(v("1.2.3-rc.1").bump("prerelease")), "1.2.3-rc.2")
        self.assertEqual(str(v("1.2.3-rc").bump("prerelease")), "1.2.3-rc.1")

    def test_release_bump_drops_metadata(self):
        self.assertEqual(str(v("1.2.3-rc.1+ci.9").bump("release")), "1.2.3")

    def test_unknown_kind(self):
        with self.assertRaises(VersionError):
            v("1.2.3").bump("epoch")


class TestSatisfies(unittest.TestCase):
    def check(self, constraint, yes, no):
        for text in yes:
            self.assertTrue(satisfies(v(text), constraint),
                            f"{text} should satisfy {constraint!r}")
        for text in no:
            self.assertFalse(satisfies(v(text), constraint),
                             f"{text} should not satisfy {constraint!r}")

    def test_exact_and_operators(self):
        self.check("=1.2.3", ["1.2.3", "1.2.3+build"], ["1.2.4", "1.2.2"])
        self.check(">=1.2.3 <2.0.0", ["1.2.3", "1.9.9"], ["1.2.2", "2.0.0"])
        self.check(">1.2.3, <=1.4.0", ["1.2.4", "1.4.0"], ["1.2.3", "1.4.1"])
        self.check("!=1.2.3", ["1.2.4"], ["1.2.3"])
        self.check(">= 1.2.3", ["1.2.3"], ["1.2.2"])  # spaced operator

    def test_caret(self):
        self.check("^1.2.3", ["1.2.3", "1.9.0"], ["1.2.2", "2.0.0"])
        self.check("^0.2.3", ["0.2.9"], ["0.3.0", "0.2.2"])
        self.check("^0.0.3", ["0.0.3"], ["0.0.4"])
        self.check("^1.2", ["1.9.0"], ["2.0.0", "1.1.9"])
        self.check("^0", ["0.9.9"], ["1.0.0"])

    def test_tilde(self):
        self.check("~1.2.3", ["1.2.3", "1.2.9"], ["1.3.0", "1.2.2"])
        self.check("~1.2", ["1.2.0", "1.2.9"], ["1.3.0"])
        self.check("~1", ["1.9.9"], ["2.0.0", "0.9.9"])

    def test_wildcards(self):
        self.check("1.2.x", ["1.2.0", "1.2.99"], ["1.3.0", "1.1.9"])
        self.check("1.x", ["1.0.0", "1.99.0"], ["2.0.0", "0.9.0"])
        self.check("*", ["0.0.1", "9.9.9"], [])
        self.check("1.2", ["1.2.7"], ["1.3.0"])  # partial == wildcard

    def test_partial_inequalities(self):
        self.check(">1.2", ["1.3.0"], ["1.2.9"])
        self.check("<=1.2", ["1.2.9"], ["1.3.0"])
        self.check("<1.2", ["1.1.9"], ["1.2.0"])

    def test_hyphen_range(self):
        self.check("1.2.3 - 2.3.4", ["1.2.3", "2.0.0", "2.3.4"],
                   ["1.2.2", "2.3.5"])
        self.check("1.2 - 2.3", ["1.2.0", "2.3.9"], ["1.1.9", "2.4.0"])

    def test_or_groups(self):
        self.check("^1.0.0 || ^2.0.0", ["1.5.0", "2.5.0"],
                   ["0.9.0", "3.0.0"])

    def test_prerelease_in_range(self):
        self.check(">=1.0.0-alpha <1.0.0", ["1.0.0-beta"], ["1.0.0"])

    def test_prerelease_excluded_unless_named(self):
        # npm rule: 2.0.0-rc.1 sorts below 2.0.0 but is not in ^1.0.0.
        self.check("^1.0.0", ["1.5.0"], ["2.0.0-rc.1", "1.5.0-beta"])
        self.check("*", ["1.0.0"], ["1.0.0-rc.1"])
        self.check(">=2.0.0-alpha <2.0.0", ["2.0.0-rc.1"], ["1.0.0-rc.1"])

    def test_invalid_constraints(self):
        for bad in ["", "  ", ">=banana", "^1.2.3.4", ">=", "1.2.3 || >=",
                    "> *", "=>1.2.3"]:
            with self.assertRaises(VersionError, msg=bad):
                satisfies(v("1.2.3"), bad)


class TestCli(unittest.TestCase):
    def run_cli(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_parse_json(self):
        code, out, _ = self.run_cli(["parse", "1.0.0-rc.1+ci", "--json"])
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(data["prerelease"], ["rc", "1"])
        self.assertTrue(data["is_prerelease"])

    def test_check(self):
        code, out, _ = self.run_cli(["check", "1.2.3", "v2.0.0"])
        self.assertEqual(code, 0)
        self.assertIn("valid", out)
        code, out, _ = self.run_cli(["check", "1.2"])
        self.assertEqual(code, 1)
        self.assertIn("invalid", out)

    def test_compare_and_bump(self):
        code, out, _ = self.run_cli(["compare", "1.0.0-alpha", "1.0.0"])
        self.assertEqual((code, out.strip()), (0, "1.0.0-alpha < 1.0.0"))
        code, out, _ = self.run_cli(["bump", "1.2.3", "minor"])
        self.assertEqual(out.strip(), "1.3.0")

    def test_sort_max_min(self):
        code, out, _ = self.run_cli(["sort", "2.0.0", "1.0.0", "1.5.0"])
        self.assertEqual(out.split(), ["1.0.0", "1.5.0", "2.0.0"])
        _, out, _ = self.run_cli(["max", "2.0.0", "1.0.0"])
        self.assertEqual(out.strip(), "2.0.0")
        _, out, _ = self.run_cli(["min", "2.0.0", "1.0.0"])
        self.assertEqual(out.strip(), "1.0.0")

    def test_satisfies_exit_codes(self):
        code, _, _ = self.run_cli(["satisfies", "1.5.0", "^1.2.3", "-q"])
        self.assertEqual(code, 0)
        code, _, _ = self.run_cli(["satisfies", "2.0.0", "^1.2.3", "-q"])
        self.assertEqual(code, 1)

    def test_filter(self):
        code, out, _ = self.run_cli(
            ["filter", "^1.0.0", "2.0.0", "1.2.0", "1.0.0", "0.9.0"])
        self.assertEqual(code, 0)
        self.assertEqual(out.split(), ["1.0.0", "1.2.0"])
        code, out, _ = self.run_cli(["filter", "^3.0.0", "1.0.0"])
        self.assertEqual((code, out), (1, ""))

    def test_error_exit_code(self):
        code, _, err = self.run_cli(["parse", "not-a-version"])
        self.assertEqual(code, 2)
        self.assertIn("error", err)


if __name__ == "__main__":
    unittest.main()
