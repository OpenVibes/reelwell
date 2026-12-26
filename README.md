<p align="center">
  <img src="site/assets/icon.svg" width="96" height="96" alt="Reelwell icon: a film frame with a play button">
</p>

<h1 align="center">Reelwell</h1>

<p align="center">
  <b>Every cut, one room.</b><br>
  A self-hosted library for the videos you and your AI agents render: every version of a film together, side by side, and one click from a new cut.<br>
  Runs in one Docker container on your own server. No cloud, no copies of your renders, no telemetry.
</p>

<p align="center">
  <a href="https://reelwell.servewell.site/"><b>Website</b></a> ·
  <a href="#run-it">Run it</a> ·
  <a href="#connect-your-agents">Connect your agents</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="#security-and-privacy">Security</a>
</p>

<p align="center">
  <a href="https://github.com/OpenVibes/reelwell/releases/latest/download/Reelwell_demo.mp4">Watch the 62-second launch film (MP4)</a>
</p>

<p align="center">
  <img src="site/assets/shots/library.webp" width="100%" alt="The Reelwell library: six video projects as poster cards, each with a take count, its length, and a badge saying whether it plays on this server">
</p>

You render a lot of video now. An agent cuts a launch film, you ask for a tighter intro, it renders again, and after an afternoon there are eleven files called `final_v3_really.mp4` spread over two computers. Reelwell keeps them in order. Each film is a project, each render is a version inside it, and the files stay exactly where they were rendered: Reelwell stores where they are, makes a poster, and streams them to your browser or phone. When you want a different cut, its editor trims, joins and fades versions with FFmpeg and saves the result as the next version.

## Features

**Library**
- **Files stay where they live.** Reelwell stores a `(host, path)` reference, not a copy. A file on the server streams with HTTP Range requests (seeking works); a file on another computer, such as your Mac, keeps its poster and details and shows as unavailable instead of broken.
- **Every version together.** Renders of one film are versions (takes) in one project, numbered v1, v2, v3… with a label, notes, length, size, frame rate and the tool that made them.
- **Collections.** Group projects by theme, such as every app launch film, your Blender renders or family videos. A project can sit in several collections; each one shows a mosaic of its posters. Deleting a collection never deletes its projects.
- **Find things.** Search titles, descriptions, tags, collection names, take labels, notes and paths, and filter by where files live: on the server, rendered or uploaded here, or references to another computer.
- **Uploads too.** Drop in an MP4, MOV, MKV, WebM or M4V file (up to `REELWELL_MAX_UPLOAD_MB`, 1024 MB by default) when a render isn't on the server yet.
- **Nothing is lost by a misclick.** Deleting a take moves it to a trash; `POST /api/v1/takes/<id>/restore` brings it back.

**Watching and comparing**
- **Watch any version.** One player, a version list beside it, and every detail of the take underneath.
- **Compare in sync.** Put 2 to 4 versions on screen and play, pause and scrub them together, to see what actually changed between cuts.

**On your phone**
- **An Android app.** Sign in to your server, browse projects and collections, and watch any take stored on the server, full screen in landscape or portrait. Switching versions lands on the same moment in the other cut.
- **Compare on the go.** Two versions stacked on one clock, scrubbed and stepped together, with a switch for whose sound you hear.
- **Keep it tidy from anywhere.** Star, rename, annotate and trash takes (with undo), manage collections and API keys, and upload a video from the phone as the next take. The editor stays in the web app.

**Editing**
- **A timeline that renders with FFmpeg.** Pick clips from any versions in the project, set in and out points, split at the playhead, reorder, change speed (0.25× to 4×) and volume, add text overlays and fades, and normalise loudness to -14 LUFS.
- **Output is a new version.** The render (H.264 + AAC, 1920×1080, `+faststart`) lands in the same project as the next take. The originals are never touched.

**Agents**
- **Built for agents.** Claude Code, Codex, Antigravity or any MCP client connects to `/mcp` over Streamable HTTP with an `rwk_` key. Fifteen tools: `list_projects`, `create_project`, `register_video`, `list_takes`, `update_take`, `delete_take`, `render_edit`, `changes`, `recent_activity`, and for collections `list_collections`, `create_collection`, `add_to_collection`, `remove_from_collection`, `update_collection`, `delete_collection`.
- **An agent's render registers itself.** Tell your agent to call `register_video` after every render, and the film appears in the right project with its version number, notes and poster. Pass `collection` too and a new project is filed straight into that collection.
- **Activity.** Every change is logged with where it came from (`web`, `api` or `mcp`), so you can see what your agents added and when. Agents can also relabel, annotate and star takes with `update_take`.

<table>
  <tr>
    <td width="50%"><img src="site/assets/shots/compare.webp" alt="Compare mode: the first cut (blue) and the final (teal) of the same launch film side by side with one shared play bar"><br><sub><b>Compare.</b> Two to four versions, played and scrubbed together.</sub></td>
    <td width="50%"><img src="site/assets/shots/editor.webp" alt="The editor: a preview with a title caption overlay, render settings, and a two-clip timeline built from two versions"><br><sub><b>Editor.</b> Clips from any version, rendered with FFmpeg as the next take.</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="site/assets/shots/hosts.webp" alt="A teaser project: version 2 plays from the server, version 1 is marked as stored on a Mac and unavailable here"><br><sub><b>Two hosts.</b> Server files stream; other computers' files stay tracked.</sub></td>
    <td width="50%"><img src="site/assets/shots/activity.webp" alt="The activity log: takes added over MCP and from the web, each with its project, label and file path"><br><sub><b>Activity.</b> Every take an agent registers, with its path and source.</sub></td>
  </tr>
</table>

<sub>Screenshots show a demo server with made-up projects and generated test films.</sub>

## Run it

You need a Linux server with Docker and Compose v2. FFmpeg comes inside the image.

1. Get the code and make a settings file:

   ```bash
   git clone https://github.com/OpenVibes/reelwell.git
   ```

   ```bash
   cd reelwell/server && cp .env.example .env
   ```

2. So that renders on the server can stream without being copied, mount the folder they live in. In `server/.env`, set both of these to your home folder (or any folder that holds your renders):

   ```bash
   REELWELL_HOST_MEDIA_DIR=/home/you
   REELWELL_HOST_PREFIX=/home/you
   ```

   It is mounted read-only. Reelwell never changes or deletes your files.

3. Start it:

   ```bash
   docker compose up -d --build
   ```

Open `http://<server>:8880` and create your account. The first account is the owner, and registration closes right after it. Then add a video with **+ Add video**: give the path of a file on the server, or upload one.

Reelwell serves plain HTTP. Keep it on a private network such as Tailscale or WireGuard, or put it behind a TLS reverse proxy; don't open port 8880 to the internet.

### Settings

| Variable | Default | What it does |
|---|---|---|
| `REELWELL_PORT` | `8880` | Port the server listens on. |
| `REELWELL_BIND` | `0.0.0.0` | Address to listen on. Use `127.0.0.1` behind a reverse proxy. |
| `REELWELL_REGISTRATION` | `closed` | `closed`: only the first account can be created. `open`: anyone who can reach the server can sign up. |
| `REELWELL_MAX_UPLOAD_MB` | `1024` | Largest file the upload accepts, in MB. |
| `REELWELL_SESSION_DAYS` | `30` | How long a browser stays signed in. |
| `REELWELL_TZ` | `UTC` | What `today` means in a time range, for example `Europe/Berlin`. |
| `NOTIFY_URL`, `NOTIFY_KEY` | (none) | Where alerts about changes go, and the key for it. Empty: no alerts. |
| `REELWELL_HOST_MEDIA_DIR` | (none) | Folder on the server mounted read-only at `/host-media`, so server paths stream directly. |
| `REELWELL_HOST_PREFIX` | (none) | The start of server paths that maps to that folder, usually the same as `REELWELL_HOST_MEDIA_DIR`. |
| `REELWELL_HOST_MOUNT` | `/host-media` | Where the folder appears inside the container. |

Data (the database, posters, uploads and editor renders) lives in the `reelwell_data` Docker volume.

## Connect your agents

In the web app, open **AI & Keys** and create a key for each agent or computer. A key can be full or read-only, and you can revoke it there at any time.

Claude Code:

```bash
claude mcp add --transport http reelwell http://<server>:8880/mcp --header "Authorization: Bearer rwk_..."
```

Other MCP clients: point them at `http://<server>:8880/mcp` (Streamable HTTP) with the header `Authorization: Bearer rwk_...`.

Then add a line like this to your agent's instructions (`CLAUDE.md`, `AGENTS.md`, `GEMINI.md`):

> After rendering a video, register it in Reelwell with `register_video`: the project name, the full path, `host="pc"` if the file is on the Reelwell server or `"mac"` if it's on another computer, a short label, notes on what changed, and the duration, size and frame rate.

A file on another computer can't be streamed, so Reelwell needs its poster from the agent (`poster_base64`). For server files it makes the poster itself.

### What happened, and alerts

Projects, collections and takes take a time range, in the API and over MCP: `from`, `to` (a date, a time, or words such as `yesterday` and `last 7 days`) and `by=created|updated`. `GET /api/v1/takes` and `list_takes` without a project list the newest takes of all projects. `changes` (`GET /api/v1/changes`) tells what you and your agents made, changed or deleted in that range, without any file path. The rules are in [docs/CHANGES.md](docs/CHANGES.md).

With `NOTIFY_URL` and `NOTIFY_KEY` set, Reelwell posts an alert for what happens in the owner's library to that address (`POST /api/v1/alerts`); without them it sends nothing. All are for information, none needs an agent: `reelwell.take.created`, `.updated`, `.deleted`, `.restored`, `project.created`, `.updated`, `.deleted`, `collection.created`, `.updated` and `.deleted`. A video registered together with its new project and collection is one alert.

## How it works

```
 your agent / you                    Reelwell server                      any browser
 ────────────────                    ───────────────                      ───────────
 renders a film   ── register_video ──▶  stores (host, path),   ── stream (Range) ──▶  library
 on the server or      over /mcp         poster, details,                               compare
 another computer      or the web        version number                                 editor
                                              │
                                              └── editor render (FFmpeg) ──▶ new version in the same project
```

1. A take is a row that says where a file is: `host` plus `path`. `pc` means the file is on the Reelwell server; `mac` means another computer. Server paths are read through the read-only mount, so nothing is copied.
2. On registration Reelwell probes the file with `ffprobe` for its length, size and frame rate, and grabs a poster frame with `ffmpeg`.
3. Playback streams the original file with HTTP Range requests. There is no transcoding, so a file plays where its codec does: H.264 + AAC MP4 plays everywhere; HEVC depends on the browser.
4. The editor builds one FFmpeg filter graph from the timeline (trim, speed, volume, concat, text, fades, loudness) and renders it into the data volume as a new take.

## Security and privacy

- Passwords are hashed with scrypt. Session (`rws_`) and API key (`rwk_`) tokens are stored only as hashes.
- One owner account; registration closes after it unless you set `REELWELL_REGISTRATION=open`.
- API keys are full or read-only, named per agent, and revocable. Read-only keys can't change anything.
- Your video folder is mounted read-only. Edits are written only to Reelwell's own data volume.
- Nothing leaves your server: no telemetry, no external calls, no CDN. The web app is plain files served by the server.
- Plain HTTP: keep it on Tailscale, WireGuard or behind a TLS proxy.

### Limits

- Text overlays need an FFmpeg build with the `drawtext` filter. The Docker image has one; Homebrew's FFmpeg doesn't, so overlays fail with a clear message when you run Reelwell natively on a Mac.
- No transcoding: a file plays only where the browser supports its codec.
- One owner per server. There are no shared projects between accounts yet.

## Development

There's no build step: the web app is plain HTML, CSS and JavaScript in `reelwell/web/`.

```bash
python3 -m venv .venv && .venv/bin/pip install -e ".[test]"
```

```bash
.venv/bin/python -m pytest -q
```

```bash
REELWELL_DATA=./data REELWELL_REGISTRATION=open .venv/bin/reelwell serve --host 127.0.0.1 --port 8880
```

The tests need `ffmpeg` and `ffprobe` on your PATH. `server/deploy.sh <ssh-host>` copies the code to a server, runs the tests inside the new image, and only restarts Reelwell if they pass. `scripts/register_mac_renders.py` registers every MP4 in `~/Documents/Video Editor/Render/` on a Mac as `mac` references, grouped into projects by file name.

The Android app (Kotlin, Jetpack Compose, Android 10 or newer) is in `android/`. It needs JDK 17 or newer and the Android SDK (platform 35). `./build.sh test` runs its unit tests, `./build.sh debug` builds a debug APK, and `./build.sh release` builds a signed one once `./make-key.sh` has made a release key in `android/keystore/` (never committed; back it up, every update must be signed with it).

```
reelwell/
  app.py             FastAPI app: REST at /api/v1, MCP at /mcp, web app at /app/
  auth.py            accounts, sessions and API keys
  store.py           projects, takes, collections, trash, activity
  media.py           ffprobe, posters, path resolution
  editor.py          timeline spec -> FFmpeg filter graph
  mcp_tools.py       the fifteen MCP tools
  web/               the web app (no build step)
server/              Dockerfile, docker-compose.yml, .env.example, deploy.sh
android/             the Android app (Kotlin, Jetpack Compose)
site/                the website (GitHub Pages)
tests/               end-to-end tests with real FFmpeg
```

## License

MIT. Part of [OpenVibes](https://github.com/OpenVibes).

Claude Code, Codex, Antigravity, Tailscale and WireGuard are trademarks of their owners. Reelwell isn't affiliated with any of them.
