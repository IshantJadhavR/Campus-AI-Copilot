"""Campus AI Copilot - simple two-sided portal with light / dark themes.

    Home  ->  🎓 Student  -> sign in -> ask questions, get answers from college files
          ->  🛠️ Admin    -> sign in -> add / delete college files and notices

Accounts live in the database only (no user management on screen):
    python scripts/create_admin.py      create or reset an admin
    python scripts/add_student.py       create or reset a student (students can
                                        also create their own account)

Run:  streamlit run ui/app.py
Look & feel: ui/theme.py
"""

import sys
import time
from contextlib import contextmanager
from html import escape
from pathlib import Path

import streamlit as st

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.append(str(ROOT_DIR))
sys.path.append(str(ROOT_DIR / "agents"))
sys.path.append(str(ROOT_DIR / "ui"))

from orchestrator import route_stream  # noqa: E402
from theme import CATEGORY_COLORS, css  # noqa: E402
from app_core.auth import authenticate_user, create_user  # noqa: E402
from app_core.database import (  # noqa: E402
    check_connection, create_all_tables, database_label, get_session_factory,
)
from app_core.documents import (  # noqa: E402
    MAX_UPLOAD_MB, delete_document, delete_raw_file, ensure_index, list_all_files,
    sync_raw_folder, upload_document,
)
from app_core.models import Document, User, UserRole  # noqa: E402

st.set_page_config(page_title="Campus AI Copilot", page_icon="🎓", layout="centered")

CATEGORIES = ["Notice", "Circular", "Timetable", "Syllabus", "Exam", "Rules / Handbook",
              "Fees", "Events", "Other"]
SUGGESTIONS = [
    ("📅", "Which subjects are on Monday?"),
    ("📊", "What is the minimum attendance required?"),
    ("⚠️", "What happens if I am detained?"),
    ("👩‍🏫", "Who teaches NLP?"),
]
FILE_ICONS = {".pdf": "📕", ".docx": "📘", ".txt": "📄", ".md": "📝"}


# ------------------------------------------------------------------ helpers
@contextmanager
def db():
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()


@st.cache_resource(show_spinner="Starting up...")
def start_backend() -> str | None:
    """Runs once per server start: database tables + search index."""
    error = check_connection()
    if error:
        return error
    create_all_tables()
    try:
        ensure_index()
        # Warm-up: load the search model now so the first question isn't slow.
        from retrieve import retrieve
        retrieve("warm up", k=1)
    except Exception as exc:  # index problems shouldn't block sign-in
        print(f"[app] could not prepare search index: {exc}")
    return None


@st.cache_resource
def _sync_clock() -> dict:
    return {"last": time.time()}


def sync_folder_if_due(every_seconds: int = 30) -> dict | None:
    """Pick up files copied into data/raw/ while the app is running."""
    clock = _sync_clock()
    if time.time() - clock["last"] < every_seconds:
        return None
    clock["last"] = time.time()
    try:
        return sync_raw_folder()
    except Exception as exc:
        print(f"[app] folder sync failed: {exc}")
        return None


def go(page: str) -> None:
    st.session_state.page = page
    st.rerun()


def html(markup: str) -> None:
    st.markdown(markup, unsafe_allow_html=True)


def theme_toggle(extra_button: str | None = None) -> bool:
    """Top-right controls on every page: dark-mode toggle (+ optional button)."""
    if extra_button:
        _, toggle_col, button_col = st.columns([5, 1.6, 1.3], vertical_alignment="center")
    else:
        _, toggle_col = st.columns([5, 1.6], vertical_alignment="center")
        button_col = None
    toggle_col.toggle("🌙 Dark", key="dark")
    return bool(button_col and button_col.button(extra_button, width="stretch"))


def logout() -> None:
    st.session_state.user = None
    st.session_state.chat = []
    go("home")


# ------------------------------------------------------------------ home
def home_page() -> None:
    theme_toggle()
    html("""
    <div class="hero">
      <div class="logo">🎓</div>
      <h1>Campus <span class="grad-text">AI Copilot</span></h1>
      <p>Your college's smart assistant. Ask about notices, rules, timetables and
         syllabus - get instant answers straight from official college files.</p>
      <div class="pill-row">
        <span class="pill">⚡ Instant answers</span>
        <span class="pill">📄 From official files</span>
        <span class="pill">🔒 Secure sign-in</span>
      </div>
    </div>""")

    student, admin = st.columns(2, gap="medium")
    with student:
        html("""
        <div class="role-card">
          <div class="role-icon">🎓</div>
          <h3>Student</h3>
          <p>Ask any question about your college and get a clear answer in seconds.</p>
          <ul><li>Notices & circulars</li><li>Timetable & syllabus</li><li>Rules & exams</li></ul>
        </div>""")
        if st.button("Continue as Student  →", type="primary", width="stretch"):
            go("student_login")
    with admin:
        html("""
        <div class="role-card admin">
          <div class="role-icon">🛠️</div>
          <h3>Admin</h3>
          <p>Keep the assistant up to date by managing the college's official files.</p>
          <ul><li>Upload notices & documents</li><li>Remove old files</li><li>Changes go live instantly</li></ul>
        </div>""")
        if st.button("Continue as Admin  →", width="stretch"):
            go("admin_login")
    html("<div class='foot'>Campus AI Copilot · Sanjivani College of Engineering</div>")


# ------------------------------------------------------------------ sign in
def login_page(role: str) -> None:
    is_admin = role == "admin"
    if theme_toggle("← Back"):
        go("home")

    icon, title = ("🛠️", "Admin") if is_admin else ("🎓", "Student")
    subtitle = ("Sign in to manage college files." if is_admin
                else "Sign in to start asking questions.")
    html(f"""
    <div class="page-head {'admin' if is_admin else ''}">
      <div class="badge">{icon}</div>
      <div><h2>{title} <span class="grad-text">sign in</span></h2><p>{subtitle}</p></div>
    </div>""")

    tabs = st.tabs(["Sign in"] if is_admin else ["Sign in", "Create account"])
    with tabs[0]:
        with st.form(f"{role}_login"):
            email = st.text_input("Email address", placeholder="you@college.edu")
            password = st.text_input("Password", type="password", placeholder="Your password")
            submitted = st.form_submit_button("Sign in", type="primary", width="stretch")
        if submitted:
            with db() as session:
                user = authenticate_user(session, email, password)
            if user is None:
                st.error("Wrong email or password. Please try again.")
            elif is_admin and user.role != UserRole.ADMIN:
                st.error("This is not an admin account. Use the Student sign in instead.")
            else:
                st.session_state.user = {"id": user.id, "name": user.full_name,
                                         "admin": user.role == UserRole.ADMIN}
                go("admin" if is_admin else "student")

    if not is_admin:
        with tabs[1]:
            with st.form("register"):
                name = st.text_input("Full name", placeholder="e.g. Riya Sharma")
                email = st.text_input("Email address", placeholder="you@college.edu")
                c1, c2 = st.columns(2)
                password = c1.text_input("Password", type="password",
                                         placeholder="At least 10 characters")
                confirm = c2.text_input("Confirm password", type="password",
                                        placeholder="Type it again")
                submitted = st.form_submit_button("Create my account", type="primary",
                                                  width="stretch")
            if submitted:
                if password != confirm:
                    st.error("Passwords don't match.")
                else:
                    try:
                        with db() as session:
                            user = create_user(session, full_name=name, email=email,
                                               password=password, role=UserRole.USER)
                        st.session_state.user = {"id": user.id, "name": user.full_name,
                                                 "admin": False}
                        go("student")
                    except ValueError as error:
                        st.error(str(error))


# ------------------------------------------------------------------ student
def student_page() -> None:
    if theme_toggle("Log out"):
        logout()
    first_name = escape(st.session_state.user["name"].split()[0] if st.session_state.user["name"] else "")
    chat = st.session_state.chat

    html(f"""
    <div class="page-head">
      <div class="badge">💬</div>
      <div><h2>Hi {first_name}, <span class="grad-text">ask me anything</span></h2>
      <p>Answers come from your college's official files.</p></div>
    </div>""")

    if not chat:
        html("<p class='muted' style='font-weight:600;margin:.2rem 0 .5rem'>Try one of these:</p>")
        cols = st.columns(2)
        for i, (icon, question) in enumerate(SUGGESTIONS):
            if cols[i % 2].button(f"{icon}  {question}", key=f"s{i}", width="stretch"):
                st.session_state.pending = question
                st.rerun()

    for message in chat:
        with st.chat_message(message["role"], avatar="🧑‍🎓" if message["role"] == "user" else "🎓"):
            st.markdown(message["text"])
            if message.get("sources"):
                html("".join(f"<span class='source'>📄 {escape(s)}</span>"
                             for s in message["sources"]))

    question = st.chat_input("Type your question here...") or st.session_state.pop("pending", None)
    if question:
        history = [{"role": m["role"], "text": m["text"]} for m in chat]
        chat.append({"role": "user", "text": question})
        with st.chat_message("user", avatar="🧑‍🎓"):
            st.markdown(question)
        sync_folder_if_due()
        with st.chat_message("assistant", avatar="🎓"):
            try:
                with st.spinner("Looking through college files..."):
                    result = route_stream(question, chat_history=history)
                if "stream" in result:
                    answer = st.write_stream(result["stream"])  # words appear as they're written
                else:
                    answer = result["answer"]
                    st.markdown(answer)
            except Exception as error:
                print(f"[app] question failed: {type(error).__name__}: {error}")
                answer = ("Sorry, I can't answer right now. No college files have been added "
                          "yet, or something went wrong. Please try again later.")
                result = {"sources": []}
                st.markdown(answer)
        chat.append({"role": "assistant", "text": answer if isinstance(answer, str) else str(answer),
                     "sources": result["sources"]})
        st.rerun()

    if chat and st.button("✨ Start a new chat"):
        st.session_state.chat = []
        st.rerun()


# ------------------------------------------------------------------ admin
def file_card(item: dict) -> str:
    color = CATEGORY_COLORS.get(item["category"], "#64748b")
    added = item["added"].strftime("%d %b %Y") if item["added"] else ""
    icon = FILE_ICONS.get(Path(item["file_name"]).suffix.lower(), "📄")
    warning = "" if item["ok"] else " · <span class='warn'>couldn't be read</span>"
    return f"""
    <div class="file-card">
      <div class="file-icon">{icon}</div>
      <div style="min-width:0">
        <b>{escape(item['name'])}</b>
        <div class="file-meta">
          <span class="cat" style="background:{color}22;color:{color} !important">{escape(item['category'])}</span>
          {added} · {escape(item['file_name'])}{warning}
        </div>
      </div>
    </div>"""


def admin_page() -> None:
    if theme_toggle("Log out"):
        logout()

    try:
        synced = sync_raw_folder()  # pick up files copied into data/raw/
        for name in synced["added"]:
            st.toast(f"Added from folder: {name}", icon="📥")
        for item in synced["failed"]:
            st.toast(f"Couldn't read {item}", icon="⚠️")
    except Exception as exc:
        print(f"[app] folder sync failed: {exc}")

    with db() as session:
        admin = session.get(User, st.session_state.user["id"])
        files = list_all_files(session)
        categories = {f["category"] for f in files}

        html(f"""
        <div class="page-head admin">
          <div class="badge">🛠️</div>
          <div><h2>College <span class="grad-text">files</span></h2>
          <p>Welcome, {escape(admin.full_name)}. Everything here is what students can ask about.</p></div>
        </div>
        <div class="stat-row">
          <div class="stat"><b>{len(files)}</b><span>Total files</span></div>
          <div class="stat"><b>{len(categories)}</b><span>Categories</span></div>
          <div class="stat"><b>{'✅' if files else '—'}</b><span>{'Live for students' if files else 'Add your first file'}</span></div>
        </div>""")

        with st.form("upload", clear_on_submit=True):
            html("<h4 style='margin:0 0 .3rem'>➕ Add new files</h4>")
            uploads = st.file_uploader(
                f"Drop PDF, Word (.docx) or text files here - up to {MAX_UPLOAD_MB} MB each",
                type=["pdf", "docx", "txt", "md"], accept_multiple_files=True)
            category = st.selectbox("What type of file is this?", CATEGORIES)
            submitted = st.form_submit_button("Upload files", type="primary", width="stretch")
        if submitted:
            if not uploads:
                st.warning("Please choose at least one file first.")
            for f in uploads or []:
                with st.spinner(f"Adding {f.name}..."):
                    try:
                        doc = upload_document(session, admin, file_name=f.name,
                                              data=f.getvalue(), title=Path(f.name).stem,
                                              category=category, academic_year=None)
                        if doc.chunk_count:
                            st.success(f"✅ {f.name} added - students can ask about it now.")
                        else:
                            delete_document(session, admin, doc)
                            st.error(f"❌ {f.name}: no readable text found (is it a scanned "
                                     "image?). It was not added.")
                    except ValueError as error:
                        st.error(f"❌ {f.name}: {error}")
            if uploads:
                files = list_all_files(session)

        html(f"<h4 style='margin:1.4rem 0 .5rem'>📁 All files ({len(files)})</h4>")
        if not files:
            html("<div class='empty'>No files yet.<br>Upload your first notice or document above.</div>")
            return

        search = st.text_input("Search", placeholder="🔍  Search files by name...",
                               label_visibility="collapsed")
        shown = [f for f in files if search.lower() in f"{f['name']} {f['file_name']}".lower()]
        if not shown:
            html("<div class='empty'>No files match your search.</div>")

        for i, item in enumerate(shown):
            info, action = st.columns([5, 1.1], vertical_alignment="center")
            info.markdown(file_card(item), unsafe_allow_html=True)
            with action.popover("🗑️ Delete", width="stretch"):
                st.markdown(f"Delete **{escape(item['name'])}**?")
                st.caption("Students will no longer get answers from this file.")
                if st.button("Yes, delete", key=f"del{i}", type="primary", width="stretch"):
                    if item["kind"] == "upload":
                        delete_document(session, admin, session.get(Document, item["id"]))
                    else:
                        delete_raw_file(session, admin, item["file_name"])
                    st.toast(f"Deleted {item['name']}", icon="🗑️")
                    st.rerun()


# ------------------------------------------------------------------ main
def main() -> None:
    st.session_state.setdefault("page", "home")
    st.session_state.setdefault("user", None)
    st.session_state.setdefault("chat", [])
    st.session_state.setdefault("dark", False)
    html(css(st.session_state.dark))

    error = start_backend()
    if error:
        st.error(f"Can't connect to the database ({database_label()}).\n\n{error}\n\n"
                 "Start PostgreSQL, or remove DATABASE_URL from .env to use the built-in "
                 "database, then refresh this page.")
        if st.button("Try again"):
            start_backend.clear()
            st.rerun()
        return

    page, user = st.session_state.page, st.session_state.user
    if page == "student" and user:
        student_page()
    elif page == "admin" and user and user["admin"]:
        admin_page()
    elif page == "student_login":
        login_page("student")
    elif page == "admin_login":
        login_page("admin")
    else:
        home_page()


if __name__ == "__main__":
    main()
