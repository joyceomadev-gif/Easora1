"""Pure-Python receivables aging (no ORM, unit-testable)."""

BUCKETS = ('current', 'd1_30', 'd31_60', 'd61_90', 'd90')


def empty_buckets():
    return dict.fromkeys(BUCKETS, 0.0)


def bucket_for(days_overdue):
    """Bucket name for the number of days past the due date (<= 0: not yet due)."""
    if days_overdue <= 0:
        return 'current'
    if days_overdue <= 30:
        return 'd1_30'
    if days_overdue <= 60:
        return 'd31_60'
    if days_overdue <= 90:
        return 'd61_90'
    return 'd90'


def compute_aging(rows, today):
    """Aggregate open receivable rows per partner.

    :param rows: iterable of dicts ``partner_id``, ``move_id``, ``due_date`` (date),
        ``amount`` (company currency, signed: invoices > 0, credit notes and
        unreconciled payments < 0), ``amount_currency``, ``currency`` (code) and
        ``is_company_currency``.
    :param today: reference date.
    :return: ``{partner_id: {buckets, total, overdue, overdue_count, foreign}}``;
        ``foreign`` maps a foreign currency code to its open amount in that currency.
        Credits are netted inside the bucket of their own date, there is no FIFO matching.
    """
    result = {}
    for row in rows:
        res = result.setdefault(row['partner_id'], {
            'buckets': empty_buckets(), 'total': 0.0, 'overdue': 0.0,
            'overdue_count': 0, 'foreign': {}, '_moves': set()})
        days = (today - row['due_date']).days
        res['buckets'][bucket_for(days)] += row['amount']
        res['total'] += row['amount']
        if days > 0 and row['amount'] > 0:
            res['_moves'].add(row['move_id'])
        if row.get('currency') and not row.get('is_company_currency', True):
            res['foreign'][row['currency']] = res['foreign'].get(row['currency'], 0.0) + row['amount_currency']
    for res in result.values():
        res['buckets'] = {k: round(v, 2) for k, v in res['buckets'].items()}
        res['total'] = round(res['total'], 2)
        res['overdue'] = round(res['total'] - res['buckets']['current'], 2)
        res['overdue_count'] = len(res.pop('_moves'))
    return result
