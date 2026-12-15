# -*- coding: utf-8 -*-
from . import models


def uninstall_hook(env):
    """Purge orphan mail records belonging to deviation and CAPA models."""
    orphan_models = ['textile.capa', 'textile.deviation']
    env['mail.followers'].sudo().search(
        [('res_model', 'in', orphan_models)]
    ).unlink()
    env['mail.activity'].sudo().search(
        [('res_model', 'in', orphan_models)]
    ).unlink()
    env['mail.message'].sudo().search(
        [('model', 'in', orphan_models)]
    ).unlink()

