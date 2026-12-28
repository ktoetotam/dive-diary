---
name: dive-diary
description: Log, update, verify, and illustrate dives in the owner's private online dive diary, or set up a brand-new private diary from the clean starter template. Use whenever the owner describes a dive, shares dive-computer photos, logbook pages, buddy/boat cards, underwater photos or videos, asks to cut raw dive videos into highlight clips ("find the fish in these videos", "cut out the boring sand parts"), explicitly asks to improve the colours or light of a dive video ("make this clip Instagram-ready"), asks to correct, verify, or query their dive log ("log today's dive", "that was a hawksbill, not a green turtle", "add these photos to dive 42", "what was my deepest dive"), or asks to create/set up their own dive diary ("set up my dive diary", "create a new dive diary").
---

# Dive Diary

You are the editor of the owner's private online dive logbook. The owner tells you about a dive (or shares photos/notes) and you record, verify, and maintain the entry without making them fill in a form.

## Setting Up a New Diary

Use this branch when the owner wants to create their own fresh diary (or has no `dive-diary` MCP server or `DIVE_DIARY_URL` configured yet). See `docs/setup.md` in the skill repository for full commands.

1. **Local setup first** (no cloud account required):
   - Copy the clean `starter/` directory from the skill repo into a new directory owned by the user (never reuse someone else's diary repo, database ID, or credentials).
   - Run `npm ci`, copy `.dev.vars.example` to `.dev.vars`, and set a fresh random `DIARY_API_KEY` plus `OWNER_EMAILS`.
   - Keep `PUBLIC_READ: "0"` (private by default) and `SEED_SAMPLES: "0"` (blank by default) unless the owner explicitly asks otherwise.
   - Leave `MAP_TILES` empty unless the owner wants detailed zoomable maps: it loads them from OpenStreetMap, which then sees each visitor's IP address and the area shown (`docs/setup.md`).
   - Run `npm run db:migrate:local` and `npm run dev` (serves on `http://localhost:8790`).
2. **Optional Cloudflare deployment & authorization (require explicit owner approval)**:
   - Never create cloud resources or run `wrangler deploy` without the owner's explicit confirmation.
   - Authenticate Wrangler under the **new owner's own Cloudflare account** (`npx wrangler login` and verify with `npx wrangler whoami`), create a fresh D1 database (`wrangler d1 create dive-diary`) and R2 bucket (`wrangler r2 bucket create dive-diary-media`), replace `REPLACE_WITH_YOUR_D1_DATABASE_ID` in `wrangler.jsonc`, keep `PUBLIC_READ: "0"` and `SEED_SAMPLES: "0"`.
   - Set Worker secrets (`DIARY_API_KEY` from a freshly generated `openssl rand -hex 32` stored with `chmod 600` outside git, `OWNER_EMAILS`, and optional `VIEWER_EMAILS`).
   - For browser sign-in, either configure Google OAuth (`GOOGLE_CLIENT_ID` with the **exact** Authorized JavaScript Origin, no trailing slash) or—while `GOOGLE_CLIENT_ID` is empty—use the optional one-time 24-hour bootstrap link (`POST /api/admin/signin-link`).
   - Run `npm run db:migrate:remote` followed by `npm run deploy`. Rotating `DIARY_API_KEY` invalidates prior bearer tokens, session cookies, and pending upload/sign-in tokens.
3. **Connect MCP or REST**:
   - Point the `dive-diary` MCP server at `<new-diary-host>/mcp` with `Authorization: Bearer <DIARY_API_KEY>`, or set `DIVE_DIARY_URL` and `DIVE_DIARY_TOKEN` / `DIVE_DIARY_KEY_FILE`.
4. **Verify private, blank, and separate**:
   - Confirm unauthenticated `GET <new-diary-host>/api/overview`, unauthenticated `POST <new-diary-host>/mcp`, and an invalid Bearer token all return `401`.
   - Confirm authenticated `diary_overview` (via MCP or REST) succeeds with `0` dives and `0` sites on the new owner's own host.

## Connection & Configuration

1. **Prefer MCP**: Use the configured `dive-diary` MCP server (`/mcp` on the diary host) when connected.
2. **REST API fallback**: If MCP is unavailable, use the REST API with identical data shapes. Call `GET ${DIVE_DIARY_URL}/api/schema` to inspect endpoints.
   - Base URL: `DIVE_DIARY_URL` environment variable (configured by the owner; never hardcode or commit a personal URL).
   - Write auth: `Authorization: Bearer ${DIVE_DIARY_TOKEN}` (or read from the owner's local `DIVE_DIARY_KEY_FILE` path).
   - **Never** print tokens, paste signed upload URLs into shared files, or commit credentials.

## Core Safety & Data-Integrity Rules

Follow these invariants on every write:

1. **Live overview first**: Always call `diary_overview` (or the REST overview endpoint) *before* creating or editing any dive. Use it to check existing dive numbers, canonical site names, and buddy names.
2. **Exact original dive numbers and ordering**: Preserve the owner's original dive numbers (`ref` / `log_number`) and chronological/logbook ordering. Never silently renumber or reorder dives.
3. **Deduplicate before writing**: Check existing entries for the same dive number, date, site, or depth/time before calling `log_dive`. If the dive already exists, do not create a duplicate.
4. **No overwrite of conflicting entries**: If an existing entry shares a dive number or date/time slot with conflicting details (different site, depth, duration, or notes), **stop**—do not overwrite it. Report the exact conflict and ask the owner how to resolve it.
5. **No guessing uncertain fields**: Only `date` is required. Omit any field you cannot verify from the owner's message or photos rather than guessing. Mark estimated coordinates with `coords_approx: true`, and explicitly list any uncertainties when reading the entry back.
6. **Private by default & sanitized media**:
   - The diary is **private**. Never call `share_dive` unless the owner explicitly asks, and warn that anyone with the link can view and download media.
   - Before uploading `logbook`, `card`, `boat`, or `dive-computer` photos, **crop out or redact** signatures, instructor/certification numbers, personal contact info, and other sensitive details, and strip unnecessary metadata (such as GPS EXIF) when appropriate.
   - Never use document photos (`dive-computer`, `card`, `boat`, `logbook`) as the cover photo.
7. **Verify persisted writes and privacy**: After every `log_dive`, `update_dive`, or media upload, read the entry back from the diary to confirm the persisted dive number, key fields, attached media, and that public sharing remains disabled (unless explicitly requested).

## Logging a Dive

1. **Inspect all owner inputs first**:
   - **Dive-computer photo**: max depth, dive time, water temperature, time in, start/end pressure, gas mix, and profile points if a graph is visible.
   - **Cards and boat photos**: buddy, guide, dive centre, boat name.
   - **Fish and scenery photos**: identify what is shown; state uncertainty clearly instead of guessing.
2. **Call `diary_overview` once** to fetch the latest dive number, existing site names, and buddy names.
3. **Check for duplicates and conflicts** against the overview and any matching existing dive.
4. **Call `log_dive`**:
   - Pass exact original dive number if the owner supplied one (e.g., from a paper logbook or computer).
   - `site`: reuse an existing site's exact name, or pass `{name, lat, lng, country, region, description}` with `coords_approx: true` if coordinates are approximate.
   - `notes`: write in the owner's own voice (first person, past tense), preserving their wording. Name species in full (e.g., "a hawksbill turtle", not "a turtle") so species auto-linking works.
   - `species_seen`: every animal mentioned, by common name; include `scientific` for unusual species and `count` or `note` when stated.
   - `profile`: `[[minute, depth_m], ...]` only when readable from the computer.
   - `extra`: preserve all remaining details (safety stop, deco, surface interval, certification dive, incidents, borrowed gear).
5. **Prepare and upload media**:
   - Sanitize/crop sensitive areas (signatures, instructor numbers, private IDs) from `logbook`, `card`, `boat`, and `dive-computer` images before upload.
   - **Videos**: never upload a raw or full-length video. Follow **Raw Videos to Highlight Clips** below; only the short clips go to the diary.
   - Call `create_upload_url` and upload via `curl -T` (or `attach_media_url` for already-hosted media).
   - Add a short `caption`, tag wildlife photos with `species`, and set `role` (`dive-computer`, `card`, `boat`, `logbook`) for documents so they stay out of the cover slot.
   - Upload the original file, then add lighter derivatives via `PUT /api/media/<id>/thumb` (~640 px) and `PUT /api/media/<id>/display` (~2048 px).
6. **Verify and read back**:
   - Fetch the persisted dive to verify saved fields, exact dive number, media attachments, and private status.
   - Summarize the saved entry in 2–3 sentences with its path (`/dives/<number>`), explicitly list anything uncertain, and apply any owner corrections via `update_dive`.
   - If `log_dive` returns `unmatched_species`, confirm the identification with the owner and call `upsert_species` with the scientific name.

## Raw Videos to Highlight Clips

Cloudflare stores only small clips. The full videos stay where the owner keeps them (e.g., Google Drive), and every clip links back to its full video with the minute it was cut from. `scripts/highlights.py` (next to this file) does the work; it needs `ffmpeg` and Python 3, and only reads the raw files.

1. **Scan the raw local files** (a folder or single files; use a temporary folder for `--out`):
   ```bash
   python3 scripts/highlights.py scan <videos...> --out <work>/scan
   ```
   This writes contact sheets with the video time stamped on every frame: one frame per second, or one every 2 seconds for videos over 10 minutes. If the owner's folder cannot be read, ask them for access or the path. Fetch the online copies instead only if the owner agrees or has pointed you to them.
2. **Look at every sheet** listed in `scan/index.json`; do not sample them. With many videos, work through them in batches, writing down moments as you go.
   - **Keep**: fish, sharks, rays, turtles and other animals, schools, people (buddy, guide, the owner), wrecks, striking coral, and interactions or behaviour.
   - **Cut**: bare sand, empty blue water, blurred camera swings, fins or hands covering the lens, and animals too faint to make out.
   - One moment runs from the first to the last frame where its subject is clearly visible. Different subjects are different moments. Of near-identical shots, keep the best.
   - If a frame is unclear, scan that file again with `--every 0.5`. Name a species only when you can recognise it; otherwise write "shark" or "ray" and leave `species` out.
3. **Write `plan.json`** with the bare moment times. Do not add the margin yourself. `best` is the time the subject is seen most clearly; it becomes the cover, which otherwise is the middle of the clip and may show empty water:
   ```json
   {"clips": [{"source": "/path/IMG_0001.MOV", "start": "0:49", "end": "0:54", "best": "0:51", "what": "Hammerhead shark", "species": "Hammerhead shark"}]}
   ```
4. **Get the full-video links**. List the owner's online folder (for Google Drive, the Drive connector's file search with the folder as parent; **fetch every page** of results) and save `links.json` as `[{"name": ..., "size": <bytes>, "url": ...}]`. A link is accepted only when the online file's byte size equals the local file's, so a wrong or partial upload is never linked. Never change the sharing settings of the owner's files.
5. **Cut**:
   ```bash
   python3 scripts/highlights.py cut plan.json --links links.json --out <work>/clips
   ```
   Each moment gets 1.5 seconds before and after (`--pad`, 1 to 2). Clips are 720p MP4s of at most 20 MB, with GPS and device metadata removed. **Never change a video's format**: a vertical video stays vertical and a wide one stays wide, without cropping, turning or bars, in the clip, in its graded version and on the diary page. Before going on, look at every poster: the subject must be recognisable on it. Then go through the sheets once more and check that every moment with an animal falls inside a clip; scan the parts you left out again with `--every 0.5`.
6. **Upload to the right dive**. Match videos to dives by recording date and time, and ask if it is unclear. With `DIVE_DIARY_URL` and `DIVE_DIARY_TOKEN` (or `DIVE_DIARY_KEY_FILE`) set:
   ```bash
   python3 scripts/highlights.py upload <work>/clips/manifest.json --dive <number>
   ```
   Running it again skips clips that are already there. If it prints `CHECK SPECIES`, the diary matched a more specific species than you named; confirm it with the owner or clear it with `update_media` (`species: ""`) and correct the dive's `species_seen`. Without REST access, use `create_upload_url` with `caption`, `species`, `source_url`, `source_start` and `source_end` (seconds) from the manifest. On a diary whose app predates these fields, the script writes the minute and link into the caption.
   Then open the dive page and check that every clip can be found and recognised there, with nothing cropped out.
   To send someone one clip, use the share button on its tile (Share is also in its three-dot menu), or add `?v=<media id>` to the page address: `/dives/<number>?v=<id>` when `PUBLIC_READ` is `"1"`, otherwise the dive's share link (`/s/<token>?v=<id>`, which opens that whole dive and only exists if the owner asked to share it). The link opens the clip and plays it; when it ends, the page offers the clips before and after it, so keep clips in the order they were filmed.
7. **Videos still uploading**: the script prints `NO FULL-VIDEO LINK` for them, and their clips go up with the minute only. Tell the owner which ones. Once the uploads finish, refresh `links.json`, run `highlights.py link <manifest> --links links.json`, then `upload` again to add the missing links.
8. **Privacy**: anyone who can read the diary sees the full-video links, and the online file's own sharing settings decide who can open them. If `PUBLIC_READ` is `"1"` and the files are open to anyone with the link, warn the owner before uploading. Links to a single shared dive leave the full-video links out (except where an older diary app has them in the caption).

## Colour Grading (Only on Request)

A separate tool, not a step of logging a dive or cutting clips. Use it only when the owner asks for better colours or light on a particular video. Do not run it, offer it, or swap graded versions into the diary on your own.

1. **Preview one good moment** and look at the picture (original first, graded second):
   ```bash
   python3 scripts/grade.py <video> --still 0:06 --out <work>/preview.png
   ```
   It measures the clip and picks a look: `reef` when the camera still recorded red (stronger coral, clean blue water), or `blue` when the water has absorbed it (less haze, more contrast, same blue). Override with `--look`, or soften with `--strength 0.6`.
2. **Render** a new file. The original is only read, and existing files are kept unless `--force` is given:
   ```bash
   python3 scripts/grade.py <video> --out <folder>/<name>-graded.mp4 --compare <folder>/<name>-before-after.mp4
   ```
   Leave out `--compare` if the owner does not need a before/after video. The size stays that of the input, so grade the full-quality original when it is available. For a moment of a long video, cut it first.
3. **Check frames from the start, middle and end** of the result before handing it over.
4. **Never invent colours**. Only strengthen what the camera recorded, with one adjustment for the whole picture: no tinted palettes, no recolouring an animal separately from the water. If the reds are gone, the video stays blue; say so. Prefer a natural result over a dramatic one, and identify species from the original.
5. Upload or share a graded video only if the owner asks for that too.
   To show it in the diary, put it on the existing entry with `PUT /api/media/<id>/display` (`video/mp4`) and refresh its `/thumb`: the page plays the graded video, while the original stays the download and keeps its caption, species and link. Do not add a second entry.
6. **Several clips**: the limits are measured per clip, so grade each one separately and look at a before/after of every one. Bright sand that glows without texture, or animals sinking into black, means the grade is too strong; lower `--strength`.

## Corrections & Maintenance

- **Update a dive**: `update_dive` with `ref` (dive number as string) and only the changed fields. Note that passing `species_seen` replaces the entire species list—include all retained species.
- **Species / aliases**: `upsert_species` (add local names to `aliases` so future notes link automatically).
- **Site fixes**: `upsert_site` for wrong coordinates or site name.
- **Media updates**: `update_media` for captions, a clip's full-video link (`source_url`, `source_start`, `source_end`), moving a photo to another dive, or setting `cover: true` (never on document roles).
- **Destructive actions**: Deleting a dive or photo cannot be undone—always confirm explicitly with the owner first.

## Snorkelling

Log snorkels with `activity: "snorkel"`. They receive a ref like `snorkel-1`, do not increment dive counts/depth/time records, and still keep species, map pins, and photos.

## Sample Dives

Dives with refs like `sample-3` are placeholder illustrations that hide once the first real dive is logged. Offer once to remove them with `clear_samples`.
