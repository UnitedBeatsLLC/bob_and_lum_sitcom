# ROADMAP: Bob & Lum Sitcom Milestones

## Phase 1: Script Canon & Corpus Unification
- [x] Standardize Season 1 (12 episodes) and Season 2 (8+6 episodes) scripts.
- [x] Consolidate master conversation script (247 sessions, 5.9MB corpus).
- [x] Establish strict character rules (no Pop-Tarts, distinct death narratives, USB vs burner phones).
- [x] Older secondary drafts (`sitcom_bob_and_lum_DARK_KLING.md`, `sitcom_bob_and_lum_episode1*.md`, `full_series_kling.md`) — DECIDED 2026-11-19: they are historical/source material, indexed as such (177 historical prompts); they will NOT be aligned to the canonical standard. Canonical is `sitcom_final_s1.md` / `sitcom_final_s2.md` only.
- [x] Corpus fold — DECIDED 2026-11-19: FROZEN at 247 sessions. Do not fold the 33 text-assignable restored transcripts alone and do not run diarization as a side task; fold only in one pass if/when all 108 restored transcripts have speaker assignments (see `SPEAKER_CUES.md`).
- [x] Port hardcoded local filesystem paths in pipeline scripts to portable repository paths (completed 2026-11-14 v1.7.3: 14 scripts fixed + guard test; the 2026-11-13 check missed them — search error, corrected).

## Phase 2: Kling AI Prompt & Video Asset Orchestration
- [x] Compile all scene prompts from `sitcom_final_s1.md` and `sitcom_final_s2.md` into structured JSON / SQLite tables (`transcribeme/catalog.db:kling_prompts`).
- [~] Build automated prompt validation pipeline against Kling guidelines (v1.7.0 report; the 17 canonical weak spots were fixed in v1.7.1 — canonical is now 102/102 with camera/lighting cues. Aspect-ratio/motion params remain TODO and are part of Phase 4, not dashboard work).
- [x] Batch export tooling (dashboard: Copy-filtered for any prompt selection; full API/webhook generation still needs a Kling account decision).

## Phase 3: Unified Sitcom Web Dashboard & Production Interface — COMPLETE / FROZEN 2026-11-19

No further dashboard or tray versions. Bug fixes only if the dashboard stops working.
- [x] Design and implement a consolidated Single-Page Application (SPA) dashboard (`dashboard.py`):
  - Episode & Screenplay Reader for Season 1 and Season 2.
  - Interactive Kling Scene Prompt inspector with copy-to-clipboard and keyword filtering across 102 prompts.
  - Raw Transcript Explorer with full-text search across all 247 corpus sessions.
  - Server lifecycle control (graceful `/api/quit` endpoint).
- [x] Integrate local desktop system tray controller (`tray_runner.py`) using `pystray` and `PIL` with actions to launch dashboard, start/stop/restart servers, check corpus integrity, and quit all services.
- [x] v1.5.0 (2026-11-13): one consolidated page ordered by value, live `/api/status`, all 19 docs/screenplays in one viewer, file+script library, honest pipeline job output, tray Windows fix, port 8765, `build.ps1`.
- [x] Index non-final Kling files into `catalog.db` (v1.6.0: `kling_prompts_historical`, 177 prompts, dashboard source toggle) + canon-lint gate + maintained tests.
- [x] Render screenplay markdown properly with Bob/Lum filters (v1.6.0).

## Phase 4: Audio Synthesis & Multimodal Rendering — THE ONLY ACTIVE PHASE
- [x] Generation pipeline tooling COMPLETE (v1.8.x): `run_episode.py` orchestrator (PREFLIGHT->GENERATE->CLIP-QC->GATE->ASSEMBLE), `gemini_generate.py` live-validated harness (upload ladder + verified send + failure forensics), `verify_dialogue.py` gate (corpus WER 0.000 measured on the 9 existing dialogue clips), `assemble.py` boundary QC, `gen_queue.py` inventory/driver, `bench_whisper.py` benchmark, `qa_routes.py` + `qa_cdp_sweep.py` audit matrices. Suite 274 tests (v1.8.38).
- [ ] Clip generation for the remaining 22 non-title clips — GATED at the provider layer (verified submit, zero response; Gemini video entitlement / Veo renewal needed). Everything downstream is ready to run unattended.
- [x] Audio layer COMPLETE AHEAD OF GENERATION (v1.8.22-v1.8.28): TTS voice samples for the cast pick (`voice_lab.py`), per-clip dialogue tracks from the shotlist (70 lines across S1E1+S1E2, `tts_pass.py`), all 30 tracks gated by the production dialogue gate (30/30 PASS), mix policy explicit (replace/overlay — the clips carry baked-in speech), and the whole layer wired into `run_episode.py --audio {generated,tts}` so the treatment choice is a flag. What remains: Robert's voice pick (edits `voice_map.json`) and the S1E2 production pass (generation-gated).
- [x] Animatic before pixels (v1.8.31, IDEAS #5): `production/animatic.py` builds a Ken Burns storyboard from the shotlist + refs/clip frames + staged TTS so pacing is reviewable before the 22-clip queue is spent (`S1E1_animatic.mp4` 206.5s, `S1E2_animatic.mp4` 158.3s).
- [x] Provider-agnostic generation + machine-checked labelling (v1.8.32): `production/gen_driver.py` + `provider_config.json` — provider swap is a config change; per-clip sidecars + `--check` enforce "never label non-Gemini as Gemini" as a GENERATE-stage gate.
- [x] Clip custody watched-folder ingest (v1.8.33, IDEAS 2026-12-07 #6): `production/clip_custody.py` — hash + spec-check dropped mp4s and file them into `clips/` with a provider sidecar. Never invents a clip id or provider; never clobbers an existing different clip without `--force` + backup.

Everything downstream is ready to run unattended. What is left in this phase is owner choices and accounts, not repo tooling.
**2026-12-07:** the Gemini/Veo access window (active until Dec 3, 2026) has passed — video generation is gated on an owner provider decision (renew, or approve a labelled fallback generator).
**2026-12-08 status (CORRECTED 2026-12-13):** the downloads gate is CLOSED (v1.8.0: all 10 rendered clips recovered via Edge CDP, first assembly `S1E1_partial_E1-00-E1-10.mp4` built and decode-clean). Generation tooling is complete (`production/run_episode.py` one-command pipeline, v1.8.7-1.8.8). The blocker for S1E1 E1-11..E1-18 and all of S1E2 is **the provider layer, not Edge CDP** — Gemini rejects video generation at submit (verified v1.8.16: zero response, `Sign in` chrome + `app-upsell-banner`), so bringing `:9222` up or signing in to gemini.google.com does **not** unlock it. Only a Gemini session with video-generation entitlement, or an approved fallback provider in `production/provider_config.json`, does.
- [ ] Extract character voice samples from raw media transcripts (`transcribeme/*.mp4` / `IMG_*.MOV`).
- [ ] Train/configure ElevenLabs or open-source voice models for Bob and Lum's distinctive Detroit cadence and vocal rhythm.
- [x] Synchronize synthetic voice tracks with generated video shots (v1.8.22-v1.8.28, `tts_pass.py` per-clip dialogue tracks + `run_episode.py --audio tts` mix/assemble path). Tooling is complete and all 30 staged tracks pass the dialogue gate; the remaining clips pick their tracks up once generation unlocks.
