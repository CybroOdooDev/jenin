# -*- coding: utf-8 -*-
from odoo import fields, models


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    transporter_id = fields.Many2one(
        'res.partner',
        string='Transporter',
        domain="[('is_transporter', '=', True)]",
        check_company=True,
        tracking=True,
    )
    lr_no = fields.Char(string='LR / GR No.', copy=False, tracking=True)
    vehicle_no = fields.Char(string='Vehicle No.', copy=False, tracking=True)
