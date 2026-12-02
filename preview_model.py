"""Render six evenly spaced views using the Short's artwork and projection."""
import argparse
from datetime import date
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

import puzzle_episode
import render_short as rs

OUT = Path(__file__).resolve().parent / "build" / "model-preview"


def preview(model_name):
    plan = puzzle_episode.make_plan(date.today(), model_name)
    cloud = puzzle_episode.points(plan)
    background, cards = rs.graphics(plan, rs.VOICE_OFFSETS, rs.VOICE_SLOTS)
    tile_box = (0, rs.TILE_TOP, rs.WIDTH, rs.TILE_TOP + rs.TILE_HEIGHT)
    surface = background.crop(tile_box)
    sheet = Image.new("RGB", (1080, 670), "#090e17")
    labels = ImageDraw.Draw(sheet)
    label_font = rs.font(23)
    OUT.mkdir(parents=True, exist_ok=True)
    for index, degrees in enumerate(range(0, 360, 60)):
        element = ImageChops.add(surface, rs.tile(cloud, index * rs.PERIOD / 6, start_angle=0))
        frame = cards[1][2].copy()
        frame.paste(element, (0, rs.TILE_TOP))
        frame.save(OUT / f"{model_name}-{degrees}.png")

        x, y = index % 3 * 360, index // 3 * 335
        crop = element.crop((0, 24, rs.WIDTH, rs.TILE_HEIGHT))
        sheet.paste(crop.resize((360, 297), Image.Resampling.LANCZOS), (x, y))
        labels.text((x + 180, y + 300), f"{degrees}°", font=label_font, fill="white", anchor="mt")
    sheet.save(OUT / f"{model_name}-sheet.jpg", quality=95, subsampling=0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", choices=puzzle_episode.MODEL_NAMES)
    preview(parser.parse_args().model)
