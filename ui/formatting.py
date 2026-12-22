"""Text formatting shared by the screens."""


def money(value: float) -> str:
    sign = "-" if round(value) < 0 else ""
    return f"{sign}${abs(round(value)):,}"


def markdown_money(value: float) -> str:
    """Escapes the dollar sign, which Streamlit markdown would otherwise read as math."""
    return money(value).replace("$", "\\$")
