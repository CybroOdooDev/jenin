# -*- coding: utf-8 -*-

from . import models


def _post_init_hook(env):
    """Ensure existing warehouses have a Quality Check Centre and QC operation types."""
    env['stock.warehouse'].search([])._ensure_material_qc_setup()

