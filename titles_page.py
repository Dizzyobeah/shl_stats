import html

import streamlit as st

import db
from counts import team_assets, titles
from ui import conn, fit_iframe, league, ready

key = league()
st.title("League titles")
if not ready(key):
    st.info("Loading the data for the first time, this takes a few minutes. Reload the page then.")
    st.stop()
rows = sorted(titles(db.season_rows(conn(), key)).items(), key=lambda kv: (-kv[1]["titles"], kv[1]["seasons"][0]))
assets, top = team_assets(conn()), rows[0][1]["titles"]
st.caption("Ranked 1st when the season ended (season in progress excluded). Updated daily.")


def row(tid, t):  # same look as the race: team-coloured bar, logo at its tip, count after it
    a = assets.get(tid, {"colour": "#888", "logo": None})
    logo = f'<img src="{a["logo"]}">' if a["logo"] else f'<i style="background:{a["colour"]}"></i>'
    return (f'<div class="r" title="{html.escape(", ".join(t["seasons"]))}"><span class="n">{html.escape(t["name"])}</span>'
            f'<div class="t"><b style="width:{t["titles"] / top * 100}%;background:{a["colour"]}"></b>{logo}<em>{t["titles"]}</em></div></div>')


# Rows share the iframe height, so the list fits any screen (same approach as the race page).
doc = f"""<style>
html,body{{margin:0;height:100%;overflow:hidden;background:#121110;color:#f2f0ee;font:14px system-ui,sans-serif}}
#c{{display:flex;flex-direction:column;height:100%;gap:4px}}
.r{{flex:1;min-height:0;display:flex;align-items:center;gap:12px;font-size:clamp(11px,2.6vh,28px)}}
.n{{width:16%;text-align:right}}
@media(max-width:640px){{.n{{width:30%}}.r{{gap:6px}}}}
.t{{flex:1;height:80%;display:flex;align-items:center;gap:6px;min-width:0}}
.t b{{height:100%;border-radius:4px;flex:none;max-width:calc(100% - 8em)}}
.t img,.t i{{height:100%;aspect-ratio:1;object-fit:contain;flex:none}}
.t em{{font-style:normal;font-weight:700;padding-left:4px}}
</style><div id="c">{"".join(row(k, v) for k, v in rows)}</div>"""
fit_iframe()
st.iframe(doc, height=600)
