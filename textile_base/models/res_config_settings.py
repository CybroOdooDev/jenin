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
    module_textile_quality = fields.Boolean(
        string='Quality Control',
        help='Install Textile Quality to enable control points, quality checks, and quality alerts.',
    )
    module_textile_gatepass = fields.Boolean(
        string='Gate Pass',
        help='Install Textile Gate Pass to enable numbered inward and outward gate pass slips for receipts and deliveries.',
    )
    module_textile_commission = fields.Boolean(
        string='Sales Commission',
        help='Install Textile Sales Commission to enable salesperson and sales team commission plans, targets, and reports.',
    )
