"""Contract tests for production/check_likeness.py (IDEAS #3).

The likeness guard must FAIL on the E1-01 failure mode (a face that matches
neither reference) and on a swap (face closer to the other character), and
must never invent a match. Classification and verdict rules are pure and
tested here with synthetic embeddings; the YuNet/SFace path is exercised by
the live S1E1 run, not here (models + real media, not hermetic).
"""
import runpy
import unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
CL = runpy.run_path(str(REPO / "production" / "check_likeness.py"))

expected_characters = CL["expected_characters"]
classify_face = CL["classify_face"]
aggregate_verdict = CL["aggregate_verdict"]


def unit(vec) -> np.ndarray:
    v = np.asarray(vec, dtype=np.float32).reshape(-1)
    return v / float(np.linalg.norm(v))


# Two orthogonal "identities" so cosine sims are exact (1.0 / 0.0).
E_BOB = unit([1, 0, 0, 0])
E_LUM = unit([0, 1, 0, 0])
TEMPLATES = {"BOB": E_BOB, "LUM": E_LUM}


class ExpectedCharactersTests(unittest.TestCase):
    def test_names_in_action_count(self):
        self.assertEqual(expected_characters("Bob sits. Lum enters.", ""), {"BOB", "LUM"})

    def test_dialogue_speakers_count(self):
        self.assertEqual(
            expected_characters("", "BOB: hi\nLUM: hey"), {"BOB", "LUM"})

    def test_ai_voice_is_not_a_face(self):
        self.assertEqual(
            expected_characters("", "AI VOICE: ding"), set())

    def test_title_card_has_no_expected_faces(self):
        self.assertEqual(expected_characters("", ""), set())

    def test_bob_only_shot(self):
        self.assertEqual(
            expected_characters("Bob delivers a small sermon.", "BOB: yogurt"),
            {"BOB"})


class ClassifyFaceTests(unittest.TestCase):
    def test_clear_bob_match(self):
        call = classify_face(E_BOB, TEMPLATES)
        self.assertEqual(call["label"], "MATCH_BOB")
        self.assertAlmostEqual(call["best_sim"], 1.0, places=5)

    def test_clear_lum_match(self):
        call = classify_face(E_LUM, TEMPLATES)
        self.assertEqual(call["label"], "MATCH_LUM")

    def test_unknown_when_neither(self):
        call = classify_face(unit([0, 0, 1, 0]), TEMPLATES)
        self.assertEqual(call["label"], "UNKNOWN")
        self.assertLess(call["best_sim"], CL["WEAK"])

    def test_weak_band(self):
        # Equal small pull toward Bob and Lum, rest orthogonal:
        # sim to each = 0.2/sqrt(0.2^2+0.2^2+1) = 0.192, inside [WEAK, ACCEPT).
        blend = unit([0.2, 0.2, 1.0, 0.0])
        call = classify_face(blend, TEMPLATES)
        self.assertEqual(call["label"][:5], "WEAK_")
        self.assertTrue(CL["WEAK"] <= call["best_sim"] < CL["ACCEPT"])

    def test_nearest_character_is_the_call(self):
        call = classify_face(unit([0.1, 1.0, 0, 0]), TEMPLATES)
        self.assertEqual(call["label"], "MATCH_LUM")
        self.assertGreater(call["sims"]["LUM"], call["sims"]["BOB"])


class AggregateVerdictTests(unittest.TestCase):
    def _face(self, label):
        return {"label": label, "best_sim": 0.5}

    def test_no_frames_is_fail(self):
        v, reason = aggregate_verdict([], {"BOB"}, 0)
        self.assertEqual(v, "FAIL")
        self.assertIn("no frames", reason)

    def test_no_faces_is_weak(self):
        v, reason = aggregate_verdict([], {"BOB"}, 3)
        self.assertEqual(v, "WEAK")
        self.assertIn("no faces", reason)

    def test_unknown_face_is_fail(self):
        v, reason = aggregate_verdict([self._face("UNKNOWN")], {"BOB"}, 3)
        self.assertEqual(v, "FAIL")
        self.assertIn("neither", reason)

    def test_two_faces_same_character_is_swap_fail(self):
        # The E1-01 shape: the shot needs Bob AND Lum, both faces look like Bob.
        faces = [self._face("MATCH_BOB"), self._face("MATCH_BOB")]
        v, reason = aggregate_verdict(faces, {"BOB", "LUM"}, 3)
        self.assertEqual(v, "FAIL")
        self.assertIn("swap", reason)

    def test_two_faces_same_character_ok_when_only_one_expected(self):
        faces = [self._face("MATCH_BOB"), self._face("MATCH_BOB")]
        v, _ = aggregate_verdict(faces, {"BOB"}, 3)
        self.assertEqual(v, "OK")

    def test_missing_expected_is_weak(self):
        v, reason = aggregate_verdict([self._face("MATCH_BOB")], {"BOB", "LUM"}, 3)
        self.assertEqual(v, "WEAK")
        self.assertIn("LUM", reason)

    def test_all_expected_matched_is_ok(self):
        faces = [self._face("MATCH_BOB"), self._face("MATCH_LUM")]
        v, reason = aggregate_verdict(faces, {"BOB", "LUM"}, 3)
        self.assertEqual(v, "OK")
        self.assertIn("BOB", reason)

    def test_grey_band_is_weak(self):
        v, _ = aggregate_verdict([self._face("WEAK_BOB")], {"BOB"}, 3)
        self.assertEqual(v, "WEAK")

    def test_expected_empty_ok_when_faces_match(self):
        v, _ = aggregate_verdict([self._face("MATCH_BOB")], set(), 3)
        self.assertEqual(v, "OK")


class ModelContractTests(unittest.TestCase):
    def test_tiny_detections_are_not_principal_faces(self):
        # E1-07 live bug: a 24x29px YuNet hit on clutter failed the clip.
        tiny = np.zeros(15, dtype="float32")
        tiny[2], tiny[3] = 24, 29
        self.assertFalse(CL["is_principal_face"](tiny))
        big = np.zeros(15, dtype="float32")
        big[2], big[3] = 128, 160
        self.assertTrue(CL["is_principal_face"](big))

    def test_model_paths_point_into_production(self):
        self.assertTrue(str(CL["YUNET"]).replace("\\", "/").endswith(
            "production/models/face_detection_yunet_2023mar.onnx"))
        self.assertTrue(str(CL["SFACE"]).replace("\\", "/").endswith(
            "production/models/face_recognition_sface_2021dec.onnx"))

    def test_fetch_models_skips_when_present(self):
        if not (CL["YUNET"].exists() and CL["SFACE"].exists()):
            self.skipTest("models not fetched in this environment")
        msgs = CL["fetch_models"]()
        self.assertTrue(all("present" in m or "fetched" in m for m in msgs))
        self.assertEqual(len(msgs), 2)

    def test_load_models_raises_without_weights(self):
        import tempfile
        from pathlib import Path as P
        with tempfile.TemporaryDirectory() as td:
            missing = P(td) / "nope.onnx"
            with self.assertRaises(FileNotFoundError) as ctx:
                CL["load_models"](missing, missing)
            self.assertIn("fetch-models", str(ctx.exception))


class ExitCodeContractTests(unittest.TestCase):
    """clip_qc in run_episode keys off these codes: 1 blocks, 2 skips.

    Gotcha (HANDOFF v1.8.21): runpy.run_path returns a COPY of the namespace —
    rebinding CL['load_models'] does NOT reach the functions. Patch the
    function's own __globals__.
    """

    def test_missing_models_is_exit_two(self):
        g = CL["run_episode"].__globals__
        orig = g["load_models"]
        try:
            def boom(*a, **k):
                raise FileNotFoundError("model missing: x — fetch-models")
            g["load_models"] = boom
            rc = CL["main"](["--episode", "S1E1"])
            self.assertEqual(rc, 2)
        finally:
            g["load_models"] = orig

    def test_fetch_models_flag_is_zero(self):
        rc = CL["main"](["--fetch-models"])
        self.assertEqual(rc, 0)


if __name__ == "__main__":
    unittest.main()
