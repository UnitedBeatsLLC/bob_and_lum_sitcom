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
outfit_crop = CL["outfit_crop"]
outfit_descriptor = CL["outfit_descriptor"]
classify_outfit = CL["classify_outfit"]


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
    def _face(self, label, best_sim=0.5, margin=0.3, frame_index=0):
        """A classify_face-shaped record; margin = top-1 minus runner-up sim."""
        sims = {}
        if "_" in label:
            who = label.split("_", 1)[1]
            other = "LUM" if who == "BOB" else "BOB"
            sims = {who: best_sim, other: round(best_sim - margin, 4)}
        return {"label": label, "best_sim": best_sim, "sims": sims,
                "frame_index": frame_index}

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

    def test_same_face_across_frames_is_not_a_swap(self):
        # Council-gate regression: two sampled frames of the SAME person must
        # not stack into "multiple faces all match BOB (swap)" — Lum is just
        # missing, which is WEAK, not a blocking FAIL.
        faces = [self._face("MATCH_BOB"), self._face("MATCH_BOB")]
        faces[0]["frame_index"] = 0
        faces[1]["frame_index"] = 1
        v, reason = aggregate_verdict(faces, {"BOB", "LUM"}, 3)
        self.assertEqual(v, "WEAK")
        self.assertIn("LUM", reason)
        self.assertNotIn("swap", reason)

    def test_two_matches_in_one_frame_is_still_a_swap(self):
        # Even when a later frame reads correctly, one frame holding two
        # Bobs is wrong likeness and must still block.
        faces = [self._face("MATCH_BOB"), self._face("MATCH_BOB"),
                 self._face("MATCH_LUM")]
        faces[0]["frame_index"] = 0
        faces[1]["frame_index"] = 0
        faces[2]["frame_index"] = 1
        v, reason = aggregate_verdict(faces, {"BOB", "LUM"}, 3)
        self.assertEqual(v, "FAIL")
        self.assertIn("swap", reason)

    def test_thin_margin_pair_is_weak_not_swap_fail(self):
        # The live E1-04 shape: both faces in one frame edge out the same ref
        # by a hair (0.08-0.11) while one of them is visibly the other
        # character. Embedder wobble must not block a correct clip — but it
        # must still reach the human (WEAK), never OK.
        faces = [self._face("MATCH_LUM", best_sim=0.34, margin=0.11),
                 self._face("MATCH_LUM", best_sim=0.30, margin=0.08)]
        v, reason = aggregate_verdict(faces, {"BOB", "LUM"}, 3)
        self.assertEqual(v, "WEAK")
        self.assertNotIn("swap", reason)
        self.assertIn("marginal duplicate", reason)

    def test_one_confident_one_thin_is_not_a_swap(self):
        # The pair is only as confident as its weakest call.
        faces = [self._face("MATCH_BOB", best_sim=0.55, margin=0.35),
                 self._face("MATCH_BOB", best_sim=0.32, margin=0.08)]
        v, reason = aggregate_verdict(faces, {"BOB", "LUM"}, 3)
        self.assertEqual(v, "WEAK")
        self.assertNotIn("swap", reason)
        self.assertIn("marginal duplicate", reason)

    def test_thin_pair_with_other_character_matched_is_weak_not_ok(self):
        # Gate-2 counterexample: a thin-margin duplicate pair must force WEAK
        # even when the other character matched confidently in another frame
        # and nothing else is grey — the pair itself is the flag.
        faces = [self._face("MATCH_LUM", best_sim=0.34, margin=0.11),
                 self._face("MATCH_LUM", best_sim=0.30, margin=0.08),
                 self._face("MATCH_BOB", best_sim=0.55, margin=0.35)]
        faces[0]["frame_index"] = 0
        faces[1]["frame_index"] = 0
        faces[2]["frame_index"] = 1
        v, reason = aggregate_verdict(faces, {"BOB", "LUM"}, 3)
        self.assertEqual(v, "WEAK")
        self.assertIn("marginal duplicate", reason)

    def test_two_faces_same_character_ok_when_only_one_expected(self):
        # Solo-shot semantics: the expected person is present and
        # likeness-correct. A duplicate is a composition issue for
        # qc_review, not a likeness one — so a confident double is OK here.
        faces = [self._face("MATCH_BOB"), self._face("MATCH_BOB")]
        v, _ = aggregate_verdict(faces, {"BOB"}, 3)
        self.assertEqual(v, "OK")

    def test_thin_solo_pair_is_weak_too(self):
        # The WEAK floor is not gated on the expected set: a thin same-person
        # pair is ambiguous evidence (wobble OR an uninvited second face) and
        # reaches the human even when the shotlist parsed a solo shot.
        faces = [self._face("MATCH_BOB", best_sim=0.34, margin=0.11),
                 self._face("MATCH_BOB", best_sim=0.31, margin=0.08)]
        v, reason = aggregate_verdict(faces, {"BOB"}, 3)
        self.assertEqual(v, "WEAK")
        self.assertIn("marginal duplicate", reason)

    def test_thin_pair_in_mixed_frame_is_weak(self):
        # The mixed-label counterexample: a thin same-character pair must not
        # vanish just because a third face in the SAME frame reads the other
        # character. Grouping is (frame, label), not per frame.
        faces = [
            self._face("MATCH_BOB", best_sim=0.34, margin=0.08, frame_index=0),
            self._face("MATCH_BOB", best_sim=0.31, margin=0.11, frame_index=0),
            self._face("MATCH_LUM", best_sim=0.55, margin=0.35, frame_index=0),
            self._face("MATCH_BOB", frame_index=1),
            self._face("MATCH_LUM", frame_index=1),
            self._face("MATCH_BOB", frame_index=2),
            self._face("MATCH_LUM", frame_index=2),
        ]
        v, reason = aggregate_verdict(faces, {"BOB", "LUM"}, 3)
        self.assertEqual(v, "WEAK")
        self.assertIn("marginal duplicate", reason)

    def test_confident_pair_in_mixed_frame_is_still_swap_fail(self):
        # Same frame shape, but the duplicate pair is confident: the swap
        # FAIL must fire even with the other character present in-frame.
        faces = [
            self._face("MATCH_BOB", frame_index=0),
            self._face("MATCH_BOB", frame_index=0),
            self._face("MATCH_LUM", frame_index=0),
            self._face("MATCH_BOB", frame_index=1),
            self._face("MATCH_LUM", frame_index=1),
        ]
        v, reason = aggregate_verdict(faces, {"BOB", "LUM"}, 2)
        self.assertEqual(v, "FAIL")
        self.assertIn("swap", reason)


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

    def test_unusable_reference_is_exit_two(self):
        # A ref face that cannot be detected or embedded is an environment
        # problem (exit 2 = clip_qc skips), never a clip FAIL (exit 1).
        # load_models is stubbed too, so this reaches load_templates and
        # exercises the ValueError path even on a checkout without ONNX
        # weights (otherwise load_models' FileNotFoundError would mask it).
        g = CL["run_episode"].__globals__
        orig_models, orig_templates = g["load_models"], g["load_templates"]
        try:
            g["load_models"] = lambda *a, **k: (None, None)
            def boom(*a, **k):
                raise ValueError("no face found in reference: x")
            g["load_templates"] = boom
            rc = CL["main"](["--episode", "S1E1"])
            self.assertEqual(rc, 2)
        finally:
            g["load_models"] = orig_models
            g["load_templates"] = orig_templates

    def test_fetch_models_flag_is_zero(self):
        # Patched so the suite never does a live ~37 MB download when the
        # weights are absent; the real fetch path is covered by
        # test_fetch_models_skips_when_present.
        g = CL["main"].__globals__
        orig = g["fetch_models"]
        try:
            g["fetch_models"] = lambda *a, **k: ["present: a", "present: b"]
            rc = CL["main"](["--fetch-models"])
            self.assertEqual(rc, 0)
        finally:
            g["fetch_models"] = orig


class OutfitCropTests(unittest.TestCase):
    def _row(self, x, y, w, h):
        r = np.zeros(15, dtype="float32")
        r[:4] = (x, y, w, h)
        return r

    def test_crop_lands_below_the_face(self):
        img = np.full((200, 200, 3), 128, dtype=np.uint8)
        img[120:160, :] = 200  # a bright band below the chin
        crop = outfit_crop(img, self._row(80, 40, 40, 40))
        self.assertIsNotNone(crop)
        self.assertGreater(int(crop.mean()), 150)

    def test_closeup_face_is_skipped(self):
        img = np.full((100, 100, 3), 128, dtype=np.uint8)
        # face height 50 >= 0.45 * 100 -> close-up, no garment to judge
        self.assertIsNone(outfit_crop(img, self._row(25, 25, 50, 50)))

    def test_crop_clips_at_image_edge(self):
        img = np.full((100, 100, 3), 128, dtype=np.uint8)
        crop = outfit_crop(img, self._row(5, 5, 30, 30))
        self.assertIsNotNone(crop)
        self.assertLessEqual(crop.shape[0], 100)
        self.assertLessEqual(crop.shape[1], 100)

    def test_too_small_crop_is_none(self):
        img = np.full((60, 60, 3), 128, dtype=np.uint8)
        # face at the bottom edge: the torso region falls off-frame, so there
        # is no garment left to describe
        self.assertIsNone(outfit_crop(img, self._row(10, 40, 20, 20)))

    def test_heavily_truncated_crop_is_none(self):
        img = np.full((200, 200, 3), 128, dtype=np.uint8)
        # big face near the bottom edge: the torso falls off-frame, so what
        # remains is mostly background rather than garment
        self.assertIsNone(outfit_crop(img, self._row(60, 120, 60, 60)))

    def test_curated_refs_keep_partial_torso(self):
        # A curated portrait may crop the torso at the frame edge — Robert
        # picked the image to show the character, so the partial region is
        # still ground truth (strict=False is the reference path).
        img = np.full((200, 200, 3), 128, dtype=np.uint8)
        self.assertIsNotNone(outfit_crop(img, self._row(60, 120, 60, 60),
                                         strict=False))


class OutfitDescriptorTests(unittest.TestCase):
    def _flat(self, bgr_value):
        return np.full((40, 40, 3), bgr_value, dtype=np.uint8)

    def test_descriptor_is_l2_normalized(self):
        d = outfit_descriptor(self._flat((30, 30, 30)))
        self.assertIsNotNone(d)
        self.assertAlmostEqual(float(np.linalg.norm(d)), 1.0, places=4)

    def test_black_and_grey_are_distant(self):
        # The Bob/Lum wardrobe axis: black tee vs grey tee, both desaturated.
        black = outfit_descriptor(self._flat((25, 25, 25)))
        grey = outfit_descriptor(self._flat((150, 150, 150)))
        self.assertLess(float(np.dot(black, grey)), 0.3)

    def test_same_garment_under_glow_stays_agreeable(self):
        # A blue monitor glow tints the black tee (BGR 45,32,28) without
        # moving it out of its brightness bin — it must stay closer to the
        # black template than to the grey one.
        plain = outfit_descriptor(self._flat((30, 30, 30)))
        glow = outfit_descriptor(self._flat((45, 32, 28)))
        grey = outfit_descriptor(self._flat((150, 150, 150)))
        self.assertGreater(float(np.dot(plain, glow)), float(np.dot(plain, grey)))

    def test_wrong_color_family_is_distant(self):
        black = outfit_descriptor(self._flat((25, 25, 25)))
        red = outfit_descriptor(self._flat((20, 20, 200)))
        self.assertLess(float(np.dot(black, red)), 0.3)

    def test_empty_crop_is_none(self):
        self.assertIsNone(outfit_descriptor(None))
        self.assertIsNone(outfit_descriptor(np.zeros((0, 0, 3), dtype=np.uint8)))


class ClassifyOutfitTests(unittest.TestCase):
    # Unit "garment" axes so cosine sims are exact, like the face tests.
    O_BLACK = unit([1, 0, 0, 0])
    O_GREY = unit([0, 1, 0, 0])
    T = {"BOB": O_BLACK, "LUM": O_GREY}

    def test_agree_when_own_template_is_nearest(self):
        call = classify_outfit(self.O_BLACK, self.T, "MATCH_BOB")
        self.assertEqual(call["label"], "AGREE_BOB")

    def test_conflict_when_other_is_strong_and_closer(self):
        call = classify_outfit(self.O_GREY, self.T, "MATCH_BOB")
        self.assertEqual(call["label"], "CONFLICT_LUM")

    def test_weak_pull_is_unknown_not_conflict(self):
        # 0.62 to LUM, 0.35 to BOB: closer to the other, but under the
        # strength floor and under the margin rule's clear-band intent.
        d = unit([0.35, 0.62, 0.7, 0])
        call = classify_outfit(d, self.T, "MATCH_BOB")
        self.assertNotEqual(call["label"], "CONFLICT_LUM")

    def test_ambiguous_blend_is_unknown(self):
        d = unit([0.5, 0.5, 1.0, 0])
        call = classify_outfit(d, self.T, "MATCH_BOB")
        self.assertEqual(call["label"], "UNKNOWN")

    def test_no_face_character_is_unknown(self):
        call = classify_outfit(self.O_GREY, self.T, "UNKNOWN")
        self.assertEqual(call["label"], "UNKNOWN")

    def test_missing_descriptor_is_unknown(self):
        call = classify_outfit(None, self.T, "MATCH_BOB")
        self.assertEqual(call["label"], "UNKNOWN")
        self.assertEqual(call["sims"], {})


class AggregateOutfitTests(unittest.TestCase):
    def _face(self, label, outfit_label=None):
        f = {"label": label, "best_sim": 0.5}
        if outfit_label is not None:
            f["outfit"] = {"label": outfit_label, "best_sim": 0.9}
        return f

    def test_outfit_conflict_downgrades_to_weak(self):
        faces = [self._face("MATCH_BOB", "CONFLICT_LUM")]
        v, reason = aggregate_verdict(faces, {"BOB"}, 3)
        self.assertEqual(v, "WEAK")
        self.assertIn("face/outfit disagree", reason)

    def test_outfit_agree_stays_ok(self):
        faces = [self._face("MATCH_BOB", "AGREE_BOB")]
        v, _ = aggregate_verdict(faces, {"BOB"}, 3)
        self.assertEqual(v, "OK")

    def test_outfit_never_overrides_a_fail(self):
        faces = [self._face("UNKNOWN", "CONFLICT_LUM")]
        v, _ = aggregate_verdict(faces, {"BOB"}, 3)
        self.assertEqual(v, "FAIL")

    def test_absent_outfit_info_is_ignored(self):
        faces = [self._face("MATCH_BOB")]
        v, _ = aggregate_verdict(faces, {"BOB"}, 3)
        self.assertEqual(v, "OK")


if __name__ == "__main__":
    unittest.main()
