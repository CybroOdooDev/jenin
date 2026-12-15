# -*- coding: utf-8 -*-
from odoo import fields, models


class ResCompany(models.Model):
    """Add rejected-lot segregation location setting on company."""

    _inherit = 'res.company'

    textile_rejected_location_id = fields.Many2one(
        'stock.location',
        string='Rejected Material Location',
        domain="[('usage', 'in', ('internal', 'inventory')), '|', ('company_id', '=', False), ('company_id', '=', id)]",
        check_company=True,
        help='Destination stock location where lots rejected by a closed Deviation are segregated.',
    )

