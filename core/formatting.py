from decimal import Decimal, InvalidOperation


def format_bdt(value):
    """Format a number as Bangladeshi taka with lakh/crore digit grouping.

    1234567.5 -> "৳ 12,34,567.50"
    """
    try:
        amount = Decimal(value if value not in (None, "") else 0)
    except InvalidOperation:
        return str(value)
    amount = amount.quantize(Decimal("0.01"))
    sign = "-" if amount < 0 else ""
    integer, fraction = f"{abs(amount):.2f}".split(".")
    if len(integer) > 3:
        head, tail = integer[:-3], integer[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        integer = ",".join(groups + [tail])
    return f"{sign}৳ {integer}.{fraction}"
