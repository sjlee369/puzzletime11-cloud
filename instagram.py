"""Publish the approved Reels variant through Meta's Instagram Platform."""
import argparse
from datetime import date, datetime
import os
import re
import sys
from time import sleep
from urllib.parse import urlparse

import requests

from pipeline import BUILD, KST, approved_review, dates, discord, file_hash, init_log, publishes_now, read_log, run_in_progress, write_log

HOST = "https://graph.facebook.com"
UPLOAD = "https://rupload.facebook.com/ig-api-upload"
TARGET_USERNAME = "puzzletime11"
LOG_DIR = "instagram-log"
API_VERSION = "v27.0"


def meta_response(response, action):
    try:
        result = response.json()
    except ValueError:
        result = {}
    if not response.ok or "error" in result:
        error = result.get("error", {})
        details = "/".join(str(error[k]) for k in ("code", "error_subcode") if isinstance(error.get(k), int))
        code = f", Meta {details}" if details else ""
        raise RuntimeError(f"Instagram {action}: HTTP {response.status_code}{code}.")
    return result


def api(method, resource, *, action, **kwargs):
    response = requests.request(
        method, f"{HOST}/{API_VERSION}/{resource}",
        headers={"Authorization": f"Bearer {os.environ['INSTAGRAM_ACCESS_TOKEN']}"},
        timeout=30, allow_redirects=False, **kwargs,
    )
    return meta_response(response, action)


def object_id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,30}", value):
        raise RuntimeError("Instagram returned an invalid object ID.")
    return value


def account():
    target = object_id(os.environ.get("INSTAGRAM_ACCOUNT_ID"))
    result = api("GET", target, action="account check", params={"fields": "id,username"})
    if result.get("username", "").casefold() != TARGET_USERNAME:
        raise RuntimeError(f"Instagram credentials must belong to @{TARGET_USERNAME}.")
    return target


def verify():
    target = account()
    api("GET", f"{target}/content_publishing_limit", action="publishing access check",
        params={"fields": "quota_usage,config"})
    print(f"Verified Instagram publishing connection for @{TARGET_USERNAME}.")


def save(day, record, sha=None):
    return write_log(day, record, sha, directory=LOG_DIR)


def container_status(container):
    return api("GET", object_id(container), action="container status", params={"fields": "status_code"}).get("status_code")


def stage():
    review, publish_at, digest = approved_review()
    reel = BUILD / "reel.mp4"
    if not reel.is_file() or file_hash(reel) != review.get("reel_sha256"):
        raise RuntimeError("The Reels file does not match the approved preview.")
    target = account()
    day = review["day"]
    publish_now = publishes_now(review, publish_at)
    init_log()
    record, sha = read_log(day, directory=LOG_DIR)
    if (record and record["review_sha256"] == digest and not record.get("media_id")
            and container_status(record["container"]) in {"EXPIRED", "ERROR"}):
        record = None  # Meta drops unpublished uploads after 24 hours; approving again uploads afresh.
    if record:
        if record["review_sha256"] != digest:
            raise RuntimeError("A different Reels preview was already approved for this day.")
        if record["state"] != "upload_pending":
            print(f"Instagram review already recorded ({record['state']}).")
            if publish_now:
                follow_up(publication_day=day)
            return
    else:
        response = api("POST", f"{target}/media", action="create Reel container", json={
            "media_type": "REELS", "upload_type": "resumable",
            "caption": review["instagram_caption"], "share_to_feed": True,
        })
        record = {
            "state": "upload_pending", "review_sha256": digest,
            "container": object_id(response.get("id")), "caption": review["instagram_caption"],
            "comment": review["instagram_comment"], "title": review["titles"][0],
        }
        record["publication_run"] = os.environ["GITHUB_RUN_ID"]
        if publish_now:
            record["publish_on_approval"] = True
            record["approval_day"] = datetime.now(KST).date().isoformat()
        sha = save(day, record, sha)

    container = object_id(record["container"])
    if container_status(container) != "FINISHED":
        with reel.open("rb") as body:
            response = requests.post(
                f"{UPLOAD}/{API_VERSION}/{container}", data=body,
                headers={
                    "Authorization": f"OAuth {os.environ['INSTAGRAM_ACCESS_TOKEN']}",
                    "offset": "0", "file_size": str(reel.stat().st_size),
                    "Content-Type": "application/octet-stream",
                },
                timeout=(15, 110), allow_redirects=False,
            )
        result = meta_response(response, "video upload")
        if result.get("success") is not True:
            raise RuntimeError("Instagram did not acknowledge the video upload.")
    record["state"] = "staged"
    save(day, record, sha)
    timing = "처리 완료 후 공개" if publish_now or datetime.now(KST) >= publish_at else "19:00 이후 공개 예정"
    discord(f'인스타그램 릴스 접수 · {record["title"]} · {timing}')
    if publish_now:
        follow_up(publication_day=day)


def find_published(target, day, caption):
    result = api("GET", f"{target}/media", action="find published Reel", params={
        "fields": "id,caption,timestamp,media_product_type", "limit": 25,
    })
    matches = [
        entry["id"] for entry in result.get("data", [])
        if entry.get("caption") == caption and entry.get("media_product_type") == "REELS"
        and datetime.fromisoformat(entry["timestamp"]).astimezone(KST).date() >= date.fromisoformat(day)
    ]
    if len(matches) != 1:
        raise RuntimeError("Instagram marked the Reel published but its media ID is uncertain. Check the profile.")
    return object_id(matches[0])


def add_comment(media_id, message):
    params = {"fields": "id,text,username", "limit": 50}
    while True:
        result = api("GET", f"{media_id}/comments", action="check existing comment", params=params)
        if any(comment.get("text") == message and comment.get("username", "").casefold() == TARGET_USERNAME
               for comment in result.get("data", [])):
            return
        paging = result.get("paging", {})
        after = paging.get("cursors", {}).get("after")
        if not paging.get("next") or not after or after == params.get("after"):
            break
        params["after"] = after
    result = api("POST", f"{media_id}/comments", action="post comment", json={"message": message})
    object_id(result.get("id"))


def follow_up(*, publication_day=None):
    now, publish_at = dates()
    day = publication_day or now.date().isoformat()
    record, sha = read_log(day, directory=LOG_DIR)
    if not record or record["state"] in {"upload_pending", "commented"}:
        print("No approved Reel is waiting for publication.")
        return
    if publication_day is None and now < publish_at and record.get("publish_on_approval") is not True:
        print("The scheduled Instagram public time has not arrived.")
        return
    if publication_day is None and run_in_progress(record.get("publication_run")):
        print("The approval run is still publishing this Reel.")
        return

    target = account()
    if not record.get("media_id"):
        state = container_status(record["container"])
        for _ in range(3):
            if state != "IN_PROGRESS":
                break
            sleep(60)
            state = container_status(record["container"])
        if state == "PUBLISHED":
            media_id = find_published(target, record.get("approval_day", day), record["caption"])
        elif state == "FINISHED":
            result = api("POST", f"{target}/media_publish", action="publish approved Reel",
                         json={"creation_id": record["container"]})
            media_id = object_id(result.get("id"))
        else:
            raise RuntimeError(f"Instagram container is not ready: {state if state in {'IN_PROGRESS', 'ERROR', 'EXPIRED'} else 'unknown'}.")
        record.update(state="published", media_id=media_id)
        sha = save(day, record, sha)

    media_id = object_id(record["media_id"])
    info = api("GET", media_id, action="verify published Reel", params={
        "fields": "media_product_type,permalink",
    })
    if info.get("media_product_type") != "REELS":
        raise RuntimeError("Instagram has not confirmed this media as a Reel.")
    add_comment(media_id, record["comment"])
    record["state"] = "commented"
    save(day, record, sha)
    permalink = info.get("permalink", "")
    parsed = urlparse(permalink)
    if parsed.scheme != "https" or parsed.netloc not in {"instagram.com", "www.instagram.com"}:
        permalink = ""
    discord(f'인스타그램 릴스 공개 및 댓글 확인 · {record["title"]}' + (f"\n{permalink}" if permalink else ""))


if __name__ == "__main__":
    operations = {"stage": stage, "follow-up": follow_up, "verify": verify}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=operations)
    try:
        operations[parser.parse_args().operation]()
    except (RuntimeError, KeyError, requests.RequestException, ValueError) as error:
        message = str(error) if isinstance(error, RuntimeError) else type(error).__name__
        print(f"Instagram workflow failed: {message}", file=sys.stderr)
        sys.exit(1)
