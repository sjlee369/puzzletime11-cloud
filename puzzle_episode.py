"""선택한 3D 모델로 오늘 편을 렌더하고 기존 승인 절차로 보낸다."""
import base64
import os
import sys
import wave
from pathlib import Path
from time import sleep

import numpy as np

from sdf_points import MODEL_NAMES, load_model, points, surface

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT), str(ROOT / "shorts_factory")]


def make_plan(day, model_name=None):
    import render_short as rs
    if model_name is None:
        model_name = os.environ.get("PUZZLE_MODEL", "dino")
    model = load_model(model_name)
    plan = rs.rotation_plan(day, model_name)
    base = f"이 {model.NAME}, 반대로 돌게 할 수 있나요?"
    plan.update(subject=model.NAME, detail=model_name, profile=None, color=rs.PALETTES[model.PALETTE_INDEX],
                title=f"{base} {model.EMOJI}",
                title_candidates=[f"{base} {e}" for e in (model.EMOJI, "✨", "👀")],
                speech=[f"{model.NAME}, 어느 쪽으로 돌고 있나요?", *plan["speech"][1:]])
    return plan


def voice(phrases, run_dir):
    """네 문장을 한 번에 읽혀 쉼에서 나눈다. 90초 제한, 세 번까지 시도."""
    import studio
    from google import genai
    ep = {"segments": [{"cues": [[p, None, "0"]]} for p in phrases]}
    whole = run_dir / "voice-all.wav"
    for attempt in range(3):
        try:
            client = genai.Client(api_key=os.environ["GEMINI_API_KEY"],
                                  http_options={"api_version": "v1beta", "timeout": 90000})
            result = client.interactions.create(
                model=studio.TTS_MODEL,
                input=[{"type": "user_input", "content": [{"type": "text", "text": "\n\n".join(phrases), "annotations": [{
                    "type": "speech_metadata",
                    "style": "Natural Korean puzzle host. Clear, friendly, conversational. Clear pause between paragraphs. Read only these words."}]}]}],
                response_format={"type": "audio", "mime_type": "audio/l16", "sample_rate": 24000},
                generation_config={"speech_config": [{"voice": "Kore"}]})
            pcm = base64.b64decode(result.output_audio.data, validate=True)
            if pcm.startswith(b"RIFF"):
                whole.write_bytes(pcm)
            else:
                with wave.open(str(whole), "wb") as w:
                    w.setparams((1, 2, 24000, 0, "NONE", "not compressed"))
                    w.writeframes(pcm)
            break
        except Exception as error:
            print(f"::warning::Narration attempt {attempt + 1} failed ({type(error).__name__}).", flush=True)
            if attempt == 2:
                raise RuntimeError("Narration is unavailable.") from None
            sleep(15)
    audio, rate = studio.read_wav(whole)
    starts, ends = studio.segment_bounds(audio, rate, ep)
    paths, durations = [], []
    for i, (a, b) in enumerate(zip(starts, ends)):
        clip = audio[int(max(0, a - .05) * rate):int((b + .08) * rate)]
        path = run_dir / f"voice-{i + 1}.wav"
        with wave.open(str(path), "wb") as w:
            w.setparams((1, 2, rate, 0, "NONE", "not compressed"))
            w.writeframes((np.clip(clip, -1, 1) * 32767).astype("<i2").tobytes())
        paths.append(path)
        durations.append(len(clip) / rate)
    print("voice", [round(x, 2) for x in durations], flush=True)
    if min(durations) < .5:
        raise RuntimeError("A narration phrase is too short.")
    return paths, durations


def main():
    import pipeline
    import render_short as rs
    from soundtrack import soundtrack
    now, publish_at = pipeline.dates()
    late = now >= publish_at
    pipeline.BUILD.mkdir(exist_ok=True)
    plan = make_plan(now.date())
    rs.points, rs.synthesize = points, voice
    music, track = soundtrack(now.date(), ROOT / "assets")
    video = rs.render(plan, pipeline.BUILD, music)
    reel = rs.render_reel(video, plan, pipeline.BUILD)
    pipeline.package_preview(plan, now, publish_at, video, reel, track, late=late)


if __name__ == "__main__":
    main()
