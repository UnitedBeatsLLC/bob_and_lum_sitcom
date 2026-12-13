# DEPLOY: Environment Setup & Pipeline Usage

## Overview
This repository contains the scripts, conversation corpus, and video-generation prompts for the *Bob & Lum Sitcom*. The pipeline processes raw voice transcripts, assigns speaker tags, normalizes historical canon, updates the master script corpus, and generates exportable HTML formats.

## Prerequisites
- **Python 3.10+** (Python 3.12 recommended)
- Standard library modules (`sqlite3`, `pathlib`, `re`, `html`, `hashlib`, `argparse`)
- Modern web browser for viewing `CONVERSATION_SCRIPT_COMPLETE.wordpress.html`

## Directory Structure
```
.
├── CONVERSATION_SCRIPT_COMPLETE.txt          # Master 247-session transcript corpus
├── CONVERSATION_SCRIPT_COMPLETE.wordpress.html# Rendered HTML viewer
├── dashboard.py                              # Unified local SPA web dashboard server
├── tray_runner.py                            # Desktop system tray controller & server manager
├── sitcom script.txt                         # Byte-identical copy of master corpus
├── sitcom_final_s1.md                        # Season 1 Screenplay (12 episodes)
├── sitcom_final_s2.md                        # Season 2 Screenplay (8+6 episodes)
├── transcribeme/                             # Raw transcripts and ingestion tooling
│   ├── deep_clean_rebuild.py                 # Core text cleaning & speaker attribution
│   ├── extract_kling_prompts.py              # Ingests Kling scene prompts into SQLite
│   ├── manage_corpus.py                      # Unified CLI runner for corpus tasks
│   ├── regen_wordpress_html.py               # Re-renders HTML from corpus
│   └── catalog.db                            # SQLite metadata catalog
└── VERSION.md                                # Global version identifier
```

## Running Dashboard, System Tray & Utilities

### 1. Desktop System Tray Controller
Run the background tray icon manager:
```bash
python tray_runner.py [--port 8765] [--headless]
```
Features:
- Right-click menu to Open Sitcom Dashboard in browser
- Start, stop, or restart the dashboard server on demand
- Run instant corpus integrity audit
- Quit all background services cleanly
- Automatic fallback to CLI daemon mode on headless/non-GUI environments

### 2. Unified Local Dashboard Server (Standalone) — USER MANUAL
Start it (exact command):
```powershell
python dashboard.py
```
Then **open http://127.0.0.1:8765 in your browser**. (Default port is 8765 since 2026-11-13: port 8080 on this laptop is another service, `node server/ai_proxy.js` — never kill it for this project. Override with `--port N` if 8765 is taken.)
One page, high-value first, no subpages:
- **Overview** — live metrics from `/api/status` (version from `VERSION.md`, corpus bytes/lines/sessions/sha + byte-parity, Kling counts, Bob/Lum cues, uptime).
- **Screenplays & Docs** — one viewer for all 19 files: final S1/S2, rewrite, full screenplay/series, DARK, episode 1, all Kling source files, and VISION/MEMORY/ROADMAP/TODO/IDEAS/DEPLOY/CHANGELOG/HANDOFF/README.
- **Kling Prompts** — 102 DB prompts, season/keyword filter, copy one or copy-all-filtered.
- **Corpus Search** — substring search over 258,350 lines, speaker highlighting, first-50 note.
- **Library / Files** — every root + `transcribeme/*.py` file with size and role.
- **Pipeline & Scripts** — Check/Stats/Re-index/Rebuild jobs with real output + exit code (never fake success).
- **Canon** — immutable rules summary (full text in MEMORY via the viewer).
- **System** — tray/log/quit controls, `dashboard.log` viewer.
Every ambiguous element has a `?`/tooltip. Quit stops only this dashboard; restart via tray or launcher below.

### 2b. Production Pipeline (episodes: generate -> QC -> gate -> assemble)
The episode pipeline lives in `production/` and runs end to end with ONE command:
```powershell
py -3.12 production/run_episode.py --episode S1E1
```
Stages (each idempotent; `--from-stage {preflight,generate,clip-qc,gate,assemble}` resumes surgically):
1. **PREFLIGHT** — is Edge CDP `:9222` reachable, is Gemini signed in, is ffmpeg present, is an STT backend available? Exit 2 = environment blocked (fix and re-run), so a half-finished episode is never blamed on a dead browser.
2. **GENERATE** — `production/gemini_generate.py` per missing clip only (fresh Gemini chat, 4 reference photos, verbatim shotlist dialogue). Existing clips are never regenerated.
3. **CLIP-QC** — duration/resolution/audio spec check via `production/assemble.py --check`.
4. **GATE** — `production/verify_dialogue.py` transcribes each clip (faster-whisper on `py -3.12`, whisper CLI/whisper.cpp/vosk fallbacks) and scores it against the shotlist dialogue. Skip with `--skip-gate` on an interpreter without STT.
5. **ASSEMBLE** — `production/assemble.py` builds the full episode + boundary-frame QC artifacts under `production/<EP>/assembled/`.
Exit codes are the contract: 0 done / 2 environment blocked / 1 stage failed. Run the whole thing under `py -3.12` (faster-whisper) or pass `--skip-gate`.
Shotlist = single source of truth: `production/<EP>/shotlist.csv` carries clip IDs, dialogue, and specs.

**Edge CDP `:9222` troubleshooting:** Chrome 136+ (Edge inherits) SILENTLY IGNORES `--remote-debugging-port` on the default profile unless `--user-data-dir` is passed explicitly — Edge auto-update relaunches keep the flag and drop the dir, so the flag looks right and nothing listens. Recovery is one double-click of `start_edge_cdp.vbs` (quits Edge, relaunches with the explicit profile dir + `--restore-last-session`, verifies the bind; tabs restore, ~10s). Don't run it while downloads or generations are in flight. Details in `production/PRODUCTION.md`.

**Note — CDP is not the generation unlock.** Bringing `:9222` up and signing in to gemini.google.com makes PREFLIGHT pass, but it does not make GENERATE work: Gemini currently rejects video generation at the provider layer (verified 2026-12-08, v1.8.16). The real unlock is a Gemini session with video-generation entitlement, or an approved fallback in `production/provider_config.json`. See ROADMAP.md Phase 4.

### 3. Kling AI Prompt Catalog Extraction
Re-index scene prompts from screenplay files into SQLite:
```bash
python3 transcribeme/extract_kling_prompts.py
```

### 4. Corpus Management CLI
Use the unified CLI runner in `transcribeme/`:
```bash
python3 transcribeme/manage_corpus.py --check
```
This performs integrity checks on corpus size, header formats, and file synchronization between `CONVERSATION_SCRIPT_COMPLETE.txt` and `sitcom script.txt`.

### 5. Regenerating HTML Output
To rebuild `CONVERSATION_SCRIPT_COMPLETE.wordpress.html` from the canonical text corpus:
```bash
python3 transcribeme/regen_wordpress_html.py
```
Or via the corpus manager:
```bash
python3 transcribeme/manage_corpus.py --build-html
```

### 6. Syntax & Script Compilation Check
Verify all scripts in the repository:
```bash
for f in dashboard.py tray_runner.py transcribeme/*.py; do python3 -m py_compile "$f"; done
```

### 6. Process Priority (BelowNormal rule, 2026-11-08)
Heavyweight jobs must not hang the desktop. `dashboard.py` and `manage_corpus.py` lower themselves automatically. For anything else (ffmpeg, batch exports, rebuilds), launch then lower:
```powershell
$p = Start-Process python -ArgumentList 'transcribeme/manage_corpus.py --check' -PassThru; $p.PriorityClass = 'BelowNormal'
(Get-Process -Name python,ffmpeg -ErrorAction SilentlyContinue).PriorityClass = 'BelowNormal'
```


### 7. Headless / No-Popup Rule (2026-11-08, port updated 2026-11-13)
- Never auto-open a browser or console popup. Logs go to `dashboard.log` (gitignored).
- Launch hidden: double-click `start_dashboard_hidden.vbs` or run `start_dashboard_hidden.ps1` (pythonw, Hidden, BelowNormal, identity-checked single-instance on port **8765**, binds 127.0.0.1; exits 2 if 8765 is held by something else).
- Build/verify everything: `.\build.ps1` (compile + check + stats + re-index + HTML rebuild; `-SkipHtml` for a fast pass).
- Stop: dashboard **System → Quit**, tray **Quit All**, or `Invoke-RestMethod -Method Post http://127.0.0.1:8765/api/quit`. Nothing in this repo may add itself to Startup without explicit approval.
- Tray icon (v1.5.0 fix): `python tray_runner.py` shows a Windows tray icon (Open/Start/Stop/Restart/Check/View log/Quit All). Pre-1.5.0 it silently fell back to CLI on Windows due to a `$DISPLAY` gate.
- **Recommended tray launch (v1.7.9): double-click `start_tray_hidden.vbs`** (pythonw, detached, BelowNormal, single-instance via `tray.pid`). A tray started from a terminal DIES when that terminal closes, leaving a ghost icon that Windows only removes when you hover it — the "icon disappeared on hover" symptom. v1.7.9 also fixed a silent `Start-Process` failure (env `Home`/`HOME` case collision) that could kill both hidden launchers with no trace. If the icon vanishes on hover, the tray process died: check `tray.log` (fatal tracebacks land there) and relaunch via the VBS.
- Troubleshooting: `8765 in use` → pick `--port 8766` everywhere; blank prompts → run Re-index in Pipeline; stale HTML → Rebuild WordPress HTML; check `dashboard.log` in System section.

## Production Pipeline & QA Tooling (v1.8.18)
- `python production/gen_queue.py` — truthful clip inventory (present/missing with sizes; a zero-byte clip counts as missing so a truncated download cannot poison assembly). `--run` drives the missing clips through `run_episode.py --from-stage generate` (one orchestrator owns dispatch).
- `py -3.12 production/bench_whisper.py --episode S1E1` — STT accuracy vs shotlist ground truth (word error rate, corpus-pooled). Must run on the py-3.12 runtime (faster-whisper has no cp315 wheels); models download only when named explicitly (`--models base.en,small.en`).
- `python production/qa_routes.py` — dashboard HTTP coverage matrix with the route-drift contract (exit 2 on UNCOVERED/STALE routes). Read-only by default; `--include-writes` enables the artifact-writing actions. `/api/quit` is never called.
- `production/run_episode.py --audio {generated,tts}` (v1.8.28): the final-assembly audio treatment. `generated` (default) = the clips' baked-in speech (already gate-verified). `tts` = the voice-map treatment — renders + mixes into `production/<EP>/clips_tts/` (clean names), gates the tracks, and assembles from there (`assemble.py --clips-dir clips_tts`). Sub-steps run on the runtime that owns them (edge-tts: default python; faster-whisper: py -3.12).
- `python production/tts_pass.py --episode S1E1 --mix-all` — MIX-ONLY full pass: every clip with both clip + dialogue track gets `<clip>_mixed.mp4` in `production/<EP>/demo/` (clips/ untouched). Pairs report as mixed / clip-pending / track-missing. Deliberately does NOT re-render tracks — render first (no flags), mix any time after.
- `python production/tts_pass.py --episode S1E1 [--mix E1-03]` — renders per-clip dialogue WAVs from the shotlist using `production/voice_map.json` (edit this file when the cast voices are picked) into `production/<EP>/audio/`; `--mix CLIP` writes an audible demo mix (ducked clip audio + dialogue) to `production/<EP>/demo/`.
- `python production/voice_lab.py` [--voices Guy,Davis] — renders TTS voice samples (edge-tts) with canon delivery presets for BOB/LUM and writes a listen-and-pick page at `production/voice_lab/index.html`. Short names match (--voices Davis); per-voice service failures are recorded as error rows, not batch aborts.
- `python production/qc_review.py --episode S1E1 --sheet` — per-clip integrity verdicts (ffprobe; FAIL on zero-byte/no-video/out-of-band duration) and a contact-sheet PNG (boundary frames + reference photos) for one-glance likeness review. `integrity` alone runs in seconds; `--sheet` builds the PNG (minutes per episode).
- `python production/animatic.py --episode S1E1` — storyboard animatic (IDEAS #5): Ken Burns stills (clip mid-frames, or reference photos labelled PENDING for missing clips) + staged TTS dialogue into `production/<EP>/assembled/<EP>_animatic.mp4`. `--check` plans offline; `--no-render` refuses scratch TTS. Pacing review BEFORE spending generation quota.
- `python production/gen_driver.py --check` — provider-labelling audit (v1.8.32). Sidecars at `production/<EP>/clips_meta/<id>.json`; `--backfill` from classifiable shotlist `generator` cells; `--record` for hand-confirmed clips; `--generate` dispatches the active provider from `production/provider_config.json`; `--inventory` shows present/provider per clip. The GENERATE stage of `run_episode.py` runs this check and fails on MISLABEL/DISAGREE/UNLABELED.
- `python production/clip_custody.py --scan` — watched-folder ingest (v1.8.33). Classifies every `.mp4` in Downloads against the shotlist (plan only). `--scan --ingest` files the verified matches into `production/<EP>/clips/` (title cards to `title-card.mp4`); `--as E1-xx --file PATH` force-maps a UUID-named download; `--watch --interval 30` polls. Never invents a clip id or provider; never overwrites a different-hash existing clip without `--force` (backs up to `*.pre-custody.bak` first).
- `python production/qa_cdp_sweep.py` — the Edge-CDP browser matrix (the audit's "Local Edge CDP" column): console errors, uncaught exceptions, failed requests/4xx/5xx with listeners attached BEFORE navigation, plus all 8 dashboard sections and in-page route fetches. Requires Edge CDP :9222.
- The one-command episode run stays `py -3.12 production/run_episode.py --episode S1E1` (or `--from-stage` to resume); exit codes: 0 done, 2 environment-blocked (e.g. CDP down), 1 stage failed.

