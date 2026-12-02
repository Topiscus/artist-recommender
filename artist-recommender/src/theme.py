"""Retro looks for the Streamlit UI: custom CSS + a banner, chosen in the sidebar.

Streamlit has no official way to restyle every element, so this targets its
HTML (data-testid / data-baseweb attributes). If a future Streamlit version
renames something, that element simply falls back to the normal look.
Fonts load from Google Fonts; offline, a plain monospace font is used.
"""
from __future__ import annotations

FONTS = "@import url('https://fonts.googleapis.com/css2?family=VT323&family=Press+Start+2P&display=swap');"

PALETTES = {
    "Vaporwave": {"bg": "#1a0b2e", "panel": "#12061f", "text": "#f5e9ff", "muted": "#c9a7ff",
                  "accent": "#ff71ce", "accent2": "#01cdfe", "accent3": "#05ffa1", "accent4": "#b967ff"},
    "Terminal": {"bg": "#050a06", "panel": "#020503", "text": "#7dff9b", "muted": "#3fae5c",
                 "accent": "#33ff66", "accent2": "#33ff66", "accent3": "#b6ffc6", "accent4": "#1f7a37"},
}

# Label colours on the taste map, by kind of label; "halo" is the outline drawn behind text.
LABEL_COLORS = {
    "Vaporwave": {"area": "#01cdfe", "sub": "#b967ff", "artist": "#c9a7ff", "like": "#05ffa1",
                  "rec": "#ff71ce", "sel": "#ffffff", "halo": "#1a0b2e"},
    "Terminal": {"area": "#b6ffc6", "sub": "#3fae5c", "artist": "#3fae5c", "like": "#ffffff",
                 "rec": "#7dff9b", "sel": "#ffffff", "halo": "#050a06"},
    "Plain": {"area": "#8ab4f8", "sub": "#7fb3a6", "artist": "#9aa0a8", "like": "#3ccf6e",
              "rec": "#f28c28", "sel": "#ffffff", "halo": "#14161c"},
}

# Colours for the taste map: (other artists, cluster labels, recommendations, likes)
MAP_COLORS = {
    "Vaporwave": ("#b967ff", "#f5e9ff", "#ff71ce", "#05ffa1"),
    "Terminal": ("#1f7a37", "#b6ffc6", "#7dff9b", "#ffffff"),
    "Plain": ("#8a8f98", "#c9ccd1", "#f28c28", "#3ccf6e"),
}


def _common(p: dict) -> str:
    return f"""
{FONTS}
html, body, .stApp, .stMarkdown, p, li, label, input, textarea, button, a,
[data-testid="stMarkdownContainer"], [data-testid="stCaptionContainer"],
[data-baseweb="select"], [data-baseweb="tag"], [data-testid="stMetricLabel"] {{
    font-family: 'VT323', ui-monospace, 'Courier New', monospace !important;
}}
.stApp p, .stApp li, .stApp label, [data-testid="stMarkdownContainer"] p {{ font-size: 1.18rem; letter-spacing: .02em; }}
[data-testid="stCaptionContainer"], .stCaption {{ font-size: 1.05rem !important; color: {p['muted']} !important; }}
.stApp, [data-testid="stAppViewContainer"] {{ color: {p['text']}; }}
[data-testid="stHeader"] {{ background: transparent; }}
[data-testid="stSidebar"] {{ background: {p['panel']}; border-right: 1px solid {p['accent4']}; }}

/* CRT scanlines over the whole page (clicks pass through) */
[data-testid="stAppViewContainer"]::after {{
    content: ""; position: fixed; inset: 0; pointer-events: none; z-index: 999990;
    background: repeating-linear-gradient(0deg, rgba(0,0,0,.22) 0 1px, transparent 1px 3px);
}}

h1, h2, h3, h4, h5 {{
    font-family: 'Press Start 2P', ui-monospace, monospace !important;
    color: {p['accent']} !important; text-shadow: 0 0 6px {p['accent']}, 0 0 16px {p['accent4']};
    line-height: 1.5 !important; letter-spacing: .03em;
}}
h2 {{ font-size: 1.25rem !important; }} h4, h5 {{ font-size: .85rem !important; }}

/* Buttons: square, outlined, glowing; uppercase like old UIs */
.stButton > button, .stDownloadButton > button, [data-testid="stLinkButton"] a {{
    border-radius: 0 !important; background: transparent !important;
    border: 1px solid {p['accent2']} !important; color: {p['accent2']} !important;
    text-transform: uppercase; box-shadow: 0 0 6px {p['accent2']}66; font-size: 1.05rem !important;
}}
.stButton > button:hover, .stDownloadButton > button:hover, [data-testid="stLinkButton"] a:hover {{
    background: {p['accent2']} !important; color: {p['bg']} !important;
}}
.stButton > button[kind="tertiary"] {{ border: none !important; box-shadow: none; text-decoration: underline; }}

/* Inputs, pickers and their chips */
[data-baseweb="select"] > div, [data-baseweb="input"] > div, input {{
    border-radius: 0 !important; background: {p['panel']} !important; border-color: {p['accent2']} !important;
}}
[data-baseweb="tag"] {{ border-radius: 0 !important; background: {p['accent4']} !important; color: {p['text']} !important; }}
[data-baseweb="popover"] li {{ font-family: 'VT323', monospace !important; font-size: 1.1rem; }}

/* Tabs */
[data-baseweb="tab"] p {{ font-family: 'Press Start 2P', monospace !important; font-size: .62rem !important; }}
[data-baseweb="tab"][aria-selected="true"] p {{ color: {p['accent']} !important; text-shadow: 0 0 6px {p['accent']}; }}
[data-baseweb="tab-highlight"] {{ background: {p['accent']} !important; }}

/* Boxes, metrics, tags, dividers, expanders */
[data-testid="stVerticalBlockBorderWrapper"]:has(> div > [data-testid="stVerticalBlock"]) {{ border-radius: 0 !important; }}
[data-testid="stExpander"] details, [data-testid="stVerticalBlockBorderWrapper"] {{
    border-radius: 0 !important; border-color: {p['accent4']} !important;
}}
[data-testid="stMetricValue"] {{ color: {p['accent3']} !important; text-shadow: 0 0 8px {p['accent3']}; font-family: 'VT323', monospace !important; font-size: 2.6rem !important; }}
[data-testid="stMarkdownContainer"] code {{
    background: transparent !important; color: {p['accent3']} !important; border: 1px solid {p['accent3']}66; border-radius: 0;
    font-family: 'VT323', monospace !important; font-size: 1.05rem;
}}
hr {{ border-color: {p['accent4']}66 !important; }}
[data-testid="stSlider"] [role="slider"] {{ border-radius: 0 !important; background: {p['accent']} !important; box-shadow: 0 0 8px {p['accent']}; }}
a {{ color: {p['accent2']} !important; }}

.retro-cursor {{ animation: retro-blink 1.05s steps(1) infinite; }}
@keyframes retro-blink {{ 50% {{ opacity: 0; }} }}
@media (prefers-reduced-motion: reduce) {{ .retro-cursor, .vw-grid {{ animation: none !important; }} }}
"""


VAPORWAVE_EXTRA = """
.stApp { background: linear-gradient(180deg, #1a0b2e 0%, #24103d 55%, #34104a 100%) !important; }
.vw-banner { position: relative; height: 210px; overflow: hidden; margin: -10px 0 14px;
    border: 1px solid #b967ff; box-shadow: 6px 6px 0 #ff71ce55;
    background: linear-gradient(180deg, #2a0845 0%, #6a1b6f 55%, #ff6ec7 100%); }
.vw-sun { position: absolute; left: 50%; bottom: 38px; width: 170px; height: 170px; transform: translateX(-50%);
    border-radius: 50%; background: linear-gradient(180deg, #fff275 0%, #ff9e4f 45%, #ff3f8e 100%);
    -webkit-mask: repeating-linear-gradient(180deg, #000 0 14px, transparent 14px 18px);
            mask: repeating-linear-gradient(180deg, #000 0 14px, transparent 14px 18px);
    box-shadow: 0 0 40px #ff71ce; }
.vw-grid { position: absolute; left: -50%; right: -50%; bottom: -10px; height: 95px;
    transform: perspective(140px) rotateX(60deg); transform-origin: bottom;
    background-color: #1a0b2e;
    background-image: linear-gradient(#ff71ce 1.5px, transparent 1.5px), linear-gradient(90deg, #ff71ce 1.5px, transparent 1.5px);
    background-size: 44px 22px; animation: vw-move 2.4s linear infinite; }
@keyframes vw-move { from { background-position: 0 0; } to { background-position: 0 22px; } }
.vw-title { position: absolute; left: 22px; top: 18px; font-family: 'Press Start 2P', monospace; font-size: 1.15rem;
    color: #fff; text-shadow: 3px 3px 0 #01cdfe, 6px 6px 0 #b967ff; }
.vw-sub { position: absolute; left: 22px; top: 56px; font-family: 'VT323', monospace; font-size: 1.35rem; color: #05ffa1;
    text-shadow: 0 0 6px #05ffa1; }
.vw-jp { position: absolute; right: 22px; top: 16px; font-size: 1.1rem; color: #01cdfe; letter-spacing: .25em;
    text-shadow: 0 0 6px #01cdfe; writing-mode: vertical-rl; }
"""

TERMINAL_EXTRA = """
.stApp { background: radial-gradient(ellipse at center, #07140a 0%, #020503 100%) !important; }
.stApp * { text-shadow: 0 0 3px rgba(51,255,102,.45); }
.term-banner { font-family: 'VT323', monospace; color: #33ff66; font-size: 1.35rem; line-height: 1.15;
    white-space: pre; margin: -6px 0 12px; text-shadow: 0 0 6px #33ff66; overflow-x: auto; }
"""


def css(theme: str) -> str:
    if theme == "Plain":
        return ""
    p = PALETTES[theme]
    extra = VAPORWAVE_EXTRA if theme == "Vaporwave" else TERMINAL_EXTRA
    return f"<style>{_common(p)}{extra}</style>"


def banner(theme: str, n_artists: int, demo: bool) -> str | None:
    """HTML for the page header, or None to use the normal title."""
    data = "DEMO DATA" if demo else "MLHD+ / LISTENBRAINZ"
    if theme == "Vaporwave":
        return (f'<div class="vw-banner"><div class="vw-sun"></div><div class="vw-grid"></div>'
                f'<div class="vw-title">ARTIST_RECOMMENDER.EXE</div>'
                f'<div class="vw-sub">&gt; {n_artists:,} artists loaded from {data} ... OK'
                f'<span class="retro-cursor">█</span></div>'
                f'<div class="vw-jp">アーティスト</div></div>')
    if theme == "Terminal":
        line1 = "ARTIST RECOMMENDER v1.0"
        line2 = f"{n_artists:,} ARTISTS LOADED ({data}). READY."
        w = max(len(line1), len(line2)) + 2
        return (f'<div class="term-banner">┌{"─" * w}┐\n│ {line1.ljust(w - 2)} │\n│ {line2.ljust(w - 2)} │\n'
                f'└{"─" * w}┘\nC:\\MUSIC&gt; recommend --for you<span class="retro-cursor">█</span></div>')
    return None
