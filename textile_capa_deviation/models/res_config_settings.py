# -*- coding: utf-8 -*-
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    """Expose Rejected Material Location in Textile Management Settings."""

    _inherit = 'res.config.settings'

    textile_rejected_location_id = fields.Many2one(
        related='company_id.textile_rejected_location_id',
        readonly=False,
    )

