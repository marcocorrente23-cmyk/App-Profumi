import pandas as pd
import streamlit as st

from ui_components import data_table, section_header


def render_ingredienti_page(catalog_df: pd.DataFrame, save_callback, reload_callback):
    section_header("Ingredienti", "Catalogo ingredienti con editing rapido")
    if st.button("Aggiorna catalogo", key="new_ing_reload"):
        reload_callback()
    edit = st.data_editor(catalog_df, use_container_width=True, num_rows="dynamic", key="new_ing_editor")
    if st.button("Salva modifiche ingredienti", key="new_ing_save"):
        save_callback(edit)
        st.success("Catalogo aggiornato")
