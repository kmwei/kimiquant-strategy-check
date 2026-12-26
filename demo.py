"""Synthetic example for the checker. Never run this as a trading strategy."""

def handlebar(ContextInfo):
    prices = history.shift(-1)
    if prices.iloc[-1] > 0:
        passorder(23, 1101, "DEMO", "DEMO", 5, -1, 0, ContextInfo)
