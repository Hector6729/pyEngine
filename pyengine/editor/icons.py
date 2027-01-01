"""Small class icons for the Explorer and Toolbox, drawn in code."""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap,
                           QPolygonF)

_cache = {}
INK = QColor(96, 100, 112)


def _icon(pixmap, chosen=None):
    icon = QIcon(pixmap)
    icon.addPixmap(chosen or pixmap, QIcon.Selected)  # keep its colours in a selected row
    return icon


def icon_for(node_or_class):
    kind = node_or_class if isinstance(node_or_class, type) else type(node_or_class)
    name = kind.__name__
    if name == "Script" and getattr(node_or_class, "language", "python") == "c":
        name = "CScript"
    if name not in _cache:
        pixmap = QPixmap(32, 32)
        pixmap.setDevicePixelRatio(2)  # sharp on Retina screens
        pixmap.fill(Qt.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(INK, 1.2))
        _DRAW.get(name, _letter("?", "#999999"))(painter)
        painter.end()
        _cache[name] = _icon(pixmap)
    return _cache[name]


def _text(painter, text, rect, color=INK, size=8):
    font = QFont()
    font.setPixelSize(size)
    font.setBold(True)
    painter.setFont(font)
    painter.setPen(QColor(color))
    painter.drawText(rect, Qt.AlignCenter, text)


def _points(*pairs):
    return QPolygonF([QPointF(x, y) for x, y in pairs])


def _paper(letter, color):
    def draw(p):
        p.setBrush(QColor("white"))
        p.drawPolygon(_points((3, 1), (10, 1), (13, 4), (13, 15), (3, 15)))
        p.drawPolyline(_points((10, 1), (10, 4), (13, 4)))
        _text(p, letter, QRectF(3, 4, 10, 11), color, 9)
    return draw


def _letter(letter, color):
    def draw(p):
        p.setBrush(QColor(color))
        p.drawRoundedRect(QRectF(1.5, 1.5, 13, 13), 3, 3)
        _text(p, letter, QRectF(1.5, 1.5, 13, 13), "white", 9)
    return draw


def _folder(p):
    p.setBrush(QColor("#e8b64c"))
    p.drawPolygon(_points((1, 3), (6, 3), (8, 5), (15, 5), (15, 14), (1, 14)))


def _cube(p):
    for color, shape in (("#8fc3f0", ((8, 1), (14, 4), (8, 7), (2, 4))),
                         ("#4f93d0", ((2, 4), (8, 7), (8, 15), (2, 12))),
                         ("#2f6ea8", ((8, 7), (14, 4), (14, 12), (8, 15)))):
        p.setBrush(QColor(color))
        p.drawPolygon(_points(*shape))


def _picture(p):
    p.setBrush(QColor("#bfe3ff"))
    p.drawRect(QRectF(2, 2, 12, 12))
    p.setBrush(QColor("#5aa05a"))
    p.drawPolygon(_points((2, 14), (7, 7), (10, 11), (12, 9), (14, 14)))


def _camera(p):
    p.setBrush(QColor("#9aa0ac"))
    p.drawRect(QRectF(1.5, 4, 9, 8))
    p.drawPolygon(_points((10.5, 8), (15, 4), (15, 12)))


def _bulb(p):
    p.setBrush(QColor("#ffd84d"))
    p.drawEllipse(QRectF(3.5, 1, 9, 9))
    p.setBrush(QColor("#9aa0ac"))
    p.drawRect(QRectF(6, 10, 4, 5))


def _window(p):
    p.setBrush(QColor("white"))
    p.drawRect(QRectF(1.5, 2.5, 13, 11))
    p.fillRect(QRectF(2, 3, 12, 3), QColor("#4f93d0"))


def _frame(p):
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(INK, 1.2, Qt.DashLine))
    p.drawRect(QRectF(2, 2, 12, 12))


def _button(p):
    p.setBrush(QColor("#d8dce4"))
    p.drawRoundedRect(QRectF(1, 4, 14, 8), 3, 3)
    p.drawLine(QPointF(5, 8), QPointF(11, 8))


def _textbox(p):
    p.setBrush(QColor("white"))
    p.drawRect(QRectF(1, 4, 14, 8))
    p.drawLine(QPointF(4, 6), QPointF(4, 10))


def _grid(p):
    p.setBrush(QColor("white"))
    p.drawRect(QRectF(1.5, 2, 13, 12))
    for y in (6, 10):
        p.drawLine(QPointF(1.5, y), QPointF(14.5, y))
    for x in (6, 10):
        p.drawLine(QPointF(x, 2), QPointF(x, 14))


def _layout(p):
    p.setBrush(QColor("#c9a7eb"))
    for y in (2, 6.5, 11):
        p.drawRect(QRectF(2, y, 12, 3))


def _globe(p):
    p.setBrush(QColor("#7ec8a0"))
    p.drawEllipse(QRectF(1.5, 1.5, 13, 13))
    p.drawEllipse(QRectF(5, 1.5, 6, 13))
    p.drawLine(QPointF(1.5, 8), QPointF(14.5, 8))


def _sun(p):
    p.setBrush(QColor("#ffc533"))
    p.drawEllipse(QRectF(5, 5, 6, 6))
    for a, b in (((8, 1), (8, 3)), ((8, 13), (8, 15)), ((1, 8), (3, 8)), ((13, 8), (15, 8)),
                 ((3, 3), (4.5, 4.5)), ((13, 13), (11.5, 11.5)), ((3, 13), (4.5, 11.5)),
                 ((13, 3), (11.5, 4.5))):
        p.drawLine(QPointF(*a), QPointF(*b))


def _speaker(p):
    p.setBrush(QColor("#6fc3b8"))
    p.drawPolygon(_points((1, 6), (4, 6), (8, 2), (8, 14), (4, 10), (1, 10)))
    p.setBrush(Qt.NoBrush)
    p.drawArc(QRectF(6, 4, 7, 8), -70 * 16, 140 * 16)


def _mesh(p):
    p.setBrush(QColor("#f0a36b"))
    p.drawPolygon(_points((8, 1), (15, 14), (1, 14)))
    p.drawPolyline(_points((8, 1), (8, 10), (15, 14)))
    p.drawLine(QPointF(8, 10), QPointF(1, 14))


def _person(p):
    p.setBrush(QColor("#eebe96"))
    p.drawRect(QRectF(5.5, 1, 5, 4.5))
    for x in (2, 11.5):
        p.drawRect(QRectF(x, 6, 2.5, 5))
    p.setBrush(QColor("#4084d6"))
    p.drawRect(QRectF(4.5, 6, 7, 5))
    p.setBrush(QColor("#56648c"))
    p.drawRect(QRectF(4.5, 11, 3.2, 4.2))
    p.drawRect(QRectF(8.3, 11, 3.2, 4.2))


def _waves(p):
    p.setBrush(QColor("#2882aa"))
    p.drawRoundedRect(QRectF(1.5, 1.5, 13, 13), 3, 3)
    p.setPen(QPen(QColor("#cdeefa"), 1.4))
    p.setBrush(Qt.NoBrush)
    for y in (5.5, 9, 12.5):
        p.drawPolyline(_points((3.5, y), (5.75, y - 1.5), (8, y), (10.25, y - 1.5), (12.5, y)))


def _tiles(p):
    for x, y, color in ((1.5, 1.5, "#5aa05a"), (8.5, 1.5, "#d8dce4"), (1.5, 8.5, "#d8dce4"),
                        (8.5, 8.5, "#5aa05a")):
        p.setBrush(QColor(color))
        p.drawRect(QRectF(x, y, 6, 6))


_DRAW = {
    "Sound": _speaker, "MeshPart": _mesh, "Character": _person, "Water": _waves, "TileMap": _tiles,
    "TileType": _letter("T", "#5aa05a"),
    "Script": _paper("S", "#2f6ea8"), "ModuleScript": _paper("M", "#8a4fbf"),
    "CScript": _paper("C", "#b5523b"),
    "Folder": _folder, "Part": _cube, "Sprite": _picture, "Camera2D": _camera,
    "Camera3D": _camera, "StaticCamera": _camera, "PointLight": _bulb, "Window": _window, "Frame": _frame,
    "Label": _letter("A", "#6b7280"), "Button": _button, "TextBox": _textbox,
    "DataGrid": _grid, "Layout": _layout,
    "Workspace": _globe, "Lighting": _sun, "Gui": _window, "Scripts": _paper("", "#000000"),
    "Storage": _letter("S", "#a0794f"), "Assets": _picture,
}


def _shape(color, *points):
    def draw(p):
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(color))
        p.drawPolygon(_points(*points))
    return draw


def _stop(p):
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#ff6b6b"))
    p.drawRoundedRect(QRectF(3.5, 3.5, 9, 9), 1.5, 1.5)


def _save(p):
    p.setBrush(QColor("#6ea8fe"))
    p.drawRoundedRect(QRectF(2, 2, 12, 12), 2, 2)
    p.fillRect(QRectF(5, 2.5, 6, 4), QColor("white"))
    p.fillRect(QRectF(4.5, 9, 7, 4.5), QColor("white"))


def _arrow(mirror):
    def draw(p):
        if mirror:
            p.translate(16, 0)
            p.scale(-1, 1)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor("#c3c9d4"), 1.8))
        p.drawArc(QRectF(3, 4.5, 10, 9), -20 * 16, 180 * 16)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#c3c9d4"))
        p.drawPolygon(_points((0.5, 7), (6.5, 7), (3.5, 11.5)))
    return draw


def _export(p):
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor("#c3c9d4"), 1.6))
    p.drawPolyline(_points((3, 9), (3, 14), (13, 14), (13, 9)))
    p.drawLine(QPointF(8, 11), QPointF(8, 2.5))
    p.drawPolyline(_points((5, 5), (8, 2), (11, 5)))


_DRAW.update({
    "play": _shape("#51cf66", (4, 2.5), (13.5, 8), (4, 13.5)), "stop": _stop,
    "save": _save, "open": _folder, "undo": _arrow(False), "redo": _arrow(True),
    "export": _export, "new": _paper("+", "#2f9e44"),
})


def _sky(p):
    p.setBrush(QColor("#6ea8fe"))
    p.drawRoundedRect(QRectF(1.5, 2.5, 13, 11), 2, 2)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("white"))
    p.drawEllipse(QRectF(4, 7, 5, 4))
    p.drawEllipse(QRectF(6.5, 5.5, 5.5, 5.5))


def _fog(p):
    p.setPen(QPen(QColor("#b8c4d6"), 2))
    for x, y, width in ((2, 4, 10), (4, 8, 10), (2, 12, 9)):
        p.drawLine(QPointF(x, y), QPointF(x + width, y))


_DRAW.update({"Sky": _sky, "Sun": _sun, "Fog": _fog})


_DRAW.update({
    "CheckBox": _letter("✓", "#2f9e44"), "Slider": _letter("↔", "#3d8bfd"),
    "ProgressBar": _letter("%", "#3d8bfd"), "ImageLabel": _picture,
    "Controller": _letter("C", "#e8590c"), "ClickDetector": _letter("!", "#e8590c"),
    "NumberValue": _letter("1", "#7048e8"), "TextValue": _letter("T", "#7048e8"),
    "BoolValue": _letter("B", "#7048e8"),
})


_DRAW.update({"ParticleEmitter": _letter("*", "#e8590c"), "NameTag": _letter("N", "#0c8599")})


_DRAW.update({"Model": _letter("M", "#1098ad"), "SpawnPoint": _letter("S", "#2f9e44")})


_DRAW.update({name: _letter(mark, "#9c36b5") for name, mark in (
    ("BallSocket", "o"), ("Hinge", "H"), ("Weld", "="), ("Rope", "~"), ("Rod", "|"),
    ("Spring", "z"))})


_DRAW.update({"Terrain": _letter("^", "#5c940d"), "Animation": _letter("A", "#d6336c")})


_DRAW.update({"ProximityPrompt": _letter("E", "#e8590c"),
              "BindableEvent": _letter("!", "#1098ad")})


def _picture(name):
    pixmap = QPixmap(32, 32)
    pixmap.setDevicePixelRatio(2)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(QPen(INK, 1.2))
    _DRAW[name](painter)
    painter.end()
    return pixmap


def action_icon(name):
    if name not in _cache:
        chosen = f"{name} chosen"  # how it looks in a selected row, if that differs
        _cache[name] = _icon(_picture(name), _picture(chosen) if chosen in _DRAW else None)
    return _cache[name]


def _stroke(p, *points, color="#c3c9d4", width=1.6):
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(color), width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawPolyline(_points(*points))


def _box(p, x, y, w, h, fill="#2c3038", color="#c3c9d4"):
    p.setPen(QPen(QColor(color), 1.3))
    p.setBrush(QColor(fill))
    p.drawRoundedRect(QRectF(x, y, w, h), 1.2, 1.2)


def _key(sign):
    def draw(p):
        _stroke(p, (6, 3.5), (10.5, 8), (6, 12.5), (1.5, 8), (6, 3.5), color="#ffd166")
        _stroke(p, (11.5, 11.5), (15, 11.5))
        if sign == "+":
            _stroke(p, (13.25, 9.75), (13.25, 13.25))
    return draw


def _hop(way, line):
    def draw(p):
        _stroke(p, *((8 + (x - 8) * way, y) for x, y in ((6, 4), (10, 8), (6, 12))))
        if line:
            _stroke(p, *((8 + (x - 8) * way, y) for x, y in ((12.5, 4), (12.5, 12))))
    return draw


def _pause(p):
    p.fillRect(QRectF(4, 3, 3, 10), QColor("#ffd166"))
    p.fillRect(QRectF(9, 3, 3, 10), QColor("#ffd166"))


_DRAW.update({"key add": _key("+"), "key remove": _key("-"), "key before": _hop(-1, False),
              "key after": _hop(1, False), "to start": _hop(-1, True), "pause": _pause})


def _cut(p):
    _stroke(p, (4, 2), (11, 11.5))
    _stroke(p, (12, 2), (5, 11.5))
    p.drawEllipse(QRectF(2, 10.5, 4, 4))
    p.drawEllipse(QRectF(10, 10.5, 4, 4))


def _copy(p):
    _box(p, 2, 2, 8, 10)
    _box(p, 6, 5, 8, 10)


def _paste(p):
    _box(p, 2.5, 3, 11, 12, "#a0794f")
    _box(p, 5.5, 1.5, 5, 3, "#c3c9d4")
    _box(p, 5, 7, 6, 6, "white")


def _duplicate(p):
    _copy(p)
    _stroke(p, (10, 7.5), (10, 12.5), color="#51cf66")
    _stroke(p, (7.5, 10), (12.5, 10), color="#51cf66")


def _delete(p):
    _stroke(p, (3, 3), (13, 13), color="#ff6b6b", width=2.4)
    _stroke(p, (13, 3), (3, 13), color="#ff6b6b", width=2.4)


def _move(p):
    _stroke(p, (8, 1.5), (8, 14.5))
    _stroke(p, (1.5, 8), (14.5, 8))
    for head in (((6, 3.5), (8, 1.5), (10, 3.5)), ((6, 12.5), (8, 14.5), (10, 12.5)),
                 ((3.5, 6), (1.5, 8), (3.5, 10)), ((12.5, 6), (14.5, 8), (12.5, 10))):
        _stroke(p, *head)


def _resize(p):
    _box(p, 2, 8, 6, 6)
    _stroke(p, (7, 9), (13.5, 2.5))
    _stroke(p, (9, 2.5), (13.5, 2.5), (13.5, 7))


def _rotate(p):
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor("#c3c9d4"), 1.7))
    p.drawArc(QRectF(2.5, 2.5, 11, 11), 60 * 16, 290 * 16)
    _stroke(p, (9, 1), (12, 3.5), (9, 6))


def _group(p):
    _frame(p)
    _box(p, 4, 4, 5, 5, "#1098ad")
    _box(p, 7, 7, 5, 5, "#1098ad")


def _ungroup(p):
    _box(p, 1.5, 1.5, 6, 6, "#1098ad")
    _box(p, 8.5, 8.5, 6, 6, "#1098ad")


def _color(p):
    for x, y, color in ((2, 2, "#ff6b6b"), (8.5, 2, "#ffd43b"), (2, 8.5, "#51cf66"),
                        (8.5, 8.5, "#4dabf7")):
        _box(p, x, y, 5.5, 5.5, color, color)


def _material(p):
    p.setPen(Qt.NoPen)
    for radius, color in ((6.5, "#495057"), (4.8, "#868e96"), (2.6, "#ced4da")):
        p.setBrush(QColor(color))
        p.drawEllipse(QPointF(8 - (6.5 - radius) / 2, 8 - (6.5 - radius) / 2), radius, radius)


def _shapes(p):
    _box(p, 1.5, 7, 7, 7, "#4f93d0")
    p.setBrush(QColor("#8fc3f0"))
    p.drawEllipse(QRectF(7, 1.5, 7.5, 7.5))


def _anchor(p):
    _stroke(p, (8, 4.5), (8, 13.5))
    _stroke(p, (5, 6.5), (11, 6.5))
    _stroke(p, (2.5, 9.5), (4.5, 12.5), (8, 14), (11.5, 12.5), (13.5, 9.5))
    p.drawEllipse(QRectF(6.3, 1, 3.4, 3.4))


def _collide(p):
    _box(p, 1.5, 5, 5.5, 7, "#4f93d0")
    _box(p, 9, 5, 5.5, 7, "#f0a36b")
    _stroke(p, (8, 1.5), (8, 3.5), color="#ffd43b")


def _snap(p):
    _stroke(p, (3.5, 2), (3.5, 9), (5, 12), (8, 13.5), (11, 12), (12.5, 9), (12.5, 2),
            color="#ff6b6b", width=3)
    _stroke(p, (2, 3), (5, 3))
    _stroke(p, (11, 3), (14, 3))


def _hills(p):
    for color, shape in (("#5c940d", ((1, 14), (6, 4), (11, 14))),
                         ("#82c91e", ((6, 14), (11, 7), (15, 14)))):
        _shape(color, *shape)(p)


def _flatten(p):
    _box(p, 1.5, 10, 13, 3.5, "#82c91e", "#5c940d")
    _stroke(p, (8, 1.5), (8, 7.5))
    _stroke(p, (5.5, 5), (8, 7.5), (10.5, 5))


def _sculpt(p):
    _shape("#82c91e", (1, 14.5), (5, 9), (8, 11), (11, 8), (15, 14.5))(p)
    _stroke(p, (13.5, 1.5), (8, 7), color="#e8b64c", width=2.6)


def _brush_size(p):
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor("#ffb000"), 1.4))
    p.drawEllipse(QRectF(1.5, 1.5, 13, 13))
    p.drawEllipse(QRectF(5, 5, 6, 6))


def _eye(shown, ink):
    def draw(p):
        p.setPen(QPen(QColor(ink), 1.4))
        p.setBrush(Qt.NoBrush)
        lids = QPainterPath(QPointF(1.5, 8))
        lids.quadTo(8, 1.5, 14.5, 8)
        lids.quadTo(8, 14.5, 1.5, 8)
        p.drawPath(lids)
        if shown:
            p.setBrush(QColor(ink))
            p.drawEllipse(QPointF(8, 8), 1.8, 1.8)
        else:
            _stroke(p, (3, 13.5), (13, 2.5), color=ink, width=1.6)
    return draw


def _ground(p):
    for at in (3, 8, 13):
        _stroke(p, (at, 2), (at, 14), width=1.2)
        _stroke(p, (2, at), (14, at), width=1.2)


def _play_here(p):
    _box(p, 1, 2, 14, 12)
    _shape("#51cf66", (6, 5), (11.5, 8), (6, 11))(p)


def _together(p):
    """Two people."""
    for x, colour in ((10.5, "#74c0fc"), (5.5, "#51cf66")):
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(colour))
        p.drawEllipse(QRectF(x - 2.3, 2, 4.6, 4.6))
        p.drawRoundedRect(QRectF(x - 3.8, 7.6, 7.6, 6.4), 3, 3)


def _focus(p):
    for corner in (((2, 5), (2, 2), (5, 2)), ((11, 2), (14, 2), (14, 5)),
                   ((14, 11), (14, 14), (11, 14)), ((5, 14), (2, 14), (2, 11))):
        _stroke(p, *corner)
    p.drawEllipse(QRectF(6, 6, 4, 4))


def _clear(p):
    _box(p, 2, 2, 12, 12)
    _stroke(p, (5, 5), (11, 11))
    _stroke(p, (11, 5), (5, 11))


def _keys(p):
    _box(p, 1, 3.5, 14, 9)
    for y in (6, 8.5):
        for x in (3.5, 6.5, 9.5, 12.5):
            p.drawPoint(QPointF(x, y))
    _stroke(p, (5, 10.8), (11, 10.8))


def _home(p):
    _stroke(p, (1.5, 8), (8, 2), (14.5, 8))
    _stroke(p, (3.5, 7), (3.5, 14), (12.5, 14), (12.5, 7))


def _panel(title):
    def draw(p):
        _box(p, 1.5, 2, 13, 12)
        area = {"Toolbox": (2, 2.5, 4, 11), "Explorer": (10, 2.5, 4, 5.5),
                "Properties": (10, 8, 4, 5.5), "Output": (2, 10, 12, 3.5)}[title]
        p.fillRect(QRectF(*area), QColor("#4f93d0"))
    return draw


_DRAW.update({
    "cut": _cut, "copy": _copy, "paste": _paste, "duplicate": _duplicate, "delete": _delete,
    "move": _move, "resize": _resize, "rotate": _rotate, "insert": _paper("+", "#2f9e44"),
    "group": _group, "ungroup": _ungroup, "color": _color, "material": _material,
    "shape": _shapes, "anchor": _anchor, "collide": _collide, "snapping": _snap,
    "generate": _hills, "flatten": _flatten, "sculpt": _sculpt, "brush": _brush_size,
    "grid": _ground, "eye": _eye(True, "#8b93a1"), "eye off": _eye(False, "#6b7280"),
    "eye chosen": _eye(True, "#ffffff"), "eye off chosen": _eye(False, "#c3d5f2"),
    "play here": _play_here, "together": _together, "focus": _focus, "clear": _clear, "keys": _keys, "start": _home,
    **{f"panel {t}": _panel(t) for t in ("Toolbox", "Explorer", "Properties", "Output")},
})


BUTTONS = {
    "Cut": "cut", "Copy": "copy", "Paste": "paste", "Duplicate": "duplicate",
    "Delete": "delete", "Move": "move", "Resize": "resize", "Rotate": "rotate",
    "Insert": "insert", "Group into Model": "group", "Ungroup": "ungroup", "Color": "color",
    "Material": "material", "Shape": "shape", "Anchor": "anchor", "Collide": "collide",
    "Snapping": "snapping", "Grid": "grid", "Generate": "generate", "Flatten": "flatten",
    "Sculpt": "sculpt",
    "Brush": "brush", "Play Here": "play here", "Play Together": "together", "Focus Selected": "focus",
    "Clear Output": "clear", "Keyboard Shortcuts": "keys", "Start Screen": "start",
    "Settings": "settings",
}


def _settings(p):
    p.setPen(QPen(QColor("#c3c9d4"), 1.6))
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(QPointF(8, 8), 2.6, 2.6)
    for turn in range(8):
        x, y = math.cos(turn * math.pi / 4), math.sin(turn * math.pi / 4)
        p.drawLine(QPointF(8 + 4.4 * x, 8 + 4.4 * y), QPointF(8 + 6.6 * x, 8 + 6.6 * y))
    p.drawEllipse(QPointF(8, 8), 4.6, 4.6)


_DRAW["settings"] = _settings


def _timeline(p):
    _box(p, 1.5, 2, 13, 12)
    for x, y in ((4.5, 6), (9, 6), (7, 10.5), (11.5, 10.5)):
        p.fillRect(QRectF(x - 1.2, y - 1.2, 2.4, 2.4), QColor("#ffd166"))


_DRAW["panel Animation"] = _timeline


def _machine(p):
    _box(p, 1.5, 2, 13, 12)
    for row, width in enumerate((9, 5, 8)):
        p.fillRect(QRectF(3.5, 4.5 + 3 * row, width, 1.4), QColor("#7ee787"))


_DRAW["panel Machine"] = _machine


def button_icon(text):
    """The picture for a toolbar button, if there is one for its name."""
    if text in BUTTONS:
        return action_icon(BUTTONS[text])
    if f"panel {text}" in _DRAW:
        return action_icon(f"panel {text}")
    classes = {"Lighting": "Lighting", "Behaviour": "Controller", "Joints": "Hinge",
               "Effects": "ParticleEmitter"}
    return action_icon(classes[text]) if text in classes else None

