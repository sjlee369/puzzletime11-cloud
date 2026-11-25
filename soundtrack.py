"""Dated rotation of licensed soundtrack excerpts."""

from datetime import date

TRACKS = (
    ("airport-lounge", "Airport Lounge", "USUAN1100806"),
    ("local-forecast-slower", "Local Forecast - Slower", "USUAN1300011"),
    ("george-street-shuffle", "George Street Shuffle", "USUAN1300035"),
)
LICENSE = "https://creativecommons.org/licenses/by/4.0/"


def soundtrack(day, assets):
    offset = (day - date(2026, 11, 25)).days
    slug, title, isrc = TRACKS[offset % len(TRACKS)]
    path = assets / f"{slug}.mp3"
    credit = (
        f'음악 · "{title}" — Kevin MacLeod (Incompetech)\n'
        f"https://incompetech.com/music/royalty-free/index.html?isrc={isrc}\n"
        f"CC BY 4.0 · {LICENSE}\n"
        "일부 구간을 편집해 나레이션과 믹싱했습니다."
    )
    return path, title, credit
