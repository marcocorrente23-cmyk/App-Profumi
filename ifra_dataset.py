from pathlib import Path
import pandas as pd

BASE = Path(__file__).resolve().parents[1]
IFRA_CSV = BASE / "data" / "ifra_limits.csv"
ALLERGEN_CSV = BASE / "data" / "allergens_eu.csv"


def load_ifra_limits() -> pd.DataFrame:
    return pd.read_csv(IFRA_CSV)


def load_allergens() -> pd.DataFrame:
    return pd.read_csv(ALLERGEN_CSV)
