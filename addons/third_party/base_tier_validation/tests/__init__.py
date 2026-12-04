# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
import importlib.util

if importlib.util.find_spec("odoo_test_helper"):
    from . import test_tier_validation
    from . import test_tier_validation_reminder
