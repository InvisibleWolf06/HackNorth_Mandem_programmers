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
st.set_page_config(page_title="Fieldbook · Polar Librarian", page_icon="🧭", layout="wide")

# ---------------------------------------------------------------- themes
THEMES = {  # high-contrast palettes
    "Day":   {"bg": "#ffffff", "panel": "#f3f5f8", "card": "#ffffff", "text": "#0b0f14", "muted": "#3d4a5a",
              "accent": "#0057d9", "border": "#c9d2de", "ok": "#0a7a32", "warn": "#b00020", "onacc": "#ffffff",
              "refbg": "#4b525c", "reftx": "#ffffff", "refbd": "#9aa1ab", "safbg": "#b00020", "saftx": "#ffffff",
              "jurbg": "#ffe14d", "jurtx": "#1a1400", "jurbd": "#c9a800"},
    "Night": {"bg": "#0b0f14", "panel": "#121821", "card": "#161e29", "text": "#f2f5f9", "muted": "#b7c3d1",
              "accent": "#5fb4ff", "border": "#2c3a4c", "ok": "#4ade80", "warn": "#ff6b6b", "onacc": "#0b0f14",
              "refbg": "#2a2f37", "reftx": "#e8ebef", "refbd": "#6b7380", "safbg": "#8f0018", "saftx": "#ffffff",
              "jurbg": "#3a3200", "jurtx": "#ffe680", "jurbd": "#bfa300"},
    "Red":   {"bg": "#000000", "panel": "#0d0000", "card": "#140202", "text": "#ff4d4d", "muted": "#d93636",
              "accent": "#ff2a2a", "border": "#5a0d0d", "ok": "#ff6a6a", "warn": "#ff0000", "onacc": "#000000",
              "refbg": "#140000", "reftx": "#ff5c5c", "refbd": "#7a1010", "safbg": "#3d0000", "saftx": "#ff8080",
              "jurbg": "#260800", "jurtx": "#ff7a4d", "jurbd": "#a02a00"},
}
SS = st.session_state
SS.setdefault("theme", "Night")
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
    scale = 1.38 if big else 1.15
    page_filter = {"Day": "none", "Night": "invert(.92) hue-rotate(180deg) contrast(1.05)",
                   "Red": "invert(1) sepia(1) saturate(6) hue-rotate(-50deg) brightness(.85)"}[SS.theme]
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
.stApp {{ background:var(--bg); color:var(--text); font-size:{scale}rem;
         cursor:url({cursor_url(t['accent'])}) 3 2, auto; }}
.stApp a, .stApp button, .stApp [role=button], .stApp label {{ cursor:url({cursor_url(t['accent'])}) 3 2, pointer; }}
.stApp p, .stApp li, .stApp label, .stApp span, .stApp h1, .stApp h2, .stApp h3, .stMarkdown {{ color:var(--text); }}
.stApp p, .stApp li, .stApp span, .stApp div {{ font-weight:500; }}
.stApp label, .stApp label p, .stButton button p, .stFormSubmitButton > button p {{ font-weight:700 !important; font-size:{scale}rem !important; }}
.stApp p, .stApp li, .stMarkdown p {{ font-size:{scale}rem; line-height:1.55; }}
section[data-testid=stSidebar] p, section[data-testid=stSidebar] span {{ font-size:{1.02*scale}rem; }}
.card .body, .card .body * {{ font-weight:600 !important; }}
.card h4 {{ font-size:{1.25*scale}rem !important; font-weight:700 !important; }}
.stApp [data-testid=stCaptionContainer], .stApp small {{ color:var(--muted) !important; }}
section[data-testid=stSidebar] {{ background:var(--panel); border-right:1px solid var(--border); }}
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
.card:hover {{ box-shadow:0 10px 28px -14px var(--accent); }}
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
[data-testid=stBottom], [data-testid=stBottom] > div, [data-testid=stBottomBlockContainer] {{ background:var(--bg) !important; }}
[data-testid=stChatInput] {{ border:2px solid var(--accent) !important; border-radius:var(--r) !important; background:var(--card) !important; }}
[data-testid=stChatInput] textarea {{ font-size:{1.1*scale}rem !important; color:var(--text) !important; }}
[data-testid=stChatMessage] {{ background:transparent !important; }}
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
        socket.create_connection(("1.1.1.1", 53), timeout=0.6).close()
        return True
    except OSError:
        return False


# ---------------------------------------------------------------- sidebar
with st.sidebar:
    st.markdown(f"<div style='font-size:1.6rem;font-weight:700;display:flex;gap:.5rem;align-items:center;margin-bottom:.4rem'>{icon('compass', 28)} Fieldbook</div>"
, unsafe_allow_html=True)
    st.markdown(f"<span class='pill ok'>{icon('wifi-off', 15)} Offline · local model</span>"
                + ("<span class='pill bad' title='FIELDBOOK_FAKE=1: word-matching stand-in, scores are not real'>"
                   "Test mode</span>" if fb.fake_mode() else ""), unsafe_allow_html=True)

    st.radio("Theme", list(THEMES), key="theme", horizontal=True)
    with st.expander("Display"):
        big = st.toggle("Large text", value=False)
        dim = st.slider("Dimmer (dark tents)", 0, 70, 0, 5, format="%d%%") / 100
    safety = st.toggle("Safety first", value=True, help="Puts warnings in a red box at the top of the answer.")

    with st.expander("Model"):
        model = st.selectbox("Model", fb.MODELS)

    docs = fb.loaded_docs()
    with st.expander(f"Library ({len(docs)} document{'' if len(docs) == 1 else 's'})", expanded=False):
        if not docs:
            st.caption("No PDFs in library/ yet.")
        st.markdown("".join(f"<div class='docrow'>{icon('file-text', 14)} <span>{html.escape(d['label']).replace('_', '_<wbr>')}</span>"
                            f"<small>{html.escape(d['tag'])} · {d['pages']} p</small></div>" for d in docs),
                    unsafe_allow_html=True)
    with st.expander("Add PDFs to the library", expanded=not docs):
        st.caption("Drop PDFs here, or copy them into the library folder: Fieldbook indexes new files by itself.")
        ups = st.file_uploader("PDF files", type=["pdf"], accept_multiple_files=True,
                               key=f"up{SS.get('up_n', 0)}", label_visibility="collapsed")
        if ups:
            for u in ups:
                with st.spinner(f"Reading and indexing {u.name}…"):
                    try:
                        _, msg = fb.add_pdf(u.name, u.getvalue())
                        SS.setdefault("notices", []).append(msg)
                    except Exception as e:  # noqa: BLE001
                        SS.setdefault("notices", []).append(f"Could not add {u.name}: {e}")
            SS.up_n = SS.get("up_n", 0) + 1
            st.rerun()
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
    except Exception as e:  # noqa: BLE001
        SS.setdefault("notices", []).append(f"Could not index new PDFs: {e}")
for note in SS.pop("notices", []):
    st.toast(note)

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


def show_answer(res: dict, t: int) -> None:
    if res["kind"] == "chat":
        st.markdown(res["text"])
        if res.get("suggest"):
            cols = st.columns(2)
            for i, q in enumerate(res["suggest"]):
                cols[i % 2].button(q, key=f"sg{t}_{i}", width="stretch", on_click=ask_now, args=(q,))
        return
    r = res["r"]
    for n in res.get("notes", []):
        st.caption(n)
    conf = {"green": ("ok", "High confidence"), "amber": ("acc", "Check the source"),
            "red": ("bad", "Not supported")}.get(r["confidence"], ("acc", "Check the source"))
    took = "instant (asked before)" if r.get("cached") else f"{r['seconds']:.1f} s"
    st.markdown(f"<span class='pill'>{icon('clock', 14)} {took}</span>"
                f"<span class='pill {conf[0]}'>{icon('shield-alert', 14)} {conf[1]} · best match {float(r['best'] or 0):.2f}</span>",
                unsafe_allow_html=True)

    if r["refused"]:
        best_ = float(r['best'] or 0)
        if best_ >= threshold:      # evidence was strong enough, but the pages don't state an answer
            near = list(dict.fromkeys(f"{h['doc']}, p.{h['page']}" for h in r["hits"][:3]))
            why = (f"I found pages on this topic (best match {best_:.2f}), but none of them actually states an answer, "
                   f"so I won't guess. Have a look at the closest pages yourself, or ask it a different way.")
            label = "Closest pages"
        else:
            near = sorted({h["doc"] for h in r["hits"][:3]})
            why = (f"I searched all {len(fb.loaded_docs())} documents and none of them covers this, so I won't guess. "
                   f"The closest passage scored {best_:.2f}, below the {threshold:.2f} I need to answer.")
            label = "Closest documents"
        st.markdown(f"<div class='card refusal'><h4>{icon('ban', 22)} Not in the library</h4>"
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
        st.markdown(f"<div class='card safety'><h4>{icon('triangle-alert', 22)} Safety first</h4>"
                    f"<ul>{items}</ul><p><b>{html.escape(fb.SAFETY_LINE)}</b></p></div>", unsafe_allow_html=True)

    if r["conflict"]:
        sv, an = r["conflict"][0], r["conflict"][1]
        st.markdown(f"<div class='card juris'><h4>{icon('scale', 22)} Two jurisdictions, two rulebooks</h4>"
                    f"<p>Svalbard follows Norwegian law; Antarctica follows the Antarctic Treaty System. "
                    f"I show both rules separately instead of merging them.</p></div>", unsafe_allow_html=True)
        j1, j2 = st.columns(2)
        for col, title, h in ((j1, "Norway / Svalbard", sv), (j2, "Antarctica", an)):
            col.markdown(f"<div class='card juris'><h4>{icon('map-pin', 18)} {title}</h4>"
                         f"<p><b>{html.escape(h['doc'])}, p.{h['page']}</b></p>"
                         f"<p>{html.escape(h['text'][:380])}…</p></div>", unsafe_allow_html=True)

    st.markdown(f"<div class='card'><h4>{icon('lightbulb', 22)} Answer</h4><div class='body'>{body}</div></div>",
                unsafe_allow_html=True)
    if res.get("translated"):
        st.markdown(f"<div class='card'><h4>{icon('sparkles', 20)} In {res['lang']} (rough translation, the English answer above is the one to trust)</h4>"
                    f"<div class='body'>{html.escape(res['translated'])}</div></div>", unsafe_allow_html=True)

    b1, b2 = st.columns([1, 3])
    if b1.button("Read aloud", key=f"say{t}", width="stretch"):
        try:
            import voice
            spoken = fb.CITE_RE.sub("", r["answer"]).replace(fb.SAFETY_LINE, "").strip()
            SS[f"wav{t}"] = voice.speak(spoken)
        except Exception as e:  # noqa: BLE001
            st.warning(f"Voice output failed: {e}")
    if SS.get(f"wav{t}"):
        b2.audio(SS[f"wav{t}"], format="audio/wav", autoplay=True)

    st.markdown(f"**{icon('book-open', 16)} Sources**: tap one to see the page with the passage highlighted.",
                unsafe_allow_html=True)
    for i, s_ in enumerate(srcs, 1):
        k = (t, i)
        opened = k in SS.open_src
        c1, c2 = st.columns([5, 1])
        c1.markdown(f"<div class='card' style='padding:.6rem .9rem;margin:.15rem 0;'>"
                    f"<sup class='cite'>{i}</sup> <b>{html.escape(s_['doc'])}</b> · page {s_['page']} "
                    f"<span class='pill acc'>{icon('map-pin', 13)} {fb.doc_tag(s_['doc'])}</span><br>"
                    f"<span style='color:var(--muted)'>{html.escape((s_.get('text') or '')[:220])}…</span></div>",
                    unsafe_allow_html=True)
        if c2.button("Hide page" if opened else "Show page", key=f"src{t}_{i}", width="stretch"):
            if opened:
                SS.open_src.pop(k)
            else:
                SS.open_src[k] = 0
            st.rerun()
        if opened and isinstance(s_["page"], int):
            off = SS.open_src[k]
            page = max(1, s_["page"] + off)
            n1, n2, n3 = st.columns(3)
            if n1.button("‹ Previous page", key=f"pv{t}_{i}", width="stretch", disabled=page <= 1):
                SS.open_src[k] = off - 1
                st.rerun()
            if n2.button("Cited page", key=f"cp{t}_{i}", width="stretch", disabled=off == 0):
                SS.open_src[k] = 0
                st.rerun()
            if n3.button("Next page ›", key=f"nx{t}_{i}", width="stretch"):
                SS.open_src[k] = off + 1
                st.rerun()
            png = page_png(s_.get("file") or "", page, s_.get("text", "") if off == 0 else "")
            if png:
                st.image(png, width="stretch", caption=f"{s_['doc']}, page {page}"
                         + (" · cited passage highlighted" if off == 0 else ""))
            else:
                st.info("This page is not available (the PDF is not in library/).")


# ---------------------------------------------------------------- header
h1, h2 = st.columns([5, 1])
h1.markdown("# Ask the polar library")
if SS.chat and h2.button("New chat", width="stretch"):
    SS.chat, SS.open_src = [], {}
    st.rerun()
st.caption("I answer only from the PDFs in the library, cite the page for every sentence, "
           "and say *Not in the library* instead of guessing. Follow-up questions work too.")

# ---------------------------------------------------------------- conversation
if not SS.chat:
    with st.chat_message("assistant", avatar="🧭"):
        st.markdown(f"Hi, I'm **Fieldbook**. I have **{len(fb.loaded_docs())} documents** on this laptop: "
                    "Antarctic and Svalbard treaties and laws, field-safety manuals and the generator manual. "
                    "Type a question below, speak it, or tap one of these:")
        show_examples("ex")

for t, turn in enumerate(SS.chat):
    if turn["role"] == "user":
        with st.chat_message("user", avatar="🧑"):
            st.markdown(html.escape(turn["text"]))
    else:
        with st.chat_message("assistant", avatar="🧭"):
            show_answer(turn["res"], t)

# ---------------------------------------------------------------- input: typed, spoken or tapped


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


with st.expander("Speak instead of typing (offline)"):
    st.audio_input("Tap the mic, ask your question, then tap stop", key=f"mic{SS.get('mic_n', 0)}", on_change=heard)

typed = st.chat_input("Ask about polar rules, permits, safety or the generator…", max_chars=2000)
question = SS.pop("pending", None) or typed
if question is not None:
    history = [x for x in SS.chat]
    SS.chat.append({"role": "user", "text": question})
    with st.chat_message("user", avatar="🧑"):
        st.markdown(html.escape(question))
    with st.chat_message("assistant", avatar="🧭"):
        with st.spinner("Searching the library and writing a cited answer…"):
            try:
                res = agent.respond(question, history, threshold=threshold, model=model, safety=safety)
            except Exception as e:  # noqa: BLE001  never leave the user with a stack trace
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
    st.rerun()
