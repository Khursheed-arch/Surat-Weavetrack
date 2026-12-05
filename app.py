"""Surat WeaveTrack - Mobile Web App Powered by Streamlit."""

import os
import sqlite3
import pandas as pd
import streamlit as st

# Mobile View Settings
st.set_page_config(
    page_title="Surat WeaveTrack", page_icon="🧵", layout="centered"
)

DB_FILE = os.path.join(os.path.dirname(__file__), "weavetrack.db")


# ------------------------------------------------------------------
# DATABASE SETUP
# ------------------------------------------------------------------
def init_db():
  conn = sqlite3.connect(DB_FILE)
  cursor = conn.cursor()
  cursor.execute("""
        CREATE TABLE IF NOT EXISTS loom_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            day INTEGER NOT NULL,
            cycle TEXT NOT NULL,
            machine_id INTEGER NOT NULL,
            meters REAL NOT NULL,
            rate REAL NOT NULL,
            earnings REAL NOT NULL,
            is_holiday INTEGER DEFAULT 0,
            UNIQUE(day, machine_id)
        )
    """)
  conn.commit()
  conn.close()


init_db()

# ------------------------------------------------------------------
# HEADER & SIDEBAR RATES
# ------------------------------------------------------------------
st.title("🧵 Surat WeaveTrack")
st.caption("Multi-Loom Production & Fortnightly Wage Engine")

# Machine Rates Setup
default_rates = {1: 6.00, 2: 6.00, 3: 5.00, 4: 5.25, 5: 5.25, 6: 5.00}

with st.expander("⚙️ Loom Rates Configuration (₹/meter)"):
  col_r1, col_r2 = st.columns(2)
  for m_id in range(1, 7):
    target_col = col_r1 if m_id <= 3 else col_r2
    default_rates[m_id] = target_col.number_input(
        f"Loom #{m_id} Rate (₹)",
        min_value=1.0,
        value=default_rates[m_id],
        step=0.25,
    )

tab_entry, tab_ledger = st.tabs(
    ["📝 Daily Production Entry", "📊 Fortnight Ledger (Khata)"]
)

# ------------------------------------------------------------------
# TAB 1: DAILY ENTRY
# ------------------------------------------------------------------
with tab_entry:
  st.subheader("Daily Shift Logging")

  col_d1, col_d2 = st.columns([1, 2])
  selected_day = col_d1.number_input(
      "Select Day", min_value=1, max_value=31, value=1, step=1
  )
  cycle_label = "1st Half (1-15)" if selected_day <= 15 else "2nd Half (16-End)"
  col_d2.info(f"Target Cycle: **{cycle_label}**")

  is_holiday = st.checkbox("🚩 Karkhana Bandh / Festival Chhutti")

  production_inputs = {}

  if not is_holiday:
    st.write("Har loom ka production (meters) enter karein:")
    c1, c2 = st.columns(2)
    for m in range(1, 7):
      curr_col = c1 if m <= 3 else c2
      production_inputs[m] = curr_col.number_input(
          f"Loom #{m} (Rate: ₹{default_rates[m]})",
          min_value=0.0,
          value=40.0,
          step=1.0,
          key=f"m_{m}",
      )
  else:
    st.warning("Aaj ki date holiday mark ki jayegi (Sabhi machines 0m).")
    for m in range(1, 7):
      production_inputs[m] = 0.0

  if st.button("💾 Save Production Record", use_container_width=True):
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    h_flag = 1 if is_holiday else 0

    for m_id, meters in production_inputs.items():
      rate = default_rates[m_id]
      earnings = meters * rate
      cursor.execute(
        """
                INSERT OR REPLACE INTO loom_logs (day, cycle, machine_id, meters, rate, earnings, is_holiday)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
        (selected_day, cycle_label, m_id, meters, rate, earnings, h_flag),
      )

    conn.commit()
    conn.close()
    st.success(
        f"✅ Day {selected_day:02d} ka record successfully save ho gaya!"
    )

# ------------------------------------------------------------------
# TAB 2: FORTNIGHT LEDGER (KHATA)
# ------------------------------------------------------------------
with tab_ledger:
  st.subheader("Pakhwada Wage Report")
  fortnight_choice = st.radio(
      "Cycle chunein:",
      ["1st Half (Day 01 se 15)", "2nd Half (Day 16 se End)"],
      horizontal=True,
  )

  start_d, end_d = (1, 15) if "1st" in fortnight_choice else (16, 31)

  conn = sqlite3.connect(DB_FILE)
  df = pd.read_sql_query(
      """
        SELECT day, machine_id, meters, rate, earnings, is_holiday 
        FROM loom_logs 
        WHERE day BETWEEN ? AND ?
        ORDER BY day ASC, machine_id ASC
    """,
      conn,
      params=(start_d, end_d),
  )
  conn.close()

  if df.empty:
    st.info(f"Is cycle ({fortnight_choice}) mein koi record nahi mila.")
  else:
    # Pivot table to make loom-wise columns
    pivot_meters = (
        df.pivot(index="day", columns="machine_id", values="meters")
        .fillna(0.0)
        .reset_index()
    )
    loom_cols = [c for c in pivot_meters.columns if c != "day"]

    # Calculate day totals
    pivot_meters["Day Meters"] = pivot_meters[loom_cols].sum(axis=1)

    # Earnings calculation
    day_earnings = df.groupby("day")["earnings"].sum().reset_index()
    pivot_meters = pivot_meters.merge(day_earnings, on="day").rename(
        columns={"earnings": "Day Wages (₹)"}
    )

    # Clean Column Names
    rename_dict = {m: f"M{m} (m)" for m in loom_cols}
    rename_dict["day"] = "Day"
    pivot_meters = pivot_meters.rename(columns=rename_dict)

    # Display Clean Interactive Table
    st.dataframe(
        pivot_meters.style.format({
            "Day Meters": "{:.1f}",
            "Day Wages (₹)": "₹{:.2f}",
            **{f"M{m} (m)": "{:.1f}" for m in loom_cols},
        }),
        use_container_width=True,
    )

    # Analytics Cards
    total_meters = pivot_meters["Day Meters"].sum()
    total_wages = pivot_meters["Day Wages (₹)"].sum()
    working_days = len(df[df["is_holiday"] == 0]["day"].unique())
    avg_meters = total_meters / working_days if working_days > 0 else 0.0

    st.markdown("### 📌 Pakhwada Performance Summary")
    c_m1, c_m2, c_m3 = st.columns(3)
    c_m1.metric("Total Meters", f"{total_meters:,.1f} m")
    c_m2.metric("Total Wages", f"₹{total_wages:,.2f}")
    c_m3.metric("Avg Daily Production", f"{avg_meters:.1f} m/day")

    # Loom Rankings
    machine_summary = (
        df.groupby("machine_id")["meters"]
        .sum()
        .reset_index()
        .sort_values(by="meters", ascending=False)
    )
    top_loom = machine_summary.iloc[0]
    lowest_loom = machine_summary.iloc[-1]

    st.write(
        f"🏆 **Top Loom:** Machine #{int(top_loom['machine_id'])} ({top_loom['meters']:.1f} m)"
    )
    st.write(
        f"⚠️ **Lowest Loom:** Machine #{int(lowest_loom['machine_id'])} ({lowest_loom['meters']:.1f} m)"
    )
