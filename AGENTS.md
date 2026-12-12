# Project Rules: TTS Server (IndexTTS-2.5 + BreezyVoice dual engine)

> 實作計畫見 `docs/tts_project_plan.md`。`docs/tts_project_workflow.md`（Fish Speech V1.5 單引擎）已過時，僅供參考。

> **開始工作前：** 先讀 `docs/session_handoff.md`（目前的工作承接計畫與已取得的授權），並用 `gh issue list` 查看進度。

## 1. Architecture & Environment Constraints
- **Target Hardware:** NVIDIA RTX 5070 Ti (Blackwell `sm_120`). Container PyTorch MUST be 2.7+ built for CUDA 12.8 (`cu128`).
- **Dual Engine, Isolated Containers:** `indextts-api` (IndexTTS-2.5, Python 3.11, port `INDEXTTS_PORT`) and `breezyvoice-api` (BreezyVoice, Python 3.10, port `BREEZYVOICE_PORT`). Each has its own Dockerfile under `services/<engine>/`; never merge their dependencies.
- **Pinned Upstream:** Pin every upstream git repo to a stable commit or tag. Never clone a floating branch. Verify `torch.cuda.get_arch_list()` contains `sm_120` at the end of each image build.
- **Portability:** Runs on Windows WSL 2 now, migrates to standalone Ubuntu Server later. Use relative paths (`./`) in `docker-compose.yml` and lowercase `snake_case` filenames.
- **Stateless Containers:** Never bake model weights or audio files into Docker images. Mount `./checkpoints`, `./ref_audio`, and `./output`.
- **VRAM Budget:** 16 GB total. Use Compose profiles (`ja`, `tw`, `all`) to control which engines run.

## 2. Coding & AI Collaboration Guidelines
- **Keep It Simple:** Concise, single-responsibility scripts. No unnecessary abstraction layers.
- **Unified API Interface:** Both engines expose `GET /v1/health` and `POST /v1/tts`. Client scripts talk to them only via HTTP (`http://127.0.0.1:${INDEXTTS_PORT}` / `http://127.0.0.1:${BREEZYVOICE_PORT}`), never via shared temp files.
- **Step-by-Step Verification:** Verify each component before moving on. Check `docker compose logs` when debugging server errors.
- **Licensing:** IndexTTS-2.5 uses the bilibili Model License; BreezyVoice is Apache-2.0 (partly derived from CosyVoice). Check terms before any non-personal use.

## 3. Security & Execution Boundaries
- **Allowed Scope:** Create/edit files and run `docker compose` or `uv run` only inside `~/docker-stacks/tts/`.
- **Prohibited Actions:** Do NOT modify WSL system configs or host files outside the project, and never read or print `.env` secret values.

## 協作規範

### Communication
- **Language**: Output in **Traditional Chinese (Taiwan)/台灣繁體中文** only. Strictly forbid Simplified Chinese and Mainland terms (e.g., `质量`→`品質`, `默认`→`預設`, `支持`→`支援`).
- **Code & Terms**: Keep all technical terminology, commands, and code snippets in original English/raw format.
- **Code Comments**: Write code comments in Traditional Chinese.

### Git
- Commit format: `Type: summary` (capitalized Type, a space after the colon, no scope)
  - Type: `Feat` / `Fix` / `Docs` / `Style` / `Refactor` / `Perf` / `Test` / `Build` / `CI` / `Chore` / `Revert`
  - Subject in Traditional Chinese, imperative mood, ≤50 characters, no trailing period; with a task number, write `Type: Task X.Y.Z summary`
  - Body must list the actual changes per file (`- file path: what changed`), never just "see XXX.md"
- **Commit message template:** Follow `.gitmessage` in the repo root (set as this repo's `commit.template`). It takes precedence over the summary above: body explains *why*, lists per-file changes, wraps at 72 chars, and the footer references issues (`Closes #N` / `Related: #N`).
- Commit after each completed task/stage; **never push unless I ask**
- Before starting work: `git status` to confirm clean, then `git pull --rebase` (multi-device sync)

### Prohibitions
- Without my approval: delete existing files, make major architectural changes, or significantly upgrade dependencies
- No duplicate implementations or `v2_` / `new_` / `enhanced_` style files → extend the existing code, keep a single source of truth
- Never write secrets (tokens, `.env` contents, internal addresses, credentials) into logs, commits, or the conversation

### Execution
- Surgical edits: touch only code relevant to the task — no drive-by refactoring or reformatting
- When a fix breaks something, revert to the last clean state and find the root cause — don't stack workarounds

### Verification
- Text/formatting/comment-only changes: reading it over is enough. Logic changes: actually run it after the task is done (run tests if they exist) — reading the code alone doesn't count as done
