# KimFlow

Turns one reference link and your own clips into a finished video. It runs on your PC and opens in your browser.

## Start it

- **Linux:** open a terminal in this folder and run `bash start.sh`
- **Windows:** double-click `start.bat`

The first start downloads what it needs and takes a few minutes. You need Python 3.10 to 3.13.
KimFlow then opens at http://127.0.0.1:8765. Keep the terminal open while you use it, and press Ctrl+C to stop.

## Before your first video

1. Open **Settings** and paste one key, either OpenAI or Gemini. One is enough for scripts and voice.
2. Put clips and images in the `library` folder, with one folder inside it per topic.
3. Put music you have the rights to in the `music` folder (optional).

You can point KimFlow at other folders in Settings.

## The six steps

| Step | What happens | If it goes wrong |
|---|---|---|
| 1 Transcript | Reads the captions. If there are none, it listens to the audio on your PC (Whisper) | Paste the transcript or upload the audio |
| 2 Script | Lists the ideas, then writes a new script in your style and checks for copied phrases | Copy the prompt into any AI chat and paste the answer |
| 3 Voice | Speaks the script | Choose another voice or upload your own audio |
| 4 Clips | Picks random clips with transitions. You can swap, reorder, add and remove | Pick again |
| 5 Export | Makes the horizontal video and the Short, with music and subtitles | Export again |
| 6 Publish | Title, description, tags, thumbnail and upload | Save the video and upload it in YouTube Studio |

Every step waits for your approval. Tick **Auto-continue** on a step to skip its review.
KimFlow never uploads by itself: you always press Upload.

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

## Good to know

- **Costs:** OpenAI uses your credit. Gemini has a free tier, and Google may use free-tier content to improve its products.
- **AI voice notice:** KimFlow adds a line to each description saying that the voice is AI-generated. You can change it in Settings.
- **Edge voices:** they need no key, but they are an unofficial service. Use them for testing, not for your channel.
- **Your data:** videos, settings and keys are in the `data` folder. Do not share that folder.
- **YouTube stops working?** Run `.venv/bin/python -m pip install -U "yt-dlp[default,deno]"`, because YouTube changes often.

## For developers

- `backend/steps/` has one file per step, and each step saves its result in `data/videos/<id>/` for the next one.
- `backend/pipeline.py` runs the steps, `backend/main.py` is the FastAPI server and `frontend/src/` has the React screens.
- After changing the screens, run `npm install && npm run build` in `frontend`.
- Tests: `.venv/bin/python -m unittest tests.test_kimflow`
