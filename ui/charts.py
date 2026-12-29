"""Plotly charts. Color marks the offer (cash or residual) or gain vs. loss, nothing else."""
import numpy as np
import pandas as pd
import plotly.graph_objects as go

BLUE, ORANGE, RED, GRAY = "#257de0", "#f47230", "#ec4647", "#666666"
INK, GRID, AXIS = "#191919", "#e7e7e7", "#c2c2c2"
OFFER_COLORS = {"Cash": BLUE, "Residual support": ORANGE}
MONEY_FORMAT = "$,.0f"
HISTOGRAM_BINS = 60
MARKET_VALUE_BIN = 0.025  # 2.5 points of MSRP


def _style(figure: go.Figure, title: str, x_title: str = "", y_title: str = "") -> go.Figure:
    figure.update_layout(
        title={"text": title, "font": {"size": 16, "color": INK}},
        height=380, margin={"l": 10, "r": 20, "t": 60, "b": 10},
        plot_bgcolor="white", paper_bgcolor="white", font={"color": GRAY}, bargap=0.25,
        dragmode=False,  # so a swipe on a phone scrolls the page instead of zooming the chart
        legend={"orientation": "h", "y": 1.02, "yanchor": "bottom", "x": 1, "xanchor": "right"},
    )
    figure.update_xaxes(title=x_title, showgrid=False, linecolor=AXIS, zeroline=False, automargin=True)
    figure.update_yaxes(title=y_title, gridcolor=GRID, zerolinecolor=AXIS, automargin=True)
    return figure


def profit_waterfall(drivers: dict[str, float], capital_charge: float) -> go.Figure:
    names = [*drivers, "Net profit", "Capital charge", "Lender profit"]
    values = [*drivers.values(), 0.0, -capital_charge, 0.0]
    measures = ["relative"] * len(drivers) + ["total", "relative", "total"]
    net_profit = sum(drivers.values())
    shown = [*drivers.values(), net_profit, -capital_charge, net_profit - capital_charge]
    figure = go.Figure(go.Waterfall(
        orientation="h", y=names, x=values, measure=measures, customdata=shown,
        text=[f"{value:,.0f}" for value in shown], textposition="outside", cliponaxis=False,
        increasing={"marker": {"color": BLUE}}, decreasing={"marker": {"color": RED}},
        totals={"marker": {"color": GRAY}}, connector={"line": {"color": AXIS, "width": 1}},
        hovertemplate="%{y}: %{customdata:$,.0f}<extra></extra>",
    ))
    figure = _style(figure, "What drives lender profit ($ per lease)")
    bar_ends = [0.0, *np.cumsum(list(drivers.values())), net_profit - capital_charge]
    label_room = 0.25 * (max(bar_ends) - min(bar_ends))  # keeps amounts off the names on a phone
    figure.update_xaxes(tickformat=MONEY_FORMAT, showgrid=True, gridcolor=GRID, zeroline=True,
                        zerolinecolor=AXIS, nticks=5,
                        range=[min(bar_ends) - label_room, max(bar_ends) + label_room])
    return figure.update_yaxes(autorange="reversed", showgrid=False)


def profit_histogram(lender_profit: np.ndarray, expected: float, worst: float) -> go.Figure:
    counts, edges = np.histogram(lender_profit, bins=HISTOGRAM_BINS)
    centers = (edges[:-1] + edges[1:]) / 2
    figure = go.Figure(go.Bar(
        x=centers, y=counts / counts.sum(), marker_color=np.where(centers < 0, RED, BLUE),
        hovertemplate="About %{x:$,.0f}: %{y:.1%} of scenarios<extra></extra>",
    ))
    figure = _style(figure, "Lender profit across scenarios",
                    "Lender profit per lease (red = loss)", "Share of scenarios")
    figure.update_layout(bargap=0.08)
    figure.add_vline(x=expected, line_color=INK, line_width=1.5,
                     annotation_text="Expected", annotation_position="top left")
    figure.add_vline(x=worst, line_color=INK, line_width=1.5,
                     annotation_text="Worst 5% average", annotation_position="top left")
    figure.update_xaxes(tickformat=MONEY_FORMAT)
    return figure.update_yaxes(tickformat=".0%")


def market_value_forecast(
    history: pd.Series, value_range: pd.DataFrame, contract_residual: float,
) -> go.Figure:
    """Actual used values, then the forecast; all in % of MSRP."""
    figure = go.Figure()
    months = value_range.index.to_timestamp()
    for low, high, name, fill in (
        (0.05, 0.95, "90% of simulations", "rgba(37,125,224,0.15)"),
        (0.25, 0.75, "Middle half", "rgba(37,125,224,0.30)"),
    ):
        figure.add_scatter(x=months, y=value_range[low], mode="lines", line_width=0,
                           showlegend=False, name=f"{low:.0%} are below",
                           hovertemplate="%{y:.1%}")
        figure.add_scatter(x=months, y=value_range[high], mode="lines", line_width=0,
                           fill="tonexty", fillcolor=fill, name=name,
                           hovertemplate=f"%{{y:.1%}}<extra>{high:.0%} are below</extra>")
    figure.add_scatter(x=months, y=value_range[0.50], mode="lines", name="Middle outcome",
                       line={"color": BLUE, "width": 2, "dash": "dot"}, hovertemplate="%{y:.1%}")
    figure.add_scatter(x=history.index.to_timestamp(), y=history, mode="lines", name="Actual",
                       line={"color": BLUE, "width": 2}, hovertemplate="%{y:.1%}")
    figure.add_scatter(x=[history.index[0].to_timestamp(), months[-1]], y=[contract_residual] * 2,
                       mode="lines", name=f"Contract residual {contract_residual:.1%}",
                       line={"color": INK, "width": 1.5}, hoverinfo="skip")
    figure = _style(figure, "Used values: actual, then forecast", "", "% of MSRP")
    figure.update_layout(hovermode="x unified", margin_b=60, legend={
        "y": -0.15, "yanchor": "top", "x": 0, "xanchor": "left", "traceorder": "reversed"})
    return figure.update_yaxes(tickformat=".0%")


def market_value_histogram(market_value: np.ndarray, contract_residual: float) -> go.Figure:
    """Both inputs in % of MSRP. A bin edge sits on the residual so each bar is one side of it."""
    first = np.floor((market_value.min() - contract_residual) / MARKET_VALUE_BIN)
    last = max(np.ceil((market_value.max() - contract_residual) / MARKET_VALUE_BIN), first + 1)
    edges = contract_residual + np.arange(first, last + 1) * MARKET_VALUE_BIN
    counts, _ = np.histogram(market_value, bins=edges)
    centers = (edges[:-1] + edges[1:]) / 2
    figure = go.Figure(go.Bar(
        x=centers, y=counts / len(market_value), customdata=np.column_stack([edges[:-1], edges[1:]]),
        marker_color=np.where(centers < contract_residual, RED, BLUE),
        hovertemplate="%{customdata[0]:.1%} to %{customdata[1]:.1%}: "
                      "%{y:.1%} of simulations<extra></extra>",
    ))
    figure = _style(figure, "Market value at lease end",
                    "% of MSRP (red = below contract residual)", "Share of simulations")
    figure.update_layout(bargap=0.08)
    figure.add_vline(x=contract_residual, line_color=INK, line_width=1.5,
                     annotation_text=f"Contract residual {contract_residual:.1%}",
                     annotation_position="top right")
    figure.update_xaxes(tickformat=".0%")
    return figure.update_yaxes(tickformat=".0%")


def used_value_line(curve: pd.DataFrame, column: str, title: str, y_title: str) -> go.Figure:
    figure = go.Figure(go.Scatter(
        x=curve["change"], y=curve[column], mode="lines", line={"color": BLUE, "width": 2},
        hovertemplate="Used values %{x:+.1%}: %{y:$,.0f}<extra></extra>",
    ))
    figure = _style(figure, title, "Used values vs. trend", y_title)
    figure.update_layout(hovermode="x")
    figure.update_xaxes(tickformat="+.0%")
    return figure.update_yaxes(tickformat=MONEY_FORMAT)


def severity_bars(profile: pd.DataFrame, column: str, title: str, value_format: str) -> go.Figure:
    figure = go.Figure(go.Bar(
        x=profile["severity"], y=profile[column], marker_color=np.where(profile[column] < 0, RED, BLUE),
        hovertemplate="%{x}: %{y:" + value_format + "}<extra></extra>",
    ))
    figure = _style(figure, title, "Market value vs. contract residual")
    return figure.update_yaxes(tickformat=value_format)


def offer_bars(table: pd.DataFrame, title: str) -> go.Figure:
    """Grouped bars: one group per party, one color per offer."""
    figure = go.Figure()
    for offer, color in OFFER_COLORS.items():
        figure.add_bar(
            name=offer, x=table.index, y=table[offer], marker_color=color,
            text=[f"{value:,.0f}" for value in table[offer]], textposition="outside",
            cliponaxis=False,
            hovertemplate=offer + ", %{x}: %{y:$,.0f}<extra></extra>")
    figure = _style(figure, title)
    figure.update_layout(barmode="group")
    return figure.update_yaxes(tickformat=MONEY_FORMAT)


def mix_line(curve: pd.DataFrame) -> go.Figure:
    labels = [""] * len(curve)
    labels[0], labels[-1] = "All residual", "All cash"
    label_positions = ["bottom left"] + ["top right"] * (len(curve) - 1)  # clear of the line
    figure = go.Figure(go.Scatter(
        x=curve["expected_combined"], y=curve["worst_5pct_combined"], text=labels,
        customdata=curve[["cash_rebate", "residual_subvention"]],
        mode="lines+markers+text", textposition=label_positions, cliponaxis=False,
        line={"color": BLUE, "width": 2}, marker={"size": 9},
        hovertemplate="Cash %{customdata[0]:$,.0f} + residual %{customdata[1]:$,.0f}<br>"
                      "Expected %{x:$,.0f}<br>Worst 5%% average %{y:$,.0f}<extra></extra>",
    ))
    figure = _style(figure, "Expected vs. bad case for each mix",
                    "Expected combined profit (right is better)", "Worst 5% average (up is better)")
    return figure.update_xaxes(tickformat=MONEY_FORMAT).update_yaxes(tickformat=MONEY_FORMAT)


def endings_by_month(returned: np.ndarray, bought: np.ndarray) -> go.Figure:
    figure = go.Figure()
    for name, share, color in [("Returned", returned, RED), ("Bought out", bought, BLUE)]:
        figure.add_bar(name=name, x=np.arange(1, len(share) + 1), y=share, marker_color=color,
                       hovertemplate="Month %{x}: %{y:.1%}<extra>" + name + "</extra>")
    figure = _style(figure, "When leases end", "Month of lease", "Share of leases signed")
    figure.update_layout(barmode="stack", bargap=0.1)
    return figure.update_yaxes(tickformat=".0%")
