"""Original character artwork and a shared matte palette for the moving surfaces."""

SKIN = (181, 177, 174)
CLOTH = (54, 56, 64)
NAIL = (204, 196, 191)

TORSO = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="-175 -112 350 505">
<defs>
  <linearGradient id="shirt" x1="0" y1=".16" x2=".94" y2=".63">
    <stop stop-color="#4b4d56"/><stop offset=".49" stop-color="#3c3e47"/>
    <stop offset="1" stop-color="#30323b"/>
  </linearGradient>
  <linearGradient id="neck" x2="1" y2=".5">
    <stop stop-color="#c3bdb7"/><stop offset="1" stop-color="#999290"/>
  </linearGradient>
</defs>
<path d="M-36-103 H35 Q30-63 43-47 Q49-39 66-34 L64 6 Q4 53 -61 5 L-68-34
 Q-46-40 -40-56 Q-36-73 -36-103Z" fill="url(#neck)"/>
<path d="M-34-102 H36 Q31-76 35-64 Q4-48 -36-76Z" fill="#706665" opacity=".38"/>
<path d="M-63-36 Q-49-18 -29-13 Q0-4 28-13 Q49-19 62-36
 C83-30 104-28 121-19 Q136-11 140 15 L127 66
 Q111 95 109 129 C106 180 96 225 99 266 L106 335
 Q105 348 92 350 Q1 359 -94 351 Q-109 350 -109 339
 L-102 281 C-99 249 -105 198 -110 162 Q-115 103 -128 66 L-141 18
 Q-142-9 -122-19 Q-96-31 -63-36Z" fill="url(#shirt)"/>
<path d="M-63-36 Q-50-18 -28-12 Q0-3 28-12 Q49-19 62-36
 l8 3 Q53-10 30-5 Q0 4 -29-5 Q-54-11 -70-33Z" fill="#292c35"/>
<path d="M-63-31 Q-47-11 -24-8 Q0-2 24-8 Q47-12 62-30"
 fill="none" stroke="#686971" stroke-width="1" opacity=".65"/>
<path d="M-111 111 Q-98 134 -89 152 Q-106 145 -110 135Z
 M111 112 Q105 139 95 154 Q104 151 110 139Z
 M-102 252 Q-95 266 -83 273 Q-93 272 -102 265Z
 M102 284 Q92 303 82 308 Q98 306 104 301Z" fill="#1f222b" opacity=".25"/>
<path d="M-104 341 Q-13 353 101 341" stroke="#71717a" opacity=".28" fill="none" stroke-width="1.3"/>
</svg>"""

HEAD = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="-94 -123 188 239">
<defs>
  <linearGradient id="face" x1=".04" y1=".16" x2="1" y2=".72">
    <stop stop-color="#d7d0c8"/><stop offset=".49" stop-color="#c6bdb7"/>
    <stop offset="1" stop-color="#a19896"/>
  </linearGradient>
  <linearGradient id="hair" x1="0" y1="0" x2=".86" y2="1">
    <stop stop-color="#464653"/><stop offset=".6" stop-color="#302f3a"/>
    <stop offset="1" stop-color="#23252e"/>
  </linearGradient>
  <radialGradient id="cheek">
    <stop stop-color="#987a78" stop-opacity=".24"/><stop offset="1" stop-color="#987a78" stop-opacity="0"/>
  </radialGradient>
</defs>
<path d="M-63-13 C-89-23 -85 6 -73 22 Q-66 31 -60 23 M63-14 C89-23 85 5 73 22 Q66 31 60 22"
 fill="#b1a5a2" stroke="#817778" stroke-width="1.3"/>
<path d="M-75-9 Q-81 0 -67 15 M75-9 Q81 1 67 15" fill="none" stroke="#867775"
 stroke-width="1.8" opacity=".75" stroke-linecap="round"/>
<path d="M-68-52 C-61-87 -39-101 -4-101 C34-102 59-86 68-58
 Q76-39 70-10 Q67 15 59 38 C54 54 42 67 29 77 C18 85 10 91 0 91
 C-11 91 -20 87 -32 77 Q-51 62 -59 43 Q-69 18 -72-11 Q-75-35 -68-52Z"
 fill="url(#face)" stroke="#958986" stroke-width="1.1"/>
<path d="M59-31 Q69 7 55 45 Q47 67 26 77 Q45 56 47 35 Q50 12 47-2Z"
 fill="#877a7c" opacity=".15"/>
<ellipse cx="-46" cy="28" rx="23" ry="18" fill="url(#cheek)"/>
<ellipse cx="46" cy="28" rx="23" ry="18" fill="url(#cheek)"/>
<path d="M-67 18 Q-70-10 -65-25 C-60-40 -52-49 -46-62
 C-25-50 14-53 44-74 Q59-56 62-37 Q67-20 70 4
 L74-9 Q78-26 76-57 C73-77 61-91 44-99 C34-117 3-119 -21-113
 Q-58-111 -72-83 C-82-63 -82-35 -75-16Z" fill="url(#hair)"/>
<path d="M-70-75 C-51-104 -13-111 24-105 C-3-103 -37-95 -59-73
 M-57-80 C-37-97 -12-100 13-101 M-50-69 Q-9-62 33-89"
 fill="none" stroke="#75727c" opacity=".34" stroke-width="1.9" stroke-linecap="round"/>
<path d="M45-93 Q67-83 69-60 M52-79 Q64-66 67-48" fill="none" stroke="#77737e"
 opacity=".21" stroke-linecap="round" stroke-width="1.7"/>
<path d="M-16 72 Q-1 78 15 71" fill="none" stroke="#e4d8d0" opacity=".53"
 stroke-width="2.6" stroke-linecap="round"/>
</svg>"""
