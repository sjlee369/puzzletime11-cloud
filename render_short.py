"""Render distinct, level-turning puzzle Shorts from dated episode plans."""
from datetime import date
from math import cos, sin, tau
from pathlib import Path
import base64
import os
import re
import subprocess
import wave

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont
import dog_model
import playlist
import sdf_points

MODEL = 'gemini-3.8-flash-tts'

WIDTH, HEIGHT, FPS, DURATION = 1080, 1920, 30, 20
TILE_TOP, TILE_HEIGHT = 385, 915
CENTER_X, CENTER_Y = 520, 451
PERIOD = 150
VOICE_OFFSETS = (.24, 4.40, 8.85, 13.60)
VOICE_SLOTS = (2.85, 3.9, 3.9, 2.2)
SDF_START = date(2026, 12, 3)
SDF_ROTATION = (
    "rabbit", "whale", "turtle", "bear", "fox", "duck",
    "owl", "elephant", "giraffe", "snail", "deer", "squirrel", "frog",
    "chair", "car", "airplane",  # rocket: nearly identical from every angle, weak rotation cue
)
OBJECTS = (
    ("강아지", None, "dog"),
    ("사람", None, "human"),
    ("고양이", None, "cat"),
    ("리본 고리", None, "ribbon"),
    ("캠핑 랜턴", [(-260, 95), (-224, 202), (-176, 199), (-150, 174), (171, 199),
                 (196, 218), (264, 218), (281, 181)], "handle"),
    ("모래시계", [(-276, 218), (-252, 218), (-238, 175), (-179, 158), (-71, 92),
                 (-18, 30), (18, 30), (70, 92), (180, 158), (238, 175),
                 (252, 218), (276, 218)], "posts"),
    ("찻주전자", [(-217, 27), (-209, 48), (-191, 54), (-178, 142), (-141, 175),
                  (-88, 211), (23, 223), (131, 194), (181, 109), (190, 65)], "teapot"),
    ("초승달 화병", [(-239, 123), (-227, 125), (-151, 107), (-58, 144),
                   (47, 215), (106, 224), (196, 166), (239, 112)], "wave"),
    ("종", [(-287, 28), (-247, 32), (-213, 94), (-162, 137), (-55, 154),
            (54, 175), (122, 214), (144, 238), (166, 238), (176, 215)], "bell"),
    ("테이블 램프", [(-235, 123), (-216, 127), (-49, 207), (-25, 213), (-16, 174),
                    (-15, 28), (197, 28), (216, 106), (255, 154), (270, 158)], "wave"),
)
PALETTES = ((106, 211, 246), (179, 158, 245), (119, 224, 190), (245, 166, 211))
OFFSETS = [(a, b) for a in range(-1, 3) for b in range(-1, 3)]
OBJECT_EMOJIS = {
    "강아지": "🐶", "사람": "👋", "고양이": "🐱", "리본 고리": "✨",
    "캠핑 랜턴": "🔥", "모래시계": "⏳", "찻주전자": "☕",
    "초승달 화병": "🌙", "종": "🔔", "테이블 램프": "💡", "우산": "☂️",
}
YOUTUBE_COMMENT = "방향이 바뀌었나요? 바꾸시는데 성공했다면 좋아요와 댓글을 남겨주세요"
INSTAGRAM_COMMENT = YOUTUBE_COMMENT + ". 다음 착시도 보고 싶다면 팔로우해 주세요!"

def font(size, bold=True):
    bundled = Path(__file__).resolve().parent / "assets" / (
        "NanumGothic-Bold.ttf" if bold else "NanumGothic-Regular.ttf"
    )
    linux = Path("/usr/share/fonts/truetype/nanum")
    if bundled.is_file():
        path = bundled
    elif linux.is_dir():
        path = linux / ("NanumGothicBold.ttf" if bold else "NanumGothic.ttf")
    else:
        path = Path("C:/Windows/Fonts") / ("malgunbd.ttf" if bold else "malgun.ttf")
    return ImageFont.truetype(str(path), size)


def background(accent):
    yy, xx = np.ogrid[:HEIGHT, :WIDTH]
    halo = np.exp(-(((xx - 510) / 465) ** 2 + ((yy - 839) / 415) ** 2))
    roll = np.exp(-(((xx - 718) / 350) ** 2 + ((yy - 640) / 660) ** 2))
    floor = np.exp(-(((xx - 520) / 365) ** 2 + ((yy - 1223) / 42) ** 2))
    values = np.stack([
        base + 16 * halo + channel * .063 * roll + 9 * floor
        for base, channel in zip((7, 10, 17), accent)
    ], axis=2)
    values += np.random.default_rng(17).uniform(-1.2, 1.2, (HEIGHT, WIDTH, 1))
    return Image.fromarray(values.clip(0, 255).astype(np.uint8))


def episode(day):
    offset = (day - date(2026, 1, 1)).days
    if day >= playlist.START:
        item = playlist.entry(day)
        return rotation_plan(day, item["model"]) if "model" in item else illusion_plan(day, item)
    if day >= SDF_START:
        return rotation_plan(day, SDF_ROTATION[(day - SDF_START).days % len(SDF_ROTATION)])
    subject_index = (day - date(2026, 11, 26)).days % len(OBJECTS)
    name, profile, detail = OBJECTS[subject_index]
    if day == date(2026, 11, 28):
        name, profile, detail = "우산", None, "umbrella"
    color = PALETTES[(offset // len(OBJECTS) + offset) % len(PALETTES)]
    return rotation_text(day, name, profile, detail, color, OBJECT_EMOJIS[name])


def rotation_plan(day, model_name):
    model = sdf_points.load_model(model_name)
    return rotation_text(day, model.NAME, None, model_name, PALETTES[model.PALETTE_INDEX], model.EMOJI)


def rotation_text(day, name, profile, detail, color, subject_emoji):
    first = (
        f"{name}, 어느 쪽으로 돌고 있나요?",
        f"지금 이 {name}, 어느 쪽으로 보이나요?",
        f"{name}의 회전 방향을 바꿔 볼까요?",
    )[(day - date(2026, 1, 1)).days % 3]
    title_base = f"이 {name}, 반대로 돌게 할 수 있나요?"
    title_candidates = [f"{title_base} {emoji}" for emoji in (subject_emoji, "✨", "👀")]
    return {
        "subject": name,
        "profile": profile,
        "detail": detail,
        "seed": day.toordinal(),
        "color": color,
        "title": title_candidates[0],
        "title_candidates": title_candidates,
        "youtube_comment": YOUTUBE_COMMENT,
        "instagram_comment": INSTAGRAM_COMMENT,
        "description": "금빛 점이 내 앞을 지나간다고 생각했다가, 이번엔 뒤로 돈다고 상상해 보세요. "
                       "회전 방향이 달라 보였나요?\n\n#퍼즐잠깐 #착시 #회전착시 #쇼츠",
        "speech": [first, "금빛 점이 내 앞으로 지나간다고 생각해 봐요.",
                   "이번엔 같은 점이 뒤로 지나간다고 생각해 봐요.", "방향이 바뀌어 보였나요?"],
        "hints": (("금빛 점이 ", "앞으로", " 지나간다고 생각해 봐요"),
                  ("같은 점이 ", "뒤로", " 지나간다고 생각해 봐요")),
    }


def illusion_plan(day, item):
    """Plan for a playlist.py entry drawn by illusions.py."""
    candidates = [f'{item["title"]} {emoji}' for emoji in (item["emoji"], "✨", "👀")]
    comment = item["comment"]
    return {
        "scene": item["scene"],
        "variant": item.get("variant"),
        "odd": item.get("odd"),
        "subject": item["title"],
        "seed": playlist.START.toordinal() + playlist.EPISODES.index(item),
        "color": PALETTES[item["color"]],
        "headline": item["headline"],
        "ending": item["ending"],
        "title": candidates[0],
        "title_candidates": candidates,
        "youtube_comment": comment,
        "instagram_comment": comment + ". 다음 착시도 보고 싶다면 팔로우해 주세요!",
        "description": item["about"] + "\n\n#퍼즐잠깐 #착시 #착시현상 #쇼츠",
        "speech": [re.sub(r"[\[\]]| \|", "", line) for line in item["speech"]],
        "captions": item["speech"],
        "offsets": item.get("offsets", playlist.OFFSETS),
        "slots": item.get("slots", playlist.SLOTS),
    }


def bounded_call(function, *, attempts=2, limit=120, **kwargs):
    """Run an API call with a hard time limit so one stuck request cannot stall the daily job."""
    from threading import Thread
    from time import sleep

    for attempt in range(attempts):
        outcome = {}

        def run(box=outcome):
            try:
                box["value"] = function(**kwargs)
            except Exception as error:
                box["error"] = error

        worker = Thread(target=run, daemon=True)
        worker.start()
        worker.join(limit)
        if "value" in outcome:
            return outcome["value"]
        reason = (f'{type(outcome["error"]).__name__}: {str(outcome["error"])[:300]}' if "error" in outcome
                  else f"no reply in {limit}s")
        print(f"::warning::Narration attempt {attempt + 1} failed ({reason}).", flush=True)
        if attempt + 1 < attempts:
            sleep(min(10, limit))
    raise RuntimeError("Gemini narration is unavailable.")


VOICE_STYLE = "Natural Korean puzzle host. Clear, friendly, conversational. Read only these words."
VOICE_CACHE = Path(__file__).with_name("voice_cache")


def voice_name():
    return os.environ.get("PUZZLEJAM_VOICE") or "Kore"


def voice_cache_path(phrase, voice=None):
    """Clip recorded ahead of time by fill_voice_cache.py (model, voice, style and words all in the key)."""
    import hashlib

    key = hashlib.sha1(f"{MODEL}|{voice or voice_name()}|{VOICE_STYLE}|{phrase}".encode()).hexdigest()[:20]
    return VOICE_CACHE / f"{key}.wav"


def gemini_client():
    from google import genai

    # No silent SDK retries: a quota (429) answer should fail fast with its real message
    # instead of waiting out the whole time limit (12-10~12-12 previews before 17:00 KST).
    return genai.Client(api_key=os.environ["GEMINI_API_KEY"], http_options={
        "api_version": "v1beta", "timeout": 100_000, "retry_options": {"attempts": 1}})


def speak(client, phrase, path, voice=None, *, attempts=2, limit=120):
    result = bounded_call(
        client.interactions.create, attempts=attempts, limit=limit,
        model=MODEL,
        input=[{"type": "user_input", "content": [{
            "type": "text", "text": phrase, "annotations": [{
                "type": "speech_metadata",
                "style": VOICE_STYLE,
            }],
        }]}],
        response_format={"type": "audio", "mime_type": "audio/l16", "sample_rate": 24000},
        generation_config={"speech_config": [{"voice": voice or voice_name()}]},
    )
    if not result.output_audio or not result.output_audio.data:
        raise RuntimeError("Gemini did not return an audio clip.")
    pcm = base64.b64decode(result.output_audio.data, validate=True)
    if len(pcm) % 2:
        raise RuntimeError("Invalid PCM length from Gemini.")
    path.parent.mkdir(parents=True, exist_ok=True)
    if pcm.startswith(b"RIFF"):
        path.write_bytes(pcm)
    else:
        with wave.open(str(path), "wb") as audio:
            audio.setparams((1, 2, 24000, 0, "NONE", "not compressed"))
            audio.writeframes(pcm)
    with wave.open(str(path), "rb") as audio:
        duration = audio.getnframes() / audio.getframerate()
    if duration < .5:
        path.unlink()
        raise RuntimeError(f"Narration clip is only {duration:.2f}s: {phrase}")
    return duration


def synthesize(phrases, run_dir):
    import shutil

    client = None
    paths, durations = [], []
    for index, phrase in enumerate(phrases):
        path = run_dir / f"voice-{index + 1}.wav"
        cached = voice_cache_path(phrase)
        if cached.exists():
            shutil.copyfile(cached, path)
            with wave.open(str(path), "rb") as audio:
                duration = audio.getnframes() / audio.getframerate()
            print(f"Narration phrase {index + 1}: recorded clip {cached.name}", flush=True)
        else:
            print(f"Narration phrase {index + 1}: no recorded clip, asking Gemini", flush=True)
            client = client or gemini_client()
            duration = speak(client, phrase, path)
        durations.append(duration)
        paths.append(path)
    return paths, durations


def ellipsoid(rng, center, axes, count):
    height = rng.uniform(-1, 1, count)
    angle = rng.uniform(0, tau, count)
    horizontal = np.sqrt(1 - height**2)
    unit = np.column_stack((horizontal * np.cos(angle), height, horizontal * np.sin(angle)))
    return np.asarray(center) + unit * axes


def tube(rng, start, end, radii, count):
    start, end = np.asarray(start), np.asarray(end)
    axis = end - start
    forward = axis / np.linalg.norm(axis)
    reference = (1, 0, 0) if abs(forward[2]) > .9 else (0, 0, 1)
    side = np.cross(forward, reference)
    side /= np.linalg.norm(side)
    up = np.cross(forward, side)
    t = rng.random((count, 1))
    angle = rng.uniform(0, tau, (count, 1))
    radius = radii[0] + t * (radii[1] - radii[0])
    return start + t * axis + radius * (np.cos(angle) * side + np.sin(angle) * up)


def familiar_points(kind, rng):
    # Each body has its own silhouette and a marker fixed to the main ellipsoid.
    if kind == "cat":
        body = ((-53, 68, 0), (106, 140, 77))
        parts = [
            (*body, 4800), ((71, -113, 0), (86, 69, 66), 3200),
            ((149, -90, 0), (32, 24, 39), 1050),
            ((-103, 137, 0), (76, 70, 79), 1600),
        ]
        limbs = [
            ((44, -73, 0), (16, 33, 0), (45, 57), 1800),
            ((-142, 174, 38), (-224, 180, 67), (24, 17), 900),
            ((-224, 180, 67), (-269, 116, 63), (17, 8), 620),
        ]
        for z in (-36, 36):
            parts += [
                ((115, -126, z * 1.55), (10, 10, 9), 145),
                ((68, 205, z), (35, 18, 23), 450),
            ]
            limbs += [
                ((51, -150, z), (31, -236, z * 1.55), (34, 3), 980),
                ((42, 41, z), (52, 198, z), (23, 16), 980),
            ]
    else:
        body = ((0, -83, 0), (65, 89, 37))
        parts = [
            (*body, 3900), ((2, -237, 0), (43, 55, 41), 2200),
            ((0, 4, 0), (58, 39, 34), 1200),
            ((-48, 224, 24), (28, 17, 44), 620),
            ((49, 224, -16), (26, 17, 43), 620),
            ((-157, -196, 12), (17, 26, 14), 475),
            ((127, 40, 24), (16, 25, 15), 430),
        ]
        limbs = [
            ((0, -200, 0), (0, -156, 0), (25, 27), 620),
            ((-49, -147, 0), (-103, -105, 0), (24, 18), 780),
            ((-103, -105, 0), (-152, -180, 12), (18, 12), 760),
            ((49, -147, 0), (95, -73, 17), (24, 17), 820),
            ((95, -73, 17), (127, 25, 24), (17, 12), 800),
            ((-31, 13, 0), (-44, 113, 20), (29, 22), 1090),
            ((-44, 113, 20), (-48, 223, 24), (22, 13), 1000),
            ((31, 13, 0), (39, 112, -17), (29, 22), 1090),
            ((39, 112, -17), (49, 223, -20), (22, 13), 1000),
        ]

    clouds = [ellipsoid(rng, *part) for part in parts]
    clouds.extend(tube(rng, *limb) for limb in limbs)
    center, axes = body
    marker = np.asarray(center) + np.asarray(axes) * np.array((.36, -.27, np.sqrt(1 - .36**2 - .27**2)))
    return np.concatenate(clouds), marker


def ribbon_points(rng):
    def surface(angle, edge):
        radius = 164 + edge * np.cos(angle * 1.5)
        return np.stack((
            radius * np.cos(angle),
            -radius * np.sin(angle),
            edge * np.sin(angle * 1.5) + 31 * np.sin(2 * angle),
        ), axis=-1)

    angles = rng.uniform(0, tau, 13900)
    edges = rng.uniform(-48, 48, len(angles))
    xyz = surface(angles, edges)
    xyz += rng.uniform(-2.8, 2.8, xyz.shape)
    return xyz, surface(4.45, 37)


def umbrella_points(rng):
    def canopy(angle, t):
        segment = np.cos(8 * angle)
        radius = (235 + 6 * segment) * t
        height = -198 + (141 + 12 * segment) * t**2
        return np.stack((radius * np.cos(angle), height, radius * np.sin(angle)), axis=-1)

    angles = rng.uniform(0, tau, 10500)
    canopy_cloud = canopy(angles, np.sqrt(rng.random(len(angles))))
    rib_angles = rng.integers(0, 8, 1500) * tau / 8
    rib_cloud = canopy(rib_angles, rng.uniform(.18, 1, len(rib_angles)))
    rib_cloud += rng.uniform(-2.4, 2.4, rib_cloud.shape)
    rim_angles = rng.uniform(0, tau, 1050)
    rim_cloud = canopy(rim_angles, np.ones(len(rim_angles)))
    stem = tube(rng, (0, -218, 0), (0, 133, 0), (7, 8), 1250)
    bend = rng.uniform(0, np.pi, 1300)
    cross = rng.uniform(0, tau, len(bend))
    radius = 53 + 12 * np.cos(cross)
    grip = np.stack((53 - radius * np.cos(bend), 133 + radius * np.sin(bend), 12 * np.sin(cross)), axis=-1)
    tip = tube(rng, (106, 133, 0), (106, 109, 0), (12, 13), 210)
    return np.concatenate((canopy_cloud, rib_cloud, rim_cloud, stem, grip, tip)), canopy(.89, .95)


def profile_points(plan, rng):
    clouds = []
    profile = plan["profile"]
    for (y0, r0), (y1, r1) in zip(profile[:-1], profile[1:]):
        n = int(np.clip(np.hypot(y1-y0, r1-r0) * (r0+r1) * .053, 130, 3200))
        phase = rng.uniform(0, tau, n)
        t = rng.random(n)
        r = r0 + (r1-r0)*t
        if plan["detail"] == "wave":
            r += (9 + plan["seed"] % 11) * np.cos(3*phase)
        clouds.append(np.column_stack((r*np.cos(phase), y0 + (y1-y0)*t, r*np.sin(phase))))
    detail = plan["detail"]
    u = rng.uniform(0, tau/2, 2400)
    cross = rng.uniform(0, tau, len(u))
    if detail == "handle":
        clouds.append(np.column_stack(((137+8*np.cos(cross))*np.cos(u),
                                      -208-(125+8*np.cos(cross))*np.sin(u), 8*np.sin(cross))))
    elif detail == "teapot":
        clouds.append(np.column_stack((-162-(125+10*np.cos(cross))*np.sin(u),
                                      10+(115+10*np.cos(cross))*np.cos(u), 10*np.sin(cross))))
        t = u/(tau/2)
        f = 29-14*t
        clouds.append(np.column_stack((155+155*t, 32-156*t**1.52+f*np.sin(cross), f*np.cos(cross))))
    elif detail == "posts":
        n = len(u)
        t = rng.uniform(-241, 241, n)
        theta = rng.integers(0, 4, n) * tau/4
        clouds.append(np.column_stack((177*np.cos(theta)+7*np.cos(cross), t,
                                      177*np.sin(theta)+7*np.sin(cross))))
    elif detail == "bell":
        theta = rng.uniform(0, tau, len(u))
        clouds.append(np.column_stack((41*np.cos(u)*np.cos(theta), 164-49*np.sin(u),
                                      41*np.cos(u)*np.sin(theta))))
    heights, widths = np.array(profile).T
    mark_y = heights[0] + .70 * (heights[-1] - heights[0])
    mark_angle = .63
    mark_r = np.interp(mark_y, heights, widths)
    if detail == "wave":
        mark_r += (9 + plan["seed"] % 11) * cos(3 * mark_angle)
    marker = (mark_r * cos(mark_angle), mark_y, mark_r * sin(mark_angle))
    return np.concatenate(clouds), marker


def points(plan):
    kind = plan["detail"]
    if kind in sdf_points.MODEL_NAMES:
        return sdf_points.points(plan)
    rng = np.random.default_rng(plan["seed"])
    if plan["profile"] is not None:
        xyz, marker = profile_points(plan, rng)
    elif kind == "dog":
        xyz, marker = dog_model.surface(rng)
    elif kind == "ribbon":
        xyz, marker = ribbon_points(rng)
    elif kind == "umbrella":
        xyz, marker = umbrella_points(rng)
    else:
        xyz, marker = familiar_points(kind, rng)
    white = np.array((236, 243, 255))
    accent = np.array(plan["color"])
    tint = rng.choice((.05, .21, .69), len(xyz), p=(.62, .22, .16))[:, None]
    luminance = rng.uniform(.50, 1.0, (len(xyz), 1))
    radii = rng.uniform(.89, 1.47, len(xyz))
    spark = rng.random(len(xyz)) < .032
    radii[spark] += .8
    luminance[spark] += .25
    rgb = ((white + (accent - white) * tint) * luminance).astype(np.float32)
    if kind == "dog":
        dog_model.finish(xyz, rgb)
        xyz = xyz * dog_model.SCALE + dog_model.OFFSET
        marker = marker * dog_model.SCALE + dog_model.OFFSET
    return xyz, rgb, radii, marker, kind


def tile(cloud, phase, *, start_angle=.55):
    xyz, colors, radius, marker, kind = cloud
    angle = (phase % PERIOD) / PERIOD * tau + start_angle
    cosine, sine = cos(angle), sin(angle)
    elevation = .23 if kind in ("human", "cat") else .29

    def project(x, y, z):
        depth = z * cosine - x * sine
        return CENTER_X + 1.23 * (x * cosine + z * sine), CENTER_Y + 1.23 * y + elevation * depth, depth

    screen_x, screen_y, depth = project(*xyz.T)
    column, row = screen_x.astype(np.int32), screen_y.astype(np.int32)
    dx, dy = screen_x - column, screen_y - row
    light = .83 + .095 * np.sin(xyz[:, 1] / 135) + .075 * np.clip(depth / 230, -1, 1)
    field = np.zeros((TILE_HEIGHT, WIDTH, 3), dtype=np.float32)
    for oy, ox in OFFSETS:
        strength = np.exp(-2.25 * ((dx - ox)**2 + (dy - oy)**2) / radius**2)
        np.add.at(field, (row + oy, column + ox), colors * (strength * light)[:, None])
    raw = Image.fromarray(np.minimum(255, field).astype(np.uint8))
    layer = ImageChops.add(raw, raw.filter(ImageFilter.GaussianBlur(8)))
    if kind == "dog":
        layer = dog_model.face(layer, project, cosine)
    bx, by, depth = project(*marker)
    intensity = .74 + .26 * np.clip(.5 + depth / 410, 0, 1)
    pulse = 1 + .10 * cos(2 * angle)
    gold = Image.new("RGB", layer.size)
    gold_draw = ImageDraw.Draw(gold)
    size = 14 * pulse
    gold_draw.ellipse((bx-size, by-size, bx+size, by+size), fill=(186, 91, 24))
    layer = ImageChops.add(layer, gold.filter(ImageFilter.GaussianBlur(12)))
    draw = ImageDraw.Draw(layer)
    for size, color in ((9.5, (255, 174, 60)), (4.5, (255, 247, 209))):
        r = size * pulse
        draw.ellipse((bx-r, by-r, bx+r, by+r), fill=tuple(round(v * intensity) for v in color))
    return layer


def graphics(plan, times, durations):
    bg = background(plan["color"])
    draw = ImageDraw.Draw(bg)
    draw.ellipse((126, 161, 139, 174), fill=plan["color"])
    draw.text((154, 151), "퍼즐잠깐", font=font(31), fill="#D1DAE8", anchor="lt")
    first_line, second_line = plan.get("headline", ("생각만으로", "회전 방향을 바꿀 수 있나요?"))
    draw.text((125, 224), first_line, font=fitted(draw, first_line, 88, 830), fill="#F6F8FC", anchor="lt")
    draw.text((130, 334), second_line, font=fitted(draw, second_line, 56, 830), fill=plan["color"], anchor="lt")
    cards = [(0, DURATION, bg)]
    face = font(49)
    if "captions" in plan:
        for index, text in enumerate(plan["captions"]):
            image = bg.copy()
            draw_caption(ImageDraw.Draw(image), text, face)
            cards.append((times[index], times[index + 1] - .12 if index < 3 else 16, image))
        cards.append((16, 19.55, with_ending(bg, plan)))
        return bg, cards
    for index, (start, duration, phrase) in enumerate(zip(times, durations, plan["speech"])):
        end = min(15.9, start + duration + .27)
        image = bg.copy()
        d = ImageDraw.Draw(image)
        if index in (1, 2):
            before, focus, after = plan["hints"][index - 1]
            first_line = before + focus
            left = CENTER_X - d.textlength(first_line, font=face) / 2
            d.text((left, 1332), before, font=face, fill="#F9FAFD", anchor="lt")
            d.text((left + d.textlength(before, font=face), 1332), focus,
                   font=face, fill="#FFD484", anchor="lt")
            d.text((CENTER_X, 1397), after.strip(), font=face, fill="#F9FAFD", anchor="mt")
            cards.append((start, min(15.9, times[index + 1] - .35), image))
            continue
        if "\n" not in phrase and d.textlength(phrase, font=face) > 780:
            words = phrase.split()
            mid = min(range(1, len(words)), key=lambda x: abs(
                d.textlength(" ".join(words[:x]), font=face)
                - d.textlength(" ".join(words[x:]), font=face)))
            phrase = " ".join(words[:mid]) + "\n" + " ".join(words[mid:])
        for line_num, line in enumerate(phrase.splitlines()):
            d.text((CENTER_X, 1332 + 65 * line_num), line, font=face, anchor="mt",
                   fill="#F9FAFD", stroke_width=2, stroke_fill="#090E17")
        cards.append((start, end, image))
    cards.append((16, 19.55, with_ending(bg, plan)))
    return bg, cards


def fitted(draw, text, size, width):
    while draw.textlength(text, font=font(size)) > width:
        size -= 2
    return font(size)


def draw_caption(draw, text, face, width=800):
    """One or two centred lines; words inside [brackets] turn gold."""
    words, gold = [], False
    for word in text.split():
        pieces = []
        for piece in re.split(r"([\[\]])", word):
            if piece in "[]":
                gold = piece == "[" if piece else gold
            else:
                pieces.append((piece, gold))
        words.append(pieces)

    def measure(line):
        return draw.textlength(" ".join("".join(p for p, _ in word) for word in line), font=face)

    lines = [words]
    if [("|", False)] in words:
        cut = words.index([("|", False)])
        lines = [words[:cut], words[cut + 1:]]
    elif measure(words) > width:
        cut = min(range(1, len(words)), key=lambda i: abs(measure(words[:i]) - measure(words[i:])))
        lines = [words[:cut], words[cut:]]
    for number, line in enumerate(lines):
        x, y = CENTER_X - measure(line) / 2, 1332 + 65 * number
        for word in line:
            for piece, focus in word:
                draw.text((x, y), piece, font=face, fill="#FFD484" if focus else "#F9FAFD", anchor="la")
                x += draw.textlength(piece, font=face)
            x += draw.textlength(" ", font=face)


def with_ending(bg, plan):
    image = bg.copy()
    draw_ending(image, plan["color"], "구독", y=1312, question=plan.get("ending"))
    return image


def draw_ending(image, accent, action, y=12, question=None):
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((143, y, 897, y + 174), radius=30, fill="#111A29", outline="#2E3A4D", width=2)
    draw.text((CENTER_X, y + 27), question or "방향이 바뀌었나요?", font=font(39), fill=accent, anchor="mt")
    draw.text((CENTER_X, y + 89), f"좋아요와 {action} 부탁드려요", font=font(53),
              fill="#F9FAFD", anchor="mt")


def render(plan, run_dir, music=None):
    from imageio_ffmpeg import get_ffmpeg_exe

    voice_paths, durations = synthesize(plan["speech"], run_dir)
    offsets, voice_slots = plan.get("offsets", VOICE_OFFSETS), plan.get("slots", VOICE_SLOTS)
    filters, caption_durations = [], []
    for index, (offset, duration, slot) in enumerate(zip(offsets, durations, voice_slots)):
        speed = max(1, duration / slot)
        tempo = f"atempo={speed:.6f}," if speed > 1 else ""
        filters.append(
            f"[{index+1}:a]aresample=48000,aformat=channel_layouts=stereo,"
            f"{tempo}adelay={round(offset*1000)}:all=1[v{index}]"
        )
        caption_durations.append(min(duration, slot))
    narration = "[v0][v1][v2][v3]amix=inputs=4:normalize=0,highpass=f=70,apad"
    bg, cards = graphics(plan, offsets, caption_durations)
    surface = bg.crop((0, TILE_TOP, WIDTH, TILE_TOP+TILE_HEIGHT))
    if "scene" in plan:
        import illusions

        scene = illusions.SCENES[plan["scene"]](plan, surface)
    else:
        scene, cloud = None, points(plan)
    ffmpeg = get_ffmpeg_exe()
    destination = run_dir / "review.mp4"
    if music is None:
        filters.append(narration + ",alimiter=limit=.94[final]")
    else:
        filters += [
            narration + ",asplit=2[voice][duck]",
            f"[{len(voice_paths)+1}:a]aresample=48000,aformat=channel_layouts=stereo,volume=0.18,"
            "afade=t=in:d=0.35,afade=t=out:st=18.9:d=1.1[music]",
            "[music][duck]sidechaincompress=threshold=0.022:ratio=4:release=260[bed]",
            "[voice][bed]amix=inputs=2:duration=first:normalize=0,alimiter=limit=.94[final]",
        ]
    cmd = [ffmpeg, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{WIDTH}x{HEIGHT}", "-r", str(FPS), "-i", "-"]
    audio_inputs = voice_paths if music is None else [*voice_paths, music]
    for path in audio_inputs:
        cmd += ["-i", str(path)]
    cmd += ["-filter_complex", ";".join(filters), "-map", "0:v", "-map", "[final]",
            "-c:v", "libx264", "-crf", "17", "-preset", "veryfast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k", "-t", str(DURATION), "-movflags", "+faststart",
            str(destination)]
    cache = []
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as encoder:
        with encoder.stdin:
            for i in range(FPS*DURATION):
                phase = i % PERIOD
                if scene:
                    element = scene(i / FPS)
                elif i < PERIOD:
                    element = ImageChops.add(surface, tile(cloud, phase))
                    cache.append(element.tobytes())
                else:
                    element = Image.frombytes("RGB", surface.size, cache[phase])
                card = next(card for start, end, card in reversed(cards) if start <= i/FPS < end).copy()
                card.paste(element, (0, TILE_TOP))
                encoder.stdin.write(card.tobytes())
        if encoder.wait():
            raise RuntimeError("Could not render the daily Short.")
    subprocess.run([ffmpeg, "-v", "error", "-i", str(destination), "-f", "null", "-"], check=True)
    return destination


def render_reel(source, plan, run_dir):
    from imageio_ffmpeg import get_ffmpeg_exe

    ending = background(plan["color"]).crop((0, 1300, WIDTH, 1498))
    draw_ending(ending, plan["color"], "팔로우", question=plan.get("ending"))
    overlay = run_dir / "instagram-ending.png"
    ending.save(overlay)
    reel = run_dir / "reel.mp4"
    ffmpeg = get_ffmpeg_exe()
    subprocess.run([
        ffmpeg, "-v", "error", "-y", "-i", str(source), "-i", str(overlay),
        "-filter_complex", "[0:v][1:v]overlay=y=1300:enable='between(t,16,19.549)'[v]",
        "-map", "[v]", "-map", "0:a:0", "-c:v", "libx264", "-crf", "17",
        "-preset", "veryfast", "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart",
        str(reel),
    ], check=True)
    return reel
