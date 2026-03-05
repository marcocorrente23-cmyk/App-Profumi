import pandas as pd


def compute_formula_percentages(formula_rows: pd.DataFrame) -> dict:
    if formula_rows is None or formula_rows.empty:
        return {}
    df = formula_rows.copy()
    if "ml" in df.columns:
        total = float(pd.to_numeric(df["ml"], errors="coerce").fillna(0).sum())
        if total <= 0:
            return {}
        return {str(r["nome"]): float(r["ml"]) / total * 100 for _, r in df.iterrows()}
    if "parti_per_mille" in df.columns:
        return {str(r["nome"]): float(r.get("parti_per_mille", 0)) / 10 for _, r in df.iterrows()}
    return {}


def check_ifra_limits(formula_pct: dict, limits_df: pd.DataFrame, product_category: str) -> list[dict]:
    violations = []
    if not formula_pct:
        return violations
    for name, pct in formula_pct.items():
        match = limits_df[(limits_df["name"].str.lower() == str(name).lower()) & (limits_df["ifra_category"].str.lower() == product_category.lower())]
        if match.empty:
            continue
        lim = float(match.iloc[0]["max_pct"])
        if pct > lim:
            violations.append({
                "materiale": name,
                "limite": lim,
                "valore": round(pct, 3),
                "delta": round(pct - lim, 3),
                "severity": "high" if pct > lim * 1.25 else "medium",
            })
    return violations


def check_allergens(formula_rows: pd.DataFrame, allergens_df: pd.DataFrame) -> list[dict]:
    flags = []
    if formula_rows is None or formula_rows.empty:
        return flags
    names = set(formula_rows["nome"].astype(str).str.lower())
    for _, row in allergens_df.iterrows():
        if str(row["name"]).lower() in names:
            flags.append({
                "materiale": row["name"],
                "label_required": bool(row.get("label_required", True)),
                "note": row.get("notes", ""),
            })
    return flags


def summarize_compliance(violations: list[dict], flags: list[dict]) -> dict:
    if violations:
        return {"status": "FAIL", "score": max(0, 100 - len(violations) * 20), "recommended_actions": ["Riduci ingredienti oltre soglia IFRA", "Ricalcola formula"]}
    if flags:
        return {"status": "WARN", "score": max(60, 100 - len(flags) * 5), "recommended_actions": ["Verifica etichettatura allergeni"]}
    return {"status": "PASS", "score": 100, "recommended_actions": ["Conformità indicativa positiva"]}
