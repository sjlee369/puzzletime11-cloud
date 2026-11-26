"""Dated rotation of CC0 soundtrack excerpts."""

from datetime import date

TRACKS = (
    ("fake-it-til-you-fake-it", "Fake It Til You Fake It"),
    ("compy-jazz", "Compy Jazz"),
    ("flutey-jazz", "Flutey Jazz"),
)


def soundtrack(day, assets):
    offset = (day - date(2026, 11, 27)).days
    slug, title = TRACKS[offset % len(TRACKS)]
    return assets / f"{slug}.mp3", title
