# Dive Diary Agent Skill

A standalone, portable Agent Skill for logging, updating, and verifying dives in a private online dive diary across multiple AI coding harnesses (**OpenClaw**, **Codex**, **Claude Code**, and **Antigravity / Gemini**).

## Structure

- [skills/dive-diary/SKILL.md](skills/dive-diary/SKILL.md) — Single canonical portable skill definition (covers both setting up a fresh diary and logging/updating dives).
- [skills/dive-diary/scripts/highlights.py](skills/dive-diary/scripts/highlights.py) — Turns raw dive videos into short clips of the animals and people, tagged with their minute and linked to the full video (needs `ffmpeg`). The diary app accepts videos up to 25 MB.
- [skills/dive-diary/scripts/grade.py](skills/dive-diary/scripts/grade.py) — Optional, on request only: improves the colour and light of one dive video, with a before/after preview (needs `ffmpeg`). Not part of the highlight-clip steps.
- [starter/](starter/) — Clean, private-by-default, blank-by-default Cloudflare Worker + D1 + R2 starter app for creating a new owner's own dive diary.
- [docs/setup.md](docs/setup.md) — Step-by-step guide for local startup, optional fresh Cloudflare deployment under the new owner's account, MCP/REST connection, and blank/private verification.
- [docs/harnesses.md](docs/harnesses.md) — Discovery paths, installation instructions, and **validated vs. documented-only** harness matrix.
- [scripts/install.sh](scripts/install.sh) — Safe installer supporting `--dry-run`, `--target <harness>`, and custom `--dest <dir>` (never modifies live configs unless you explicitly run it without `--dry-run`).
- [tests/](tests/) — Offline unit tests and mock fixtures verifying skill invariants, deduplication, conflict protection, privacy/sanitization, and installer behavior.

## What the Diary App Does

Everything here is in [starter/](starter/). It holds no real dives, names, addresses or keys.

- **Pages**: an overview with totals, a world map and the latest dives; searchable dives; species; sites; and statistics. Any species named in a dive's notes links to its own page.
- **Dive pages**: key figures, notes, photos and videos, depth profile, location, and any extra detail that has no field of its own.
- **Maps**: every map can be zoomed and dragged. They draw from built-in data; optional OpenStreetMap detail adds islands, reefs and streets (`MAP_TILES`, off by default).
- **Videos**: short clips shown at their own shape, with a menu for Share, Download, Picture in picture and Speed, and the previous and next clip offered when one ends. Each clip can link to the full video at the minute it was cut from.
- **Lighter or graded copies**: the page can play a smaller or colour-graded version while the untouched original stays the download.
- **Sharing**: a link to a single dive, or to a single video. The rest of a private diary stays closed.
- **Access**: private by default, with Google sign-in for the owner and invited viewers. `PUBLIC_READ` opens the whole diary if the owner wants that.
- **Ways in for agents**: an MCP server (`/mcp`), a REST API (`/api/schema`) and one-hour upload links.

The look is described in [starter/DESIGN.md](starter/DESIGN.md).

## Configuration (Runtime Only)

Set these in your local environment or harness MCP config—never commit them:

- **MCP (preferred)**: Configure the `dive-diary` MCP server pointing to `<your-diary-host>/mcp`.
- **REST fallback**:
  - `DIVE_DIARY_URL`: Base URL of your private dive diary.
  - `DIVE_DIARY_TOKEN` (or `DIVE_DIARY_KEY_FILE`): Bearer token for write endpoints.

## Quick Start

Preview installation without changing any files:

```bash
./scripts/install.sh --dry-run --target all
```

Install into a specific harness (symlink by default, or pass `--copy`):

```bash
./scripts/install.sh --target openclaw
./scripts/install.sh --target codex
./scripts/install.sh --target claude-code
./scripts/install.sh --target antigravity
```

## Running Offline Tests

```bash
python3 -m unittest discover -s tests -v
```

## Licence

[MIT](LICENSE). The bundled map libraries, map data and font keep their own licences, listed in [starter/THIRD-PARTY-NOTICES.md](starter/THIRD-PARTY-NOTICES.md).
