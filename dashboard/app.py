"""Dost dashboard (plan section 9.5).

    streamlit run dashboard/app.py
    streamlit run dashboard/app.py -- --db data/sample.db    # look at another database

Live data and controls go through the API of the running Dost program; history and
charts are read from its database. The dashboard never touches the USB port.
The theme is in .streamlit/config.toml, the shared look in dashboard/ui.py.
"""

from __future__ import annotations

import streamlit as st

import ui
from views import analytics, controls, guide, overview, settings, sidebar

st.set_page_config(page_title="Dost", page_icon=":material/sentiment_satisfied:", layout="wide")
ui.inject()
sidebar.render()

page = st.navigation([
    st.Page(overview.page, title="Overview", url_path="overview", default=True),
    st.Page(controls.page, title="Controls", url_path="controls"),
    st.Page(analytics.page, title="Analytics", url_path="analytics"),
    st.Page(guide.page, title="Guide", url_path="guide"),
    st.Page(settings.page, title="Settings", url_path="settings"),
], position="top")
page.run()
