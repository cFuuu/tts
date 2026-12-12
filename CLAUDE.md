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
