import streamlit as st
import anthropic
import re
from datetime import datetime

st.set_page_config(
    page_title="PatchNote.gg",
    page_icon="🎮",
    layout="centered",
    initial_sidebar_state="collapsed"
)

st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap');

    html, body, .stApp {
        background: #0d0f14;
        color: #e2e8f0;
        font-family: 'Inter', sans-serif;
    }

    .hero {
        text-align: center;
        padding: 2.5rem 0 1.5rem;
    }

    .hero h1 {
        font-size: 2.8rem;
        font-weight: 700;
        background: linear-gradient(135deg, #7c3aed, #06b6d4);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        margin: 0;
    }

    .hero p {
        color: #94a3b8;
        margin-top: 0.5rem;
        font-size: 1.05rem;
    }

    .badge {
        display: inline-block;
        background: #1e293b;
        border: 1px solid #334155;
        border-radius: 999px;
        padding: 0.25rem 0.85rem;
        font-size: 0.75rem;
        color: #94a3b8;
        margin-bottom: 1.5rem;
    }

    .card {
        background: #161b27;
        border: 1px solid #1e293b;
        border-radius: 12px;
        padding: 1.25rem 1.5rem;
        margin-bottom: 1rem;
    }

    .output-box {
        background: #0f172a;
        border: 1px solid #7c3aed44;
        border-radius: 10px;
        padding: 1.25rem;
        font-family: 'Inter', sans-serif;
        font-size: 0.95rem;
        line-height: 1.7;
        color: #e2e8f0;
        white-space: pre-wrap;
    }

    .stTextArea textarea {
        background: #0f172a !important;
        border: 1px solid #334155 !important;
        border-radius: 8px !important;
        color: #e2e8f0 !important;
        font-family: 'JetBrains Mono', monospace !important;
        font-size: 0.85rem !important;
    }

    .stTextArea textarea:focus {
        border-color: #7c3aed !important;
        box-shadow: 0 0 0 2px #7c3aed22 !important;
    }

    .stButton > button {
        background: linear-gradient(135deg, #7c3aed, #06b6d4) !important;
        color: white !important;
        border: none !important;
        border-radius: 8px !important;
        padding: 0.6rem 1.5rem !important;
        font-weight: 600 !important;
        font-size: 0.95rem !important;
        width: 100%;
        transition: opacity 0.2s !important;
    }

    .stButton > button:hover {
        opacity: 0.9 !important;
    }

    .stSelectbox > div > div {
        background: #0f172a !important;
        border: 1px solid #334155 !important;
        border-radius: 8px !important;
        color: #e2e8f0 !important;
    }

    .stTextInput input {
        background: #0f172a !important;
        border: 1px solid #334155 !important;
        border-radius: 8px !important;
        color: #e2e8f0 !important;
    }

    .stat-row {
        display: flex;
        gap: 1rem;
        margin-bottom: 1rem;
    }

    .stat-pill {
        background: #1e293b;
        border-radius: 6px;
        padding: 0.3rem 0.75rem;
        font-size: 0.8rem;
        color: #94a3b8;
    }

    .stat-pill span {
        color: #7c3aed;
        font-weight: 600;
    }

    label, .stSelectbox label, .stTextArea label {
        color: #94a3b8 !important;
        font-size: 0.85rem !important;
        font-weight: 500 !important;
    }

    hr {
        border-color: #1e293b;
        margin: 1.5rem 0;
    }

    .history-entry {
        border-left: 3px solid #7c3aed44;
        padding-left: 0.75rem;
        margin-bottom: 0.75rem;
        font-size: 0.85rem;
        color: #94a3b8;
    }

    .history-entry strong {
        color: #e2e8f0;
    }
</style>
""", unsafe_allow_html=True)

# Session state init
if "session_count" not in st.session_state:
    st.session_state.session_count = 0
if "history" not in st.session_state:
    st.session_state.history = []
if "api_key" not in st.session_state:
    st.session_state.api_key = ""

FREE_LIMIT = 5

TONE_PROMPTS = {
    "Friendly": "warm, conversational, and community-focused. Use 'we fixed', 'you'll notice', and 'thanks to your reports'. Sound like a dev who loves their players.",
    "Hype": "energetic, exciting, and punchy. Use exclamation points sparingly but effectively. Lead with impact. Make every fix sound like a win.",
    "Professional": "clear, concise, and factual. Bullet points preferred. No fluff. Suitable for enterprise or productivity tools.",
}

PLATFORM_FORMATS = {
    "Steam": "Format for Steam store patch notes. Use plain text with section headers like [h2]Bug Fixes[/h2] and [list][*] items [/list] in Steam BBCode format.",
    "itch.io": "Format for itch.io devlog. Markdown format. Start with a brief 1-sentence intro. Use ## headers and - bullet points.",
    "Discord": "Format for a Discord #updates channel. Start with a header emoji + version. Use bold for section names. Keep it scannable. No markdown headers, just **bold**.",
    "Reddit": "Format for a subreddit post (like r/indiegaming or the game's own sub). Markdown. Friendly opener. Use ## headers and - bullets. End with a call to action.",
}

VERSION_PLACEHOLDER = "v0.9.4"

def generate_patch_notes(git_log: str, tone: str, platform: str, version: str, api_key: str) -> str:
    client = anthropic.Anthropic(api_key=api_key)

    system = f"""You are PatchNote.gg, an AI that converts raw git commit logs into polished, player-friendly patch notes.

Your tone is {TONE_PROMPTS[tone]}

{PLATFORM_FORMATS[platform]}

Rules:
- Group commits into logical categories: Bug Fixes, Improvements, New Features, Balance Changes, Performance
- Skip pure dev commits (refactor, ci, chore, merge, bump version) unless they affect players
- Translate technical language into player-facing language (e.g. "fix null ref in enemy state machine" -> "Fixed enemies sometimes freezing in place")
- Keep it concise. Players skim patch notes.
- If no version is given, omit it from the output
- Never invent features that aren't implied by the commits
- Output ONLY the formatted patch notes, no explanation or preamble"""

    user = f"""Git log:
{git_log}

Version: {version if version else 'unspecified'}
Platform: {platform}
Tone: {tone}

Generate player-friendly patch notes."""

    message = client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=1024,
        system=system,
        messages=[{"role": "user", "content": user}]
    )
    return message.content[0].text


def to_steam_bbcode(text: str) -> str:
    lines = text.split("\n")
    out = []
    for line in lines:
        line = re.sub(r'^## (.+)', r'[h2]\1[/h2]', line)
        line = re.sub(r'^# (.+)', r'[h1]\1[/h1]', line)
        line = re.sub(r'^\s*[-*] (.+)', r'[list][*] \1[/list]', line)
        line = re.sub(r'\*\*(.+?)\*\*', r'[b]\1[/b]', line)
        out.append(line)
    return "\n".join(out)


# UI
st.markdown("""
<div class="hero">
    <h1>🎮 PatchNote.gg</h1>
    <p>Paste your git log. Get player-friendly patch notes in seconds.</p>
</div>
""", unsafe_allow_html=True)

# API Key input
with st.expander("Settings - Anthropic API Key", expanded=st.session_state.api_key == ""):
    api_input = st.text_input(
        "Anthropic API Key",
        value=st.session_state.api_key,
        type="password",
        placeholder="sk-ant-...",
        help="Get your key at console.anthropic.com. Never stored on our servers."
    )
    if api_input:
        st.session_state.api_key = api_input

st.markdown("<hr>", unsafe_allow_html=True)

col1, col2, col3 = st.columns([2, 2, 2])
with col1:
    tone = st.selectbox("Tone", list(TONE_PROMPTS.keys()), index=0)
with col2:
    platform = st.selectbox("Platform", list(PLATFORM_FORMATS.keys()), index=0)
with col3:
    version = st.text_input("Version (optional)", placeholder=VERSION_PLACEHOLDER)

git_log = st.text_area(
    "Paste your git log",
    height=220,
    placeholder="""fix: enemies freeze when player enters water zone
feat: add save slot selection to main menu
perf: reduce load time on level 3 by 40%
fix: controller trigger deadzone not respected in settings
refactor: extract damage calculation to separate module
fix: music continues playing after game over screen
feat: new unlockable character skin - Frost Variant
chore: bump CI Node version to 20
fix: crash when opening inventory with full hotbar""",
    help="Run `git log --oneline -50` in your project and paste the output here."
)

uses_remaining = max(0, FREE_LIMIT - st.session_state.session_count)

st.markdown(f"""
<div style="display:flex; gap:0.75rem; margin:0.5rem 0 1rem;">
    <div class="stat-pill">Uses this session: <span>{st.session_state.session_count}/{FREE_LIMIT}</span></div>
    <div class="stat-pill">Free uses left: <span>{uses_remaining}</span></div>
</div>
""", unsafe_allow_html=True)

generate_disabled = not st.session_state.api_key or not git_log.strip()

if st.button("Generate Patch Notes", disabled=generate_disabled):
    if not st.session_state.api_key:
        st.warning("Enter your Anthropic API key above to get started.")
    elif not git_log.strip():
        st.warning("Paste your git log above.")
    elif st.session_state.session_count >= FREE_LIMIT:
        st.error(f"You've hit the {FREE_LIMIT} free generations limit for this session. Refresh to reset, or upgrade to Pro for unlimited access.")
    else:
        with st.spinner("Translating commits to player language..."):
            try:
                result = generate_patch_notes(
                    git_log, tone, platform, version.strip(), st.session_state.api_key
                )
                st.session_state.session_count += 1
                st.session_state.history.append({
                    "time": datetime.now().strftime("%H:%M"),
                    "version": version or "unspecified",
                    "platform": platform,
                    "tone": tone,
                    "output": result
                })

                st.markdown("### Patch Notes")
                st.markdown(f'<div class="output-box">{result}</div>', unsafe_allow_html=True)

                st.markdown("<br>", unsafe_allow_html=True)
                dcol1, dcol2 = st.columns(2)
                with dcol1:
                    st.download_button(
                        "Download .md",
                        data=result,
                        file_name=f"patchnotes_{version or 'latest'}.md",
                        mime="text/markdown"
                    )
                with dcol2:
                    if platform == "Steam":
                        bbcode = to_steam_bbcode(result)
                        st.download_button(
                            "Download Steam BBCode",
                            data=bbcode,
                            file_name=f"patchnotes_{version or 'latest'}_steam.txt",
                            mime="text/plain"
                        )
                    else:
                        st.download_button(
                            "Download .txt",
                            data=result,
                            file_name=f"patchnotes_{version or 'latest'}.txt",
                            mime="text/plain"
                        )

            except anthropic.AuthenticationError:
                st.error("Invalid API key. Check your key at console.anthropic.com.")
            except anthropic.RateLimitError:
                st.error("Rate limit hit. Wait a moment and try again.")
            except Exception as e:
                st.error(f"Something went wrong: {str(e)}")

elif not st.session_state.api_key:
    st.info("Add your Anthropic API key above to get started. Your key is used directly and never stored.")

# Session history
if st.session_state.history:
    st.markdown("<hr>", unsafe_allow_html=True)
    st.markdown("**Session History**")
    for entry in reversed(st.session_state.history[-5:]):
        preview = entry["output"][:120].replace("\n", " ") + "..."
        st.markdown(f"""
<div class="history-entry">
    <strong>{entry['time']} | {entry['platform']} | {entry['tone']} | {entry['version']}</strong><br>
    {preview}
</div>
""", unsafe_allow_html=True)

# Footer
st.markdown("<hr>", unsafe_allow_html=True)
st.markdown("""
<div style="text-align:center; color:#475569; font-size:0.8rem; padding-bottom:1rem;">
    PatchNote.gg — Built for indie devs who care about their community<br>
    Uses Claude Haiku via your own Anthropic API key
</div>
""", unsafe_allow_html=True)
