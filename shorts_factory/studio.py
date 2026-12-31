"""쇼츠공장: 오늘 날짜의 에피소드를 렌더해 디스코드로 시안을 보낸다. 규칙은 GUIDE.md."""
import argparse
import base64
import json
import os
import subprocess
import sys
import wave
from datetime import date, datetime, time, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from time import sleep

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = ROOT / "build" / "shorts-factory"
KST = timezone(timedelta(hours=9), "KST")
SEND_AT = time(16, 0)
LOG = "shorts-factory-log"
SLOTS = ("0800", "1300", "1500", "1700", "1900", "2000", "2100")  # 2026-12-10부터 17/19/20/21시 사용(그 전 편은 13/15/17/19, 0800·2100 호환)
W, H, FPS = 1080, 1920, 30
PANEL, PH, LEFT = 478, 758, 48
WHITE, YELLOW, GREY = "#FFFFFF", "#FFD046", "#ACB2AC"
TTS_MODEL = "gemini-3.8-flash-tts"


def ffmpeg():
    if os.environ.get("FFMPEG"):
        return os.environ["FFMPEG"]
    from imageio_ffmpeg import get_ffmpeg_exe
    return get_ffmpeg_exe()


def now():
    return datetime.now(KST)


def folder():
    day = date.fromisoformat(os.environ.get("EPISODE_DATE") or now().date().isoformat()).isoformat()
    slot = os.environ.get("EPISODE_SLOT")
    root = HERE / "episodes" / day
    if slot and slot not in SLOTS:
        raise RuntimeError("Unknown Shorts Factory time slot.")
    return root / slot if slot else root


@lru_cache
def font(name, size):
    return ImageFont.truetype(str(HERE / "fonts" / name), size)


def bhs(size):
    return font("BlackHanSans-Regular.ttf", size)


def small(size):
    return font("NanumGothic-Bold.ttf", size)


def fitted(draw, text, size, limit):
    while draw.textlength(text, font=bhs(size)) > limit:
        size -= 2
    return bhs(size)


# ---------- 음성 ----------
def spoken(seg):
    return " ".join(read or text for text, read, _ in seg["cues"])


VOICES = tuple(v for v in (os.environ.get("SHORTS_FACTORY_VOICE", "Brio"), "Kore") if v)


VOICE_CALL_LIMIT = int(os.environ.get("SHORTS_FACTORY_VOICE_LIMIT", "240"))


def gemini_voice(ep, path):
    """기본 Brio(AI Studio 'Quiet and intimate'), 실패하면 Brio 한 번 더, 그다음 Kore.
    호출마다 시간 제한을 둔다(12-03 21:00 편이 응답 없는 호출에 묶여 잡 시간 초과로 취소됨)."""
    from threading import Thread

    last = None
    for name in [VOICES[0], *VOICES]:
        box = {}

        def run(name=name, box=box):
            try:
                gemini_voice_once(ep, path, name)
                box["ok"] = True
            except Exception as error:
                box["error"] = error

        worker = Thread(target=run, daemon=True)
        worker.start()
        worker.join(VOICE_CALL_LIMIT)
        if box.get("ok"):
            return name
        last = box.get("error") or TimeoutError(f"no reply in {VOICE_CALL_LIMIT}s")
        print(f"::warning::Gemini voice {name} failed ({type(last).__name__}: {str(last)[:160]}).", flush=True)
    raise last


def gemini_voice_once(ep, path, voice_name):
    from google import genai
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"], http_options={"api_version": "v1beta"})
    result = client.interactions.create(
        model=TTS_MODEL,
        input=[{"type": "user_input", "content": [{
            "type": "text", "text": "\n\n".join(map(spoken, ep["segments"])),
            "annotations": [{
                "type": "speech_metadata",
                "style": "Korean YouTube Shorts narrator. Brisk, casual, clear. Short pause between paragraphs. Read only these words.",
            }],
        }]}],
        response_format={"type": "audio", "mime_type": "audio/l16", "sample_rate": 24000},
        generation_config={"speech_config": [{"voice": voice_name}]},
    )
    pcm = base64.b64decode(result.output_audio.data, validate=True)
    if pcm.startswith(b"RIFF"):
        path.write_bytes(pcm)
    else:
        with wave.open(str(path), "wb") as w:
            w.setparams((1, 2, 24000, 0, "NONE", "not compressed"))
            w.writeframes(pcm)


def read_wav(path):
    with wave.open(str(path), "rb") as w:
        rate, channels = w.getframerate(), w.getnchannels()
        if w.getsampwidth() != 2:
            raise RuntimeError("Narration must be 16-bit.")
        data = np.frombuffer(w.readframes(w.getnframes()), "<i2")
    return data.reshape(-1, channels).mean(1) / 32768, rate


def segment_bounds(audio, rate, ep):
    """한 번에 읽은 음성을 문단 사이 쉼으로 나눈다. 예상 위치 근처의 긴 무음을 순서대로 고른다."""
    hop = rate // 100
    n = len(audio) // hop
    rms = np.sqrt((audio[:n * hop].reshape(n, hop) ** 2).mean(1))
    on = np.flatnonzero(rms > max(rms.max() * .035, 1e-4))
    first, last = on[0] / 100, (on[-1] + 1) / 100
    gaps = [((a + 1) / 100, b / 100) for a, b in zip(on, on[1:]) if b - a >= 12]
    weights = [len(spoken(s).replace(" ", "")) + 2 for s in ep["segments"]]
    k, m = len(weights), len(gaps)
    expected = first + np.cumsum(weights)[:-1] / sum(weights) * (last - first)
    if m < k - 1:
        print(f"::warning::Only {m} pauses for {k} paragraphs. Captions use estimated timing.")
        cuts = [(e, e) for e in expected]
    else:
        def cost(g, e):
            return abs((g[0] + g[1]) / 2 - e) - 2.5 * (g[1] - g[0])
        big = 1e9
        table = [[big] * m for _ in range(k - 1)]
        back = [[-1] * m for _ in range(k - 1)]
        for j in range(m):
            table[0][j] = cost(gaps[j], expected[0])
        for a in range(1, k - 1):
            best, where = big, -1
            for j in range(1, m):
                if table[a - 1][j - 1] < best:
                    best, where = table[a - 1][j - 1], j - 1
                if where >= 0:
                    table[a][j], back[a][j] = best + cost(gaps[j], expected[a]), where
        j, cuts = int(np.argmin(table[-1])), []
        for a in range(k - 2, -1, -1):
            cuts.append(gaps[j])
            j = back[a][j]
        cuts.reverse()
    return [first] + [c[1] for c in cuts], [c[0] for c in cuts] + [last]


def timeline(ep, starts, ends, total):
    out = []
    for seg, a, b in zip(ep["segments"], starts, ends):
        weights = [len((read or text).replace(" ", "")) + 1 for text, read, _ in seg["cues"]]
        pos = a
        for (text, _, image), w in zip(seg["cues"], weights):
            out.append([pos, text, image])
            pos += (b - a) * w / sum(weights)
    out[0][0] = 0.0
    times = [round(q[0] * FPS) / FPS for q in out] + [total]
    return [(times[i], times[i + 1], q[1], q[2]) for i, q in enumerate(out)]


# ---------- 화면 ----------
class Screen:
    def __init__(self, ep, root):
        self.ep, self.root, self.cache = ep, root, {}
        self.base = self.make_base(ep)

    def make_base(self, ep):
        im = Image.new("RGB", (W, H), "black")
        d = ImageDraw.Draw(im)
        logo = Image.open(HERE / "profile.png").convert("RGB")
        m, s, k = int(logo.width * .11), 100, 4
        logo = logo.crop((m, m, logo.width - m, logo.height - m)).resize((s * k, s * k), Image.LANCZOS)
        mask = Image.new("L", logo.size, 0)
        ImageDraw.Draw(mask).ellipse((0, 0, s * k - 1, s * k - 1), fill=255)
        ImageDraw.Draw(logo).ellipse((0, 0, s * k - 1, s * k - 1), outline=YELLOW, width=4 * k)
        im.paste(logo.resize((s, s), Image.LANCZOS), (LEFT, 92), mask.resize((s, s), Image.LANCZOS))
        d.text((LEFT + s + 22, 142), "쇼츠공장", font=small(46), fill=WHITE, anchor="lm")
        for text, y, size, color in ((ep["title"][0], 264, 112, WHITE), (ep["title"][1], 394, 122, YELLOW)):
            d.text((540, y), text, font=fitted(d, text, size, 1000), fill=color, anchor="mm")
        return im

    def photo(self, key):
        if key not in self.cache:
            files = [self.root / "images" / f"{key}{x}" for x in (".jpg", ".png")]
            path = next((f for f in files if f.is_file()), None)
            if path:
                im = Image.open(path).convert("RGB")
            else:
                name, x, y, w = self.ep["fallback"][key]
                im = Image.open(self.root / "images" / f"{name}.jpg").convert("RGB")
                cw = min(im.width * w, im.width * (1 - x))
                ch = min(cw * PH / W, im.height * (1 - y))
                im = im.crop((int(im.width * x), int(im.height * y), int(im.width * x + cw), int(im.height * y + ch)))
            self.cache[key] = ImageOps.fit(im, (W, PH), Image.LANCZOS, centering=(.5, .35))
        return self.cache[key]

    def moving(self, key, index, p):
        z = 1.02 + .06 * p if index % 2 == 0 else 1.08 - .06 * p
        x0 = (W - W / z) * (.5 + .25 * (p - .5) * (-1) ** index)
        y0 = (PH - PH / z) * .4
        return self.photo(key).resize((W, PH), Image.BICUBIC, (x0, y0, x0 + W / z, y0 + PH / z))


def shots(cues):
    out = []
    for a, b, _, image in cues:
        if out and out[-1][2] == image:
            out[-1][1] = b
        else:
            out.append([a, b, image])
    return out


@lru_cache
def shade(height=360):
    """사진 아래쪽을 어둡게 눌러 첫 장면 문구가 읽히게 하는 그라데이션."""
    alpha = (np.linspace(0, 1, height) ** 1.6 * 215).astype(np.uint8)
    layer = Image.new("RGBA", (W, height), (0, 0, 0, 0))
    layer.putalpha(Image.fromarray(np.repeat(alpha[:, None], W, 1)))
    return layer


def hook_lines(d, text, size, limit):
    if d.textlength(text, font=bhs(size)) <= limit:
        return [text]
    words = text.split()
    best = min(range(1, len(words)), key=lambda k: abs(len(" ".join(words[:k])) - len(" ".join(words[k:]))))
    return [" ".join(words[:best]), " ".join(words[best:])]


def hook_card(im, d, text, tag):
    """첫 장면: 흰 상자 대신 사진 아래 그라데이션 위에 노란 태그 + 외곽선 큰 글씨(왼쪽 정렬)."""
    layer = shade()
    im.paste(layer, (0, PANEL + PH - layer.height), layer)
    lines = hook_lines(d, text, 84, W - 2 * LEFT)
    size = min(84, *(fitted(d, line, 84, W - 2 * LEFT).size for line in lines))
    gap = size + 14
    top = PANEL + PH - 40 - gap * len(lines)
    tag_font = small(34)
    tw = d.textlength(tag, font=tag_font)
    d.rounded_rectangle((LEFT, top - 74, LEFT + tw + 40, top - 20), 27, fill=YELLOW)
    d.text((LEFT + 20, top - 47), tag, font=tag_font, fill="black", anchor="lm")
    for k, line in enumerate(lines):
        d.text((LEFT, top + k * gap), line, font=bhs(size), fill=WHITE,
               stroke_width=7, stroke_fill="black", anchor="la")


def hook_tag(ep):
    """첫 장면 노란 태그. 2026-12-10 편부터 "커뮤니티 화제"는 쓰지 않는다(사용자 지시 2026-12-08)."""
    tag = ep.get("tag") or "오늘의 이슈"
    if "커뮤니티" in tag and ep.get("date", "") >= "2026-12-10":
        tag = "오늘의 이슈"
    return tag


class StoryScreen(Screen):
    """Portrait cover and tighter, cue-driven cuts for new stories."""

    def make_base(self, ep):
        base = Image.new("RGB", (W, H), "#111114")
        header = Image.new("RGBA", (W, 438))
        d = ImageDraw.Draw(header)
        with Image.open(HERE / "profile.png") as src:
            logo = ImageOps.fit(src.convert("RGB"), (90, 90), Image.LANCZOS, bleed=.105)
        mask = Image.new("L", logo.size)
        ImageDraw.Draw(mask).ellipse((0, 0, 89, 89), fill=255)
        header.paste(logo.resize((64, 64), Image.LANCZOS), (54, 81), mask.resize((64, 64), Image.LANCZOS))
        d.text((133, 113), "쇼츠공장", font=small(38), fill=WHITE, anchor="lm")
        tag = hook_tag(ep)
        tw = round(d.textlength(tag, font=small(31)))
        d.rounded_rectangle((305, 86, 345 + tw, 140), radius=26, fill=YELLOW)
        d.text((325, 112), tag, font=small(31), fill="#111114", anchor="lm")
        lines = ep["title"]
        for line, y, size, color in zip(lines, (230, 350), (104, 116), (WHITE, YELLOW)):
            d.text((58, y), line, font=fitted(d, line, size, 904), anchor="lm", fill=color,
                   stroke_width=3, stroke_fill="#111114")
        base.paste(header, (0, 0), header)
        self.header = header
        self.overlay = self.cover_overlay()
        return base

    def image(self, key, cover):
        cache_key = (key, cover)
        if cache_key not in self.cache:
            path = self.root / "images" / (key + ".jpg")
            if not path.is_file():
                path = path.with_suffix(".png")
            with Image.open(path) as src:
                self.cache[cache_key] = ImageOps.fit(
                    src.convert("RGB"), (W, H if cover else 1040), Image.LANCZOS,
                    centering=(.5, .38))
        return self.cache[cache_key]

    def cover_overlay(self):
        overlay = Image.new("RGBA", (W, H))
        fade = Image.new("L", (W, H))
        fade.paste(Image.fromarray(np.repeat(np.interp(np.arange(600), [0, 135, 365, 599],
                                                   [196, 176, 125, 0]).astype("uint8")[:, None], W, 1)))
        overlay.putalpha(fade)
        overlay.alpha_composite(self.header)
        return overlay

    def frame(self, cues, cuts, t):
        c = max(k for k, q in enumerate(cues) if q[0] <= t + 1e-6)
        i = max(k for k, q in enumerate(cuts) if q[0] <= t + 1e-6)
        a, b, key = cuts[i]
        cover = c == 0
        src = self.image(key, cover)
        # Reframe on a phrase boundary rather than blurring each new shot.
        p = min(1., max(0., (t - a) / max(.1, b - a)))
        closer = i > 0 and cuts[i-1][2] == key and (i < 2 or cuts[i-2][2] != key)
        z = (1.105 if closer else 1.) + (.038 if cover else .046) * (p if i % 2 == 0 else 1 - p)
        w, h = src.size
        x = (w - w / z) * (.46 if i % 2 else .54)
        y = (h - h / z) * .36
        pic = src.resize(src.size, Image.BICUBIC, (x, y, x + w / z, y + h / z))
        if cover:
            layer = self.overlay
            pic.paste(layer, (0, 0), layer)
            return pic
        im = self.base.copy()
        im.paste(pic, (0, 442))
        layer = shade(318)
        im.paste(layer, (0, 1482 - layer.height), layer)
        draw = ImageDraw.Draw(im)
        draw.rectangle((0, 436, round(W * t / cues[-1][1]), 441), fill=YELLOW)
        text = cues[c][2]
        emphasis = self.ep.get("emphasis", {}).get(text, "")
        f = fitted(draw, text, 92, 892)
        x = 512 - draw.textlength(text, font=f) / 2
        before, mark, after = text.partition(emphasis) if emphasis else (text, "", "")
        for part, color in ((before, WHITE), (mark, YELLOW), (after, WHITE)):
            if part:
                draw.text((round(x), 1400), part, font=f, fill=color, anchor="lm",
                          stroke_width=6, stroke_fill="#101013")
                x += draw.textlength(part, font=f)
        return im


def story_cuts(cues):
    cuts = []
    for n, (a, b, _, key) in enumerate(cues):
        if not cuts or key != cuts[-1][2] or n == 1 or a - cuts[-1][0] >= 2.35:
            cuts.append([a, b, key])
        else:
            cuts[-1][1] = b
    return cuts


def speech_timeline(ep, audio, rate, total):
    """Fit all caption boundaries jointly to the dry voice, before the music mix."""
    rows = [(text, read or text, key, n == 0) for seg in ep["segments"]
            for n, (text, read, key) in enumerate(seg["cues"])]
    hop = rate // 100
    samples = audio[:len(audio) // hop * hop].reshape(-1, hop)
    rms = np.sqrt(np.mean(samples ** 2, axis=1))
    level = np.percentile(rms, 92) if rms.size else 0
    if level < 1e-5:
        raise ValueError("Missing narration")
    active = rms > level * .09
    # Ignore isolated clicks, keep short consonants and close gaps inside syllables.
    active = np.convolve(active.astype(int), np.ones(5), "same") >= 2
    voiced = np.flatnonzero(active)
    if len(voiced) < len(rows) * 8:
        raise ValueError("Insufficient speech for caption alignment")
    first, last = int(voiced[0]), int(voiced[-1]) + 1
    clock = np.zeros(len(rms) + 1)
    clock[first:last] = 1
    pause = np.zeros_like(clock)
    for a, b in zip(voiced, voiced[1:]):
        gap = b - a - 1
        if gap >= 4:
            pause[b] = gap
            clock[a + 1:b] = min(1., 6 / gap)
    clock = np.r_[0., np.cumsum(clock[:-1])]
    # Allow a continuous phrase to cross a caption boundary without inserting silence.
    candidates = np.unique(np.r_[first, voiced[::3], np.flatnonzero(pause), last])
    weights = np.array([max(1, sum(c.isalnum() for c in said)) + .65
                        for _, said, _, _ in rows])
    expected = clock[last] * weights / weights.sum()
    centers = np.cumsum(expected)
    times = clock[candidates]
    min_ticks = 81
    parents = []
    prev = np.array([0])
    costs = np.array([0.])
    for i, duration in enumerate(expected):
        end = i == len(rows) - 1
        possible = np.flatnonzero(abs(times - centers[i]) < 230)
        if end:
            possible = np.array([len(candidates) - 1])
        t = candidates[possible]
        elapsed = times[possible, None] - times[prev]
        err = (elapsed - duration) / max(15., duration * .205)
        loss = costs + err ** 2
        wall = t[:, None] - candidates[prev]
        loss[(wall < min_ticks) | (elapsed < duration * .48) | (elapsed > duration * 1.85)] = np.inf
        pick = np.argmin(loss, axis=1)
        costs = loss[np.arange(len(possible)), pick]
        if not end:
            phrase = rows[i + 1][3] or rows[i][1].endswith((".", "?", "!"))
            # A long pause is stronger evidence at a sentence boundary. Use its far end.
            bonus = np.clip(pause[t] / (48 if phrase else 17), 0, 1)
            costs += ((times[possible] - centers[i]) / 108) ** 2
            costs -= (6.2 if phrase else 2.7) * bonus
            costs += np.minimum(rms[np.minimum(t, len(rms)-1)] / level, 1.) * .36
        good = np.flatnonzero(np.isfinite(costs))
        if not len(good):
            raise ValueError(f"Check narration length and caption {i + 1} before sending")
        parents.append((possible[good], pick[good]))
        prev, costs = possible[good], costs[good]
    idx, points = 0, []
    for choices, back in reversed(parents):
        points.append(int(candidates[choices[idx]]))
        idx = back[idx]
    points.reverse()
    pts = [0.] + [round(p * FPS / 100) / FPS for p in points[:-1]] + [total]
    aligned = sum(pause[p] >= 4 for p in points[:-1])
    print(f"Caption timing: {aligned}/{len(rows)-1} at speech onsets, rest estimated within phrases.")
    return [(pts[i], pts[i + 1], row[0], row[2]) for i, row in enumerate(rows)]


class StillScreen(Screen):
    """One static landscape photograph between the black title and caption bands."""

    def make_base(self, ep):
        im = super().make_base(ep)
        d = ImageDraw.Draw(im)
        tag = hook_tag(ep)
        width = round(d.textlength(tag, font=small(34)))
        d.rounded_rectangle((380, 109, 428 + width, 173), radius=32, fill=YELLOW)
        d.text((404, 141), tag, font=small(34), anchor="lm", fill="black")
        return im

    def frame(self, cues, t):
        _, _, text, key = next(row for row in reversed(cues) if row[0] <= t + 1e-6)
        im = self.base.copy()
        im.paste(self.photo(key), (0, PANEL))
        d = ImageDraw.Draw(im)
        mark = self.ep.get("emphasis", {}).get(text)
        before, accent, after = text.partition(mark) if mark else (text, "", "")
        f = fitted(d, text, 94, 888)
        x = 516 - d.textlength(text, font=f) / 2
        for part, color in ((before, WHITE), (accent, YELLOW), (after, WHITE)):
            if part:
                d.text((round(x), 1360), part, font=f, fill=color, anchor="lm")
                x += d.textlength(part, font=f)
        return im


def check_stills(root, cues):
    keys = [key for _, _, key in shots(cues)]
    if keys != [f"{i:02d}" for i in range(1, 13)]:
        raise ValueError("Expected 12 sequential photographs without repeats")
    signatures = []
    for key in keys:
        with Image.open(root / "images" / f"{key}.jpg") as image:
            if image.size != (1536, 1024):
                raise ValueError(f"Check landscape photo {key}: {image.size}")
            gray = np.asarray(image.convert("L").resize((17, 16), Image.LANCZOS))
            signature = gray[:, 1:] > gray[:, :-1]
        for prev, other in signatures:
            if np.count_nonzero(signature != other) <= 6:
                raise ValueError(f"Check duplicate photos {prev}, {key}")
        signatures.append((key, signature))


def draw(screen, cues, cuts, t):
    if isinstance(screen, StillScreen):
        return screen.frame(cues, t)
    if isinstance(screen, StoryScreen):
        return screen.frame(cues, cuts, t)
    i = max(k for k, s in enumerate(cuts) if s[0] <= t + 1e-6)
    a, b, image = cuts[i]
    pic = screen.moving(image, i, min(1, (t - a) / max(.1, b - a)))
    if i and t - a < 3.5 / FPS:  # 빠르게 밀리는 전환
        pic = pic.resize((W // 24, PH), Image.BOX).resize((W, PH), Image.BILINEAR)
    im = screen.base.copy()
    im.paste(pic, (0, PANEL))
    d = ImageDraw.Draw(im)
    c = max(k for k, q in enumerate(cues) if q[0] <= t + 1e-6)
    if c == 0:
        hook_card(im, d, screen.ep["hook"], hook_tag(screen.ep))
    else:
        d.text((540, 1352), cues[c][2], font=fitted(d, cues[c][2], 88, 980), fill=WHITE, anchor="mm")
    return im


# ---------- 명령 ----------
def prepare():
    root = folder()
    ep = json.loads((root / "episode.json").read_text(encoding="utf-8"))
    OUT.mkdir(parents=True, exist_ok=True)
    voice = OUT / "voice.wav"
    try:
        if os.environ.get("VOICE_FALLBACK") == "1":
            raise RuntimeError("Fallback requested.")
        source = "Gemini " + gemini_voice(ep, voice)
    except Exception as error:
        print(f"::warning::Gemini narration unavailable ({type(error).__name__}). Using the bundled voice.")
        voice.write_bytes((root / "voice-fallback.wav").read_bytes())
        source = "bundled"
    audio, rate = read_wav(voice)
    total = float(np.ceil((len(audio) / rate + .4) * FPS) / FPS)
    if not 25 <= total <= 75:
        raise RuntimeError(f"Narration is {total:.1f}s. Expected 25-75s.")
    if ep.get("layout") == "story-v3":
        cues = speech_timeline(ep, audio, rate, total)
        check_stills(root, cues)
        cuts = shots(cues)
        screen = StillScreen(ep, root)
    else:
        starts, ends = segment_bounds(audio, rate, ep)
        cues = timeline(ep, starts, ends, total)
        modern = ep.get("layout") == "story-v2"
        cuts = story_cuts(cues) if modern else shots(cues)
        screen = StoryScreen(ep, root) if modern else Screen(ep, root)
    for a, b, text, image in cues:
        print(f"{a:6.2f} {b - a:5.2f}s  {image}  {text}")
    video = OUT / "shorts.mp4"
    music = ROOT / "assets" / "compy-jazz.mp3"
    cmd = [ffmpeg(), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
           "-i", "-", "-i", str(voice)]
    if music.is_file():
        cmd += ["-stream_loop", "-1", "-i", str(music)]
        mix = ("[1:a]aresample=48000,highpass=f=80,apad[v];[2:a]aresample=48000,volume=0.07[b];"
               "[v][b]amix=inputs=2:duration=longest:normalize=0,")
    else:
        mix = "[1:a]aresample=48000,highpass=f=80,apad,"
    cmd += ["-filter_complex", mix + "loudnorm=I=-14:TP=-1.5:LRA=7,aresample=48000[a]", "-map", "0:v", "-map", "[a]",
            "-t", f"{total:.3f}", "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(video)]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as encoder:
        for i in range(round(total * FPS)):
            encoder.stdin.write(draw(screen, cues, cuts, i / FPS).tobytes())
        encoder.stdin.close()
        if encoder.wait():
            raise RuntimeError("Encoding failed.")
    draw(screen, cues, cuts, 0).save(OUT / "thumbnail.jpg", quality=92)
    preview = OUT / "preview.mp4"
    kbps = min(int(7.2 * 8 * 1024 / total) - 110, 1800)
    subprocess.run([ffmpeg(), "-v", "error", "-y", "-i", str(video), "-vf", "scale=720:1280", "-c:v", "libx264",
                    "-preset", "fast", "-b:v", f"{kbps}k", "-maxrate", f"{kbps}k", "-bufsize", "2400k",
                    "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", str(preview)], check=True)
    if preview.stat().st_size > 8 * 1024 * 1024:
        raise RuntimeError("Preview exceeds the Discord limit.")
    own = sum(1 for f in (root / "images").iterdir() if f.stem.isdigit())
    info = {"day": ep["date"], "voice": source, "images": own, "seconds": round(total, 1)}
    (OUT / "info.json").write_text(json.dumps(info), encoding="utf-8")
    print(info)


def window():
    """오늘 에피소드가 있고, 보낼 시간이며, 아직 보내지 않았을 때만 open=1."""
    t = now()
    manual = os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
    if any((folder() / slot).is_dir() for slot in SLOTS):
        print("::notice::Slot folders take precedence over the single episode.")
        return
    if not (folder() / "episode.json").is_file():
        print("::notice::No Shorts Factory episode for this date.")
        return
    if not manual:
        if not time(15, 50) <= t.time() < time(23, 0):
            print(f"::notice::Skipped at {t:%H:%M} KST, outside the delivery window.")
            return
        sys.path.insert(0, str(ROOT))
        from pipeline import init_log, read_log
        init_log()
        if read_log(folder().name, directory=LOG)[0]:
            print("Already delivered today.")
            return
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
        f.write("open=1\n")


def notify():
    if any((folder() / slot).is_dir() for slot in SLOTS):
        return
    sys.path.insert(0, str(ROOT))
    from pipeline import discord, init_log, read_log, write_log
    day = folder().name
    manual = os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
    if not manual:
        wait = (datetime.combine(now().date(), SEND_AT, KST) - now()).total_seconds()
        if 0 < wait < 900:
            sleep(wait)
    ep = json.loads((folder() / "episode.json").read_text(encoding="utf-8"))
    info = json.loads((OUT / "info.json").read_text(encoding="utf-8"))
    note = "" if info["images"] else "\n※ 새 이미지가 없어 기존 사진으로 만든 시안이에요."
    note += (f'\n음성: {info["voice"]}' if info["voice"].startswith("Gemini")
             else "\n※ Gemini 음성을 쓰지 못해 예비 음성을 썼어요.")
    run = f'https://github.com/{os.environ["GITHUB_REPOSITORY"]}/actions/runs/{os.environ["GITHUB_RUN_ID"]}'
    discord(f'**쇼츠공장 시안 · {" ".join(ep["title"])}**\n{now():%Y-%m-%d %H:%M} KST · {info["seconds"]}초'
            f'\n제목: {ep["caption"]}\n고정 댓글: {ep["pinned"]}\n출처: {ep["sources"]}'
            f'\n검토용이에요. 자동 업로드는 하지 않아요.{note}',
            [{"type": 2, "style": 5, "label": "원본·썸네일 (GitHub)", "url": run}],
            OUT / "preview.mp4", notify_user=os.getenv("DISCORD_APPROVER_ID"))
    if not manual:
        init_log()
        _, sha = read_log(day, directory=LOG)
        write_log(day, {"state": "delivered", "run": os.environ["GITHUB_RUN_ID"]}, sha, directory=LOG)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["window", "prepare", "notify"])
    {"window": window, "prepare": prepare, "notify": notify}[parser.parse_args().command]()
