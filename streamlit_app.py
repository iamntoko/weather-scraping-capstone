from pathlib import Path
import sqlite3

import pandas as pd
import plotly.express as px
import streamlit as st

DB_PATH = Path(__file__).resolve().parent / "db" / "weather_capstone.db"

st.set_page_config(
    page_title="Global Weather Scraping Capstone Dashboard",
    page_icon="🌦️",
    layout="wide",
)


@st.cache_data
def load_weather_data(db_path: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Load cleaned weather observations and country summary from SQLite."""
    if not db_path.exists():
        raise FileNotFoundError(f"Database not found at {db_path}")

    with sqlite3.connect(db_path) as conn:
        cleaned_df = pd.read_sql_query("SELECT * FROM cleaned_weather", conn)
        summary_df = pd.read_sql_query("SELECT * FROM country_weather_summary", conn)

    for col in ("temp_f", "temp_c", "wind_mph"):
        if col in cleaned_df.columns:
            cleaned_df[col] = pd.to_numeric(cleaned_df[col], errors="coerce")

    for col in ("observation_count", "avg_temp_f", "avg_temp_c", "avg_wind_mph"):
        if col in summary_df.columns:
            summary_df[col] = pd.to_numeric(summary_df[col], errors="coerce")

    return cleaned_df, summary_df


st.title("🌦️ Global Weather Scraping Capstone Dashboard")
st.markdown(
    "Explore cleaned weather observations and country-level aggregates stored in "
    "`db/weather_capstone.db`. Use the sidebar controls to filter by country, "
    "weather condition, temperature tier, wind speed, and temperature unit."
)

try:
    cleaned_df, summary_df = load_weather_data(DB_PATH)
except Exception as exc:
    st.error(f"Unable to load database: {exc}")
    st.stop()

# --- Sidebar Filters ---
st.sidebar.header("Filter Controls")

unit = st.sidebar.radio("Temperature Unit", options=["°F", "°C"], horizontal=True)
temp_col = "temp_f" if unit == "°F" else "temp_c"
avg_temp_col = "avg_temp_f" if unit == "°F" else "avg_temp_c"

all_countries = sorted(cleaned_df["country"].dropna().unique().tolist())
selected_countries = st.sidebar.multiselect(
    "Countries",
    options=all_countries,
    default=all_countries,
)

all_conditions = sorted(cleaned_df["condition_clean"].dropna().unique().tolist())
selected_conditions = st.sidebar.multiselect(
    "Weather Conditions",
    options=all_conditions,
    default=all_conditions,
)

all_tiers = sorted(cleaned_df["temp_tier"].dropna().unique().tolist())
selected_tiers = st.sidebar.multiselect(
    "Temperature Tiers",
    options=all_tiers,
    default=all_tiers,
)

min_wind = float(cleaned_df["wind_mph"].min())
max_wind = float(cleaned_df["wind_mph"].max())
if min_wind < max_wind:
    wind_range = st.sidebar.slider(
        "Wind Speed Range (mph)",
        min_value=round(min_wind, 1),
        max_value=round(max_wind, 1),
        value=(round(min_wind, 1), round(max_wind, 1)),
    )
else:
    wind_range = (min_wind, max_wind)

top_n_countries = st.sidebar.slider(
    "Top N Countries in Summary Chart",
    min_value=5,
    max_value=max(5, min(30, len(summary_df))),
    value=min(15, max(5, len(summary_df))),
)

# --- Apply Filters ---
filtered_df = cleaned_df[
    cleaned_df["country"].isin(selected_countries)
    & cleaned_df["condition_clean"].isin(selected_conditions)
    & cleaned_df["temp_tier"].isin(selected_tiers)
    & cleaned_df["wind_mph"].between(wind_range[0], wind_range[1], inclusive="both")
].copy()

filtered_summary_df = summary_df[summary_df["country"].isin(selected_countries)].copy()

if filtered_df.empty:
    st.warning(
        "No weather records match the current filter selection. "
        "Broaden one or more filters in the sidebar to view metrics and charts."
    )
    st.stop()

# --- KPI Row ---
kpi1, kpi2, kpi3, kpi4 = st.columns(4)
kpi1.metric("Filtered Observations", f"{len(filtered_df):,}")
kpi2.metric(f"Average Temperature ({unit})", f"{filtered_df[temp_col].mean():.1f}{unit}")
kpi3.metric("Average Wind Speed", f"{filtered_df['wind_mph'].mean():.1f} mph")
kpi4.metric("Countries Shown", f"{filtered_df['country'].nunique():,}")

st.divider()

# --- Visualization 1 & 2: Country Summary Bar + Temp vs. Wind Scatter ---
col_left, col_right = st.columns(2)

with col_left:
    st.subheader(f"Top {top_n_countries} Countries by Average Temperature ({unit})")
    top_countries_df = (
        filtered_summary_df.dropna(subset=[avg_temp_col])
        .sort_values(by=avg_temp_col, ascending=False)
        .head(top_n_countries)
    )
    fig_bar_country = px.bar(
        top_countries_df,
        x=avg_temp_col,
        y="country",
        orientation="h",
        color="avg_wind_mph",
        hover_data=["observation_count", "avg_temp_f", "avg_temp_c", "avg_wind_mph"],
        labels={
            avg_temp_col: f"Average Temperature ({unit})",
            "country": "Country",
            "avg_wind_mph": "Avg Wind (mph)",
        },
        title=f"Highest Mean Temperature ({unit}) Across Selected Countries",
    )
    fig_bar_country.update_layout(yaxis={"categoryorder": "total ascending"})
    st.plotly_chart(fig_bar_country, use_container_width=True)

with col_right:
    st.subheader(f"Temperature ({unit}) vs. Wind Speed (mph)")
    fig_scatter = px.scatter(
        filtered_df,
        x=temp_col,
        y="wind_mph",
        color="condition_clean",
        hover_data=["city", "country", "temp_tier", "local_time_raw"],
        labels={
            temp_col: f"Temperature ({unit})",
            "wind_mph": "Wind Speed (mph)",
            "condition_clean": "Condition",
        },
        title="Temperature vs. Wind Speed by Weather Condition",
    )
    st.plotly_chart(fig_scatter, use_container_width=True)

# --- Visualization 3: Condition & Temperature Breakdown ---
st.subheader("Observations by Weather Condition and Temperature Tier")
tier_condition_df = (
    filtered_df.groupby(["condition_clean", "temp_tier"], dropna=False)
    .size()
    .reset_index(name="observation_count")
    .sort_values(by="observation_count", ascending=False)
)
fig_condition = px.bar(
    tier_condition_df,
    x="condition_clean",
    y="observation_count",
    color="temp_tier",
    labels={
        "condition_clean": "Weather Condition",
        "observation_count": "Observation Count",
        "temp_tier": "Temperature Tier",
    },
    title="Weather Condition Counts Broken Down by Temperature Tier",
)
fig_condition.update_layout(xaxis_tickangle=-35)
st.plotly_chart(fig_condition, use_container_width=True)

# --- Filtered Data Table ---
st.subheader("Filtered Weather Records")
display_cols = [
    c
    for c in [
        "city",
        "country",
        "temp_f",
        "temp_c",
        "temp_tier",
        "wind_mph",
        "condition_clean",
        "local_time_raw",
    ]
    if c in filtered_df.columns
]
st.dataframe(filtered_df[display_cols], use_container_width=True, hide_index=True)