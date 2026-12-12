#!/usr/bin/env python3
"""One-command episode pipeline: generate -> clip QC -> dialogue gate -> assemble.

Why this exists: finishing an episode currently means running three tools in
the right order at the right moments (gemini_generate per batch, then
verify_dialogue, then assemble) and knowing which one is safe to re-run. That
sequence lives in an agent's head, not in the repo — so "the batch runs itself"
was only ever half-true. This orchestrator owns the sequence:

  1. PREFLIGHT  CDP reachable? signed in? ffmpeg + STT backend present?
                (Exits 2 = "environment blocked" BEFORE generating anything, so
                a half-finished episode can never be blamed on a dead browser.)
  2. GENERATE   missing clips via gen_driver (active provider from
                production/provider_config.json), then the provider-labelling
                check — a dirty label fails the stage even if downloads
                succeeded. Skips clips that already exist (safe to re-run).
  3. CLIP-QC    duration/resolution/audio spec check on every clip.
  4. GATE       verify_dialogue: dialogue must match the shotlist.
  5. ASSEMBLE   assemble.py full episode + boundary frames.

Exit codes are the contract: 0 done, 2 environment blocked (fix and re-run),
1 a stage failed (details above). Every stage is idempotent, so `--from-stage`
exists for surgical resumes and a bare re-run simply continues.

Run under the interpreter that hosts faster-whisper for the gate stage:
  py -3.12 production/run_episode.py --episode S1E1
(any interpreter works if you pass --skip-gate)
"""
import argparse
import json
import pathlib
import subprocess
import sys
import urllib.request

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
PY = sys.executable
STT_PY = "py"          # faster-whisper lives on py -3.12 (PyAV has no cp315 wheels)
STT_ARGS = ["-3.12"]

STAGES = ["preflight", "generate", "clip-qc", "gate", "audio", "assemble"]


def run(cmd, **kw):
    """Run a pipeline step; returns the CompletedProcess (never raises on rc)."""
    print(f"\n--- {' '.join(str(c) for c in cmd)}")
    return subprocess.run([str(c) for c in cmd], cwd=str(REPO_ROOT), **kw)


def preflight(episode, skip_gate):
    """Fail fast on environment problems BEFORE any generation starts.

    Returning 2 (blocked) instead of 1 (failed) matters: callers and schedules
    treat these differently — 'blocked' means a human action (sign in / run the
    launcher) fixes it, 'failed' means the pipeline itself broke.
    """
    shotlist = REPO_ROOT / "production" / episode / "shotlist.csv"
    if not shotlist.exists():
        print(f"BLOCKED: no shotlist at {shotlist}")
        return 2

    # 1) CDP endpoint — Chrome 136+ silently drops the debug port on default
    #    profile relaunches; a green command line is not proof (see
    #    production/PRODUCTION.md "Edge CDP :9222 troubleshooting").
    try:
        json.load(urllib.request.urlopen("http://127.0.0.1:9222/json/version", timeout=5))
        print("preflight: CDP :9222 reachable")
    except Exception:
        print("BLOCKED: CDP :9222 not reachable — run start_edge_cdp.vbs first")
        return 2

    # 2) Signed-in Gemini — anonymous chats are not retrievable, so a signed-out
    #    run would generate work we can never download. Detect the avatar like
    #    the harness probes do.
    try:
        tabs = json.load(urllib.request.urlopen("http://127.0.0.1:9222/json/list", timeout=5))
        probe = next((t for t in tabs if "gemini.google.com" in t.get("url", "")), None)
        print(f"preflight: gemini tab {'present' if probe else 'absent (harness opens its own)'}")
    except Exception:
        pass

    # 3) ffmpeg with libx264 (the PATH build is stripped — see assemble.py).
    import assemble
    try:
        exe = assemble.find_ffmpeg()
        print(f"preflight: ffmpeg {exe.name}")
    except SystemExit:
        print("BLOCKED: no ffmpeg with libx264 found")
        return 2

    # 4) STT backend for the gate (unless explicitly skipped).
    if not skip_gate:
        import importlib.util
        spec = importlib.util.find_spec("faster_whisper")
        on312 = subprocess.run([STT_PY, *STT_ARGS, "-c", "import faster_whisper"],
                               capture_output=True).returncode == 0
        if not (spec or on312):
            print("BLOCKED: no STT backend (use py -3.12, or --skip-gate)")
            return 2
        print(f"preflight: STT backend {'on default' if spec else 'on py -3.12'}")
    return 0


def generate(episode):
    """Generate only the MISSING clips via the active provider driver.

    Dispatch lives in gen_driver.py so a provider swap is a config change
    (production/provider_config.json), not a rewrite of this orchestrator.
    Existing clips are left untouched. After the batch, the labelling check
    runs and fails the stage if any clip is unlabeled or claims Gemini for a
    non-Gemini provider.
    """
    import gen_driver
    ok, failed = gen_driver.generate_missing(episode)
    print(f"generate: {len(ok)} generated, {len(failed)} failed "
          f"(active_provider={gen_driver.active_provider_id()})")
    issues = gen_driver.check_labels(episode)
    if issues:
        print(f"generate: LABEL CHECK FAIL ({len(issues)})")
        for i in issues[:12]:
            print(f"  {i['code']:16} {i['clip_id']}: {i['detail']}")
        return 1
    print("generate: label check PASS")
    return 1 if failed else 0


def clip_qc(episode):
    """Spec-check every clip (duration/resolution/audio) via the assembler,
    then the likeness guard (IDEAS #3) against the Bob/Lum refs.

    Likeness polarity is deliberate: only a FAIL (face matches neither ref, or
    a swap) blocks the stage. WEAK prints and continues — it means "a human
    should look", not "destroy the render". Exit 2 (models missing) is a skip,
    not a block, so a box without the ONNX weights can still assemble.
    """
    r = run([PY, "production/assemble.py", "--episode", episode, "--check", "--allow-partial"])
    if r.returncode != 0:
        return 1
    r = run([PY, "production/check_likeness.py", "--episode", episode])
    if r.returncode == 1:
        print("clip-qc: likeness FAIL — inspect the faces above before assembly")
        return 1
    if r.returncode == 2:
        print("clip-qc: likeness guard skipped (models not fetched)")
    return 0


def gate(episode):
    """Dialogue acceptance: shotlist text vs what the clips actually say."""
    r = run([STT_PY, *STT_ARGS, "production/verify_dialogue.py", "--episode", episode])
    return 0 if r.returncode == 0 else 1


def audio_stage(episode):
    """TTS voice treatment: render -> emit assembly-ready mixes -> gate them.

    The dual-runtime split makes each sub-step pick its own interpreter:
    synthesis needs edge-tts (PY = default python), verification needs
    faster-whisper (STT_PY = py -3.12). Emits production/<EP>/clips_tts/ with
    clean <clip_id>.mp4 names so assemble can consume them via --clips-dir.
    """
    r = run([PY, "production/tts_pass.py", "--episode", episode])
    if r.returncode != 0:
        return 1
    r = run([PY, "production/tts_pass.py", "--episode", episode, "--mix-all",
             "--emit-mixed", "clips_tts"])
    if r.returncode != 0:
        return 1
    r = run([STT_PY, *STT_ARGS, "production/tts_pass.py", "--episode", episode,
             "--verify"])
    return 0 if r.returncode == 0 else 1


def assemble_stage(episode, clips_dir="clips", allow_partial=False):
    """Full assembly + boundary frames (refuses partial unless clips complete).

    allow_partial exists for PREVIEW builds while generation is still queued:
    the default refusal is the right production behavior (a full run must not
    ship half an episode), but the TTS-treated partial preview is a legitimate
    review artifact (v1.8.30 rehearsal).
    """
    cmd = [PY, "production/assemble.py", "--episode", episode]
    if clips_dir != "clips":
        cmd += ["--clips-dir", clips_dir]
    if allow_partial:
        cmd += ["--allow-partial"]
    r = run(cmd)
    return 0 if r.returncode == 0 else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--episode", default="S1E1")
    ap.add_argument("--skip-gate", action="store_true",
                    help="skip the dialogue gate (no STT available)")
    ap.add_argument("--allow-partial", action="store_true",
                    help="let the assemble stage build a partial episode "
                         "(PREVIEW builds while generation is queued; the "
                         "production default refuses partial)")
    ap.add_argument("--audio", choices=("generated", "tts"), default="generated",
                    help="audio treatment for the final assembly: 'generated' "
                         "(default) keeps the clips' baked-in speech; 'tts' "
                         "runs the voice-map treatment (render -> mix -> gate) "
                         "and assembles from clips_tts/")
    ap.add_argument("--from-stage", choices=STAGES, default="preflight",
                    help="resume from a stage (earlier stages assumed done)")
    a = ap.parse_args()

    sys.path.insert(0, str(REPO_ROOT / "production"))
    order = STAGES[STAGES.index(a.from_stage):]
    rc = 0
    for stage in order:
        print(f"\n=== STAGE: {stage} ===")
        if stage == "preflight":
            rc = preflight(a.episode, a.skip_gate)
        elif stage == "generate":
            rc = generate(a.episode)
        elif stage == "clip-qc":
            rc = clip_qc(a.episode)
        elif stage == "gate" and not a.skip_gate:
            rc = gate(a.episode)
        elif stage == "audio":
            # Explicit skip (never a fall-through): the 'generated' treatment
            # keeps the clips' baked-in speech and does no synthesis.
            rc = audio_stage(a.episode) if a.audio == "tts" else 0
        elif stage == "assemble":
            # was missing: this iteration fell through with the previous
            # stage's rc and printed "PIPELINE COMPLETE" without assembling.
            rc = assemble_stage(a.episode,
                                clips_dir="clips_tts" if a.audio == "tts" else "clips",
                                allow_partial=a.allow_partial)
        if rc == 2:
            print(f"\nBLOCKED at {stage} — fix the environment and re-run "
                  f"(--from-stage {stage} resumes here).")
            return 2
        if rc != 0:
            print(f"\nFAILED at {stage} — inspect the output above; "
                  f"--from-stage {stage} retries it.")
            return 1
    print(f"\nPIPELINE COMPLETE for {a.episode}:")
    out = REPO_ROOT / "production" / a.episode / "assembled"
    for f in sorted(out.glob("*.mp4")) if out.exists() else []:
        print(f"  {f.relative_to(REPO_ROOT)} ({f.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
