"""Render distinct, level-turning puzzle Shorts from dated episode plans."""
from datetime import date
from math import cos, sin, tau
from pathlib import Path
import base64
import os
import subprocess
import wave

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

MODEL = 'gemini-3.8-flash-tts'

WIDTH, HEIGHT, FPS, DURATION = 1080, 1920, 30, 20
TILE_TOP, TILE_HEIGHT = 381, 977
PERIOD = 150
OBJECTS = (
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
PALETTES = ((96, 211, 255), (196, 164, 255), (112, 246, 207), (245, 162, 226))
OFFSETS = [(a, b) for a in range(-1, 3) for b in range(-1, 3)]
OBJECT_EMOJIS = {
    "캠핑 랜턴": "🔥", "모래시계": "⏳", "찻주전자": "☕",
    "초승달 화병": "🌙", "종": "🔔", "테이블 램프": "💡",
}
YOUTUBE_COMMENT = "방향이 바뀌었나요? 바꾸시는데 성공했다면 좋아요와 댓글을 남겨주세요"
INSTAGRAM_COMMENT = YOUTUBE_COMMENT + ". 다음 착시도 보고 싶다면 팔로우해 주세요!"

def font(size, bold=True):
    linux = Path("/usr/share/fonts/truetype/nanum")
    if linux.is_dir():
        path = linux / ("NanumGothicBold.ttf" if bold else "NanumGothic.ttf")
    else:
        path = Path("C:/Windows/Fonts") / ("malgunbd.ttf" if bold else "malgun.ttf")
    return ImageFont.truetype(str(path), size)


def background():
    yy, xx = np.ogrid[:HEIGHT, :WIDTH]
    halo = np.exp(-(((xx - 506) / 470) ** 2 + ((yy - 927) / 540) ** 2))
    roll = np.exp(-(((xx - 755) / 680) ** 2 + ((yy - 660) / 660) ** 2))
    return Image.fromarray(np.stack([
        5 + 4 * halo + 2 * roll,
        12 + 15 * halo + 3 * roll,
        21 + 23 * halo + 7 * roll,
    ], axis=2).astype(np.uint8))


def episode(day):
    offset = (day - date(2026, 1, 1)).days
    name, profile, detail = OBJECTS[offset % len(OBJECTS)]
    first = (
        f"{name}, 어느 쪽으로 돌고 있나요?",
        f"지금 이 {name}, 어느 쪽으로 보이나요?",
        f"{name}의 회전 방향을 바꿔 볼까요?",
    )[offset % 3]
    title_base = f"이 {name}, 반대로 돌게 할 수 있나요?"
    title_candidates = [f"{title_base} {emoji}" for emoji in (OBJECT_EMOJIS[name], "✨", "👀")]
    return {
        "subject": name,
        "profile": profile,
        "detail": detail,
        "seed": day.toordinal(),
        "color": PALETTES[(offset // len(OBJECTS) + offset) % len(PALETTES)],
        "title": title_candidates[0],
        "title_candidates": title_candidates,
        "youtube_comment": YOUTUBE_COMMENT,
        "instagram_comment": INSTAGRAM_COMMENT,
        "description": "금빛 점이 내 앞을 지나간다고 생각했다가, 이번엔 뒤로 돈다고 상상해 보세요. "
                       "회전 방향이 달라 보였나요?\n\n#퍼즐잠깐 #착시 #회전착시 #쇼츠",
        "speech": [first, "금빛 점이 내 앞을 지난다고 생각해 보세요.",
                   "이번엔 뒤로 지난다고 상상해 보세요.", "방향이 바뀌어 보였나요?"],
    }


def synthesize(phrases, run_dir):
    from google import genai

    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"], http_options={"api_version": "v1beta"})
    voice = os.environ.get("PUZZLEJAM_VOICE", "Kore")
    paths, durations = [], []
    for index, phrase in enumerate(phrases):
        path = run_dir / f"voice-{index + 1}.wav"
        result = client.interactions.create(
            model=MODEL,
            input=[{"type": "user_input", "content": [{
                "type": "text", "text": phrase, "annotations": [{
                    "type": "speech_metadata",
                    "style": "Natural Korean puzzle host. Clear, friendly, conversational. Read only these words.",
                }],
            }]}],
            response_format={"type": "audio", "mime_type": "audio/l16", "sample_rate": 24000},
            generation_config={"speech_config": [{"voice": voice}]},
        )
        if not result.output_audio or not result.output_audio.data:
            raise RuntimeError("Gemini did not return an audio clip.")
        pcm = base64.b64decode(result.output_audio.data, validate=True)
        if len(pcm) % 2:
            raise RuntimeError("Invalid PCM length from Gemini.")
        if pcm.startswith(b"RIFF"):
            path.write_bytes(pcm)
        else:
            with wave.open(str(path), "wb") as audio:
                audio.setparams((1, 2, 24000, 0, "NONE", "not compressed"))
                audio.writeframes(pcm)
        with wave.open(str(path), "rb") as audio:
            duration = audio.getnframes() / audio.getframerate()
        if duration < .5:
            raise RuntimeError(f"Narration phrase {index + 1} is only {duration:.2f}s.")
        durations.append(duration)
        paths.append(path)
    return paths, durations


def points(plan):
    rng = np.random.default_rng(plan["seed"])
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
    xyz = np.concatenate(clouds)
    luminance = rng.uniform(.58, 1.18, (len(xyz), 1))
    radii = rng.uniform(.94, 1.57, len(xyz))
    rgb = (np.array(plan["color"]) * luminance).astype(np.float32)
    return xyz, rgb, radii


def tile(cloud, phase):
    xyz, colors, radius = cloud
    x, y, z = xyz.T
    angle = (phase % PERIOD) / PERIOD * tau + .55
    screen_x = 516 + 1.15*(x*cos(angle)+z*sin(angle))
    screen_y = 462 + y*1.15 + .37*(z*cos(angle)-x*sin(angle))
    column, row = screen_x.astype(np.int32), screen_y.astype(np.int32)
    dx, dy = screen_x-column, screen_y-row
    field = np.zeros((TILE_HEIGHT, WIDTH, 3), dtype=np.float32)
    for oy, ox in OFFSETS:
        strength = np.exp(-2.25*((dx-ox)**2+(dy-oy)**2)/radius**2)
        np.add.at(field, (row+oy, column+ox), colors*strength[:, None])
    raw = Image.fromarray(np.minimum(255, field).astype(np.uint8))
    layer = ImageChops.add(raw, raw.filter(ImageFilter.GaussianBlur(5)))
    bx, by = 516 + 264*cos(angle), 568 - 83*sin(angle)
    draw = ImageDraw.Draw(layer)
    draw.ellipse((bx-13, by-13, bx+13, by+13), fill="#FFBD59")
    draw.ellipse((bx-7, by-7, bx+7, by+7), fill="#FFF2C9")
    return layer


def graphics(plan, times, durations):
    bg = background()
    draw = ImageDraw.Draw(bg)
    draw.text((516, 190), "퍼즐잠깐", font=font(31, False), fill="#A8C7D9", anchor="mt")
    draw.text((516, 275), "회전방향을 생각만으로 바꾸기", font=font(54), fill="#F9FAFD", anchor="mt")
    for y, left, right in [(1292, 165, 869), (1306, 240, 793)]:
        draw.ellipse((left, y-52, right, y+52), outline="#1A3448", width=2)
    cards = [(0, DURATION, bg)]
    captions = [
        (start, min(15.9, start + duration + .27), phrase)
        for start, duration, phrase in zip(times, durations, plan["speech"])
    ]
    captions.append((16, 19.55, "방향이 바뀌었다면\n좋아요와 구독 부탁드려요!"))
    face = font(49)
    for start, end, phrase in captions:
        image = bg.copy()
        d = ImageDraw.Draw(image)
        if "\n" not in phrase and d.textlength(phrase, font=face) > 780:
            words = phrase.split()
            mid = min(range(1, len(words)), key=lambda x: abs(
                d.textlength(" ".join(words[:x]), font=face)
                - d.textlength(" ".join(words[x:]), font=face)))
            phrase = " ".join(words[:mid]) + "\n" + " ".join(words[mid:])
        for line_num, line in enumerate(phrase.splitlines()):
            d.text((516, 1415 + 66*line_num), line, font=face, anchor="mt",
                   fill="#F9FAFD", stroke_width=3, stroke_fill="#091321")
        cards.append((start, end, image))
    return bg, cards


def render(plan, run_dir, music=None):
    from imageio_ffmpeg import get_ffmpeg_exe

    voice_paths, durations = synthesize(plan["speech"], run_dir)
    offsets = (.28, 3.40, 7.90, 12.35)
    voice_slots = (2.85, 4.0, 4.0, 3.25)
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
    cloud = points(plan)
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
            "-c:a", "aac", "-b:a", "160k", "-t", str(DURATION), "-movflags", "+faststart",
            str(destination)]
    cache = []
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as encoder:
        with encoder.stdin:
            for i in range(FPS*DURATION):
                phase = i % PERIOD
                if i < PERIOD:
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
