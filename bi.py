"""bi.py - business-intelligence layer: decides when a KPI, chart or table is useful and builds it."""
import numpy as np
import pandas as pd
import plotly.express as px

from config import CURRENCY


MONEY_WORDS = ("revenue", "sales", "price", "freight", "value", "amount", "aov")
PERCENT_MARKERS = ("pct", "percent", "%")
RATIO_WORDS = ("rate", "share", "ratio")
TIME_WORDS = ("month", "date", "year", "day", "week", "quarter")
PROPORTION_WORDS = ("share", "proportion", "percentage", "split", "breakdown", "distribution", "mix", "composition")


def pretty(name):
    return str(name).replace("_", " ").title()


def _is_time_col(name, series):
    if any(w in str(name).lower() for w in TIME_WORDS):
        return True
    sample = series.dropna().astype(str).head(5)
    return len(sample) > 0 and bool(sample.str.match(r"^\d{4}-\d{2}").all())


def choose_visual(df, question=""):
    """Pick KPI / line / bar / pie / table / none from the SHAPE of the result and the wording of the question."""
    spec = {"type": "table", "x": None, "y": None, "orientation": "v", "reason": ""}
    if df is None or df.empty:
        spec.update(type="none", reason="No data to show")
        return spec
    n = len(df)
    if n == 1:
        spec.update(type="kpi", reason="One row: shown as KPI cards, a chart would add nothing")
        return spec

    num = df.select_dtypes("number").columns.tolist()
    other = [c for c in df.columns if c not in num]
    if not num:
        spec.update(reason="No numeric column to plot")
        return spec

    time_cols = [c for c in other if _is_time_col(c, df[c])]
    if time_cols:
        x = time_cols[0]
    elif other:
        x = other[0]
    else:   # only numbers: use a small whole-number column as the category (for example review_score)
        cat_like = [c for c in num if df[c].nunique() <= 12 and (df[c] % 1 == 0).all()]
        if cat_like and len(num) >= 2:
            x = cat_like[0]
        else:
            spec.update(reason="Only numeric columns and no category to group by")
            return spec
    y_options = [c for c in num if c != x]
    if not y_options:
        spec.update(reason="No numeric measure to plot")
        return spec
    y = y_options[0]
    spec.update(x=x, y=y)

    is_time = _is_time_col(x, df[x])
    q = question.lower()
    if is_time and n >= 3:
        spec.update(type="line", reason="Values over time: line chart")
    elif any(w in q for w in PROPORTION_WORDS) and 2 <= n <= 6 and (df[y] >= 0).all():
        spec.update(type="pie", reason="Shares of a whole with few categories: donut chart")
    elif 2 <= n <= 25:
        long_labels = (x in other) and (n > 6 or df[x].astype(str).str.len().max() > 12)
        spec.update(type="bar", orientation="h" if long_labels else "v", reason="Comparison across categories: bar chart")
    else:
        spec.update(type="table", reason="Too many categories for a readable chart: table only")
    return spec


def make_chart(df, spec):
    """Build the Plotly figure described by choose_visual(). Returns None when no chart is wanted."""
    t, x, y = spec["type"], spec["x"], spec["y"]
    if t not in ("line", "bar", "pie"):
        return None
    title = f"{pretty(y)} by {pretty(x)}"
    if t == "line":
        fig = px.line(df.sort_values(x), x=x, y=y, markers=True, title=title)
    elif t == "pie":
        fig = px.pie(df, names=x, values=y, hole=0.45, title=title)
    elif spec["orientation"] == "h":
        fig = px.bar(df.sort_values(y), x=y, y=x, orientation="h", title=title)
    else:
        d = df.copy()
        if pd.api.types.is_numeric_dtype(d[x]):
            d[x] = d[x].astype(str)          # treat whole-number categories (1..5) as labels
        fig = px.bar(d, x=x, y=y, title=title)
    fig.update_layout(margin=dict(l=10, r=10, t=50, b=10))
    return fig


def low_period_note(df, spec):
    """For line charts: name periods far below the typical level (often incomplete first or last months)."""
    if spec.get("type") != "line":
        return ""
    s = df[spec["y"]].astype(float)
    median = s.median()
    if median <= 0:
        return ""
    low = df.loc[s < 0.10 * median, spec["x"]].astype(str).tolist()
    if not low:
        return ""
    return (f"Note: {', '.join(low[:6])} {'is' if len(low) == 1 else 'are'} below 10% of the typical value. "
            "The first and last periods of a dataset are often incomplete, so read these points with care.")


def format_value(label, value):
    """Format one KPI value: money, percent, count or text."""
    l = str(label).lower()
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return "n/a"
    if isinstance(value, (int, float, np.integer, np.floating)):
        if any(m in l for m in PERCENT_MARKERS):
            return f"{value:,.2f}%"
        if any(w in l for w in RATIO_WORDS):
            return f"{value:,.4g}"
        if any(w in l for w in MONEY_WORDS):
            return f"{CURRENCY} {value:,.2f}"
        if float(value).is_integer():
            return f"{int(value):,}"
        return f"{value:,.2f}"
    return str(value)


def kpi_items(df):
    """Single-row result -> list of (label, formatted value) for KPI cards."""
    row = df.iloc[0]
    return [(pretty(c), format_value(c, row[c])) for c in df.columns]
