#!/usr/bin/env python3
"""Clip likeness guard (check_likeness.py) — IDEAS.md #3.

Why this exists: E1-01 shipped with a WRONG LUM LIKENESS and only a human
catch found it. `qc_review.py` made that human check fast (one contact sheet);
this tool is the automatic signal that can flag a wrong-face render without a
human in the loop — the part IDEAS #3 left open.

Honest scope: this is a nearest-reference distance check over face embeddings,
not a human likeness verdict and not a "who is this" identity claim. Three
outcomes, deliberately narrow:

  OK     every expected character has a face that matches their reference
         above the accept threshold, and no face matches neither.
  WEAK   a face sits in the grey band, or an expected character was not found
         in the sampled frames (could be a framing issue, not a likeness one).
  FAIL   no sampled frame was readable (a codec/clip problem, not a likeness
         verdict), a face matches NEITHER Bob nor Lum (the E1-01 failure
         mode), or the only match for a character is the OTHER character's
         reference (swap).

A second, weaker layer (IDEAS #3 aggressive line) compares each face's torso
region against the same characters' outfit templates, to catch "right face,
wrong outfit" (Bob in a grey tee, Lum in a black one). One portrait per
character is the whole training set, so this is nearest-reference on a
torso color descriptor, not a learned classifier — and an outfit conflict
only ever downgrades a clip to WEAK, never FAIL. Garment color shifts under
the clips' colored monitor glow; a weak signal must not stop the queue.

Backend: OpenCV YuNet (detect) + SFace (embed), both shipped with the cv2
that already runs this repo's tooling. ONNX weights live in
`production/models/` (fetch with `--fetch-models`; gitignored, ~37 MB).
Frames are sampled with `cv2.VideoCapture` rather than an ffmpeg spawn —
same boundary positions as qc_review (start/mid/end) without paying
Windows Defender's per-spawn scan on a loaded box.

Usage:
    python production/check_likeness.py --fetch-models
    python production/check_likeness.py --episode S1E1
    python production/check_likeness.py --episode S1E1 --clip E1-01
    python production/check_likeness.py --episode S1E1 --json

Exit codes: 0 all OK/WEAK, 1 at least one FAIL, 2 environment blocked
(models missing / no clips).
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import urllib.request
from pathlib import Path

import cv2
import numpy as np

REPO_ROOT = Path(__file__).resolve().parent.parent
EPS_ROOT = REPO_ROOT / "production"
MODELS = EPS_ROOT / "models"
YUNET = MODELS / "face_detection_yunet_2023mar.onnx"
SFACE = MODELS / "face_recognition_sface_2021dec.onnx"

MODEL_URLS = {
    YUNET.name: "https://github.com/opencv/opencv_zoo/raw/main/models/"
                "face_detection_yunet/face_detection_yunet_2023mar.onnx",
    SFACE.name: "https://github.com/opencv/opencv_zoo/raw/main/models/"
                "face_recognition_sface/face_recognition_sface_2021dec.onnx",
}

# The four reference photos of record (same list as qc_review.REFS /
# gemini_generate.REFS). Character identity anchors come first; the duo and
# commercial frame stay in the sheet context but are NOT identity templates
# (they carry two faces / a stylized look).
REF_BOB = EPS_ROOT / "refs" / "actual-bob-portrait.jpg"
REF_LUM = EPS_ROOT / "refs" / "actual-lum-front.jpg"

# SFace cosine thresholds. The OpenCV zoo quotes ~0.363 as a same-person cut
# on LFW-style real photos. Generated (Veo/Gemini) faces sit further from a
# real portrait even when the likeness is right, so the accept bar is lowered
# and the grey band widened: WEAK means "look at it", not "destroy it".
ACCEPT = 0.30
WEAK = 0.18

# YuNet will happily "detect" a face on a poster, a monitor UI, or noise. A
# live S1E1 run caught exactly that: a 24x29px false positive on E1-07 failed
# the clip while the two real faces matched fine. Principal faces in these
# 1280x720 clips are 100-300px; anything under this floor is not a character.
MIN_FACE_SIDE = 40

# A blocking swap FAIL must rest on confident calls. Generated faces wobble
# across the generated-vs-real gap: a live S1E1 frame showed two faces whose
# LUM calls beat BOB by only 0.08-0.11 (both faces read LUM while one of them
# was visibly Bob). Marginal top-1s like that are not evidence of a duplicate
# person — they fall to the WEAK paths instead of blocking the queue.
SWAP_MARGIN = 0.15

CHAR_RE = re.compile(r"\b(Bob|Lum)\b")
SPEAKER_RE = re.compile(r"^(BOB|LUM|AI VOICE)\s*:", re.M)

# --- outfit layer (IDEAS #3 aggressive line: "right face, wrong outfit") ---
# The face call above answers "is this the right person"; this layer asks "are
# they wearing the right thing" (Bob: black tee + silver chain, Lum: grey
# V-neck). One reference portrait per character is all the training set there
# is, so this is nearest-reference on a torso descriptor, not a learned
# classifier. It is a WEAK-only signal by design: lighting shifts a garment's
# color hard, so an outfit conflict must never block generation on its own.
MIN_OUTFIT_SIDE = 32
OUTFIT_AGREE = 0.75        # own template is reasonably close
OUTFIT_CONFLICT = 0.85     # the OTHER template is a strong match
OUTFIT_MARGIN = 0.15       # ...and clearly closer to the other than to own
OUTFIT_HUE_FLOOR = 100     # below this saturation, hue is noise


def fetch_models(dest: Path = MODELS, timeout: int = 120) -> list:
    """Download the two ONNX weights if missing. Returns status strings."""
    dest.mkdir(parents=True, exist_ok=True)
    out = []
    for name, url in MODEL_URLS.items():
        path = dest / name
        if path.exists() and path.stat().st_size > 1000:
            out.append(f"present {name} ({path.stat().st_size} bytes)")
            continue
        urllib.request.urlretrieve(url, path)
        out.append(f"fetched {name} ({path.stat().st_size} bytes)")
    return out


def load_models(det_path: Path = YUNET, rec_path: Path = SFACE):
    """Build (detector, recognizer). Raises FileNotFoundError with a fetch hint."""
    for p in (det_path, rec_path):
        if not p.exists() or p.stat().st_size < 1000:
            raise FileNotFoundError(
                f"model missing: {p} — run: python production/check_likeness.py --fetch-models"
            )
    # score_threshold keeps YuNet from emitting junk boxes on non-face frames.
    det = cv2.FaceDetectorYN_create(
        str(det_path), "", (320, 320), score_threshold=0.6, nms_threshold=0.3,
        top_k=5000,
    )
    rec = cv2.FaceRecognizerSF_create(str(rec_path), "")
    return det, rec


def is_principal_face(row) -> bool:
    """True when a YuNet row is large enough to be a character, not clutter."""
    w, h = float(row[2]), float(row[3])
    return w >= MIN_FACE_SIDE and h >= MIN_FACE_SIDE


def detect_faces(detector, bgr: np.ndarray) -> list:
    """YuNet detection rows (15 floats: box + 5 landmarks + score)."""
    if bgr is None or bgr.size == 0:
        return []
    h, w = bgr.shape[:2]
    detector.setInputSize((w, h))
    _, faces = detector.detect(bgr)
    if faces is None:
        return []
    return [np.asarray(f, dtype=np.float32).reshape(-1) for f in faces
            if is_principal_face(f)]


def embed_face(recognizer, bgr: np.ndarray, row: np.ndarray) -> np.ndarray | None:
    """L2-normalized SFace embedding for one YuNet row. feature() is unnormalized."""
    face = recognizer.alignCrop(bgr, row.reshape(1, -1))
    if face is None or getattr(face, "size", 0) == 0:
        return None
    emb = recognizer.feature(face)
    if emb is None:
        return None
    emb = np.asarray(emb, dtype=np.float32).reshape(-1)
    n = float(np.linalg.norm(emb))
    if n <= 0:
        return None
    return emb / n


def load_templates(recognizer, detector=None, bob_path: Path = REF_BOB,
                   lum_path: Path = REF_LUM) -> dict:
    """{'BOB': emb, 'LUM': emb} from the portrait refs of record."""
    if detector is None:
        detector, _ = load_models()
    out = {}
    for key, path in (("BOB", bob_path), ("LUM", lum_path)):
        img = cv2.imread(str(path))
        if img is None:
            raise FileNotFoundError(f"reference image unreadable: {path}")
        faces = detect_faces(detector, img)
        if not faces:
            raise ValueError(f"no face found in reference: {path}")
        # Portrait refs are single-subject; take the largest face.
        row = max(faces, key=lambda r: float(r[2]) * float(r[3]))
        emb = embed_face(recognizer, img, row)
        if emb is None:
            raise ValueError(f"could not embed reference: {path}")
        out[key] = emb
    return out


def sample_frames(clip: Path, positions=(0.2, 5.0, -0.2)) -> list:
    """BGR frames near start / mid / end. Mirrors qc_review's boundary grab
    without an ffmpeg spawn (VideoCapture is cheaper on a loaded box)."""
    cap = cv2.VideoCapture(str(clip))
    if not cap.isOpened():
        return []
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 24.0) or 24.0
    frames = []
    for spec in positions:
        if spec < 0:
            idx = max(0, total - 1)
        else:
            idx = int(spec * fps)
        if total > 0:
            idx = min(idx, total - 1)
        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, frame = cap.read()
        if ok and frame is not None:
            frames.append(frame)
    cap.release()
    return frames


def expected_characters(action: str, dialogue: str) -> set:
    """Who should be visible: names in the action + speakers in the dialogue.

    'AI VOICE' is a speaker but never a face, so it is excluded. Title cards
    (no action/dialogue names) return an empty set and are skipped.
    """
    text = f"{action or ''}\n{dialogue or ''}"
    chars = {m.group(1).upper() for m in CHAR_RE.finditer(text)}
    for m in SPEAKER_RE.finditer(dialogue or ""):
        sp = m.group(1)
        if sp != "AI VOICE":
            chars.add(sp)
    return chars


def classify_face(emb: np.ndarray, templates: dict) -> dict:
    """Nearest-reference call for one face. Never raises.

    Per-face output is MATCH_* / WEAK_* / UNKNOWN only. The "swap" call needs
    clip context (two faces that should be different people) and lives in
    aggregate_verdict, not here.
    """
    sims = {k: float(np.dot(emb, t)) for k, t in templates.items()}
    best = max(sims, key=sims.get) if sims else None
    best_sim = sims.get(best, -1.0) if best else -1.0

    if best_sim >= ACCEPT and best is not None:
        label = f"MATCH_{best}"
    elif best_sim >= WEAK:
        label = f"WEAK_{best}" if best else "UNKNOWN"
    else:
        label = "UNKNOWN"
    return {
        "label": label,
        "best": best,
        "best_sim": round(best_sim, 4),
        "sims": {k: round(v, 4) for k, v in sims.items()},
    }


def outfit_crop(bgr: np.ndarray, row: np.ndarray, strict: bool = True) -> np.ndarray | None:
    """Torso region below a YuNet face row. None when it cannot be trusted.

    Close-ups (a face filling the frame) leave no garment in view, and a
    crop that lost half its area to the frame edge is mostly background —
    in clip frames either means "skip rather than call it confidently".
    Curated reference portraits are `strict=False`: Robert picked those
    images to show the character, so a partially framed torso is still the
    ground truth and must not be discarded.
    """
    if bgr is None or getattr(bgr, "size", 0) == 0:
        return None
    h, w = bgr.shape[:2]
    fx, fy, fw, fh = (float(v) for v in row[:4])
    if strict and fh >= 0.45 * h:
        return None
    ix0, ix1 = int(fx - 0.6 * fw), int(fx + 1.6 * fw)
    iy0, iy1 = int(fy + 0.8 * fh), int(fy + 2.8 * fh)
    x0, y0 = max(0, ix0), max(0, iy0)
    x1, y1 = min(w, ix1), min(h, iy1)
    if x1 - x0 < MIN_OUTFIT_SIDE or y1 - y0 < MIN_OUTFIT_SIDE:
        return None
    if strict:
        # Faces near a bottom edge are the usual case: the torso falls off
        # frame and what remains is background rather than garment.
        intended = max(1, (ix1 - ix0) * (iy1 - iy0))
        if (x1 - x0) * (y1 - y0) < 0.5 * intended:
            return None
    return bgr[y0:y1, x0:x1]


def outfit_descriptor(crop: np.ndarray) -> np.ndarray | None:
    """L2-normalized outfit feature: coarse value histogram + colored-pixel hue.

    The axis that separates this cast's wardrobe is brightness — Bob's tee is
    black, Lum's is grey — and both garments are desaturated, so a fine hue
    histogram only adds noise: it piles both into one bin while calling a
    blue-lit black tee alien. The value histogram is coarse on purpose (4
    bins) so a garment keeps its bin across monitor-glow and lamp shifts.
    Hue is counted only where pixels are genuinely colored (S above a floor),
    which is where the koi sleeve or a wrong-colored shirt shows up.

    Honest limit: two garments in the same brightness family (black tee vs
    very dark navy) score as agreeing. This catches gross outfit errors, not
    subtle shade ones — and a missed subtlety is safer than a false alarm.
    """
    if crop is None or getattr(crop, "size", 0) == 0:
        return None
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    v_hist = cv2.calcHist([hsv], [2], None, [4], [0, 256])
    mask = (hsv[:, :, 1] > OUTFIT_HUE_FLOOR).astype(np.uint8)
    if mask.any():
        h_hist = cv2.calcHist([hsv], [0], mask, [8], [0, 180])
    else:
        h_hist = np.zeros((8, 1), dtype=np.float32)
    feat = np.concatenate([v_hist.flatten(), h_hist.flatten()]).astype(np.float32)
    n = float(np.linalg.norm(feat))
    if n <= 0:
        return None
    return feat / n


def load_outfit_templates(detector=None, bob_path: Path = REF_BOB,
                          lum_path: Path = REF_LUM) -> dict:
    """{'BOB': desc, 'LUM': desc} — torso descriptors from the portrait refs."""
    if detector is None:
        detector, _ = load_models()
    out = {}
    for key, path in (("BOB", bob_path), ("LUM", lum_path)):
        img = cv2.imread(str(path))
        if img is None:
            raise FileNotFoundError(f"reference image unreadable: {path}")
        faces = detect_faces(detector, img)
        if not faces:
            raise ValueError(f"no face found in reference: {path}")
        row = max(faces, key=lambda r: float(r[2]) * float(r[3]))
        desc = outfit_descriptor(outfit_crop(img, row, strict=False))
        if desc is None:
            raise ValueError(f"no outfit region in reference: {path}")
        out[key] = desc
    return out


def classify_outfit(desc, templates: dict, face_label: str) -> dict:
    """Outfit call for one face. Never raises.

    CONFLICT only when the nearest outfit template is the OTHER character,
    it is a strong match, and it beats this character's own template by a
    clear margin. Anything less is AGREE or UNKNOWN — a weak signal must not
    become a false alarm.
    """
    if desc is None or not templates:
        return {"label": "UNKNOWN", "best": None, "best_sim": -1.0, "sims": {}}
    sims = {k: float(np.dot(desc, t)) for k, t in templates.items()}
    best = max(sims, key=sims.get) if sims else None
    best_sim = sims.get(best, -1.0) if best else -1.0
    face_char = face_label.split("_", 1)[1] if "_" in face_label else None
    if not face_char or face_char not in sims:
        return {
            "label": "UNKNOWN", "best": best,
            "best_sim": round(best_sim, 4),
            "sims": {k: round(v, 4) for k, v in sims.items()},
        }
    own = sims.get(face_char, -1.0)
    others = {k: v for k, v in sims.items() if k != face_char}
    other_best = max(others.values()) if others else -1.0
    other_name = max(others, key=others.get) if others else None
    if other_best >= OUTFIT_CONFLICT and other_best - own >= OUTFIT_MARGIN:
        label = f"CONFLICT_{other_name}"
    elif own >= OUTFIT_AGREE:
        label = f"AGREE_{face_char}"
    else:
        label = "UNKNOWN"
    return {
        "label": label,
        "best": best,
        "best_sim": round(best_sim, 4),
        "sims": {k: round(v, 4) for k, v in sims.items()},
    }


def _call_margin(call: dict) -> float:
    """top-1 minus runner-up similarity — how confident the call is. 0 if unknown."""
    vals = sorted((call.get("sims") or {}).values(), reverse=True)
    return (vals[0] - vals[1]) if len(vals) >= 2 else 0.0


def aggregate_verdict(faces_out: list, expected: set, n_frames: int) -> tuple:
    """(verdict, reason) from per-face calls. Pure — unit-testable without media.

    Swap / wrong-likeness rule (the E1-01 lesson): when the shot expects BOTH
    people and one sampled FRAME holds >=2 faces that all matched the SAME
    character *confidently* (each call clears SWAP_MARGIN over the other ref),
    one of them is not the person the ref says they should be. That is a FAIL
    even though every individual face matched *somebody*.

    The check is per-frame on purpose: score_clip records `frame_index` on
    every call, and the same person seen in two sampled frames must not stack
    into a false swap (the same shape would otherwise block a clip that just
    never caught the second character). It is margin-gated for the same
    reason: two thin near-ties against the same ref are embedder wobble on
    generated faces, not a duplicate person — and that shape is ENFORCED to
    WEAK ("marginal duplicate") in ANY shot, so it always reaches a human and
    never lands OK, even when the shotlist under-parses the expected set.

    Grouping is (frame_index, label), not per frame: a thin same-character
    pair is suspicious even when a third face in the same frame reads the
    other character. A frame-purity gate would skip exactly that shape and
    let the duplicate land OK.

    Solo semantics: a CONFIDENT same-character double blocks only when the
    shot expects both people (the E1-01 lesson). In a solo shot the expected
    person is present and likeness-correct — a duplicate is a composition
    issue for qc_review, not a likeness one. Records without a frame_index
    are treated as one frame (the unit-test shape).
    """
    matched = {c["label"].split("_", 1)[1] for c in faces_out
               if c["label"].startswith("MATCH_")}
    saw_unknown = any(c["label"] == "UNKNOWN" for c in faces_out)
    saw_weak = any(c["label"].startswith("WEAK") for c in faces_out)
    exp = set(expected or ()) - {"AI VOICE"}

    if n_frames <= 0:
        return "FAIL", "no frames readable"
    if not faces_out:
        return "WEAK", "no faces detected in sampled frames"
    if saw_unknown:
        return "FAIL", "face matches neither Bob nor Lum (wrong likeness?)"
    marginal = None
    by_key = {}
    for c in faces_out:
        if c["label"].startswith("MATCH_"):
            key = (c.get("frame_index", 0), c["label"].split("_", 1)[1])
            by_key.setdefault(key, []).append(c)
    for (_, only), group in by_key.items():
        if len(group) < 2:
            continue
        if all(_call_margin(c) >= SWAP_MARGIN for c in group):
            if {"BOB", "LUM"} <= exp:
                return ("FAIL",
                        f"multiple faces in one frame all match {only} "
                        f"(swap / wrong likeness?)")
        elif marginal is None:
            marginal = (len(group), only)
    if marginal:
        n, only = marginal
        return ("WEAK",
                f"marginal duplicate: {n} faces in one frame all read {only} "
                f"on thin margins")
    missing = exp - matched
    if missing:
        return "WEAK", f"expected face(s) not matched: {', '.join(sorted(missing))}"
    for c in faces_out:
        outfit = c.get("outfit") or {}
        if (c["label"].startswith("MATCH_")
                and str(outfit.get("label", "")).startswith("CONFLICT")):
            who = c["label"].split("_", 1)[1]
            other = outfit["label"].split("_", 1)[1]
            return ("WEAK",
                    f"face/outfit disagree: face reads {who}, outfit nearest {other}")
    if saw_weak:
        return "WEAK", "one or more faces in the grey band"
    return "OK", f"matched {', '.join(sorted(matched)) or 'faces'}"


def score_clip(clip: Path, detector, recognizer, templates: dict,
               expected: set | None = None,
               outfit_templates: dict | None = None) -> dict:
    """Per-face, per-frame scores + a clip-level verdict."""
    frames = sample_frames(clip)
    faces_out = []
    matched = set()

    for i, frame in enumerate(frames):
        for row in detect_faces(detector, frame):
            emb = embed_face(recognizer, frame, row)
            if emb is None:
                continue
            call = classify_face(emb, templates)
            if outfit_templates:
                call["outfit"] = classify_outfit(
                    outfit_descriptor(outfit_crop(frame, row)),
                    outfit_templates, call["label"])
            call.update(frame_index=i, box=[int(v) for v in row[:4]])
            faces_out.append(call)
            if call["label"].startswith("MATCH_"):
                matched.add(call["label"].split("_", 1)[1])

    verdict, reason = aggregate_verdict(faces_out, expected or set(), len(frames))
    return {
        "clip": clip.name,
        "path": str(clip),
        "verdict": verdict,
        "reason": reason,
        "expected": sorted(expected or ()),
        "matched": sorted(matched),
        "n_faces": len(faces_out),
        "n_frames": len(frames),
        "faces": faces_out,
    }


def load_shotlist(episode: str, root: Path = EPS_ROOT) -> list:
    """shotlist.csv rows with expected characters attached."""
    sl = root / episode / "shotlist.csv"
    if not sl.exists():
        raise FileNotFoundError(f"shotlist unreadable: {sl}")
    rows = []
    with sl.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            exp = expected_characters(row.get("action", ""), row.get("dialogue", ""))
            rows.append({
                "clip_id": (row.get("clip_id") or "").strip(),
                "kind": (row.get("kind") or "").strip(),
                "expected": exp,
            })
    return rows


def run_episode(episode: str, clip_filter: str | None = None,
                root: Path = EPS_ROOT) -> dict:
    """Score every content clip (clips/*.mp4) in the episode."""
    det, rec = load_models()
    templates = load_templates(rec, det)
    try:
        outfit_templates = load_outfit_templates(det)
    except (FileNotFoundError, ValueError):
        outfit_templates = None
    sl = load_shotlist(episode, root)
    expected_by_id = {r["clip_id"]: r["expected"] for r in sl}

    clips = sorted((root / episode / "clips").glob("*.mp4"))
    if clip_filter:
        clips = [c for c in clips if c.stem == clip_filter]
    if not clips:
        raise FileNotFoundError(f"no clips under {root / episode / 'clips'}")

    rows = []
    for clip in clips:
        rows.append(score_clip(clip, det, rec, templates,
                               expected_by_id.get(clip.stem, set()),
                               outfit_templates))

    n_fail = sum(1 for r in rows if r["verdict"] == "FAIL")
    n_weak = sum(1 for r in rows if r["verdict"] == "WEAK")
    return {
        "episode": episode,
        "thresholds": {"accept": ACCEPT, "weak": WEAK},
        "templates": sorted(templates),
        "clips": rows,
        "summary": {
            "n": len(rows),
            "fail": n_fail,
            "weak": n_weak,
            "ok": len(rows) - n_fail - n_weak,
        },
    }


def main(argv: list | None = None) -> int:
    ap = argparse.ArgumentParser(description="Face-likeness guard against the Bob/Lum refs.")
    ap.add_argument("--episode", default="S1E1")
    ap.add_argument("--clip", help="score a single clip id (e.g. E1-01)")
    ap.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    ap.add_argument("--fetch-models", action="store_true",
                    help="download the YuNet/SFace ONNX weights into production/models/")
    args = ap.parse_args(argv)

    if args.fetch_models:
        for line in fetch_models():
            print(line)
        return 0

    try:
        report = run_episode(args.episode, args.clip)
    except (FileNotFoundError, ValueError) as exc:
        # ValueError = a ref face missing/unembeddable: an environment problem,
        # not a clip verdict. Exit 2 makes clip_qc skip, not block.
        print(f"environment blocked: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f"likeness {args.episode}  accept>={ACCEPT}  weak>={WEAK}")
        for r in report["clips"]:
            faces = ", ".join(
                f"{f['label']}({f['best_sim']})"
                + (f"/{f['outfit']['label']}" if f.get("outfit") else "")
                for f in r["faces"][:4]
            ) or "-"
            exp = ",".join(r["expected"]) or "-"
            print(f"  {r['verdict']:4} {r['clip']:10} exp={exp:8} {r['reason']}")
            print(f"       faces: {faces}")
        s = report["summary"]
        print(f"likeness: {s['ok']} OK, {s['weak']} WEAK, {s['fail']} FAIL / {s['n']}")

    return 1 if report["summary"]["fail"] else 0


if __name__ == "__main__":
    sys.exit(main())
