"""Rupee amounts as Indian readers write them: lakh/crore grouping.

The PDFs used Python's ``{:,.2f}``, i.e. Western grouping — ₹1 crore printed
as "10,000,000.00" while the app shows "₹1,00,00,000". Same grouping as the
app's ``formatInr`` (en_IN): the last three digits, then pairs.
"""


def inr(amount: float, decimals: int = 2) -> str:
    neg = amount < 0
    text = f"{abs(amount):.{decimals}f}"
    whole, _, frac = text.partition(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        pairs = []
        while len(head) > 2:
            pairs.insert(0, head[-2:])
            head = head[:-2]
        if head:
            pairs.insert(0, head)
        whole = ",".join(pairs + [tail])
    out = whole + ("." + frac if frac else "")
    return "-" + out if neg else out
