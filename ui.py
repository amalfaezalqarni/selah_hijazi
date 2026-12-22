"""الشكل (مأخوذ من بروتوتايب SELAH) وعناصر الواجهة المشتركة."""
import html
import plotly.graph_objects as go
import streamlit as st
from i18n import lang, t

BLUE, GREEN, YELLOW, RED, NAVY = "#1672E8", "#36B878", "#F2A23A", "#E34D59", "#142A3E"
TONE = {"green": ("#e7f7ef", "#2d9d69"), "blue": ("#eaf2fc", "#3475bb"), "red": ("#fdecef", "#d84c5a"),
        "orange": ("#fff3e2", "#c78223"), "gray": ("#f1f3f6", "#738092")}


def style():
    d, side = ("rtl", "right") if lang() == "ar" else ("ltr", "left")
    st.markdown(f"""<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700&family=IBM+Plex+Sans+Arabic:wght@400;600;700&display=swap');
.stApp {{direction:{d}; text-align:{side}; background:#F3F5F8}}
.stApp p, .stApp h1, .stApp h2, .stApp h3, .stApp button, .stApp input, .card {{font-family:Inter,'IBM Plex Sans Arabic',sans-serif}}
h1,h2,h3 {{text-align:{side} !important; color:#263445}}
h1 {{font-size:1.6rem !important; padding-bottom:0 !important}} h3 {{font-size:1rem !important}}
.js-plotly-plot, [data-testid="stDataFrame"] {{direction:ltr}}
[data-testid="stSidebar"] {{background:{NAVY}}}
[data-testid="stSidebar"] p, [data-testid="stSidebar"] label, [data-testid="stSidebar"] span {{color:#d4deea}}
[data-testid="stSidebar"] button {{background:transparent;border:0;justify-content:flex-start;width:100%}}
[data-testid="stSidebar"] button[kind="primary"] {{background:{BLUE}}}
[data-testid="stSidebar"] button:hover {{background:#1f3b56}}
[data-testid="stVerticalBlockBorderWrapper"] {{background:#fff;border-radius:8px}}
.brand {{color:#fff;font-weight:700;font-size:20px;border-bottom:1px solid #2b4258;padding-bottom:10px}}
.brand small {{display:block;font-size:10px;color:#92a5b9;font-weight:400}}
.card {{background:#fff;border:1px solid #E4E9EF;border-radius:8px;padding:12px 14px;margin-bottom:8px}}
.card small {{color:#7A8795}} .card b {{display:block;font-size:1.6rem;color:#23364a}}
.badge {{display:inline-block;padding:2px 9px;border-radius:10px;font-size:12px;font-weight:600}}
.row {{display:flex;justify-content:space-between;gap:8px;padding:6px 0;border-bottom:1px solid #f0f2f5;font-size:13px}}
.bubble {{background:#f0f4fa;border-radius:8px;padding:8px 11px;margin-bottom:8px}}
.bubble.agent {{background:#e2f3e9}} .bubble small {{color:#64758a;display:block}}
.word {{display:inline-block;margin:3px;padding:3px 10px;border-radius:8px;border-bottom:4px solid}}
.kw {{display:inline-block;margin:3px;padding:3px 9px;border-radius:10px;background:#f8e9e9;color:#bc625c;font-size:12px}}
</style>""", unsafe_allow_html=True)


def esc(x):
    return html.escape(str(x))


def page_head(title, subtitle=""):
    st.title(title)
    if subtitle:
        st.caption(subtitle)


def badge(text, tone="gray"):
    bg, fg = TONE[tone]
    return f'<span class="badge" style="background:{bg};color:{fg}">{esc(text)}</span>'


def block(html_text):
    st.markdown(html_text, unsafe_allow_html=True)


def level(s):
    if s >= 70:
        return RED, t("غاضب / زعلان", "Angry / upset")
    if s >= 40:
        return YELLOW, t("الوضع عادي", "Neutral")
    return GREEN, t("راضي", "Satisfied")


def stat_cards(items):
    for col, (title, value, color) in zip(st.columns(len(items)), items):
        col.markdown(f'<div class="card" style="border-top:4px solid {color}"><small>{esc(title)}</small>'
                     f'<b>{esc(value)}</b></div>', unsafe_allow_html=True)


def chart(fig, height=250, key=None):
    fig.update_layout(height=height, margin=dict(l=10, r=10, t=10, b=10), paper_bgcolor="rgba(0,0,0,0)",
                      plot_bgcolor="#fff", font=dict(size=11))
    st.plotly_chart(fig, width="stretch", key=key, config={"displayModeBar": False})


def heartbeat(labels, scores, key, x_title=None, times=None):
    x, y = [], []
    for i, s in enumerate(scores):
        x += [i - .45, i - .2, i - .1, i, i + .12, i + .25, i + .45]
        y += [10, 10, 5, s, 2, 10, 10]
    fig = go.Figure()
    for lo, hi, c in [(0, 40, GREEN), (40, 70, YELLOW), (70, 105, RED)]:
        fig.add_hrect(y0=lo, y1=hi, fillcolor=c, opacity=.10, line_width=0)
    fig.add_scatter(x=x, y=y, mode="lines", line=dict(color=BLUE, width=2), hoverinfo="skip")
    hover = [f"{html.escape(str(w))}<br>{s:.0f}/100 · {level(s)[1]}" + (f"<br>{times[i]:.1f}s" if times else "")
             for i, (w, s) in enumerate(zip(labels, scores))]
    fig.add_scatter(x=list(range(len(scores))), y=scores, mode="markers", text=hover, hoverinfo="text",
                    marker=dict(size=11, color=[level(s)[0] for s in scores]))
    fig.update_layout(height=380, showlegend=False, margin=dict(l=10, r=10, t=10, b=10),
                      plot_bgcolor="#fff", paper_bgcolor="rgba(0,0,0,0)",
                      yaxis=dict(range=[0, 105], title=t("مستوى الغضب", "Anger level")),
                      xaxis=dict(title=x_title or t("الكلمات", "Words"), tickvals=list(range(len(labels))),
                                 ticktext=labels, range=[-.5, min(len(labels), 30) - .5],
                                 rangeslider=dict(visible=len(labels) > 30)))
    st.plotly_chart(fig, key=key, width="stretch")


def colored_words(words, scores):
    st.markdown("".join(
        f'<span class="word" style="border-color:{level(s)[0]};background:{level(s)[0]}22">{html.escape(w)}</span>'
        for w, s in zip(words, scores)), unsafe_allow_html=True)
