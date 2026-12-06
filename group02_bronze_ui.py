import streamlit as st
import pandas as pd

def show_bronze(BRONZE, q, tables_in):
    st.subheader("Bronze Layer - Raw Data")

    expected = {
        "b_traffic_fines": 20,
        "b_division_crime_stats": 8,
        "b_wanted_persons": 7,
        "b_missing_persons": 5,
        "b_cdc_person_status_events": 5
    }

    btables = [t for t in tables_in(BRONZE) if t.startswith("b_")]
    rows = []

    # Check record counts and audit information
    for t in btables:
        r = q(f"""
            SELECT COUNT(*) AS row_count,
                   MAX(ingested_at) AS latest_ingest,
                   ANY_VALUE(source_filename) AS source_filename
            FROM {BRONZE}.{t}
        """).iloc[0]

        rows.append({
            "table": t,
            "row_count": int(r.row_count),
            "expected_count": expected.get(t),
            "status": "PASS" if r.row_count == expected.get(t) else "FAIL",
            "latest_ingest": r.latest_ingest,
            "source_filename": r.source_filename
        })

    audit_df = pd.DataFrame(rows)

    if audit_df.empty:
        st.warning("No Bronze tables found.")
        return

    runs = q(f"""
        SELECT * FROM {BRONZE}.pipeline_run_history
        ORDER BY run_id DESC
    """)

    # Display Bronze summary
    c1, c2, c3, c4 = st.columns(4)

    c1.metric("Bronze tables", len(audit_df))
    c2.metric("Total raw rows", int(audit_df["row_count"].sum()))
    c3.metric("Pipeline runs", len(runs))
    c4.metric("Last ingestion", str(audit_df["latest_ingest"].max())[:19])

    st.markdown("**Record Count Verification and Audit Information**")
    st.dataframe(audit_df, width="stretch", hide_index=True)

    if set(expected) == set(btables) and (audit_df["status"] == "PASS").all():
        st.success("All five Bronze tables have the expected record counts.")
    else:
        st.warning("Some Bronze tables are missing or have incorrect record counts.")

    # Display load and pipeline history
    left, right = st.columns(2)

    with left:
        st.markdown("**Load History**")
        st.dataframe(
            q(f"SELECT * FROM {BRONZE}.load_history ORDER BY load_timestamp"),
            width="stretch",
            hide_index=True
        )

    with right:
        st.markdown("**Pipeline Run History**")
        st.dataframe(runs, width="stretch", hide_index=True)

    # View the original data
    pick = st.selectbox("Select a Bronze table", audit_df["table"].tolist())
    raw = q(f"SELECT * FROM {BRONZE}.{pick}")

    st.dataframe(raw.astype(str), width="stretch", hide_index=True)

    st.caption("The data is displayed in its original format without cleaning.")

    # Download the selected table
    st.download_button(
        label="Download Table as CSV",
        data=raw.to_csv(index=False).encode("utf-8"),
        file_name=f"{pick}.csv",
        mime="text/csv"
    )

    with st.expander("View column types"):
        st.dataframe(
            q("""
                SELECT column_name, data_type
                FROM information_schema.columns
                WHERE table_schema = ? AND table_name = ?
                ORDER BY ordinal_position
            """, (BRONZE, pick)),
            hide_index=True
        )