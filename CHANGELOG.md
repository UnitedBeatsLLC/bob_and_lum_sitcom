# CHANGELOG: Bob & Lum Sitcom

All notable changes to this project are documented in this file.
Version format adheres to Semantic Versioning as defined in `VERSION.md`.

## [1.8.39] - 2026-12-13
### Docs — ROADMAP blocker framing corrected + DEPLOY.md unlock note (verification-pass finding)
- `ROADMAP.md` Phase 4 had one actively misleading status line and three
  smaller stale claims:
  - **The misleading one:** the 2026-12-08 status said the remaining blocker
    was "Edge CDP `:9222` is down (one double-click of `start_edge_cdp.vbs`)
    and a signed-in gemini.google.com session" — wrong, and the expensive
    kind of wrong: it frames the unlock as a double-click away. Gemini
    rejects video generation at the provider layer regardless of CDP state
    (verified v1.8.16). Corrected.
  - "Suite 91+ tests" → corrected to 274 (v1.8.38).
  - "Nothing in this phase has started" sat directly under a run of shipped
    `[x]` items — leftover text, replaced.
  - The unchecked "synchronize synthetic voice tracks with generated video
    shots" bullet is shipped work (v1.8.22-1.8.28 `tts_pass.py` +
    `run_episode.py --audio tts`); marked `[x]`.
- `DEPLOY.md`: added a note that CDP reachability + Gemini sign-in makes
  PREFLIGHT pass but is **not** the generation unlock, pointing at the real
  one (entitlement or an approved fallback provider).
- No code changes.

## [1.8.38] - 2026-12-13
### Docs — IDEAS.md status honesty (verification-pass finding)
- IDEAS #4 (Best-of-N takes), #6 (TTS voice ladder), and #7 (Rust/Go core
  port) had no status line, so they read as equally actionable as the eight
  shipped items. Added honest status blocks: #4 is downstream of the
  generation unlock (needs takes to rank), #6 is partial (the WER report is
  shipped as `bench_whisper.py`; the voice-cloning halves wait on Robert's
  provider/voice pick), #7 is speculative and low priority (no external
  contributors yet). No code changes.
- Verification addendum from the same pass: `run_episode.py --from-stage
  preflight` correctly reports BLOCKED with **exit 2** (environment-blocked)
  when Edge CDP `:9222` is down — matching the documented exit contract.

## [1.8.37] - 2026-12-12
### Docs — README tool table completed (verification-pass finding)
- The "Production & QA tooling" table listed 9 tools while `production/`
  ships 15 scripts. Added the five missing rows (`gemini_generate.py`,
  `verify_dialogue.py`, `tts_pass.py`, `voice_lab.py`, `assemble.py`) and
  resequenced the table into pipeline order (generation -> custody ->
  likeness/QC -> dialogue gate -> audio -> assembly -> animatic -> bench ->
  QA). Header version bumped (was stale at v1.8.20). No code changes.
  Row text cross-checked against each script's actual CLI; the
  `verify_dialogue.py` row was corrected after review to drop a
  `--verify` flag that belongs to `tts_pass.py`, not to it.

## [1.8.36] - 2026-12-12
### Tools — `production/check_likeness.py`: swap rule made trustworthy (council gate)
- **The swap FAIL is now per-frame and margin-gated.** Two council-review
  findings and one live catch, all in `aggregate_verdict`:
  - *Cross-frame stacking (review objection):* the rule counted face records
    across all sampled frames, so the same person seen twice with the other
    character unmatched produced a blocking "multiple faces all match BOB
    (swap)" FAIL instead of the spec'd WEAK. It now groups by `frame_index`.
  - *Embedder wobble (live E1-04):* one frame showed two faces whose LUM calls
    beat BOB by only 0.08–0.11 while one of them was visibly Bob — a correct
    clip that the per-frame rule alone would have blocked. The FAIL now
    requires every same-character match in the frame to clear
    `SWAP_MARGIN=0.15` over the other ref. A same-character pair that fails
    that bar is **enforced to WEAK** with a `marginal duplicate` reason in
    any shot — expected set, grey band, and outfit rules cannot lift it to
    OK. The pair check groups by `(frame_index, label)`, not by frame: a
    thin duplicate is suspicious even when a third face in the same frame
    reads the other character, and a frame-purity gate would skip exactly
    that shape (council objection 4). A *confident* pair still blocks only
    when the shot expects both people (the E1-01 lesson); in a solo shot a
    confident double is likeness-correct and duplication belongs to
    qc_review's composition pass. Tests pin the swap suppression, the WEAK
    floor in two-person, solo, and mixed-label frames, and the gate
    counterexamples.
  - Result on live S1E1: unchanged 7 OK / 3 WEAK / 0 FAIL, with the two
    stacking tests pinning the behaviour.
- **Exit contract (review objection 3):** an unusable reference face
  (`ValueError` from `load_templates`) now exits 2 ("environment blocked",
  clip_qc skips) instead of escaping as a traceback exit 1 that clip_qc
  misreads as a likeness FAIL and blocks.
- **Test hygiene:** `test_fetch_models_flag_is_zero` is patched to never
  trigger a live ~37 MB download when the ONNX weights are absent.

## [1.8.35] - 2026-12-12
### Tools — `production/check_likeness.py`: outfit layer (IDEAS #3 aggressive line)
- **"Right face, wrong outfit" now has a signal.** Each matched face gets a torso crop (the region below the face box) compared against per-character outfit templates built from the same portrait refs. The wardrobe axis is brightness — Bob's tee is black, Lum's is grey, and both are desaturated — so the descriptor is a **coarse 4-bin value histogram plus a hue histogram that only counts genuinely colored pixels** (S above a floor). A fine hue histogram was tried first and was wrong: it piled both tees into one bin while calling a blue-lit black tee alien. Honest limit: two garments in the same brightness family (black tee vs very dark navy) score as agreeing — this catches gross outfit errors, not subtle shade ones.
- **WEAK-only by design.** An outfit conflict downgrades an otherwise-OK clip to WEAK ("face/outfit disagree"); it never FAILs and never blocks CLIP-QC. Garment color shifts hard under the clips' monitor glow, and a weak signal must not stop the queue. The disagreement wording is deliberate — the frame where it fires on E1-08 has the *face call* flipping across frames while the outfit stays put, so the outfit layer is often catching a face mis-call rather than a costume error. Either way a human looks.
- **Trust gates for clip frames, relaxed for curated refs.** Close-ups (face filling the frame) and crops that lost half their area to a frame edge are skipped — what remains is background, not garment. Reference portraits pass `strict=False`: Robert picked those images to show the character, and Lum's ref sits at area ratio 0.49 (a hair under the clip cutoff) with 596x384px of grey V-neck still to describe.
- Live S1E1 pass (the real validation): face verdicts unchanged at **7 OK / 3 WEAK / 0 FAIL**. The outfit conflict fires on exactly the two clips already in the human-look bucket — **E1-01** (the known wrong-Lum render) and **E1-08** — with **zero false alarms on the 7 clean clips**. Close-ups degrade to UNKNOWN rather than guessing.
- Tests: `tests/test_check_likeness.py` **25 -> 46** (outfit crop geometry incl. close-up / bottom-edge / truncation / curated-ref paths, descriptor separations on synthetic garments incl. the glow case, classify_outfit's conflict-requires-strength-and-margin rule, and the aggregate polarity that outfit never overrides a FAIL and absent outfit info is ignored). `tests/test_run_episode.py` 13 still green.

## [1.8.34] - 2026-12-10
### Tools — `production/check_likeness.py`: automatic likeness guard (IDEAS #3)
- **The E1-01 lesson now has a machine signal.** OpenCV YuNet (detect) + SFace (embed) score each clip's boundary frames against the Bob/Lum portrait refs of record (`refs/actual-bob-portrait.jpg`, `refs/actual-lum-front.jpg`). Per face: MATCH / WEAK / UNKNOWN via cosine distance. Per clip: **FAIL** when a face matches neither ref (the wrong-likeness failure mode) or when >=2 faces in a both-expected shot all resolve to the same character (swap); **WEAK** when someone is in the grey band or an expected face is missing — that means "human should look", not "destroy the render".
- **Wired into `run_episode`'s CLIP-QC stage** with deliberate polarity: only FAIL blocks the stage; WEAK prints and continues; exit 2 (ONNX weights missing) is a skip, not a block. `qc_review`'s human contact sheet stays as the fast second look.
- Live S1E1 pass (the real validation): **7 OK / 3 WEAK / 0 FAIL / 10 clips**. E1-01 — the clip history already flags as a wrong Lum likeness — lands WEAK on grey-band identity, exactly the "look at this" bucket. E1-04 and E1-08 also WEAK (near-threshold faces / missing expected match).
- **Live-caught bug, pinned:** YuNet emitted a 24x29px "face" on E1-07 clutter (score -0.03) which failed the clip while the two real faces matched at 0.55/0.77. Fixed with a principal-face floor (`MIN_FACE_SIDE=40`); E1-07 is now OK. Never let a tiny detection drive a gate verdict.
- Thresholds are set for the generated-vs-real domain gap (accept 0.30 / weak 0.18 vs the OpenCV zoo's LFW-ish 0.363). Retune if a known-good/known-bad clip lands in the wrong bucket. Weights (~37 MB) are gitignored under `production/models/`; fetch with `--fetch-models`.
- Honest scope restated: this is a nearest-reference distance check, not a human likeness verdict and not an identity claim. The outfit/crop classifier ("right face, wrong outfit") remains open (IDEAS #3 aggressive line).
### Tests
- `tests/test_check_likeness.py` (25): expected-character parsing (action names + dialogue speakers, AI VOICE is never a face), classify_face bands on synthetic orthogonal embeddings, aggregate_verdict polarity (no-frames FAIL, no-faces WEAK, UNKNOWN FAIL, two-faces-one-character FAIL, missing-expected WEAK, all-matched OK), principal-face size floor, model path/fetch/load contracts, and the exit-code contract clip_qc keys off (runpy `func.__globals__` patching per the v1.8.21 gotcha).
- `tests/test_run_episode.py` (13) still green — clip_qc keeps its stage contract and only gains the likeness sub-step.
### Session notes
- Fleet cycle 1 deep catch-up confirmed HANDOFF's Pi-lane note: after ~02:42Z on 2026-12-10 the hourly directive bumps produced 429 quota-exhausted empty stubs; the last real Pi work was portfolio (AngelAgent/UnitedBeats), not sitcom. Generation remains **BLOCKED-ON-ROBERT** (Gemini video entitlement / provider decision); the 22-clip queue, E1-01 re-render, and full assembly all wait on that. Creative calls unchanged (animatic pacing, BOB/LUM voice pick, caption wording).
- No direction pivot. Push withheld per fleet standing holds (local commit only).

## [1.8.33] - 2026-12-10
### Tools — `production/clip_custody.py`: watched-folder ingest (IDEAS 2026-12-07 #6)
- **The downloads gate is closed at the tooling layer too.** Every generation path (Gemini CDP download, a fallback provider, a human drag-drop) lands an mp4 outside the repo — classically Robert's Downloads. Assembly only trusts `production/<EP>/clips/<clip_id>.mp4`, so every recovery so far has been a manual copy. `clip_custody.py` is the custody chain: match a dropped file to a shotlist clip id, verify it against the shotlist specs, hash it, and file it into `clips/` with a provider sidecar. One command, no guessing.
- **Hard rules encoded in the tool (and pinned by tests):** a file is never invented into a clip id (name must match the shotlist, or the operator passes `--as`); zero-byte / unplayable / wrong-resolution files are REFUSED; an existing clip is never overwritten by default (a different hash on the same clip id is a hard stop — the E1-01 wrong-Lum lesson: backup, don't clobber); provider labelling goes through `gen_driver.write_clip_meta`, so no sidecar is invented from a filename.
- Name matching is conservative on purpose: word-boundary regex, longest id wins (`E1-1` cannot steal `E1-11`), and UUID soup matches nothing and needs `--as E1-xx --file PATH`. Spec checks: 1280x720 required (FAIL if wrong); duration vs shotlist WARN if Δ>2s, FAIL if Δ>30s (softer than assemble's 0.25s — `assemble --check` stays the strict gate).
- `--force` on a hash conflict backs the existing clip up to `*.pre-custody.bak` before replacing it. Provider source is `--provider`, else a classifiable shotlist `generator` cell, else the sidecar is left UNLABELED with a `gen_driver.py --record` hint — never guessed from the filename.
- CLI: `--scan` (plan only), `--scan --ingest` (verify + file matches), `--as CLIP --file PATH` (force-map one file), `--watch --interval N` (poll the watched folder). Title cards land at `production/<EP>/title-card.mp4` via `gen_driver.clip_file`, not under `clips/`.
### Tests
- `tests/test_clip_custody.py` (38): `match_clip_id` (longest-wins, UUID no-match, alnum boundary), `probe_media` verdict shapes with a fake runner (missing/zero-byte, ffprobe rc, non-JSON, no-video, unparseable duration, ±audio), `classify_file` actions (unmatched / reject / ingest / conflict / already-present / title-card dst), `ingest_one` no-clobber + force-backup + sidecar-never-invents-provider, scan/format edges.
- Full suite: **219 passed** (181 prior + 38 new).
### Session notes
- Dual-agent QA re-run green: `qa_routes.py` 40 PASS / 0 FAIL / 3 SKIP, `qa_cdp_sweep.py` 8/8 sections + 12/12 in-page routes, 0 console findings (2 WARN = deliberate 404 probe). `gen_driver.py --check` still **PASS, 12/12 labelled**.
- No direction pivot — Muse.ai consensus skipped. Robert's four creative gates (provider path, animatic pacing, voice pick, caption wording) unchanged.

## [1.8.32] - 2026-12-10
### Tools — `production/gen_driver.py`: provider-agnostic generation + machine-checked labelling
- **A provider swap is now a config change.** `production/provider_config.json` holds `active_provider` (default `gemini-video`); `gen_driver.py` dispatches missing clips through a named driver (`GeminiDriver` wraps `gemini_generate.py` today; `kling` / `muse-video` are registered for labelling so their clips can be audited before a driver exists). `run_episode.py`'s GENERATE stage owns this dispatch and no longer hard-codes the Gemini CLI.
- **"Never label non-Gemini output as Gemini" is machine-checked, not remembered.** Every present clip carries a sidecar at `production/<EP>/clips_meta/<id>.json` recording the true `provider_id`. `write_clip_meta` **refuses** a Gemini/Veo claim in the label or note when `claims_gemini` is False. `--check` audits the whole tree: UNLABELED / UNKNOWN_PROVIDER / MISLABEL / DISAGREE / STALE_META, and fails `run_episode`'s GENERATE stage on any issue.
- Shotlist `generator` cells are classified by keyword (`gemini`/`veo`, `muse`, `kling`, `ffmpeg`/`local`) and must agree with the sidecar when non-empty. Empty cells do **not** invent a provider: `--backfill` writes only classifiable rows; the rest need `--record`.
- Title-card path truth: `E1-00`/`E2-00` live at `production/<EP>/title-card.mp4`, not under `clips/`. `clip_file()` matches assemble/animatic/qc so title cards are labelled instead of looking permanently missing.
- Live tree after backfill: **12/12 labelled, `--check` PASS** — 10 Gemini (E1-01..E1-10; E1-04..E1-10 `--record`ed from the PRODUCTION.md Gemini-chat recovery note, since their shotlist `generator` cells were blank) + 2 ffmpeg-local title cards. Queue unchanged: 22 missing non-title clips.
- CLI: `--check` / `--backfill` / `--record` / `--generate` / `--inventory`.
### Tests
- `tests/test_gen_driver.py` (22): generator-cell classifier, provider registry + config hard-stops, write-time refusal of a Gemini claim on Muse/Kling, audit codes (unlabeled / shotlist-Gemini-on-Muse / stale meta / title-card-as-inference), backfill never invents a provider, driverless providers refuse generation, `generate_missing` skips present clips and title cards.
- `tests/test_run_episode.py`: GENERATE contract rewritten to the driver (dispatch + label-gate fail + driver-failure fail). The old "spawn exactly the missing clip" test moved into `test_gen_driver` where the inventory actually lives.
- Full suite: **181 passed** (158 prior + 22 new, 2 rewritten in place).
### Session notes
- Dual-agent QA re-run green on the live dashboard: `qa_routes.py` 40 PASS / 0 FAIL / 3 SKIP, `qa_cdp_sweep.py` 8/8 sections + 12/12 in-page routes, 0 console findings (2 WARN = deliberate 404 probe).
- Unblocked repo work, not a technical pivot — Muse.ai consensus skipped again (no direction call to make). Robert's four creative gates (provider path, animatic pacing, voice pick, caption wording) are unchanged.

## [1.8.31] - 2026-12-10
### Tools — `production/animatic.py`: pacing review BEFORE generation quota (IDEAS #5)
- Storyboard animatic from what already exists: shotlist order, mid-frames of rendered clips (or cycled reference photos labelled `PENDING generation`), and the staged TTS dialogue tracks. Ken Burns stills at 1280x720@24, every segment normalized to stereo AAC so concat cannot choke on mixed stream shapes.
- **Live builds:** `production/S1E1/assembled/S1E1_animatic.mp4` (206.54s, 19/19 segments) and `production/S1E2/assembled/S1E2_animatic.mp4` (158.29s, 15/15). Missing clips are honest about their state — stills say PENDING, the report table marks them. Audio source is always named (`staged-tts` / `silence` / `scratch-tts`); scratch TTS is optional (`--no-render`) and never overwrites the gated `audio/` tracks.
- Same duration story as v1.8.30, now visible as watchable pacing: TTS-treated segments that run long (E1-08 12.17s, E1-09 14.82s, E1-10 13.22s, plus several S1E2 beats) stretch their animatic segment instead of being truncated — speech integrity wins, and the table names every over-run.
- CLI: `--check` plans offline (no ffmpeg, no TTS); `--no-render` refuses synthesis. Report is the same table format as the QC tools.
- `production/*/animatic_work/` is scratch (gitignored); the animatic MP4s are tracked like the other assemblies.
### Tests
- `tests/test_animatic.py` (20): shotlist load + title-card inclusion + garbage-duration fallback; still priority (clip-frame > ref > slate) and ref cycling; duration band/extension contract; kenburns/concat/label command shapes (incl. colon escaping for drawtext); plan pending flags; report format; check-mode offline.
- Full suite: **158 passed**.
### Session notes (catch-up 2026-12-10)
- Edge CDP `:9222` live (Edg/158); dashboard was down and was restarted on `:8765` (v1.8.30). Local dual-agent QA re-run green: `qa_routes.py` 40 PASS / 0 FAIL / 3 SKIP-by-design, `qa_cdp_sweep.py` 8/8 sections + 12/12 in-page routes, 0 console findings (2 WARN = the deliberate 404 probe). `gen_queue.py` inventory reconfirmed: **22 missing non-title clips** (E1-11..E1-18 + E2-01..E2-14).
- Pi session (`01a25305…`, last real work 2026-12-10 ~02:42Z) reported **Muse.ai signed in** (UnitedBeats workspace) and dispatched a unitedbeats internal-browser audit; that audit thread's tab was later reassigned (`localhost:64033/matters`) and Muse SPA stopped hydrating fresh tabs. That lane is portfolio/unitedbeats work, not this repo — recorded only so a successor does not re-discover it. Muse.ai consensus for *this* repo is still optional (no technical pivot pending); the four steering questions remain Robert's.

## [1.8.30] - 2026-12-08
### Rehearsal — the v1.8.28 audio wiring validated end-to-end (and what it surfaced)
- Live run of `run_episode.py --episode S1E1 --audio tts --from-stage audio` exercised the full new path: render → mix → emit `clips_tts/` → verify (17/17 tracks PASS the gate) → assemble. **Deliverable: `production/S1E1/assembled/S1E1_partial_E1-00-E1-10-clips_tts.mp4` (103s) — the TTS-treated episode preview**, sitting beside the generated-speech build. Both treatments now coexist because of a naming fix below.
- **Assemble output names now carry the audio treatment** (`..._E1-00-E1-10-clips_tts.mp4` vs `..._E1-00-E1-10.mp4`): without the suffix a tts run and a generated run clobbered each other (caught during rehearsal planning; the generated-speech partial is backed up under `assembled_backup/`).
- **New `run_episode --allow-partial`** threads to the assemble stage. The production default still refuses partial episodes (correct: a full run must not ship half an episode); this flag exists for preview builds while generation is queued.
- **QC data from the rehearsal (real, run this session)**: three TTS-treated segments run LONGER than the 10s clip contract — E1-08 11.77s (5 lines), E1-09 14.42s (4 lines), E1-10 12.82s (4 lines). Root cause: edge-tts pacing + inter-line gaps exceed the baked-in delivery's fit. Deliberately NOT truncated — speech integrity beats a strict duration; the QC names every over-run so they stay visible. Remedies (editorial, Robert's pick): a faster rate in `voice_map.json`, fewer/shorter gaps in `tts_pass.LINE_GAP_S`, or accept longer segments (the concat tolerates them; only the duration contract notices).
- Test fix: the `assemble_stage` fake grew the `allow_partial` kwarg (a stale test caught it — the pattern holds).
- 138/138 tests pass. Sign-in gates (Gemini entitlement, Muse.ai) probed again this cycle: unchanged.

## [1.8.29] - 2026-12-08
### Docs — governance files synced to the v1.8.x reality
- `ROADMAP.md` Phase 4: the audio line claimed audio synthesis "follows generation" — stale. The audio layer is COMPLETE AHEAD OF GENERATION (voice lab, 70 staged dialogue lines, 30/30 gate-passed tracks, explicit mix policy, orchestrator wiring). Remaining on that line: Robert's voice pick + the generation-gated S1E2 production pass.
- `MEMORY.md`: new "Production Pipeline Architecture" section capturing the v1.8.x arc's durable traits for every future session: the six-stage orchestrator contract and exit codes, the permanent dual-runtime split (edge-tts vs faster-whisper), the "clips carry baked-in speech" fact (with the double-dialogue lesson), the fail-visible batch discipline, the runpy `__globals__` test convention, and the shotlist-as-source-of-truth rule.
- Diagnostics note: the LSP server for tts_pass.py is push-only/silent-on-clean (cannot confirm clean either way); pyflakes + the 138-test suite are the working verification.

## [1.8.28] - 2026-12-08
### Pipeline — the audio layer is wired into the orchestrator (the unlock moment is one command)
- `run_episode.py` gains an **`audio` stage** (between gate and assemble) and an **`--audio {generated,tts}`** flag. Default `generated` keeps the clips' baked-in speech and skips synthesis entirely (behavior identical to v1.8.27). `tts` runs the full voice-map treatment: render (edge-tts on the default python) -> mix -> emit assembly-ready clips -> gate them (faster-whisper on py -3.12) — each sub-step on the runtime that owns it.
- `tts_pass.py --emit-mixed clips_tts`: mix-all now writes clean `<clip_id>.mp4` names for the assembler (preview `demo/<clip>_mixed.mp4` naming stays for the human-review path).
- `assemble.py --clips-dir` (default `clips`): assembly can consume `clips_tts/` under the tts treatment. `load_plan` also takes an `ep_dir` override (test seam; default path behavior unchanged).
- Full command story when generation unlocks: `gen_queue.py --run`, then `run_episode.py --episode S1E1 --audio tts` (or leave `generated` and keep the verified baked-in speech) — Robert's voice pick and treatment choice are now FLAG decisions, not code changes.
### Tests
- run_episode stage contract updated to the documented six stages; new pins: generated-audio skips the audio stage explicitly (no fall-through), tts routes assembly to clips_tts/ (and generated to clips/), resume order includes audio under tts. tts_pass: emit_dir clean-name contract. assemble: clips_dir threading + ep_dir seam. 35 tests across the two touched suites.
- Full suite: **138 passed**.

## [1.8.27] - 2026-12-08
### QA — the staged TTS audio now faces the production dialogue gate
- New `tts_pass.py --verify` (READ-ONLY): scores every staged `audio/<clip>.wav` against its shotlist dialogue with verify_dialogue's OWN normalize/score/backend (path-loaded — one scoring implementation in the repo). A garbled edge-tts line fails here, not at final review.
- Live sweep: **S1E1 17/17 PASS** (scores 0.947-1.0) and **S1E2 13/13 PASS** (0.917-1.0) — all 30 staged tracks clear the gate the generated clips must pass.
### Bug the first live --verify run caught (pinned)
- `--verify` re-rendered first and failed 43/43 lines on py -3.12: the DUAL-RUNTIME split is real — faster-whisper lives on py -3.12, edge-tts on the default Python, and no single runtime does both. Verify/mix are now read-only modes (only a bare run synthesizes), and the help text names the runtime matrix. The tracks survived the bad run only because a failed render skips rebuilding (the v1.8.23 protection earning its keep).
### Tests
- `tests/test_tts_pass.py` +4 (22 total): verify PASS/FAIL/track-missing rows, backend error tolerance, multi-speaker expected text, and the mode-semantics pin (verify never synthesizes).
- Full suite: **134 passed**.

## [1.8.26] - 2026-12-08
### FIX (self-caught, measured) — demo mixes had DOUBLE DIALOGUE
- Root cause: the generated clips ALREADY carry spoken dialogue (the STT bench recognized 184/184 tokens from their own audio — generation prompts bake in "characters speak the dialogue exactly as written"), and v1.8.22's `demo_mix` overlaid the TTS track on top. Measured proof: the E1-03 demo mix transcribed "This is my dinner. **This is my dinner.** That's a crime."
- Fix: mix policy is now explicit (`mix_command`, pure + tested). **`replace` (new default)**: audio = the TTS track only — the chosen-voice treatment Robert's pick feeds. **`overlay`**: the old duck-and-stack, kept as an explicit option for repair accents, with the doubling documented in its help text. `--mix-mode` on the CLI.
- Re-verified by STT after the fix: the E1-03 mix now transcribes "This is my dinner. That's a crime." exactly once. All 9 S1E1 mixes regenerated.
- Record correction: the v1.8.23/1.8.24 notes called the demo mixes "watchable with dialogue" — they were double-dialogue. The mixes in `production/S1E1/demo/` are fixed as of this release.
### Tests
- `tests/test_tts_pass.py` +3 (18 total): mix-command contract per mode (replace maps only the TTS track; overlay keeps the ducked mix; unknown mode raises loudly).
- Full suite: **127+3 passed**.

## [1.8.25] - 2026-12-08
### Safety staging — E1-01 re-render backup is pre-staged
- `production/S1E1/clips_backup/E1-01_original_wrong-lum-2026-12-08.mp4` (4.9MB) copied BEFORE the future re-render, so the one command the unlock moment needs cannot lose the original. Placed deliberately outside `clips/`: qc_review's integrity glob and assemble's concat scans only see `clips/`, so the backup can never be mistaken for a real clip.
- pi-lens flagged a "typo in a comment" in `tests/test_tts_pass.py`; a targeted sweep (30+ common misspellings, doubled words, full comment read) found nothing — recorded as a probable false positive rather than inventing a change.
- Repo hygiene verified: local `main` only (remote archive/backup/jules branches remain the previously-triaged stale set with zero unique commits), tree clean.

## [1.8.24] - 2026-12-08
### Audio — the whole series' dialogue is staged
- S1E2 dialogue pass: **27/27 lines rendered** (13 dialogue clips, BOB + LUM only — no voice-map gaps) into `production/S1E2/audio/`. `--mix-all` on S1E2 correctly reports **13 clip-pending**: every E2 clip awaits generation with its dialogue done and waiting.
- Series total staged: 70 dialogue lines (S1E1 43 + S1E2 27). When generation unlocks, both episodes drop straight into `tts_pass.py --mix-all` with zero synthesis left to do (unless Robert's voice pick triggers one re-render).
- Full suite: **127 passed**.

## [1.8.23] - 2026-12-08
### Tools — `tts_pass.py --mix-all`: the first watchable dialogue pass
- Every clip with BOTH a rendered clip and a dialogue track now gets a mixed version (`<clip>_mixed.mp4` in `production/<EP>/demo/`, clips/ untouched). S1E1 live: **9 mixed (E1-02..E1-10), 8 clip-pending (E1-11..E1-18)** — pending clips have their dialogue done and waiting for generation. Pairing is explicit and fail-visible: mixed / clip-pending / track-missing / per-clip error rows.
- `--mix-all` is deliberately MIX-ONLY (no synthesis): a flaky re-render could rebuild a good track silently missing a line. Render once (no flags), mix any time after. `--mix CLIP` still mixes one clip after rendering.
### Tests
- `tests/test_tts_pass.py` +2 (15 total): the pairing contract (mixed/clip-pending/track-missing, only complete pairs mix) and per-clip error tolerance (a failed mix is recorded, never raised mid-pass).
- Full suite: **127 passed in 29s**.

## [1.8.22] - 2026-12-08
### Tools — `production/tts_pass.py`: the Phase 4 audio pass, un-gated
- Per-clip dialogue tracks rendered from the shotlist through `production/voice_map.json` (edge-tts, canon presets from the voice direction). **Live S1E1 run: 43/43 lines, zero failures** across E1-02..E1-18 — including the 8 clips still waiting on generation, so their dialogue audio is DONE ahead of the gate. Audible demo mix at `production/S1E1/demo/E1-03_mixed.mp4` (clip audio ducked 0.3 under clear dialogue).
- Voice map ships with DEFAULTS (Guy=BOB, Brian=LUM, Andrew=AI VOICE) explicitly marked not-final: Robert's voice-lab pick becomes a one-file edit + re-run. Honest scope: sequential dialogue with fixed 0.35s gaps — not lip-sync, not the final mix (the assembler owns that).
- Fail-visible per-line status (same discipline as the dialogue gate): a missing voice-map entry or a failed render is named per line and never silently shortens a character's speech.
### Bugs the test-first pass caught (all pinned)
- The speaker regex couldn't match "AI VOICE (cheerful smart-speaker voice):" (lowercase in the parenthetical) — speaker labels now allow lowercase while still requiring an uppercase start, lazy-stopping at the first colon.
- `render_track` KeyErrors on bare voice-map entries — now tolerates missing rate/pitch with defaults.
- Test seam cleanup used `setattr` on a dict (AttributeError poisoning a whole test class) — `dict.__setitem__` now.
### Hardening (pi-lens blockers + lint)
- Boundary reads (voice map JSON, shotlist open) wrapped with named, actionable errors; `json.JSONDecodeError` instead of broad `ValueError` in the parse path; non-numeric `duration_s` falls back to the 10s default instead of aborting the pass.
### Tests
- `tests/test_tts_pass.py`: 13 tests — speaker split (incl. AI VOICE parenthetical), voice-map validation (notes skipped, defaults applied, missing/invalid/entryless rejected), shotlist parsing (visual rows skipped, garbage duration fallback, missing-file error), render statuses (ok/error tolerance/missing-output/no-entry named).

## [1.8.21] - 2026-12-08
### Tools — `production/voice_lab.py`: decision-ready TTS voice samples
- Renders candidate voices with CANON-DRIVEN presets straight from the shotlist voice direction (BOB: "fast Detroit-tinged, manic" -> +12%/+2Hz; LUM: "dry deadpan, low calm" -> -8%/-4Hz) reading real canon dialogue (E1-03/E1-10 for BOB, E1-02/E1-08 for LUM). One WAV per voice per character — the same voice read manic vs deadpan is the whole audition.
- Live run: **12/20 samples** (Guy, Andrew, Brian, Christopher, Roger, Eric x 2 characters). Davis/Jason/Tony/Jacob are service-refused from this network (edge-tts close 1007 on turn.start, consistent across retries) — recorded as visible error rows in the manifest, alternates added so the shortlist stays full.
- Listen-and-pick page `production/voice_lab/index.html` + `manifest.json`. Robert's voice pick is now a concrete open call.
### Bugs the live run caught (each pinned by a test)
- `--voices Davis` matched NOTHING (exit 2): the filter only knew full names. `pick_candidates`/`short_name` now accept short names, full names, and safe names, case-insensitively.
- **Testing gotcha (also fixed, and recorded to fleet memory)**: `runpy.run_path` returns a COPY of the namespace — rebinding `VL["SAMPLES_DIR"]` never reached `render.__globals__`, so RenderTests wrote fake WAVs into the REAL samples dir and a "missing-output" test passed for the wrong reason. Tests now patch through `func.__globals__` (the repo's true convention).
### Tests
- `tests/test_voice_lab.py`: 8 tests — render plan (voice x character with canon presets), short-name filter (the exit-2 bug), filename safety, per-row error tolerance, missing-output detection, HTML packaging with both canon notes.

## [1.8.20] - 2026-12-08
### Docs — successor-facing records caught up
- `HANDOFF.md`: v1.8.19 block added (qc_review tool, the two live-caught layout/band bugs, the Defender-scans-ffmpeg perf reality, test inventory) so a successor model has the full v1.8.17-v1.8.19 arc.
- `IDEAS.md` #3: status note — the runnable core (integrity + review sheet) is LIVE as `production/qc_review.py`; only the automatic likeness signal (face embeddings) remains open in that idea.
- `README.md`: new "Production & QA tooling" table — the entry-point doc now names all five pipeline/QA tools with one-liners and the run_episode exit-code contract.
- Repo hygiene: removed a stray `PYEOF` scratch file left by a mangled heredoc in an earlier cycle.
### Tests
- Full suite: **104 passed** (includes the 12 qc_review tests deferred from v1.8.19), 77s.

## [1.8.19] - 2026-12-08
### Tools — `production/qc_review.py`: the E1-01 lesson productized
- **integrity**: ffprobe verdict per clip — FAIL on zero-byte (the download lesson), missing video stream, unplayable container, or duration outside 5-30s; WARN on missing audio naming the dialogue gate that would fail next. The title-card slate gets its own 1-10s band (it is short BY DESIGN).
- **review sheet**: contact-sheet PNG with start/mid/end frames of every clip + the 4 reference photos — likeness review becomes one glance at one image. HONEST SCOPE: likeness verdicts stay human (face embeddings are IDEAS.md #3); this makes the human check fast, it does not automate it.
- Live S1E1 run: **11/11 OK** (title card + E1-01..E1-10, all 10.03s), sheet at `production/S1E1/qc_review_sheet.png`.
### Bugs the live run caught in the tool itself (tests then pinned both)
- Scanned the wrong path: content clips live in `production/<EPISODE>/clips/`, not loose beside title-card.mp4 — the first run found only the slate ("0/1").
- The slate failed the 5-30s clip band at 4.0s; it now has a slate band (1-10s).
### Performance (measured, honest)
- Frame extraction is parallelized (4 workers, thread pool; order-preserving). Wall clock for a 10-clip sheet is ~3 min on this box — dominated by Windows Defender scanning each ffmpeg.exe spawn; serial was 214s vs 202s parallel. Documented instead of gold-plated; integrity-only mode runs in ~16s.
### Tests
- `tests/test_qc_review.py`: 12 tests — every bad-media classification (zero-byte, no-video, no-audio WARN, corrupt container, ffprobe failure, duration bands incl. slate), the clips/ layout contract, and parallel row ordering.

## [1.8.18] - 2026-12-08
### Docs — governance files synced to the real current state (they had drifted)
- `TODO.md`: the generation-queue blocker still claimed "CDP :9222 is down" — stale since v1.8.15. Rewritten with the confirmed root cause (provider-layer gate: verified submit, zero response, `Sign in` chrome + `app-upsell-banner`; Veo window / video tier), the true queue size (22 missing non-title clips), and the run command. Added the REAL benchmark result (corpus WER 0.000, base.en) and the two audit tools as completed items.
- `ROADMAP.md` Phase 4: records the v1.8.x pipeline tooling as complete (orchestrator, live-validated harness, gate, assembler, queue, benchmark, both QA matrices) and generation as gated at the provider layer — not as unfinished engineering.
- `DEPLOY.md`: new "Production Pipeline & QA Tooling" section — the ops manual now documents `gen_queue.py`, `bench_whisper.py`, `qa_routes.py`, `qa_cdp_sweep.py`, and the run_episode exit-code contract (0/2/1).
### Tests
- `test_qa_routes.LiveSweepTests` now shares ONE sweep across its assertions (each sweep spawns the read-only pipeline actions as real corpus subprocesses; three sweeps bought nothing). Suite 91/91.

## [1.8.17] - 2026-12-08
### Added — the Edge-CDP half of the dual-agent audit, as a tool
- `production/qa_cdp_sweep.py`: drives the dashboard in a REAL Edge tab with the audit spec's telemetry listeners (Runtime/Log/Network/Page) attached **before** navigation, so page-load-time errors are captured too. Reports console errors/uncaught exceptions, failed requests and 4xx/5xx from the page's own fetches, and that all 8 dashboard sections render — the "Local Edge CDP" column of the Phase 5 coverage matrix. Same drift discipline as `qa_routes.py` (manifest parsed from dashboard.py's dispatch source; UNCOVERED/STALE fails the sweep). Safety gate unchanged: read-only GET probes, `/api/quit` never called.
- `Page.events` (gemini_generate): CDP events were being **dropped** by the reader — console errors and network failures would have made the audit run blind. Events now land in a bounded deque (500, newest kept); responses still resolve their futures exactly once, unmatched responses are kept for the protocol-noise bucket.
### Added — tests
- `tests/test_qa_cdp_sweep.py` (7 tests): event capture vs response resolution, unmatched-response retention, the 500-cap, classifier buckets (console severity, uncaught exception with line number, network failures/4xx, log entries, protocol noise, clean run). Plus a malformed-telemetry guard in the classifier (a non-numeric HTTP status can't crash a sweep).
### Verified
- Suite 91/91 under both unittest and pytest. **Live sweep vs the production dashboard: 8/8 sections render, 12/12 in-page route probes pass, 0 console findings, 0 protocol noise** — the only 2 WARN rows are the deliberate 404-edge probe being caught by the network listener (the tool proving itself). Route manifest: no drift.

## [1.8.16] - 2026-12-08
### Fixed — the E1-11 pilot's real root cause: a silent no-op send
- Post-timeout DOM forensics on the live tab found the prompt still sitting in the composer (`RICH-TEXTAREA .ql-editor`) with zero sent-message bubbles and zero videos: the send click hit a disabled button on the signed-out session and **silently did nothing** — the harness had logged "sent" and polled 420s for a video that could not exist.
- `gemini_generate.verify_send_took()`: after the send click, the composer must visibly drain (text drops to empty, or the composer node unmounts) within ~18s, else the run fails fast with "send did not take — composer still holds the prompt (signed out?)" plus the page tail. `no send button` also raises immediately instead of polling blindly.
### Added
- `SendVerificationTests` (4 tests): drains first check, drains after retry, never-drains = no-op detected, missing composer node counts as sent. FakePG gained a scripted `composer_lens` sequence.
### Verified
- Suite 84/84 (80 prior + 4 new) under both unittest and pytest.

## [1.8.15] - 2026-12-08
### Live validation — CDP :9222 came up and the hardened harness passed its first real run
- **Edge CDP :9222 is UP** (Edg/158.0.4370.61): the P0 blocker cleared mid-session. Target discovery done (5 targets; Muse.ai tab present but LOGGED OUT, Gemini composer materializes with a "Sign in" chrome).
- **E1-11 pilot**: the v1.8.10 upload-attach ladder worked **on attempt 0** — "Files" row clicked, 4 reference photos attached via the materialized input, tools menu -> "Create video" -> prompt sent. The pre-submit pipeline is fully live-validated. Generation then **timed out after 420s** (post-submit; consistent with the Veo access window closing Dec 3 and/or the signed-out session).
### Fixed — failure forensics at the failure site
- `gemini_generate.page_diag()`: timeout and UI-error paths now include the page's visible text tail in the raised error (the pilot died with an opaque "timed out" while the real cause sat unread on the page). Pinned by `PageDiagTests` (2 tests: flattening/truncation, empty-page survival).
### Verified — real benchmark numbers replace the retracted ones
- `bench_whisper.py --episode S1E1` (base.en, py -3.12 runtime): **corpus WER 0.000 (0/184 tokens)** across the 9 dialogue clips, raw-verified against the heard text. E1-01 is `kind: visual` with empty dialogue — correctly outside the gate. base.en is sufficient; the model-upgrade question is closed with evidence.
- Suite 80/80 (78 prior + 2 new) under both unittest and pytest.

## [1.8.14] - 2026-12-08
### Correction (read this) — earlier status reports named tools that did not exist
- The 2026-12-08 status reports referenced `production/run_bundle.py` ("27-clip queue") and `production/bench_whisper.py` with WER numbers (.212/.255/.297/.397) as if both tools had been built and run. **Neither file ever existed** — no git history, no source references; the claims were unreproducible and the "27-clip" count was wrong (real queue: 8 missing in S1E1 — E1-11..E1-18 — plus 14 non-title S1E2 clips = 22). No tracked file ever embedded the false claims (a failed edit saved TODO.md). This entry is the correction; the tools below now exist for real.
### Added — `production/gen_queue.py` (the real queue tool)
- Truthful per-episode inventory: present clips with sizes, missing non-title clips, title cards counted separately. A zero-byte .mp4 counts as MISSING (a truncated download must never read as present and poison assembly). `--run` drives the missing clips through `run_episode.py --from-stage generate` — one orchestrator keeps owning dispatch; this tool owns visibility.
- Its first real run caught a real bug in itself (csv.reader over a raw string iterates characters — the shotlist header parsed as ['c']): 10 tests pin the classification now.
### Added — `production/bench_whisper.py` (the real benchmark)
- Measures STT accuracy against shotlist ground truth (the dialogues were scripted before rendering). WER = word-level Levenshtein on the gate's own normalized text; corpus WER pools errors/tokens across clips (a 3-word line cannot outweigh a 30-word line). Models default to `base.en`; larger ones download only when named explicitly. Runs under the STT runtime (`py -3.12`, same reason as the gate: PyAV has no cp315 wheels) and reports the measured numbers — the previously quoted figures stay UNVERIFIED until replaced by its output.
### Verified
- Suite 78/68 -> **78/78** (10 new) under both unittest and pytest. Live `gen_queue.py` run: S1E1 10/18 present, 8 missing (E1-11..E1-18), 1 title card excluded.

## [1.8.13] - 2026-12-08
### Added — the dialogue gate's backend ladder is now contract-tested
- `tests/test_verify_dialogue_backends.py` (11 tests): `find_backend()` decides HOW the gate hears every clip — a silent selection misfire means clips pass/fail on wrong evidence, the worst failure mode for a dialogue gate. Pinned with fakes injected through the functions' real `__globals__` (the runpy convention established in v1.8.6): faster-whisper preferred with a LAZY model (not loaded at probe time, reused across clips), whisper-CLI fallback with transcript scratch-file cleanup, whisper.cpp fallback that invokes `whisper-cli` and never a stray `main` binary, failure returns empty (score 0, safe fail) with no leftovers, and the no-backend (None, None) pair.
- Also pinned: `load_dialogue`'s shotlist filtering (title-card skip, empty-dialogue skip, per-clip filter, dropped trailing columns, missing shotlist = hard stop) and `main()`'s gate exit codes that `run_episode` keys off — 2 = no STT backend, 0 = nothing to verify / all pass, 1 = any clip below threshold.
### Verified
- Suite 68/68 (57 prior + 11 new) under both unittest and pytest. The gate prints its PASS/FAIL lines in tests as designed (CLI stdout, not a logging side effect).

## [1.8.12] - 2026-12-08
### Added — exhaustive route-manifest sweeper (the local half of the dual-agent audit, automated)
- `production/qa_routes.py`: builds the dashboard's route manifest from dashboard.py's own dispatch source at run time and probes every route — the audit's "do not sample pages" rule made mechanical. **Drift contract**: a route added to dashboard.py without a probe FAILS the sweep (exit 2, "UNCOVERED"); a probe whose route vanished reports STALE. Coverage cannot silently rot. Prints the Phase 5 PASS/WARN/FAIL coverage-matrix format so the Edge CDP and Muse.ai halves can add their columns alongside.
- Safety gate per audit Phase 3: `/api/quit` is never called (listed SKIP, kill-switch), the two artifact-writing POST actions sit behind `--include-writes`, and the four read-only pipeline actions always run. Search/prompts/doc routes get edge-state probes (empty query, offset past end, unknown doc key, garbage source) — not just happy paths.
- `tests/test_qa_routes.py` (7 tests): manifest == probed set both ways, UNCOVERED drift detected, STALE drift detected, parser refuses silent failure, full sweep green against a test-booted production `ThreadingServer`, kill-switch skipped and server survives, write actions skipped by default.
### Verified
- Live sweep against the production dashboard (:8765): **43 probes — 40 PASS, 0 FAIL, 3 SKIP (by design), zero route drift.** Suite 57/57 under both unittest and pytest.

## [1.8.11] - 2026-12-08
### Fixed — connection death no longer hangs the batch
- `production/gemini_generate.py` `Page._read_loop`: when the CDP websocket dies (Edge crash mid-generation — exactly when it matters), every in-flight `cmd()` future used to await forever and the batch hung silently. The reader now fails those futures fast with "CDP connection lost mid-command" and clears the pending map. Found while writing transport tests; live-hang risk, not theoretical.
### Added
- `tests/test_gemini_page.py` (6 tests, fake websocket): out-of-order response correlation, async-events-between-commands non-deadlock (regression pin for the fileChooserOpened stall), `js` value unwrap + awaitPromise/returnByValue flags, unexpected-shape None, connection-loss fail-fast, pending-map hygiene.
### Verified
- Suite 50/50 (44 prior + 6 new) under both unittest and pytest; `gemini_generate.py --help` CLI contract (what run_episode.py drives) unchanged.

## [1.8.10] - 2026-12-08
### Added — the upload attach ladder is now contract-tested
- `production/gemini_generate.py`: the UI-drift ladder extracted verbatim into `materialize_upload_inputs(pg, sleep=...)` — the 3-attempt orchestration (menu row -> submenu row -> Escape-and-retry, with seen-label exclusion so the sidebar's "Files" link can never be re-clicked) was inline and only debuggable LIVE against Edge CDP, the most expensive way to debug control flow. `tests/test_gemini_attach.py` (6 tests, fake CDP page) now pins every path: first-attempt attach, submenu second-attempt, inputs-without-click short circuit, the give-up error naming what was tried, the seen-label reset on the Escape retry, and menu-open failure. Only the embedded JS selectors remain live-validated-only.
### Fixed — found by running those tests on their first execution
- **The extraction itself introduced a real bug**: the moved ladder fell off the end returning `None`, so `generate_clip`'s `for nid in node_ids` would have TypeError'd on the first live run. The 4 failing contract tests caught it before it ever touched Gemini. Pinned now.
- `json.loads` on the CDP eval result is wrapped (a truncated response skips the attempt instead of crashing with a decoder trace); `querySelectorAll` results normalize with `.get("nodeIds") or []` so no consumer ever iterates `None`.
### Verified
- Suite 44/44 (38 prior + 6 new) under both unittest and pytest.

## [1.8.9] - 2026-12-08
### Audit
- `production/QA_AUDIT.md`: Phase 5 deliverable of the dual-agent E2E audit. Local halves (HTTP API sweep + agent-browser interactive UI sweep of the dashboard) are complete — every route, filter, pagination path, and the pipeline action buttons exercised; **zero console errors, zero uncaught exceptions**. Edge CDP :9222 + Muse.ai halves remain blocked on the one-click launcher fix (documented in the report).

### Docs — the production pipeline finally has a manual
- `DEPLOY.md`: new "Production Pipeline (episodes: generate -> QC -> gate -> assemble)" section — `run_episode.py` one-command flow, all five stages with their exit-code contract, the shotlist-as-source-of-truth rule, and the Edge CDP :9222 troubleshooting entry (Chrome 136+ default-profile restriction + `start_edge_cdp.vbs` recovery). The pipeline was the repo's biggest feature area and appeared nowhere in the user manual.
- `ROADMAP.md` Phase 4: corrected a factually stale line — the "downloads gate" closed in v1.8.0 (clips recovered, partial assembly built); the current blocker is generation access (Edge CDP + Gemini sign-in), not clip transport.
- `TODO.md` production queue: folded in the v1.8.3-1.8.7 deliverables (speech gate, orchestrator), restated the E1-11..E1-18 blocker in its real two parts, and logged the two open items (E1-01 re-render for the wrong Lum likeness; caption wording call).

## [1.8.8] - 2026-12-08
### Fixed — dashboard request queueing (head-of-line blocking)
- `dashboard.py` now serves on a `ThreadingServer` (one thread per connection, daemon threads). The stock `TCPServer` handled ONE request at a time while two handlers do seconds of work (`/api/search` scans the 6MB corpus line by line; `/api/check` spawns a subprocess), so the UI's parallel fetches serialized: measured 23.8s first-hit `/api/status`, and a 5-request burst crawled to 3.14s wall with `/api/log` waiting 3.1s behind `/api/search`. After: same burst 0.99s wall (equal to the slowest request), 0.72s on re-burst. The dashboard UI fires several fetches per page load, so this hit every page.
- `run_action` subprocesses (canon lint, corpus stats) now spawn with `CREATE_NO_WINDOW | BELOW_NORMAL` — the module docstring promised "all heavy work runs BelowNormal" but the dashboard's own children never got the flag.
- `tray_runner.py`: the 2s `/api/status` alive-check was a false-negative generator (a busy server answers slowly; "not alive" made Start spawn a second dashboard onto an occupied port -> bind error, exit 2). Now 5s. Both `open()` (log file) and `Popen()` (child spawn) are guarded: a logging problem or a spawn failure must not kill the tray holding `server_lock` with no icon and no dashboard.
### Tests
- `tests/test_dashboard.py` runs the same `ThreadingServer` production runs (a serial server under test would never catch this regression) and pins it: `ConcurrencyTests.test_slow_request_does_not_block_others` drives a 1.5s handler and asserts a parallel fast request completes under 1s. Suite 38/38.
- The three `transcribeme` test imports moved to the repo's runpy loader convention (`_tm()`), retiring their static-unresolvable-import findings the same way v1.8.5 retired the ModuleSpec surface.

## [1.8.7] - 2026-12-08
### Added
- `production/run_episode.py`: the one-command episode pipeline (PREFLIGHT -> GENERATE -> CLIP-QC -> GATE -> ASSEMBLE), replacing the three-tool manual sequence that lived in an agent's head. Exit-code contract: 0 done / 2 environment blocked (human action fixes it: sign in or run the launcher) / 1 stage failed. Preflight refuses to generate anything when CDP is dead, so a half-finished episode can never be blamed on a dead browser. Every stage idempotent; `--from-stage` resumes surgically.
- `tests/test_run_episode.py` (9 tests): pins stage dispatch and the idempotence contract. Worth its keep on the first read: `main()` had **no dispatch branch for the `assemble` stage** — the loop fell through with the previous stage's rc and printed PIPELINE COMPLETE without ever assembling (the v1.8.2 silent-no-op class). Fixed and pinned.
### Fixed
- `production/assemble.py::ffprobe`: garbage/N-A ffprobe output now degrades to empty specs so the caller FLAGS the clip instead of crashing mid-assembly.
- Parse hardening at the three lint-flagged sites: shotlist `duration_s` garbage warns and assumes 10s (was: raw ValueError mid-assembly); `resolve_batch`'s clip-tail parse is belt-and-braces; a `--batch` typo now hits argparse's error path with the expected format instead of a traceback.
- CSV row parsing in `assemble.py` / `gemini_generate.py` / `verify_dialogue.py` now states `zip(..., strict=False)` explicitly — rows may drop trailing empty columns; the old unflagged form hid the intent.
- `production/gemini_generate.py` upload attach: UI drift (2026-12-08) renamed the local-upload entry ("Upload files" -> "Files"/"More uploads"), and text-matching collided with the sidebar's own "Files" link (clicking it would navigate away and kill the chat). Rewritten around a visibility DELTA — mark everything visible before the tools menu opens, click only elements that appeared after — so the sidebar can never win regardless of label. Three-attempt ladder covers menu row -> submenu row -> Escape-and-retry. **Honesty note: compile+suite green, live validation pending — Edge CDP :9222 is down (see 1.8.6).**
### Verified
- Suite 37/37 (28 prior + 9 new). Prior lint advisories retired: stale `verify_dialogue` test kwarg finding, `zip` without `strict`, and a `shutil` import note that predated the orchestrator's final shape.

## [1.8.6] - 2026-12-08
### Fixed — Edge CDP :9222 root cause identified and reduced to one click
- Diagnosis: the debug flag works fine in Edge 158 (throwaway profile bound :9223 in 3s), so the dead :9222 was never a broken Edge. Chrome 136+ (Edge inherits) **silently ignores `--remote-debugging-port` on the default user data dir unless `--user-data-dir` is passed explicitly** — and Edge's 4:14 AM auto-update relaunch (`--restore-last-session`) kept the port flag but dropped the explicit dir switch. Net effect: flag on the command line, nothing listening.
- Added `start_edge_cdp.ps1` / `.vbs`: idempotent one-click recovery (quits Edge, relaunches with the explicit `--user-data-dir` + port + session restore, verifies the port bound). Tabs restore; no profile reset.
### Ops
- Restored the two dead local services from the previous cycle: dashboard :8765 (PID 44440, all routes 200 — the earlier "anomalies" were my probe guessing a nonexistent `/api/corpus` route and a warm-up transient, not bugs) and the tray (pythonw PID 54376, tray_runner alive, stale `tray.pid` 79112 handled correctly by the single-instance guard).

## [1.8.5] - 2026-12-08
### Fixed
- `production/gemini_generate.py` is **now genuinely episode-generic** (the 1.8.2 claim was false — see correction above). `--episode S1E2` derives the shotlist and clips dir from the episode folder; `--batch` resolves clip IDs from the shotlist itself instead of hardcoding `E1-` (S1E2 clips are `E2-xx`, so the old prefix would have failed every episode after the first). All six replacements anchor-asserted this time.
### Added
- `tests/test_gemini_generate.py`: contract tests pinning the episode routing (right-episode lookup, wrong-episode rejection, shotlist-derived batch IDs, title-card exclusion, path derivation) — the exact surface where the silent no-op hid. Suite now 28/28.

## [1.8.4] - 2026-12-08
### Fixed
- Dialogue matcher hardened after the first acceptance run exposed two scorer distortions (tests caught both):
  - **Speaker labels** ("BOB:", "LUM:", "AI VOICE:") are now stripped with their colon before scoring — ASR has no diarization and never emits them, so they were silently penalizing every clip's recall. A genuinely spoken "Bob" (no colon) still counts.
  - **Numeral tokens** (digits + word numerals zero..thousand) are dropped from BOTH sides: ASR renders "three forty seven" as "3 47" and no token mapping reconciles compound numerals, so the format variance is removed instead. Documented tradeoff in the code: a numeral spoken *wrong* is masked — the gate verifies wording and delivery, not numeric accuracy.
  - Static-analysis blockers resolved: faster-whisper now imported dynamically (it only exists on the `py -3.12` runtime, so the default interpreter's analyzer cannot see it), and the backend callable is properly narrowed before use.
### Verified — S1E1 dialogue acceptance RE-RUN under hardened scorer
- All 9 dialogue-bearing clips PASS at 1.00 (perfect match after variance removal): E1-02..E1-10. Previous softer scores (0.70–0.97) were dominated by label/numeral formatting noise, not content.

## [1.8.3] - 2026-12-08
### Added
- `production/verify_dialogue.py`: the speech acceptance gate (delivers the remaining half of TODO's "Clip-quality verification harness"). Transcribes each clip with the best available local STT (faster-whisper preferred; whisper CLI / whisper.cpp / vosk fallbacks) and scores heard-vs-expected dialogue from `shotlist.csv` (60% token recall + 40% sequence ratio). Distinct exit codes: 0 pass / 1 mismatch / 2 no-backend. `tests/test_verify_dialogue.py` covers the normalizer and scoring (22/22 suite green after the tests caught two design flaws: apostrophe token-splitting and speaker-label recall penalty — ASR has no diarization, labels are stripped).
### Verified — S1E1 dialogue acceptance PASSED
- All 9 dialogue-bearing clips pass (E1-01 is visual-only): E1-02 0.70, E1-03 0.82, E1-04 0.97, E1-05 0.91, E1-06 0.87, E1-07 0.97, E1-08 0.80, E1-09 0.88, E1-10 0.93. The two caption-ambiguity clips (E1-05 pizza-order exchange, E1-09 "it's always listening") are heard correctly by the speech model.
- Scoring note (superseded in 1.8.4): numeral formatting variance initially depressed E1-02; the normalizer now removes the variance source entirely.
### Environment
- faster-whisper 1.2.1 installed on Python 3.12 (`py -3.12`) with `av==14.2.0` pinned — PyAV 19.x removed the `metadata_errors` kwarg faster-whisper uses, and PyAV has no cp315 wheels (source build fails on Cython). Python 3.15 (the repo default `python`) cannot host faster-whisper; run the gate with `py -3.12 production/verify_dialogue.py`.

## [1.8.2] - 2026-12-08
### Added
- ~~`production/gemini_generate.py` is now episode-generic~~ **[CORRECTED in 1.8.5: this never actually landed — the parameterization replaces silently matched nothing (they targeted function names the file doesn't use) and nothing asserted they applied. The harness stayed S1E1-hardcoded until 1.8.5. Lesson encoded in the new tests: edits to this file must be assert-guarded and contract-tested.]**
- `tests/test_assemble.py`: unit coverage for the assembler's planning + QC math (shotlist-as-plan contract, measured-sum duration comparison, drift and decode-error detection) — all subprocess/ffprobe stubbed, runs in ~3s.
### Fixed
- `production/assemble.py` `load_plan` leaked a raw `FileNotFoundError` for an unprepared episode; now exits with a clear message (found by the new test suite).

## [1.8.1] - 2026-12-08
### Added
- `production/assemble.py`: shotlist-driven episode assembly + boundary QC (delivers the IDEAS.md "Automated assembly + boundary QC" item). Reads `shotlist.csv` as the single source of truth for order and expected durations; refuses to assemble with missing clips unless `--allow-partial`; machine-verifies per-clip specs (10.027s±0.25 / 1280x720 / audio present), assembles with per-stream normalization (concat FILTER, not the frame-duplicating `-r` concat-demuxer path), then verifies the output: total duration vs sum of *measured* inputs, full-decode integrity, and one extractable frame per seam. `--check` runs QC without encoding. Verified against S1E1: `QC: PASS (partial)` on title + E1-01..E1-10.
### Fixed
- Duration-math lesson baked in: the generator's real output (10.027s) differs from the nominal CSV spec (10s), so QC compares against measured sums, not nominal ones.

## [1.8.0] - 2026-12-07 — THE DOWNLOADS GATE IS OPEN
### Added
- **All 10 rendered S1E1 clips recovered into the workspace** (`production/S1E1/clips/E1-01.mp4` … `E1-10.mp4`): each was downloaded from its Gemini chat via Edge CDP and moved in from Downloads under Robert's authorization. Every file verified: 10.03s / 1280x720, frames checked against the shot list and corrected character references.
- **First assembled footage: `production/S1E1/assembled/S1E1_partial_E1-00-E1-10.mp4`** — title card + E1-01..E1-10 in shot-list order, exactly 104.27s, full-decode clean, boundary frames verified. Assembly recipe from PRODUCTION.md executed with the ffmpeg essentials build (`C:\Program Files\ffmpeg\...`; the PATH ffmpeg is stripped — no libx264/drawtext).
- Gemini "Create video" tool verified present and enabled in Robert's signed-in session (read-only UI check) — generation capability survived the Dec 3 plan expiry. E1-11..E1-18 remain to be generated, then final assembly.
### Notes
- Downloads sweep of the whole machine: the only project clip that ever reached this PC's Downloads was the one from `~/workspace/imagine_media/`; the rest lived solely in Gemini chats until this recovery. Unrelated items found in Downloads (a Motown Soup ad, United Beats brand assets in `Telegram Desktop/`, one personal video) were identified and deliberately left untouched.

## [1.7.9] - 2026-12-07
### Fixed
- **Tray icon vanished on hover (Robert's report).** Root cause analysis showed a healthy tray icon survives hover (verified by automated hover reproduction), so the symptom was a *ghost icon* — the tray process had died and Windows only culls ghost icons when you hover them. Two real defects behind that, both fixed:
  1. `start_tray_hidden.ps1` / `start_dashboard_hidden.ps1`: `Start-Process` throws `Key in dictionary: 'Home' / 'HOME'` when the environment carries both cases of the variable (Git Bash / Cygwin parents do this), and `$ErrorActionPreference='SilentlyContinue'` swallowed it — the launch died with no trace. Both launchers now drop the duplicate env key first and surface spawn failures into the log instead of exiting 0 blindly.
  2. `tray_runner.py`: no crash forensics existed, so a dead tray left no evidence. It now writes fatal tracebacks to `tray.log`, keeps a `tray.pid` single-instance guard (a second tray means duplicate icons fighting over the menu), and refuses double-starts.
### Added
- `start_tray_hidden.vbs` + `start_tray_hidden.ps1`: console-independent tray launch (pythonw, detached, BelowNormal) — closing a terminal can no longer kill the tray and create a ghost icon.
- Human verification done: Robert sighted the tray icon on the desktop (first ever); hover survival verified by automated reproduction on a healthy instance.

## [1.7.8] - 2026-12-07
### Fixed
- Restored `CONVERSATION_SCRIPT_COMPLETE.txt` from git (the canonical corpus file had gone missing from the working tree outside git — dashboard corpus search and the parity check both read it; deletion was accidental, not a decision).
- Dashboard robustness pass driven by a real Edge-CDP E2E audit: inline SVG favicon (removes the audit's only console error, a 404 on `/favicon.ico`), `log_message` signature now matches `BaseHTTPRequestHandler` (was a pyright incompatible-override blocker), and the corpus reads in `sha12`/search are hardened so `/api/status` and `/api/search` can never 500 on a transient file error.
### Added
- `tests/cdp_audit.py`: reusable Edge CDP (`:9222`) UI audit harness — opens its own tab (never touches user tabs), captures console errors/warnings, uncaught exceptions, browser log/security entries, failed/4xx/5xx requests and target crashes, drives the SPA's loaders, then closes only its own tab. Result after the fixes: 0 findings.
### Changed
- `transcribeme/catalog.db`: executed the queued v1.7.7 decision — dropped the HyperNexus-residue tables `published_mcp_servers` (82 rows), `links_backlog` (7), `published_skills` (0); VACUUMed; re-indexed and verified `kling_prompts` = 102 and `kling_prompts_historical` = 177 before pushing the binary DB. Pre-drop copy preserved at `archive/catalog.db.pre-drop-20261207`.

## [1.7.7] - 2026-11-19
### Fixed
- README status corrected from v1.5.0 to match the actual release line (core content v1.7.6, 2026-11-17); canonical vs historical scripts labelled.
- HANDOFF rewritten: its old "Next" list asked for work already shipped in v1.6.0/v1.7.0 (historical Kling indexing, canon-lint gate, markdown rendering, search pagination) — removed; only real blockers remain.
### Decided
- Dashboard/tray FROZEN — feature-complete, no further dashboard versions; Phase 4 (production) is the only active phase.
- Parity twin KEPT: `sitcom script.txt` is the intentional byte-parity check twin for the corpus, used by `dashboard.py`.
- Corpus fold FROZEN at 247 sessions: no partial fold of the 33 text-assignable transcripts, no diarization approval; fold only in one pass when all 108 restored transcripts have speaker assignments.
- Legacy `catalog.db` tables to be DROPPED (`published_mcp_servers` 82, `links_backlog` 7, `published_skills` 0 — verified counts, not used by the dashboard); execution queued for a local checkout session with re-index verification (102 + 177 Kling prompts).

## [1.7.6] - 2026-11-14
### Added
- Dashboard viewer now includes `CORPUS_FOLD_PREVIEW.md` and `SPEAKER_CUES.md` (21 docs/screenplays total; every root `.md` is represented in the viewer or file library). Guarded by a new test (8 cases).
### Fixed
- Restarted the system tray (it had been running pre-v1.7 code since 2026-11-13) — verified its command line before stopping, new tray on current code, dashboard untouched.

## [1.7.5] - 2026-11-14
### Added
- `SPEAKER_CUES.md`: machine-extracted self-ID/address cue evidence (with timestamps) for the 108 restored transcripts. Result: 33 files have lexical cues usable for per-file speaker maps; 75 have none and need listening/audio diarization. No labels invented — fold remains blocked on this, by design.

## [1.7.4] - 2026-11-14
### Added
- Sandbox fold verdict in `CORPUS_FOLD_PREVIEW.md`: rebuild mechanics verified (349 sessions in a TEMP copy) but new sessions lack Bob/Lum labels — fold blocked on a speaker-assignment pass. Canonical corpus untouched.

## [1.7.3] - 2026-11-14
### Fixed
- Ported hardcoded `C:\Users\hyper\Downloads\...` paths to repo-relative paths in 14 pipeline scripts (`canon_rewrite*`, `diff_new_sessions`, `extract_char_quotes`, `ingest_261005`, `insert_*`, `normalize_headers`, `patch_*`, `rebuild_combined`, `update_characters_episodes`) — they were dead on this machine. Guarded by a new test (7 cases total). Corrects a v1.7.0 roadmap note that wrongly claimed no Downloads paths remained.
### Added
- `CORPUS_FOLD_PREVIEW.md`: read-only diff showing a corpus rebuild would append **136 new unique sessions (4.32 MB)** as sessions 248+. Not executed — owner decision.

## [1.7.2] - 2026-11-14
### Added
- Restored 108 missing transcripts into `transcribeme/` (from the Vibe migration's F: MP3-backup transcripts, rendered from whisper `vibe.json`; body-only to match repo `.txt` convention, no overwrites — 27 duplicate-named files already existed). These are raw inputs only: the master corpus (247 sessions) is **not** rebuilt; folding them in via `rebuild_combined.py`/deep-clean is a separate canon step for owner review. Full pairing report: `J:\Vibe_archive\VIBE_BACKUP_REPORT.md`.

## [1.7.1] - 2026-11-14
### Fixed
- Strengthened all 17 validator-weak canonical Kling prompts (additive camera/lighting cue appended, original wording untouched): `validate_prompts.py` now reports canonical 102/102 with cue, 0 weak. Historical archive prompts (20 weak) intentionally left as-is for archive fidelity.

## [1.7.0] - 2026-11-13
### Added
- Corpus search hits now carry their session header (`[N] ...`) in API + UI.
- `transcribeme/validate_prompts.py` Kling validation report (dashboard Pipeline button too): canonical 102 → 85 with camera/lighting cue, 17 weak; historical 177 → 157 with cue, 20 weak. Report-only, non-gating.
- Tray: `Dashboard Status (check)` menu item (notification + tooltip state) and `tray_runner.py --status` CLI.

## [1.6.0] - 2026-11-13
### Added
- Historical Kling indexing: `extract_kling_prompts.py` now parses DARK (table format, 114), episode-1 (14) and full-series (49) into `kling_prompts_historical` (177 total); dashboard prompt explorer gains a Canonical/Historical source toggle.
- `transcribeme/canon_lint.py` canon gate (Pop-Tarts negation, Rob/Lung labels, Noah conflation) wired into `build.ps1`.
- Maintained tests `tests/test_dashboard.py` (5 stdlib unittest cases: search pagination, historical source, traversal guard, canon lint, all three historical formats) run by `build.ps1`.
- Screenplay viewer renders markdown (headings/bold/lists/code/tables) with Plain toggle and Bob/Lum speaker filter; corpus search paginates (total + Previous/Next 50).

## [1.5.0] - 2026-11-13
### Added
- Dashboard consolidated into one high-value-ordered page (Overview → Screenplays & Docs → Kling Prompts → Corpus Search → Library/Files → Pipeline & Scripts → Canon → System) with 36 tooltip/help markers, live `/api/status` (version from `VERSION.md`, corpus sha/parity, DB counts, uptime), one viewer for all 19 screenplays/Kling sources/docs (`/api/doc`, allowlisted), `/api/files` inventory (47 files with roles), real job output for check/stats/re-index/rebuild (exit code + stdout, never faked success), speaker highlighting in corpus search, and `/api/log`.
- `build.ps1`: compile-all + corpus check/stats + prompt re-index + HTML rebuild, non-zero on failure.

### Changed
- Default dashboard port 8080 → **8765** (`127.0.0.1`): 8080 on this laptop is owned by another local service (`node server/ai_proxy.js`, left untouched). Launchers/tray/docs updated; identity-checked single-instance guard.
- Archived root `.tmp_*.txt` CDP scratch files to `archive/tmp_20261113/` (nondestructive move, restorable).

### Fixed
- Tray never appeared on Windows: gate required `$DISPLAY` (Unix-only). Now tray on win32/Darwin/`$DISPLAY`, dashboard child hidden + BelowNormal + logged, external dashboard detected via `/api/status`.
- Dashboard XSS/escaping in prompt cards, broken dead `showTab()` code, hardcoded version/metrics, silent subprocess failures in pipeline actions.
- `manage_corpus.py --stats` byte count undercounted (CRLF translation); now uses file size (6,163,756).

## [1.4.0] - 2026-11-04
### Added
- Created `tray_runner.py`: Cross-platform desktop system tray controller with options to launch the dashboard in a browser, start/stop/restart dashboard processes, run corpus integrity audits, and quit all running services.

## [1.3.0] - 2026-11-04
### Added
- Created `dashboard.py`: Consolidated, single-page application local HTTP dashboard server providing unified access to Screenplay Reader (S1 & S2), Kling AI Scene Prompts explorer with instant clipboard copy, full-text transcript corpus search, and service controls (quit/rebuild).
- Created `transcribeme/extract_kling_prompts.py`: Automated extractor indexing 102 Kling AI video scene prompts into SQLite catalog (`catalog.db:kling_prompts`).

## [1.2.0] - 2026-11-04
### Added
- Created foundational project governance documentation:
  - `VERSION.md`: Single source of truth for repository build version.
  - `VISION.md`: Exhaustive artistic philosophy, narrative themes, and production roadmap.
  - `MEMORY.md`: Immutable character canon rules, technical lore splits, and architectural layout.
  - `ROADMAP.md`: Multi-phase milestone breakdown from script canon to multimodal rendering.
  - `TODO.md`: Granular short-term bug fixes, maintenance tasks, and tooling enhancements.
  - `DEPLOY.md`: Deployment guide, pipeline overview, and CLI execution instructions.
  - `IDEAS.md`: Blue-sky expansion proposals including unified dashboard SPA and system tray app.
  - `CHANGELOG.md`: Repository modification record.
- Added Python bytecode ignores (`__pycache__/`, `*.pyc`) in `.gitignore`.
- Modernized utility scripts in `transcribeme/` (`regen_wordpress_html.py`, `deep_clean_rebuild.py`) to support repository-relative path resolution.
- Added `transcribeme/manage_corpus.py` CLI runner for corpus validation, byte-integrity checks, and HTML rendering.

### Fixed
- Fixed hardcoded Windows path assumptions (`C:\Users\hyper\Downloads\...`) in core pipeline scripts.
