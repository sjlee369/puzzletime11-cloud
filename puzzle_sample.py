"""퍼즐잠깐 시안 전용: 매끈하게 이어진 표면의 코끼리를 렌더해 승인 버튼 없이 디스코드로 보낸다."""
import argparse
import json
import os
import subprocess
import sys
import wave
from datetime import datetime
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
OUT = ROOT / "build" / "puzzle-sample"
COLOR = (106, 211, 246)


def capsule(p, a, b, ra, rb):
    a, b = np.array(a, float), np.array(b, float)
    d = b - a
    t = np.clip(((p - a) @ d) / (d @ d), 0, 1)
    return np.linalg.norm(p - a - t[:, None] * d, axis=1) - (ra + (rb - ra) * t)


def ellipsoid(p, c, r, tilt=0.0):
    q = p - np.array(c, float)
    if tilt:
        ca, sa = np.cos(tilt), np.sin(tilt)
        q = np.stack([q[:, 0] * ca - q[:, 2] * sa, q[:, 1], q[:, 0] * sa + q[:, 2] * ca], 1)
    r = np.array(r, float)
    k0 = np.linalg.norm(q / r, axis=1)
    k1 = np.linalg.norm(q / r**2, axis=1)
    return k0 * (k0 - 1) / np.maximum(k1, 1e-6)


def rounded_box(p, center, half_size, radius):
    q = np.abs(p - center) - (np.asarray(half_size) - radius)
    return np.linalg.norm(q.clip(min=0), axis=1) + np.minimum(q.max(axis=1), 0) - radius


def smooth(a, b, k):
    h = np.clip(.5 + .5 * (b - a) / k, 0, 1)
    return b + (a - b) * h - k * h * (1 - h)


def elephant(p):
    """x 앞, y 아래, z 옆. 값이 0인 곳이 표면."""
    d = ellipsoid(p, (-45, -5, 0), (148, 112, 104))
    d = smooth(d, ellipsoid(p, (-95, 5, 0), (95, 112, 104)), 40)
    for x, z in ((45, 58), (45, -58), (-125, 58), (-125, -58)):
        d = smooth(d, capsule(p, (x, 70, z), (x + 4, 205, z), 44, 39), 30)
        d = smooth(d, ellipsoid(p, (x + 8, 217, z), (46, 22, 44)), 14)
    d = smooth(d, ellipsoid(p, (115, -95, 0), (92, 98, 84)), 42)
    d = smooth(d, ellipsoid(p, (100, -160, 0), (58, 40, 52)), 34)
    trunk = [(175, -62, 0), (214, -5, 0), (228, 62, 0), (226, 125, 0), (238, 172, 0), (268, 190, 0), (288, 172, 0)]
    radius = [52, 43, 35, 29, 25, 22, 20]
    for a, b, ra, rb in zip(trunk, trunk[1:], radius, radius[1:]):
        d = smooth(d, capsule(p, a, b, ra, rb), 20)
    for s in (1, -1):
        d = smooth(d, ellipsoid(p, (62, -82, s * 104), (80, 98, 16), tilt=s * .55), 20)
        d = smooth(d, capsule(p, (176, -20, s * 40), (236, 34, s * 50), 13, 4), 8)
    d = smooth(d, capsule(p, (-184, -40, 0), (-226, 58, 0), 11, 8), 14)
    return smooth(d, ellipsoid(p, (-230, 76, 0), (15, 26, 15)), 10)


def surface(rng, count=30000):
    """표면 주변에서 뽑아 기울기 방향으로 표면에 붙인 뒤, 고르게 남긴다."""
    parts, total = [], 0
    while total < count:
        p = np.stack([rng.uniform(-260, 325, 400000), rng.uniform(-235, 250, 400000), rng.uniform(-225, 225, 400000)], 1)
        p = p[np.abs(elephant(p)) < 5]
        for _ in range(4):
            e = 1.0
            g = np.stack([(elephant(p + np.eye(3)[i] * e) - elephant(p - np.eye(3)[i] * e)) / (2 * e) for i in range(3)], 1)
            n2 = np.maximum((g * g).sum(1), .05)
            p = p - (elephant(p) / n2)[:, None] * g
        p = p[np.abs(elephant(p)) < .6]
        parts.append(p)
        total += len(p) * 0.55
    xyz = np.concatenate(parts)
    xyz = xyz[rng.permutation(len(xyz))]
    # 작은 칸마다 개수를 제한해 뭉침을 줄인다.
    cell = np.floor(xyz / 4.4).astype(np.int64)
    _, keep = np.unique(cell[:, 0] * 10**8 + cell[:, 1] * 10**4 + cell[:, 2], return_index=True)
    return xyz[np.sort(keep)][:count]


def points(plan):
    rng = np.random.default_rng(plan["seed"])
    xyz = surface(rng)
    white, accent = np.array((236, 243, 255)), np.array(plan["color"])
    tint = rng.choice((.05, .21, .69), len(xyz), p=(.62, .22, .16))[:, None]
    lum = rng.uniform(.50, 1.0, (len(xyz), 1))
    radii = rng.uniform(.89, 1.40, len(xyz))
    spark = rng.random(len(xyz)) < .03
    radii[spark] += .8
    lum[spark] += .25
    rgb = ((white + (accent - white) * tint) * lum).astype(np.float32)
    # 금빛 점은 코 중간 표면에 붙인다.
    target = np.array((255., 55., 0.))
    marker = xyz[np.argmin(((xyz - target) ** 2).sum(1))].copy()
    center = np.array((32., 0., 0.))
    scale = 1.02
    return (xyz - center) * scale, rgb, radii, tuple((marker - center) * scale), "elephant"


def make_plan():
    import render_short as rs
    from datetime import date
    base = rs.episode(date(2026, 11, 30))
    name = "코끼리"
    title = f"이 {name}, 반대로 돌게 할 수 있나요? 🐘"
    base.update(subject=name, detail="elephant", profile=None, seed=20261130, color=COLOR,
                title=title, title_candidates=[title],
                speech=[f"{name}, 어느 쪽으로 돌고 있나요?", *base["speech"][1:]])
    return base


def one_call_voice(phrases, run_dir):
    """네 문장을 한 번에 읽히고 쉼에서 나눈다. 실패하면 무음."""
    sys.path.insert(0, str(ROOT / "shorts_factory"))
    import studio
    ep = {"segments": [{"cues": [[p, None, "0"]]} for p in phrases]}
    whole = run_dir / "voice-all.wav"
    paths, durations = [], []
    try:
        studio.gemini_voice(ep, whole)
        audio, rate = studio.read_wav(whole)
        starts, ends = studio.segment_bounds(audio, rate, ep)
        clips = [audio[int(max(0, a - .05) * rate):int((b + .08) * rate)] for a, b in zip(starts, ends)]
        source = "Gemini"
    except Exception as error:
        print(f"::warning::Narration unavailable ({type(error).__name__}).")
        rate, clips, source = 24000, [np.zeros(24000 * 2) for _ in phrases], "none"
    for i, clip in enumerate(clips):
        path = run_dir / f"voice-{i + 1}.wav"
        with wave.open(str(path), "wb") as w:
            w.setparams((1, 2, rate, 0, "NONE", "not compressed"))
            w.writeframes((np.clip(clip, -1, 1) * 32767).astype("<i2").tobytes())
        paths.append(path)
        durations.append(len(clip) / rate)
    print(source, [round(x, 2) for x in durations])
    (run_dir / "voice.json").write_text(json.dumps(source), encoding="utf-8")
    return paths, durations


def prepare():
    import render_short as rs
    OUT.mkdir(parents=True, exist_ok=True)
    rs.points = points
    rs.synthesize = one_call_voice
    video = rs.render(make_plan(), OUT, ROOT / "assets" / "flutey-jazz.mp3")
    from imageio_ffmpeg import get_ffmpeg_exe
    subprocess.run([get_ffmpeg_exe(), "-v", "error", "-y", "-i", str(video), "-vf", "scale=720:1280", "-c:v", "libx264",
                    "-preset", "fast", "-crf", "21", "-maxrate", "2400k", "-bufsize", "4800k", "-c:a", "aac", "-b:a", "96k",
                    "-movflags", "+faststart", str(OUT / "preview.mp4")], check=True)
    if (OUT / "preview.mp4").stat().st_size > 8 * 1024 * 1024:
        raise RuntimeError("Preview exceeds the Discord limit.")


def notify():
    from pipeline import KST, discord
    plan = make_plan()
    voice = json.loads((OUT / "voice.json").read_text(encoding="utf-8"))
    run = f'https://github.com/{os.environ["GITHUB_REPOSITORY"]}/actions/runs/{os.environ["GITHUB_RUN_ID"]}'
    note = "" if voice == "Gemini" else "\n※ 음성을 만들지 못해 나레이션이 없어요."
    discord(f'**퍼즐잠깐 품질 시안 · {plan["subject"]}**\n{datetime.now(KST):%Y-%m-%d %H:%M} KST'
            f'\n제목(안): {plan["title"]}\n검토용이라 승인 버튼이 없고 업로드되지 않아요.{note}',
            [{"type": 2, "style": 5, "label": "원본 (GitHub)", "url": run}],
            OUT / "preview.mp4", notify_user=os.getenv("DISCORD_APPROVER_ID"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["prepare", "notify"])
    {"prepare": prepare, "notify": notify}[parser.parse_args().command]()
