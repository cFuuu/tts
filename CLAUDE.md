# Project Rules: TTS Server (Fish Speech V1.5)

## 1. Architecture & Environment Constraints
- **Target Hardware:** NVIDIA RTX 5070 Ti (Blackwell `sm_120`). Container PyTorch MUST be 2.7+ built for CUDA 12.8 (`cu128`).
- **Pinned Upstream:** Fish Speech is pinned to git tag `v1.5.1`. Do not switch to `main` (different architecture, incompatible CLI and checkpoints).
- **Portability:** Runs on Windows WSL 2 now, migrates to standalone Ubuntu Server later. Use relative paths (`./`) in `docker-compose.yml` and lowercase `snake_case` filenames.
- **Stateless Containers:** Never bake model weights or audio files into Docker images. Mount `./checkpoints`, `./ref_audio`, and `./output`.

## 2. Coding & AI Collaboration Guidelines
- **Keep It Simple:** Concise, single-responsibility scripts. No unnecessary abstraction layers.
- **Unified API Interface:** Client scripts talk to the server only via HTTP (`http://127.0.0.1:${TTS_PORT}/v1/tts`), never via shared temp files.
- **Step-by-Step Verification:** Verify each component before moving on. Check `docker compose logs` when debugging server errors.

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
