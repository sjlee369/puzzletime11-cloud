"""과학잠깐 나레이션: tts-jobs.json의 문장을 Gemini 음성 하나로 합성한다.

호출이 응답 없이 멈추는 일이 있어(12-03 s009에서 30분 정지) 호출마다 60초 제한을 두고,
6개씩 병렬로 처리하며 실패·시간 초과는 최대 4번 다시 시도한다.
"""
import base64
import json
import os
import sys
import time
import wave
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from pathlib import Path

MODEL = "gemini-3.8-flash-tts"
STYLE = ("Korean science explainer for curious kids and adults. Warm, calm, friendly, clear "
         "articulation, natural pace. Read only these words.")
CALL_LIMIT = 90  # 2026-12-06: 응답 없는 호출이 Actions 분 한도를 다 써서 줄임
TRIES = int(os.environ.get("TTS_TRIES", "2"))
WORKERS = int(os.environ.get("TTS_WORKERS", "8"))
PAUSE = float(os.environ.get("TTS_PAUSE", "0"))  # 2026-12-07: 9개 성공 뒤 전부 시간 초과(속도 제한) → 순차+간격 옵션


_CLIENT = None


def client():
    """하나를 만들어 계속 쓴다. 호출마다 새로 만들면 요청 도중 객체가 버려져 'client has been closed'가 난다."""
    global _CLIENT
    if _CLIENT is None:
        from google import genai
        _CLIENT = genai.Client(api_key=os.environ["GEMINI_API_KEY"],
                               # 숨은 SDK 재시도를 끄면 한도 초과(429)가 시간 초과로 가려지지 않고 바로 보인다
                               http_options={"api_version": "v1beta", "timeout": CALL_LIMIT * 1000,
                                             "retry_options": {"attempts": 1}})
    return _CLIENT


def call(text, voice):
    r = client().interactions.create(
        model=MODEL,
        input=[{"type": "user_input", "content": [{"type": "text", "text": text,
                "annotations": [{"type": "speech_metadata", "style": STYLE}]}]}],
        response_format={"type": "audio", "mime_type": "audio/l16", "sample_rate": 24000},
        generation_config={"speech_config": [{"voice": voice}]})
    return base64.b64decode(r.output_audio.data, validate=True)


def save(pcm, path):
    if pcm.startswith(b"RIFF"):
        path.write_bytes(pcm)
    else:
        with wave.open(str(path), "wb") as w:
            w.setparams((1, 2, 24000, 0, "NONE", "not compressed"))
            w.writeframes(pcm)
    with wave.open(str(path)) as w:
        return w.getnframes() / w.getframerate()


def synth(job, voice, out, pool):
    path = out / job["name"]
    for attempt in range(TRIES):
        future = pool.submit(call, job["text"], voice)
        try:
            seconds = save(future.result(timeout=CALL_LIMIT), path)
            if seconds < 0.3:
                raise RuntimeError("audio too short")
            print(f"{job['name']} {seconds:.2f}s", flush=True)
            time.sleep(PAUSE)
            return
        except (FutureTimeout, Exception) as error:
            print(f"::warning::{job['name']} try {attempt + 1}: {type(error).__name__} {str(error)[:300]}", flush=True)
            time.sleep(3 * (attempt + 1) + PAUSE * 3)
    raise RuntimeError(f"{job['name']} failed after {TRIES} tries")


def main():
    jobs = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    voice = sys.argv[2] if len(sys.argv) > 2 else "Lumi"
    out = Path("tts-out")
    out.mkdir(exist_ok=True)
    client()
    # 호출 스레드는 멈춰도 버릴 수 있게 넉넉한 풀, 문장 처리는 WORKERS개씩
    calls = ThreadPoolExecutor(max_workers=WORKERS * TRIES)
    with ThreadPoolExecutor(max_workers=WORKERS) as runner:
        for f in [runner.submit(synth, job, voice, out, calls) for job in jobs]:
            f.result()
    print(f"done {len(jobs)} sentences", flush=True)
    os._exit(0)  # 멈춘 호출 스레드를 기다리지 않는다


if __name__ == "__main__":
    main()
