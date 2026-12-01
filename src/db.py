from pathlib import Path
import sqlite3
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
RAW_CSV = BASE_DIR / "data" / "raw" / "raw_weather.csv"
CLEANED_CSV = BASE_DIR / "data" / "processed" / "cleaned_weather.csv"
DB_PATH = BASE_DIR / "db" / "weather_capstone.db"
TABLE_NAME = "cleaned_weather"


def get_connection(db_path: Path = DB_PATH) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = 1")
    return conn


def clean_and_transform(cleaned_df: pd.DataFrame) -> pd.DataFrame:
    before_rows = len(cleaned_df)
    before_dupes = int(cleaned_df.duplicated().sum())
    before_nulls = cleaned_df.isna().sum().to_dict()

    df = cleaned_df.copy()
    for col in ["city", "country", "temp_tier", "condition_clean", "local_time_raw", "source_url"]:
        if col in df.columns:
            df[col] = df[col].astype(str).str.strip()

    df["temp_f"] = pd.to_numeric(df["temp_f"], errors="coerce")
    df["temp_c"] = pd.to_numeric(df["temp_c"], errors="coerce")
    df["wind_mph"] = pd.to_numeric(df["wind_mph"], errors="coerce")

    if "condition_clean" in df.columns:
        df["condition_clean"] = df["condition_clean"].replace({"": "Not Listed"}).fillna("Not Listed")

    df = df.drop_duplicates().reset_index(drop=True)

    print("\n--- Before / After Cleaning & Transformation ---")
    print(f"Rows: {before_rows} -> {len(df)} | Exact duplicates removed: {before_dupes}")
    print(f"Missing values per column (before): {before_nulls}")
    print(f"Missing values per column (after):  {df.isna().sum().to_dict()}")
    return df


def save_to_sqlite(df: pd.DataFrame, db_path: Path = DB_PATH, table_name: str = TABLE_NAME) -> None:
    conn = None
    try:
        conn = get_connection(db_path)
        df.to_sql(table_name, conn, if_exists="replace", index=False)
        conn.commit()

        count = conn.execute(f"SELECT COUNT(*) FROM {table_name}").fetchone()[0]
        print(f"\nSaved {count} rows to '{table_name}' in {db_path}")
    except sqlite3.Error as exc:
        print(f"SQLite error: {exc}")
        if conn is not None:
            conn.rollback()
        raise
    finally:
        if conn is not None:
            conn.close()


def main() -> None:
    cleaned_input = pd.read_csv(CLEANED_CSV)
    transformed_df = clean_and_transform(cleaned_input)
    save_to_sqlite(transformed_df, DB_PATH, TABLE_NAME)


if __name__ == "__main__":
    main()