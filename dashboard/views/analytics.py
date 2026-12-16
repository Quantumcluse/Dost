"""Analytics: totals, the room over time, and how Dost has been used."""

from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st

import ui
from source import CFG, query
from ui import INDIGO, INK, LINE, MUTED, PEACH, esc

REFRESH_S = 5


def _soft(chart):
    """Quiet axes and grid, so the data stands out."""
    return chart.configure(font="Manrope", background="transparent").configure_axis(
        gridColor="#f0eee8", domain=False, tickColor=LINE, labelColor=MUTED, titleColor=MUTED,
        labelFontSize=11, titleFontSize=11, titleFontWeight=600, labelPadding=6,
    ).configure_view(stroke=None)


def _line(df: pd.DataFrame, column: str, label: str, color: str, unit: str,
          height: int = 190, rule=None) -> alt.Chart:
    lo, hi = df[column].min(), df[column].max()
    pad = max(1.0, (hi - lo) * 0.15)
    scale = alt.Scale(domain=[lo - pad, hi + pad] if rule is None else
                      [min(lo, rule) - pad, max(hi, rule) + pad])
    base = alt.Chart(df, height=height)
    area = base.mark_area(color=color, opacity=0.08, interpolate="monotone").encode(
        x="time:T", y=alt.Y(f"{column}:Q", scale=scale), y2=alt.datum(scale.domain[0]))
    line = base.mark_line(color=color, strokeWidth=2, interpolate="monotone").encode(
        x=alt.X("time:T", title=None, axis=alt.Axis(format="%H:%M", tickCount=8, grid=False)),
        y=alt.Y(f"{column}:Q", title=unit, scale=scale, axis=alt.Axis(tickCount=4)),
        tooltip=[alt.Tooltip("time:T", title="Time", format="%d %b %H:%M"),
                 alt.Tooltip(f"{column}:Q", title=label, format=".1f")],
    )
    layers = [area, line]
    if rule is not None:
        layers.append(alt.Chart(pd.DataFrame({"y": [rule]})).mark_rule(
            color=MUTED, strokeDash=[4, 4], strokeWidth=1).encode(y="y:Q"))
        layers.append(alt.Chart(pd.DataFrame({"y": [rule], "t": [f"Dark below {rule}"]})).mark_text(
            align="left", dx=4, dy=-7, color=MUTED, fontSize=11).encode(
            y="y:Q", x=alt.value(0), text="t:N"))
    return alt.layer(*layers)


def _bars(df: pd.DataFrame, name: str, amount: str, title: str, fmt: str) -> alt.LayerChart:
    base = alt.Chart(df, height=alt.Step(32)).encode(
        x=alt.X(f"{amount}:Q", title=title, axis=alt.Axis(tickCount=4, format="~g")),
        y=alt.Y(f"{name}:N", title=None, sort="-x", axis=alt.Axis(grid=False, labelColor=INK)),
        tooltip=[alt.Tooltip(f"{name}:N", title="Name"),
                 alt.Tooltip(f"{amount}:Q", title=title, format=fmt)],
    )
    return (base.mark_bar(color=INDIGO, size=16, cornerRadiusEnd=4)
            + base.mark_text(align="left", dx=6, color=MUTED, fontWeight=600).encode(
                text=alt.Text(f"{amount}:Q", format=fmt)))


def _card(key: str, icon: str, tone: str, title: str, sub: str, df: pd.DataFrame, make):
    with st.container(key=f"card_{key}"):
        ui.html(ui.card_title(icon, tone, title, sub))
        if df.empty:
            ui.html('<div class="empty">No data yet.</div>')
        else:
            st.altair_chart(_soft(make(df)), width="stretch")


def _kpis():
    totals = query("""SELECT count(*) AS n,
                             avg(response_ms) AS ms,
                             (SELECT command FROM interactions WHERE command IS NOT NULL
                              GROUP BY command ORDER BY count(*) DESC LIMIT 1) AS top
                      FROM interactions WHERE source != 'idle'""")
    readings = query("SELECT count(*) AS n FROM sensor_readings")
    n = int(totals["n"][0]) if not totals.empty else 0
    ms = totals["ms"][0] if not totals.empty else None
    top = totals["top"][0] if not totals.empty else None
    r = int(readings["n"][0]) if not readings.empty else 0
    items = [
        ("chat", "indigo", "Commands", f"{n:,}", "spoken or typed"),
        ("bolt", "peach", "Average response", "–" if ms is None or pd.isna(ms) else f"{ms:.0f} ms",
         "from your words to Dost's face"),
        ("spark", "lavender", "Most asked", ui.COMMAND_NAME.get(top, top or "–"), "type of command"),
        ("sun", "sage", "Readings saved", f"{r:,}", "one every second"),
    ]
    ui.html('<div class="kpis">' + "".join(
        f'<div class="kpi"><div style="display:flex;justify-content:space-between;align-items:center">'
        f'<span class="d-label">{esc(label)}</span>{ui.badge(ic, tone)}</div>'
        f'<div class="kpi-value">{esc(value)}</div><div class="kpi-sub">{esc(sub)}</div></div>'
        for ic, tone, label, value, sub in items) + "</div>")


@st.fragment(run_every=REFRESH_S)
def _body():
    _kpis()
    # one point a minute, from the last day of readings (one row a second)
    room = query("""SELECT substr(ts, 1, 16) AS time, avg(temp) AS temp, avg(hum) AS hum,
                           avg(light) AS light
                    FROM sensor_readings
                    WHERE id > (SELECT max(id) FROM sensor_readings) - 86400
                    GROUP BY 1 ORDER BY 1""")
    if not room.empty:
        room["time"] = pd.to_datetime(room["time"])

    left, right = st.columns(2, gap="medium")
    with left:
        _card("temp", "thermo", "peach", "Temperature", "Average per minute, last 24 hours", room,
              lambda df: _line(df, "temp", "Temperature", PEACH, "°C"))
    with right:
        _card("hum", "drop", "sky", "Humidity", "Average per minute, last 24 hours", room,
              lambda df: _line(df, "hum", "Humidity", INDIGO, "%"))
    _card("light", "sun", "sand", "Light", "Average per minute, last 24 hours", room,
          lambda df: _line(df, "light", "Light", INDIGO, "Light (0–4095)", height=170,
                           rule=CFG["room"]["dark_light"]))

    left, right = st.columns(2, gap="medium")
    with left:
        df = query("""SELECT command, count(*) AS n FROM interactions
                      WHERE command IS NOT NULL GROUP BY command""")
        if not df.empty:
            df["command"] = df["command"].map(lambda c: ui.COMMAND_NAME.get(c, c))
        _card("commands", "chart", "indigo", "Commands by type", "Everything asked so far", df,
              lambda d: _bars(d, "command", "n", "Commands", "d"))
    with right:
        df = query("""SELECT face, count(*) AS n FROM interactions
                      WHERE face IS NOT NULL GROUP BY face""")
        if not df.empty:
            df["face"] = df["face"].str.capitalize()
        _card("faces", "face", "rose", "Faces shown", "Including ones Dost made by itself", df,
              lambda d: _bars(d, "face", "n", "Times shown", "d"))

    df = query("""SELECT command, avg(response_ms) / 1000 AS seconds FROM interactions
                  WHERE response_ms IS NOT NULL AND command IS NOT NULL GROUP BY command""")
    if not df.empty:
        df["command"] = df["command"].map(lambda c: ui.COMMAND_NAME.get(c, c))
    _card("speed", "clock", "lavender", "Average response time", "Seconds, by type of command", df,
          lambda d: _bars(d, "command", "seconds", "Seconds", ".2f"))


def page():
    ui.page_head("Analytics", "How Dost has been used, and how your room has been.", "Dost")
    _body()
