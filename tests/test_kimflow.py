"""One full run with stand-ins for the online services, plus checks of the fiddly parts.

Run with:  .venv/bin/python -m unittest -v tests.test_kimflow
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

TMP = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)  # Windows keeps the open database
os.environ["KIMFLOW_DATA"] = TMP.name + "/data"

from fastapi.testclient import TestClient  # noqa: E402

from backend import db, ff, llm, main, settings, updates, usage  # noqa: E402
from backend.steps import assemble, export, match, publish, script, transcript, voice  # noqa: E402

SOURCE = ("Bees are small but they do a huge job for farms all over the world. In 1990 a farmer counted 500 hives "
          "near his house. Without bees many fruits would simply never grow at all.")
STORY = ("What if breakfast vanished tomorrow? Tiny workers keep it on your table. Somebody once counted 500 homes for them "
         "beside a single farm. I think that is amazing. Look after them, and they will look after you.")


looked = []  # the pictures the pretend AI was shown


def fake_ask(prompt, light=False, images=()):
    if images:
        looked.append(images)
        return json.dumps({str(n): "bees on a flower" for n in range(1, len(images) + 1)}), "fake"
    if "<library>" in prompt:
        photo = next(line.split(".")[0] for line in prompt.splitlines() if "photo" in line)
        return json.dumps({"1": [int(photo), 999, "x"]}), "fake"
    if "JSON object" in prompt:
        return 'Sure: {"title":"Tiny workers","description":"About bees","tags":["bees","farm"],"thumbnail_text":"No more fruit?"}', "fake"
    return ("- bees matter" if "bullet points" in prompt else "**Script:**\n\n" + STORY), "fake"


def fake_speak(voice_id, text, lang, speed, dst):
    ff.run(["-f", "lavfi", "-i", f"sine=frequency=220:duration={len(text) / 15:.2f}", "-ar", 48000, "-ac", 1, dst])


class Pieces(unittest.TestCase):
    def test_links(self):
        for url in ("https://youtu.be/R73DeWquMB8?si=x", "youtube.com/shorts/R73DeWquMB8",
                    "https://m.youtube.com/watch?v=R73DeWquMB8&t=4"):
            self.assertEqual(transcript.video_id(url), "R73DeWquMB8")
        for url in ("https://evil.com/watch?v=R73DeWquMB8", "https://youtube.com/@name", "hello"):
            with self.assertRaises(db.StepError):
                transcript.video_id(url)

    def test_captions(self):
        f = lambda u: [{"ext": "json3", "url": u}]
        info = {"language": "tl", "subtitles": {"en": f("en"), "fil": f("fil")}, "automatic_captions": {"tl-orig": f("auto")}}
        self.assertEqual(transcript.pick_captions(info)[1], "fil")
        info["subtitles"] = {"en": f("translated")}
        self.assertEqual(transcript.pick_captions(info)[1:], ("auto", "automatic captions"))
        self.assertIsNone(transcript.pick_captions({"language": "tl"}))
        # Dubbed audio tracks: each dub has its own "-orig" captions, and the first one is not the video's language.
        dubbed = {"language": "en-US", "automatic_captions": {"ar-orig": f("ar"), "en-orig": f("en"), "en": f("en2")}}
        self.assertEqual(transcript.pick_captions(dubbed), ("en", "en", "automatic captions"))
        del dubbed["language"]
        self.assertIsNone(transcript.pick_captions(dubbed))  # unclear, so listen to the audio instead
        raw = json.dumps({"events": [{"tStartMs": 0, "segs": [{"utf8": "[Music]"}]},
                                     {"tStartMs": 900, "segs": [{"utf8": "Hi &amp; "}, {"utf8": "welcome"}]},
                                     {"tStartMs": 950, "segs": [{"utf8": "\n"}]}]})
        self.assertEqual(transcript.parse_json3(raw), [{"start": 0.9, "text": "Hi & welcome"}])

    def test_originality(self):
        c = script.check("Remember, bees are small but they do a huge job every day in 2031.", SOURCE)
        self.assertEqual(c["copied"], ["bees are small but they do a huge job"])
        self.assertEqual(c["new_numbers"], ["2031"])

    def test_word_times(self):
        spoken = [("It's", 0.0, 0.3), ("time", 0.3, 0.6), ("to", 0.6, 0.7), ("go", 0.7, 1.0)]
        self.assertEqual(voice.align("It’s time – to go!", spoken, 10, 11)[-1], ["go!", 10.7, 11.0])
        self.assertAlmostEqual(voice.spread("one two. three", 0, 3)[-1][2], 3, places=2)
        self.assertTrue(all(len(c) <= 50 for c in voice.chunks(SOURCE * 3, 50)))
        self.assertEqual(" ".join(voice.chunks(SOURCE, 80)), SOURCE)

    def test_short_stops_at_a_sentence(self):
        self.assertEqual(export.short_end([["a.", 0, 90], ["b", 90, 100], ["c.", 100, 180]], 175), 90)

    def test_custom_shape(self):
        self.assertEqual(export.size("custom", 1080, "4:5"), (1080, 1350))
        self.assertEqual(export.size("custom", 1080, "21:9"), (2520, 1080))
        self.assertEqual(export.size("custom", 720, "2.35:1"), (1692, 720))
        self.assertEqual(export.size("custom", 2160, "4:1"), (3840, 960))  # never wider than 4K
        self.assertEqual(export.size("9:16", 1080, "4:5"), (1080, 1920))
        for bad in ("", "4", "0:5", "9:1", "1:9", "4:5:6", "a:b", None):
            with self.assertRaises(db.StepError):
                settings.ratio(bad)

    def test_custom_size_from_an_earlier_version(self):
        for w, h, shape in ((1080, 1350, "4:5"), (1200, 800, "3:2"), (3840, 240, "4:5")):  # the last one is too long now
            saved = {"custom_width": w, "custom_height": h}
            settings.old_custom_size(saved)
            self.assertEqual({**settings.DEFAULTS, **saved}["custom_ratio"], shape)

    def test_parts_of_the_script(self):
        words = voice.spread(STORY + " Bye.", 0, 20)
        pieces = match.parts(words, 20.6, 2.5, 5.5)
        self.assertEqual(" ".join(p["text"] for p in pieces), STORY + " Bye.")
        self.assertEqual((pieces[0]["start"], pieces[-1]["end"]), (0, 20.6))
        for a, b in zip(pieces, pieces[1:]):
            self.assertEqual(a["end"], b["start"])
        self.assertTrue(all(2 < p["end"] - p["start"] < 8 for p in pieces), pieces)
        self.assertEqual(match.parts([], 5, 3, 6), [])

    def test_matching_follows_the_words(self):
        s = {**settings.DEFAULTS, "transition_seconds": 0.5}
        media = [{"path": f"{n}.mp4", "kind": "clip", "clip_seconds": 30} for n in ("money", "beach", "farm")]
        pieces = [{"start": 0, "end": 4, "text": "Save your money.", "picks": ["money.mp4"]},
                  {"start": 4, "end": 9, "text": "Go to the beach.", "picks": ["beach.mp4"]},
                  {"start": 9, "end": 13, "text": "Quantum physics.", "picks": []}]
        items = assemble.fill_matched([], media, pieces, 13, s)
        self.assertEqual([i["path"] for i in items], ["money.mp4", "beach.mp4", "farm.mp4"])
        self.assertEqual([i["seconds"] for i in items[:2]], [4.5, 5.5])  # each runs through its transition
        self.assertEqual([i.get("weak_at") for i in items], [None, None, 9])
        # A short clip is followed by another one, and the next part still starts on time.
        media[0]["clip_seconds"] = 2.5
        items = assemble.fill_matched([], media, pieces, 13, s)
        starts = [sum(x["seconds"] - 0.5 for x in items[:n]) for n in range(len(items))]
        self.assertEqual(starts[2], 4)
        self.assertEqual(items[2]["path"] if items[1]["path"] != "beach.mp4" else "beach.mp4", "beach.mp4")

    def test_matching_by_name(self):
        media = [{"path": p} for p in ("nature/beach.mp4", "work/farmer picking mangoes.mp4")]
        self.assertEqual(match.by_words("Farmers wake up early", media, {}), ["work/farmer picking mangoes.mp4"])
        self.assertEqual(match.by_words("Nothing here", media, {"nature/beach.mp4": "waves"}), [])

    def test_pictures_reach_both_services(self):
        class Answer:
            status_code = 200

            def json(self):
                return {"candidates": [{"content": {"parts": [{"text": "hi"}]}}], "choices": [{"message": {"content": "hi"}}]}

        sent, real = [], llm.httpx.post
        llm.httpx.post = lambda url, **k: sent.append(k["json"]) or Answer()
        try:
            llm._gemini(settings.DEFAULTS, "m", "look", [b"a", b"b"])
            llm._openai(settings.DEFAULTS, "look", [b"a", b"b"])
        finally:
            llm.httpx.post = real
        self.assertEqual([p.get("text") for p in sent[0]["contents"][0]["parts"]], [None, None, "look"])
        self.assertEqual(sent[1]["messages"][0]["content"][0]["image_url"]["url"], "data:image/jpeg;base64,YQ==")

    def test_keys_in_the_wrong_box(self):
        for change in ({"gemini_key": "sk-proj-x"}, {"azure_key": "sk-x"}, {"openai_key": "AIzaX"}, {"openai_key": "sk-ant-x"}):
            with self.assertRaises(db.StepError):
                settings.save(change)
        before = db.kv_get("settings", {})
        try:
            db.kv_set("settings", {"gemini_key": "sk-old"})
            s = settings.load()
            self.assertEqual((s["gemini_key"], s["openai_key"]), ("", "sk-old"))
        finally:
            db.kv_set("settings", before)

    def test_schedule(self):
        meta, soon = {"title": "T", "tags": "a, b,, c"}, datetime.now(timezone.utc) + timedelta(hours=2)
        b = publish.body(meta, {"when": "schedule", "publish_at": soon.isoformat()}, "en")
        self.assertEqual((b["status"]["privacyStatus"], b["snippet"]["tags"]), ("private", ["a", "b", "c"]))
        self.assertTrue(b["status"]["publishAt"].endswith("Z"))
        for bad in ({"when": "schedule", "publish_at": "2020-01-01T00:00:00Z"}, {"when": "schedule"}, {"when": "x"}):
            with self.assertRaises(db.StepError):
                publish.body(meta, bad, "en")


class Windows(unittest.TestCase):
    """Things that only go wrong on Windows. They must pass everywhere."""

    def test_replace_and_delete_a_file_that_is_playing(self):
        video = db.create({"title": "x"})
        old, new = db.folder(video["id"]) / "5_wide.mp4", db.folder(video["id"]) / "new.mp4"
        old.write_bytes(b"old" * 100), new.write_bytes(b"new")
        with open(old, "rb"):
            db.replace(new, old)
            self.assertEqual(old.read_bytes(), b"new")
            self.assertFalse(new.exists())
            db.delete(video["id"])
        self.assertFalse(old.exists() and old.stat().st_size)

    def test_ffmpeg_overwrites_a_file_that_is_playing(self):
        out = Path(TMP.name) / "playing.wav"
        fake_speak("", "hello there", "en", 0, out)
        with open(out, "rb"):
            fake_speak("", "hello there " * 4, "en", 0, out)
        self.assertGreater(ff.wav_seconds(out), 2)

    def test_speech_to_text_can_read_audio(self):
        from faster_whisper import decode_audio

        out = Path(TMP.name) / "heard.wav"
        fake_speak("", "hello there " * 4, "en", 0, out)
        self.assertGreater(len(decode_audio(str(out))), 16000)

    def test_page_scripts_have_the_right_type(self):
        web = TestClient(main.app, base_url="http://127.0.0.1:8765")
        script_file = next((main.DIST / "assets").glob("*.js")).name
        self.assertIn("javascript", web.get("/assets/" + script_file).headers["content-type"])

    def test_clips_stay_where_an_earlier_version_put_them(self):
        import run

        home = Path(TMP.name) / "home"
        self.assertEqual(run.media_folder(home), home / "KimFlow")
        (home / "Videos" / "KimFlow" / "library").mkdir(parents=True)
        self.assertEqual(run.media_folder(home), home / "Videos" / "KimFlow")

    def test_starts_without_its_media_folder(self):
        blocked = Path(TMP.name) / "a file"
        blocked.write_text("x")
        real, db.MEDIA = db.MEDIA, blocked / "KimFlow"
        try:
            with TestClient(main.app, base_url="http://127.0.0.1:8765") as web:
                self.assertEqual(web.get("/api/settings").status_code, 200)
        finally:
            db.MEDIA = real

    def test_copied_path_with_quotes(self):
        before = settings.load()["music_folder"]
        try:
            self.assertEqual(settings.save({"music_folder": '"C:\\My music"'})["music_folder"], "C:\\My music")
        finally:
            settings.save({"music_folder": before})


class OpenAIOnly(unittest.TestCase):
    """The OpenAI voice against a small stand-in server that speaks the same messages."""

    def test_voice(self):
        import base64
        import threading
        from websockets.sync.server import serve

        said, seen = ["Sure! Bees are great, what else?", SOURCE], []

        def handle(socket):
            seen.append([json.loads(socket.recv()), json.loads(socket.recv())])
            half = base64.b64encode(b"\0\1" * 12000).decode()
            for event in ({"type": "session.updated"}, {"type": "response.output_audio.delta", "delta": half},
                          {"type": "response.output_audio.delta", "delta": half},
                          {"type": "response.output_audio_transcript.done", "transcript": said.pop(0)},
                          {"type": "response.done", "response": {"status": "completed"}}):
                socket.send(json.dumps(event))

        s = {**settings.DEFAULTS, "openai_key": "k"}
        self.assertEqual(settings.voice_for("fil", s), "openai:marin")
        out = Path(TMP.name) / "openai.wav"
        with serve(handle, "127.0.0.1", 0) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            real, voice.OPENAI_SOCKET = voice.OPENAI_SOCKET, f"ws://127.0.0.1:{server.socket.getsockname()[1]}/?model="
            try:
                voice._openai(s, "marin", SOURCE, "fil", 10, out)
            finally:
                voice.OPENAI_SOCKET = real
                server.shutdown()
        self.assertEqual(len(seen), 2)  # the first answer was chat, not the script, so it was asked again
        self.assertEqual(seen[0][0]["session"]["audio"]["output"]["speed"], 1.1)
        self.assertAlmostEqual(ff.wav_seconds(out), 1.0, places=2)


class FullRun(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        media, music = Path(TMP.name) / "media", Path(TMP.name) / "music"
        (media / "farm").mkdir(parents=True), music.mkdir()
        for i, src in enumerate(("testsrc2=s=640x360", "mandelbrot=s=480x640", "smptebars=s=640x480")):
            ff.run(["-f", "lavfi", "-i", f"{src}:r=25", "-t", 4 + i, "-pix_fmt", "yuv420p", media / "farm" / f"it's clip {i}.mp4"])
        ff.run(["-f", "lavfi", "-i", "gradients=s=900x700", "-frames:v", 1, media / "farm" / "photo.png"])
        ff.run(["-f", "lavfi", "-i", "sine=frequency=90:duration=3", music / "tune.mp3"])
        (Path(TMP.name) / "secret.png").write_bytes(b"x")
        llm.ask, llm.available, voice.speak = fake_ask, lambda: True, fake_speak
        cls.web = TestClient(main.app, base_url="http://127.0.0.1:8765", headers={"X-KimFlow": "1"})
        cls.web.put("/api/settings", json={"library_folder": str(media), "music_folder": str(music), "quality": 720,
                                           "gemini_key": "sekret", "subtitles_wide": "both"})

    def wait(self, video_id, step):
        for _ in range(900):
            v = self.web.get("/api/videos/" + video_id).json()
            if v["steps"][step]["status"] not in ("queued", "running", "todo"):
                self.assertNotEqual(v["steps"][step]["status"], "error", v["steps"][step]["message"])
                return v
            time.sleep(0.1)
        self.fail("too slow")

    def test_safety(self):
        self.assertNotIn("sekret", self.web.get("/api/settings").text)
        self.assertEqual(self.web.get("/api/videos", headers={"host": "evil.com"}).status_code, 403)
        self.assertEqual(self.web.post("/api/videos", json={}, headers={"X-KimFlow": "0"}).status_code, 403)
        self.assertEqual(self.web.get("/api/library/thumb", params={"path": "../secret.png"}).status_code, 400)

    def test_link_to_video(self):
        web = self.web
        v = web.post("/api/videos", json={"angle": "I keep bees"}).json()
        url = "/api/videos/" + v["id"]
        self.assertEqual(web.patch(url, json={"custom_ratio": "9:1"}).status_code, 400)
        web.patch(url, json={"formats": ["16:9", "9:16", "custom"], "custom_ratio": "3:2"})
        self.assertEqual(web.post(url + "/run/voice").status_code, 400)  # steps run in order
        web.put(url + "/text/transcript", json={"text": SOURCE, "language": "en"})
        web.put("/api/settings", json={"auto": {"script": True, "voice": True, "assemble": True}})
        web.post(url + "/approve/transcript")
        web.post(url + "/run/script")
        v = self.wait(v["id"], "export")  # auto-continue carries it all the way here
        self.assertEqual(v["script"], STORY)
        self.assertEqual(v["steps"]["assemble"]["status"], "approved")
        self.assertEqual(v["meta"]["title"], "Tiny workers")
        self.assertIn("AI-generated", v["meta"]["description"])
        overlap = settings.load()["transition_seconds"]
        self.assertGreaterEqual(assemble.covered(v["timeline"], overlap), v["voice_seconds"])
        for name, size in {"16:9": (1280, 720), "9:16": (720, 1280), "custom": (1080, 720)}.items():
            x = v["exports"][name]
            info = ff.probe(db.folder(v["id"]) / x["file"])
            self.assertEqual((info["width"], info["height"]), size)
            self.assertTrue(info["audio"])
            self.assertAlmostEqual(info["seconds"], v["voice_seconds"] + assemble.TAIL, delta=0.15)
            frames = subprocess.run([ff.exe(), "-i", str(db.folder(v["id"]) / x["file"]), "-map", "0:v", "-f", "null", "-"],
                                    capture_output=True, text=True).stderr.rsplit("frame=", 1)[1].split()[0]
            self.assertAlmostEqual(int(frames), info["seconds"] * 30, delta=3)
        self.assertIn("-->", web.get(url + "/file/5_wide.srt").text)
        self.assertEqual(web.get(url + "/file/6_thumbnail_short.jpg").status_code, 200)

        # What the page compares with, to say that the voice or the export is out of date.
        self.assertEqual(v["voice_made"], {"voice": settings.voice_for("en"), "speed": 0})
        self.assertEqual(v["export_options"], {"formats": ["16:9", "9:16", "custom"], "quality": 720, "music_on": True,
                                               "subtitles_wide": "both", "subtitles_tall": "burn", "custom_ratio": "3:2"})
        listed = next(x for x in web.get("/api/videos").json() if x["id"] == v["id"])
        self.assertEqual(web.get(listed["picture"]).headers["content-type"], "image/jpeg")
        web.post(url + "/thumbnail", json={"format": "custom", "text": "One", "clip": 2})
        web.post(url + "/thumbnail", json={"format": "custom", "text": "Two"})  # new text keeps the picture
        self.assertEqual(web.get(url).json()["thumbs"]["custom"]["clip"], 2)
        still = web.get("/api/library/thumb", params={"path": "farm/it's clip 1.mp4", "large": True, "at": 99})
        self.assertEqual(still.status_code, 200)

        # Every file was shown to the AI once, and the first part got the clip it chose.
        self.assertEqual([len(x) for x in looked], [4])
        self.assertTrue(all(x[:2] == b"\xff\xd8" and len(x) < 90_000 for x in looked[0]))
        self.assertEqual(v["timeline"][0]["path"], "farm/photo.png")
        self.assertIsNone(v["match_note"])
        self.assertEqual(web.get(url + "/file/3_words.json").json()[0][0], "What")
        found = web.get(url + "/suggest", params={"at": 0.5}).json()
        self.assertEqual((found["total"], found["files"][0]["path"], found["files"][0]["fits"]), (4, "farm/photo.png", True))
        self.assertEqual(web.get(url + "/suggest", params={"search": "clip 1"}).json()["total"], 1)
        one = web.post("/api/library/pick", json={"id": v["id"], "path": "farm/photo.png", "seconds": 4.2}).json()
        self.assertEqual((one["path"], one["seconds"]), ("farm/photo.png", 4.2))
        self.assertEqual(web.post("/api/library/pick", json={"id": v["id"], "path": "../secret.png"}).status_code, 400)

        # When the AI does not answer, the step still works and says so.
        def broken(*_, **__):
            raise db.StepError("quota used up")

        llm.ask = broken
        try:
            timeline = assemble.run(v, lambda *_: None)
        finally:
            llm.ask = fake_ask
        self.assertIn("quota used up", timeline["match_note"])
        self.assertGreaterEqual(assemble.covered(timeline["timeline"], overlap), v["voice_seconds"])

        # Editing the timeline: too-long values are limited, gaps are filled, later steps start over.
        items = v["timeline"][:1]
        items[0]["seconds"] = 999
        v = web.put(url + "/timeline", json=items).json()
        self.assertGreaterEqual(assemble.covered(v["timeline"], overlap), v["voice_seconds"])
        self.assertEqual(v["steps"]["export"]["status"], "todo")
        items[0]["path"] = "../secret.png"
        self.assertEqual(web.put(url + "/timeline", json=items).status_code, 400)
        web.post(url + "/preview", json={"format": "custom"})
        self.assertEqual(self.wait(v["id"], "assemble")["preview_format"], "custom")
        self.assertEqual(web.get(url + "/file/5_preview.mp4").status_code, 200)
        self.assertEqual(web.post(url + "/publish", json={}).status_code, 400)  # export is not approved any more


class Window(unittest.TestCase):
    def test_a_second_start_shows_the_open_window(self):
        from backend import desktop

        web, seen = TestClient(main.app, base_url="http://127.0.0.1:8765", headers={"X-KimFlow": "1"}), []
        self.assertEqual(web.post("/api/show").json(), {"shown": False})
        desktop.show = lambda: seen.append(1)
        try:
            self.assertEqual((web.post("/api/show").json(), seen), ({"shown": True}, [1]))
        finally:
            desktop.show = None

    def test_closing_stops_ffmpeg(self):
        code = ("import threading, time\nfrom backend import ff\n"
                "threading.Thread(target=lambda: print(ff.run(['-re', '-f', 'lavfi', '-i', 'sine', '-t', 60, '-f', 'null', '-'])), daemon=True).start()\n"
                "while not ff._running: time.sleep(.05)\n"
                "p = next(iter(ff._running)); ff.stop(); p.wait(5); time.sleep(.3); print('stopped')")
        result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30)
        self.assertEqual(result.stdout.split(), ["stopped"], result.stderr)


class Updates(unittest.TestCase):
    """A pretend GitHub whose connection drops halfway through the first download."""
    file = bytes(range(256)) * 4000

    def setUp(self):
        test, self.asked = self, []
        self.release = {"tag_name": "v1.0.10", "body": "Better voices", "assets": [
            {"name": "KimFlow-Setup.exe", "size": len(self.file), "digest": "sha256:" + hashlib.sha256(self.file).hexdigest()}]}

        class GitHub(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path == "/latest":
                    body = json.dumps(test.release).encode()
                    self.send_response(200 if test.release else 404)
                    self.send_header("Content-Length", len(body))
                    self.end_headers()
                    return self.wfile.write(body)
                start = int(self.headers.get("Range", "bytes=0-")[6:-1])
                test.asked.append(start)
                self.send_response(206 if start else 200)
                self.send_header("Content-Length", len(test.file) - start)
                self.end_headers()
                self.wfile.write(test.file[start:] if start else test.file[:500_000])

            def log_message(self, *_):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), GitHub)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        address = f"http://127.0.0.1:{server.server_port}"
        self.release["assets"][0]["browser_download_url"] = address + "/file"
        for name, value in (("SOURCE", address + "/latest"), ("current", lambda: "1.0.9"), ("_release", None), ("_checked", False),
                            ("_state", {"state": "idle", "done": 0, "error": ""})):
            patch = mock.patch.object(updates, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.web = TestClient(main.app, base_url="http://127.0.0.1:8765", headers={"X-KimFlow": "1"})

    def wait(self):
        for _ in range(200):
            now = self.web.get("/api/update").json()
            if now["state"] != "downloading":
                return now
            time.sleep(0.05)
        self.fail("the download did not end")

    def test_download_goes_on_after_a_lost_connection(self):
        now = self.web.get("/api/update").json()
        self.assertEqual((now["new"], now["state"]), ({"version": "1.0.10", "notes": "Better voices", "size": len(self.file)}, "idle"))
        self.assertEqual(self.web.post("/api/update/install").status_code, 400)  # nothing is downloaded yet
        self.web.post("/api/update/download")
        self.assertEqual((self.wait()["state"], self.asked), ("ready", [0, 500_000]))
        with mock.patch.object(updates, "_hand_over") as start:
            with mock.patch.object(updates.pipeline, "busy", return_value=True):
                video = db.create({"title": "busy"})
                self.assertIn("still working", self.web.post("/api/update/install").json()["error"])
                db.delete(video["id"])
            self.assertEqual(self.web.post("/api/update/install").json()["state"], "installing")
            self.assertEqual(start.call_args[0][0].read_bytes(), self.file)
        updates._state["state"] = "idle"
        self.assertEqual(self.web.post("/api/update/check").json()["state"], "ready")  # a later start finds the download
        self.release["tag_name"] = "v1.0.9"
        self.assertIsNone(self.web.post("/api/update/check").json()["new"])
        self.assertEqual(list(updates.FOLDER.iterdir()), [])  # the old installer is gone

    def test_a_changed_file_is_never_installed(self):
        self.release["assets"][0]["digest"] = "sha256:" + "0" * 64
        self.web.get("/api/update")
        self.web.post("/api/update/download")
        now = self.wait()
        self.assertEqual((now["state"], now["done"]), ("idle", 0))
        self.assertIn("damaged", now["error"])

    def test_when_there_is_nothing_to_offer(self):
        self.release = {}  # nothing released yet
        self.assertIsNone(self.web.post("/api/update/check").json()["new"])
        with mock.patch.object(updates, "SOURCE", "http://127.0.0.1:9/latest"):
            self.assertIn("internet", self.web.post("/api/update/check").json()["error"])
            updates._checked = False
            self.assertEqual(self.web.get("/api/update").json()["error"], "")  # quiet when KimFlow opens offline
        with mock.patch.object(updates, "current", lambda: ""), mock.patch.object(updates.httpx, "get", side_effect=AssertionError):
            self.assertIsNone(self.web.post("/api/update/check").json()["new"])  # not the installed app


class Usage(unittest.TestCase):
    """A pretend dashboard server that is offline at first."""

    def setUp(self):
        test, self.got, self.offline = self, [], True

        class Server(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if not test.offline:
                    test.got.append(body)
                self.send_response(503 if test.offline else 204)
                self.end_headers()

            def log_message(self, *_):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Server)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        for patch in (mock.patch.object(usage, "ADDRESS", f"http://127.0.0.1:{server.server_port}"),
                      mock.patch.object(usage, "threading")):  # send only when the test says so
            patch.start()
            self.addCleanup(patch.stop)
        db.kv_set("usage", None)
        settings.save({"share_usage": ""})
        self.addCleanup(settings.save, {"share_usage": ""})
        self.web = TestClient(main.app, base_url="http://127.0.0.1:8765", headers={"X-KimFlow": "1"})

    def share(self, answer):
        return self.web.put("/api/settings", json={"share_usage": answer}).json()

    def test_nothing_before_the_notice_or_after_turning_it_off(self):
        self.offline = False
        self.assertTrue(self.web.get("/api/settings").json()["usage_ready"])
        for answer in ("", "no"):
            self.share(answer)
            usage.count("opened")
            usage.send()
        self.assertEqual((self.got, db.kv_get("usage")), ([], None))
        self.share("shown")
        self.share("no")
        usage.send()  # what was counted earlier is not sent either
        self.assertEqual(self.got, [])

    def test_numbers_wait_for_the_internet_and_hold_no_texts(self):
        self.share("shown")  # this counts as opening KimFlow
        self.share("yes")
        try:
            transcript.video_id("https://secret.example/private-link")
        except db.StepError as e:
            usage.failed("transcript", e)
        usage.send()
        self.offline = False
        usage.send()
        usage.send()  # nothing new, so nothing is sent
        self.assertEqual(len(self.got), 1)
        numbers, = self.got[0]["days"].values()
        self.assertEqual(numbers, {"opened": 1, "failed:transcript:transcript.video_id.StepError": 1})
        self.assertEqual(set(self.got[0]), {"id", "version", "system", "days"})
        self.assertNotIn("secret", json.dumps(self.got))

    def test_a_problem_never_stops_the_work(self):
        self.share("yes")
        with mock.patch.object(db, "kv_set", side_effect=OSError("disk full")):
            usage.count("opened")


if __name__ == "__main__":
    unittest.main()
