"""Send a prepared science video to Discord and publish only its approved file."""

import argparse
import hashlib
import hmac
import json
import os
import re
import shutil
import sys
from datetime import datetime, timedelta
from pathlib import Path
from time import sleep
from urllib.parse import urlparse

import requests

from instagram import API_VERSION, HOST, UPLOAD, meta_response, object_id
from pipeline import DISCORD_EPOCH_MS, KST, ROOT, discord, file_hash, init_log, json_bytes, read_log, write_log

REVIEW = ROOT / "build" / "science-review"
LOG_DIR = "science-reels-log"
APPROVAL = "science-reel-approved"
VIDEO_LIMIT = 8 * 1024 * 1024
SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
HANDLE = re.compile(r"[a-z0-9_.]{1,30}")
ID = re.compile(r"[0-9]{16,22}")
RUN = re.compile(r"[0-9]{1,20}")
FINGERPRINT = re.compile(r"[a-f0-9]{24}")
PROOF = re.compile(r"[a-f0-9]{64}")


def expected_handle():
    handle = os.environ.get("SCIENCE_INSTAGRAM_USERNAME", "").strip().casefold()
    if not HANDLE.fullmatch(handle) or handle == "puzzletime11":
        raise RuntimeError("Configure the separate 과학잠깐 Instagram username first.")
    return handle


def instagram(method, resource, action, **kwargs):
    token = os.environ.get("SCIENCE_INSTAGRAM_ACCESS_TOKEN")
    if not token:
        raise RuntimeError("Add SCIENCE_INSTAGRAM_ACCESS_TOKEN for the 과학잠깐 account.")
    response = requests.request(
        method, f"{HOST}/{API_VERSION}/{resource}",
        headers={"Authorization": f"Bearer {token}"},
        allow_redirects=False, timeout=25, **kwargs,
    )
    return meta_response(response, action)


def destination():
    handle = expected_handle()
    target = object_id(os.environ.get("SCIENCE_INSTAGRAM_ACCOUNT_ID"))
    if target == "17841473963689529":
        raise RuntimeError("The 퍼즐잠깐 account cannot be used for science Reels.")
    info = instagram("GET", target, "verify 과학잠깐 account", params={"fields": "id,username"})
    if info.get("id") != target or info.get("username", "").casefold() != handle:
        raise RuntimeError("The Instagram token does not match the configured 과학잠깐 account.")
    return handle, target


def verify():
    handle, target = destination()
    instagram("GET", f"{target}/content_publishing_limit", "verify publishing access",
              params={"fields": "quota_usage,config"})
    print(f"Verified 릴스 publishing for @{handle}.")


def prepare():
    if os.environ.get("SCIENCE_INSTAGRAM_ENABLED") != "1":
        raise RuntimeError("Verify the science Instagram connection before enabling Reel previews.")
    handle, target = destination()
    slug = os.environ.get("SCIENCE_EPISODE", "")
    if len(slug) > 70 or not SLUG.fullmatch(slug):
        raise RuntimeError("Choose a valid episode folder name.")
    draft = ROOT / "science-drafts" / slug
    caption = (draft / "caption.txt").read_text(encoding="utf-8-sig").strip()
    if not caption or len(caption) > 2200:
        raise RuntimeError("The draft caption must be 1–2,200 characters.")
    source = draft / "video.mp4"
    if not source.is_file() or not 0 < source.stat().st_size <= 100 * 1024 * 1024:
        raise RuntimeError("Add a vertical draft video.mp4 under 100 MiB.")
    REVIEW.mkdir(parents=True, exist_ok=True)
    video = REVIEW / "video.mp4"
    shutil.copyfile(source, video)
    manifest = {
        "brand": "과학잠깐", "day": datetime.now(KST).date().isoformat(),
        "run": os.environ["GITHUB_RUN_ID"], "title": caption.splitlines()[0],
        "caption": caption, "video_sha256": file_hash(video),
        "account": target, "username": handle,
    }
    (REVIEW / "approval.json").write_bytes(json_bytes(manifest))


def notify():
    raw = (REVIEW / "approval.json").read_bytes()
    review = json.loads(raw)
    if review["day"] != datetime.now(KST).date().isoformat():
        raise RuntimeError("The Korean review date changed. Send a fresh review.")
    owner_repo = os.environ["GITHUB_REPOSITORY"]
    url = f'https://github.com/{owner_repo}/actions/runs/{review["run"]}'
    key = f'science-approve:{review["day"]}:{review["run"]}:{hashlib.sha256(raw).hexdigest()[:24]}'
    video = REVIEW / "video.mp4"
    attachment = video if video.stat().st_size <= VIDEO_LIMIT else None
    message = (f'**과학잠깐 릴스 시안** · @{review["username"]}\n'
               f'{review["caption"][:1250]}\n\n'
               '한국 시간 오늘 자정 전까지 승인하면 Instagram 릴스를 게시합니다.')
    if not attachment:
        message += "\n원본 버튼에서 MP4를 확인할 수 있어요."
    discord(message, [
        {"type": 2, "style": 3, "label": "과학잠깐 릴스 게시 승인", "custom_id": key},
        {"type": 2, "style": 5, "label": "GitHub 원본", "url": url},
    ], attachment, notify_user=os.getenv("DISCORD_APPROVER_ID"))


def authorize():
    doc = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
    event = doc["client_payload"]
    rules = {"day": re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}"), "run": RUN,
             "fingerprint": FINGERPRINT, "actor": ID, "interaction": ID, "proof": PROOF}
    if doc.get("action") != APPROVAL or any(
        not isinstance(event.get(key), str) or not rule.fullmatch(event[key]) for key, rule in rules.items()
    ):
        raise RuntimeError("Malformed science Reel approval.")
    if event["actor"] != os.environ["DISCORD_APPROVER_ID"]:
        raise RuntimeError("The approval was not made by the assigned Discord user.")
    signed = "|".join(["science", *(event[key] for key in rules if key != "proof")]).encode()
    expected = hmac.new(os.environ["APPROVAL_SIGNING_KEY"].encode(), signed, "sha256").hexdigest()
    if not hmac.compare_digest(expected, event["proof"]):
        raise RuntimeError("Invalid science Reel approval signature.")
    clicked = datetime.fromtimestamp(((int(event["interaction"]) >> 22) + DISCORD_EPOCH_MS) / 1000, tz=KST)
    now = datetime.now(KST)
    if clicked.date().isoformat() != event["day"] or not now - timedelta(days=1) <= clicked <= now + timedelta(seconds=30):
        raise RuntimeError("The science Reel approval has expired.")
    return event


def wait_for_media(container):
    for delay in (0, 5, 10, 20, 30, 45, 60):
        if delay:
            sleep(delay)
        result = instagram("GET", container, "check Reel processing", params={"fields": "status_code"})
        state = result.get("status_code")
        if state == "FINISHED" or state == "PUBLISHED":
            return state
        if state != "IN_PROGRESS":
            message = state if state in {"ERROR", "EXPIRED"} else "unknown"
            raise RuntimeError(f"Instagram could not process the science Reel ({message}).")
    raise RuntimeError("Instagram is still processing the science Reel. Re-run this approved job to retry.")


def find_existing(target, caption, recorded_at):
    rows = instagram("GET", f"{target}/media", "recover published Reel", params={
        "fields": "id,caption,timestamp,media_product_type", "limit": 25,
    })
    matches = [row["id"] for row in rows.get("data", [])
               if row.get("media_product_type") == "REELS" and row.get("caption") == caption
               and datetime.fromisoformat(row["timestamp"]) >= datetime.fromisoformat(recorded_at)]
    if len(matches) != 1:
        raise RuntimeError("The published science Reel could not be identified safely. Check Instagram.")
    return object_id(matches[0])


def publish():
    event = authorize()
    raw = (REVIEW / "approval.json").read_bytes()
    review = json.loads(raw)
    video = REVIEW / "video.mp4"
    media_hash = file_hash(video)
    if review["brand"] != "과학잠깐" or review["video_sha256"] != media_hash or (
        review["day"], review["run"], hashlib.sha256(raw).hexdigest()[:24]
    ) != (event["day"], event["run"], event["fingerprint"]):
        raise RuntimeError("The video or caption does not match the approved science preview.")
    publish_review(review, video)


def publish_review(review, video):
    media_hash = file_hash(video)
    if review["video_sha256"] != media_hash:
        raise RuntimeError("The Reel file does not match the approved hash.")
    handle, target = destination()
    if (target, handle) != (review["account"], review["username"]):
        raise RuntimeError("The science Reel account changed since the Discord preview.")
    init_log()
    record, sha = read_log(media_hash, directory=LOG_DIR)
    if record and (record["account"] != target or record["caption"] != review["caption"]):
        raise RuntimeError("This video already has a different publication record.")
    if not record:
        container = instagram("POST", f"{target}/media", "create science Reel container", json={
            "media_type": "REELS", "upload_type": "resumable",
            "caption": review["caption"], "share_to_feed": True,
        })
        record = {"state": "created", "container": object_id(container.get("id")),
                  "caption": review["caption"], "account": target,
                  "created_at": datetime.now(KST).isoformat()}
        sha = write_log(media_hash, record, directory=LOG_DIR)
    container = object_id(record["container"])
    if record["state"] == "created":
        state = instagram("GET", container, "check Reel before upload",
                          params={"fields": "status_code"}).get("status_code")
        if state not in {"FINISHED", "PUBLISHED"}:
            with video.open("rb") as contents:
                response = requests.post(
                    f"{UPLOAD}/{API_VERSION}/{container}", data=contents, headers={
                        "Authorization": f'OAuth {os.environ["SCIENCE_INSTAGRAM_ACCESS_TOKEN"]}',
                        "offset": "0", "file_size": str(video.stat().st_size),
                        "Content-Type": "application/octet-stream",
                    }, timeout=(15, 110), allow_redirects=False,
                )
            if meta_response(response, "upload science Reel").get("success") is not True:
                raise RuntimeError("Instagram did not acknowledge the science Reel upload.")
        record["state"] = "uploaded"
        sha = write_log(media_hash, record, sha, directory=LOG_DIR)
    if not record.get("media_id"):
        state = wait_for_media(container)
        if state == "PUBLISHED":
            media_id = find_existing(target, record["caption"], record["created_at"])
        else:
            result = instagram("POST", f"{target}/media_publish", "publish approved science Reel",
                               json={"creation_id": container})
            media_id = object_id(result.get("id"))
        record.update(state="published", media_id=media_id)
        sha = write_log(media_hash, record, sha, directory=LOG_DIR)
    info = instagram("GET", object_id(record["media_id"]), "verify science Reel",
                     params={"fields": "media_product_type,permalink"})
    link = info.get("permalink", "")
    parsed = urlparse(link)
    if info.get("media_product_type") != "REELS" or parsed.scheme != "https" or parsed.netloc not in {
        "www.instagram.com", "instagram.com",
    } or not parsed.path.startswith("/reel/"):
        raise RuntimeError("Instagram did not return a verified science Reel permalink.")
    if record["state"] != "notified":
        discord(f'과학잠깐 릴스 공개 확인 · {review["title"]}\n{link}')
        record["state"] = "notified"
        write_log(media_hash, record, sha, directory=LOG_DIR)
    print("Science Reel publication verified.")


if __name__ == "__main__":
    operations = {op.__name__: op for op in (verify, prepare, notify, authorize, publish)}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=operations)
    try:
        operations[parser.parse_args().operation]()
    except (RuntimeError, requests.RequestException, OSError, ValueError, KeyError) as error:
        message = str(error) if isinstance(error, RuntimeError) else type(error).__name__
        print(f"Science Reel workflow failed: {message}", file=sys.stderr)
        sys.exit(1)
