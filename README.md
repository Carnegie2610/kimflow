# KimFlow

Turns one reference link and your own clips into a finished video. It runs on your PC.

Download page: https://carnegie2610.github.io/kimflow/

## Start it

- **Linux:** open a terminal in this folder and run `bash start.sh`
- **Windows:** download [KimFlow-Setup.exe](https://github.com/Carnegie2610/kimflow/releases/latest/download/KimFlow-Setup.exe) and run it, then open KimFlow from the desktop or the Start menu. It works on 64-bit
  Windows 10 and 11, and you do not need Python or an administrator password.

On Linux you need Python 3.10 to 3.13, and the first start downloads what it needs, which takes a few minutes.
KimFlow opens in its own window, and closing the window stops it. On Linux the window needs Chrome or Chromium. Without
one, KimFlow opens in your normal browser. The YouTube sign-in always opens in your normal browser.

**Windows says "Windows protected your PC"?** The installer is not signed with a paid certificate yet, so Windows does
not know it. Press **More info**, then **Run anyway**. Only do this with an installer you got from this project.

## Updates

On Windows, KimFlow asks GitHub for a newer version each time it opens. If there is one, it shows what is new and how big
the download is, and you choose **Update now** or **Later**. You can keep working during the download, and a download that
stops goes on from where it was. Then press **Restart and install**. Your videos, settings, keys and clips stay.
**Settings**, then **Updates and models**, shows your version and has a button to check again.

On Linux, run `git pull` in this folder and start KimFlow again.

## Before your first video

1. Open **Settings**, then **AI services**, and paste one key, either OpenAI or Gemini. One is enough for scripts and voice.
2. Put clips and images in the `library` folder, with one folder inside it per topic.
3. Put music you have the rights to in the `music` folder (optional).

On Windows these folders are in `KimFlow` in your user folder, for example `C:\Users\Ana\KimFlow`. If you used an
earlier version, they stay in `Videos\KimFlow`. The Start menu has a shortcut called **My clips and music**.
You can point KimFlow at other folders in Settings.

## The six steps

| Step | What happens | If it goes wrong |
|---|---|---|
| 1 Transcript | Reads the captions. If there are none, it listens to the audio on your PC (Whisper) | Paste the transcript or upload the audio |
| 2 Script | Lists the ideas, then writes a new script in your style and checks for copied phrases | Copy the prompt into any AI chat and paste the answer |
| 3 Voice | Speaks the script | Choose another voice or upload your own audio |
| 4 Clips | Picks clips that fit what is being said, with transitions. You can swap, reorder, add and remove | Swap the clip, or pick again |
| 5 Export | Makes the horizontal video, the Short, a square one or your own shape, with music and subtitles | Export again |
| 6 Publish | Title, description, tags, thumbnail and upload | Save the video and upload it in YouTube Studio |

Every step waits for your approval. Tick **Approve this step for me** on a step to skip its review.
KimFlow never uploads by itself: you always press Upload.

## Your own aspect ratio

In the Export step, choose **Custom** and type the two numbers, for example 4 and 5, or 2.35 and 1. Any shape between 4:1
and 1:4 works. KimFlow works out the size in pixels from the quality you chose. To use the same shape for every new video,
set it in **Settings**, then **Export**.

## Connect YouTube

You do this once. It is free.

1. Go to https://console.cloud.google.com and create a project.
2. Search for **YouTube Data API v3** and press **Enable**.
3. Open **Google Auth Platform**, fill in the app name and your email, choose **External**, and add your own Google
   account under **Test users**.
4. Under **Clients**, create a client of type **Desktop app** and download its JSON file.
5. In KimFlow, open **Settings**, then **YouTube channels**, upload that file and press **Connect a channel**.
   Connect again for each extra channel.

While the Google project is in "Testing", Google may sign you out after 7 days. Just connect again.

## How clips are matched

The first time KimFlow uses a clip or image, it sends one small picture of it (four moments, for a clip) and its file name
to your AI service, and saves a one-line description on your PC. The clip itself is never sent for this. After that, only the script and
the descriptions are sent for each video. KimFlow looks at up to 240 new files per video, and at the rest next time.

- Without an AI key, or when the service does not answer, KimFlow compares the script with file and folder names. Names
  like `farmer picking mangoes.mp4` help a lot then.
- **No good match in these folders** (a red **!** in the timeline) means nothing fitted that sentence. Add a clip about it, or swap it.
- Choose **Random** under "How to pick" (press **Folders** in the Clips step) to send nothing and pick like before.

## Good to know

- **Costs:** OpenAI uses your credit. Gemini has a free tier, and Google may use free-tier content to improve its products.
- **AI voice notice:** KimFlow adds a line to each description saying that the voice is AI-generated. You can change it in Settings.
- **Edge voices:** they need no key, but they are an unofficial service. Use them for testing, not for your channel.
- **Your data:** videos, settings and keys are in the `data` folder on Linux, and in `%LOCALAPPDATA%\KimFlow` on Windows.
  Do not share that folder. Updating or removing KimFlow on Windows keeps it, and keeps your clips.
- **Usage numbers:** KimFlow tells its maker how it is used, and shows a notice with an off switch before it starts. It sends a
  random number for your installation, the KimFlow version, Windows or Linux, how often KimFlow is opened, which steps finish
  and where a step fails. The maker also sees the country. It never sends links, titles, scripts, file names or keys, and
  your internet address is not kept. Turn it off in **Settings**, then **Updates and models**.
- **YouTube stops working?** Open **Settings**, then **Updates and models**, and press **Update the YouTube reader**, because YouTube changes often.
- **Something went wrong?** `kimflow.log`, in the same folder as your data, has the details.

## Release a new version

Merging a change does not reach anyone by itself. When you want everyone to get it:

1. Open [Release a new version](https://github.com/Carnegie2610/kimflow/actions/workflows/release.yml) and press **Run workflow**.
2. Write in one or two sentences what is new, and press the green **Run workflow** button.

GitHub picks the version number, builds the installer, tries it on a real Windows machine and publishes it only if
everything works. That takes about half an hour. From then on KimFlow offers it to everyone, and the download link above
gives the new version.

## See how KimFlow is used

The private dashboard is at `/dashboard` on the download page's address. It needs the page to be on Vercel, set up once:

1. In the Vercel project, open **Storage**, create a **Redis** or **Upstash for Redis** database on the free plan and connect it to the project.
2. Open **Settings**, then **Environment Variables**, and add `DASHBOARD_PASSWORD` with a password of at least 12 characters.
   Only people with this password can see the numbers. Do not use a password you use somewhere else.
3. Open **Deployments** and redeploy the newest one, so that it picks up both.
4. Put the address in `ADDRESS` in `backend/usage.py`, for example `https://your-page.vercel.app/api/usage`, and release a new version.

People appear once they have opened that version, unless they turn sharing off.

## For developers

- `backend/steps/` has one file per step, and each step saves its result in `data/videos/<id>/` for the next one.
- `backend/pipeline.py` runs the steps, `backend/main.py` is the FastAPI server and `frontend/src/` has the React screens.
- After changing the screens, run `npm install && npm run build` in `frontend`.
- `packaging/` makes the Windows installer. GitHub builds it and tries it on a real Windows machine for every pull
  request: open the **Actions** tab, choose a run, and download **KimFlow-Setup**.
- On Windows you can also run the source code with `start.bat`, which needs Python 3.10 to 3.13.
- Tests: `.venv/bin/python -m unittest tests.test_kimflow` and `node --test tests/dashboard.test.mjs`
