"""Collect read-only channel metrics and deliver the morning Discord digest."""

import argparse
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import re
from urllib.parse import urlparse

import requests

from instagram import API_VERSION, HOST, meta_response, object_id
from pipeline import KST, discord, youtube

YOUTUBE_CHANNELS = (
    ("퍼즐잠깐", "puzzletime11"),
    ("과학잠깐", "sciencetime11"),
    ("쇼츠공장", "shortsfactory314"),
)
INSTAGRAM_ACCOUNTS = (
    ("퍼즐잠깐", "puzzletime11", "INSTAGRAM"),
    ("과학잠깐", "sciencetime11", "SCIENCE_INSTAGRAM"),
)
SHOW = 2
STATE = Path("build/channel-metrics/last-report.json")
MEDIA_FIELDS = "id,caption,permalink,timestamp,like_count,comments_count"


def integer(value):
    if isinstance(value, bool):
        return None
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number >= 0 else None


def clean_title(value, limit=24):
    text = " ".join(str(value or "").split())
    text = re.sub(r"[<>{}\[\]()@*_~|`\\]", "", text)
    return text[:limit] + ("…" if len(text) > limit else "")


def display_number(value):
    return f"{value:,}" if value is not None else "미제공"


def metric(value, previous=None):
    text = display_number(value)
    if value is not None and previous is not None:
        delta = value - previous
        if delta:
            text += f" ({delta:+,})"
    return text


def channel_report(service, handle):
    channels = service.channels().list(
        part="statistics,contentDetails", forHandle=handle, maxResults=1,
    ).execute(num_retries=2).get("items", [])
    if not channels:
        raise RuntimeError("공개 채널을 찾을 수 없음")
    channel = channels[0]
    counts = channel["statistics"]
    result = {
        "followers": None if counts.get("hiddenSubscriberCount") else integer(counts.get("subscriberCount")),
        "views": integer(counts.get("viewCount")),
        "posts": integer(counts.get("videoCount")),
        "items": [],
    }
    if not result["posts"]:
        return result
    playlist = channel["contentDetails"]["relatedPlaylists"]["uploads"]
    uploads = service.playlistItems().list(
        part="contentDetails", playlistId=playlist, maxResults=25,
    ).execute(num_retries=2).get("items", [])
    ids = list(dict.fromkeys(row["contentDetails"]["videoId"] for row in uploads))
    if not ids:
        return result
    response = service.videos().list(
        part="snippet,status,statistics", id=",".join(ids),
    ).execute(num_retries=2)
    items = []
    for video in response.get("items", []):
        if video["status"]["privacyStatus"] != "public":
            continue
        video_id, snippet = video["id"], video["snippet"]
        if not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
            continue
        counts = video.get("statistics", {})
        items.append({
            "id": video_id, "title": clean_title(snippet.get("title")) or "공개 동영상",
            "published": snippet.get("publishedAt", ""),
            "url": f"https://youtu.be/{video_id}", "views": integer(counts.get("viewCount")),
            "likes": integer(counts.get("likeCount")), "comments": integer(counts.get("commentCount")),
        })
    result["items"] = sorted(items, key=lambda item: item["published"], reverse=True)[:SHOW]
    return result


def instagram_get(token, resource, params):
    response = requests.get(
        f"{HOST}/{API_VERSION}/{resource}", params=params,
        headers={"Authorization": f"Bearer {token}"},
        timeout=(8, 15), allow_redirects=False,
    )
    return meta_response(response, "실적 조회")


def reel_views(token, media_id):
    try:
        result = instagram_get(token, media_id, {"fields": "total_views_count"})
        views = integer(result.get("total_views_count"))
        if views is not None:
            return views
    except (RuntimeError, requests.RequestException):
        pass
    try:
        result = instagram_get(token, f"{media_id}/insights", {"metric": "views"})
    except (RuntimeError, requests.RequestException):
        return None
    for entry in result.get("data", []):
        if entry.get("name") == "views":
            return integer(entry.get("total_value", {}).get("value")) if entry.get("total_value") else next(
                (integer(item.get("value")) for item in entry.get("values", [])), None,
            )
    return None


def instagram_report(handle, prefix):
    token = os.getenv(f"{prefix}_ACCESS_TOKEN")
    account_id = os.getenv(f"{prefix}_ACCOUNT_ID")
    if not token or not account_id:
        if prefix == "SCIENCE_INSTAGRAM":
            return discover_science_profile(handle)
        raise RuntimeError("계정 연결이 아직 설정되지 않음")
    account_id = object_id(account_id)
    info = instagram_get(token, account_id, {"fields": "id,username,followers_count,media_count"})
    if info.get("username", "").casefold() != handle.casefold():
        raise RuntimeError("연결된 계정의 사용자 이름이 다름")
    recent = instagram_get(token, f"{account_id}/media", {
        "fields": f"{MEDIA_FIELDS},media_product_type", "limit": 25,
    })
    return format_instagram(info, recent.get("data", []), token)


def discover_science_profile(handle):
    # Business Discovery exposes public metrics for professional accounts.
    token = os.getenv("INSTAGRAM_ACCESS_TOKEN")
    account_id = os.getenv("INSTAGRAM_ACCOUNT_ID")
    if not token or not account_id or not re.fullmatch(r"[A-Za-z0-9_.]{1,30}", handle):
        raise RuntimeError("과학잠깐 Instagram 전용 연결 필요")
    fields = f"business_discovery.username({handle}){{username,followers_count,media_count,media.limit(25){{{MEDIA_FIELDS}}}}}"
    try:
        result = instagram_get(token, object_id(account_id), {"fields": fields})
    except (RuntimeError, requests.RequestException):
        raise RuntimeError("과학잠깐 Instagram 전용 연결 필요") from None
    info = result.get("business_discovery") or {}
    if info.get("username", "").casefold() != handle.casefold():
        raise RuntimeError("과학잠깐 Instagram 전용 연결 필요")
    items = info.get("media", {}).get("data", [])
    return format_instagram(info, items, None)


def format_instagram(info, recent, token):
    items = []
    for entry in sorted(recent, key=lambda item: item.get("timestamp", ""), reverse=True):
        url = entry.get("permalink", "")
        parsed = urlparse(url)
        is_reel = entry.get("media_product_type") == "REELS" if token else "/reel/" in parsed.path
        if not is_reel:
            continue
        reel_id = object_id(entry["id"])
        safe_url = url if parsed.scheme == "https" and parsed.hostname in {"instagram.com", "www.instagram.com"} else ""
        items.append({
            "id": reel_id, "title": clean_title(entry.get("caption")) or "릴스",
            "published": entry.get("timestamp", ""), "url": safe_url,
            "views": reel_views(token, reel_id) if token else None, "likes": integer(entry.get("like_count")),
            "comments": integer(entry.get("comments_count")),
        })
        if len(items) == SHOW:
            break
    return {"followers": integer(info.get("followers_count")),
            "posts": integer(info.get("media_count")), "items": items}


def failure(error):
    detail = str(error)
    if detail in {"공개 채널을 찾을 수 없음", "계정 연결이 아직 설정되지 않음", "연결된 계정의 사용자 이름이 다름",
                  "과학잠깐 Instagram 전용 연결 필요"}:
        return detail
    if isinstance(error, requests.Timeout):
        return "응답 시간 초과"
    if "Meta 190" in detail:
        return "Instagram 인증 만료 또는 무효"
    status = getattr(getattr(error, "resp", None), "status", None)
    if status in {403, 429}:
        return "API 권한 또는 호출 한도 확인 필요"
    return "조회 실패 · 연결 또는 권한 확인 필요"


def collect(day):
    try:
        service = youtube()
    except Exception as error:
        print(f"YouTube credential connection failed: {type(error).__name__}")
        service = None

    entries = {}
    for name, handle in YOUTUBE_CHANNELS:
        key = "yt:" + handle
        try:
            record = channel_report(service, handle) if service else {"error": "YouTube 인증 확인 필요"}
        except Exception as error:
            record = {"error": failure(error)}
        entries[key] = {**record, "name": name, "day": day, "platform": "yt"}

    for name, handle, prefix in INSTAGRAM_ACCOUNTS:
        configured = os.getenv(f"{prefix}_USERNAME", "").strip().lstrip("@") or handle
        key = "ig:" + handle
        try:
            record = instagram_report(configured, prefix)
        except Exception as error:
            record = {"error": failure(error)}
        entries[key] = {**record, "name": name, "day": day, "platform": "ig"}
    return entries


def make_report(now, entries, previous):
    yesterday = (now.date() - timedelta(days=1)).isoformat()
    lines = [
        "**채널 실적 아침 보고**",
        f"{now:%Y-%m-%d %H:%M} KST 집계 · 괄호는 이전 정상 집계 대비",
    ]
    if not previous:
        lines.append("첫 집계 · 다음 보고부터 증감 표시")
    for key, entry in entries.items():
        old = previous.get(key, {})
        platform = "YouTube" if entry["platform"] == "yt" else "Instagram"
        lines.extend(("", f"**{platform} · {entry['name']}**"))
        if "error" in entry:
            lines.append(entry["error"])
            continue
        main = "구독자" if entry["platform"] == "yt" else "팔로워"
        summary = f"{main} {metric(entry['followers'], old.get('followers'))} · 게시 {metric(entry['posts'], old.get('posts'))}개"
        if "views" in entry:
            summary += f" · 누적 조회 {metric(entry['views'], old.get('views'))}"
        if old and old.get("day") != yesterday:
            summary += f" · 비교 {old.get('day', '')}"
        lines.append(summary)
        old_items = {item["id"]: item for item in old.get("items", [])}
        for item in entry["items"]:
            prev = old_items.get(item["id"], {})
            title = f"[{item['title']}](<{item['url']}>)" if item["url"] else item["title"]
            numbers = f"조회 {metric(item['views'], prev.get('views'))} · 좋아요 {display_number(item['likes'])} · 댓글 {display_number(item['comments'])}"
            lines.append(f"• {title} — {numbers}")
        if not entry["items"]:
            lines.append("최근 공개 영상 없음" if entry["platform"] == "yt" else "최근 릴스 없음")
    if any(row.get("platform") == "ig" and any(item["views"] is None for item in row.get("items", [])) for row in entries.values()):
        lines.extend(("", "Instagram 조회수 미제공 항목은 Meta 연결 권한 또는 집계 상태 확인 필요"))
    content = "\n".join(lines)
    if len(content) > 2000:
        # A long permalink or title should not prevent this day's report.
        content = re.sub(r"\[([^\]]+)\]\(<[^>]+>\)", r"\1", content)
    if len(content) > 2000:
        raise RuntimeError("Discord 보고서 글자 수가 2,000자를 초과했습니다.")
    return content


def verify_discord_destination():
    token, channel = os.getenv("DISCORD_BOT_TOKEN"), os.getenv("DISCORD_CHANNEL_ID", "")
    if not token or not re.fullmatch(r"[0-9]{16,22}", channel):
        raise RuntimeError("Discord 보고 채널 설정을 확인하세요.")
    try:
        result = requests.get(f"https://discord.com/api/v10/channels/{channel}",
                              headers={"Authorization": f"Bot {token}"},
                              timeout=(8, 15), allow_redirects=False)
    except requests.RequestException:
        raise RuntimeError("Discord 채널 조회에 실패했습니다.") from None
    if not result.ok:
        raise RuntimeError(f"Discord 채널 조회: HTTP {result.status_code}")
    print("Discord report destination verified: #" + clean_title(result.json().get("name")))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--send", action="store_true")
    args = parser.parse_args()
    now = datetime.now(KST)
    day = now.date().isoformat()
    state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.is_file() else {}
    if args.send and state.get("sent") == day:
        print(f"{day}: report already delivered.")
        return
    entries = collect(day)
    previous = state.get("accounts", {})
    content = make_report(now, entries, previous)
    for key, entry in entries.items():
        status = entry.get("error") or f"OK, {len(entry['items'])} recent videos"
        print(f"{key}: {status}")
    if not args.send:
        print(content)
        verify_discord_destination()
        return
    discord(content)
    updated = {**previous, **{key: value for key, value in entries.items() if "error" not in value}}
    STATE.parent.mkdir(parents=True, exist_ok=True)
    temp = STATE.with_suffix(".tmp")
    temp.write_text(json.dumps({"sent": day, "accounts": updated}, ensure_ascii=False), encoding="utf-8")
    temp.replace(STATE)
    print("Discord report delivered.")


if __name__ == "__main__":
    main()

