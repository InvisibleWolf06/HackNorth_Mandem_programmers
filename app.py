"""app.py (Akhil): Fieldbook, the Polar Librarian. Run: streamlit run app.py
Test mode without models: set FIELDBOOK_FAKE=1 (cmd) or $env:FIELDBOOK_FAKE="1" (PowerShell).
Fully offline: Space Grotesk is bundled in assets/fonts, Lucide icons are inlined in ui_icons.py.
"""
import base64
import html
import os
import re
import socket
import time

import streamlit as st

import app_backend as fb
from ui_icons import icon

HERE = os.path.dirname(os.path.abspath(__file__))
DEMO = os.environ.get("FIELDBOOK_DEMO", "") == "1"  # shows the refusal-gate slider
import base64 as _b64
from pathlib import Path as _P
_ASSETS = _P(__file__).with_name("assets")
try:
    from PIL import Image as _Im
    _FAV = _Im.open(_ASSETS / "favicon.png")
except Exception:  # noqa: BLE001
    _FAV = "🧭"
st.set_page_config(page_title="Fieldbook · Polar Librarian", page_icon=_FAV, layout="wide", initial_sidebar_state="collapsed")
try:
    LOGO = "data:image/png;base64," + _b64.b64encode((_ASSETS / "logo.png").read_bytes()).decode()
except OSError:
    LOGO = ""


def logo_html(size: int = 40) -> str:
    """The Fieldbook mark (book, peak and pole star), with the star twinkling and a slow sheen."""
    if not LOGO:
        return icon('compass', size)
    return (f"<span class='fblogo' style='width:{size}px;height:{size}px'><img src='{LOGO}' alt='Fieldbook'>"
            f"<i class='tw'>✦</i><b class='sheen'></b></span>")

# ---------------------------------------------------------------- themes
THEMES = {  # high-contrast palettes
    "Day":   {"bg": "#f7f5fc", "panel": "#ffffff", "card": "#ffffff", "text": "#1b1530", "muted": "#5d5677",
              "accent": "#9333ea", "border": "#e4def3", "g": "#fbfaff, #f3effc 40%, #f8f1fa 70%, #f6f4fc",
              "b1": "rgba(167,139,250,.45)", "b2": "rgba(244,114,182,.40)", "b3": "rgba(251,207,232,.55)", "b4": "rgba(196,181,253,.45)",
              "bo": "1", "sig": "#db2777", "ice": "#7c3aed", "topo": "rgba(0,0,0,0)", "nebula": "1", "light": "1",
              "ok": "#047857", "warn": "#be123c", "onacc": "#ffffff",
              "refbg": "#4b525c", "reftx": "#ffffff", "refbd": "#9aa1ab", "safbg": "#b00020", "saftx": "#ffffff",
              "jurbg": "#fff3b0", "jurtx": "#3d2e00", "jurbd": "#c9a800"},
    "Night": {"bg": "#07060c", "panel": "#100d1a", "card": "#151121", "text": "#f6f3ff", "muted": "#aca5c6",
              "accent": "#c084fc", "border": "#2a2340", "g": "#050409, #0b0814 40%, #120c22 70%, #07060c",
              "b1": "rgba(124,58,237,.55)", "b2": "rgba(219,39,119,.45)", "b3": "rgba(244,114,182,.35)", "b4": "rgba(91,33,182,.45)",
              "bo": "1", "sig": "#f472b6", "ice": "#a78bfa", "topo": "rgba(255,255,255,0)", "nebula": "1",
              "ok": "#6ee7b7", "warn": "#fb7185", "onacc": "#14051f",
              "refbg": "#2a2f37", "reftx": "#e8ebef", "refbd": "#6b7380", "safbg": "#8f0018", "saftx": "#ffffff",
              "jurbg": "#3a3200", "jurtx": "#ffe680", "jurbd": "#bfa300"},
}
SS = st.session_state
SS.setdefault("theme", "Night")
if SS.theme not in THEMES:
    SS.theme = "Night"
SS.setdefault("result", None)
SS.setdefault("qbox", "")


@st.cache_data
def font_css() -> str:
    out = []
    for w in (400, 500, 700):
        p = os.path.join(HERE, "assets", "fonts", f"space-grotesk-latin-{w}-normal.woff2")
        if os.path.exists(p):
            b64 = base64.b64encode(open(p, "rb").read()).decode()
            out.append(f"@font-face{{font-family:'Space Grotesk';font-style:normal;font-weight:{w};"
                       f"font-display:swap;src:url(data:font/woff2;base64,{b64}) format('woff2');}}")
    return "".join(out)


def cursor_url(color: str) -> str:
    svg = (f"<svg xmlns='http://www.w3.org/2000/svg' width='24' height='24'><path d='M3 2l7 19 2.5-7.5L20 11z' "
           f"fill='{color}' stroke='black' stroke-width='1.2'/></svg>")
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


def inject_css(t: dict, big: bool, dim: float) -> None:
    scale = 1.2 if big else 1.0
    page_filter = {"Day": "none", "Night": "invert(.92) hue-rotate(180deg) contrast(1.05)",
                   }.get(SS.theme, "none")
    st.markdown(f"""<style>{font_css()}
:root {{ --bg:{t['bg']}; --panel:{t['panel']}; --card:{t['card']}; --text:{t['text']}; --muted:{t['muted']};
        --accent:{t['accent']}; --border:{t['border']}; --ok:{t['ok']}; --warn:{t['warn']}; --r:14px; --onacc:{t['onacc']};
        --refbg:{t['refbg']}; --reftx:{t['reftx']}; --refbd:{t['refbd']}; --safbg:{t['safbg']}; --saftx:{t['saftx']};
        --jurbg:{t['jurbg']}; --jurtx:{t['jurtx']}; --jurbd:{t['jurbd']}; }}
html, body, .stApp, .stApp *:not([data-testid=stIconMaterial]):not(.material-symbols-rounded):not(.material-icons),
[data-testid=stPopoverBody] *:not([data-testid=stIconMaterial]):not(.material-symbols-rounded) {{ font-family:'Space Grotesk', system-ui, 'Segoe UI', sans-serif !important; }}
[data-testid=stIconMaterial], .material-symbols-rounded {{ font-family:'Material Symbols Rounded' !important; }}
[data-testid=stToolbarActions], [data-testid=stMainMenu], [data-testid=stAppDeployButton], [data-testid=stDecoration], footer {{ display:none !important; }}
[data-testid=stExpandSidebarButton], [data-testid=stSidebarCollapsedControl], [data-testid=stSidebarCollapseButton] {{ visibility:visible !important; display:flex !important; color:var(--text) !important; z-index:1000001; }}
.block-container, [data-testid=stMainBlockContainer] {{ padding-top:1.1rem !important; padding-bottom:2rem !important; max-width:1500px; }}
h1 {{ font-weight:700; letter-spacing:-.02em; font-size:{2.1*scale}rem !important; padding-top:0 !important; margin-top:0 !important; }}
header[data-testid=stHeader] {{ height:0 !important; min-height:0 !important; pointer-events:none; }}
header[data-testid=stHeader] * {{ pointer-events:auto; }}
[data-testid=stSidebarHeader] {{ height:2.6rem !important; min-height:0 !important; padding-top:.6rem !important; margin-bottom:0 !important; }}
[data-testid=stSidebarUserContent] {{ padding-top:0 !important; }}
[data-testid=stExpandSidebarButton] {{ position:fixed; top:.6rem; left:.6rem; }}
.stButton button p {{ white-space:normal; line-height:1.25; }}
.stApp {{ background:var(--bg); color:var(--text); font-size:{scale}rem; isolation:isolate;
          }}
.stApp a, .stApp button, .stApp [role=button], .stApp label {{ cursor:pointer; }}
.stApp p, .stApp li, .stApp label, .stApp span, .stApp h1, .stApp h2, .stApp h3, .stMarkdown {{ color:var(--text); }}
.stApp p, .stApp li, .stApp span, .stApp div {{ font-weight:400; }}
.stApp label, .stApp label p, .stButton button p, .stFormSubmitButton > button p {{ font-weight:500 !important; font-size:{.92*scale}rem !important; }}
.stApp p, .stApp li, .stMarkdown p {{ font-size:{scale}rem; line-height:1.55; }}
section[data-testid=stSidebar] p, section[data-testid=stSidebar] span {{ font-size:{1.02*scale}rem; }}
.card .body, .card .body * {{ font-weight:400 !important; }}
.card h4 {{ font-size:{1.25*scale}rem !important; font-weight:700 !important; }}
.stApp [data-testid=stCaptionContainer], .stApp small {{ color:var(--muted) !important; }}
section[data-testid=stSidebar] {{ background:color-mix(in srgb, var(--panel) 70%, transparent) !important; border-right:1px solid var(--border); }}
header[data-testid=stHeader] {{ background:transparent; }}
input, textarea, [data-baseweb=select] > div {{ background:var(--card) !important; color:var(--text) !important;
        border-radius:var(--r) !important; caret-color:var(--accent); font-size:{1.05*scale}rem !important; }}
[data-baseweb=input] {{ border-radius:var(--r) !important; border:2px solid var(--border) !important; background:var(--card) !important; }}
[data-baseweb=input]:focus-within {{ border-color:var(--accent) !important; }}
.stButton button, .stFormSubmitButton > button {{ border-radius:var(--r); border:1.5px solid var(--border);
        background:var(--card); color:var(--text); transition:transform .15s ease, box-shadow .15s ease, border-color .15s;
        position:relative; overflow:hidden; }}
.stButton button:hover, .stFormSubmitButton > button:hover {{ transform:translateY(-2px); border-color:var(--accent);
        box-shadow:0 6px 18px -8px var(--accent); color:var(--accent); }}
.stFormSubmitButton > button {{ background:var(--accent); color:var(--onacc); border-color:var(--accent); font-weight:700; }}
.stFormSubmitButton > button:hover {{ color:var(--onacc); filter:brightness(1.1); }}
[data-testid=stExpander] details, [data-testid=stForm] {{ border-radius:var(--r); border:1px solid var(--border); background:var(--card); }}
.card {{ background:var(--card); border:1.5px solid var(--border); border-radius:var(--r); padding:1.1rem 1.3rem;
        margin:.4rem 0 1rem; transition:box-shadow .2s, transform .2s; animation:fadein .35s ease; }}

.card h4 {{ margin:0 0 .5rem; display:flex; gap:.5rem; align-items:center; color:var(--text); }}
.card .body {{ font-size:{1.08*scale}rem; line-height:1.6; }}
.refusal {{ background:repeating-linear-gradient(135deg, rgba(255,255,255,.06) 0 2px, transparent 2px 10px), var(--refbg);
        color:var(--reftx); border:2px dashed var(--refbd); }}
.refusal h4, .refusal p, .refusal * {{ color:var(--reftx) !important; }}
.safety {{ background:var(--safbg); color:var(--saftx); border:2px solid var(--warn); }}
.safety h4, .safety li, .safety p, .safety * {{ color:var(--saftx) !important; }}
.juris {{ background:var(--jurbg); color:var(--jurtx); border:2px solid var(--jurbd); }}
.juris h4, .juris p, .juris b, .juris * {{ color:var(--jurtx) !important; }}
sup.cite {{ background:var(--accent); color:var(--onacc) !important; border-radius:6px; padding:0 .35em; font-weight:700; font-size:.75em; }}
.pill {{ display:inline-flex; align-items:center; gap:.35rem; border-radius:999px; padding:.15rem .7rem;
        border:1.5px solid var(--border); font-size:.85em; margin:.15rem .25rem .15rem 0; color:var(--text); }}
.pill.ok {{ border-color:var(--ok); color:var(--ok); }} .pill.bad {{ border-color:var(--warn); color:var(--warn); }}
.pill.acc {{ border-color:var(--accent); color:var(--accent); }}
.lu {{ vertical-align:-3px; }}
.skel {{ height:1rem; border-radius:8px; margin:.55rem 0; background:linear-gradient(90deg,var(--panel),var(--border),var(--panel));
        background-size:200% 100%; animation:shimmer 1.1s linear infinite; }}
@keyframes shimmer {{ from {{ background-position:200% 0; }} to {{ background-position:-200% 0; }} }}
@keyframes fadein {{ from {{ opacity:0; transform:translateY(6px); }} to {{ opacity:1; transform:none; }} }}
button.hold-arm::after {{ content:""; position:absolute; left:0; bottom:0; height:4px; width:100%; background:var(--warn);
        transform-origin:left; animation:holdfill 1.2s linear forwards; }}
@keyframes holdfill {{ from {{ transform:scaleX(0); }} to {{ transform:scaleX(1); }} }}
.viewer-h {{ font-weight:700; font-size:1.1rem; margin:.3rem 0 .6rem; display:flex; gap:.4rem; align-items:center; }}
input::placeholder, textarea::placeholder {{ color:var(--muted) !important; opacity:.9 !important; }}
.stButton button p {{ color:var(--text) !important; }}
.stButton button:hover p {{ color:var(--accent) !important; }}
.stButton button[kind=primary], .stButton button[data-testid=stBaseButton-primary] {{ background:var(--accent); border-color:var(--accent); }}
.stButton button[kind=primary] p, .stButton button[data-testid=stBaseButton-primary] p,
.stFormSubmitButton > button p, .stFormSubmitButton > button:hover p {{ color:var(--onacc) !important; }}
[data-testid=stRadioOption] > div > div:first-child {{ background:transparent !important; border:2px solid var(--muted) !important; }}
[data-testid=stRadioOption][data-selected=true] > div > div:first-child {{ background:var(--accent) !important; border-color:var(--accent) !important; }}
[data-testid=stRadioOption][data-selected=true] > div > div:first-child > div {{ background:var(--onacc) !important; }}
[data-testid=stCheckbox] label > div:first-of-type {{ background:var(--border) !important; }}
[data-testid=stCheckbox][data-selected=true] label > div:first-of-type {{ background:var(--accent) !important; }}
[data-testid=stCheckbox] label > div:first-of-type > div {{ background:var(--text) !important; }}
[data-testid=stCheckbox][data-selected=true] label > div:first-of-type > div {{ background:var(--onacc) !important; }}
[data-testid=stSlider] [role=group] > div > div:first-child {{ background:var(--border) !important; }}
[data-testid=stSlider] [role=group] > div > div[style*=translate] {{ background:var(--accent) !important; border-color:var(--accent) !important; box-shadow:none !important; }}
[data-testid=stSliderThumbValue] p, [data-testid=stSliderTickBar] p {{ color:var(--text) !important; }}
[data-testid=stExpander] summary, [data-testid=stExpander] summary * {{ color:var(--text) !important; }}
[data-testid=stProgress] [role=progressbar] > div > div > div {{ background:var(--accent) !important; }}
[data-testid=stAlertContainer] {{ border-radius:var(--r); }}
[data-testid=InputInstructions] {{ display:none !important; }}
[data-testid=stExpander] details, [data-testid=stExpander] summary, [data-testid=stExpander] details[open] > summary,
[data-testid=stExpanderDetails] {{ background:var(--card) !important; color:var(--text) !important; }}
[data-testid=stExpander] summary:hover, [data-testid=stExpander] summary:hover * {{ color:var(--accent) !important; }}
[data-baseweb=select] > div, [data-baseweb=select] > div * {{ background:var(--card) !important; color:var(--text) !important; }}
[data-baseweb=select] svg {{ fill:var(--text) !important; color:var(--text) !important; }}
[data-baseweb=popover] ul, [data-baseweb=popover] li, [data-baseweb=menu], [role=listbox], [role=option] {{ background:var(--card) !important; color:var(--text) !important; }}
[role=option]:hover, [role=option][aria-selected=true] {{ background:var(--panel) !important; color:var(--accent) !important; }}
[data-testid=stFileUploaderDropzone] {{ background:var(--panel) !important; border:2px dashed var(--border) !important; border-radius:var(--r) !important; }}
[data-testid=stFileUploaderDropzone] *, [data-testid=stFileUploaderFile] * {{ color:var(--text) !important; }}
[data-testid=stFileUploaderDropzone] button {{ background:var(--card) !important; border:1.5px solid var(--border) !important; }}
[data-testid=stTooltipIcon] svg, [data-testid=stTooltipHoverTarget] svg {{ color:var(--muted) !important; stroke:var(--muted) !important; }}
[data-testid=stCode] pre, [data-testid=stPopoverBody] {{ background:var(--panel) !important; color:var(--text) !important; }}
[data-testid=stSelectbox] [role=group] {{ background:var(--card) !important; border:2px solid var(--border) !important; border-radius:var(--r) !important; overflow:hidden; }}
[data-testid=stSelectbox] [role=group]:focus-within {{ border-color:var(--accent) !important; }}
[data-testid=stSelectbox] input {{ background:transparent !important; border:0 !important; border-radius:0 !important; }}
[data-testid=stSelectbox] button {{ background:transparent !important; color:var(--text) !important; }}
[data-testid=stSelectbox] button svg {{ color:var(--text) !important; fill:var(--text) !important; }}
.viewer {{ overflow:auto; border:1.5px solid var(--border); border-radius:var(--r);
        background:var(--panel); padding:10px; animation:fadein .3s ease; }}
.viewer img {{ display:block; margin:0 auto; border-radius:8px; filter:{page_filter};
        box-shadow:0 8px 24px -12px rgba(0,0,0,.5); transition:width .25s ease; }}
.vhead {{ display:flex; flex-wrap:wrap; gap:.35rem; align-items:center; margin-bottom:.4rem; font-size:{1.05*scale}rem; }}
.st-key-viewer .vhead {{ flex-wrap:nowrap; margin:0; }}
.st-key-viewer .vhead b {{ overflow:hidden; text-overflow:ellipsis; white-space:nowrap; min-width:0; }}
.st-key-viewer .vhead .pill, .st-key-viewer .vhead sup {{ flex-shrink:0; }}
.st-key-viewer {{ gap:.55rem !important; }}
.st-key-viewer [data-testid=stVerticalBlock] {{ gap:.55rem !important; }}
.vfoot {{ color:var(--muted); font-size:.85em; margin:.35rem 0 .6rem; }}
.passage .body {{ font-size:{1.15*scale}rem !important; line-height:1.65; }}
/* quiet micro-motion on press */
.stButton button, .stFormSubmitButton > button {{ transition:transform .18s cubic-bezier(.3,.7,.4,1.4), box-shadow .18s, border-color .18s; }}
.stButton button:active, .stFormSubmitButton > button:active {{ transform:translateY(0) scale(.96); box-shadow:none; transition-duration:.06s; }}
.stButton button [data-testid=stIconMaterial], .stFormSubmitButton > button [data-testid=stIconMaterial] {{ transition:transform .22s cubic-bezier(.3,.7,.4,1.6); }}
.stButton button:hover [data-testid=stIconMaterial] {{ transform:scale(1.12); }}
.stButton button:active [data-testid=stIconMaterial] {{ transform:scale(.82) rotate(-8deg); transition-duration:.06s; }}
.lu {{ transition:transform .22s cubic-bezier(.3,.7,.4,1.6); }}
.pill:hover .lu, .card h4:hover .lu, .viewer-h:hover .lu {{ transform:translateY(-1px) scale(1.12) rotate(-6deg); }}
.pill:active .lu, .card h4:active .lu {{ transform:scale(.85); }}
[data-testid=stRadioOption] > div > div:first-child {{ transition:transform .18s ease; }}
[data-testid=stRadioOption]:active > div > div:first-child {{ transform:scale(.8); }}
@media (prefers-reduced-motion: reduce) {{ .stApp * {{ transition:none !important; animation:none !important; }} }}
[data-testid=stButtonGroup] button {{ background:var(--card) !important; color:var(--text) !important;
        border:1.5px solid var(--border) !important; transition:transform .18s cubic-bezier(.3,.7,.4,1.4); }}
[data-testid=stButtonGroup] button p {{ color:var(--text) !important; }}
[data-testid=stButtonGroup] button[kind*=Active], [data-testid=stButtonGroup] button[aria-checked=true],
[data-testid=stButtonGroup] button[aria-pressed=true] {{ background:var(--accent) !important; border-color:var(--accent) !important; }}
[data-testid=stButtonGroup] button[kind*=Active] p, [data-testid=stButtonGroup] button[aria-checked=true] p,
[data-testid=stButtonGroup] button[aria-pressed=true] p {{ color:var(--onacc) !important; }}
[data-testid=stButtonGroup] button:active {{ transform:scale(.96); }}
.stButton button:disabled {{ opacity:.45; }}
.docrow {{ display:grid; grid-template-columns:auto 1fr; column-gap:.45rem; padding:.4rem 0;
        border-bottom:1px solid var(--border); min-width:0; }}
.docrow .lu {{ grid-row:span 2; margin-top:.2rem; }}
.docrow span {{ font-weight:600; min-width:0; overflow-wrap:anywhere; word-break:break-word; line-height:1.3; }}
.docrow small {{ color:var(--muted); font-size:.8em; }}
[data-testid=stDialog] [role=dialog] {{ background:var(--bg) !important; color:var(--text) !important; }}
[data-testid=stDialog] [role=dialog] * {{ color:var(--text); }}
[data-testid=stButtonGroup] [role=radiogroup], [data-testid=stButtonGroup] [role=group] {{ flex-wrap:wrap !important; overflow:visible !important; }}
iframe {{ border-radius:var(--r); border:1.5px solid var(--border) !important; background:var(--panel); }}
.stDialog {{ padding-top:10px !important; }}
.stDialog > div {{ margin-top:0 !important; }}
.stDialog [role=dialog] h2, .stDialog [role=dialog] [data-testid=stHeading] {{ font-size:1rem !important; margin:0 !important; padding:0 !important; }}
.stDialog [role=dialog] {{ padding-top:.4rem !important; }}
[data-testid=stBottom], [data-testid=stBottom] > div, [data-testid=stBottomBlockContainer] {{ background:transparent !important; }}
[data-testid=stChatInput] {{ border:2px solid var(--accent) !important; border-radius:var(--r) !important; background:var(--card) !important; }}
[data-testid=stChatInput] textarea {{ font-size:{1.1*scale}rem !important; color:var(--text) !important; }}
[data-testid=stChatMessage] {{ background:transparent !important; }}
/* ---------- professional agent layout ---------- */
.block-container, [data-testid=stMainBlockContainer] {{ max-width:1600px; padding-left:2rem !important; padding-right:2rem !important; }}
.topbar {{ display:flex; justify-content:space-between; align-items:center; gap:1rem; flex-wrap:wrap;
        padding:.7rem 1rem; margin:0 0 1.1rem; border:1px solid var(--border); border-radius:14px; background:var(--panel); }}
.topbar .brand {{ display:flex; gap:.7rem; align-items:center; color:var(--accent); }}
.topbar .brand b {{ display:block; color:var(--text); font-size:1.15rem; font-weight:700 !important; letter-spacing:-.01em; }}
.topbar .brand small {{ display:block; color:var(--muted); font-size:.8rem; }}
.chips {{ display:flex; gap:.45rem; flex-wrap:wrap; }}
.chip {{ display:inline-flex; align-items:center; gap:.4rem; padding:.28rem .7rem; border-radius:999px; font-size:.8rem;
        border:1px solid var(--border); background:var(--card); color:var(--muted) !important; white-space:nowrap; }}
.chip.ok {{ color:var(--ok) !important; border-color:color-mix(in srgb, var(--ok) 45%, transparent); }}
.chip.bad, .chip.off {{ color:var(--warn) !important; border-color:color-mix(in srgb, var(--warn) 45%, transparent); }}
.chip.on {{ color:var(--text) !important; }}
.led {{ width:8px; height:8px; border-radius:50%; background:var(--ok); box-shadow:0 0 0 3px color-mix(in srgb, var(--ok) 25%, transparent);
        animation:pulse 2s ease-in-out infinite; }}
.chip.off .led {{ background:var(--warn); animation:none; }}
@keyframes pulse {{ 50% {{ box-shadow:0 0 0 6px color-mix(in srgb, var(--ok) 0%, transparent); }} }}
.hero {{ padding:1.6rem 1.7rem; border:1px solid var(--border); border-radius:16px; margin-bottom:.8rem;
        background:var(--panel); box-shadow:0 1px 2px rgba(0,0,0,.12); }}
.hero h2 {{ margin:0 0 .4rem; font-size:1.65rem !important; font-weight:700 !important; letter-spacing:-.02em; }}
.hero p {{ color:var(--muted) !important; margin:0 0 1rem; max-width:46rem; }}
.caps {{ display:flex; flex-wrap:wrap; gap:.45rem; }}
.caps span {{ display:inline-flex; gap:.35rem; align-items:center; font-size:.8rem; padding:.25rem .65rem; border-radius:8px;
        background:var(--card); border:1px solid var(--border); color:var(--text); }}
[data-testid=stChatMessage] {{ padding:.9rem 1rem !important; border-radius:14px !important; margin-bottom:.4rem; }}
[data-testid=stChatMessage]:has([data-testid=stChatMessageAvatarUser]) {{ background:var(--panel) !important; border:1px solid var(--border); }}
[data-testid=stChatMessageAvatarAssistant] {{ background:var(--accent) !important; color:var(--onacc) !important; }}
[data-testid=stChatMessageAvatarUser] {{ background:var(--border) !important; color:var(--text) !important; }}
.runbar {{ display:flex; flex-wrap:wrap; gap:.2rem; margin:.1rem 0 .3rem; }}
.pill {{ font-size:.76rem !important; padding:.1rem .6rem !important; border-width:1px !important; color:var(--muted); }}
.card {{ border-width:1px !important; padding:1rem 1.15rem !important; }}
.card.answer {{ border-left:3px solid var(--accent) !important; }}
.card .body {{ font-size:1.02rem !important; line-height:1.7 !important; }}
.card h4 {{ font-size:1.02rem !important; }}
.srch {{ display:flex; gap:.4rem; align-items:center; color:var(--muted); font-size:.82rem; margin:.2rem 0 .35rem; }}
.st-key-inspector {{ background:var(--panel) !important; border-radius:16px !important; }}
.insp-h {{ display:flex; gap:.45rem; align-items:center; font-weight:700 !important; font-size:.78rem; text-transform:uppercase;
        letter-spacing:.08em; color:var(--muted) !important; margin:.2rem 0 .5rem; }}
.insp-h * {{ color:var(--muted) !important; }}
.insp-q {{ font-size:.95rem; margin:-.1rem 0 .7rem; color:var(--text); }}
.insp-doc {{ font-size:.9rem; margin-bottom:.4rem; }}
.quote {{ font-size:.85rem; color:var(--muted) !important; border-left:2px solid var(--border); padding:.2rem 0 .2rem .7rem; margin:.3rem 0 .6rem; }}
.trace {{ position:relative; margin:0 0 1.1rem; }}
.tstep {{ display:flex; gap:.7rem; position:relative; padding-bottom:.75rem; animation:fadein .3s ease both; }}
.tstep:not(:last-child)::before {{ content:""; position:absolute; left:13px; top:28px; bottom:0; width:1px; background:var(--border); }}
.tdot {{ flex:0 0 27px; height:27px; border-radius:50%; display:grid; place-items:center; border:1px solid var(--border); background:var(--card); }}
.tstep.ok .tdot {{ color:var(--ok); border-color:color-mix(in srgb, var(--ok) 45%, transparent); }}
.tstep.bad .tdot {{ color:var(--warn); border-color:color-mix(in srgb, var(--warn) 45%, transparent); }}
.tstep.acc .tdot {{ color:var(--accent); border-color:color-mix(in srgb, var(--accent) 45%, transparent); }}
.tbody {{ min-width:0; flex:1; }}
.thead {{ display:flex; justify-content:space-between; gap:.5rem; font-size:.9rem; }}
.thead b {{ font-weight:600 !important; }}
.ms {{ font-family:ui-monospace, Consolas, monospace !important; font-size:.75rem; color:var(--muted) !important; }}
.tbody p {{ margin:.1rem 0 0 !important; font-size:.82rem !important; line-height:1.45 !important; color:var(--muted) !important; }}
[data-testid=stChatInput] {{ border:1px solid var(--border) !important; border-radius:16px !important; box-shadow:0 10px 30px -18px rgba(0,0,0,.6); }}
[data-testid=stChatInput]:focus-within {{ border-color:var(--accent) !important; }}
[data-testid=stChatInput] textarea {{ font-size:1rem !important; }}
[data-testid=stChatInput] > div {{ background:var(--card) !important; }}
.stButton button {{ border-width:1px !important; }}
.stButton button:hover {{ transform:none !important; }}
[data-testid=stExpander] details {{ border-width:1px !important; }}
[data-testid=stStatusWidget], [data-testid=stExpander]:has([data-testid=stStatusContainer]) details {{ border-color:var(--accent) !important; }}
[data-testid=stHorizontalBlock]:has(> [data-testid=stColumn] .st-key-inspector) {{ align-items:flex-start !important; }}
[data-testid=stColumn]:has(.st-key-inspector) {{ position:sticky; top:1rem; align-self:flex-start; z-index:5; }}
.st-key-inspector {{ max-height:calc(100vh - 7.5rem) !important; }}
.juris {{ background:var(--card) !important; border:1px solid var(--border) !important; border-left:3px solid var(--jurbd) !important; }}
.juris h4, .juris p, .juris b, .juris * {{ color:var(--text) !important; }}
.juris h4 .lu {{ color:var(--jurbd) !important; }}
/* ---------- background: flowing grey-blue gradient. Transform-only animations on fixed layers keep scrolling smooth ---------- */
.stApp::before {{ content:""; position:fixed; inset:-30%; z-index:-2; pointer-events:none;
        background:linear-gradient(120deg, {t.get('g', t['bg'] + ', ' + t['bg'])});
        animation:drift 24s ease-in-out infinite alternate; will-change:transform; }}
.stApp::after {{ content:""; position:fixed; inset:-20%; z-index:-1; pointer-events:none; opacity:{t.get('bo', '.55')};
        background:
          radial-gradient(28% 34% at 22% 30%, {t.get('b1', 'rgba(96,130,180,.55)')}, transparent 70%),
          radial-gradient(30% 36% at 78% 26%, {t.get('b2', 'rgba(70,110,140,.50)')}, transparent 70%),
          radial-gradient(34% 40% at 60% 78%, {t.get('b3', 'rgba(120,140,170,.45)')}, transparent 70%),
          radial-gradient(26% 30% at 18% 82%, {t.get('b4', 'rgba(60,90,130,.50)')}, transparent 70%);
        animation:flow 18s ease-in-out infinite alternate; will-change:transform; }}
@keyframes drift {{ 0% {{ transform:translate3d(-4%,-3%,0) rotate(-6deg) scale(1.05); }}
        50% {{ transform:translate3d(5%,4%,0) rotate(10deg) scale(1.15); }}
        100% {{ transform:translate3d(-3%,6%,0) rotate(-12deg) scale(1.08); }} }}
@keyframes flow {{ 0% {{ transform:translate3d(-8%,-6%,0) rotate(0deg) scale(1); }}
        33% {{ transform:translate3d(9%,-4%,0) rotate(25deg) scale(1.12); }}
        66% {{ transform:translate3d(4%,9%,0) rotate(-20deg) scale(.95); }}
        100% {{ transform:translate3d(-9%,5%,0) rotate(35deg) scale(1.1); }} }}
[data-testid=stAppViewContainer], [data-testid=stMain], [data-testid=stHeader], .main {{ background:transparent !important; }}
html, body, [data-testid=stMain], [data-testid=stAppViewContainer], [data-testid=stMainBlockContainer], .st-key-inspector > div {{
        scroll-behavior:smooth; -webkit-overflow-scrolling:touch; overscroll-behavior:contain; }}
[data-testid=stBottom] > div {{ background:linear-gradient(to top, color-mix(in srgb, var(--bg) 92%, transparent) 55%, transparent) !important; }}
.topbar, .hero, .st-key-inspector, [data-testid=stChatMessage]:has([data-testid=stChatMessageAvatarUser]) {{
        background:color-mix(in srgb, var(--panel) 72%, transparent) !important; }}
.card {{ box-shadow:0 1px 2px rgba(0,0,0,.10); }}
.tstep, .card {{ animation-duration:.2s !important; }}
.led {{ animation:none !important; }}
/* ================= FIELDBOOK identity: expedition instrument panel ================= */
:root {{ --sig:{t.get('sig', '#ff7a3d')}; --ice:{t.get('ice', '#8fd3ff')}; --mono:ui-monospace, 'Cascadia Mono', Consolas, monospace; }}
.stApp::after {{ background:
          repeating-radial-gradient(circle at 28% 38%, transparent 0 34px, {t.get('topo', 'rgba(170,200,235,.07)')} 34px 35px),
          repeating-radial-gradient(circle at 76% 72%, transparent 0 46px, {t.get('topo', 'rgba(170,200,235,.07)')} 46px 47px),
          radial-gradient(30% 36% at 78% 26%, {t.get('b2', 'rgba(70,110,140,.50)')}, transparent 70%),
          radial-gradient(34% 40% at 30% 80%, {t.get('b1', 'rgba(96,130,180,.55)')}, transparent 70%) !important; }}
/* top bar: masthead + gauges */
.topbar {{ border:0 !important; border-top:3px solid var(--sig) !important; border-radius:4px !important; padding:.75rem 1.1rem !important;
        box-shadow:0 18px 40px -30px rgba(0,0,0,.8); }}
.topbar .brand .mark {{ width:42px; height:42px; display:grid; place-items:center; background:var(--sig); color:#111 !important;
        border-radius:3px; }}
.topbar .brand .mark svg {{ color:#111 !important; }}
.topbar .brand b {{ font-size:1.35rem !important; letter-spacing:.18em !important; font-weight:700 !important; }}
.topbar .brand small {{ font-family:var(--mono) !important; font-size:.72rem !important; letter-spacing:.04em; }}
.gauges {{ display:flex; gap:0; flex-wrap:wrap; }}
.gauge {{ padding:.15rem .95rem; border-left:1px solid var(--border); min-width:5.5rem; }}
.gauge small {{ display:block; font-family:var(--mono) !important; font-size:.62rem !important; letter-spacing:.14em;
        text-transform:uppercase; color:var(--muted) !important; }}
.gauge b {{ display:flex; gap:.4rem; align-items:center; font-family:var(--mono) !important; font-size:.86rem !important;
        font-weight:600 !important; color:var(--text); white-space:nowrap; }}
.gauge.ok b {{ color:var(--ok) !important; }} .gauge.off b, .gauge.bad b {{ color:var(--warn) !important; }}
/* hero: field-journal masthead */
.hero {{ border:0 !important; border-left:4px solid var(--sig) !important; border-radius:4px !important; padding:1.8rem 2rem !important; }}
.hero .kicker {{ font-family:var(--mono) !important; font-size:.72rem; letter-spacing:.16em; text-transform:uppercase; color:var(--sig) !important; margin-bottom:.6rem; }}
.hero h2 {{ font-size:2.6rem !important; line-height:1.05 !important; letter-spacing:-.035em !important; margin-bottom:.8rem !important; }}
.hero h2 {{ color:var(--text) !important; }}
.hero h2 span {{ color:var(--ice) !important; }}
.stButton button p {{ text-align:left !important; width:100%; }}
.stButton button div {{ justify-content:flex-start !important; }}
.hero p {{ font-size:1rem !important; }}
.caps span {{ border-radius:3px !important; font-family:var(--mono) !important; font-size:.74rem !important; letter-spacing:.02em;
        background:transparent !important; }}
.caps em {{ font-style:normal; color:var(--sig) !important; margin-right:.45rem; font-weight:700; }}
.section-label, .srch {{ font-family:var(--mono) !important; font-size:.7rem !important; letter-spacing:.16em; text-transform:uppercase;
        color:var(--muted) !important; margin:.9rem 0 .45rem; }}
/* example tiles */
.stButton button {{ border-radius:4px !important; text-align:left; justify-content:flex-start;
        background:color-mix(in srgb, var(--card) 80%, transparent) !important; border:1px solid var(--border) !important;
        border-left:3px solid var(--border) !important; transition:border-color .15s, background .15s !important; }}
.stButton button:hover {{ border-left-color:var(--sig) !important; background:var(--card) !important; }}
.stButton button:hover p {{ color:var(--text) !important; }}
.stButton button[kind=primary], .stButton button[data-testid=stBaseButton-primary] {{ border-left-color:var(--sig) !important;
        background:color-mix(in srgb, var(--sig) 16%, var(--card)) !important; }}
.stButton button[kind=primary] p, .stButton button[data-testid=stBaseButton-primary] p {{ color:var(--text) !important; }}
/* chat as a field log, no avatars or bubbles */
[data-testid=stChatMessageAvatarUser], [data-testid=stChatMessageAvatarAssistant], [data-testid=stChatMessageAvatarCustom] {{ display:none !important; }}
[data-testid=stChatMessage] {{ padding:.2rem 0 !important; background:transparent !important; border:0 !important; gap:0 !important; }}
[data-testid=stChatMessage]:has([data-testid=stChatMessageAvatarUser]) {{ background:transparent !important; border:0 !important;
        margin-top:1.3rem; }}
.qlog small {{ display:block; font-family:var(--mono) !important; font-size:.7rem; letter-spacing:.14em; color:var(--sig) !important; }}
.qlog b {{ display:block; font-size:1.3rem !important; font-weight:700 !important; letter-spacing:-.015em; line-height:1.3; }}
.card {{ border-radius:4px !important; }}
.card.answer {{ border:0 !important; border-left:3px solid var(--ice) !important; background:color-mix(in srgb, var(--card) 90%, transparent) !important; }}
.card.answer .body {{ font-size:1.05rem !important; }}
sup.cite {{ background:transparent !important; color:var(--sig) !important; border:1px solid var(--sig); border-radius:2px !important;
        font-family:var(--mono) !important; padding:0 .28em !important; margin-left:.15em; }}
.pill {{ border-radius:2px !important; font-family:var(--mono) !important; font-size:.7rem !important; letter-spacing:.04em; }}
/* agent log */
.st-key-inspector {{ border-radius:4px !important; border-top:3px solid var(--ice) !important; }}
.insp-h {{ font-family:var(--mono) !important; letter-spacing:.18em !important; color:var(--ice) !important; }}
.tdot {{ border-radius:3px !important; font-family:var(--mono) !important; font-size:.7rem !important; font-weight:700; }}
.tstep:not(:last-child)::before {{ left:13px; }}
.thead b {{ text-transform:uppercase; font-size:.78rem !important; letter-spacing:.08em; }}
[data-testid=stChatInput] {{ border-radius:4px !important; border-top:2px solid var(--sig) !important; }}
section[data-testid=stSidebar] {{ border-right:1px solid var(--border); }}
{(".stApp::after { background:" +
   "radial-gradient(60% 18% at 30% 22%, " + t['b1'] + ", transparent 70%)," +
   "radial-gradient(55% 16% at 68% 16%, " + t['b2'] + ", transparent 72%)," +
   "radial-gradient(45% 14% at 52% 34%, " + t['b4'] + ", transparent 72%)," +
   "radial-gradient(40% 20% at 85% 70%, " + t['b3'] + ", transparent 70%)," +
   "radial-gradient(50% 22% at 12% 85%, " + t['b2'] + ", transparent 70%) !important;" +
   " filter:blur(28px) saturate(1.2); opacity:.95 !important; animation:aurora 16s ease-in-out infinite alternate !important; }" +
   "@keyframes aurora { 0% { transform:translate3d(-6%,0,0) skewX(-8deg) scaleY(1); }" +
   " 35% { transform:translate3d(4%,3%,0) skewX(10deg) scaleY(1.25); }" +
   " 70% { transform:translate3d(8%,-2%,0) skewX(-4deg) scaleY(.9); }" +
   " 100% { transform:translate3d(-3%,4%,0) skewX(12deg) scaleY(1.15); } }" +
   ".stApp::before { background:" +
   "radial-gradient(1.2px 1.2px at 12% 18%, rgba(255,255,255,.7), transparent)," +
   "radial-gradient(1px 1px at 72% 12%, rgba(255,255,255,.55), transparent)," +
   "radial-gradient(1.4px 1.4px at 44% 8%, rgba(255,255,255,.6), transparent)," +
   "radial-gradient(1px 1px at 88% 34%, rgba(255,255,255,.5), transparent)," +
   "radial-gradient(1px 1px at 26% 44%, rgba(255,255,255,.4), transparent)," +
   "radial-gradient(1.2px 1.2px at 60% 52%, rgba(255,255,255,.35), transparent)," +
   "linear-gradient(180deg, " + t['g'] + ") !important; background-size:auto !important; }" +
   ".hero h2 span, .topbar .brand b { background:linear-gradient(90deg,#3ee6c4,#8b5cf6 55%,#e0479e); -webkit-background-clip:text;" +
   " background-clip:text; color:transparent !important; }" +
   ".topbar .brand .mark { background:linear-gradient(135deg,#3ee6c4,#8b5cf6 60%,#e0479e) !important; }" +
   ".topbar, .hero { border-image:linear-gradient(90deg,#3ee6c4,#8b5cf6,#e0479e) 1 !important; }" +
   ".hero { border-left-width:4px !important; border-top:0 !important; }" +
   "[data-testid=stChatInput] { border-top:2px solid #8b5cf6 !important; box-shadow:0 0 40px -12px rgba(139,92,246,.55) !important; }" +
   "sup.cite { color:#ff7ac0 !important; border-color:#ff7ac0 !important; }" +
   ".card.answer { border-left-color:#8b5cf6 !important; box-shadow:inset 3px 0 0 #3ee6c4; }" +
   ".qlog small, .hero .kicker, .caps em { color:#3ee6c4 !important; }" +
   ".gauge b { color:#eef1ff; } .gauge.ok b { color:#5cf2a0 !important; }" +
   ".st-key-inspector { border-top:3px solid #8b5cf6 !important; }" +
   ".insp-h { color:#b794ff !important; }" +
   ".tstep.ok .tdot { color:#3ee6c4 !important; border-color:rgba(62,230,196,.5) !important; background:rgba(62,230,196,.08) !important; }" +
   ".stButton button:hover { border-left-color:#3ee6c4 !important; box-shadow:0 0 24px -14px #3ee6c4; }"
  ) if t.get('aurora') else ""}
/* document viewer + left tabs */
.doc-h {{ margin:.1rem 0 .7rem; }}
.doc-h small {{ display:block; font-family:var(--mono) !important; font-size:.68rem; letter-spacing:.16em; text-transform:uppercase; color:var(--ice) !important; }}
.doc-h b {{ display:block; font-size:1.3rem !important; font-weight:700 !important; letter-spacing:-.01em; line-height:1.25; margin:.15rem 0 .3rem; }}
.doc-h .pg {{ font-family:var(--mono) !important; font-size:.72rem; letter-spacing:.1em; color:var(--sig) !important; }}
.st-key-inspector [data-testid=stImage] img, .st-key-inspector img {{ border-radius:3px !important; background:#fff;
        box-shadow:0 0 0 1px rgba(255,255,255,.08), 0 24px 50px -20px rgba(0,0,0,.9), 0 0 60px -25px var(--ice) !important; }}
.shelf {{ display:grid; gap:.4rem; }}
.spine {{ padding:.55rem .75rem; border-left:3px solid var(--ice); background:color-mix(in srgb, var(--card) 70%, transparent); border-radius:3px; }}
.spine:nth-child(3n+2) {{ border-left-color:var(--sig); }} .spine:nth-child(3n) {{ border-left-color:#e0479e; }}
.spine b {{ display:block; font-size:.88rem !important; font-weight:600 !important; }}
.spine small {{ font-family:var(--mono) !important; font-size:.68rem; color:var(--muted) !important; }}
[data-testid=stTabs] [role=tablist] {{ gap:.3rem; border-bottom:0 !important; }}
[data-testid=stTabs] button[role=tab] {{ font-family:var(--mono) !important; text-transform:uppercase; letter-spacing:.14em; font-size:.75rem !important;
        padding:.55rem 1rem !important; color:var(--muted) !important; background:transparent !important; }}
[data-testid=stTabs] button[role=tab] p {{ font-family:var(--mono) !important; font-size:.75rem !important; letter-spacing:.14em; }}
[data-testid=stTabs] button[role=tab][aria-selected=true], [data-testid=stTabs] button[role=tab][aria-selected=true] p {{ color:var(--text) !important; }}
[data-baseweb=tab-highlight] {{ display:none !important; }}
[data-testid=stTabs] button[role=tab], [data-testid=stTabs] button[role=tab]:focus, [data-testid=stTabs] button[role=tab]:focus-visible {{
  outline:none !important; box-shadow:none !important; border:0 !important; background:transparent !important; }}
[data-testid=stTabs] [role=tablist] > div:not([data-testid=stTab]), [data-testid=stTabs] [role=tablist] > div:empty, [data-testid=stTab] div:empty {{ display:none !important; }}
[data-testid=stTab], [data-testid=stTab]:focus, [data-testid=stTab]:focus-visible {{ outline:none !important; box-shadow:none !important; border:0 !important; }}
[data-testid=stTab][aria-selected=true] {{ background:color-mix(in srgb, var(--text) 8%, transparent) !important; border-radius:999px !important; }}
[data-baseweb=tab-border] {{ display:none !important; }}
.stApp [data-testid=stTab] *:not([data-q1]):not([data-q2]):not([data-q3]) {{ font-family:var(--mono) !important; text-transform:uppercase;
        letter-spacing:.14em; font-size:.76rem !important; color:var(--muted) !important; }}
.stApp [data-testid=stTab][aria-selected=true] *:not([data-q1]):not([data-q2]):not([data-q3]) {{ color:var(--text) !important; font-weight:700 !important; }}
[data-testid=stTab] {{ padding:.55rem 1.1rem !important; margin-right:.3rem; }}
[data-baseweb=tab] {{ padding:.55rem 1.1rem !important; margin-right:.3rem; background:transparent !important; }}
[data-baseweb=tab] p, [data-baseweb=tab] div {{ font-family:var(--mono) !important; text-transform:uppercase; letter-spacing:.14em;
        font-size:.76rem !important; color:var(--muted) !important; }}
[data-baseweb=tab][aria-selected=true] p, [data-baseweb=tab][aria-selected=true] div {{ color:var(--text) !important; font-weight:700 !important; }}
{(
 ".stApp::before { background:radial-gradient(70% 60% at 15% 95%, rgba(124,58,237,.35), transparent 70%),"
 "radial-gradient(50% 40% at 90% 10%, rgba(219,39,119,.18), transparent 70%), linear-gradient(180deg," + t['g'] + ") !important;"
 " animation:none !important; inset:0 !important; }"
 ".stApp::after { inset:-10% -30% !important; opacity:1 !important; filter:blur(38px) !important;"
 " background:linear-gradient(162deg, transparent 38%, rgba(91,33,182,.0) 40%, rgba(124,58,237,.55) 46%,"
 " rgba(192,38,211,.8) 50%, rgba(244,114,182,.95) 53%, rgba(255,226,245,.85) 54.5%, rgba(244,114,182,.6) 56%,"
 " rgba(124,58,237,.25) 61%, transparent 68%) !important;"
 " animation:ribbon 11s ease-in-out infinite alternate !important; }"
 ".stApp:has([data-testid=stStatusWidget])::after { animation-duration:3.2s !important; }"
 ".stApp:has([data-testid=stStatusWidget])::before, .stApp:has([data-testid=stExpanderIconSpinner])::before { animation:pulsebg 2.4s ease-in-out infinite !important; }"
 "@keyframes pulsebg { 50% { filter:saturate(1.5) brightness(1.12); } }"
 ".stApp:not(:has([data-testid=stStatusWidget])):has(.card.answer)::after { animation-duration:20s !important; }"
 "@keyframes ribbon { 0% { transform:translate3d(-12%,10%,0) rotate(-8deg) scaleY(.9); }"
 " 35% { transform:translate3d(2%,-6%,0) rotate(6deg) scaleY(1.35); }"
 " 70% { transform:translate3d(10%,4%,0) rotate(-3deg) scaleY(1.1); }"
 " 100% { transform:translate3d(14%,-8%,0) rotate(9deg) scaleY(.85); } }"
 "[data-testid=stMainBlockContainer] { background:linear-gradient(180deg, rgba(18,14,30,.55), rgba(10,8,18,.42)) !important;"
 " border:1px solid rgba(255,255,255,.10); border-radius:28px; margin:1.1rem 1.4rem 6rem !important; width:auto !important;"
 " box-shadow:0 40px 120px -40px rgba(0,0,0,.9), inset 0 1px 0 rgba(255,255,255,.06); padding-top:1rem !important; }"
 ".topbar { border:1px solid rgba(255,255,255,.1) !important; border-image:none !important; border-radius:999px !important;"
 " background:rgba(255,255,255,.035) !important; padding:.45rem .6rem .45rem .8rem !important; }"
 ".topbar .brand .mark { width:34px; height:34px; border-radius:50% !important;"
 " background:conic-gradient(from 0deg,#a78bfa,#f472b6,#c084fc,#a78bfa) !important; }"
 ".topbar .brand b { font-size:1.05rem !important; letter-spacing:.02em !important; background:none !important; color:#fff !important; }"
 ".gauge { border-left:0 !important; background:rgba(255,255,255,.04); border:1px solid rgba(255,255,255,.08) !important;"
 " border-radius:999px; padding:.18rem .8rem !important; margin-left:.35rem; min-width:0 !important; }"
 ".gauge small { display:inline !important; margin-right:.35rem; } .gauge b { display:inline-flex !important; font-size:.78rem !important; }"
 ".dots { display:inline-flex; gap:6px; margin-right:.9rem; } .dots i { width:11px; height:11px; border-radius:50%; display:block; }"
 ".dots i:nth-child(1) { background:#ff5f57; } .dots i:nth-child(2) { background:#febc2e; } .dots i:nth-child(3) { background:#28c840; }"
 ".greet { text-align:center; padding:2.6rem 1rem 1rem; }"
 ".orb { width:120px; height:62px; margin:0 auto 1.2rem; position:relative; }"
 ".orb i { position:absolute; inset:0; border-radius:50%; border:9px solid transparent;"
 " background:conic-gradient(from var(--a,0deg), #a78bfa, #f472b6, #67e8f9, #c084fc, #a78bfa) border-box;"
 " -webkit-mask:linear-gradient(#000 0 0) padding-box, linear-gradient(#000 0 0); -webkit-mask-composite:xor; mask-composite:exclude;"
 " filter:drop-shadow(0 0 18px rgba(244,114,182,.55)); animation:orb 6s linear infinite; }"
 ".orb i:nth-child(1) { width:62px; } .orb i:nth-child(2) { left:58px; width:62px; animation-direction:reverse; }"
 "@keyframes orb { to { transform:rotate(360deg); } }"
 ".greet h1 { font-size:2.3rem !important; font-weight:500 !important; margin:0 !important; letter-spacing:-.02em; color:#fff !important; }"
 ".greet h1 b { font-weight:700 !important; }"
 ".greet h3 { font-size:2rem !important; font-weight:400 !important; margin:.1rem 0 .8rem !important; color:#b9b3d6 !important; }"
 ".greet p { color:var(--muted) !important; max-width:38rem; margin:0 auto !important; font-size:.95rem !important; }"
 "[class*=st-key-chips] [data-testid=stButtonGroup] > div, [class*=st-key-chips] [data-testid=stButtonGroup] { display:flex !important; justify-content:center !important; flex-wrap:wrap; gap:.45rem; }"
 "[class*=st-key-chips] button { border-radius:999px !important; background:rgba(255,255,255,.05) !important;"
 " border:1px solid rgba(255,255,255,.14) !important; padding:.38rem 1rem !important; }"
 "[class*=st-key-chips] button:hover { border-color:#f472b6 !important; background:rgba(244,114,182,.1) !important; box-shadow:0 0 22px -8px #f472b6; }"
 "[class*=st-key-chips] button p { font-size:.84rem !important; color:#ece8ff !important; }"
 "[data-testid=stPills] [data-testid=stButtonGroup], [data-testid=stPills] div[role=radiogroup], [data-testid=stPills] > div { justify-content:center !important; }"
 "[data-testid=stPills] button { border-radius:999px !important; background:rgba(255,255,255,.04) !important;"
 " border:1px solid rgba(255,255,255,.12) !important; padding:.35rem .9rem !important; }"
 "[data-testid=stPills] button:hover { border-color:#f472b6 !important; background:rgba(244,114,182,.08) !important; }"
 "[data-testid=stPills] button p { font-size:.82rem !important; color:#e9e5ff !important; }"
 ".rail { padding:.4rem .2rem; } .rail .rh { font-family:var(--mono) !important; font-size:.66rem; letter-spacing:.16em;"
 " text-transform:uppercase; color:var(--muted) !important; margin:.9rem 0 .35rem .3rem; }"
 ".st-key-rail .stButton button { border:0 !important; border-left:0 !important; background:transparent !important; padding:.32rem .5rem !important;"
 " border-radius:10px !important; min-height:0 !important; }"
 ".st-key-rail .stButton button p { font-size:.82rem !important; color:#d9d4f2 !important; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }"
 ".st-key-rail .stButton button:hover, .st-key-rail .stButton button[kind=primary] { background:rgba(255,255,255,.06) !important; box-shadow:none !important; }"
 ".icons { display:flex; flex-direction:column; gap:.55rem; align-items:center; padding:.6rem 0; }"
 ".icons span { width:38px; height:38px; display:grid; place-items:center; border-radius:50%; color:#d9d4f2 !important;"
 " border:1px solid rgba(255,255,255,.1); background:rgba(255,255,255,.04); }"
 ".icons span.on { background:radial-gradient(circle at 30% 30%, rgba(244,114,182,.5), rgba(124,58,237,.35)); border-color:rgba(244,114,182,.5); }"
 ".st-key-inspector { background:rgba(255,255,255,.03) !important; border:1px solid rgba(255,255,255,.09) !important; border-radius:20px !important; }"
 ".card.answer { border-left:0 !important; box-shadow:none !important; background:rgba(255,255,255,.035) !important;"
 " border:1px solid rgba(255,255,255,.08) !important; border-radius:16px !important; }"
 "sup.cite { color:#f9a8d4 !important; border-color:rgba(249,168,212,.6) !important; border-radius:6px !important; }"
 ".qlog small, .doc-h small, .insp-h { color:#c4b5fd !important; } .doc-h .pg { color:#f9a8d4 !important; }"
 "[data-testid=stChatInput] { border-radius:999px !important; border:1px solid rgba(255,255,255,.14) !important; border-top:1px solid rgba(255,255,255,.14) !important;"
 " background:rgba(20,16,32,.9) !important; box-shadow:0 0 60px -18px rgba(244,114,182,.55) !important; }"
 "[data-testid=stChatInput] > div { background:transparent !important; }"
 "[data-testid=stChatInput] *, [data-testid=stChatInput] *:focus, [data-testid=stChatInput] *:focus-within { border-color:transparent !important;"
 " outline:none !important; box-shadow:none !important; }"
 "[data-testid=stChatInput] div { border-width:0 !important; border-radius:999px !important; }"
 "[data-testid=stChatInput]:focus-within { border-color:rgba(244,114,182,.55) !important; }"
 ".stButton button { border-radius:12px !important; }"
 "section[data-testid=stSidebar] { background:rgba(12,10,20,.85) !important; }"
 ".fblogo { position:relative; display:inline-block; flex:none; border-radius:24%; overflow:hidden; margin-right:.15rem;"
 " box-shadow:0 0 0 1px rgba(255,255,255,.12), 0 6px 22px -6px rgba(96,165,250,.7); animation:logoglow 4.5s ease-in-out infinite; }"
 ".fblogo img { width:100%; height:100%; display:block; animation:logobob 6s ease-in-out infinite; }"
 ".fblogo .tw { position:absolute; left:50%; top:19%; transform:translate(-50%,-50%) scale(.6); font-style:normal; color:#fff;"
 " font-size:46%; line-height:1; text-shadow:0 0 6px #fff, 0 0 14px #93c5fd; animation:twinkle 2.6s ease-in-out infinite; pointer-events:none; }"
 ".fblogo .sheen { position:absolute; inset:-40%; background:linear-gradient(115deg, transparent 42%, rgba(255,255,255,.38) 50%, transparent 58%);"
 " transform:translateX(-120%); animation:sheen 5.5s ease-in-out infinite; pointer-events:none; }"
 "@keyframes twinkle { 0%,100% { opacity:.25; transform:translate(-50%,-50%) scale(.55) rotate(0deg); }"
 " 45% { opacity:1; transform:translate(-50%,-50%) scale(1.25) rotate(45deg); } 60% { opacity:.8; transform:translate(-50%,-50%) scale(.9) rotate(60deg); } }"
 "@keyframes sheen { 0%,55% { transform:translateX(-120%); } 85%,100% { transform:translateX(120%); } }"
 "@keyframes logoglow { 50% { box-shadow:0 0 0 1px rgba(255,255,255,.18), 0 8px 30px -4px rgba(147,197,253,.95); } }"
 "@keyframes logobob { 50% { transform:scale(1.04); } }"
 "@media (prefers-reduced-motion: reduce) { .fblogo, .fblogo * { animation:none !important; } }"

 ".codeview { background:#0d0b16; border:1px solid rgba(255,255,255,.1); border-radius:14px; padding:.6rem 0; max-height:520px;"
 " overflow:auto; font-family:var(--mono) !important; font-size:.8rem; line-height:1.55; }"
 ".codeview .cl { display:flex; gap:.9rem; padding:0 .9rem; white-space:pre; color:#e6e1ff; }"
 ".codeview .cl i { font-style:normal; color:#6f6890; min-width:2.2rem; text-align:right; user-select:none; }"
 ".codeview .cl code { background:none !important; color:inherit !important; padding:0 !important; font-size:inherit !important; }"
 ".stApp .codeview .cl *:not([data-q1]):not([data-q2]):not([data-q3]), .stApp .codeview .cl:not([data-q1]) { font-family:ui-monospace, 'Cascadia Mono', Consolas, monospace !important; font-size:.78rem !important; }"
 ".codeview .cl.hit { background:rgba(244,114,182,.13); box-shadow:inset 3px 0 0 #f472b6; }"
 ".st-key-railicons { display:flex; flex-direction:column; align-items:center; gap:.5rem; }"
 ".st-key-railicons .stButton button { width:42px !important; height:42px !important; min-height:0 !important; padding:0 !important;"
 " border-radius:50% !important; background:rgba(255,255,255,.05) !important; border:1px solid rgba(255,255,255,.12) !important; }"
 ".st-key-railicons .stButton button:hover { background:radial-gradient(circle at 30% 30%, rgba(244,114,182,.5), rgba(124,58,237,.35)) !important;"
 " border-color:rgba(244,114,182,.6) !important; }"
 ".st-key-railicons .stButton button p { font-size:1rem !important; }"
 ".greet h1 { font-size:clamp(1.35rem, 2.1vw, 2.3rem) !important; white-space:normal; }"
 ".greet h3 { font-size:clamp(1.1rem, 1.7vw, 2rem) !important; }"
 ".greet { padding:1.6rem .5rem .6rem !important; } .orb { transform:scale(.85); margin-bottom:.6rem !important; }"
 ".stApp:has(section[data-testid=stSidebar][data-collapsed=false]) [data-testid=stColumn]:has(.st-key-rail) { display:none !important; }"
 "@media (max-width:1150px) { [data-testid=stColumn]:has(.st-key-rail) { display:none !important; } }"

 "[data-testid=stBottomBlockContainer] { max-width:880px !important; margin:0 auto !important; }"
 "html, body, [data-testid=stAppViewContainer], [data-testid=stMain] { overflow:hidden !important; height:100vh; }"
 "[data-testid=stMainBlockContainer] { margin:.7rem 1.2rem 0 !important; padding-top:.8rem !important; padding-bottom:0 !important;"
 " height:calc(100vh - 118px) !important; overflow:hidden !important; }"
 ".st-key-convo { height:calc(100vh - 372px) !important; min-height:260px !important; flex:none !important; max-height:none !important;"
 " overflow-y:auto !important; overflow-x:hidden; scroll-behavior:smooth; overscroll-behavior:contain;"
 " padding:0 .6rem 2.4rem .2rem; scrollbar-width:thin; scrollbar-color:rgba(255,255,255,.18) transparent;"
 " -webkit-mask-image:linear-gradient(180deg, transparent 0, #000 18px, #000 calc(100% - 26px), transparent 100%);"
 " mask-image:linear-gradient(180deg, transparent 0, #000 18px, #000 calc(100% - 26px), transparent 100%); }"
 ".st-key-convo::-webkit-scrollbar { width:7px; } .st-key-convo::-webkit-scrollbar-thumb { background:rgba(255,255,255,.16); border-radius:9px; }"
 "div:has(> .st-key-inspector), div:has(> .st-key-convo) { height:auto !important; min-height:0 !important; }"
 ".st-key-inspector { flex:none !important; height:calc(100vh - 262px) !important; min-height:300px !important; max-height:none !important; overflow-y:auto !important; scroll-behavior:smooth; }"
 ".st-key-rail { height:calc(100vh - 262px); overflow-y:auto; scrollbar-width:none; }"
 ".st-key-tools { gap:.5rem !important; justify-content:center; padding-top:.35rem; }"
 ".st-key-tools [data-testid=stPopover] button { border-radius:999px !important; background:rgba(255,255,255,.05) !important;"
 " border:1px solid rgba(255,255,255,.12) !important; padding:.25rem .9rem !important; min-height:0 !important; }"
 ".st-key-tools [data-testid=stPopover] button p { font-size:.8rem !important; }"
 "[data-testid=stAppScrollToBottomContainer] { overflow:hidden !important; }"
 "[data-testid=stBottom] { height:84px; } [data-testid=stBottom] > div { padding-top:.6rem !important; }"
 "[data-testid=stChatMessage] { animation:fadein .35s ease both; }"
 ".card.webans { border:1px solid rgba(56,189,248,.45) !important; background:linear-gradient(135deg, rgba(56,189,248,.10), rgba(124,58,237,.08)) !important; }"
 ".card.webans h4 { color:#7dd3fc !important; } .webnote { font-size:.78rem; opacity:.75; margin-top:.6rem; }"
 ".weblink { display:inline-block; margin:.2rem .4rem .2rem 0; padding:.25rem .7rem; border-radius:999px; font-size:.8rem;"
 " border:1px solid rgba(56,189,248,.4); color:#7dd3fc !important; text-decoration:none; }"
 "[data-testid=stBottom] > div { background:linear-gradient(180deg, transparent, " + t['bg'] + " 38%) !important; padding-top:1.6rem; }"
 ".greet { padding-top:.8rem !important; } .greet h3 { margin-bottom:.5rem !important; }"
) if t.get('nebula') else ""}
{(
 "[data-testid=stMainBlockContainer] { background:linear-gradient(180deg, rgba(255,255,255,.78), rgba(255,255,255,.62)) !important;"
 " border-color:rgba(124,58,237,.14) !important; box-shadow:0 40px 120px -50px rgba(124,58,237,.35), inset 0 1px 0 #fff !important; }"
 ".stApp::after { filter:blur(44px) !important; opacity:.85 !important; }"
 ".topbar, .gauge, [data-testid=stPills] button, [class*=st-key-chips] button, .icons span, .st-key-inspector, .card.answer {"
 " background:rgba(255,255,255,.7) !important; border-color:rgba(124,58,237,.16) !important; }"
 ".topbar .brand b, .greet h1 { color:#1b1530 !important; } .greet h3 { color:#5d5677 !important; }"
 "[class*=st-key-chips] button p, [data-testid=stPills] button p, .st-key-rail .stButton button p, .icons span { color:#2b2347 !important; }"
 ".st-key-rail .stButton button:hover, .st-key-rail .stButton button[kind=primary] { background:rgba(124,58,237,.08) !important; }"
 "[data-testid=stChatInput] { background:rgba(255,255,255,.92) !important; border-color:rgba(124,58,237,.25) !important;"
 " box-shadow:0 0 60px -18px rgba(219,39,119,.45) !important; }"
 "[data-testid=stChatInput] textarea { color:#1b1530 !important; }"
 "sup.cite { color:#be185d !important; border-color:rgba(190,24,93,.45) !important; }"
 ".qlog small, .doc-h small, .insp-h { color:#7c3aed !important; } .doc-h .pg { color:#db2777 !important; }"
 "section[data-testid=stSidebar] { background:rgba(255,255,255,.88) !important; }"
 ".st-key-railicons .stButton button { background:rgba(255,255,255,.8) !important; border-color:rgba(124,58,237,.18) !important; }"
) if t.get('light') else ""}
#dimmer {{ position:fixed; inset:0; background:#000; opacity:{dim}; pointer-events:none; z-index:999999; }}
</style><div id="dimmer"></div>""", unsafe_allow_html=True)


# Hold-to-confirm: buttons whose label starts with "Hold to" only fire after a 1.2 s press.
HOLD_JS = """<script>
const P = window.parent, D = P.document;
if (!P.__fbHold) { P.__fbHold = true;
  const arm = b => { if (b.__fb) return; b.__fb = true; let t = null;
    b.addEventListener('click', e => { if (!b.dataset.ok) { e.stopPropagation(); e.preventDefault(); } else { delete b.dataset.ok; } }, true);
    const start = () => { b.classList.add('hold-arm'); t = setTimeout(() => { b.classList.remove('hold-arm'); b.dataset.ok = 1; b.click(); }, 1200); };
    const stop = () => { clearTimeout(t); b.classList.remove('hold-arm'); };
    b.addEventListener('pointerdown', start); ['pointerup','pointerleave','pointercancel'].forEach(ev => b.addEventListener(ev, stop)); };
  const scan = () => D.querySelectorAll('button').forEach(b => { if (b.innerText.trim().startsWith('Hold to')) arm(b); });
  new P.MutationObserver(scan).observe(D.body, {childList:true, subtree:true}); scan(); }
</script>"""


@st.cache_data(ttl=15)
def online() -> bool:
    try:
        socket.create_connection(("1.1.1.1", 53), timeout=1.5).close()
        return True
    except OSError:
        return False


def loc(doc: str, page) -> str:
    """'p.5' for a PDF page, 'line 41' for a code or text file."""
    return f"line {page}" if "." in doc and os.path.splitext(doc)[1].lower() not in ("", ".pdf") and fb.doc_file(doc) \
        and fb.is_text_file(fb.doc_file(doc)) else f"p.{page}"


def upload_pdfs(ups) -> None:
    """Saves and indexes uploaded PDFs right away; the chat then offers questions written from each one."""
    for u in ups:
        with st.spinner(f"Reading and indexing {u.name}…"):
            try:
                path, msg = fb.add_pdf(u.name, u.getvalue())
                SS.setdefault("notices", []).append(msg)
                if "passages indexed" in msg:
                    SS.setdefault("new_docs", []).append(fb._label(os.path.basename(path)))
            except Exception as e:  # noqa: BLE001
                SS.setdefault("notices", []).append(f"Could not add {u.name}: {e}")
    SS.up_n = SS.get("up_n", 0) + 1
    st.rerun()


# ---------------------------------------------------------------- sidebar
with st.sidebar:
    st.markdown(f"<div style='font-size:1.25rem;font-weight:700;display:flex;gap:.5rem;align-items:center;margin-bottom:.4rem'>{logo_html(30)} Fieldbook</div>"
, unsafe_allow_html=True)
    st.caption("Workspace settings")

    st.radio("Theme", list(THEMES), key="theme", horizontal=True)
    with st.expander("Display"):
        big = st.toggle("Large text", value=False)
        dim = st.slider("Dimmer (dark tents)", 0, 70, 0, 5, format="%d%%") / 100
    SS.setdefault("safety_on", True)
    safety = st.toggle("Safety first", key="safety_on", help="Puts warnings in a red box at the top of the answer.")
    import config as _cfg
    import agent
    agent.WEB_ON = st.toggle("Use the web when online", value=_cfg.ONLINE_AGENT, key="web_on",
                             help="Hybrid mode. Online: questions the library doesn't cover are looked up on the web and "
                                  "labelled as web answers. Offline: documents only. Switches by itself.")
    LANGS = {"Same as my question": None, "English (US · UK · Australia · India)": "English",
             "Español (Argentina · Chile)": "Spanish", "Русский (Russia)": "Russian", "中文 普通话 (China)": "Chinese",
             "Français (France)": "French", "Italiano (Italy)": "Italian",
             ("हिन्दी (India)" if "Hindi" not in agent.EXPERIMENTAL else "हिन्दी (India) · English for now"): "Hindi"}
    answer_lang = LANGS[st.selectbox("Answer language", list(LANGS), key="answer_lang",
                                     help="Ask in any of these languages. 'Same as my question' replies in the language you typed.")]
    if answer_lang in agent.EXPERIMENTAL:
        st.caption(f"{answer_lang} answers need the optional language model (`ollama pull gemma3:4b`, about 3 GB), which "
                   "isn't installed yet. Until then you can ask in Hindi, and answers come back in English.")

    with st.expander("Model"):
        model = st.selectbox("Model", fb.MODELS)

    docs = fb.loaded_docs()
    with st.expander(f"Library ({len(docs)} document{'' if len(docs) == 1 else 's'})", expanded=False):
        if not docs:
            st.caption("No PDFs in library/ yet.")
        st.markdown("".join(f"<div class='docrow'>{icon('file-text', 14)} <span>{html.escape(d['label']).replace('_', '_<wbr>')}</span>"
                            f"<small>{html.escape(d['tag'])} · {d['pages']} p</small></div>" for d in docs),
                    unsafe_allow_html=True)
    with st.expander("Add files to the library", expanded=not docs):
        st.caption("Drop PDFs, code (.c, .h, .py…) or text files (.txt, .md) here, or copy them into the library "
                   "folder: Fieldbook indexes new files by itself.")
        ups = st.file_uploader("PDF, code or text files", type=fb.UPLOAD_TYPES, accept_multiple_files=True,
                               key=f"up{SS.get('up_n', 0)}", label_visibility="collapsed")
        if ups:
            upload_pdfs(ups)
        if st.button("Check source links for updates", width="stretch",
                     help="Needs a connection. Downloads any PDF whose source has changed and re-indexes it."):
            SS.force_sync = True
        if st.button("Check the library folder now", width="stretch"):
            with st.spinner("Looking for new PDFs…"):
                ok, out = fb.reindex()
            (st.success if ok else st.warning)(out)
    if docs:
        with st.expander("Remove a document"):
            st.caption("Press and hold for 1.2 s. The PDF moves to library/_removed/ and leaves the index.")
            for i, d in enumerate(docs):
                if st.button(f"Hold to remove {d['label']}", key=f"rm{i}", width="stretch"):
                    dest = fb.remove_doc(d["file"])
                    st.toast(f"Moved to {os.path.relpath(dest, HERE)}")
                    st.rerun()

T = THEMES[SS.theme]
inject_css(T, big, dim)
try:
    st.html(HOLD_JS, unsafe_allow_javascript=True)
except TypeError:  # older Streamlit
    import streamlit.components.v1 as components
    components.html(HOLD_JS, height=0)

# ---------------------------------------------------------------- chat agent (main area)
import agent  # noqa: E402  conversation layer: greetings, follow-ups, typos, Hindi/Tamil, cache

SS.setdefault("chat", [])          # turns: {"role": "user", "text", "searched"} / {"role": "assistant", "res"}
SS.setdefault("open_src", {})      # (turn, source) -> page offset, for the page viewer

# New PDFs in library/ are picked up by themselves (checked every 20 s while the app is in use).
if not fb.fake_mode() and time.time() - SS.get("last_sync", 0) > 20:
    SS.last_sync = time.time()
    try:
        for label, n in fb.sync_library():
            SS.setdefault("notices", []).append(
                f"New document indexed: {label} ({n} passages)." if n else f"{label} has no text layer, so it cannot be searched.")
            if n:
                SS.setdefault("new_docs", []).append(label)
    except Exception as e:  # noqa: BLE001
        SS.setdefault("notices", []).append(f"Could not index new PDFs: {e}")
for note in SS.pop("notices", []):
    st.toast(note)
for label in SS.pop("new_docs", []):      # a file just arrived: offer questions written from it
    SS.focus = label                        # "this file" now means this one
    f_path = fb.doc_file(label) or ""
    if fb.is_text_file(f_path):
        kind = "code" if agent._is_code_doc(label) else "text file"
        qs = ([f"Explain {label}", f"Are there any bugs in {label}?", f"What are the main functions in {label}?"]
              if kind == "code" else [f"Summarise {label}", f"What are the key points of {label}?"])
    else:
        with st.spinner(f"Reading {label} and writing questions it can answer…"):
            try:
                qs = [f"Summarise {label}"] + agent.questions_for(label, model=model)
            except Exception:  # noqa: BLE001
                qs = [f"Summarise {label}"]
    n = sum(1 for d in fb.loaded_docs() if d["label"] == label)
    SS.chat.append({"role": "assistant", "res": {"kind": "chat", "suggest": qs, "doc": label,
        "text": (f"**{label}** is now in the library and searchable. "
                 + ("Here are questions it can answer, each from the page shown. Tap one, or ask your own:"
                    if qs else "Ask me anything about it."))}})

if DEMO:  # slider only in demo runs: $env:FIELDBOOK_DEMO="1"
    with st.sidebar:
        threshold = st.slider("Refusal gate", 0.0, 1.0, float(fb.DEFAULT_THRESHOLD), 0.05, key="gate",
                              help="Below this best-passage score Fieldbook refuses instead of guessing.")
else:
    threshold = float(fb.DEFAULT_THRESHOLD)


def ask_now(text: str) -> None:
    SS.pending = text


@st.cache_data(max_entries=64, show_spinner=False)
def page_png(file: str, page: int, snippet: str) -> bytes | None:
    return fb.page_image(file, page, snippet)


def numbered(r: dict) -> tuple[str, list[dict]]:
    """Answer HTML with [Doc, p.N] replaced by numbered markers, plus the numbered sources."""
    srcs: list[dict] = []

    def find(doc, page):
        for h in r["hits"]:
            if h["doc"] == doc and h["page"] == page:
                return h
        same = [h for h in r["hits"] if h["doc"] == doc]
        return dict(same[0], page=page) if same else {"doc": doc, "page": page, "text": "", "score": 0.0,
                                                      "file": fb.doc_file(doc)}

    def sub(m):
        doc, page = m.group(1).strip(), int(m.group(2))
        for i, s_ in enumerate(srcs, 1):
            if s_["doc"] == doc and s_["page"] == page:
                return f"<sup class='cite'>{i}</sup>"
        srcs.append(find(doc, page))
        return f"<sup class='cite'>{len(srcs)}</sup>"

    body = html.escape(r["answer"].replace(fb.SAFETY_LINE, "").strip())
    body = fb.CITE_RE.sub(sub, body).replace("\n", "<br>")
    return body, (srcs or list(r["hits"][:3]))


WARN_RE = re.compile(r"[^.!?]*\b(never|do not|don't|danger|warning|caution|must|avoid|risk|immediately)\b[^.!?]*[.!?]", re.I)


def show_examples(prefix: str) -> None:
    cols = st.columns(2)
    for i, ex in enumerate(agent.EXAMPLES):
        cols[i % 2].button(ex, key=f"{prefix}{i}", width="stretch", on_click=ask_now, args=(ex,))


@st.cache_data(ttl=8, show_spinner=False)
def status_now() -> dict:
    return fb.system_status()


def strip_md(s: str) -> str:
    return html.escape(s.replace("*", ""))


def agent_steps(res: dict) -> list[tuple]:
    """The agent's run as steps: (icon, title, detail, seconds, state)."""
    r = res["r"]
    tm = r.get("timing") or {}
    st_ = status_now()
    ndocs = len(fb.loaded_docs())
    notes = [n for n in res.get("notes", [])]
    steps = [("message-square", "Understood the question",
              "; ".join(strip_md(n) for n in notes) or "Clear question, so I searched it as written.", None, "ok")]
    if r.get("cached"):
        steps.append(("clock", "Reused an earlier answer", "Asked before in this session, so it came straight from the cache.",
                      None, "ok"))
        return steps
    for st8 in r.get("agent_trace") or []:          # the agent's own plan / retries / combine steps
        steps.append(st8)
    top = r["hits"][0] if r["hits"] else None
    where = f" Top match: {html.escape(top['doc'])}, {loc(top['doc'], top['page'])} ({top['score']:.2f})." if top else ""
    steps.append(("search", "Retrieved evidence",
                  f"Searched {st_['passages'] or 'all'} passages in {ndocs} documents with {html.escape(st_['embed'])}.{where}",
                  tm.get("retrieve"), "ok"))
    best = float(r["best"] or 0)
    if r.get("gated"):
        steps.append(("shield-alert", "Evidence gate: refuse",
                      f"Best match {best:.2f} is below the {threshold:.2f} gate, so the model was never asked. No guessing.",
                      None, "bad"))
        return steps
    steps.append(("shield-check", "Evidence gate: pass",
                  f"Best match {best:.2f} clears the {threshold:.2f} gate, so there is enough evidence to answer.", None, "ok"))
    proc = st_["processor"] if st_["processor"] != "idle" else "this laptop"
    steps.append(("cpu", "Wrote the answer locally",
                  f"{html.escape(r.get('model') or st_['model'])} on {proc} · {r.get('tokens') or 0} tokens · "
                  f"sees only the top passages", tm.get("generate"), "ok"))
    if r["refused"]:
        steps.append(("circle-x", "Declined to answer",
                      "The pages are on topic but none states the answer, so it said Not in the library.", None, "bad"))
        return steps
    n = len(r.get("citations") or [])
    steps.append(("list-checks", "Checked the citations",
                  f"{n} citation{'' if n == 1 else 's'}, each tied to a page it actually retrieved.", tm.get("verify"), "ok"))
    if r.get("conflict"):
        steps.append(("scale", "Jurisdiction check", "Svalbard and Antarctica both matched, so their rules are kept apart.",
                      None, "acc"))
    if safety and any(w in res["searched"].lower() for w in fb.SAFETY_WORDS):
        steps.append(("triangle-alert", "Safety check", "Safety question, so warnings go first.", None, "acc"))
    return steps


def trace_html(steps: list[tuple]) -> str:
    rows = []
    for n_, (ic, title, detail, secs, state) in enumerate(steps, 1):
        took = f"<span class='ms'>{secs:.2f} s</span>" if secs else ""
        rows.append(f"<div class='tstep {state}'><span class='tdot'>{n_:02d}</span>"
                    f"<div class='tbody'><div class='thead'><b>{title}</b>{took}</div><p>{detail}</p></div></div>")
    return "<div class='trace'>" + "".join(rows) + "</div>"


def inspect(t: int, i: int) -> None:
    SS.insp = (t, i)
    SS.insp_off = 0


def run_chips(res: dict) -> str:
    r = res["r"]
    conf = {"green": ("ok", "High confidence"), "amber": ("acc", "Check the source"),
            "red": ("bad", "Not supported")}.get(r["confidence"], ("acc", "Check the source"))
    took = "cached" if r.get("cached") else f"{r['seconds']:.1f} s"
    n = len(agent_steps(res))
    return (f"<div class='runbar'><span class='pill'>{icon('list-checks', 13)} {n} agent steps · {took}</span>"
            f"<span class='pill {conf[0]}'>{icon('shield-alert', 13)} {conf[1]} · {float(r['best'] or 0):.2f}</span>"
            f"<span class='pill'>{icon('cpu', 13)} {html.escape(r.get('model') or '')}</span></div>")


def show_answer(res: dict, t: int) -> None:
    if res["kind"] == "web":
        w = res["web"]
        def wtag(m):
            i = int(m.group(1))
            if 1 <= i <= len(w["sources"]):
                return f"<a class='cite' href='{html.escape(w['sources'][i-1]['url'])}' target='_blank'><sup class='cite'>W{i}</sup></a>"
            return ""
        for n in res.get("notes", []):
            st.caption("🌐 " + n)
        txt = res.get("translated") or w["answer"]
        body = re.sub(r"\[W(\d)\]", wtag, html.escape(txt)).replace("\n", "<br>")
        st.markdown(f"<div class='card webans'><h4>🌐 Online answer · from the web, not the offline library</h4>"
                    f"<div class='body'>{body}</div>"
                    f"<p class='webnote'>Hybrid mode: the library on this laptop doesn't cover this, and the laptop is online, "
                    f"so I looked it up on the web ({len(w['sources'])} pages, {w['seconds']:.1f} s) and answered from those pages "
                    f"only. Check the links. Offline, I'd have said it isn't in the library.</p></div>", unsafe_allow_html=True)
        st.markdown("".join(f"<a class='weblink' href='{html.escape(p_['url'])}' target='_blank'>W{i} · {html.escape(p_['title'])}</a>"
                            for i, p_ in enumerate(w["sources"], 1)), unsafe_allow_html=True)
        return
    if res["kind"] == "chat":
        st.markdown(res["text"])
        if res.get("suggest"):
            cols = st.columns(2)
            for i, q in enumerate(res["suggest"]):
                text, label = (q["q"], f"{q['q']}  ·  p.{q['page']}") if isinstance(q, dict) else (q, q)
                cols[i % 2].button(label, key=f"sg{t}_{i}", width="stretch", on_click=ask_now, args=(text,))
        return
    r = res["r"]
    for n in res.get("notes", []):
        st.caption(n)
    st.markdown(run_chips(res), unsafe_allow_html=True)

    if r["refused"]:
        best_ = float(r['best'] or 0)
        if best_ >= threshold:      # evidence was strong enough, but the pages don't state an answer
            near = list(dict.fromkeys(f"{h['doc']}, {loc(h['doc'], h['page'])}" for h in r["hits"][:3]))
            why = (f"Some pages looked related (best match {best_:.2f}), but none of them actually answers this, "
                   f"so I won't guess. Open the closest pages on the right, or ask it a different way.")
            label = "Closest pages"
        else:
            near = sorted({h["doc"] for h in r["hits"][:3]})
            why = (f"I searched all {len(fb.loaded_docs())} documents and none of them covers this, so I won't guess. "
                   f"The closest passage scored {best_:.2f}, below the {threshold:.2f} I need to answer.")
            label = "Closest documents"
        st.markdown(f"<div class='card refusal'><h4>{icon('ban', 20)} Not in the library</h4>"
                    f"<p>{why}</p><p>{label}: {html.escape('; '.join(near)) or 'none'}.</p></div>",
                    unsafe_allow_html=True)
        st.caption("Questions I can answer:")
        show_examples(f"ref{t}_")
        return

    body, srcs = numbered(r)
    if safety and any(w in res["searched"].lower() for w in fb.SAFETY_WORDS):
        warns = []
        for s_ in [fb.CITE_RE.sub("", r["answer"])] + [h["text"] for h in r["hits"][:3]]:
            for m in WARN_RE.finditer(s_):
                w = " ".join(m.group(0).split())
                if 15 < len(w) < 260 and w not in warns:
                    warns.append(w)
        items = "".join(f"<li>{html.escape(w)}</li>" for w in warns[:4])
        st.markdown(f"<div class='card safety'><h4>{icon('triangle-alert', 20)} Safety first</h4>"
                    f"<ul>{items}</ul><p><b>{html.escape(fb.SAFETY_LINE)}</b></p></div>", unsafe_allow_html=True)

    if r["conflict"]:
        sv, an = r["conflict"][0], r["conflict"][1]
        st.markdown(f"<div class='card juris'><h4>{icon('scale', 20)} Two jurisdictions, two rulebooks</h4>"
                    f"<p>Svalbard follows Norwegian law; Antarctica follows the Antarctic Treaty System. "
                    f"I show both rules separately instead of merging them.</p></div>", unsafe_allow_html=True)
        j1, j2 = st.columns(2)
        for col, title, h in ((j1, "Norway / Svalbard", sv), (j2, "Antarctica", an)):
            col.markdown(f"<div class='card juris'><h4>{icon('map-pin', 16)} {title}</h4>"
                         f"<p><b>{html.escape(h['doc'])}, p.{h['page']}</b></p>"
                         f"<p>{html.escape(h['text'][:300])}…</p></div>", unsafe_allow_html=True)

    if res.get("translated"):      # answer in the question's language; same numbered sources as the English
        def num(m):
            key = (m.group(1).strip(), int(m.group(2)))
            for i_, s_ in enumerate(srcs, 1):
                if (s_["doc"], s_["page"]) == key:
                    return f"<sup class='cite'>{i_}</sup>"
            return ""
        tb = fb.CITE_RE.sub(num, html.escape(res["translated"].replace(fb.SAFETY_LINE, "").strip())).replace("\n", "<br>")
        st.markdown(f"<div class='card answer'><h4>{icon('message-square', 16)} {res['lang']}</h4>"
                    f"<div class='body'>{tb}</div></div>", unsafe_allow_html=True)
        with st.expander("English original (what the citations were checked against)"):
            st.markdown(f"<div class='body'>{body}</div>", unsafe_allow_html=True)
    else:
        st.markdown(f"<div class='card answer'><div class='body'>{body}</div></div>", unsafe_allow_html=True)

    st.markdown(f"<div class='srch'>{icon('book-open', 14)} Sources · open one to read the page on the right</div>",
                unsafe_allow_html=True)
    cols = st.columns(min(3, len(srcs)) or 1)
    for i, s_ in enumerate(srcs, 1):
        sel = SS.get("insp") == (t, i)
        cols[(i - 1) % len(cols)].button(f"{i} · {s_['doc']}, {loc(s_['doc'], s_['page'])}", key=f"src{t}_{i}", width="stretch",
                                          type="primary" if sel else "secondary", on_click=inspect, args=(t, i))

    a1, a2 = st.columns([1, 3])
    if a1.button("Read aloud", key=f"say{t}", width="stretch"):
        try:
            import voice
            spoken = fb.CITE_RE.sub("", r["answer"]).replace(fb.SAFETY_LINE, "").strip()
            SS[f"wav{t}"] = voice.speak(spoken)
        except Exception as e:  # noqa: BLE001
            st.warning(f"Voice output failed: {e}")
    if SS.get(f"wav{t}"):
        a2.audio(SS[f"wav{t}"], format="audio/wav", autoplay=True)


def selected_turn():
    answers = [t for t, x in enumerate(SS.chat) if x["role"] == "assistant" and x["res"]["kind"] == "answer"]
    if not answers:
        return None
    t = (SS.get("insp") or (answers[-1], 1))[0]
    return t if t in answers else answers[-1]


def show_trace() -> None:
    """Agent log tab: the steps of the selected answer, with timings."""
    t = selected_turn()
    if t is None:
        st.markdown("<div class='insp-h'>Agent pipeline</div>", unsafe_allow_html=True)
        st.markdown(trace_html([
            ("message-square", "Understand", "Fixes typos, reads Hindi, Tamil and Telugu, and rewrites follow-ups into full questions.", None, "ok"),
            ("search", "Retrieve", f"Finds the closest passages in {len(fb.loaded_docs())} documents with a local embedding model.", None, "ok"),
            ("shield-check", "Evidence gate", f"If the best match is below {threshold:.2f}, it refuses instead of guessing.", None, "ok"),
            ("cpu", "Generate", "A local model writes the answer from those passages only.", None, "ok"),
            ("list-checks", "Verify", "Every sentence gets a [document, page] citation that you can open.", None, "ok"),
        ]), unsafe_allow_html=True)
        st.caption("Ask a question and each step shows up here with its timing and its evidence.")
        return
    res = SS.chat[t]["res"]
    q = SS.chat[t - 1]["text"] if t > 0 else ""
    st.markdown(f"<div class='insp-h'>Agent log</div><div class='insp-q'>{html.escape(q[:160])}</div>",
                unsafe_allow_html=True)
    st.markdown(trace_html(agent_steps(res)), unsafe_allow_html=True)
    others = [x for x in range(len(SS.chat)) if SS.chat[x]["role"] == "assistant" and SS.chat[x]["res"]["kind"] == "answer"]
    if len(others) > 1:
        st.caption("Showing the selected answer. Open a source under another answer to see its log.")


def show_document() -> None:
    """Right panel: the cited PDF page itself, large, with the passage highlighted."""
    t = selected_turn()
    if t is None:
        docs = fb.loaded_docs()
        st.markdown("<div class='doc-h'><small>Source document</small><b>Open a source to read the page here</b></div>",
                    unsafe_allow_html=True)
        st.markdown("<div class='shelf'>" + "".join(
            f"<div class='spine'><b>{html.escape(d['label'])}</b><small>{html.escape(d['tag'])} · {d['pages']} pages</small></div>"
            for d in docs) + "</div>", unsafe_allow_html=True)
        return
    r = SS.chat[t]["res"]["r"]
    _, srcs = numbered(r) if not r["refused"] else ("", list(r["hits"][:3]))
    if not srcs:
        st.caption("No source pages for this answer.")
        return
    i = (SS.get("insp") or (t, 1))[1] if (SS.get("insp") or (None,))[0] == t else 1
    i = min(max(i, 1), len(srcs))
    s_ = srcs[i - 1]
    pages = next((d["pages"] for d in fb.loaded_docs() if d["label"] == s_["doc"]), None)
    off = SS.get("insp_off", 0)
    page = max(1, (s_["page"] if isinstance(s_["page"], int) else 1) + off)
    is_txt = fb.is_text_file(fb.doc_file(s_["doc"]) or s_.get("file") or "x.pdf")
    st.markdown(f"<div class='doc-h'><small>Source {i} of {len(srcs)} · {'Code / text file' if is_txt else html.escape(fb.doc_tag(s_['doc']))}</small>"
                f"<b>{html.escape(s_['doc'])}</b>"
                f"<span class='pg'>{'LINE' if is_txt else 'PAGE'} {s_['page'] + off * 30 if is_txt else page}{f' / {pages}' if pages else ''}"
                f"{' · CITED' if off == 0 else ''} · MATCH {float(s_.get('score') or 0):.2f}</span></div>",
                unsafe_allow_html=True)
    if len(srcs) > 1:
        sc = st.columns(len(srcs))
        for j in range(1, len(srcs) + 1):
            sc[j - 1].button(f"Source {j}", key=f"is{t}_{j}", width="stretch",
                             type="primary" if j == i else "secondary", on_click=inspect, args=(t, j))
    if not isinstance(s_["page"], int):
        return
    f_ = fb.doc_file(s_["doc"]) or s_.get("file") or ""
    if f_ and fb.is_text_file(f_):            # code or text: show the lines, cited ones highlighted
        line = max(1, s_["page"] + off * 30)
        v = fb.code_view(f_, line)
        if not v:
            st.info("This file is not available any more.")
            return
        rows = "".join(f"<div class='cl{' hit' if (n in v['cited'] and off == 0) else ''}'><i>{n}</i>"
                       f"<code>{html.escape(txt) or '&nbsp;'}</code></div>" for n, txt in v["lines"])
        st.markdown(f"<div class='codeview'>{rows}</div>", unsafe_allow_html=True)
        n1, n2, n3 = st.columns(3)
        if n1.button("‹ Earlier lines", key="ipv", width="stretch", disabled=line <= 1):
            SS.insp_off = off - 1
            st.rerun()
        if n2.button("Cited lines", key="icp", width="stretch", disabled=off == 0):
            SS.insp_off = 0
            st.rerun()
        if n3.button("Later lines ›", key="inx", width="stretch", disabled=v["end"] >= v["total"]):
            SS.insp_off = off + 1
            st.rerun()
        return
    png = page_png(s_.get("file") or "", page, s_.get("text", "") if off == 0 else "")
    if png:
        st.markdown("<div class='paper'>", unsafe_allow_html=True)
        st.image(png, width="stretch")
        st.markdown("</div>", unsafe_allow_html=True)
    else:
        st.info("This page is not available (the PDF is not in library/).")
    n1, n2, n3 = st.columns(3)
    if n1.button("‹ Prev page", key="ipv", width="stretch", disabled=page <= 1):
        SS.insp_off = off - 1
        st.rerun()
    if n2.button("Cited page", key="icp", width="stretch", disabled=off == 0):
        SS.insp_off = 0
        st.rerun()
    if n3.button("Next page ›", key="inx", width="stretch", disabled=bool(pages and page >= pages)):
        SS.insp_off = off + 1
        st.rerun()
    st.markdown(f"<div class='quote'>{html.escape((s_.get('text') or '')[:360])}…</div>", unsafe_allow_html=True)


# ---------------------------------------------------------------- voice input
def heard() -> None:
    clip = SS.get(f"mic{SS.get('mic_n', 0)}")
    if clip is None:
        return
    try:
        import voice
        text = voice.transcribe(clip.getvalue()).strip()
    except Exception as e:  # noqa: BLE001
        SS.setdefault("notices", []).append(f"Voice input failed: {e}")
        return
    SS.mic_n = SS.get("mic_n", 0) + 1
    if text:
        SS.pending = text
    else:
        SS.setdefault("notices", []).append("I couldn't hear a question in that recording. Try again a bit closer.")



# ---------------------------------------------------------------- top bar
S_ = status_now()
proc = {"idle": "ready", "GPU": "GPU", "CPU": "CPU", "GPU + CPU": "GPU + CPU"}.get(S_["processor"], S_["processor"])
live = "on" if S_["ollama"] else "off"
import sourcesync  # noqa: E402

is_online = online()
if is_online and not fb.fake_mode() and (SS.pop("force_sync", False) or sourcesync.due()):
    sourcesync.start_background(force=True)          # runs in the background; the app stays usable
job_ = sourcesync.JOB
if job_["result"] and not job_["reported"]:
    job_["reported"] = True
    res_ = job_["result"]
    for f_ in res_["updated"]:
        SS.setdefault("notices", []).append(f"Updated from its source: {fb._label(f_)} (old copy kept in library/_previous).")
    for f_ in res_["added"]:
        SS.setdefault("new_docs", []).append(fb._label(f_))
    if res_.get("checked") and not (res_["updated"] or res_["added"]):
        SS.setdefault("notices", []).append(f"Source links checked: all {res_['checked']} linked documents are up to date.")
    for f_, why in res_["failed"]:
        SS.setdefault("notices", []).append(f"Couldn't check {f_}: {why}")
    if res_["updated"] or res_["added"]:
        fb._forget_index()
    status_now.clear()
checked_ = sourcesync.state().get("checked_at")
when_ = time.strftime("%H:%M", time.localtime(checked_)) if checked_ else "never"
def gauge(label: str, value: str, cls: str = "", title: str = "") -> str:
    return f"<div class='gauge {cls}' title='{html.escape(title)}'><small>{label}</small><b>{value}</b></div>"


st.markdown(
    f"<div class='topbar'><div class='brand'>"
    f"{logo_html(48)}<div>"
    f"<b>Fieldbook</b><small>Polar field librarian · runs on this laptop</small></div></div>"
    f"<div class='gauges'>"
    + gauge("Model", f"<i class='led'></i>{html.escape(S_['model'])}", live)
    + gauge("Compute", proc)
    + gauge("Library", f"{len(fb.loaded_docs())} docs · {S_['passages']}")
    + gauge("Link", "SYNCING…" if job_["running"] else ("ONLINE" if is_online else "OFFLINE"),
            "ok" if is_online else "",
            f"Sources last checked {when_}. Answers always come from the local copies.")
    + gauge("Last sync", when_)
    + (gauge("Mode", "HYBRID · WEB + DOCS", "ok", "Online: the library first, the web for anything it doesn't cover.")
       if (is_online and agent.WEB_ON and not fb.fake_mode()) else
       gauge("Mode", "OFFLINE · DOCS", "", "Answers come only from the documents on this laptop."))
    + ("<div class='gauge bad'><small>Mode</small><b>TEST</b></div>" if fb.fake_mode() else "")
    + "</div></div>", unsafe_allow_html=True)


def open_eval() -> None:
    SS.show_eval = True


@st.dialog("Accuracy report · the 30-question test", width="large")
def eval_report() -> None:
    import pandas as pd
    from pathlib import Path as _P
    base = _P(__file__).parent / "eval"
    try:
        r = pd.read_csv(base / "results.csv")
        hist = pd.read_csv(base / "scores.csv")
    except Exception as e:  # noqa: BLE001
        st.error(f"No test results yet ({e}). Run: python eval.py")
        return
    ans = r[r.expected == "answer"]
    ref = r[r.expected != "answer"]
    ok_ans = int((ans.verdict == "CORRECT").sum())
    ok_ref = int((ref.verdict == "CORRECT REFUSAL").sum())
    right_doc = int(ans.verdict.isin(["CORRECT", "WRONG PAGE"]).sum())
    last = hist.iloc[-1]
    st.caption(f"Last run: {last['time']} · “{last['label']}” · the offline library engine, the same one the app uses. "
               "A question counts as correct only if the answer cites the right document within one page of the right page. "
               "The 5 trick questions are not in the library: a guess counts as wrong.")
    c = st.columns(5)
    c[0].metric("Overall", f"{(ok_ans + ok_ref) / len(r):.0%}", f"{ok_ans + ok_ref}/{len(r)} questions", delta_color="off", delta_arrow="off")
    c[1].metric("Answer accuracy", f"{ok_ans / len(ans):.0%}", f"{ok_ans}/{len(ans)} right doc + page", delta_color="off", delta_arrow="off")
    c[2].metric("Right document", f"{right_doc / len(ans):.0%}", f"{right_doc}/{len(ans)}", delta_color="off", delta_arrow="off")
    c[3].metric("Refused trick Qs", f"{ok_ref / len(ref):.0%}", f"{ok_ref}/{len(ref)} · 0 made up", delta_color="off", delta_arrow="off")
    c[4].metric("Median time", f"{r.seconds.median():.1f} s", f"mean {r.seconds.mean():.1f} s", delta_color="off", delta_arrow="off")

    show = st.segmented_control("Show", ["All", "Passed", "Missed", "Trick questions"], default="All", key="ev_f")
    view = r
    if show == "Passed":
        view = r[r.verdict.isin(["CORRECT", "CORRECT REFUSAL"])]
    elif show == "Missed":
        view = r[~r.verdict.isin(["CORRECT", "CORRECT REFUSAL"])]
    elif show == "Trick questions":
        view = ref
    tbl = pd.DataFrame({
        "#": view.id,
        "Result": ["✅ " + v.title() if v in ("CORRECT", "CORRECT REFUSAL") else "❌ " + v.title() for v in view.verdict],
        "Question": view.question,
        "Expected": [("Refuse" if e != "answer" else f"{d}, p.{str(p).replace(';', '/')}")
                     for e, d, p in zip(view.expected, view.gold_doc, view.gold_page)],
        "Fieldbook cited": [("Refused" if rf else "; ".join(dict.fromkeys(str(ct).split("; "))))
                            for rf, ct in zip(view.refused, view.cited)],
        "Match": view.best.round(2),
        "Seconds": view.seconds,
    })
    st.dataframe(tbl, hide_index=True, width="stretch", height=330,
                 column_config={"Question": st.column_config.TextColumn(width="large"),
                                "Match": st.column_config.ProgressColumn(min_value=0, max_value=1, format="%.2f")})
    with st.expander("Read every answer in full"):
        for _, x in view.iterrows():
            st.markdown(f"**{x.id}. {x.question}** · {x.verdict.title()}")
            st.caption(str(x.answer)[:900])
    with st.expander("Every test run so far"):
        st.dataframe(hist.iloc[::-1], hide_index=True, width="stretch")
    st.caption("Re-run it yourself: `.\\.venv\\Scripts\\python.exe eval.py --label \"my run\"` (about 2 minutes). "
               "With the web on, the app can also answer trick questions from the web, clearly labelled; this test "
               "measures the offline library, which must refuse them.")


@st.fragment(run_every=5)
def _watch_link() -> None:
    import web as _web
    now_ = _web.online()
    if SS.get("link_was") is None:
        SS.link_was = now_
    elif now_ != SS.link_was:
        SS.link_was = now_
        st.rerun(scope="app")


_watch_link()
if not S_["ollama"] and not fb.fake_mode():
    st.error("The local model isn't running. Start the **Ollama** app, then ask again.")

# ---------------------------------------------------------------- conversation + inspector
rail, left, right = st.columns([0.62, 1.55, 1.1], gap="medium")
with rail:
    with st.container(key="rail"):
        def new_chat() -> None:
            SS.chat, SS.insp, SS.insp_off = [], None, 0

        def show_library() -> None:
            SS.chat.append({"role": "assistant", "res": agent.chat(agent.library_text())})

        def open_upload() -> None:
            SS.open_upload = True

        def flip_safety() -> None:
            SS.safety_on = not SS.get("safety_on", True)
            SS.setdefault("notices", []).append("Safety first is " + ("on" if SS.safety_on else "off") + ".")

        def show_help() -> None:
            SS.chat.append({"role": "assistant", "res": agent.chat(agent.help_text())})
        with st.container(key="railicons"):
            for key_, ico_, tip_, fn_ in (("ri_new", "✚", "New conversation", new_chat),
                                          ("ri_lib", "📚", "What's in the library", show_library),
                                          ("ri_up", "📎", "Upload a PDF, code or text file", open_upload),
                                          ("ri_safe", "🛡️" if SS.get("safety_on", True) else "⚠️",
                                           "Safety first: " + ("on" if SS.get("safety_on", True) else "off") + " (tap to switch)",
                                           flip_safety),
                                          ("ri_eval", "📊", "Accuracy report: the 30 test questions and how it did", open_eval),
                                          ("ri_help", "?", "What can Fieldbook do?", show_help)):
                st.button(ico_, key=key_, help=tip_, on_click=fn_)
        if SS.pop("show_eval", False):
            eval_report()
        asked = [(t, x) for t, x in enumerate(SS.chat) if x["role"] == "user"]
        st.markdown("<div class='rail'><div class='rh'>Today</div></div>", unsafe_allow_html=True)
        if not asked:
            st.caption("Your questions will appear here.")
        for t, x in reversed(asked[-12:]):
            if t + 1 < len(SS.chat):
                sel = (SS.get("insp") or (None,))[0] == t + 1
                st.button(x["text"][:42], key=f"h{t}", width="stretch", type="primary" if sel else "secondary",
                          on_click=inspect, args=(t + 1, 1), help=x["text"])
        st.markdown("<div class='rail'><div class='rh'>Library</div></div>", unsafe_allow_html=True)
        st.caption(f"{len(fb.loaded_docs())} documents" + (f" · now reading **{SS.focus}**" if SS.get("focus") else ""))

with right:
    with st.container(key="inspector", border=True):
        show_document()

with left:
  tab_chat, tab_log = st.tabs(["Conversation", "Agent log"])
  with tab_log:
    show_trace()
  with tab_chat:
    convo = st.container(key="convo", border=False)
    with convo:
      if not SS.chat:
          hr_ = time.localtime().tm_hour
          part = "morning" if 5 <= hr_ < 12 else ("afternoon" if hr_ < 17 else "evening")
          st.markdown(
              f"<div class='greet'><div class='orb'><i></i><i></i></div>"
              f"<h1>Good {part}, <b>field team</b>,</h1><h3>what do you need to know today?</h3>"
              f"<p>I answer only from the {len(fb.loaded_docs())} polar documents on this laptop, with a page for every "
              f"sentence. If they don't cover it, I'll say so.</p></div>", unsafe_allow_html=True)
          chips = {"🪨 Rock samples": agent.EXAMPLES[0], "🧊 Frostbite": agent.EXAMPLES[1],
                   "🐻‍❄️ Polar bears": agent.EXAMPLES[2], "⛏️ Mining": agent.EXAMPLES[3]}
          chips["⚡ Generator won't start"] = agent.EXAMPLES[4]
          chips["🧗 Crossing crevasses"] = agent.EXAMPLES[5]

          def chip_pick() -> None:
              v = SS.get(f"chips{SS.get('chip_n', 0)}")
              if v:
                  SS.pending = chips[v]
                  SS.chip_n = SS.get("chip_n", 0) + 1
          st.pills("Try", list(chips), key=f"chips{SS.get('chip_n', 0)}", on_change=chip_pick,
                   label_visibility="collapsed")

      qn = 0
      for t, turn in enumerate(SS.chat):
          if turn["role"] == "user":
              qn += 1
              with st.chat_message("user"):
                  st.markdown(f"<div class='qlog'><small>Q-{qn:02d} · {turn.get('at', '')}</small>"
                              f"<b>{html.escape(turn['text'])}</b></div>", unsafe_allow_html=True)
          else:
              with st.chat_message("assistant"):
                  show_answer(turn["res"], t)
      tail = st.container()
      if SS.pop("open_upload", False):
          with st.container(key="upinline"):
              st.caption("Add a PDF, code (.c, .h, .py, .js…) or text file (.txt, .md). It's indexed in seconds.")
              ups3 = st.file_uploader("PDF, code or text files", type=fb.UPLOAD_TYPES, accept_multiple_files=True,
                                      key=f"upi{SS.get('up_n', 0)}", label_visibility="collapsed")
              if ups3:
                  upload_pdfs(ups3)
      st.markdown("<div id='convo-end'></div>", unsafe_allow_html=True)

    with st.container(key="tools", horizontal=True):
        with st.popover("📎 Upload a file", width="content"):
            st.caption("PDFs, code (.c, .h, .cpp, .py, .js, .java…) and text (.txt, .md, .csv). It's indexed in seconds; "
                       "then ask *summarise this file*, *explain this code*, or anything about it.")
            ups2 = st.file_uploader("PDF, code or text files", type=fb.UPLOAD_TYPES, accept_multiple_files=True,
                                    key=f"upm{SS.get('up_n', 0)}", label_visibility="collapsed")
            if ups2:
                upload_pdfs(ups2)

# Keep the newest message in view: scroll the conversation pane to the bottom whenever it grows,
# unless the reader has scrolled up to read something older.
import streamlit.components.v1 as _components  # noqa: E402
_components.html("""<script>
(function(){
  const P = window.parent; const D = P.document;
  function pane(){ return D.querySelector('.st-key-convo'); }
  function page(){ return D.querySelector('[data-testid=stAppScrollToBottomContainer]'); }
  if (P.__fbScroll) { P.__fbScroll(); return; }
  let pinned = true, auto = 0, lastQ = 0, lastH = 0;
  function go(p, top){ auto = Date.now(); p.scrollTo({top: top, behavior:'smooth'}); }
  function latest(){
    const p = pane(); if(!p) return;
    const pg = page(); if (pg && pg.scrollTop) pg.scrollTop = 0;        // the window itself never scrolls
    const qs = p.querySelectorAll('.qlog');
    if (qs.length !== lastQ) {                                          // a new question: bring it to the top
      lastQ = qs.length; pinned = true;
      const q = qs[qs.length - 1];
      if (q) { const off = q.getBoundingClientRect().top - p.getBoundingClientRect().top + p.scrollTop - 10; go(p, off); return; }
    }
    if (pinned && p.scrollHeight !== lastH) {                           // the answer is growing: follow it
      const q = qs[qs.length - 1];
      const qTop = q ? q.getBoundingClientRect().top - p.getBoundingClientRect().top + p.scrollTop - 10 : 0;
      const bottom = p.scrollHeight - p.clientHeight;
      go(p, Math.min(bottom, Math.max(qTop, p.scrollTop)));            // never push the question off the top
    }
    lastH = p.scrollHeight;
  }
  P.__fbScroll = function(){ lastQ = -1; setTimeout(latest, 80); };
  function watch(){
    const p = pane(); if(!p){ setTimeout(watch, 300); return; }
    if (p.__fbw) return; p.__fbw = true; lastQ = -1;
    p.addEventListener('scroll', ()=>{ if (Date.now() - auto > 900) pinned = p.scrollHeight - p.scrollTop - p.clientHeight < 160; }, {passive:true});
    new P.MutationObserver(()=>{ clearTimeout(P.__fbT); P.__fbT = setTimeout(latest, 60); })
      .observe(p, {childList:true, subtree:true});
    latest();
  }
  setInterval(()=>{ const p = pane(); if (p && !p.__fbw) watch(); const pg = page(); if (pg && pg.scrollTop) pg.scrollTop = 0; }, 600);
  watch();
})();
</script>""", height=0)


typed = st.chat_input("Ask the agent about polar rules, permits, safety or the generator…", max_chars=2000,
                      accept_audio=True, key="ask")
if typed is not None and not isinstance(typed, str):        # spoken question: mic button inside the chat box
    spoken = getattr(typed, "audio", None) or (typed.get("audio") if isinstance(typed, dict) else None)
    words = (getattr(typed, "text", None) or "").strip()
    if spoken is not None and not words:
        try:
            import voice
            with st.spinner("Listening back to your question (offline)…"):
                words = voice.transcribe(spoken.getvalue()).strip()
        except Exception as e:  # noqa: BLE001
            SS.setdefault("notices", []).append(f"Voice input failed: {e}")
        if not words:
            st.toast("I couldn't hear a question in that recording. Try again a bit closer.")
    typed = words or None
question = SS.pop("pending", None) or typed
if question is not None:
    history = [x for x in SS.chat]
    SS.chat.append({"role": "user", "text": question, "at": time.strftime("%H:%M")})
    _components.html("<script>window.parent.__fbScroll && window.parent.__fbScroll();</script>", height=0)
    with tail:
        with st.chat_message("user"):
            st.markdown(f"<div class='qlog'><small>NEW · {time.strftime('%H:%M')}</small>"
                        f"<b>{html.escape(question)}</b></div>", unsafe_allow_html=True)
        with st.chat_message("assistant"):
            box = st.status("Reading your question…", expanded=True)

            def on_step(text: str) -> None:
                box.update(label=text)
                box.write(text)
            try:
                res = agent.respond(question, history, threshold=threshold, model=model, safety=safety,
                                    on_step=on_step, answer_lang=answer_lang, focus=SS.get("focus"))
                box.update(label="Done", state="complete", expanded=False)
            except Exception as e:  # noqa: BLE001  never leave the user with a stack trace
                box.update(label="Something went wrong", state="error")
                msg = str(e)
                if "index is empty" in msg.lower() or "does not exist" in msg.lower():
                    text = "The library index is missing. Add PDFs in the sidebar, or run `python ingest.py`."
                elif "connect" in msg.lower() or "refused" in msg.lower():
                    text = "I can't reach the local model. Start the **Ollama** app, then ask again."
                else:
                    text = f"Something went wrong while answering: {msg}"
                res = agent.chat(text)
    if res.get("searched"):
        SS.chat[-1]["searched"] = res["searched"]
    SS.chat.append({"role": "assistant", "res": res})
    SS.insp = (len(SS.chat) - 1, 1)
    SS.insp_off = 0
    st.rerun()
