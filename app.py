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
        ups = st.file_uploader("PDF files", type=["pdf"], accept_multiple_files=True,
                               key=f"up{SS.get('up_n', 0)}", label_visibility="collapsed")
        if ups and st.button("Add to library", width="stretch"):
            for u in ups:
                try:
                    _, msg = fb.add_pdf(u.name, u.getvalue())
                    st.toast(msg)
                except ValueError as e:
                    st.error(str(e))
            SS.up_n = SS.get("up_n", 0) + 1
            SS.needs_index = True
            st.rerun()
        if SS.get("needs_index"):
            st.caption("New PDFs added. Rebuild the index so answers can use them.")
        if st.button("Rebuild index", width="stretch", type="primary" if SS.get("needs_index") else "secondary"):
            with st.spinner("Indexing the library (can take a minute)…"):
                ok, out = fb.reindex()
            SS.needs_index = not ok
            (st.success if ok else st.warning)("Index rebuilt." if ok else out)
            if ok:
                with st.popover("ingest.py output"):
                    st.code(out)
    if docs:
        with st.expander("Remove a document"):
            st.caption("Press and hold for 1.2 s. The PDF moves to library/_removed/; re-run ingest.py after.")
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

# ---------------------------------------------------------------- question box

STARTERS = ["What should I do if ", "Is it allowed to ", "How do I ",
            "Rock samples: Svalbard vs Antarctica?", "Wi-Fi password at Troll station?"]
CHIP_FULL = {"Rock samples: Svalbard vs Antarctica?": "Can I take rock samples home from Svalbard and from Antarctica?",
             "Wi-Fi password at Troll station?": "What is the Wi-Fi password at Troll station?"}


def set_q(text: str, auto: bool = False) -> None:
    SS.qbox = text
    SS.auto_ask = auto



def view_src(i: int) -> None:
    SS.view, SS.page_shift = i, 0


def shift(d: int) -> None:
    SS.page_shift = SS.get("page_shift", 0) + d


left, right = st.columns([3, 2], gap="large")
with left:
    # the title lives in the left column, so the PDF viewer can start at the very top of the page
    st.markdown("# Ask the polar library")
    st.caption("Cited answers from the library only. If it isn't there, Fieldbook says so.")
    def pick_chip() -> None:
        s = SS.get("chips")
        if s:
            set_q(CHIP_FULL.get(s, s), s.endswith("?"))
        SS.chips = None

    if hasattr(st, "pills"):
        st.pills("Try", STARTERS, key="chips", on_change=pick_chip, label_visibility="collapsed",
                 format_func=lambda s: s.strip() + ("" if s.endswith("?") else "…"))
    else:
        chip_cols = st.columns(len(STARTERS))
        for c, s in zip(chip_cols, STARTERS):
            c.button(s.strip(), key="chip" + s, on_click=set_q, args=(CHIP_FULL.get(s, s), s.endswith("?")))

    with st.form("ask", clear_on_submit=False, border=False):
        qc, bc = st.columns([6, 1])
        question = qc.text_input("Question", key="qbox", label_visibility="collapsed",
                                 placeholder="Type a question and press Enter")
        asked = bc.form_submit_button("Ask", width="stretch")

    if DEMO:  # slider only in demo runs: $env:FIELDBOOK_DEMO="1"
        g1, g2 = st.columns([2, 3])
        threshold = g1.slider("Refusal gate", 0.0, 1.0, float(fb.DEFAULT_THRESHOLD), 0.05, key="gate",
                              help="Below this best-passage score the app refuses instead of guessing.")
        g2.markdown(f"<div style='color:var(--muted);font-size:.9em;padding-top:1.9rem'>"
                    f"{icon('shield-alert', 15)} Higher = stricter: refuses more often. Lower = answers more.</div>",
                    unsafe_allow_html=True)
    else:
        threshold = float(fb.DEFAULT_THRESHOLD)

    if SS.pop("auto_ask", False) and SS.qbox.strip():
        asked, question = True, SS.qbox

    # ---------------------------------------------------------------- run
    if asked and question.strip():
        slot = st.empty()
        with slot.container():
            bar = st.progress(0, text="Checking spelling against the library…")
            st.markdown("<div class='card'>" + "".join(f"<div class='skel' style='width:{w}%'></div>"
                        for w in (35, 92, 88, 70)) + "</div>", unsafe_allow_html=True)
            suggestion = fb.did_you_mean(question)
            bar.progress(30, text="Searching the library…")
            time.sleep(0.05)
            bar.progress(60, text="Writing the answer with the local model…")
            r = fb.ask(question, threshold=threshold, model=model, safety=safety)
            bar.progress(100, text="Done")
        slot.empty()
        SS.result = {"q": question, "r": r, "suggestion": suggestion, "safety": safety, "threshold": threshold}
        SS.view, SS.page_shift, SS.srcs = 0, 0, []


    def numbered_sources(r: dict) -> tuple[str, list[dict]]:
        """Replaces [Doc, p.N] with [n] and returns the numbered sources."""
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
            for i, s in enumerate(srcs, 1):
                if s["doc"] == doc and s["page"] == page:
                    return f"<sup class='cite'>{i}</sup>"
            srcs.append(find(doc, page))
            return f"<sup class='cite'>{len(srcs)}</sup>"

        body = html.escape(r["answer"].replace(fb.SAFETY_LINE, "").strip())
        body = fb.CITE_RE.sub(sub, body).replace("\n", "<br>")
        if not srcs:
            srcs = list(r["hits"][:3])
        return body, srcs


    WARN_RE = re.compile(r"[^.!?]*\b(never|do not|don't|danger|warning|caution|must|avoid|risk|immediately)\b[^.!?]*[.!?]",
                         re.I)

    res = SS.result
    if res:
        r = res["r"]
        if res["suggestion"]:
            sc1, sc2 = st.columns([4, 1])
            sc1.markdown(f"{icon('sparkles', 16)} Did you mean: **{html.escape(res['suggestion'])}**",
                         unsafe_allow_html=True)
            sc2.button("Ask that", key="dym", on_click=set_q, args=(res["suggestion"], True), width="stretch")

        fast = r["seconds"] < 10
        conf = {"green": ("ok", "High confidence"), "amber": ("acc", "Medium confidence"),
                "red": ("bad", "Not supported")}.get(r["confidence"], ("acc", "Medium confidence"))
        st.markdown(f"<span class='pill {'ok' if fast else 'bad'}'>{icon('clock', 14)} {r['seconds']:.1f} s "
                    f"{'· under 10 s' if fast else '· over 10 s target'}</span>"
                    f"<span class='pill {conf[0]}'>{icon('shield-alert', 14)} {conf[1]} · best {float(r['best'] or 0):.2f}</span>"
                    , unsafe_allow_html=True)

        if r["refused"]:
            st.markdown(f"<div class='card refusal'><h4>{icon('ban', 22)} Not in the library</h4>"
                        f"<p>None of the library's documents cover this, so Fieldbook will not guess. "
                        f"The closest passage scored {float(r['best'] or 0):.2f}, below the gate of {res['threshold']:.2f}.</p>"
                        f"<p>Try a question about the Antarctic Treaty, the Madrid Protocol, Svalbard law, "
                        f"polar field safety or the generator.</p></div>", unsafe_allow_html=True)
        else:
            body, srcs = numbered_sources(r)
            SS.srcs = srcs
            safety_q = res["safety"] and (bool(r.get("safety")) or any(w in res["q"].lower() for w in fb.SAFETY_WORDS)
                                          or any(fb.doc_tag(s["doc"]) == "Field safety" for s in srcs))
            if safety_q:
                warns = []
                for s in [r["answer"]] + [h["text"] for h in r["hits"][:3]]:
                    for m in WARN_RE.finditer(s):
                        w = " ".join(m.group(0).split())
                        if 15 < len(w) < 260 and w not in warns:
                            warns.append(w)
                items = "".join(f"<li>{html.escape(w)}</li>" for w in warns[:4])
                st.markdown(f"<div class='card safety'><h4>{icon('triangle-alert', 22)} Safety first</h4>"
                            f"<ul>{items}</ul><p><b>{html.escape(fb.SAFETY_LINE)}</b></p></div>", unsafe_allow_html=True)

            if r["conflict"]:
                sv, an = r["conflict"][0], r["conflict"][1]
                st.markdown(f"<div class='card juris'><h4>{icon('scale', 22)} Different jurisdictions</h4>"
                            f"<p>Svalbard follows Norwegian law; Antarctica follows the Antarctic Treaty System. "
                            f"The rules differ, so read both.</p></div>", unsafe_allow_html=True)
                j1, j2 = st.columns(2)
                for col, title, h in ((j1, "Norway / Svalbard", sv), (j2, "Antarctic Treaty", an)):
                    col.markdown(f"<div class='card juris'><h4>{icon('map-pin', 18)} {title}</h4>"
                                 f"<p><b>{html.escape(h['doc'])}, p.{h['page']}</b></p>"
                                 f"<p>{html.escape(h['text'][:420])}…</p></div>", unsafe_allow_html=True)

            st.markdown(f"<div class='card'><h4>{icon('lightbulb', 22)} Answer</h4>"
                        f"<div class='body'>{body}</div></div>", unsafe_allow_html=True)

            st.markdown(f"#### {icon('book-open', 18)} Sources", unsafe_allow_html=True)
            for i, s in enumerate(srcs, 1):
                c1, c2 = st.columns([5, 1])
                c1.markdown(f"<div class='card' style='padding:.7rem 1rem;margin:.2rem 0;'>"
                            f"<sup class='cite'>{i}</sup> <b>{html.escape(s['doc'])}</b> · page {s['page']} "
                            f"<span class='pill acc'>{icon('map-pin', 13)} {fb.doc_tag(s['doc'])}</span><br>"
                            f"<span style='color:var(--muted)'>{html.escape((s.get('text') or '')[:150])}…</span></div>",
                            unsafe_allow_html=True)
                c2.button(f"Open", icon=":material/visibility:", key=f"open{i}", width="stretch", type="primary" if SS.get("view") == i - 1 else "secondary",
                          on_click=view_src, args=(i - 1,))


# ---------------------------------------------------------------- source viewer (right)
SS.setdefault("vzoom", 100)


def zoom(d: int) -> None:
    SS.vzoom = max(50, min(300, SS.vzoom + d))


def render_page(src: dict, page, focus: bool, width_pct: int, height: str) -> None:
    hl = src.get("text", "") if SS.get("page_shift", 0) == 0 else ""
    png = fb.page_image(src.get("file"), page, hl, zoom=3.0 if (focus and hl) else 2.4, focus=focus and bool(hl)) \
        if isinstance(page, int) else None
    if png:
        b64 = base64.b64encode(png).decode()
        st.markdown(f"<div class='viewer' style='height:{height}'><img src='data:image/png;base64,{b64}' "
                    f"style='width:{width_pct}%' alt='{html.escape(src['doc'])} page {page}'></div>",
                    unsafe_allow_html=True)
    else:
        st.info("Page preview not available: the PDF is not in library/.")


def render_all_pages(srcs: list, src: dict, height, caption: bool = True, thumbs: bool = False) -> bool:
    """Browser PDF viewer: every page, all cited passages on this document highlighted, opened at the cited page."""
    marks = [(s["page"], s.get("text", "")) for s in srcs if s["doc"] == src["doc"]]
    url = fb.highlighted_pdf(src.get("file"), marks)
    if not url:
        return False
    page = src["page"] if isinstance(src["page"], int) else 1
    # plain (unsandboxed) iframe: the browser's PDF viewer refuses to run inside sandboxed ones
    h = height if isinstance(height, str) else f"{height}px"
    panes = "" if thumbs else "&navpanes=0"  # thumbnails only in full screen; the side panel is narrow
    st.markdown(f"<iframe class='pdfview' src='{url}#page={page}&zoom=page-width{panes}' "
                f"style='width:100%;height:{h}'></iframe>",
                unsafe_allow_html=True)
    if caption:
        st.caption("Scroll through the whole document · cited passages are highlighted in yellow · "
                   "use the viewer's own search and zoom")
    return True


def cited_pages_menu() -> None:
    """Dropdown next to Expand: every cited page, click one to jump the viewer there."""
    srcs = SS.get("srcs") or []
    cur = min(SS.get("view", 0), max(len(srcs) - 1, 0))
    with st.container(key="v_cites"):
        with st.popover(" ", icon=":material/format_list_numbered:", help="All cited pages"):
            with st.container(key="citelist"):
                st.markdown(f"**Cited pages** <span style='color:var(--muted)'>({len(srcs)})</span>",
                            unsafe_allow_html=True)
                for i, s in enumerate(srcs):
                    here = i == cur and SS.get("page_shift", 0) == 0
                    label = f"[{i + 1}]  {s['doc']}  ·  p. {s['page']}"
                    st.button(label, key=f"citejump{i}", on_click=view_src, args=(i,), width="stretch",
                              type="primary" if here else "secondary",
                              icon=":material/check:" if here else ":material/description:",
                              help=(s.get("text") or "")[:160] or None)
    

def viewer_toolbar(page, total: int, prefix: str, expand: bool) -> str:
    if True:
        mkey = "vmode" if prefix == "v_" else prefix + "mode"
        SS.setdefault(mkey, "All pages")
        if expand:
            # Gmail-style toolbar icon: round, no border, grey circle on hover, same row as the view switch
            st.markdown("<style>.st-key-v_full, .st-key-v_cites { display:flex; justify-content:flex-end; }"
                            ".st-key-v_full button, .st-key-v_cites button { width:40px !important; height:40px !important; min-height:0 !important;"
                            " padding:0 !important; border-radius:50% !important; border:0 !important;"
                            " background:transparent !important; box-shadow:none !important; }"
                            ".st-key-v_cites button [data-testid=stMarkdownContainer] { display:none; }"
                            ".st-key-v_full button:hover, .st-key-v_cites button:hover { background:color-mix(in srgb, var(--text) 12%, transparent) !important;"
                            " transform:none !important; }"
                            ".st-key-v_full button:active, .st-key-v_cites button:active { background:color-mix(in srgb, var(--text) 20%, transparent) !important; }"
                            ".st-key-citelist .stButton button { justify-content:flex-start !important; text-align:left; }"
                            ".st-key-citelist .stButton button p { color:inherit !important; }"
                            ".st-key-v_full button [data-testid=stIconMaterial], .st-key-v_cites button [data-testid=stIconMaterial] { color:var(--text) !important; font-size:1.35rem !important; }"
                            "</style>", unsafe_allow_html=True)
        bar = st.columns([7, 1, 1], gap="small", vertical_alignment="center") if expand else [st.container()]
        with bar[0]:
            mode = st.segmented_control("View", ["All pages", "Close-up"], key=mkey, label_visibility="collapsed") \
                if hasattr(st, "segmented_control") else st.radio("View", ["All pages", "Close-up"], key=mkey,
                                                                  horizontal=True, label_visibility="collapsed")
        if expand:
            with bar[1]:
                cited_pages_menu()
            with bar[2]:
                if st.button("", icon=":material/open_in_full:", key="v_full", help="Expand to full screen"):
                    SS.fullscreen = True
        mode = mode or "All pages"
        if mode == "All pages":
            return mode
    cols = [None] + list(st.columns(4))
    cols[1].button("", icon=":material/chevron_left:", on_click=shift, args=(-1,), key=prefix + "prev",
                   help="Previous page", width="stretch", disabled=not isinstance(page, int) or page <= 1)
    cols[2].button("", icon=":material/chevron_right:", on_click=shift, args=(1,), key=prefix + "next",
                   help="Next page", width="stretch",
                   disabled=bool(total) and isinstance(page, int) and page >= total)
    cols[3].button("", icon=":material/zoom_out:", on_click=zoom, args=(-25,), key=prefix + "zo",
                   help="Zoom out", width="stretch", disabled=SS.vzoom <= 50)
    cols[4].button("", icon=":material/zoom_in:", on_click=zoom, args=(25,), key=prefix + "zi",
                   help="Zoom in", width="stretch", disabled=SS.vzoom >= 300)
    return mode


@st.dialog("Source", width="large")
def fullscreen(srcs: list, idx: int) -> None:
    src = srcs[idx]
    total = fb.page_count(src.get("file")) if src.get("file") else 0
    page = src["page"] + SS.get("page_shift", 0) if isinstance(src["page"], int) else src["page"]
    h1, h2 = st.columns([3, 2], vertical_alignment="center")
    h1.markdown(f"<div class='vhead' style='margin:0'><b>{html.escape(src['doc'])}</b>"
                f"<span class='pill'>page {page}{f' of {total}' if total else ''}</span></div>",
                unsafe_allow_html=True)
    with h2:
        mode = viewer_toolbar(page, total, "fs_", expand=False)
    if mode == "All pages" and render_all_pages(srcs, src, "calc(100vh - 150px)", caption=False, thumbs=True):
        return
    render_page(src, page, True, SS.vzoom, "calc(100vh - 210px)")


with right, st.container(key="viewer"):
    srcs = SS.get("srcs") or []
    res = SS.result
    if not res or res["r"]["refused"] or not srcs:
        st.markdown(f"<div class='card' style='color:var(--muted)'>{icon('file-text', 18)} "
                    "The cited page opens here, with the passage highlighted.</div>", unsafe_allow_html=True)
    else:
        idx = min(SS.get("view", 0), len(srcs) - 1)
        src = srcs[idx]
        total = fb.page_count(src.get("file")) if src.get("file") else 0
        page = src["page"] + SS.get("page_shift", 0) if isinstance(src["page"], int) else src["page"]
        on_cited = SS.get("page_shift", 0) == 0
        of_total = f" / {total}" if total else ""
        st.markdown(f"<div class='vhead'><sup class='cite'>{idx + 1}</sup> <b>{html.escape(src['doc'])}</b>"
                    f"<span class='pill'>p. {page}{of_total}</span>"
                    f"<span class='pill acc'>{fb.doc_tag(src['doc'])}</span></div>", unsafe_allow_html=True)
        mode = viewer_toolbar(page, total, "v_", expand=True)
        if not on_cited and mode != "All pages":
            st.button("Back to cited page", icon=":material/my_location:", on_click=view_src, args=(idx,),
                      key="vcited", width="stretch")
        if not (mode == "All pages" and render_all_pages(srcs, src, "calc(100vh - 150px)", caption=False)):
            render_page(src, page, True, SS.vzoom, "68vh")
        if SS.pop("fullscreen", False):
            fullscreen(srcs, idx)
