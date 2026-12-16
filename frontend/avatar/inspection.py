"""Render the inspection sheet directly from the authoring rig."""
from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QColor, QFont, QImage, QPainter

from .rig import neutral
from .technical import bent, hand_test, overlap


def inspection_sheet(renderer):
    size = (2048, 2420)
    image = QImage(*size, QImage.Format.Format_RGB32)
    image.fill(QColor("#f8f7f3"))
    painter = QPainter(image)
    try:
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        painter.setPen(QColor("#211a31"))
        painter.setFont(QFont("Segoe UI", 38, QFont.Weight.DemiBold))
        painter.drawText(QPointF(64, 100), "Signroom   /   Avatar articulation")
        painter.setFont(QFont("Segoe UI", 20))
        painter.setPen(QColor("#615a6d"))
        painter.drawText(QPointF(66, 153), "Technical inspection · Non-ASL poses · Same rig in every view")
        bent_image = renderer.image(bent(), 768)
        overlap_image = renderer.image(overlap(), 768)
        tiles = [
            ("Neutral avatar", renderer.image(neutral(), 720)),
            ("Open palm", renderer.hand_image(hand_test("open"))),
            ("Back of hand", renderer.hand_image(hand_test("back"))),
            ("Side view", renderer.hand_image(hand_test("side"))),
            ("Closed fist", renderer.hand_image(hand_test("fist"))),
            ("Index extension", renderer.hand_image(hand_test("extension"))),
            ("Thumb opposition", renderer.hand_image(hand_test("opposition"))),
            ("Crossed fingers", renderer.hand_image(hand_test("cross"))),
            ("Bent elbow · Wrist rotation", bent_image),
            ("Two-handed overlap", overlap_image),
            ("Rotated wrist · Detail", bent_image.copy(104, 104, 285, 285)),
            ("Two-handed overlap · Detail", overlap_image.copy(245, 211, 280, 280)),
        ]
        for index, (title, art) in enumerate(tiles):
            col, row = index % 3, index // 3
            x, y = 64 + col * 646, 196 + row * 550
            width, height = 628, 528
            painter.setPen(QColor("#ded8e7"))
            painter.setBrush(QColor("#efedf2"))
            painter.drawRoundedRect(QRectF(x, y, width, height), 20, 20)
            painter.setPen(QColor("#211a31"))
            painter.setFont(QFont("Segoe UI", 19, QFont.Weight.DemiBold))
            painter.drawText(QPointF(x + 26, y + 47), title)
            side = 451 if index in (0, 8, 9) else 465
            painter.drawImage(QRectF(x + (width-side)/2, y + 60, side, side), art)
    finally:
        painter.end()
    return image
