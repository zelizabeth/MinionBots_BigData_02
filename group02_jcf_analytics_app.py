"""
group02_jcf_analytics_app.py  -  PHASE 4: Interactive layer-by-layer UI (Streamlit)
===================================================================================
Design: "Medallion Journey" - the pipeline itself is the navigation.
A live flow diagram (Raw -> Bronze -> Silver -> Gold) with row counts sits at the top;
each stage opens its own view. Layers are colour-coded bronze / silver / gold.

Run:   streamlit run group02_jcf_analytics_app.py
(Run the Bronze, Silver and Gold notebooks first and close their connections.)

OWNERS:  Bronze view -> Sha Morgan | Silver view -> Danielle Simpson | Gold view -> Michalea Banton
"""
from pathlib import Path

import altair as alt
import duckdb
import pandas as pd
import streamlit as st

GROUP_ID = "group02"
BRONZE, SILVER, GOLD = f"{GROUP_ID}_bronze", f"{GROUP_ID}_silver", f"{GROUP_ID}_gold"
APP_DIR = Path(__file__).resolve().parent
WAREHOUSE_DB = APP_DIR / f"{GROUP_ID}_jcf.duckdb"
DATA_DIR = next((APP_DIR / d for d in (f"{GROUP_ID}_data", "jcf_data") if (APP_DIR / d).exists()), None)
HIGH_DATE = "9999-12-31 23:59:59"

# Layer palette (metallic gradients)
THEME = {
    "Raw":    {"c1": "#475569", "c2": "#94a3b8", "accent": "#64748b", "icon": "📂", "tag": "Source files"},
    "Bronze": {"c1": "#7a4419", "c2": "#cd7f32", "accent": "#b5651d", "icon": "🥉", "tag": "Raw landing + audit"},
    "Silver": {"c1": "#5f6b78", "c2": "#c9d1d9", "accent": "#7d8a97", "icon": "🥈", "tag": "Cleaned + SCD Type 2"},
    "Gold":   {"c1": "#8a6100", "c2": "#f2c94c", "accent": "#c99a06", "icon": "🥇", "tag": "Star schema + analytics"},
}

st.set_page_config(page_title=f"JCF Medallion Journey - {GROUP_ID}", page_icon="🏅", layout="wide")


#--------------------------------------------------- Data helpers ---------------------------------------------------
def get_connection(read_only: bool = True):
    return duckdb.connect(str(WAREHOUSE_DB), read_only=read_only)


@st.cache_data(ttl=60)
def q(sql: str, params: tuple = ()) -> pd.DataFrame:
    """Run a read-only query against the warehouse (cached for 60 s)."""
    con = get_connection(read_only=True)
    try:
        return con.execute(sql, list(params)).df()
    finally:
        con.close()


def tables_in(schema: str) -> list[str]:
    return q("SELECT table_name FROM information_schema.tables WHERE table_schema = ? "
            "ORDER BY table_name", (schema,))["table_name"].tolist()


def count(schema: str, table: str):
    """Row count of a table, or None if it does not exist yet."""
    if table not in tables_in(schema):
        return None
    return int(q(f"SELECT COUNT(*) AS n FROM {schema}.{table}")["n"].iloc[0])


@st.cache_data(ttl=300)
def raw_counts() -> dict:
    """Row counts straight from the source files (before Bronze)."""
    out = {"fines": None, "crime": None, "persons": None, "cdc": None}
    if DATA_DIR is None:
        return out
    con = duckdb.connect()
    try:
        f = DATA_DIR / "jcf_traffic_fines.csv"
        if f.exists():
            out["fines"] = con.execute(
                f"SELECT COUNT(*) FROM read_csv('{f.as_posix()}', header=true, all_varchar=true)").fetchone()[0]
        j = DATA_DIR / "jcf_division_crime_stats.json"
        if j.exists():
            out["crime"] = con.execute(
                f"SELECT COUNT(*) FROM read_json('{j.as_posix()}', format='array')").fetchone()[0]
        d = DATA_DIR / "jcf_persons_operational.duckdb"
        if d.exists():
            con.execute(f"ATTACH '{d.as_posix()}' AS ops (READ_ONLY)")
            out["persons"] = (con.execute("SELECT COUNT(*) FROM ops.main.raw_wanted_persons").fetchone()[0]
                + con.execute("SELECT COUNT(*) FROM ops.main.raw_missing_persons").fetchone()[0])
            out["cdc"] = con.execute("SELECT COUNT(*) FROM ops.main.cdc_person_status_events").fetchone()[0]
    except Exception:
        pass
    finally:
        con.close()
    return out


def add(*vals):
    """Sum counts, keeping None if any part is missing."""
    return None if any(v is None for v in vals) else sum(vals)


def fmt(v):
    return "—" if v is None else f"{v:,}"


#-------------------------------------------------------- Styling --------------------------------------------------------
st.markdown("""
<style>
.block-container {padding-top: 1.6rem; max-width: 1350px;}
.hero {border-radius: 18px; padding: 26px 30px; margin-bottom: 18px; color: #fff;
    background: linear-gradient(120deg, #1b1f2a 0%, #3a2a14 45%, #6b5a1e 100%);
    box-shadow: 0 8px 28px rgba(0,0,0,.18);}
.hero h1 {font-size: 1.9rem; margin: 0 0 4px 0; color: #fff; letter-spacing: .3px;}
.hero p {margin: 0; opacity: .85; font-size: .95rem;}
.hero .chips span {display:inline-block; margin: 10px 8px 0 0; padding: 3px 12px; border-radius: 999px;
    font-size: .78rem; font-weight: 600; background: rgba(255,255,255,.14); border: 1px solid rgba(255,255,255,.25);}
.stage {border-radius: 16px; padding: 16px 16px 12px; color: #fff; min-height: 205px;
        box-shadow: 0 6px 18px rgba(0,0,0,.16); position: relative; overflow: hidden;}
.stage:after {content:""; position:absolute; top:-40%; left:-30%; width:60%; height:180%;
        background: linear-gradient(100deg, rgba(255,255,255,0) 0%, rgba(255,255,255,.22) 50%, rgba(255,255,255,0) 100%);
        transform: rotate(18deg);}
.stage.active {outline: 3px solid rgba(255,255,255,.9); outline-offset: -3px;}
.stage .t {font-size: 1.15rem; font-weight: 800; letter-spacing: .5px;}
.stage .s {font-size: .78rem; opacity: .9; margin-bottom: 8px;}
.stage .big {font-size: 1.9rem; font-weight: 800; line-height: 1.1;}
.stage .bigl {font-size: .72rem; opacity: .85; margin-bottom: 8px; text-transform: uppercase; letter-spacing: .6px;}
.stage .row {display:flex; justify-content: space-between; font-size: .82rem; padding: 2px 0;
        border-top: 1px dashed rgba(255,255,255,.25);}
.stage .pending {font-size: .85rem; opacity: .9; margin-top: 30px;}
.arrow {text-align:center; font-size: 1.8rem; opacity: .45; padding-top: 80px;}
.banner {border-radius: 14px; padding: 14px 20px; color: #fff; margin: 6px 0 14px 0;
    box-shadow: 0 4px 14px rgba(0,0,0,.12);}
.banner b {font-size: 1.25rem;} .banner span {opacity: .9; font-size: .9rem; margin-left: 10px;}
[data-testid="stMetric"] {border: 1px solid rgba(127,127,127,.22); border-radius: 14px; padding: 12px 16px;
        background: rgba(127,127,127,.05); border-top: 4px solid var(--accent, #888);}
.check {border-radius: 12px; padding: 10px 14px; margin-bottom: 8px; border: 1px solid rgba(127,127,127,.22);
        background: rgba(127,127,127,.05); font-size: .9rem;}
.check .ok {color: #2e7d32; font-weight: 800;} .check .bad {color: #c62828; font-weight: 800;}
.check .na {color: #888; font-weight: 800;}
</style>
""", unsafe_allow_html=True)


def accent_css(layer: str):
    t = THEME[layer]
    st.markdown(f"""<style>:root {{--accent: {t['accent']};}}
    button[kind="primary"], [data-testid="stBaseButton-primary"] {{
        background: linear-gradient(110deg, {t['c1']}, {t['c2']}) !important;
        border: none !important; color: #fff !important; font-weight: 700 !important;}}
    </style>""", unsafe_allow_html=True)


def banner(layer: str, title: str):
    t = THEME[layer]
    st.markdown(f"<div class='banner' style='background:linear-gradient(110deg,{t['c1']},{t['c2']})'>"
        f"<b>{t['icon']} {title}</b><span>{t['tag']}</span></div>", unsafe_allow_html=True)


# ----------------------------------------------------------- Guard + header -----------------------------------------------------------
if not WAREHOUSE_DB.exists():
    st.error(f"Warehouse not found: {WAREHOUSE_DB.name}. Run the Bronze notebook first.")
    st.stop()

st.markdown(f"""
<div class='hero'>
    <h1>🏅 JCF Medallion Journey</h1>
    <p>Follow Jamaica Constabulary Force data from raw source files to executive analytics, one layer at a time.</p>
    <div class='chips'><span>{GROUP_ID}</span><span>DuckDB · {WAREHOUSE_DB.name}</span>
    <span>Bronze → Silver → Gold</span></div>
</div>""", unsafe_allow_html=True)

# ----------------------------------------------------------- Live lineage counts for the flow diagram -----------------------------------------------------------

raw = raw_counts()
lineage = {
    "Traffic fines": [raw["fines"], count(BRONZE, "b_traffic_fines"),
        count(SILVER, "s_traffic_fines"), count(GOLD, "fact_traffic_fines")],
    "Crime stats":   [raw["crime"], count(BRONZE, "b_division_crime_stats"),
    count(SILVER, "s_division_crime_stats"), count(GOLD, "fact_crime_stats")],
    "Persons":       [raw["persons"], add(count(BRONZE, "b_wanted_persons"), count(BRONZE, "b_missing_persons")),
        count(SILVER, "s_person_history"), count(GOLD, "fact_person_case")],
    "CDC events":    [raw["cdc"], count(BRONZE, "b_cdc_person_status_events"),
        count(SILVER, "s_cdc_person_status_events"), count(GOLD, "dim_person")],
}
STAGES = ["Raw", "Bronze", "Silver", "Gold"]
SCHEMA_OF = {"Bronze": BRONZE, "Silver": SILVER, "Gold": GOLD}
NOTES = {"Silver": {"Persons": "history versions"}, "Gold": {"Persons": "cases", "CDC events": "person versions"}}

if "layer" not in st.session_state:
    st.session_state.layer = "Journey"


def go(layer: str):
    st.session_state.layer = layer


def stage_card(stage: str, idx: int):
    t = THEME[stage]
    vals = {name: v[idx] for name, v in lineage.items()}
    built = any(v is not None for v in vals.values())
    active = " active" if st.session_state.layer == stage else ""
    n_tables = (len(tables_in(SCHEMA_OF[stage])) if stage in SCHEMA_OF
                else sum(1 for v in vals.values() if v is not None))
    total = sum(v for v in vals.values() if v is not None)
    if built:
        rows = "".join(
            f"<div class='row'><span>{name}"
            f"{' · ' + NOTES[stage][name] if name in NOTES.get(stage, {}) else ''}</span><b>{fmt(v)}</b></div>"
            for name, v in vals.items())
        body = (f"<div class='big'>{total:,}</div><div class='bigl'>rows · {n_tables} "
                f"{'tables' if stage != 'Raw' else 'sources'}</div>{rows}")
    else:
        body = "<div class='pending'>⏳ Not built yet<br>Run this layer's notebook.</div>"
    st.markdown(f"<div class='stage{active}' style='background:linear-gradient(135deg,{t['c1']},{t['c2']})'>"
                f"<div class='t'>{t['icon']} {stage.upper()}</div><div class='s'>{t['tag']}</div>{body}</div>",
                unsafe_allow_html=True)


# ----------------------------------------------------------- Pipeline flow diagram (the navigation) -----------------------------------------------------------
cols = st.columns([1, .12, 1, .12, 1, .12, 1])
for i, stage in enumerate(STAGES):
    with cols[i * 2]:
        stage_card(stage, i)
        target = "Journey" if stage == "Raw" else stage
        label = "Pipeline overview" if stage == "Raw" else f"Explore {stage} →"
        st.button(label, key=f"go_{stage}", on_click=go, args=(target,), width="stretch",
            type="primary" if st.session_state.layer == target else "secondary")
    if i < 3:
        cols[i * 2 + 1].markdown("<div class='arrow'>➜</div>", unsafe_allow_html=True)

with st.sidebar:
    st.markdown("### 🧭 Navigate")
    for name in ["Journey", "Bronze", "Silver", "Gold"]:
        st.button(f"{THEME.get(name, {'icon': '🗺️'})['icon']}  {name if name != 'Journey' else 'Pipeline overview'}",
            key=f"side_{name}", on_click=go, args=(name,), width="stretch")
    st.divider()
    if st.button("🔄 Refresh data", width="stretch"):
        st.cache_data.clear()
        st.rerun()
    st.caption(f"Warehouse: `{WAREHOUSE_DB.name}`")

layer = st.session_state.layer
st.write("")

# 0. JOURNEY OVERVIEW - lineage table + pipeline health checks
if layer == "Journey":
    accent_css("Gold")
    left, right = st.columns([3, 2])
    with left:
        st.subheader("🗺️ Data lineage by stage")
        lin = pd.DataFrame(lineage, index=["Raw", "Bronze", "Silver", "Gold"]).T
        st.dataframe(lin.map(fmt), width="stretch")
        st.caption("Crime stats grow from 8 → 96 in Silver because the nested JSON is unnested into one row "
            "per division × year × crime category. Persons grow in Silver because SCD Type 2 keeps "
            "every status version, then return to one row per case in Gold.")
        long = (lin.reset_index().melt(id_vars="index", var_name="stage", value_name="rows")
                .rename(columns={"index": "dataset"}).dropna())
        st.altair_chart(alt.Chart(long).mark_line(point=alt.OverlayMarkDef(size=90), strokeWidth=3).encode(
            x=alt.X("stage:N", sort=STAGES, title=None),
            y=alt.Y("rows:Q", title="Rows"),
            color=alt.Color("dataset:N", title=None, legend=alt.Legend(orient="bottom")),
            tooltip=["dataset", "stage", "rows"],
        ).properties(height=260), width="stretch")

    with right:
        st.subheader("✅ Pipeline health")

        def check(label, ok, detail):
            cls, mark = ("na", "○") if ok is None else (("ok", "✔") if ok else ("bad", "✘"))
            st.markdown(f"<div class='check'><span class='{cls}'>{mark}</span> <b>{label}</b><br>"
                        f"<span style='opacity:.75'>{detail}</span></div>", unsafe_allow_html=True)

        b_ok = all(lineage[d][0] is not None and lineage[d][0] == lineage[d][1]
            for d in ["Traffic fines", "Crime stats", "CDC events"]) if lineage["Crime stats"][1] else None
        check("Bronze: no raw data lost", b_ok, "Source row counts equal Bronze row counts")

        bronze_tables = [t for t in tables_in(BRONZE) if t.startswith("b_")]
        audit_ok = None
        if bronze_tables:
            cols_df = q("SELECT table_name, column_name FROM information_schema.columns WHERE table_schema = ?",
                        (BRONZE,))
            audit_ok = all({"ingested_at", "source_filename"} <= set(cols_df[cols_df.table_name == t].column_name)
                for t in bronze_tables)
        check("Bronze: audit columns on every table", audit_ok, "ingested_at + source_filename present")

        if "s_person_history" in tables_in(SILVER):
            h = q(f"""
                WITH o AS (SELECT valid_to, LEAD(valid_from) OVER (PARTITION BY person_id ORDER BY valid_from) nf
                    FROM {SILVER}.s_person_history)
                SELECT (SELECT COUNT(*) FROM (SELECT person_id FROM {SILVER}.s_person_history WHERE is_current
                    GROUP BY person_id HAVING COUNT(*) > 1)) AS multi,
                    (SELECT COUNT(*) FROM o WHERE nf IS NOT NULL AND valid_to <> nf) AS gaps""").iloc[0]
            check("Silver: one current version per person", int(h.multi) == 0, f"{int(h.multi)} persons with >1")
            check("Silver: no gaps or overlaps in history", int(h.gaps) == 0, "valid_to always equals next valid_from")
        else:
            check("Silver: SCD Type 2 history", None, "Silver not built yet")

        if "s_division_crime_totals" in tables_in(SILVER):
            tcols = q("SELECT column_name FROM information_schema.columns WHERE table_schema = ? "
                "AND table_name = 's_division_crime_totals'", (SILVER,))["column_name"].tolist()
            if "total_check_passed" in tcols:
                bad = int(q(f"SELECT COUNT(*) n FROM {SILVER}.s_division_crime_totals "
                            f"WHERE NOT total_check_passed")["n"].iloc[0])
                check("Silver: published grand totals reconcile", bad == 0,
                    "grand_total = murder + shooting + rape + robbery + break_in")

        if lineage["Crime stats"][3] is not None:
            check("Gold: facts balance with Silver",
                lineage["Crime stats"][2] == lineage["Crime stats"][3]
                and lineage["Traffic fines"][2] == lineage["Traffic fines"][3],
                "Silver rows = fact rows for crime stats and fines")
        else:
            check("Gold: facts balance with Silver", None, "Gold not built yet")

# 1. BRONZE VIEW  (Member A)  - raw inspection, record counts, audit timestamps
elif layer == "Bronze":
    accent_css("Bronze")
    banner("Bronze", "Bronze layer: exactly as received")
    btables = [t for t in tables_in(BRONZE) if t.startswith("b_")]
    if not btables:
        st.warning("No Bronze tables yet. Run the Bronze notebook, close it, then click Refresh data.")
        st.stop()
    rows = []
    for t in btables:
        r = q(f"""SELECT COUNT(*) AS row_count, MAX(ingested_at) AS latest_ingest,
            ANY_VALUE(source_filename) AS source_filename FROM {BRONZE}.{t}""").iloc[0]
        rows.append({"table": t, "row_count": int(r.row_count), "latest_ingest": r.latest_ingest,
            "source_filename": r.source_filename})
    audit_df = pd.DataFrame(rows)
    bronze_all = tables_in(BRONZE)
    runs = (q(f"SELECT * FROM {BRONZE}.pipeline_run_history ORDER BY run_id DESC")
            if "pipeline_run_history" in bronze_all else pd.DataFrame())

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Bronze tables", len(audit_df))
    c2.metric("Total raw rows", int(audit_df["row_count"].sum()))
    c3.metric("Pipeline runs", len(runs))
    c4.metric("Last ingestion", str(audit_df["latest_ingest"].max())[:19])

    st.markdown("#### Record count verification & audit lineage")
    st.altair_chart(alt.Chart(audit_df).mark_bar(cornerRadiusEnd=6, color=THEME["Bronze"]["accent"]).encode(
        x=alt.X("row_count:Q", title="Rows landed"),
        y=alt.Y("table:N", sort="-x", title=None),
        tooltip=["table", "row_count", "source_filename", "latest_ingest"],
    ).properties(height=200), width="stretch")
    st.dataframe(audit_df, width="stretch", hide_index=True)

    left, right = st.columns(2)
    with left:
        st.markdown("#### `load_history` - files processed")
        if "load_history" in bronze_all:
            st.dataframe(q(f"SELECT * FROM {BRONZE}.load_history ORDER BY load_timestamp"),
                            width="stretch", hide_index=True)
    with right:
        st.markdown("#### `pipeline_run_history`")
        st.dataframe(runs, width="stretch", hide_index=True)

    st.markdown("#### 🔍 Inspect a raw table")
    pick = st.selectbox("Raw table", audit_df["table"].tolist(), label_visibility="collapsed")
    raw_df = q(f"SELECT * FROM {BRONZE}.{pick}")
    st.dataframe(raw_df.astype(str), width="stretch", hide_index=True)
    st.caption("Columns are shown as stored: currency text such as \"$15,000\" and nested JSON "
        "structs are intentionally left untouched in Bronze.")

    with st.expander("Column types (schema) of this table"):
        st.dataframe(q("SELECT column_name, data_type FROM information_schema.columns "
            "WHERE table_schema = ? AND table_name = ? ORDER BY ordinal_position",
            (BRONZE, pick)), hide_index=True)

# 2. SILVER VIEW CDC / SCD Type 2 history lookup
elif layer == "Silver":
    accent_css("Silver")
    banner("Silver", "Silver layer: person status history (CDC → SCD Type 2)")
    if "s_person_history" not in tables_in(SILVER):
        st.warning("Silver is not built yet. Run the Silver notebook, close it, then click Refresh data.")
        st.stop()
    hist = q(f"SELECT * FROM {SILVER}.s_person_history ORDER BY person_id, valid_from")

    f1, f2, f3, f4 = st.columns([2, 2, 1.3, 1.3])
    name_search = f1.text_input("Search by name", placeholder="e.g. DAVE EDWARDS or Tiana")
    div_pick = f2.multiselect("Division", sorted(hist["division"].dropna().unique()))
    type_pick = f3.multiselect("Record type", sorted(hist["record_type"].unique()))
    version = f4.radio("Versions", ["All", "Active only", "Expired only"])

    view = hist.copy()
    if name_search:
        view = view[view["person_name"].str.contains(name_search, case=False, na=False)]
    if div_pick:
        view = view[view["division"].isin(div_pick)]
    if type_pick:
        view = view[view["record_type"].isin(type_pick)]
    if version == "Active only":
        view = view[view["is_current"]]
    elif version == "Expired only":
        view = view[~view["is_current"]]

    m1, m2, m3 = st.columns(3)
    m1.metric("Persons matched", view["person_id"].nunique())
    m2.metric("Active (is_current) records", int(view["is_current"].sum()))
    m3.metric("Expired records", int((~view["is_current"]).sum()))

    # Timeline chart (cap the open-ended high date at 'today' so bars are readable)
    if not view.empty:
        tl = view.copy()
        tl["valid_to_plot"] = tl["valid_to"].where(tl["valid_to"] < pd.Timestamp("9999-01-01"),
            pd.Timestamp.now().normalize())
        st.markdown("#### ⏱️ Status timeline")
        chart = alt.Chart(tl).mark_bar(cornerRadius=4, height=16).encode(
            x=alt.X("valid_from:T", title="Valid from → valid to"),
            x2="valid_to_plot:T",
            y=alt.Y("person_name:N", title=None, sort=alt.SortField("person_id")),
            color=alt.Color("current_status:N", title="Status",
                            scale=alt.Scale(scheme="tableau10")),
            opacity=alt.condition("datum.is_current", alt.value(1.0), alt.value(0.4)),
            tooltip=[c for c in ["person_id", "person_name", "current_status", "division",
                "valid_from", "valid_to", "is_current", "change_source"] if c in tl.columns],
        ).properties(height=max(120, 34 * tl["person_id"].nunique()))
        st.altair_chart(chart, width="stretch")

    def colour(row):
        c = "background-color: rgba(46,160,67,0.18)" if row["is_current"] else "color: #888"
        return [c] * len(row)

    st.markdown("#### 📋 Version history")
    st.dataframe(view.style.apply(colour, axis=1), width="stretch", hide_index=True)
    st.caption("Green = active version (is_current = TRUE). Grey = expired version. "
        f"Open versions use valid_to = {HIGH_DATE}.")

    with st.expander("Raw CDC events that drove these changes"):
        st.dataframe(q(f"SELECT * FROM {SILVER}.s_cdc_person_status_events ORDER BY event_timestamp"),
            width="stretch", hide_index=True)
    with st.expander("Other Silver tables"):
        t = st.selectbox("Silver table", [x for x in tables_in(SILVER) if x != "s_person_history"])
        st.dataframe(q(f"SELECT * FROM {SILVER}.{t}"), width="stretch", hide_index=True)

# 3. GOLD VIEW  KPI cards, crime rankings, fine trends, resolution
elif layer == "Gold":
    accent_css("Gold")
    banner("Gold", "Gold layer: executive analytics")
    if "vw_executive_kpis" not in tables_in(GOLD):
        st.info("The Gold layer has not been built yet. Run the Gold notebook, close it, "
                "then click Refresh data.")
        st.stop()

    k = q(f"SELECT * FROM {GOLD}.vw_executive_kpis").iloc[0]
    a, b, c, d, e = st.columns(5)
    a.metric("Major crimes 2026", f"{int(k.total_2026):,}", f"{k.total_pct_change:+.1f}% vs 2025",
        delta_color="inverse")
    b.metric("Murders 2026", f"{int(k.murders_2026):,}", f"{k.murder_pct_change:+.1f}% vs 2025",
        delta_color="inverse")
    c.metric("Apprehension rate", f"{k.apprehension_rate_pct:.0f}%",
        f"{int(k.apprehended)} of {int(k.wanted_cases)} wanted")
    d.metric("Missing persons located", f"{k.located_rate_pct:.0f}%",
        f"{int(k.located)} of {int(k.missing_cases)} missing")
    e.metric("Open person cases", int(k.open_cases))

    st.divider()
    st.markdown("#### 🏆 Divisional crime ranking")
    rank = q(f"SELECT * FROM {GOLD}.vw_divisional_crime_ranking")
    cats = sorted(rank["crime_category"].unique())
    cat = st.selectbox("Crime category", cats, index=cats.index("Murder") if "Murder" in cats else 0)
    rc = rank[rank["crime_category"] == cat].sort_values("rank_2026")

    left, right = st.columns([3, 2])
    with left:
        long = rc.melt(id_vars="division", value_vars=["count_2025", "count_2026"],
            var_name="year", value_name="incidents")
        long["year"] = long["year"].str[-4:]
        st.altair_chart(alt.Chart(long).mark_bar(cornerRadiusEnd=4).encode(
            y=alt.Y("division:N", sort=rc["division"].tolist(), title=None),
            x=alt.X("incidents:Q", title=f"{cat} incidents"),
            yOffset="year:N",
            color=alt.Color("year:N", scale=alt.Scale(range=["#d8c9a3", "#b8860b"]), title="Year"),
            tooltip=["division", "year", "incidents"],
        ).properties(height=360), width="stretch")
    with right:
        st.dataframe(rc[["rank_2026", "dense_rank_2026", "division", "count_2025", "count_2026",
                        "pct_change", "pct_share_2026"]],
                    hide_index=True, width="stretch")
        st.caption("RANK() skips numbers after a tie; DENSE_RANK() does not - try **Robbery**.")

    st.markdown("#### 📉 Total major crimes by division (YoY % change)")
    fdc = q(f"SELECT division, grand_total_2025, grand_total_2026, pct_change_total "
            f"FROM {GOLD}.fact_divisional_crime ORDER BY pct_change_total")
    st.altair_chart(alt.Chart(fdc).mark_bar(cornerRadiusEnd=4).encode(
        x=alt.X("pct_change_total:Q", title="% change 2025 → 2026"),
        y=alt.Y("division:N", sort="x", title=None),
        color=alt.condition("datum.pct_change_total > 0", alt.value("#c0392b"), alt.value("#2e7d32")),
        tooltip=list(fdc.columns),
    ).properties(height=280), width="stretch")

    st.divider()
    st.markdown("#### 💰 Traffic fine escalation (running total & 3-offence moving average)")
    fe = q(f"SELECT * FROM {GOLD}.vw_fine_escalation")
    tiers = st.multiselect("Penalty tiers", sorted(fe["penalty_tier"].unique()),
        default=sorted(fe["penalty_tier"].unique()))
    fe_v = fe[fe["penalty_tier"].isin(tiers)]
    base = alt.Chart(fe_v).encode(x=alt.X("escalation_order:O", title="Offences ordered by fine (low → high)"))
    bars = base.mark_bar(opacity=0.6).encode(
        y=alt.Y("fine_amount_jmd:Q", title="Fine / moving avg (JMD)"),
        color=alt.Color("penalty_tier:N", title="Tier",
                        scale=alt.Scale(range=["#f2d98d", "#e0b84a", "#c99a06", "#8a6100"])),
        tooltip=["offence_description", "fine_amount_jmd", "moving_avg_3_offences", "running_total_fines"])
    avg_line = base.mark_line(color="#333", point=True).encode(y="moving_avg_3_offences:Q")
    running = base.mark_line(color="#7a4419", strokeDash=[5, 3], strokeWidth=2.5).encode(
        y=alt.Y("running_total_fines:Q", title="Running total (JMD)"))
    st.altair_chart(alt.layer(bars + avg_line, running).resolve_scale(y="independent")
                    .properties(height=340), width="stretch")
    st.caption("Bars = fine per offence · dark line = 3-offence moving average "
        "(ROWS BETWEEN 2 PRECEDING AND CURRENT ROW) · dashed = cumulative total (right axis)")
    with st.expander("Fine escalation table"):
        st.dataframe(fe_v, hide_index=True, width="stretch")

    st.divider()
    st.markdown("#### 🚔 Operational resolution analytics")
    ra = q(f"SELECT * FROM {GOLD}.vw_resolution_analytics")
    st.altair_chart(alt.Chart(ra).mark_bar(cornerRadiusEnd=4).encode(
        x=alt.X("division_resolution_pct:Q", title="Resolution %", scale=alt.Scale(domain=[0, 100])),
        y=alt.Y("division:N", title=None, sort="-x"),
        color=alt.Color("record_type:N", title="Case type", scale=alt.Scale(range=["#b8860b", "#5f6b78"])),
        tooltip=list(ra.columns),
    ).properties(height=320), width="stretch")
    st.dataframe(ra, hide_index=True, width="stretch")