"""Prepare an approved Shorts artifact and publish it through YouTube's API."""

import argparse
from contextlib import nullcontext
from datetime import datetime, time, timedelta, timezone
import hashlib
import hmac
from io import BytesIO
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
from time import sleep
from zipfile import ZipFile

KST = timezone(timedelta(hours=9), "KST")
ROOT = Path(__file__).resolve().parent
BUILD = ROOT / "build"
TARGET_CHANNEL = "UCXlCv5U9bn5wVJ6VoHJ_fvA"
LOG_BRANCH = "publish-log"
STATE_ARTIFACT = "puzzlejam-publication-state"
REVISED_PREVIEW_LOG = "revised-preview"
YOUTUBE_TITLE_HASHTAGS = "#shorts #착시 #신기한영상"
DISCORD_EPOCH_MS = 1420070400000
PREVIEW_FROM = time(15, 50)  # earliest KST time a scheduled preview may be sent


def dates():
    now = datetime.now(KST)
    return now, datetime.combine(now.date(), time(19), KST)


def json_bytes(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def file_hash(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


class DiscordRejected(RuntimeError):
    """Discord rejected the request, with no earlier uncertain delivery."""


def discord(content, buttons=None, attachment=None, notify_user=None):
    import requests

    channel = os.environ["DISCORD_CHANNEL_ID"]
    payload = {"content": content, "allowed_mentions": {"parse": []},
               "nonce": secrets.token_hex(12), "enforce_nonce": True}
    if notify_user and re.fullmatch(r"[0-9]{16,22}", notify_user):
        payload["content"] = f"<@{notify_user}> " + content
        payload["allowed_mentions"]["users"] = [notify_user]
    if buttons:
        payload["components"] = [{"type": 1, "components": buttons}]
    kwargs = {"json": payload}
    with attachment.open("rb") if attachment else nullcontext() as stream:
        if stream:
            kwargs = {
                "data": {"payload_json": json_bytes(payload).decode()},
                "files": {"files[0]": (attachment.name, stream,
                                       {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}
                                       .get(attachment.suffix.lower(), "video/mp4"))},
            }
        uncertain = False
        for attempt in range(3):
            if stream:
                stream.seek(0)
            delay = 2 ** attempt
            try:
                response = requests.post(
                    f"https://discord.com/api/v10/channels/{channel}/messages",
                    headers={"Authorization": "Bot " + os.environ["DISCORD_BOT_TOKEN"]},
                    timeout=(10, 35), **kwargs,
                )
            except (requests.ConnectionError, requests.Timeout):
                uncertain = True
                if attempt == 2:
                    raise RuntimeError("Discord did not respond after three delivery attempts.") from None
            else:
                if response.ok:
                    if attachment:
                        print(f"Discord accepted the preview attachment (message {response.json()['id']}).")
                    return
                status = response.status_code
                uncertain |= not (400 <= status < 500 and status != 408)
                error = RuntimeError if uncertain else DiscordRejected
                if status == 429:
                    try:
                        delay = float(response.headers.get("Retry-After") or response.json()["retry_after"])
                    except (KeyError, TypeError, ValueError):
                        raise error("Discord rate limited delivery without a usable retry delay.") from None
                if attempt == 2 or status not in {429, 500, 502, 503, 504} or not 0 <= delay <= 15:
                    raise error(f"Discord message failed with HTTP {status}.")
            sleep(delay)


def prepare():
    from render_short import episode, render, render_reel
    from soundtrack import soundtrack

    now, publish_at = dates()
    late = os.getenv("LATE_PREVIEW") == "1"
    catch_up = os.getenv("CATCH_UP_PREVIOUS") == "1"
    if catch_up and (late or os.getenv("GITHUB_EVENT_NAME") != "workflow_dispatch"):
        raise RuntimeError("A previous-day preview requires a manual catch-up run.")
    if late and (now < publish_at or now.hour == 23 and now.minute >= 55):
        raise RuntimeError("A late preview can be sent between 19:00 and 23:55 KST.")
    if not late and now >= publish_at - timedelta(minutes=3):
        raise RuntimeError("Today's review deadline has passed.")
    episode_at = publish_at - timedelta(days=1) if catch_up else publish_at
    BUILD.mkdir(exist_ok=True)
    plan = episode(episode_at.date())
    music, track = soundtrack(episode_at.date(), ROOT / "assets")
    if not music.is_file():
        if os.environ.get("ALLOW_NO_MUSIC") != "1":
            raise RuntimeError(f"Missing soundtrack asset: {music.name}.")
        music = track = None
    video = render(plan, BUILD, music)
    reel = render_reel(video, plan, BUILD)
    package_preview(plan, now, episode_at, video, reel, track, late=late)


def restore_preview():
    now, publish_at = dates()
    late = now >= publish_at
    if (not late and now >= publish_at - timedelta(minutes=3)) or now >= late_deadline(now):
        raise RuntimeError("The review window is closed.")
    source_run = os.environ["RESTORE_PREVIEW_RUN"]
    manifest = json.loads((BUILD / "review.json").read_bytes())
    if (manifest["day"] != now.date().isoformat() or manifest["run"] != source_run
            or manifest.get("revised") or manifest["publish_at"] != publish_at.isoformat()):
        raise RuntimeError("Select today's original preview run.")
    video, reel = BUILD / "review.mp4", BUILD / "reel.mp4"
    if file_hash(video) != manifest["video_sha256"] or file_hash(reel) != manifest["reel_sha256"]:
        raise RuntimeError("The original video files failed their integrity check.")
    manifest.update(run=os.environ["GITHUB_RUN_ID"], revised=True, restored_from=source_run, late=late,
                    publish_on_approval=late)
    write_preview_files(manifest, video)


def late_deadline(now):
    return datetime.combine(now.date(), time(23, 55), KST)


def package_preview(plan, now, publish_at, video, reel, track, *, late=False):
    description = plan["description"]
    manifest = {
        "day": publish_at.date().isoformat(),
        "run": os.environ["GITHUB_RUN_ID"],
        "publish_at": publish_at.isoformat(),
        "publish_on_approval": late or publish_at.date() != now.date(),
        "titles": [f"{title} {YOUTUBE_TITLE_HASHTAGS}" for title in plan["title_candidates"]],
        "description": description,
        "comment": plan["youtube_comment"],
        "video_sha256": file_hash(video),
        "reel_sha256": file_hash(reel),
        "instagram_caption": f'{plan["title"]}\n\n' + description,
        "instagram_comment": plan["instagram_comment"],
        "music": track,
    }
    if late:
        manifest["late"] = True
    if publish_at.date() != now.date():
        manifest["approval_day"] = now.date().isoformat()
        if os.getenv("REVISION_ORIGINAL_MESSAGE"):
            manifest["revised"] = True
    write_preview_files(manifest, video)


def write_preview_files(manifest, video):
    from imageio_ffmpeg import get_ffmpeg_exe

    (BUILD / "review.json").write_bytes(json_bytes(manifest))
    preview = BUILD / "discord-preview.mp4"
    subprocess.run([
        get_ffmpeg_exe(), "-v", "error", "-i", str(video), "-vf", "scale=540:960",
        "-c:v", "libx264", "-preset", "fast", "-crf", "22", "-maxrate", "1800k",
        "-bufsize", "3600k", "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart",
        "-y", str(preview),
    ], check=True)
    if preview.stat().st_size > 8 * 1024 * 1024:
        raise RuntimeError("Discord preview exceeds the attachment limit configured by this workflow.")


def playlist_notice(day):
    from playlist import notice

    return notice(day)


def notify():
    raw = (BUILD / "review.json").read_bytes()
    review = json.loads(raw)
    now, publish_at = dates()
    late = review.get("late") is True
    revised = review.get("revised") is True
    day = review["day"]
    approval_day = review.get("approval_day", day)
    catch_up = approval_day != day
    if os.getenv("GITHUB_EVENT_NAME") in {"schedule", "repository_dispatch"}:
        # Send the scheduled preview as soon as it is ready after the 15:50 KST window opens.
        if now.time() < PREVIEW_FROM:
            raise RuntimeError("The scheduled preview cannot be sent before 15:50 KST.")
    if (approval_day != now.date().isoformat()
            or (late and (now < publish_at or now >= late_deadline(now)))
            or (not late and now >= publish_at - timedelta(minutes=3))):
        raise RuntimeError("The approval window has closed.")
    fingerprint = hashlib.sha256(raw).hexdigest()[:24]
    key = f'{approval_day}:{review["run"]}:{fingerprint}'
    repo_url = f'https://github.com/{os.environ["GITHUB_REPOSITORY"]}'
    destinations = "유튜브·인스타그램" if os.getenv("PUZZLEJAM_INSTAGRAM_ENABLED") == "1" else "유튜브"
    immediate = catch_up or review.get("publish_on_approval") is True
    timing = (f"승인하면 바로 {destinations} 공개 · 승인 기한 없음" if immediate else
              f"19:00 전 승인은 19:00, 그 뒤 승인은 바로 {destinations} 공개 · 승인 기한 없음")
    action = "approve-late" if late else "approve"
    if revised:
        init_log()
        if read_log(day)[0] or read_log(day, directory="instagram-log")[0]:
            raise RuntimeError("A previous preview has already entered publication. The revised edit was not sent.")
        prior, sha = read_log(day, directory=REVISED_PREVIEW_LOG)
        revision = {"state": "active", "run": review["run"], "fingerprint": fingerprint}
        if prior != revision:
            write_log(day, revision, sha, directory=REVISED_PREVIEW_LOG)
    discord(
        ("**원본 영상으로 복구**\n" if review.get("restored_from") else
         "**교체 시안**\n" if revised else "")
        + (f"**{day} 누락분 복구**\n" if catch_up else "")
        + f'**{review["titles"][0]}**\n발송 {now:%Y-%m-%d %H:%M} KST · {timing}'
        + (f'\n음악 · {review["music"]}' if review["music"] else "\n나레이션만 들어간 시안입니다.")
        + playlist_notice(datetime.strptime(day, "%Y-%m-%d").date()),
        [
            {"type": 2, "style": 3, "label": "승인 후 공개" if immediate else "이 영상 승인",
             "custom_id": action + ":" + key},
            {"type": 2, "style": 5, "label": "GitHub 원본", "url": f'{repo_url}/actions/runs/{review["run"]}'},
        ],
        BUILD / "discord-preview.mp4", notify_user=os.getenv("DISCORD_APPROVER_ID"),
    )
    old = os.getenv("REVISION_ORIGINAL_MESSAGE", "")
    if revised and re.fullmatch(r"[0-9]{16,22}", old):
        import requests

        channel = os.environ["DISCORD_CHANNEL_ID"]
        result = requests.patch(f"https://discord.com/api/v10/channels/{channel}/messages/{old}",
                                headers={"Authorization": "Bot " + os.environ["DISCORD_BOT_TOKEN"]},
                                json={"components": [], "allowed_mentions": {"parse": []}}, timeout=20)
        if not result.ok:
            print(f"::warning::The original button could not be removed (HTTP {result.status_code}).")


def preview_window():
    now, publish_at = dates()
    manual = os.getenv("GITHUB_EVENT_NAME") == "workflow_dispatch"
    late = manual and os.getenv("LATE_PREVIEW") == "1"
    catch_up = manual and os.getenv("CATCH_UP_PREVIOUS") == "1"
    if late:
        open_now = publish_at <= now < late_deadline(now)
    else:
        open_now = (manual or now.time() >= PREVIEW_FROM) and now < publish_at - timedelta(minutes=3)
    if not open_now:
        print(f"::notice::Preview skipped at {now:%H:%M} KST because its delivery window is closed.")
        return
    if catch_up:
        day = (now.date() - timedelta(days=1)).isoformat()
        if read_log(day)[0] or read_log(day, directory="instagram-log")[0]:
            raise RuntimeError("The previous episode already has a publication record.")
    if not manual:
        start = datetime.combine(now.date(), time(), KST).astimezone(timezone.utc)
        end = start + timedelta(days=1)
        created = f"{start:%Y-%m-%dT%H:%M:%SZ}..{end:%Y-%m-%dT%H:%M:%SZ}"
        response = github("GET", "actions/workflows/prepare.yml/runs",
                          params={"branch": "main", "created": created, "status": "completed", "per_page": 50})
        response.raise_for_status()
        for run in response.json()["workflow_runs"]:
            response = github("GET", f'actions/runs/{run["id"]}/jobs')
            response.raise_for_status()
            if any(step["name"] in {"Send preview to Discord", "Run python pipeline.py notify"}
                   and step["conclusion"] == "success"
                   for job in response.json()["jobs"] for step in job.get("steps", [])):
                print("A preview has already been delivered today.")
                return
    with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as output:
        output.write("open=1\n")


RETRY_TIMES = (time(16, 10), time(16, 30), time(17, 0))  # Cloudflare 재시도 시각(KST)


def preview_failed():
    """시안 제작이 실패하면 디스코드로 바로 알리고, 다음 자동 재시도 시각을 적는다."""
    now, _ = dates()
    run = f'https://github.com/{os.environ["GITHUB_REPOSITORY"]}/actions/runs/{os.environ["GITHUB_RUN_ID"]}'
    later = [t for t in RETRY_TIMES if t > now.time()]
    note = (f"{later[0]:%H:%M}에 자동으로 다시 시도합니다." if later and os.getenv("LATE_PREVIEW") != "1"
            else "자동 재시도가 더 없습니다. 다시 보내 달라고 말씀해 주세요.")
    discord(f"⚠️ 퍼즐잠깐 시안 제작이 {now:%H:%M}에 실패했어요(나레이션 응답 없음 등). {note}",
            [{"type": 2, "style": 5, "label": "실행 기록 (GitHub)", "url": run}],
            notify_user=os.getenv("DISCORD_APPROVER_ID"))


def send_approval_check():
    now, _ = dates()
    nonce = secrets.token_hex(12)
    key = f"check:{now.date().isoformat()}:{os.environ['GITHUB_RUN_ID']}:{nonce}"
    discord("퍼즐잠깐 자동화 연결 테스트입니다. 아래 버튼으로 Discord에서 GitHub까지 확인합니다. 영상 업로드는 실행되지 않습니다.", [
        {"type": 2, "style": 1, "label": "연결 확인", "custom_id": key},
    ])


def signed_approval(event_type, prefix=None):
    document = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
    if document.get("action") != event_type:
        raise RuntimeError("Unexpected GitHub approval event type.")
    event = document["client_payload"]
    patterns = {
        "day": r"[0-9]{4}-[0-9]{2}-[0-9]{2}", "run": r"[0-9]{1,20}",
        "fingerprint": r"[a-f0-9]{24}", "actor": r"[0-9]{16,22}", "interaction": r"[0-9]{16,22}",
    }
    keys = tuple(patterns)
    if any(not isinstance(event.get(key), str) or not re.fullmatch(patterns[key], event[key]) for key in keys):
        raise RuntimeError("Malformed approval.")
    fields = [event[key] for key in keys]
    if prefix:
        fields.insert(0, prefix)
    canonical = "|".join(fields).encode()
    expected = hmac.new(os.environ["APPROVAL_SIGNING_KEY"].encode(), canonical, "sha256").hexdigest()
    proof = event.get("proof")
    if not isinstance(proof, str) or not re.fullmatch(r"[a-f0-9]{64}", proof) or not hmac.compare_digest(expected, proof):
        raise RuntimeError("Approval signature validation failed.")
    if event["actor"] != os.environ["DISCORD_APPROVER_ID"]:
        raise RuntimeError("Unexpected Discord approver.")
    clicked_ms = (int(event["interaction"]) >> 22) + DISCORD_EPOCH_MS
    clicked_at = datetime.fromtimestamp(clicked_ms / 1000, KST)
    return event, clicked_at


def approval(*, check=False):
    kind = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes()).get("action")
    late = not check and kind == "puzzlejam-approved-late"
    event_type = "puzzlejam-approval-check" if check else "puzzlejam-approved-late" if late else "puzzlejam-approved"
    event, clicked_at = signed_approval(event_type, "check" if check else "late" if late else None)
    # 승인 기한 없음(사용자 지시 2026-12-14): 시안 날짜의 19:00 전 승인은 19:00 공개, 그 뒤 승인은 즉시 공개.
    now, _ = dates()
    day = datetime.strptime(event["day"], "%Y-%m-%d").date()
    if clicked_at > now + timedelta(seconds=30) or clicked_at.date() < day or (check and now.date() != day):
        raise RuntimeError("The approval click was outside its valid window.")
    event["late"] = late
    return event, datetime.combine(day, time(19), KST)


def confirm_approval_check():
    approval(check=True)
    discord("디스코드 → Cloudflare → GitHub 연결 확인 완료. 이 테스트는 YouTube에 영상을 올리지 않았습니다.")


def youtube(raw=None, *, channel=TARGET_CHANNEL):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_httplib2 import AuthorizedHttp
    from googleapiclient.discovery import build
    from googleapiclient.http import build_http

    if raw is None:
        raw = os.environ.get("YOUTUBE_OAUTH_JSON")
    if not raw:
        raise RuntimeError("Add the 퍼즐잠깐 channel OAuth credentials as YOUTUBE_OAUTH_JSON in GitHub Actions secrets.")
    info = json.loads(raw)
    credentials = Credentials.from_authorized_user_info(info)
    credentials.refresh(Request())
    # Google's transport passes resumable-upload HTTP 308 responses to the uploader.
    transport = build_http()
    transport.timeout = 25
    service = build("youtube", "v3", http=AuthorizedHttp(credentials, http=transport), cache_discovery=False)
    channels = service.channels().list(part="id", mine=True).execute().get("items", [])
    if not any(item["id"] == channel for item in channels):
        raise RuntimeError(f"YouTube OAuth must belong to channel {channel}.")
    return service


def verify_youtube():
    youtube()
    print(f"Verified YouTube channel {TARGET_CHANNEL}.")


def github(method, endpoint, **kwargs):
    import requests

    repo = os.environ["GITHUB_REPOSITORY"]
    response = requests.request(
        method, f"https://api.github.com/repos/{repo}/{endpoint}",
        headers={
            "Authorization": "Bearer " + os.environ["GH_TOKEN"],
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }, timeout=20, **kwargs,
    )
    return response


def read_log(day, *, directory="publication-log"):
    import base64

    response = github("GET", f"contents/{directory}/{day}.json", params={"ref": LOG_BRANCH})
    if response.status_code == 404:
        return None, None
    response.raise_for_status()
    data = response.json()
    return json.loads(base64.b64decode(data["content"])), data["sha"]


def write_log(day, data, sha=None, *, directory="publication-log"):
    import base64

    payload = {
        "message": f"Record {day} publication: {data['state']}",
        "content": base64.b64encode(json_bytes(data)).decode(),
        "branch": LOG_BRANCH,
    }
    if sha:
        payload["sha"] = sha
    endpoint = f"contents/{directory}/{day}.json"
    for attempt in range(4):
        response = github("PUT", endpoint, json=payload)
        if response.status_code != 409 or attempt == 3:
            break
        _, current_sha = read_log(day, directory=directory)
        if current_sha != sha:
            break
        sleep(0.25 * 2 ** attempt + secrets.randbelow(250) / 1000)
    response.raise_for_status()
    return response.json()["content"]["sha"]


def init_log():
    response = github("GET", f"git/ref/heads/{LOG_BRANCH}")
    if response.status_code == 404:
        response = github("POST", "git/refs", json={
            "ref": f"refs/heads/{LOG_BRANCH}", "sha": os.environ["GITHUB_SHA"],
        })
        if response.status_code == 422:
            response = github("GET", f"git/ref/heads/{LOG_BRANCH}")
    response.raise_for_status()


def published_video(day, entry):
    run = entry["publication_run"]
    response = github("GET", f"actions/runs/{run}/artifacts", params={"name": STATE_ARTIFACT})
    response.raise_for_status()
    artifacts = response.json()["artifacts"]
    active = next((item for item in artifacts if item["name"] == STATE_ARTIFACT and not item["expired"]), None)
    if not active or active["size_in_bytes"] > 64 * 1024:
        raise RuntimeError("The private publication state is unavailable. Check YouTube Studio before retrying.")
    archive = github("GET", f"actions/artifacts/{active['id']}/zip")
    archive.raise_for_status()
    with ZipFile(BytesIO(archive.content)) as bundle:
        item = bundle.getinfo("publication-state.json")
        if item.file_size > 4096:
            raise RuntimeError("Invalid publication state size.")
        state = json.loads(bundle.read(item))
    if state["day"] != day or state["review_sha256"] != entry["review_sha256"]:
        raise RuntimeError("Publication state belongs to a different approved video.")
    return state["video_id"]


def approved_review():
    event, publish_at = approval()
    raw = (BUILD / "review.json").read_bytes()
    review = json.loads(raw)
    video = BUILD / "review.mp4"
    approval_day = review.get("approval_day", review["day"])
    if approval_day != review["day"]:
        if event["late"]:
            raise RuntimeError("Catch-up reviews use the regular approval deadline.")
        publish_at -= timedelta(days=1)
    if review["day"] != publish_at.date().isoformat() or (
        approval_day, review["run"], hashlib.sha256(raw).hexdigest()[:24],
    ) != (
        event["day"], event["run"], event["fingerprint"],
    ) or file_hash(video) != review["video_sha256"] or review["publish_at"] != publish_at.isoformat():
        raise RuntimeError("The video or metadata does not match the approved preview.")
    if (review.get("late") is True) != event["late"]:
        raise RuntimeError("The approval does not match the preview publication mode.")
    active_revision, _ = read_log(review["day"], directory=REVISED_PREVIEW_LOG)
    if active_revision and (active_revision.get("run"), active_revision.get("fingerprint")) != (
        event["run"], event["fingerprint"],
    ):
        raise RuntimeError("This preview was replaced. Use the newest preview in Discord.")
    return review, publish_at, hashlib.sha256(raw).hexdigest()


def publishes_now(review, publish_at):
    return (review.get("publish_on_approval") is True or "approval_day" in review
            or datetime.now(KST) >= publish_at)


def run_in_progress(run):
    """Another approval run is still publishing this record; the timed follow-up must not repeat its steps."""
    if not run or run == os.environ.get("GITHUB_RUN_ID"):
        return False
    response = github("GET", f"actions/runs/{run}")
    return response.ok and response.json().get("status") != "completed"


def publish():
    review, publish_at, full_hash = approved_review()
    video = BUILD / "review.mp4"
    day = review["day"]
    immediate = publishes_now(review, publish_at)
    service = youtube()
    init_log()
    log, sha = read_log(day)
    if not log:
        log = {"state": "uploading", "review_sha256": full_hash,
               "publication_run": os.environ["GITHUB_RUN_ID"], "comment": review["comment"]}
        sha = write_log(day, log)
        video_id, title = upload_private(service, video, review)
        (BUILD / "publication-state.json").write_bytes(json_bytes({
            "day": day, "review_sha256": full_hash, "video_id": video_id,
        }))
        log.update(state="uploaded_private", title=title)
        sha = write_log(day, log, sha)
    elif log.get("review_sha256") != full_hash or log["state"] not in {"uploaded_private", "schedule_unconfirmed", "published"}:
        print(f"An upload is already recorded for this day ({log['state']}).")
        return
    else:
        video_id = published_video(day, log)

    title = log["title"]
    status = service.videos().list(part="status", id=video_id).execute().get("items", [])
    if not status:
        raise RuntimeError("YouTube could not locate the previously uploaded private video.")
    status = status[0]["status"]
    now = datetime.now(KST)
    if immediate or (
        not schedule_matches(status, publish_at) and now >= publish_at - timedelta(minutes=1)
    ):
        if not immediate and now < publish_at:
            sleep((publish_at - now).total_seconds())
        if status.get("privacyStatus") == "private":
            status = service.videos().update(part="status", body={"id": video_id, "status": {
                "privacyStatus": "public", "selfDeclaredMadeForKids": False,
            }}).execute().get("status", {})
        if status.get("privacyStatus") != "public":
            raise RuntimeError("YouTube did not confirm that the approved video was made public.")
        log["state"] = "published"
        write_log(day, log, sha)
        discord(f"YouTube 공개 확인 · {title}\nhttps://www.youtube.com/shorts/{video_id}")
        follow_up(video_id=video_id, publication_day=day)
        return
    if not schedule_matches(status, publish_at):
        if status.get("privacyStatus") != "private":
            raise RuntimeError("Only the private, approved upload can be scheduled.")
        scheduled = publish_at.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
        status = service.videos().update(part="status", body={"id": video_id, "status": {
            "privacyStatus": "private", "publishAt": scheduled, "selfDeclaredMadeForKids": False,
        }}).execute().get("status", {})

    confirmed = schedule_matches(status, publish_at)
    log["state"] = "scheduled" if confirmed else "schedule_unconfirmed"
    write_log(day, log, sha)
    discord(f"19:00 YouTube 예약 확인 · {title}" if confirmed else
            f"YouTube 업로드 완료 · 공개 예약 확인 필요 · {title}")
    if not confirmed:
        raise RuntimeError("YouTube returned a video but did not confirm the requested schedule.")


def schedule_matches(status, publish_at):
    returned = status.get("publishAt")
    return bool(status.get("privacyStatus") == "private" and returned and datetime.fromisoformat(returned) == publish_at)


def upload_private(service, video, review):
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload

    for index, title in enumerate(review["titles"]):
        request = service.videos().insert(part="snippet,status", body={
            "snippet": {"title": title, "description": review["description"], "categoryId": "24"},
            "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": False},
        }, media_body=MediaFileUpload(str(video), mimetype="video/mp4", chunksize=5 * 2**20, resumable=True))
        try:
            result = None
            while result is None:
                _, result = request.next_chunk(num_retries=2)
        except HttpError as error:
            try:
                reasons = json.loads(error.content).get("error", {}).get("errors", [])
            except (UnicodeDecodeError, ValueError, AttributeError):
                reasons = []
            rejected_title = any(item.get("reason") == "invalidTitle" for item in reasons)
            if error.resp.status == 400 and rejected_title and index + 1 < len(review["titles"]):
                continue
            raise RuntimeError(f"YouTube upload failed with HTTP {error.resp.status}. Check Studio before retrying.") from None
        return result["id"], title
    raise RuntimeError("Approved review has no usable title.")


def recover_youtube():
    now, publish_at = dates()
    if now < publish_at:
        raise RuntimeError("The scheduled public time has not arrived.")
    day = now.date().isoformat()
    raw = (BUILD / "review.json").read_bytes()
    review = json.loads(raw)
    video = BUILD / "review.mp4"
    log, sha = read_log(day)
    if (
        not log or log["state"] != "uploading"
        or log["review_sha256"] != hashlib.sha256(raw).hexdigest()
        or review["day"] != day or review["run"] != os.environ["RECOVERY_REVIEW_RUN"]
        or file_hash(video) != review["video_sha256"]
    ):
        raise RuntimeError("Recovery requires the exact approved video with an unfinished upload today.")

    prior_run = github("GET", f'actions/runs/{log["publication_run"]}')
    prior_run.raise_for_status()
    prior = prior_run.json()
    if (prior.get("event"), prior.get("conclusion"), prior.get("path")) != (
        "repository_dispatch", "failure", ".github/workflows/publish.yml",
    ):
        raise RuntimeError("The original approval run is not a failed publication run.")

    prior_id = os.environ["FAILED_YOUTUBE_VIDEO_ID"]
    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", prior_id):
        raise RuntimeError("Invalid ID for the unfinished upload.")
    service = youtube()
    items = service.videos().list(part="snippet,status,contentDetails", id=prior_id).execute().get("items", [])
    if len(items) != 1:
        raise RuntimeError("Could not verify the unfinished video in the channel.")
    item = items[0]
    if (
        item["snippet"]["channelId"] != TARGET_CHANNEL or item["snippet"]["title"] not in review["titles"]
        or item["status"].get("privacyStatus") != "private" or item["status"].get("publishAt")
        or item["status"].get("uploadStatus") == "processed"
        or item.get("contentDetails", {}).get("duration") not in (None, "PT0S", "P0D")
    ):
        raise RuntimeError("The original upload is not verifiably incomplete. Check YouTube Studio.")

    log.update(
        state="recovery_uploading", original_publication_run=log["publication_run"],
        publication_run=os.environ["GITHUB_RUN_ID"],
    )
    sha = write_log(day, log, sha)
    video_id, title = upload_private(service, video, review)
    (BUILD / "publication-state.json").write_bytes(json_bytes({
        "day": day, "review_sha256": log["review_sha256"], "video_id": video_id,
    }))
    log.update(state="uploaded_private", title=title)
    sha = write_log(day, log, sha)
    status = service.videos().update(part="status", body={"id": video_id, "status": {
        "privacyStatus": "public", "selfDeclaredMadeForKids": False,
    }}).execute().get("status", {})
    if status.get("privacyStatus") != "public":
        raise RuntimeError("YouTube did not confirm that the recovery upload was made public.")
    log["state"] = "published"
    write_log(day, log, sha)
    discord(f"YouTube 공개 복구 · {title}\nhttps://www.youtube.com/shorts/{video_id}")


def follow_up(*, video_id=None, publication_day=None):
    now, publish_at = dates()
    if publication_day is None and now < publish_at:
        print("The scheduled public time has not arrived.")
        return
    day = publication_day or now.date().isoformat()
    log, sha = read_log(day)
    if publication_day is None and log and log["state"] != "commented" and run_in_progress(log.get("publication_run")):
        print("The approval run is still publishing this video.")
        return
    if not log or log["state"] not in {"scheduled", "schedule_unconfirmed", "uploaded_private", "published"}:
        if log and log["state"] in {"uploading", "recovery_uploading"}:
            raise RuntimeError("An upload attempt has no recorded outcome. Check YouTube Studio.")
        print("No pending public video for this day.")
        return
    service = youtube()
    video_id = video_id or published_video(day, log)
    info = service.videos().list(part="status", id=video_id).execute()["items"]
    if not info or info[0]["status"]["privacyStatus"] != "public":
        raise RuntimeError("Video is not public yet. The next follow-up can check again.")
    page_token = None
    while True:
        page = service.commentThreads().list(
            part="snippet", videoId=video_id, textFormat="plainText", maxResults=100, pageToken=page_token,
        ).execute()
        existing = next((item["snippet"]["topLevelComment"] for item in page.get("items", [])
                         if item["snippet"]["topLevelComment"]["snippet"].get("authorChannelId", {}).get("value") == TARGET_CHANNEL
                         and item["snippet"]["topLevelComment"]["snippet"]["textDisplay"] == log["comment"]), None)
        page_token = page.get("nextPageToken")
        if existing or not page_token:
            break
    if not existing:
        service.commentThreads().insert(part="snippet", body={"snippet": {
            "channelId": TARGET_CHANNEL, "videoId": video_id,
            "topLevelComment": {"snippet": {"textOriginal": log["comment"]}},
        }}).execute()
    log["state"] = "commented"
    write_log(day, log, sha)
    discord(f'YouTube 공개 및 댓글 확인 · {log["title"]}')


if __name__ == "__main__":
    operations = {"preview-window": preview_window, "preview-failed": preview_failed, "prepare": prepare, "restore-preview": restore_preview,
                  "notify": notify, "authorize": approval, "publish": publish,
                  "recover-youtube": recover_youtube,
                  "follow-up": follow_up, "verify-youtube": verify_youtube,
                  "send-approval-check": send_approval_check, "confirm-approval-check": confirm_approval_check}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=operations)
    try:
        operations[parser.parse_args().operation]()
    except Exception as error:
        # Third-party API errors can include request details. Keep credentials out of CI logs.
        if isinstance(error, RuntimeError):
            print(error, file=sys.stderr)
        else:
            print(f"Pipeline failed ({type(error).__name__}). Check the service configuration.", file=sys.stderr)
        sys.exit(1)
