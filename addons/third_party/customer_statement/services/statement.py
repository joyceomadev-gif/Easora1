"""Pure-Python statement running balance."""


def build_statement(opening_balance, lines):
    """Add a running balance to ``lines`` (dicts with ``debit``/``credit``), in order.

    :return: ``(lines_with_balance, closing_balance, total_debit, total_credit)``
    """
    balance = opening_balance
    debit = credit = 0.0
    out = []
    for line in lines:
        balance += line['debit'] - line['credit']
        debit += line['debit']
        credit += line['credit']
        out.append(dict(line, balance=round(balance, 2)))
    return out, round(balance, 2), round(debit, 2), round(credit, 2)
