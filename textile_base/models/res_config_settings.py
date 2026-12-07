# -*- coding: utf-8 -*-
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    create_mo_on_receipt = fields.Boolean(
        string='Create MO on Yarn Receipt Validation',
        config_parameter='textile_base.create_mo_on_receipt',
        help=(
            'When enabled, confirming Production Planning with yarn shortages generates '
            'Purchase Orders and creates the Manufacturing Order only after the yarn '
            'receipt is validated. When disabled, confirming Production Planning creates '
            'the Manufacturing Order immediately using the standard Odoo flow.'
        ),
    )
    enable_material_requisition = fields.Boolean(
        string='Enable Material Requisition Slips',
        config_parameter='textile_base.enable_material_requisition',
        help=(
            'When enabled, allows creating, approving, issuing, and printing '
            'Material Requisition Slips from Production Planning or Weaving. '
            'When disabled, the standard workflow is used.'
        ),
    )
