import json
import math
import os
import re
from pathlib import Path
from urllib.parse import quote, urlparse

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import requests
import streamlit as st

import market_data as md

ROOT = Path(__file__).parent
BLUE, ORANGE, AQUA, GREY = "#257de0", "#f47230", "#00b894", "#8c8c88"

CORPORATE = "Corporate chain"
INVESTOR = "PE / VC-backed"
UNCONFIRMED = "Unconfirmed owner"
INDEPENDENT = "No owner found"
GROUP_COLORS = {CORPORATE: BLUE, INVESTOR: ORANGE, UNCONFIRMED: GREY, INDEPENDENT: AQUA}


def show(fig: go.Figure, height: int = 400, **layout):
    fig.update_layout(height=height, margin=dict(l=0, r=16, t=48, b=0), **layout)
    st.plotly_chart(fig, width="stretch")


def plain(text) -> str:
    """Escape Markdown so outside text (news headlines) can't change the page."""
    return re.sub(r"([\\`*_{}\[\]()#+!|$~<>:])", r"\\\1", " ".join(str(text or "").split()))


# --- clinic data ---------------------------------------------------------------

@st.cache_data
def load_clinics() -> pd.DataFrame:
    df = pd.read_csv(ROOT / "data" / "clinics_clean.csv")
    text = ["address", "phone", "website", "parent_company"]
    df[text] = df[text].fillna("")
    return df


@st.cache_data
def load_build_report() -> dict:
    return json.loads((ROOT / "data" / "build_report.json").read_text())


def ownership_group(df: pd.DataFrame, trust_name_matches: bool) -> pd.Series:
    group = df["ownership_type"].map({
        "Corporate Chain": CORPORATE,
        "Private Equity": INVESTOR,
        "Venture Capital": INVESTOR,
        "Independent": INDEPENDENT,
    })
    if not trust_name_matches:
        group = group.mask(df["ownership_evidence"] == "Name match only", UNCONFIRMED)
    return group


def owned_share(df: pd.DataFrame) -> tuple[float, float]:
    """Share with a corporate or investor owner: (supported by evidence, including name-only matches)."""
    owned = df["ownership_type"] != "Independent"
    supported = owned & (df["ownership_evidence"] != "Name match only")
    return supported.mean(), owned.mean()


# --- pages ---------------------------------------------------------------------

def market_overview():
    st.header("Market Overview")
    clinics = load_clinics()
    low, high = owned_share(clinics)
    spend, homes = md.VET_SPENDING, md.PET_HOUSEHOLDS_M

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("US vet care spending, 2024", f"${spend[2024]}B", f"{spend[2024] / spend[2023] - 1:+.1%} vs 2023")
    c2.metric("US households with a pet, 2025", f"{homes[2025]}M", f"{homes[2025] - homes[2024]:+d}M vs 2024")
    c3.metric("Vet clinics mapped here", f"{len(clinics):,}")
    c4.metric("Corporate or investor-owned", f"{low:.0%} to {high:.0%}",
              help="The low figure counts only owners supported by evidence. The high figure adds clinics "
                   "matched to an owner by name alone.")

    st.caption(
        f"Spending: [APPA]({md.APPA_STATS}), vet care and product sales. Pet ownership: [APPA]({md.APPA_2026}). "
        f"The US has roughly {md.US_PRACTICES:,} practices (AVMA, cited by [Orbital]({md.ORBITAL})), so this map "
        "is a large sample, not a full count.")


def market_trends():
    st.header("Market Trends")

    years = list(md.VET_SPENDING)
    fig = go.Figure(go.Bar(
        x=[f"{y} (proj.)" if y in md.VET_SPENDING_PROJECTED else str(y) for y in years],
        y=list(md.VET_SPENDING.values()),
        marker_color=[GREY if y in md.VET_SPENDING_PROJECTED else BLUE for y in years],
        text=[f"${v:.1f}B" for v in md.VET_SPENDING.values()], textposition="outside", cliponaxis=False,
        hovertemplate="%{x}: %{text}<extra></extra>",
    ))
    show(fig, title="US vet care and product sales", bargap=0.35, yaxis=dict(visible=False), xaxis_type="category")
    st.caption(f"Source: [APPA]({md.APPA_STATS}) and its annual releases. 2020 is derived from the reported 2021 growth rate.")

    left, right = st.columns(2)
    with left:
        dogs = md.DOG_HOUSEHOLDS
        fig = go.Figure(go.Bar(
            x=list(dogs), y=list(dogs.values()), marker_color=BLUE,
            text=[f"{v:g}M" for v in dogs.values()], textposition="outside", cliponaxis=False,
            hovertemplate="%{x}: %{text}<extra></extra>"))
        show(fig, title="US households with a dog", bargap=0.45, yaxis=dict(visible=False), xaxis_type="category")
        st.caption(f"Source: APPA National Pet Owners Survey, by survey period ([latest]({md.APPA_2026})).")
    with right:
        seg = md.SEGMENTS_UNSOURCED
        fig = go.Figure(go.Bar(
            x=list(seg.values()), y=list(seg), orientation="h", marker_color=GREY,
            text=[f"{v}%" for v in seg.values()], textposition="outside", cliponaxis=False,
            hovertemplate="%{y}: %{text}<extra></extra>"))
        show(fig, title="Market segments (unsourced estimate)", bargap=0.45,
             xaxis=dict(visible=False), yaxis=dict(autorange="reversed"))
        st.caption("⚠️ No source is on file for this split. Don't quote it until one is added.")


def clinic_map():
    st.header("US Veterinary Clinic Map")
    clinics = load_clinics()

    c1, c2, c3 = st.columns(3)
    states = c1.multiselect("State", sorted(clinics["state"].unique()), placeholder="All states")
    owners = c2.multiselect("Owner", sorted(set(clinics["owner"]) - {"Independent"}, key=str.lower), placeholder="All owners")
    groups = c3.multiselect("Ownership", list(GROUP_COLORS), placeholder="All types")
    c4, c5, c6 = st.columns(3)
    search = c4.text_input("Clinic name or address", placeholder="Search")
    emergency = c5.checkbox("Emergency and specialty only")
    trust = c6.checkbox("Accept name-only owner matches",
                        help="Off: a clinic linked to an owner only by a similar name is shown as unconfirmed.")

    df = clinics.assign(group=ownership_group(clinics, trust))
    if states:
        df = df[df["state"].isin(states)]
    if owners:
        df = df[df["owner"].isin(owners)]
    if groups:
        df = df[df["group"].isin(groups)]
    if emergency:
        df = df[df["is_emergency_specialty"]]
    if search.strip():
        term = search.strip()
        df = df[df["name"].str.contains(term, case=False, regex=False)
                | df["address"].str.contains(term, case=False, regex=False)]
    if df.empty:
        st.warning("No clinics match these filters.")
        return

    counts = df["group"].value_counts()
    for col, (label, n) in zip(st.columns(5), [("Clinics shown", len(df))] + [(g, counts.get(g, 0)) for g in GROUP_COLORS]):
        col.metric(label, f"{n:,}", f"{n / len(df):.0%}" if label in GROUP_COLORS else None,
                   delta_color="off", delta_arrow="off")

    whole_country = not (states or owners or search.strip())
    fig = px.scatter_map(
        df, lat="lat", lon="lon", color="group", color_discrete_map=GROUP_COLORS,
        category_orders={"group": list(GROUP_COLORS)[::-1]},  # last is drawn on top
        hover_name="name",
        hover_data={"owner": True, "parent_company": True, "ownership_evidence": True, "address": True,
                    "group": False, "lat": False, "lon": False},
        labels={"owner": "Owner", "parent_company": "Parent", "ownership_evidence": "Evidence", "address": "Address"},
        map_style="open-street-map", height=640)
    if whole_country:
        fig.update_layout(map=dict(center=dict(lat=38.5, lon=-96.5), zoom=3.1))
    else:
        pad = 0.15
        fig.update_layout(map=dict(
            center=dict(lat=(df["lat"].min() + df["lat"].max()) / 2, lon=(df["lon"].min() + df["lon"].max()) / 2),
            zoom=zoom_for(max(df["lat"].max() - df["lat"].min(), (df["lon"].max() - df["lon"].min()) * 0.6) + pad)))
    fig.update_traces(marker=dict(size=5 if len(df) > 3000 else 9, opacity=0.8))
    fig.update_layout(margin=dict(l=0, r=0, t=0, b=0), legend=dict(title=None, orientation="h", y=1.05, x=0, traceorder="reversed"))
    st.plotly_chart(fig, width="stretch", config={"scrollZoom": True})

    left, right = st.columns(2)
    named = df[~df["group"].isin([INDEPENDENT])]
    if not named.empty:
        with left:
            top = named["owner"].value_counts().head(10).index
            table = named[named["owner"].isin(top)].groupby(["owner", "group"]).size().unstack(fill_value=0)
            fig = go.Figure([
                go.Bar(y=top, x=table.reindex(top)[g], name=g, orientation="h",
                       marker=dict(color=c, line=dict(color="white", width=1)),
                       hovertemplate="%{y}: %{x:,}<extra>" + g + "</extra>")
                for g, c in GROUP_COLORS.items() if g in table])
            show(fig, title="Largest owners by clinics shown", barmode="stack", bargap=0.35,
                 yaxis=dict(autorange="reversed"), legend=dict(orientation="h", y=-0.1))
    by_state = df.groupby("state").agg(n=("name", "size"),
                                       share=("group", lambda s: s.isin([CORPORATE, INVESTOR]).mean()))
    by_state = by_state[by_state["n"] >= 50].sort_values("share", ascending=False).head(10)
    if len(by_state) > 1 and not (owners or groups):
        with right:
            fig = go.Figure(go.Bar(
                y=by_state.index, x=by_state["share"], orientation="h", marker_color=BLUE, customdata=by_state["n"],
                text=[f"{v:.0%}" for v in by_state["share"]], textposition="outside", cliponaxis=False,
                hovertemplate="%{y}: %{text} of %{customdata:,} clinics<extra></extra>"))
            show(fig, title="Highest corporate or investor share by state", bargap=0.35,
                 xaxis=dict(visible=False), yaxis=dict(autorange="reversed"))
            st.caption("States with at least 50 clinics shown." + ("" if trust else " Unconfirmed owners are not counted."))

    table = df[["name", "address", "state", "phone", "website", "owner", "parent_company", "group", "ownership_evidence"]]
    st.dataframe(table, width="stretch", hide_index=True, column_config={
        "name": "Clinic", "address": "Address", "state": "State", "phone": "Phone",
        "website": st.column_config.LinkColumn("Website"), "owner": "Owner", "parent_company": "Parent",
        "group": "Ownership", "ownership_evidence": "Evidence"})
    st.download_button("Download these clinics (CSV)", table.to_csv(index=False).encode("utf-8-sig"), "vet_clinics.csv", "text/csv")

    report = load_build_report()
    with st.expander("How reliable is the ownership data?"):
        st.markdown(f"""
- **Company list**: the clinic appears to come from the owner's own list of locations.
- **Brand match**: the clinic's website or name carries the owner's brand.
- **Name match only**: an owner was assigned in the original data, but nothing else in the row supports it.
  Some are right; many are unrelated clinics with common names. They show as *{UNCONFIRMED}* unless you accept them.
- **No owner found**: probably independent, but some may be owned by a group that keeps the original clinic name.

The original file had {report['raw_rows']:,} rows. {report['corrections']['duplicate_listings_merged']:,} duplicate
listings were merged and {sum(report['excluded'].values()):,} rows that aren't US vet clinics were removed.
""")


def zoom_for(span_degrees: float) -> float:
    return max(2.5, min(12.0, 8.3 - math.log2(span_degrees)))


def competitive_landscape():
    st.header("Competitive Landscape")
    st.markdown("Key players in veterinary health technology")
    df = pd.DataFrame(md.COMPETITORS)
    c1, c2 = st.columns(2)
    status = c1.multiselect("Status", sorted(df["Status"].unique()), placeholder="All")
    focus = c2.multiselect("Focus", sorted(df["Focus"].unique()), placeholder="All")
    if status:
        df = df[df["Status"].isin(status)]
    if focus:
        df = df[df["Focus"].isin(focus)]
    if df.empty:
        st.warning("No companies match these filters.")
        return
    st.dataframe(df, width="stretch", hide_index=True,
                 column_config={"Founded": st.column_config.NumberColumn(format="%d")})


@st.cache_data(ttl=86400, show_spinner="Loading Google Trends")
def get_trends(keywords: tuple[str, ...]) -> pd.DataFrame:
    from pytrends.request import TrendReq
    trends = TrendReq(hl="en-US", tz=360, timeout=(5, 20))
    trends.build_payload(list(keywords), timeframe="today 12-m", geo="US")
    return trends.interest_over_time()


def google_trends():
    st.header("Google Search Trends")
    options = ["Pointer Health", "veterinary telehealth", "pet diagnostics", "pet wellness", "animal hospital",
               "dog health", "cat health", "pet wearable", "veterinary AI", "pet preventive care"]
    chosen = st.multiselect("Search terms to compare (up to 5)", options, default=["Pointer Health"], max_selections=5)
    if not chosen:
        st.info("Select at least one search term.")
        return
    try:
        data = get_trends(tuple(sorted(chosen)))
    except Exception:  # pytrends is unofficial and raises many error types
        link = "https://trends.google.com/trends/explore?geo=US&q=" + quote(",".join(chosen))
        st.warning("Google Trends didn't return data. It often limits automated requests, so try again later "
                   f"or [open this comparison on Google Trends]({link}).")
        return
    if data.empty:
        st.info("Google Trends has too little search volume for these terms.")
        return
    palette = [BLUE, ORANGE, AQUA, "#6a4ce2", "#f2a600"]
    fig = go.Figure([
        go.Scatter(x=data.index, y=data[k], mode="lines", name=k, line=dict(width=2, color=palette[options.index(k) % 5]))
        for k in chosen if k in data])
    if len({t.line.color for t in fig.data}) < len(fig.data):  # two chosen terms share a slot
        for trace, color in zip(fig.data, palette):
            trace.line.color = color
    show(fig, 450, title="US search interest, past 12 months", hovermode="x unified", showlegend=True,
         yaxis=dict(title="Interest (100 = peak)", rangemode="tozero"), legend=dict(orientation="h", y=-0.15))


def news_api_key() -> str:
    key = os.environ.get("NEWS_API_KEY", "")
    if not key:
        try:
            key = st.secrets.get("NEWS_API_KEY", "")
        except FileNotFoundError:
            pass
    return key


@st.cache_data(ttl=3600, show_spinner="Loading news")
def get_news(query: str, _key: str) -> list[dict]:
    # The key goes in a header: in the URL, a connection error would print it on the page.
    response = requests.get(
        "https://newsapi.org/v2/everything",
        params={"q": query, "language": "en", "sortBy": "publishedAt", "pageSize": 10},
        headers={"X-Api-Key": _key}, timeout=10)
    response.raise_for_status()  # raising also stops a failure from being cached for an hour
    return response.json().get("articles", [])


def industry_news():
    st.header("Latest Veterinary Industry News")
    topic = st.selectbox("Topic", [
        "veterinary health industry", "animal health technology", "pet diagnostics", "veterinary pharmaceuticals",
        "veterinary health care", "North American veterinary market", "veterinary services", "veterinary research",
        "veterinary education", "veterinary telemedicine"])
    key = news_api_key()
    if not key:
        st.info("News needs a NewsAPI.org key. Set NEWS_API_KEY as an environment variable or a Streamlit secret.")
        return
    try:
        articles = get_news(topic, key)
    except requests.HTTPError as e:
        reason = {401: "The NewsAPI key was rejected.", 426: "This NewsAPI plan doesn't allow requests from a hosted site.",
                  429: "The NewsAPI request limit has been reached."}.get(e.response.status_code, "NewsAPI returned an error.")
        st.error(reason)
        return
    except (requests.RequestException, ValueError):
        st.error("NewsAPI couldn't be reached. Please try again later.")
        return
    if not articles:
        st.info("No news articles found for this topic.")
        return
    for a in articles:
        st.subheader(plain(a.get("title") or "Untitled"), anchor=False)
        source = (a.get("source") or {}).get("name") or "Unknown source"
        st.caption(f"{plain(source)} | {(a.get('publishedAt') or '')[:10]}")
        if a.get("description"):
            st.markdown(plain(a["description"]))
        url = a.get("url") or ""
        if urlparse(url).scheme in ("http", "https"):
            st.link_button("Read full article", url)
        st.divider()
    st.caption("Source: NewsAPI.org")


PAGES = {
    "Market Overview": market_overview,
    "Market Trends": market_trends,
    "Clinic Map": clinic_map,
    "Competitive Landscape": competitive_landscape,
    "Google Trends": google_trends,
    "Industry News": industry_news,
}


def main():
    st.set_page_config(page_title="US Veterinary Health Market Dashboard", page_icon="🐾", layout="wide")
    st.sidebar.title("Pointer Health")
    st.sidebar.markdown("Veterinary Market Intelligence")
    st.sidebar.divider()
    page = st.sidebar.radio("Navigate to:", list(PAGES))
    st.title("US Veterinary Health Market Dashboard")
    PAGES[page]()


main()
