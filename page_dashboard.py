import pandas as pd
import streamlit as st

from ui_components import card, data_table, section_header


def render_dashboard_page(catalog_df: pd.DataFrame, accords_list: list, fragrances_list: list, reports_cache: list, stock_value: float, low_stock_df: pd.DataFrame):
    section_header("Dashboard", "Panoramica rapida laboratorio")
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        card("Ingredienti", str(len(catalog_df)), icon="🧪")
    with c2:
        card("Accordi", str(len(accords_list)), icon="🧩")
    with c3:
        card("Fragranze", str(len(fragrances_list)), icon="🌸")
    with c4:
        card("Valore stock", f"€ {stock_value:.2f}", icon="💶")

    st.markdown("### Scorte critiche")
    if low_stock_df.empty:
        st.success("Nessuna criticità")
    else:
        data_table(low_stock_df[["nome", "giacenza_ml", "boccetta_ml"]])

    st.markdown("### Ultimi report")
    if reports_cache:
        st.write("\n".join([f"- {r['name']}" for r in reports_cache[:5]]))
    else:
        st.info("Nessun report disponibile")
