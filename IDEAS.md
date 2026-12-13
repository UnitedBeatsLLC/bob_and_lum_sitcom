# IDEAS: Creative Expansions & Technical R&D

> Status note (2026-12-08): ideas 1-2 below are SHIPPED (dashboard v1.8.x, tray,
> `production/` pipeline incl. generation harness + dialogue gate + assembler).
> They stay as historical design intent. Section 3 onward is the live backlog.

## 3. Continuity & Likeness Guard (the E1-01 lesson, productized)
> **Status 2026-12-12:** SHIPPED as `production/check_likeness.py` (IDEAS #3
> runnable core, plus the aggressive line below). OpenCV YuNet + SFace
> embeddings against the Bob/Lum portrait refs of record; wired into
> `run_episode`'s CLIP-QC stage. Live S1E1 pass (v1.8.34): 7 OK / 3 WEAK /
> 0 FAIL — and the known-bad E1-01 is correctly flagged WEAK (grey-band
> identity, the wrong-Lum render). A 24x29px YuNet false positive on E1-07
> was caught live and fixed with a principal-face size floor
> (`MIN_FACE_SIDE=40`). Honest scope: WEAK = "human should look", FAIL =
> "matches neither ref / both faces are the same character". Thresholds
> (accept 0.30 / weak 0.18) are set for the generated-vs-real domain gap;
> retune if a real miss lands in the wrong bucket. Weights are gitignored
> (`production/models/`, `--fetch-models`).
>
> **The outfit / crop classifier (v1.8.35) is also shipped** — the
> "right face, wrong outfit" line. Torso crop below each matched face,
> compared to per-character outfit templates from the same refs, on a coarse
> value histogram + colored-pixel hue (the wardrobe axis is brightness:
> Bob's black tee vs Lum's grey V-neck). WEAK-only: a face/outfit
> disagreement downgrades an OK clip to WEAK, never FAIL. Live S1E1: it
> fires on exactly the two clips already in the human-look bucket (E1-01,
> E1-08) with zero false alarms on the 7 clean clips. Honest limit: two
> garments in the same brightness family score as agreeing, so this catches
> gross outfit errors, not subtle shade ones.
- E1-01 shipped with the WRONG Lum likeness and nobody caught it until clip recovery. Build a `production/check_likeness.py`:
  - Embed the 4 reference photos (CLIP or face-embedding model) and each clip's boundary frames; flag any clip whose nearest-ref distance exceeds a threshold.
  - Wire into `run_episode.py`'s CLIP-QC stage so a wrong-face render fails the gate, not the review.
- Aggressive version: per-character crop classifier trained on the reference set, so it also catches "right face, wrong outfit". **Done (v1.8.35)** — nearest-reference on a torso descriptor (one portrait per character is the whole training set, so a learned classifier would overfit); see the status note above.

## 4. Best-of-N Takes with the Dialogue Gate as Judge
> **Status 2026-12-13:** OPEN / speculative — deliberately not started. Needs
> takes to rank, so it is downstream of the generation unlock (22 missing
> clips). Build it only once generation works and take volume justifies the
> scorer work.
- Generate 2-3 candidate takes per shot; score each with `verify_dialogue` (wording match) + a prosody/energy heuristic; auto-assemble the winners. The gate already proves wording — extend it to RANK, not just accept.
- Keeps the shotlist as the single source of truth; the scorer turns from gatekeeper into casting director.

## 5. Animatic Before Pixels
> **Status 2026-12-10 (v1.8.31):** SHIPPED as `production/animatic.py`. Live builds:
> `production/S1E1/assembled/S1E1_animatic.mp4` (206.5s, 19 segments) and
> `production/S1E2/assembled/S1E2_animatic.mp4` (158.3s, 15 segments). Missing
> clips are labelled PENDING on the still and in the report; staged TTS is used
> when present (scratch TTS optional via the default path). Pacing review is
> now a 20-minute watch, not a generation-batch wait. Remaining polish: Robert
> watches both and says whether any shot wants a duration change before the
> 22-clip queue is spent.
- Render a storyboard animatic (boundary frames + Ken Burns pan + scratch TTS read of the shotlist dialogue) BEFORE spending generation quota. Review pacing in 20 minutes instead of after 8 clips. ffmpeg-only, zero model cost.
- Doubles as the S2E1 table-read artifact.

## 6. TTS Voice Ladder for Bob & Lum
> **Status 2026-12-13:** PARTIAL — the WER-vs-shotlist report half is SHIPPED
> (`production/bench_whisper.py`, corpus WER 0.000). The voice-cloning halves
> are OPEN and gated on Robert: Phase A (Coqui/Piper fine-tune) is optional
> scratch-track work with unclear payoff while `edge-tts` renders are staged
> and gated; Phase B (ElevenLabs) needs the owner's provider pick, which is
> the same creative call as the BOB/LUM voice pick.
- Phase A: open-source (Coqui/Piper) fine-tune on `transcribeme` audio for a Detroit-cadence scratch track (feeds the animatic).
- Phase B: ElevenLabs professional voices once the owner picks providers — keep the SAME SSML timing spec so animatic and final share an edit.
- The dialogue gate transcribes renders already; add a WER-vs-shotlist report to the voice eval loop.

## 7. Pipeline Portability Study (Rust/Go core)
> **Status 2026-12-13:** OPEN / speculative — not started, and low priority.
> The payoff is contributor onboarding (no interpreter matrix), but there are
> no external contributors yet and the Python pipeline is production-ready
> and fully tested (274 tests). Revisit only if the laptop-fleet /
> contributor story becomes real.
- `run_episode.py` orchestrates 5 tools via subprocess; the ffmpeg/QC hot paths are I/O bound. Port the QC + assembly core to a single static Rust binary (`bob-lum-produce`) for the laptop fleet; keep the Python orchestrator as the UX layer. Real payoff: one binary for contributors, no interpreter matrix (the py-3.12-only faster-whisper pin is exactly the friction this removes).


## 1. Web-Based Consolidated Sitcom Dashboard
- Build a lightweight single-page application (Vue, React, or vanilla Web Components) running locally via a simple backend server or static bundle:
  - **Single Consolidated Page Layout**: Eliminate deep navigation hierarchies. Provide tabs or collapsible split panes:
    - *Screenplay Reader*: Full script presentation with character filters (Bob lines, Lum lines, action prompts).
    - *Prompt Laboratory*: Browse, edit, and batch-export Kling video generation prompts with parameter controls (aspect ratio, cfg scale, motion dynamics).
    - *Corpus Search Engine*: Instant full-text search across 5.9 million characters of conversations with speaker highlights.
    - *Media Gallery*: Map completed video and audio renders directly to corresponding scene cards.
- **Desktop System Tray Controller**:
  - Implement a tray icon using Python (`pystray` / Qt / Tauri) with options to:
    - Launch Dashboard in browser (`localhost:port`).
    - Monitor Kling generation queue.
    - Start / stop background transcription watchers.
    - Safely quit all backend processes.

## 2. Kling AI Video Generation Automation
- Create an automated prompt ingest script that parses `sitcom_final_s1.md` and `sitcom_final_s2.md` and extracts every `**SCENE PROMPT N: ...**` block.
- Feed prompts into an automated rendering queue via unofficial API or headless browser automation with auto-retry and video downloading.
- Store video metadata in `transcribeme/catalog.db` under a `kling_renders` table.

## 3. Detroit Dialect & Voice Cloning Alignment
- Extract clean audio clips from source recordings (`IMG_*.MOV`, `Audio_*.mp3`).
- Train custom voice models capturing Bob's rapid, breathless golden-retriever delivery and Lum's gravelly, slow-paced deadpan timing.
- Generate synchronized multi-character audio dialogue per episode to accompany video renders.

## 5. Aggressive next leaps (2026-11-13)
- **Kling render queue in-dashboard**: per-prompt Generate/status/download, `kling_renders` table, clip thumbnails on prompt cards (needs Kling account/API decision from owner).
- **Voice-cloned table reads**: ElevenLabs/local TTS Bob/Lum voices reading any episode in the viewer, export MP3 per episode.
- **Canon linter as a gate**: `build.ps1` fails on Pop-Tarts/Rob/Noah-conflation regressions across all cuts, not just finals.
- **Corpus → episode miner**: cluster 247 sessions by topic, propose S3 episode outlines with source line links.
- **Static export**: one-file offline HTML (screenplays + prompts + search index) for sharing without the server.

## 4. Comic Book / Storyboard Previsualization
- Convert Kling scene prompts into panel-by-panel comic / storyboard graphics using Flux or Midjourney for fast visual review before full video rendering.

## 6. Aggressive next leaps (2026-12-07, post-v1.7.8 maintenance pass)
- **Clip custody pipeline (kills the downloads gate for good)**: a tiny watched-folder agent that hashes and ingests any mp4 landing in Robert's Downloads matching the shot list naming, verifies duration/stream specs against `shotlist.csv`, and files it into `production/S1E1/` — so assembly never depends on a manual copy step. Alternatively: generate in a cloud browser whose downloads are capturable, and make that the default route.
  > **Status 2026-12-10 (v1.8.33): SHIPPED** as `production/clip_custody.py`. `--scan` plans, `--scan --ingest` files matches, `--as CLIP --file PATH` force-maps UUID names, `--watch` polls. Spec-checked (1280x720 hard; duration Δ>2s WARN / >30s FAIL), hash-guarded (never overwrites a different clip without `--force` + backup), and provider labelling only via `gen_driver` (never invented from a filename). 38 contract tests. The cloud-browser alternative remains open if downloads stay noisy.
- **Provider-agnostic generation harness**: the shot list is already structured (`shotlist.csv`); wrap generation behind a small driver interface (Gemini today, Kling/other tomorrow) so a provider swap is a config change, with per-provider labelling enforced in metadata so the "never label non-Gemini output as Gemini" rule is machine-checked, not remembered.
  > **Status 2026-12-10 (v1.8.32): SHIPPED** as `production/gen_driver.py` + `production/provider_config.json`. Driver dispatch (`GeminiDriver` today), per-clip provider sidecars under `production/<EP>/clips_meta/`, write-time refusal of a Gemini claim on a non-Gemini provider, and `--check` as a GENERATE-stage gate. `kling` / `muse-video` are registered for labelling before their drivers exist.
- **Automated assembly + boundary QC**: one command that concats title card + clips in shot-list order, then frame-checks every segment boundary and diffs durations against the CSV — the QC Robert currently does by eye.
- **Caption-verification replay**: the E1-05/E1-09 caption ambiguities are on record; a sidecar tool that plays each clip with the verbatim dialogue overlay would make caption QA a 30-second check per clip instead of a judgement call.
- **Speech-to-text acceptance gate**: transcribe each rendered clip locally and diff against the verbatim dialogue in the shot list; anything below a similarity threshold gets auto-flagged for regen. This is the single highest-value automation for the current phase.
