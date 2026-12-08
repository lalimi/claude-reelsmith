"""reel.json format checks: python3 -m unittest discover tests"""
import json, sys, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "engine"))
from check import check, check_file  # noqa: E402


def reel(**kw):
    spec = {"version": 1, "segments": [{"id": "A", "clip": "a.mov", "dur": 3}, {"id": "B", "board": "boards/b.json", "dur": 6}]}
    spec.update(kw)
    return spec


class Examples(unittest.TestCase):
    def test_examples_pass(self):
        for f in sorted(ROOT.glob("examples/*/reel.json")):
            with self.subTest(f.parent.name):
                errors, warnings = check_file(f, files=False)
                self.assertEqual(errors, []); self.assertEqual(warnings, [])


class Errors(unittest.TestCase):
    def errs(self, spec): return check(spec, files=False)[0]

    def test_minimal_ok(self):
        self.assertEqual(check(reel(), files=False), ([], []))

    def test_version_missing_means_1(self):
        spec = reel(); del spec["version"]
        self.assertEqual(self.errs(spec), [])

    def test_newer_version(self):
        self.assertIn("update reelsmith", self.errs(reel(version=2))[0])

    def test_no_segments(self):
        self.assertIn('missing "segments"', self.errs({"version": 1})[0])

    def test_two_sources(self):
        e = self.errs(reel(segments=[{"id": "A", "clip": "a.mov", "board": "b.json", "dur": 2}]))
        self.assertTrue(any("exactly one of clip, img, board" in x for x in e), e)

    def test_bad_enum_and_dur(self):
        e = self.errs(reel(segments=[{"id": "A", "clip": "a.mov", "dur": 0, "look": "sepia"}]))
        self.assertTrue(any(".dur: must be > 0" in x for x in e), e)
        self.assertTrue(any('.look: must be one of' in x for x in e), e)

    def test_duplicate_ids(self):
        e = self.errs(reel(segments=[{"id": "A", "clip": "a.mov", "dur": 1}, {"id": "A", "clip": "b.mov", "dur": 1}]))
        self.assertTrue(any('"A" is used more than once' in x for x in e), e)

    def test_bad_time(self):
        e = self.errs(reel(end={"from": "soon"}))
        self.assertTrue(any('end.from: must be seconds or "@word"' in x for x in e), e)

    def test_anchor_needs_voice(self):
        e = self.errs(reel(end={"from": "@bye"}))
        self.assertTrue(any('need both "vo" and "script"' in x for x in e), e)

    def test_handle_is_not_an_anchor(self):
        self.assertEqual(self.errs(reel(end={"from": 5, "handle": "@me"})), [])

    def test_anchor_with_voice_ok(self):
        self.assertEqual(self.errs(reel(vo={"file": "vo.mp3"}, script="bye", end={"from": "@bye"})), [])

    def test_end_after_video(self):
        e = self.errs(reel(end={"from": 20}))
        self.assertTrue(any("after the last segment ends" in x for x in e), e)

    def test_stamp_unknown_segment(self):
        e = self.errs(reel(stamps=[{"seg": "Z", "text": "x"}]))
        self.assertTrue(any('no segment with id "Z"' in x for x in e), e)

    def test_inner_error_in_list_form(self):
        e = self.errs(reel(counter=[{"from": 1}]))
        self.assertTrue(any('counter[0]: missing "to"' in x for x in e), e)

    def test_missing_file(self):
        e = check(reel(), ROOT, files=True)[0]
        self.assertTrue(any("file not found: a.mov" in x for x in e), e)


class Warnings(unittest.TestCase):
    def test_typo_hint(self):
        errors, warnings = check(reel(colours={"accent": "#000"}), files=False)
        self.assertEqual(errors, [])
        self.assertIn('did you mean "colors"', warnings[0])


if __name__ == "__main__":
    unittest.main()
