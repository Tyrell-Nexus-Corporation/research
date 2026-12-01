"""Small, self-contained SVG figures for the study READMEs (standard library only)."""

import json
from pathlib import Path
from xml.etree import ElementTree as ET

INK = '#172f36'
MUTED = '#41585f'
TEAL = '#00685c'
RUST = '#924115'
RULE = '#b9c9c6'
TRACK = '#e6eeeb'
PAPER = '#ffffff'


class Figure:
    width = 480

    def __init__(self, height: int, title: str, description: str) -> None:
        self.root = ET.Element('svg', {
            'xmlns': 'http://www.w3.org/2000/svg', 'width': str(self.width), 'height': str(height),
            'viewBox': f'0 0 {self.width} {height}', 'role': 'img', 'aria-labelledby': 'title desc',
            'font-family': 'Arial, DejaVu Sans, sans-serif', 'fill': INK,
        })
        ET.SubElement(self.root, 'title', id='title').text = title
        ET.SubElement(self.root, 'desc', id='desc').text = description
        self.box(0, 0, self.width, height, PAPER)

    def _element(self, tag: str, **attrs: str | float) -> ET.Element:
        return ET.SubElement(self.root, tag, {k.replace('_', '-'): str(v) for k, v in attrs.items()})

    def text(self, x: float, y: float, label: str, *, size: int = 20, bold: bool = False,
             anchor: str = 'start', color: str = INK) -> None:
        self._element('text', x=x, y=y, font_size=size, font_weight='bold' if bold else 'normal',
                      text_anchor=anchor, fill=color).text = label

    def line(self, x1: float, y1: float, x2: float, y2: float, color: str = RULE, width: float = 1) -> None:
        self._element('line', x1=x1, y1=y1, x2=x2, y2=y2, stroke=color, stroke_width=width)

    def box(self, x: float, y: float, w: float, h: float, fill: str, *,
            stroke: str = 'none', weight: float = 1, radius: float = 0) -> None:
        self._element('rect', x=x, y=y, width=w, height=h, rx=radius, fill=fill,
                      stroke=stroke, stroke_width=weight)

    def dot(self, x: float, y: float, radius: float, fill: str, stroke: str = 'none') -> None:
        self._element('circle', cx=x, cy=y, r=radius, fill=fill, stroke=stroke, stroke_width=2.5)

    def svg(self) -> str:
        ET.indent(self.root, space='  ')
        return ET.tostring(self.root, encoding='unicode') + '\n'


def result(study: Path, name: str = 'evidence/results.json') -> dict:
    return json.loads((study / name).read_text(encoding='utf-8'))
