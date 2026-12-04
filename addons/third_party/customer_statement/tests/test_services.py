from datetime import date

from odoo.tests import BaseCase, tagged

from ..services import aging, statement

TODAY = date(2026, 6, 30)


def row(days_overdue, amount, partner_id=1, move_id=1, **kw):
    return dict({'partner_id': partner_id, 'move_id': move_id, 'amount': amount, 'amount_currency': amount,
                 'currency': 'USD', 'is_company_currency': True,
                 'due_date': date.fromordinal(TODAY.toordinal() - days_overdue)}, **kw)


@tagged('post_install', '-at_install')
class TestAgingService(BaseCase):

    def test_bucket_boundaries(self):
        expected = {-5: 'current', 0: 'current', 1: 'd1_30', 30: 'd1_30', 31: 'd31_60',
                    60: 'd31_60', 61: 'd61_90', 90: 'd61_90', 91: 'd90', 400: 'd90'}
        for days, bucket in expected.items():
            self.assertEqual(aging.bucket_for(days), bucket, days)

    def test_each_boundary_row_lands_in_its_bucket(self):
        rows = [row(d, 10, move_id=d) for d in (0, 1, 30, 31, 60, 61, 90, 91)]
        res = aging.compute_aging(rows, TODAY)[1]
        self.assertEqual(res['buckets'], {'current': 10, 'd1_30': 20, 'd31_60': 20, 'd61_90': 20, 'd90': 10})
        self.assertEqual(res['total'], 80)
        self.assertEqual(res['overdue'], 70)
        self.assertEqual(res['overdue_count'], 7)

    def test_credits_netted_per_bucket(self):
        rows = [row(45, 1000, move_id=1), row(45, -300, move_id=2), row(-4, -50, move_id=3)]
        res = aging.compute_aging(rows, TODAY)[1]
        self.assertEqual(res['buckets']['d31_60'], 700)
        self.assertEqual(res['buckets']['current'], -50)
        self.assertEqual(res['total'], 650)
        self.assertEqual(res['overdue'], 700)
        self.assertEqual(res['overdue_count'], 1)  # the credit is not an overdue invoice

    def test_foreign_currency_retained(self):
        rows = [row(10, 2000, currency='EUR', amount_currency=1000, is_company_currency=False),
                row(40, 500, currency='EUR', amount_currency=250, is_company_currency=False),
                row(5, 100)]
        res = aging.compute_aging(rows, TODAY)[1]
        self.assertEqual(res['foreign'], {'EUR': 1250})
        self.assertEqual(res['total'], 2600)

    def test_partners_are_separate(self):
        res = aging.compute_aging([row(5, 10, partner_id=1), row(5, 20, partner_id=2)], TODAY)
        self.assertEqual((res[1]['total'], res[2]['total']), (10, 20))

    def test_running_balance(self):
        lines, closing, debit, credit = statement.build_statement(
            100, [{'debit': 50, 'credit': 0}, {'debit': 0, 'credit': 30}, {'debit': 10, 'credit': 0}])
        self.assertEqual([x['balance'] for x in lines], [150, 120, 130])
        self.assertEqual((closing, debit, credit), (130, 60, 30))
