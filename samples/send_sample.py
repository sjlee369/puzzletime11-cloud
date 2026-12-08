"""검토용 시안 영상(저장소 samples/ 안)을 승인 버튼 없이 디스코드로 보낸다. 업로드하지 않는다."""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from pipeline import discord  # noqa: E402

video = (ROOT / os.environ["SAMPLE_PATH"]).resolve()
if ROOT / "samples" not in video.parents or not video.is_file():
    raise SystemExit("samples/ 안의 파일만 보낼 수 있어요.")
if video.stat().st_size > 8 * 1024 * 1024:
    raise SystemExit("디스코드 8MB 제한을 넘어요.")
run = f'https://github.com/{os.environ["GITHUB_REPOSITORY"]}/actions/runs/{os.environ["GITHUB_RUN_ID"]}'
discord(os.environ["SAMPLE_MESSAGE"] + "\n검토용이라 승인 버튼이 없고 업로드되지 않아요.",
        [{"type": 2, "style": 5, "label": "원본 (GitHub)", "url": run}],
        video, notify_user=os.getenv("DISCORD_APPROVER_ID"))
