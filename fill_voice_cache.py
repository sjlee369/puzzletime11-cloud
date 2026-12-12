"""Record the puzzle narration for the coming days ahead of time.

Gemini TTS free tier allows 10 requests a day (3 a minute) for the whole key, shared with the science
and Shorts Factory narration. 12-10~12-12 the previews before 17:00 KST got no answer for 120s; the
17:00 retry worked right after the daily reset at midnight Pacific. The daily preview now
reads these recorded clips and only asks Gemini for a phrase that has no clip yet.

Usage: python fill_voice_cache.py [days_ahead]   (needs GEMINI_API_KEY)
"""
from datetime import timedelta
import sys
import time

import render_short
from pipeline import dates


def phrases_for(days_ahead):
    today = dates()[1].date()
    wanted = []
    for offset in range(days_ahead + 1):
        for phrase in render_short.episode(today + timedelta(days=offset))["speech"]:
            if phrase not in wanted:
                wanted.append(phrase)
    return wanted


def main():
    days_ahead = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    missing = [p for p in phrases_for(days_ahead) if not render_short.voice_cache_path(p).exists()]
    print(f"{len(missing)} phrase(s) to record for the next {days_ahead} day(s).", flush=True)
    client = render_short.gemini_client() if missing else None
    failed = 0
    for phrase in missing:
        path = render_short.voice_cache_path(phrase)
        try:
            seconds = render_short.speak(client, phrase, path)
            print(f"recorded {path.name} ({seconds:.2f}s): {phrase}", flush=True)
        except Exception as error:
            failed += 1
            print(f"::warning::Could not record '{phrase}': {type(error).__name__}: {str(error)[:300]}", flush=True)
        time.sleep(21)  # free tier: 3 requests per minute
    if failed:
        print(f"::warning::{failed} phrase(s) still missing; the next run will try again.")


if __name__ == "__main__":
    main()
