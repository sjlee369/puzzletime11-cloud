"""Package, authorize and publish the two daily YouTube review formats."""

import argparse
from datetime import date, datetime, time, timedelta, timezone
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import re
import shutil
import sys
from time import sleep
from zipfile import ZipFile

from pipeline import (
    BUILD, KST, LOG_BRANCH, ROOT, DiscordRejected, discord, file_hash, github, init_log,
    json_bytes, read_log, schedule_matches, signed_approval, write_log, youtube,
)

SF_CHANNEL = "UC9a0USI3s-RZU0vAHVZ1F0Q"
SCIENCE_CHANNEL = "UCDoO01RJE5DUYbURT3YuTQQ"
SLOTS = ("0800", "1300", "1500", "1700", "1900", "2000", "2100")  # 2026-12-10부터 17/19/20/21시 사용(그 전 편은 13/15/17/19, 0800·2100 호환)
SCIENCE_SLOT = "1900"  # 과학잠깐 공개 19:00 KST, 승인 기한 없음 (사용자 지시 2026-12-14)
SCIENCE_SLOTS = ("1800", SCIENCE_SLOT)  # 1800: 2026-12-14까지 보낸 시안
SCIENCE_PREVIEW_LOG = "science-preview-log"
SF_PREVIEW_LOG = "shorts-factory-preview-log"
VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}")
PREVIEW_LIMIT = 8 * 1024 * 1024
KINDS = {
    "sf": ("shorts-factory-approved", "sf-approve", "shorts-factory-log", SF_CHANNEL, "SHORTS_FACTORY"),
    "science": ("science-yt-approved", "science-yt-approve", "science-log", SCIENCE_CHANNEL, "SCIENCE"),
}


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def output(**values):
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as stream:
        for key, value in values.items():
            print(f"{key}={value}", file=stream)


def dispatch_payload():
    return load(Path(os.environ["GITHUB_EVENT_PATH"])).get("client_payload", {})


def publish_time(day, slot):
    return datetime.combine(date.fromisoformat(day), time(int(slot[:2]), int(slot[2:])), KST)


def requested_day(kind):
    today = datetime.now(KST).date()
    default = today + timedelta(days=kind == "sf")
    raw = os.getenv("PUBLISH_DATE") or dispatch_payload().get("publish_date") or default.isoformat()
    return date.fromisoformat(raw).isoformat()


def sf_preview_status(day, slot):
    # Run IDs and video hashes can change when the same slot is rendered again.
    key = f"{day}-{slot}"
    record, sha = read_log(key, directory=SF_PREVIEW_LOG)
    if record is not None and record.get("state") != "failed":
        if record.get("state") == "delivered":
            print(f"{key}: 시안을 이미 보냈습니다.")
        else:
            print(f"::warning::{key}: 발송 중이거나 결과가 불확실합니다. 디스코드를 확인하세요.")
        return False, sha
    # Older approvals predate the preview ledger.
    if read_log(key, directory=KINDS["sf"][2])[0] is not None:
        print(f"{key}: 승인 처리 기록이 있어 시안을 건너뜁니다.")
        return False, sha
    return True, sha


def check_preview(kind):
    # A run may have waited behind another job for this very same slot.
    slot = os.environ["EPISODE_SLOT"]
    if kind != "sf" or slot not in SLOTS:
        raise RuntimeError("Unknown preview slot.")
    output(ready=int(sf_preview_status(requested_day(kind), slot)[0]))


def find_previews(kind):
    day = requested_day(kind)
    if kind == "sf":
        root = ROOT / "shorts_factory" / "episodes" / day
        init_log()
        slots = [slot for slot in SLOTS if (root / slot / "episode.json").is_file()
                 and sf_preview_status(day, slot)[0]]
        print(f"{day} pending preview slots: {slots}")
        output(day=day, slots=json.dumps(slots), ready=int(bool(slots)))
        return
    draft = ROOT / "science-drafts" / day
    now = datetime.now(KST)
    if day != now.date().isoformat() or not (draft / "staged.json").is_file():
        print("오늘 날짜의 과학잠깐 시안이 없습니다.")
        return
    if os.getenv("GITHUB_EVENT_NAME") == "workflow_dispatch":
        print("수동 실행이라 지금 바로 시안을 보냅니다.")
        output(day=day, ready=1)
        return
    target = "1553" if now.time() < time(15, 50) else "1600"
    wait = (publish_time(day, target) - now).total_seconds()
    if wait > 15 * 60:
        print("16:00 정기 시안 실행에서 이 초안을 확인합니다.")
        return
    if wait > 0:
        sleep(wait)
    output(day=day, ready=1)


def package(kind):
    day = requested_day(kind)
    slot = os.getenv("EPISODE_SLOT") if kind == "sf" else SCIENCE_SLOT
    if slot not in (SLOTS if kind == "sf" else (SCIENCE_SLOT,)):
        raise RuntimeError("Unknown publication slot.")
    work = BUILD / "daily-video"
    work.mkdir(parents=True, exist_ok=True)
    asset = work / "video.mp4"
    review = {"kind": kind, "day": day, "slot": slot, "run": os.environ["GITHUB_RUN_ID"],
              "publish_at": publish_time(day, slot).isoformat()}
    if kind == "sf":
        source = BUILD / "shorts-factory"
        draft = ROOT / "shorts_factory" / "episodes" / day / slot
        meta = load(draft / "episode.json")
        shutil.copyfile(source / "shorts.mp4", asset)
        review.update(title=meta["caption"], description=meta["description"], comment=meta["pinned"],
                      tags=meta.get("tags", []), preview_sha256=file_hash(source / "preview.mp4"))
    else:
        draft = ROOT / "science-drafts" / day
        meta, staged = load(draft / "meta.json"), load(draft / "staged.json")
        if meta["publish_date"] != day or staged["publish_date"] != day or (
            file_hash(draft / "meta.json") != staged["meta_sha256"]
        ) or not all(
            VIDEO_ID.fullmatch(staged[key]) for key in ("main_id", "shorts_id")
        ) or staged["main_id"] == staged["shorts_id"]:
            raise RuntimeError("Invalid staged science video IDs or date.")
        payload = dispatch_payload()
        if any(key in payload and payload[key] != staged[key] for key in ("main_id", "shorts_id", "shorts_sha256")):
            raise RuntimeError("The dispatch does not match the staged science draft.")
        shutil.copyfile(draft / "shorts-preview.mp4", asset)
        if file_hash(asset) != staged["preview_sha256"]:
            raise RuntimeError("Science preview does not match staged.json.")
        review.update(main_id=staged["main_id"], shorts_id=staged["shorts_id"],
                      main_title=meta["main_title"], shorts_title=meta["shorts_title"],
                      main_description=meta["main_description"], shorts_description=meta["shorts_description"],
                      shorts_sha256=staged["shorts_sha256"],
                      comment=meta["comment"], synthetic=meta.get("containsSyntheticMedia") is True)
    if not review["comment"].strip().endswith("댓글 남겨 주세요"):
        raise RuntimeError("첫 댓글은 '댓글 남겨 주세요'로 끝나야 합니다.")
    review["video_sha256"] = file_hash(asset)
    raw = json_bytes(review)
    (work / "review.json").write_bytes(raw)
    output(fingerprint=hashlib.sha256(raw).hexdigest()[:24])


def notify(kind):
    work = BUILD / "daily-video"
    raw = (work / "review.json").read_bytes()
    review = json.loads(raw)
    planned = datetime.fromisoformat(review["publish_at"])
    if kind == "sf":
        cutoff = planned - timedelta(minutes=10)
        content = f'**쇼츠공장 시안 · {review["title"]}**\n{planned:%Y-%m-%d %H:%M} 공개 예정 · {cutoff:%H:%M}까지 승인'
        preview = BUILD / "shorts-factory" / "preview.mp4"
        if file_hash(preview) != review["preview_sha256"]:
            raise RuntimeError("The Discord attachment differs from the packaged preview.")
    else:
        init_log()
        delivered, delivered_sha = read_log(review["day"], directory=SCIENCE_PREVIEW_LOG)
        if delivered and (delivered["video_sha256"], delivered["shorts_id"]) == (
            review["video_sha256"], review["shorts_id"]
        ):
            print("과학잠깐 시안을 이미 전송했습니다.")
            return
        content = (f'**과학잠깐 시안** · 19:00 전 승인은 19:00, 그 뒤 승인은 바로 공개 · 승인 기한 없음\n'
                   f'본편 {review["main_title"]} · https://studio.youtube.com/video/{review["main_id"]}/edit\n'
                   f'쇼츠 {review["shorts_title"]} · https://studio.youtube.com/video/{review["shorts_id"]}/edit')
        preview = work / "video.mp4"
    if not 0 < preview.stat().st_size <= PREVIEW_LIMIT:
        raise RuntimeError("Discord preview exceeds the 8 MiB limit.")
    button = ":".join([KINDS[kind][1], review["day"], review["run"], hashlib.sha256(raw).hexdigest()[:24]])
    run = f'https://github.com/{os.environ["GITHUB_REPOSITORY"]}/actions/runs/{review["run"]}'
    buttons = [
        {"type": 2, "style": 3, "label": "YouTube 공개 승인", "custom_id": button},
        {"type": 2, "style": 5, "label": "시안 파일 · 메타데이터", "url": run},
    ]
    if kind == "sf":
        day, slot = review["day"], review["slot"]
        key = f"{day}-{slot}"
        allowed, sha = sf_preview_status(day, slot)
        if not allowed:
            return
        # Conditional create/update protects overlapping plans. Keep the claim
        # if the POST outcome or the final log update is uncertain.
        claim = {"state": "sending", "run": review["run"], "fingerprint": button.split(":")[-1]}
        claim_sha = write_log(key, claim, sha, directory=SF_PREVIEW_LOG)
    try:
        discord(content + f'\n첫 댓글 · {review["comment"]}', buttons, preview,
                notify_user=os.getenv("DISCORD_APPROVER_ID"))
    except DiscordRejected:
        if kind == "sf":
            write_log(key, dict(claim, state="failed"), claim_sha, directory=SF_PREVIEW_LOG)
        raise
    if kind == "sf":
        write_log(key, dict(claim, state="delivered"), claim_sha, directory=SF_PREVIEW_LOG)
    if kind == "science":
        draft = ROOT / "science-drafts" / review["day"]
        for name, label in (("thumb.jpg", "본편 썸네일"), ("thumb_shorts.jpg", "쇼츠 세로 표지")):
            if (draft / name).is_file():
                discord(f"과학잠깐 {label}", attachment=draft / name)
            else:
                discord(f"※ 과학잠깐 {label}이 없습니다.")
        write_log(review["day"], {"state": "delivered", "video_sha256": review["video_sha256"],
                                  "shorts_id": review["shorts_id"]}, delivered_sha, directory=SCIENCE_PREVIEW_LOG)


def authorize(kind):
    event, clicked = signed_approval(KINDS[kind][0], "sf" if kind == "sf" else "science-yt")
    now = datetime.now(KST)
    day = date.fromisoformat(event["day"])
    if clicked > now + timedelta(seconds=30) or (kind == "sf" and now.date() > day + timedelta(days=1)):
        raise RuntimeError("Approval is outside the publication window.")
    if kind == "sf":
        valid = day - timedelta(days=1) <= clicked.date() <= day and clicked < publish_time(event["day"], "2150")
    else:
        valid = clicked.date() >= day
    if not valid:
        raise RuntimeError("Approval was clicked outside its valid window.")
    return event, clicked


def approved_review(kind):
    event, clicked = authorize(kind)
    work = BUILD / "daily-video"
    raw = (work / "review.json").read_bytes()
    review = json.loads(raw)
    video = work / "video.mp4"
    slot = review["slot"]
    if (review["kind"], review["day"], review["run"], hashlib.sha256(raw).hexdigest()[:24]) != (
        kind, event["day"], event["run"], event["fingerprint"]
    ) or file_hash(video) != review["video_sha256"] or slot not in (SLOTS if kind == "sf" else SCIENCE_SLOTS):
        raise RuntimeError("The artifact does not match the approved preview.")
    planned = publish_time(review["day"], slot)
    if planned.isoformat() != review["publish_at"]:
        raise RuntimeError("The requested schedule does not match the approved slot.")
    if kind == "sf" and clicked >= planned - timedelta(minutes=10):
        message = f"쇼츠공장 {review['day']} {planned:%H:%M} 시안의 승인 마감이 지났습니다."
        discord(message)
        raise RuntimeError(message)
    return review, video, planned, event["fingerprint"]


def channel_service(kind):
    _, _, _, channel, prefix = KINDS[kind]
    raw = os.environ.get(f"{prefix}_YOUTUBE_OAUTH_JSON")
    if not raw:
        raise RuntimeError(f"Missing {prefix}_YOUTUBE_OAUTH_JSON.")
    channel = os.getenv(f"{prefix}_CHANNEL_ID") or channel
    return youtube(raw, channel=channel), channel


def video_status(planned=None, *, synthetic=False):
    status = {"privacyStatus": "private", "containsSyntheticMedia": synthetic, "selfDeclaredMadeForKids": False}
    if planned is not None:
        if datetime.now(KST) >= planned:
            status["privacyStatus"] = "public"
        else:
            status["publishAt"] = planned.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    return status


def upload_video(service, path, title, description, tags, status, *, category="22"):
    from googleapiclient.http import MediaIoBaseUpload

    snippet = {"title": title, "description": description, "categoryId": category,
               "defaultLanguage": "ko", "defaultAudioLanguage": "ko"}
    if tags:
        snippet["tags"] = tags
    with path.open("rb") as stream:
        request = service.videos().insert(
            part="snippet,status", body={"snippet": snippet, "status": status},
            media_body=MediaIoBaseUpload(stream, mimetype="video/mp4", chunksize=5 * 2**20, resumable=True),
        )
        result = None
        while result is None:
            _, result = request.next_chunk(num_retries=2)
    return result["id"]


def status_of(service, video_id, channel):
    videos = service.videos().list(part="snippet,status", id=video_id).execute().get("items", [])
    if len(videos) != 1 or videos[0]["snippet"]["channelId"] != channel:
        raise RuntimeError("The video is unavailable or belongs to a different channel.")
    return videos[0]["status"]


def confirm_schedule(status, planned):
    if status.get("privacyStatus") == "public" or schedule_matches(status, planned):
        return
    raise RuntimeError("YouTube did not confirm the requested publication status.")


def publish(kind):
    review, video, planned, fingerprint = approved_review(kind)
    directory = KINDS[kind][2]
    key = f'{review["day"]}-{review["slot"]}' if kind == "sf" else review["day"]
    init_log()
    record, sha = read_log(key, directory=directory)
    if record and record["fingerprint"] != fingerprint:
        raise RuntimeError("This slot already has a different approved publication.")
    if record and record["state"] in {"scheduled", "commented"}:
        discord(f'{key} · 이미 승인 처리된 영상입니다.')
        return
    if kind == "sf" and record and not record["videos"]:
        raise RuntimeError("Upload outcome is unknown. Check YouTube Studio before retrying.")
    service, channel = channel_service(kind)
    if kind == "science":
        current_status = {review[f"{role}_id"]: status_of(service, review[f"{role}_id"], channel)
                          for role in ("main", "shorts")}
    if not record:
        record = {"state": "uploading" if kind == "sf" else "scheduling",
                  "fingerprint": fingerprint, "run": review["run"], "publish_at": review["publish_at"],
                  "comment": review["comment"], "videos": []}
        if kind == "science":
            record["videos"] = [{"id": review[f"{role}_id"], "title": review[f"{role}_title"]}
                                for role in ("main", "shorts")]
        sha = write_log(key, record, directory=directory)
    if kind == "sf" and not record["videos"]:
        status = video_status(planned, synthetic=True)
        video_id = upload_video(service, video, review["title"], review["description"], review["tags"], status)
        record["videos"] = [{"id": video_id, "title": review["title"]}]
        record["state"] = "scheduling"
        sha = write_log(key, record, sha, directory=directory)
    if kind == "science" and timedelta(0) < planned - datetime.now(KST) < timedelta(minutes=2):
        sleep((planned - datetime.now(KST)).total_seconds() + 1)  # YouTube rejects a schedule that is about to pass.
    for item in record["videos"]:
        current = current_status[item["id"]] if kind == "science" else status_of(service, item["id"], channel)
        if kind == "science" and current.get("privacyStatus") != "public" and not schedule_matches(current, planned):
            current = service.videos().update(part="status", body={
                "id": item["id"], "status": video_status(planned, synthetic=review["synthetic"]),
            }).execute()["status"]
        confirm_schedule(current, planned)
    record["state"] = "scheduled"
    write_log(key, record, sha, directory=directory)
    released = "바로 공개됨" if datetime.now(KST) >= planned else f"공개 시각 {planned:%H:%M} KST"
    links = "\n".join(f'https://youtu.be/{item["id"]} · {item["title"]}' for item in record["videos"])
    discord(f'{key} · YouTube 승인 처리 완료 · {released}\n{links}')
    output(late=int(datetime.now(KST) >= planned))


def comment_on(service, channel, video_id, text):
    token = None
    while True:
        page = service.commentThreads().list(
            part="snippet", videoId=video_id, textFormat="plainText", maxResults=100, pageToken=token,
        ).execute()
        for thread in page.get("items", []):
            comment = thread["snippet"]["topLevelComment"]
            snippet = comment["snippet"]
            if snippet.get("authorChannelId", {}).get("value") == channel and snippet["textDisplay"] == text:
                return comment["id"]
        token = page.get("nextPageToken")
        if not token:
            break
    result = service.commentThreads().insert(part="snippet", body={"snippet": {
        "channelId": channel, "videoId": video_id, "topLevelComment": {"snippet": {"textOriginal": text}},
    }}).execute()
    return result["snippet"]["topLevelComment"]["id"]


def comments(kind):
    directory = KINDS[kind][2]
    response = github("GET", f"git/trees/{LOG_BRANCH}")
    if response.status_code == 404:
        return
    response.raise_for_status()
    tree = next((entry["sha"] for entry in response.json()["tree"] if entry["path"] == directory), None)
    if not tree:
        return
    response = github("GET", f"git/trees/{tree}")
    response.raise_for_status()
    keys = [Path(item["path"]).stem for item in response.json()["tree"]
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}(?:-\d{4})?\.json", item["path"])]
    connection = None
    failures = []
    for key in sorted(keys):
        record, sha = read_log(key, directory=directory)
        if not record or record["state"] not in {"scheduled", "scheduling"} or not record["videos"]:
            continue
        if datetime.now(KST) < datetime.fromisoformat(record["publish_at"]):
            continue
        if connection is None:
            connection = channel_service(kind)
        service, channel = connection
        for item in record["videos"]:
            if item.get("comment_id"):
                continue
            try:
                if status_of(service, item["id"], channel)["privacyStatus"] != "public":
                    continue
                comment_id = comment_on(service, channel, item["id"], record["comment"])
                item["comment_id"] = comment_id
                try:
                    sha = write_log(key, record, sha, directory=directory)
                except Exception:
                    del item["comment_id"]
                    raise
                discord(f'YouTube 공개 및 첫 댓글 확인 · {item["title"]}\nhttps://youtu.be/{item["id"]}')
            except Exception as error:
                failures.append(type(error).__name__)
        if all(item.get("comment_id") for item in record["videos"]):
            record["state"] = "commented"
            write_log(key, record, sha, directory=directory)
    if failures:
        raise RuntimeError("Comment follow-up failed: " + ", ".join(failures))


def release_science_reel(kind):
    if kind != "science" or os.getenv("SCIENCE_INSTAGRAM_ENABLED") != "1":
        return
    from science_reels import destination, publish_review

    day = datetime.now(KST).date().isoformat()
    record, _ = read_log(day, directory=KINDS[kind][2])
    if not record or record["state"] not in {"scheduled", "commented"} or datetime.now(KST) < publish_time(day, SCIENCE_SLOT):
        return
    name = "science-yt-review-" + record["fingerprint"]
    response = github("GET", f'actions/runs/{record["run"]}/artifacts', params={"name": name})
    response.raise_for_status()
    artifact = next((item for item in response.json()["artifacts"] if item["name"] == name and not item["expired"]), None)
    if not artifact or artifact["size_in_bytes"] > PREVIEW_LIMIT + 2**20:
        raise RuntimeError("The approved Instagram preview artifact is unavailable.")
    response = github("GET", f'actions/artifacts/{artifact["id"]}/zip')
    response.raise_for_status()
    work = BUILD / "science-daily-reel"
    work.mkdir(parents=True, exist_ok=True)
    video = work / "video.mp4"
    with ZipFile(BytesIO(response.content)) as archive:
        if archive.getinfo("video.mp4").file_size > PREVIEW_LIMIT or archive.getinfo("review.json").file_size > 65536:
            raise RuntimeError("Invalid approved Instagram preview artifact size.")
        raw = archive.read("review.json")
        if hashlib.sha256(raw).hexdigest()[:24] != record["fingerprint"]:
            raise RuntimeError("Instagram review differs from the approved metadata.")
        video.write_bytes(archive.read("video.mp4"))
    review = json.loads(raw)
    username, account = destination()
    review.update(title=review["shorts_title"], caption=review["shorts_description"][:2200],
                  username=username, account=account)
    publish_review(review, video)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=KINDS)
    operations = {"find": find_previews, "check": check_preview, "package": package, "notify": notify, "authorize": authorize,
                  "publish": publish, "comment": comments, "release-reel": release_science_reel}
    parser.add_argument("operation", choices=operations)
    args = parser.parse_args()
    try:
        operations[args.operation](args.kind)
    except Exception as error:
        print(str(error) if isinstance(error, RuntimeError) else type(error).__name__, file=sys.stderr)
        sys.exit(1)
