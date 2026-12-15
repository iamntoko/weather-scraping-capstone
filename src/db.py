from pathlib import Path
import sqlite3
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
RAW_CSV = BASE_DIR / "data" / "raw" / "raw_weather.csv"
CLEANED_CSV = BASE_DIR / "data" / "processed" / "cleaned_weather.csv"
DB_PATH = BASE_DIR / "db" / "weather_capstone.db"


RAW_TABLE = "raw_weather"
CLEANED_TABLE = "cleaned_weather"
SUMMARY_TABLE = "country_weather_summary"


def get_connection(db_path: Path = DB_PATH) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = 1")
    return conn


def prepare_raw_df(raw_df: pd.DataFrame) -> pd.DataFrame:
    before_rows, before_cols = raw_df.shape
    before_dupes = int(raw_df.duplicated().sum())
    before_nulls = raw_df.isna().sum().to_dict()
    blank_conditions = (
        int(raw_df["condition_raw"].astype("string").fillna("").str.strip().eq("").sum())
        if "condition_raw" in raw_df.columns
        else 0
    )

    df = raw_df.copy()
    for col in df.select_dtypes(include=["object", "string"]).columns:
        df[col] = df[col].astype("string").str.strip()

    df = df.drop_duplicates().reset_index(drop=True)
    after_rows, after_cols = df.shape

    print("\n--- Stage 1: Raw CSV Inspection & Staging Prep ---")
    print(f"Shape: ({before_rows}, {before_cols}) -> ({after_rows}, {after_cols}) | Exact duplicates removed: {before_dupes}")
    print(f"Blank/missing condition_raw entries: {blank_conditions}")
    print(f"Missing values per column (before): {before_nulls}")
    print(f"Missing values per column (after):  {df.isna().sum().to_dict()}")
    return df


def clean_and_transform(cleaned_df: pd.DataFrame) -> pd.DataFrame:
    before_rows, before_cols = cleaned_df.shape
    before_dupes = int(cleaned_df.duplicated().sum())
    before_nulls = cleaned_df.isna().sum().to_dict()

    df = cleaned_df.copy()
    text_cols = ["city", "country", "temp_tier", "condition_clean", "local_time_raw", "source_url"]
    for col in text_cols:
        if col in df.columns:
            df[col] = df[col].fillna("").astype(str).str.strip()

    numeric_cols = ["temp_f", "temp_c", "wind_mph"]
    malformed_before = {}
    for col in numeric_cols:
        if col in df.columns:
            parsed = pd.to_numeric(df[col], errors="coerce")
            malformed_before[col] = int(parsed.isna().sum() - df[col].isna().sum())
            df[col] = parsed


    if "condition_clean" in df.columns:
                df["condition_clean"] = df["condition_clean"].replace({"": "Not Listed", "nan": "Not Listed", "None": "Not Listed"})
    
    required_non_null = [c for c in ["city", "country", "temp_f", "wind_mph"] if c in df.columns]
    pre_filter_rows = len(df)
    df = df.dropna(subset=required_non_null)
    df = df[df["city"].ne("") & df["country"].ne("")]
    filtered_out = pre_filter_rows - len(df)


    pre_dedup_rows = len(df)

    df = df.drop_duplicates().reset_index(drop=True)

    post_norm_dupes = pre_dedup_rows - len(df)

    after_rows, after_cols = df.shape
    print("\n--- Stage 2: Cleaned Weather Data Cleaning & Transformation ---")
    print(f"Shape: ({before_rows}, {before_cols}) -> ({after_rows}, {after_cols})")
    print(f"Exact duplicates (raw): {before_dupes} | Filtered invalid/missing core rows: {filtered_out} | Post-normalization dupes removed: {post_norm_dupes}")
    print(f"Newly coerced non-numeric values during numeric cast: {malformed_before}")    
    print(f"Missing values per column (before): {before_nulls}")
    print(f"Missing values per column (after):  {df.isna().sum().to_dict()}")
    return df


def build_country_summary(df: pd.DataFrame) -> pd.DataFrame:
    before_groups = df["country"].nunique(dropna=False) if "country" in df.columns else 0
    summary = (
        df.groupby("country", dropna=False)
        .agg(
            observation_count=("city", "count"),
            avg_temp_f=("temp_f", "mean"),
            avg_temp_c=("temp_c", "mean"),
            avg_wind_mph=("wind_mph", "mean"),
        )
        .reset_index()
    )
    for col in ["avg_temp_f", "avg_temp_c", "avg_wind_mph"]:
        if col in summary.columns:
            summary[col] = summary[col].round(2)

    summary = summary.sort_values(by=["observation_count", "country"], ascending=[False, True]).reset_index(drop=True)
    print("\n--- Stage 3: Grouped Transformation (Country Weather Summary) ---")
    print(f"Observations aggregated: {len(df)} -> {len(summary)} country groups (unique countries seen: {before_groups})")
    return summary


def save_tables_to_sqlite(
    raw_df: pd.DataFrame,
    cleaned_df: pd.DataFrame,
    summary_df: pd.DataFrame,
    db_path: Path = DB_PATH,
) -> None:
    conn = None
    try:
        conn = get_connection(db_path)
        with conn:
            raw_df.to_sql(RAW_TABLE, conn, if_exists="replace", index=False)
            cleaned_df.to_sql(CLEANED_TABLE, conn, if_exists="replace", index=False)
            summary_df.to_sql(SUMMARY_TABLE, conn, if_exists="replace", index=False)
        
        print(f"\n--- Stage 4: SQLite Verification ({db_path}) ---")
        tables = conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name").fetchall()
        for (tbl,) in tables:
            count = conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
            print(f"  - {tbl}: {count} rows")
    except sqlite3.Error as exc:
        print(f"SQLite error: {exc}")
        if conn is not None:
            conn.rollback()
        raise
    finally:
        if conn is not None:
            conn.close()


def main() -> None:
    raw_input = pd.read_csv(RAW_CSV)    
    cleaned_input = pd.read_csv(CLEANED_CSV)

    prepared_raw = prepare_raw_df(raw_input)
    transformed_cleaned = clean_and_transform(cleaned_input)
    country_summary = build_country_summary(transformed_cleaned)

    save_tables_to_sqlite(prepared_raw, transformed_cleaned, country_summary, DB_PATH)


if __name__ == "__main__":
    main()