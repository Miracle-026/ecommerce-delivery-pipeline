"""One look for every chart."""

import plotly.graph_objects as go
import streamlit as st

BLUE, ORANGE = "#257de0", "#f47230"
INK, GREY, GRID = "#191919", "#666666", "#e7e7e7"


def show(figure: go.Figure, height: int = 340, percent_axis: str = "y", left: int = 48) -> None:
    """Apply the shared style and draw the chart. percent_axis is "x", "y", "xy" or ""."""
    figure.update_layout(
        height=height,
        margin={"l": left, "r": 8, "t": 28, "b": 40},
        plot_bgcolor="white",
        font={"color": GREY},
        hoverlabel={"bgcolor": "white", "font": {"color": INK}},
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.0, "x": 0},
        bargap=0.25,
    )
    figure.update_xaxes(gridcolor=GRID, zeroline=False, fixedrange=True)
    figure.update_yaxes(gridcolor=GRID, zeroline=False, fixedrange=True)
    if "x" in percent_axis:
        figure.update_xaxes(tickformat=".0%")
    if "y" in percent_axis:
        figure.update_yaxes(tickformat=".0%")
    st.plotly_chart(figure, theme=None, config={"displayModeBar": False})
