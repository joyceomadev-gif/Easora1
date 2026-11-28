# -*- coding: utf-8 -*-
from . import models
from . import controllers


def _patch_list_dbs():
    """Fallback to explicit single db_name when tenant DB is owned by postgres."""
    from odoo.service import db as _odoo_db
    from odoo.tools import config as _odoo_config

    orig_list_dbs = _odoo_db.list_dbs
    if getattr(orig_list_dbs, "_saas_client_patched", False):
        return

    def _list_dbs_with_fallback(force=False):
        dbs = orig_list_dbs(force=force)
        if not dbs and (force or _odoo_config.get("list_db")):
            db_name = _odoo_config.get("db_name")
            if isinstance(db_name, (list, tuple)):
                return [d for d in db_name if d]
            if isinstance(db_name, str) and db_name and "," not in db_name:
                return [db_name]
        return dbs

    _list_dbs_with_fallback._saas_client_patched = True
    _odoo_db.list_dbs = _list_dbs_with_fallback


_patch_list_dbs()
