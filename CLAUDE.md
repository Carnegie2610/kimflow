# CLAUDE.md

Guidance for Claude Code when working in this repository.

## What this is

KimFlow is a local, single-user app that turns a reference link and the user's own clips into a finished video.
A FastAPI server on `127.0.0.1:8765` serves a React UI. `README.md` is the end-user guide.

## Commands

```bash
bash start.sh                                          # create .venv, install requirements, start the app
.venv/bin/python run.py                                # start only (KIMFLOW_PORT, KIMFLOW_NO_BROWSER=1 for no window)
.venv/bin/python -m unittest tests.test_kimflow        # all tests; online services are faked, FFmpeg is real
.venv/bin/python -m unittest tests.test_kimflow.Pieces.test_links   # one test
node --test tests/dashboard.test.mjs                   # the dashboard's server side
cd frontend && npm install && npm run build            # rebuild the UI into frontend/dist
cd frontend && npm run dev                             # Vite dev server, proxies /api to port 8765
```

`frontend/dist` is committed because users run the app without Node. Rebuild and commit it with any change in
`frontend/src`.

## Architecture

- Steps run in the order of `db.STEPS`: transcript, script, voice, assemble, export, publish. Each has a module in
  `backend/steps/` (`thumbnail.py` supports publish).
- `backend/pipeline.py` runs the steps on a single worker thread. Statuses are
  `todo -> queued -> running -> review -> approved`, or `error`. A step needs all earlier steps approved, and
  finishing or editing one resets the later ones.
- Step functions take `(video, progress)` and return a dict of values to save on the video. Publish is not in
  `pipeline.RUN`: it only starts when the user presses Upload.
- `backend/db.py` stores each video as a JSON document in SQLite, with its files in `data/videos/<id>/`.
  Change videos through `db.update`, which holds the lock.
- `frontend/src/`: `Home.jsx` lists the videos, `Video.jsx` is the frame around a step (step list, top buttons), `Steps.jsx`
  has the steps, `Clips.jsx` the timeline, and `ui.jsx` the shared controls. `cues`, `readRatio`, `pixels` and
  `exportOptions` repeat rules from `backend/`, so change both sides together.
- `backend/settings.py` holds `DEFAULTS`, including prompts and model names. `save` ignores unknown keys, so a new
  setting must be added there.
- `packaging/build.ps1` and `kimflow.iss` make the Windows installer, with its own Python. `.github/workflows/windows.yml`
  builds it, installs it and runs `packaging/smoke.py` against it. An `installed.txt` beside `run.py` moves the data to
  `%LOCALAPPDATA%\KimFlow` and the media to `%USERPROFILE%\KimFlow`. Windows can block writing to Videos, Documents and the
  desktop, so nothing may depend on those.
- `backend/updates.py` offers the newest GitHub release to the installed app, downloads it and hands over to the installer,
  which waits for KimFlow to end (`/WAITFOR`) and opens it again. `.github/workflows/release.yml` publishes a release when the
  user runs it. `packaging/update_smoke.py` tries a real update, with `KIMFLOW_UPDATE_URL` pointing at a pretend GitHub.
- `backend/usage.py` counts openings, finished steps and failures, and sends them to `site/api/usage.mjs` once the page has
  shown the notice, unless the user turns it off. Vercel runs `site/api/` (no packages; storage is Redis, through Upstash's web address or a `redis://` one) and `site/dashboard/` shows the numbers to whoever has
  `DASHBOARD_PASSWORD`. `ADDRESS` in `usage.py` is empty until the site's address is known, and then nothing is asked or sent.
- `site/` is the public download page, plain HTML without a build step. `.github/workflows/pages.yml` puts it on GitHub Pages when
  it changes on master. Its download button always gives the newest release.
- The logo is `frontend/public/logo.svg`, with a simpler `icon.svg` for tiny sizes. `site/` has copies of both, and
  `packaging/kimflow.ico` is the Windows version, so change them together.
- `backend/desktop.py` shows the app window: pywebview with WebView2 on Windows, Chrome's app mode on Linux, and the
  normal browser if neither works. `run.py` serves on a second thread and ends the process when the window closes.
- `backend/llm.py` tries Gemini first, then OpenAI. `backend/ff.py` wraps the FFmpeg from `imageio-ffmpeg`.

## Rules

- Raise `StepError` with a plain, actionable message for problems the user can fix; the API returns it as a 400.
- Keep the `only_this_page` middleware in `backend/main.py`: it checks the host and requires `x-kimflow: 1` on writes.
- Never send saved API keys to the UI (`settings.public` blanks them), and never commit `data/`, which holds keys.
- Never add links, titles, texts, file names or error messages to the usage numbers, and never send any before the
  notice was shown or after it was turned off.
- Never publish a release without an explicit user action: every installed app offers it to its user.
- Never upload to YouTube without an explicit user action.
- Keep Linux and Windows working: `start.sh` and `start.bat` should stay in step.
  On Windows an open file cannot be replaced or deleted, so use `db.replace` for files the browser may be playing.
  The installed app has no console: pass `**ff.HIDDEN` to every subprocess, or a black window appears.
- Tests must set `KIMFLOW_DATA` to a temporary folder before importing `backend`.
