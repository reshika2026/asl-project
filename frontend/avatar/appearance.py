"""Matte-grey visual character. Vector forms and materials are independent of pose data."""
from PySide6.QtGui import QColor

EDGE = QColor("#72767b")
MID = QColor("#acb1b5")
DARK = QColor("#82888e")
NAIL = QColor("#cdd1d3")

TORSO = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="-163 -105 326 485">
<defs>
<linearGradient id="skin" x1="0" x2="1" y1=".2" y2=".7" gradientUnits="objectBoundingBox">
<stop stop-color="#8b9196"/><stop offset=".31" stop-color="#c8cccf"/>
<stop offset=".62" stop-color="#b9bdc1"/><stop offset="1" stop-color="#848a90"/>
</linearGradient>
<linearGradient id="shade" x2="0" y2="1" gradientUnits="objectBoundingBox">
<stop stop-color="#737980" stop-opacity=".45"/><stop offset="1" stop-color="#a9aeb2" stop-opacity="0"/>
</linearGradient>
</defs>
<path d="M-37-91 C-35-64 -38-40 -54-32 C-72-19 -109-24 -129-7
 C-151 11 -147 39 -127 62 C-114 81 -112 97 -110 132
 C-110 166 -94 206 -91 241 C-88 290 -104 323 -107 342
 Q-106 356 -87 357 Q0 370 87 357 Q106 356 107 342
 C104 320 88 286 91 240 C94 207 110 166 110 132
 C112 97 114 81 127 62 C147 39 151 11 129-7
 C109-24 72-19 54-32 C38-40 35-64 37-91 Z" fill="url(#skin)" stroke="#777d82" stroke-width="2"/>
<path d="M-36-77 Q0-65 36-77 Q36-44 50-33 Q21-24 0-12 Q-22-24 -50-33 Q-36-43 -36-77"
 fill="url(#shade)"/>
<path d="M-113 4 C-76-11 -47-15 -13-2 M13-2 C47-15 76-11 113 4
 M-99 67 Q-59 92 -12 73 M12 73 Q59 92 99 67"
 fill="none" stroke="#e2e4e4" stroke-opacity=".49" stroke-width="2.4" stroke-linecap="round"/>
<path d="M0 15 C-6 53 -5 91 0 116 M-90 182 Q-61 201 -57 237 M90 182 Q61 201 57 237
 M-6 268 Q0 273 6 268" fill="none" stroke="#6c737a" stroke-opacity=".30" stroke-width="2.6"/>
</svg>"""

HEAD = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="-84 -106 168 210">
<defs><radialGradient id="head" cx=".36" cy=".36" r=".72">
<stop stop-color="#e0e3e4"/><stop offset=".58" stop-color="#b8bdc0"/><stop offset="1" stop-color="#82888e"/>
</radialGradient></defs>
<path d="M-61-13 C-84-24 -82 11 -68 26 Q-60 37 -54 24 M61-13 C84-24 82 11 68 26 Q60 37 54 24"
 fill="#a7adb1" stroke="#777e84" stroke-width="2"/>
<path d="M-70-18 C-78-61 -51-96 -13-100 C24-107 58-87 68-55
 C77-33 73-5 66 13 C61 35 52 53 42 64
 C28 77 16 90 0 91 C-16 90 -28 77 -42 64
 C-52 53 -61 35 -66 13 Z" fill="url(#head)" stroke="#747b80" stroke-width="2.1"/>
<path d="M-53-26 Q-36-44 -13-34 M13-34 Q36-44 53-26 M-53 19 Q-43 37 -29 39
 M53 19 Q43 37 29 39 M-26 66 Q0 77 26 66"
 fill="none" stroke="#eff1f1" stroke-opacity=".39" stroke-width="2.8" stroke-linecap="round"/>
</svg>"""
