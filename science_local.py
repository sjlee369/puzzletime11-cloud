"""Stage private science videos from a laptop and optionally deliver a Discord draft."""

import argparse
from datetime import date
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

from daily_video import PREVIEW_LIMIT, SCIENCE_CHANNEL, VIDEO_ID, load, upload_video, video_status
from pipeline import ROOT, file_hash, github, json_bytes, youtube


def save(path, data):
    temporary = path.with_suffix(".tmp")
    temporary.write_bytes(json_bytes(data))
    temporary.replace(path)


def wait_processed(service, ids, minutes=10):
    import time

    for _ in range(minutes * 4):
        items = service.videos().list(part="processingDetails,status", id=",".join(ids)).execute()["items"]
        if all(item["status"].get("uploadStatus") == "processed" for item in items):
            return
        time.sleep(15)
    print("경고: 영상 처리가 끝나지 않은 채로 썸네일을 등록합니다.", file=sys.stderr)


def shorts_cover_ok(service, video_id, tries=1):
    """쇼츠 세로 표지가 실제로 반영됐는지(thumbnails.shortsAspectRatio) 확인한다."""
    import time

    for attempt in range(tries):
        item = service.videos().list(part="snippet", id=video_id).execute()["items"][0]
        if "shortsAspectRatio" in item["snippet"]["thumbnails"]:
            return True
        if attempt + 1 < tries:
            time.sleep(10)
    return False


def stage(folder):
    meta = load(folder / "meta.json")
    day = date.fromisoformat(meta["publish_date"]).isoformat()
    if day != meta["publish_date"] or not meta["comment"].strip().endswith("댓글 남겨 주세요"):
        raise RuntimeError("공개일과 첫 댓글 문구를 확인하세요.")
    for key in ("main_title", "shorts_title", "main_description", "shorts_description"):
        if not isinstance(meta[key], str) or not meta[key].strip():
            raise RuntimeError(f"meta.json: {key} 값을 입력하세요.")
    state_file = folder / "staged.json"
    state = load(state_file) if state_file.exists() else {"publish_date": day}
    metadata_hash = file_hash(folder / "meta.json")
    if state["publish_date"] != day or state.get("meta_sha256", metadata_hash) != metadata_hash:
        raise RuntimeError("이미 스테이징한 날짜나 메타데이터가 바뀌었습니다. 새 에피소드 폴더를 사용하세요.")
    state["meta_sha256"] = metadata_hash
    for key in ("main", "shorts"):
        digest = file_hash(folder / f"{key}.mp4")
        if state.get(f"{key}_sha256", digest) != digest:
            raise RuntimeError(f"{key}.mp4가 스테이징 이후 변경됐습니다.")
        state[f"{key}_sha256"] = digest
    channel = os.getenv("SCIENCE_CHANNEL_ID") or SCIENCE_CHANNEL
    if state.get("channel", channel) != channel:
        raise RuntimeError("이미 스테이징한 채널이 설정과 다릅니다.")
    state["channel"] = channel
    service = youtube(Path(os.environ["SCIENCE_YOUTUBE_OAUTH_FILE"]).read_text(encoding="utf-8-sig"), channel=channel)
    for role in ("main", "shorts"):
        id_key = f"{role}_id"
        if state.get(id_key):
            if not VIDEO_ID.fullmatch(state[id_key]):
                raise RuntimeError(f"staged.json: invalid {id_key}")
            continue
        if state.get("uploading") == role:
            raise RuntimeError(f"{role} 업로드 결과가 불명확합니다. Studio에서 확인한 뒤 staged.json을 정리하세요.")
        description = meta[f"{role}_description"]
        if role == "shorts":
            description += f'\n\n본편 https://youtu.be/{state["main_id"]}'
        state["uploading"] = role
        save(state_file, state)
        state[id_key] = upload_video(
            service, folder / f"{role}.mp4", meta[f"{role}_title"], description,
            meta.get("tags", []), video_status(synthetic=meta.get("containsSyntheticMedia") is True),
        )
        state.pop("uploading")
        save(state_file, state)
    # 처리 중에 넣은 썸네일은 쇼츠 세로 표지(shortsAspectRatio)로 반영되지 않는 일이 있다(2026-12-06).
    wait_processed(service, [state["main_id"], state["shorts_id"]])
    thumbnail = folder / "thumb.jpg"
    if thumbnail.is_file() and not state.get("thumbnail_set"):
        from googleapiclient.http import MediaIoBaseUpload

        try:
            with thumbnail.open("rb") as stream:
                service.thumbnails().set(
                    videoId=state["main_id"], media_body=MediaIoBaseUpload(stream, mimetype="image/jpeg"),
                ).execute()
        except Exception as error:
            print(f"경고: 본편 썸네일 등록 실패 ({type(error).__name__}).", file=sys.stderr)
        else:
            state["thumbnail_set"] = True
            save(state_file, state)
    cover = folder / "thumb_shorts.jpg"
    if cover.is_file() and not state.get("shorts_thumbnail_set"):
        from googleapiclient.http import MediaIoBaseUpload

        try:
            with cover.open("rb") as stream:
                service.thumbnails().set(
                    videoId=state["shorts_id"], media_body=MediaIoBaseUpload(stream, mimetype="image/jpeg"),
                ).execute()
        except Exception as error:
            print(f"경고: 쇼츠 표지 등록 실패 ({type(error).__name__}).", file=sys.stderr)
        else:
            state["shorts_thumbnail_set"] = True
            save(state_file, state)
    if cover.is_file() and state.get("shorts_thumbnail_set") and not shorts_cover_ok(service, state["shorts_id"]):
        from googleapiclient.http import MediaIoBaseUpload

        with cover.open("rb") as stream:
            service.thumbnails().set(
                videoId=state["shorts_id"], media_body=MediaIoBaseUpload(stream, mimetype="image/jpeg"),
            ).execute()
        if not shorts_cover_ok(service, state["shorts_id"], tries=12):
            state["shorts_thumbnail_set"] = False
            save(state_file, state)
            print("경고: 쇼츠 세로 표지가 YouTube에 반영되지 않았습니다. Studio 세부정보 → 썸네일 ⋮ → 변경으로 "
                  "thumb_shorts.jpg를 직접 올리고 저장하세요.", file=sys.stderr)
    if not thumbnail.is_file() or not cover.is_file():
        print("경고: thumb.jpg(본편 가로) 또는 thumb_shorts.jpg(쇼츠 세로) 표지가 없습니다. 둘 다 만들어 두세요.", file=sys.stderr)
    print(f'비공개 스테이징 완료 · 본편 {state["main_id"]} · 쇼츠 {state["shorts_id"]}')
    return state


def git(*args, capture=False, stdin=None):
    result = subprocess.run(["git", "-C", str(ROOT), *args], input=stdin, text=True,
                            stdout=subprocess.PIPE if capture else None, check=True)
    return result.stdout.strip() if capture else None


def remote_repository():
    remote = git("remote", "get-url", "origin", capture=True)
    match = re.fullmatch(r"(?:https://github\.com/|git@github\.com:)([\w.-]+/[\w.-]+)", remote)
    if not match:
        raise RuntimeError("origin이 GitHub 저장소를 가리켜야 합니다.")
    return match[1].removesuffix(".git")


def encode_preview(source, target):
    ffmpeg = os.getenv("FFMPEG")
    if not ffmpeg:
        from imageio_ffmpeg import get_ffmpeg_exe

        ffmpeg = get_ffmpeg_exe()
    for quality in ("24", "29", "34", "39", "44"):
        subprocess.run([
            ffmpeg, "-v", "error", "-y", "-i", str(source), "-vf",
            "scale=720:1280:force_original_aspect_ratio=decrease:force_divisible_by=2",
            "-c:v", "libx264", "-preset", "fast", "-crf", quality, "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "64k", "-movflags", "+faststart", str(target),
        ], check=True)
        if 0 < target.stat().st_size <= PREVIEW_LIMIT:
            return
    target.unlink()
    raise RuntimeError("Discord 미리보기를 8 MiB 이하로 줄일 수 없습니다.")


def deliver(folder, state):
    if git("branch", "--show-current", capture=True) != "main":
        raise RuntimeError("--push는 main을 체크아웃한 운영용 클론에서 실행하세요.")
    repository = remote_repository()
    day = state["publish_date"]
    draft = ROOT / "science-drafts" / day
    if draft == folder:
        raise RuntimeError("원본 영상 폴더를 저장소의 science-drafts 밖에 두세요.")
    draft.mkdir(parents=True, exist_ok=True)
    preview = draft / "shorts-preview.mp4"
    committed_state = draft / "staged.json"
    existing = load(committed_state) if committed_state.is_file() else None
    if existing:
        if any(existing[key] != state[key] for key in ("main_id", "shorts_id", "meta_sha256")):
            raise RuntimeError("해당 날짜에 이미 다른 과학잠깐 영상이 등록됐습니다.")
    if not existing or not preview.is_file() or file_hash(preview) != existing["preview_sha256"]:
        encode_preview(folder / "shorts.mp4", preview)
    state["preview_sha256"] = file_hash(preview)
    shutil.copyfile(folder / "meta.json", draft / "meta.json")
    covers = []
    for name in ("thumb.jpg", "thumb_shorts.jpg"):
        if (folder / name).is_file():
            shutil.copyfile(folder / name, draft / name)
            covers.append(draft / name)
    save(committed_state, state)
    paths = [str(path.relative_to(ROOT)) for path in (preview, draft / "meta.json", committed_state, *covers)]
    git("add", "-f", "--", paths[0])
    git("add", "--", *paths[1:])
    if git("diff", "--cached", "--name-only", "--", *paths, capture=True):
        git("commit", "--only", "-m", f"Stage science preview for {day}", "--", *paths)
    git("push", "origin", "main")
    credentials = dict(line.split("=", 1) for line in git(
        "credential", "fill", capture=True, stdin=f"protocol=https\nhost=github.com\npath={repository}.git\n\n",
    ).splitlines() if "=" in line)
    os.environ["GH_TOKEN"] = credentials["password"]
    os.environ["GITHUB_REPOSITORY"] = repository
    try:
        response = github("POST", "dispatches", json={"event_type": "science-preview", "client_payload": {
            "publish_date": day, "main_id": state["main_id"], "shorts_id": state["shorts_id"],
            "shorts_sha256": state["shorts_sha256"],
        }})
        if response.status_code != 204:
            raise RuntimeError(f"GitHub science-preview dispatch failed (HTTP {response.status_code}).")
    finally:
        del os.environ["GH_TOKEN"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["stage"])
    parser.add_argument("folder", type=Path)
    parser.add_argument("--push", action="store_true")
    args = parser.parse_args()
    try:
        folder = args.folder.resolve()
        if args.push and git("branch", "--show-current", capture=True) != "main":
            raise RuntimeError("--push는 main을 체크아웃한 운영용 클론에서 실행하세요.")
        state = stage(folder)
        if args.push:
            deliver(folder, state)
    except Exception as error:
        print(str(error) if isinstance(error, RuntimeError) else type(error).__name__, file=sys.stderr)
        sys.exit(1)
