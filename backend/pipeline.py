"""Runs steps in the background, one at a time, and moves on by itself when the user ticked auto-continue."""
import logging
from concurrent.futures import ThreadPoolExecutor

from . import db, settings, usage
from .db import STEPS, StepError
from .steps import assemble, export, publish, script, transcript, voice

RUN = {"transcript": transcript.run, "script": script.run, "voice": voice.run,
       "assemble": assemble.run, "export": export.run}
BUSY = ("queued", "running")

_pool = ThreadPoolExecutor(1)  # speech-to-text and rendering use the whole processor, so take turns
log = logging.getLogger("kimflow")


def set_step(video_id, step, **change):
    return db.update(video_id, lambda v: v["steps"][step].update(change))


def busy(video):
    return any(s["status"] in BUSY for s in video["steps"].values())


def reset_after(video, step):
    """Later steps were made from the old version, so they need to run again."""
    for later in STEPS[STEPS.index(step) + 1:]:
        video["steps"][later] = {"status": "todo", "message": "", "progress": 0}


def submit(video_id, step, work, after=None):
    """Queue work(video, progress), which returns the values to save on the video."""
    def claim(v):
        if busy(v):
            raise StepError("This video is still working on a step. Please wait for it to finish.")
        v["steps"][step].update(status="queued", message="Waiting to start", progress=0)

    video = db.update(video_id, claim)

    def job():
        try:
            set_step(video_id, step, status="running", message="Starting")
            values = work(db.get(video_id), lambda p, m: set_step(video_id, step, progress=p, message=m))
            db.update(video_id, values or {})
            after() if after else set_step(video_id, step, status="review", message="", progress=100)
        except KeyError:
            return  # the video was deleted meanwhile
        except Exception as e:
            known = isinstance(e, StepError)
            if not known:
                log.exception("Step %s failed", step)
            message = str(e) if known else f"Something went wrong: {type(e).__name__}: {str(e)[:300]}"
            set_step(video_id, step, status="error", message=message)
            usage.failed(step, e)

    _pool.submit(job)
    return video


def start(video_id, step):
    if step not in RUN:
        raise StepError("Unknown step.")
    video = db.get(video_id)
    for earlier in STEPS[:STEPS.index(step)]:
        if video["steps"][earlier]["status"] != "approved":
            raise StepError(f"Approve the {earlier} step first.")

    def finished():
        def change(v):
            v["steps"][step].update(status="review", message="", progress=100)
            reset_after(v, step)
        db.update(video_id, change)
        usage.count("done:" + step)
        if settings.load()["auto"].get(step):
            approve(video_id, step)
            if STEPS[STEPS.index(step) + 1] in RUN:
                start(video_id, STEPS[STEPS.index(step) + 1])

    return submit(video_id, step, RUN[step], finished)


def approve(video_id, step):
    def change(v):
        if v["steps"][step]["status"] not in ("review", "approved"):
            raise StepError("There is nothing to approve yet.")
        v["steps"][step]["status"] = "approved"
        if step == "export" and v["steps"]["publish"]["status"] == "todo":
            v["steps"]["publish"]["status"] = "review"
    return db.update(video_id, change)


def ready(video_id, step, values):
    """The user supplied or edited a step's result by hand."""
    def change(v):
        if busy(v):
            raise StepError("Please wait for the current step to finish.")
        v.update(values)
        v["steps"][step] = {"status": "review", "message": "", "progress": 100}
        reset_after(v, step)
    return db.update(video_id, change)


def recover():
    """After a restart nothing is running any more."""
    for video in db.all_videos():
        if busy(video):
            def change(v):
                for s in v["steps"].values():
                    if s["status"] in BUSY:
                        s.update(status="error", message="KimFlow was closed while this step was running. Run it again.")
            db.update(video["id"], change)
