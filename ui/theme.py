"""
theme.py - the look of the Campus AI Copilot portal.

Two complete themes (light + dark). Every Streamlit element that shows text
(labels, inputs, tabs, buttons, chat, uploader, popovers, alerts) gets an
explicit colour from the active theme, so text is always readable no matter
which theme Streamlit itself or the browser is using.
"""

LIGHT = {
    "bg": "#f4f6fb",
    "bg_glow_1": "rgba(99, 102, 241, 0.16)",
    "bg_glow_2": "rgba(245, 158, 11, 0.12)",
    "surface": "#ffffff",
    "surface_2": "#eef1f8",
    "border": "#dfe3ee",
    "text": "#0f172a",       # tone 1 - deep navy
    "muted": "#475569",      # tone 2 - slate
    "primary": "#4f46e5",
    "primary_2": "#7c3aed",
    "accent": "#d97706",
    "on_primary": "#ffffff",
    "input_bg": "#ffffff",
    "user_bubble": "#eef2ff",
    "bot_bubble": "#ffffff",
    "shadow": "0 10px 30px rgba(15, 23, 42, 0.08)",
    "danger": "#dc2626",
}

DARK = {
    "bg": "#0b1020",
    "bg_glow_1": "rgba(129, 140, 248, 0.20)",
    "bg_glow_2": "rgba(251, 191, 36, 0.10)",
    "surface": "#141b2e",
    "surface_2": "#1c2540",
    "border": "#2a3557",
    "text": "#eef2ff",       # tone 1 - near white
    "muted": "#a5b0c8",      # tone 2 - soft grey-blue
    "primary": "#818cf8",
    "primary_2": "#c084fc",
    "accent": "#fbbf24",
    "on_primary": "#0b1020",
    "input_bg": "#0f1629",
    "user_bubble": "#232c4d",
    "bot_bubble": "#141b2e",
    "shadow": "0 10px 30px rgba(0, 0, 0, 0.45)",
    "danger": "#f87171",
}

CATEGORY_COLORS = {
    "Notice": "#6366f1", "Circular": "#0ea5e9", "Timetable": "#10b981",
    "Syllabus": "#8b5cf6", "Exam": "#ef4444", "Rules / Handbook": "#f59e0b",
    "Fees": "#14b8a6", "Events": "#ec4899", "Other": "#64748b", "Built-in file": "#64748b",
}


def css(dark: bool) -> str:
    t = DARK if dark else LIGHT
    variables = "\n".join(f"  --{k.replace('_', '-')}: {v};" for k, v in t.items())
    return f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@500;600;700;800&family=Inter:wght@400;500;600&display=swap');

:root {{
{variables}
  --grad: linear-gradient(135deg, var(--primary) 0%, var(--primary-2) 100%);
  --radius: 16px;
}}

/* ---------- page ---------- */
#MainMenu, footer, [data-testid="stToolbar"], [data-testid="stSidebar"],
[data-testid="stDecoration"], [data-testid="stStatusWidget"] {{ display: none !important; }}
header[data-testid="stHeader"] {{ background: transparent !important; }}
html, body, .stApp {{
  background: var(--bg) !important;
  color: var(--text) !important;
  font-family: 'Inter', system-ui, sans-serif !important;
}}
.stApp {{
  background:
    radial-gradient(900px 500px at 8% -10%, var(--bg-glow-1), transparent 60%),
    radial-gradient(700px 420px at 105% 10%, var(--bg-glow-2), transparent 60%),
    var(--bg) !important;
  background-attachment: fixed !important;
}}
.block-container {{ max-width: 880px; padding-top: 1.4rem; padding-bottom: 6rem; }}
[data-testid="stBottom"], [data-testid="stBottom"] > div,
[data-testid="stBottomBlockContainer"] {{ background: transparent !important; }}

/* ---------- text everywhere ---------- */
.stApp, .stApp p, .stApp li, .stApp span, .stApp label, .stApp div,
[data-testid="stMarkdownContainer"], [data-testid="stWidgetLabel"] p,
[data-testid="stCaptionContainer"] {{ color: var(--text); }}
.stApp h1, .stApp h2, .stApp h3, .stApp h4, .stApp h5 {{
  font-family: 'Plus Jakarta Sans', 'Inter', sans-serif !important;
  color: var(--text) !important; letter-spacing: -0.02em;
}}
[data-testid="stWidgetLabel"] p {{ font-weight: 600 !important; font-size: .92rem !important; }}
[data-testid="stCaptionContainer"], .muted {{ color: var(--muted) !important; }}
.stApp code {{ background: var(--surface-2); color: var(--primary); }}
.stApp a {{ color: var(--primary) !important; }}

/* ---------- inputs ---------- */
[data-baseweb="input"], [data-baseweb="base-input"], [data-baseweb="textarea"],
[data-testid="stTextInputRootElement"], [data-testid="stTextInputRootElement"] > div,
[data-testid="stSelectbox"] [data-baseweb="select"], [data-testid="stSelectbox"] [data-baseweb="select"] div,
[data-baseweb="select"] > div, [data-testid="stSelectbox"] [role="group"],
.react-aria-ComboBox [role="group"] {{
  background: var(--input-bg) !important; border-color: var(--border) !important;
  border-radius: 12px !important;
}}
[data-baseweb="input"]:focus-within, [data-baseweb="select"] > div:focus-within {{
  border-color: var(--primary) !important; box-shadow: 0 0 0 3px color-mix(in srgb, var(--primary) 25%, transparent) !important;
}}
.stApp input, .stApp textarea {{
  color: var(--text) !important; -webkit-text-fill-color: var(--text) !important;
  background: transparent !important; caret-color: var(--primary);
}}
.stApp input::placeholder, .stApp textarea::placeholder {{
  color: var(--muted) !important; -webkit-text-fill-color: var(--muted) !important; opacity: .8;
}}
[data-baseweb="select"] span, [data-baseweb="select"] div {{ color: var(--text) !important; }}
[data-baseweb="popover"] ul, [data-baseweb="menu"], [role="listbox"] {{
  background: var(--surface) !important; border: 1px solid var(--border) !important;
}}
[role="option"] {{ color: var(--text) !important; }}
[role="listbox"] *, .react-aria-Popover, .react-aria-ListBox {{ color: var(--text) !important; background-color: var(--surface); }}
[data-testid="stSelectbox"] button svg {{ fill: var(--muted) !important; color: var(--muted) !important; }}
[role="option"]:hover, [aria-selected="true"][role="option"] {{ background: var(--surface-2) !important; }}
[data-testid="stTextInput"] button svg, [data-baseweb="select"] svg {{ fill: var(--muted) !important; color: var(--muted) !important; }}

/* ---------- buttons ---------- */
.stApp button * {{ color: inherit !important; }}
.stButton > button, .stFormSubmitButton > button, [data-testid="stPopover"] button,
.stDownloadButton > button {{
  font-family: 'Plus Jakarta Sans', sans-serif !important; font-weight: 700 !important;
  border-radius: 12px !important; padding: .55rem 1.1rem !important;
  background: var(--surface) !important; color: var(--text) !important;
  border: 1px solid var(--border) !important;
  transition: transform .15s ease, box-shadow .2s ease, border-color .2s ease !important;
}}
.stButton > button p, .stFormSubmitButton > button p, [data-testid="stPopover"] button p {{
  color: inherit !important; font-weight: 700 !important; font-family: 'Plus Jakarta Sans', 'Inter', sans-serif !important;
}}
.stButton > button:hover, .stFormSubmitButton > button:hover, [data-testid="stPopover"] button:hover {{
  transform: translateY(-2px); border-color: var(--primary) !important; box-shadow: var(--shadow);
  color: var(--primary) !important;
}}
.stButton > button[kind="primary"], .stFormSubmitButton > button[kind="primary"],
button[data-testid="stBaseButton-primary"], button[data-testid="stBaseButton-primaryFormSubmit"] {{
  background: var(--grad) !important; color: var(--on-primary) !important; border: none !important;
  box-shadow: 0 8px 22px color-mix(in srgb, var(--primary) 35%, transparent) !important;
}}
.stButton > button[kind="primary"]:hover, button[data-testid="stBaseButton-primary"]:hover,
button[data-testid="stBaseButton-primaryFormSubmit"]:hover {{
  color: var(--on-primary) !important; filter: brightness(1.08);
}}

/* ---------- toggle ---------- */
[data-testid="stToggle"] label p, [data-testid="stCheckbox"] label p {{ color: var(--text) !important; font-weight: 600; }}

/* ---------- tabs ---------- */
[data-baseweb="tab-list"] {{ gap: .4rem; background: var(--surface-2); padding: .3rem; border-radius: 12px; }}
[data-baseweb="tab"] {{ background: transparent !important; border-radius: 9px !important; padding: .45rem 1rem !important; }}
[data-baseweb="tab"] p {{ color: var(--muted) !important; font-weight: 600 !important; }}
[data-baseweb="tab"][aria-selected="true"] {{ background: var(--surface) !important; box-shadow: var(--shadow); }}
[data-baseweb="tab"][aria-selected="true"] p {{ color: var(--primary) !important; }}
[data-baseweb="tab-highlight"], [data-baseweb="tab-border"] {{ display: none !important; }}

/* ---------- cards / containers / forms ---------- */
[data-testid="stForm"], [data-testid="stVerticalBlockBorderWrapper"] {{
  background: var(--surface) !important; border: 1px solid var(--border) !important;
  border-radius: var(--radius) !important; box-shadow: var(--shadow);
}}
[data-testid="stForm"] {{ padding: 1.3rem 1.3rem .6rem !important; }}

/* ---------- uploader ---------- */
[data-testid="stFileUploaderDropzone"] {{
  background: var(--surface-2) !important; border: 2px dashed var(--border) !important; border-radius: 14px !important;
}}
[data-testid="stFileUploaderDropzone"]:hover {{ border-color: var(--primary) !important; }}
[data-testid="stFileUploaderDropzone"] *, [data-testid="stFileUploaderFile"] * {{ color: var(--text) !important; }}
[data-testid="stFileUploaderDropzone"] small {{ color: var(--muted) !important; }}
[data-testid="stFileUploaderDropzone"] button, [data-testid="stFileUploaderFile"] button {{
  background: var(--surface) !important; border: 1px solid var(--border) !important;
  color: var(--text) !important; border-radius: 10px !important; font-weight: 600 !important;
}}
[data-testid="stFileUploaderDropzone"] svg, [data-testid="stFileUploaderFile"] svg {{ fill: var(--muted) !important; color: var(--muted) !important; }}

/* ---------- popover / alerts / spinner ---------- */
[data-testid="stPopoverBody"], div[data-baseweb="popover"] > div {{
  background: var(--surface) !important; border: 1px solid var(--border) !important; border-radius: 14px !important;
}}
[data-testid="stAlert"] {{ border-radius: 12px !important; }}
[data-testid="stAlert"] * {{ color: var(--text) !important; }}
[data-testid="stSpinner"] * {{ color: var(--muted) !important; }}

/* ---------- chat ---------- */
[data-testid="stChatMessage"] {{
  background: var(--bot-bubble) !important; border: 1px solid var(--border);
  border-radius: 18px !important; padding: 1rem 1.1rem !important; box-shadow: var(--shadow);
  animation: rise .35s ease both;
}}
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {{
  background: var(--user-bubble) !important; border-color: transparent;
}}
[data-testid="stChatMessageAvatarAssistant"] {{ background: var(--grad) !important; }}
[data-testid="stChatMessageAvatarUser"] {{ background: var(--accent) !important; }}
[data-testid="stChatInput"] {{
  background: var(--surface) !important; border: 1.5px solid var(--border) !important;
  border-radius: 16px !important; box-shadow: var(--shadow);
}}
[data-testid="stChatInput"]:focus-within {{ border-color: var(--primary) !important; }}
[data-testid="stChatInput"] > div {{ background: transparent !important; }}
[data-testid="stChatInputSubmitButton"] {{ background: var(--grad) !important; border-radius: 10px !important; }}
[data-testid="stChatInputSubmitButton"] svg {{ fill: #fff !important; color: #fff !important; }}

/* ---------- custom components ---------- */
@keyframes rise {{ from {{ opacity: 0; transform: translateY(10px); }} to {{ opacity: 1; transform: none; }} }}
@keyframes float {{ 0%,100% {{ transform: translateY(0); }} 50% {{ transform: translateY(-8px); }} }}

.grad-text {{ background: var(--grad); -webkit-background-clip: text; background-clip: text;
              -webkit-text-fill-color: transparent; color: transparent !important; }}
.hero {{ text-align: center; padding: 2.2rem 0 1.6rem; animation: rise .5s ease both; }}
.hero .logo {{ width: 76px; height: 76px; margin: 0 auto .9rem; border-radius: 22px; background: var(--grad);
               display: flex; align-items: center; justify-content: center; font-size: 2.3rem;
               box-shadow: 0 14px 34px color-mix(in srgb, var(--primary) 40%, transparent);
               animation: float 4s ease-in-out infinite; }}
.hero h1 {{ font-size: clamp(2.1rem, 5vw, 3.1rem) !important; font-weight: 800 !important; margin: 0 !important; line-height: 1.1; }}
.hero p {{ color: var(--muted) !important; font-size: 1.08rem; max-width: 560px; margin: .8rem auto 0; }}
.pill-row {{ display: flex; gap: .5rem; justify-content: center; flex-wrap: wrap; margin-top: 1.1rem; }}
.pill {{ background: var(--surface); border: 1px solid var(--border); color: var(--muted) !important;
         border-radius: 999px; padding: .3rem .8rem; font-size: .82rem; font-weight: 600; }}

.role-card {{ background: var(--surface); border: 1px solid var(--border); border-radius: 22px;
              padding: 1.7rem 1.5rem 1.3rem; box-shadow: var(--shadow); position: relative; overflow: hidden;
              transition: transform .2s ease, border-color .2s ease; animation: rise .55s ease both; min-height: 230px; }}
.role-card:hover {{ transform: translateY(-4px); border-color: var(--primary); }}
.role-card::before {{ content: ""; position: absolute; inset: 0 0 auto 0; height: 4px; background: var(--grad); }}
.role-card.admin::before {{ background: linear-gradient(90deg, var(--accent), #f97316); }}
.role-icon {{ width: 54px; height: 54px; border-radius: 16px; display: flex; align-items: center;
              justify-content: center; font-size: 1.6rem; background: var(--surface-2); margin-bottom: .9rem; }}
.role-card h3 {{ margin: 0 0 .35rem !important; font-size: 1.35rem !important; }}
.role-card p {{ color: var(--muted) !important; margin: 0 0 .7rem; font-size: .95rem; line-height: 1.5; }}
.role-card ul {{ margin: 0; padding-left: 1.1rem; }}
.role-card li {{ color: var(--muted) !important; font-size: .88rem; margin: .15rem 0; }}

.page-head {{ display: flex; align-items: center; gap: .9rem; margin: .4rem 0 1.1rem; animation: rise .4s ease both; }}
.page-head .badge {{ width: 48px; height: 48px; border-radius: 14px; background: var(--grad); display: flex;
                     align-items: center; justify-content: center; font-size: 1.4rem; flex-shrink: 0; }}
.page-head.admin .badge {{ background: linear-gradient(135deg, var(--accent), #f97316); }}
.page-head h2 {{ margin: 0 !important; font-size: 1.55rem !important; font-weight: 800 !important; }}
.page-head p {{ margin: 0; color: var(--muted) !important; font-size: .92rem; }}

.stat-row {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: .8rem; margin-bottom: 1rem; }}
.stat {{ background: var(--surface); border: 1px solid var(--border); border-radius: 16px; padding: .9rem 1rem; box-shadow: var(--shadow); }}
.stat b {{ font-family: 'Plus Jakarta Sans', sans-serif; font-size: 1.6rem; display: block; color: var(--text) !important; }}
.stat span {{ color: var(--muted) !important; font-size: .82rem; font-weight: 600; }}

.file-card {{ background: var(--surface); border: 1px solid var(--border); border-radius: 14px;
              padding: .75rem 1rem; display: flex; align-items: center; gap: .85rem; transition: border-color .2s; }}
.file-card:hover {{ border-color: var(--primary); }}
.file-icon {{ width: 40px; height: 40px; border-radius: 11px; background: var(--surface-2); display: flex;
              align-items: center; justify-content: center; font-size: 1.15rem; flex-shrink: 0; }}
.file-card b {{ color: var(--text) !important; font-size: .98rem; }}
.file-meta {{ color: var(--muted) !important; font-size: .8rem; margin-top: .1rem; }}
.cat {{ display: inline-block; border-radius: 999px; padding: .08rem .55rem; font-size: .72rem; font-weight: 700;
        margin-right: .35rem; }}
.warn {{ color: var(--danger) !important; font-weight: 600; }}

.source {{ display: inline-block; background: color-mix(in srgb, var(--primary) 14%, transparent);
           color: var(--primary) !important; border-radius: 999px; padding: .15rem .65rem;
           font-size: .78rem; font-weight: 600; margin: .45rem .3rem 0 0; }}
.empty {{ text-align: center; padding: 1.8rem 1rem; color: var(--muted) !important; border: 2px dashed var(--border);
          border-radius: 16px; }}
.foot {{ text-align: center; color: var(--muted) !important; font-size: .8rem; margin-top: 2rem; }}

@media (max-width: 640px) {{ .stat-row {{ grid-template-columns: 1fr 1fr; }} }}
</style>
"""
