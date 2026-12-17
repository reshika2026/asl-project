"""Render the visual checkpoints and comparison directly from the rig."""
import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter

from .rig import neutral
from .technical import HAND_TESTS, bent, hand_test, overlap

INK = QColor("#211a31")
MUTED = QColor("#615a6d")
PAPER = QColor("#f8f7f3")
PANEL = QColor("#eeebf1")
LINE = QColor("#ded8e7")


def trim(image, pad):
    rgba = image.convertToFormat(QImage.Format.Format_RGBA8888)
    alpha = np.frombuffer(rgba.constBits(), np.uint8).reshape(rgba.height(), rgba.width(), 4)[..., 3]
    y, x = np.nonzero(alpha > 12)
    x0, y0 = max(0, x.min()-pad), max(0, y.min()-pad)
    return image.copy(x0, y0, min(image.width(), x.max()+pad+1)-x0,
                      min(image.height(), y.max()+pad+1)-y0)


def fit(painter, bounds, art):
    scale = min(bounds.width()/art.width(), bounds.height()/art.height())
    width, height = art.width()*scale, art.height()*scale
    painter.drawImage(QRectF(bounds.center().x()-width/2, bounds.center().y()-height/2, width, height), art)


def board(title, caption, tiles, columns, *, width, height):
    rows = (len(tiles)+columns-1)//columns
    margin, gap, start = 52, 18, 162
    tile_w = (width-2*margin-gap*(columns-1))/columns
    tile_h = (height-start-margin-gap*(rows-1))/rows
    image = QImage(width, height, QImage.Format.Format_RGB32)
    image.fill(PAPER)
    painter = QPainter(image)
    try:
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        painter.setPen(INK)
        painter.setFont(QFont("Segoe UI", 34, QFont.Weight.DemiBold))
        painter.drawText(QPointF(margin, 85), title)
        painter.setPen(MUTED)
        painter.setFont(QFont("Segoe UI", 17))
        painter.drawText(QPointF(margin, 125), caption)
        for index, (name, art) in enumerate(tiles):
            x, y = margin+index % columns*(tile_w+gap), start+index//columns*(tile_h+gap)
            painter.setPen(LINE)
            painter.setBrush(PANEL)
            painter.drawRoundedRect(QRectF(x, y, tile_w, tile_h), 18, 18)
            painter.setPen(INK)
            painter.setFont(QFont("Segoe UI", 16, QFont.Weight.DemiBold))
            painter.drawText(QRectF(x+22, y+12, tile_w-44, 42), Qt.AlignmentFlag.AlignVCenter, name)
            fit(painter, QRectF(x+23, y+59, tile_w-46, tile_h-78), art)
    finally:
        painter.end()
    return image


def inspection_sheet(renderer):
    neutral_art = renderer.image(neutral(), 1536)
    bent_art = renderer.image(bent(), 1536)
    overlap_art = renderer.image(overlap(), 1536)
    tiles = [
        ("Neutral avatar", trim(neutral_art, 20)),
        ("Neutral wrists and shirt hem", neutral_art.copy(465, 1140, 610, 300)),
        ("Shoulder · Elbow · Wrist", trim(bent_art, 20)),
        ("Two-handed overlap · Review contact", trim(overlap_art, 20)),
    ]
    for key, title in HAND_TESTS.items():
        tiles.append((title, trim(renderer.hand_image(hand_test(key), 720), 26)))
    tiles.append(("Contact detail · Right middle / left index", overlap_art.copy(440, 510, 630, 300)))
    return board("Signroom  /  Hand inspection",
                 "Non-ASL technical poses  ·  Palm, dorsal and side views  ·  Detail panels use independent zoom",
                 tiles, 4, width=2360, height=1760)


def comparison(renderer, before, before_sheet=None):
    tiles = [("Before · Neutral", trim(before, 14)),
             ("After · Neutral", trim(renderer.image(neutral(), 1536), 18))]
    if before_sheet is not None:
        w, h = before_sheet.width()/2048, before_sheet.height()/2420
        old_hand = before_sheet.copy(int(902*w), int(280*h), int(280*w), int(410*h))
        tiles.extend((("Before · Open palm", old_hand),
                      ("After · Open palm", trim(renderer.hand_image(hand_test("open"), 720), 24))))
    return board("Signroom  /  Before and after",
                 "Neutral illustrations and open-hand poses from the project rig",
                 tiles, len(tiles), width=2140 if before_sheet else 1350, height=990)
