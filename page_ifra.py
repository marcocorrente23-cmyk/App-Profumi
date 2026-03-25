import pandas as pd

from ifra_ui import render_ifra_page


def render_page(recipe_df: pd.DataFrame):
    return render_ifra_page(recipe_df)
