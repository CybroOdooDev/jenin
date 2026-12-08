# -*- coding: utf-8 -*-
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    enable_knitting_batch_assignment = fields.Boolean(
        string='Enable Knitting Batch Assignment',
        config_parameter='textile_knitting.enable_batch_assignment',
        help=(
            'When enabled, shows batch capacity/batch size options on knitting machines '
            'and programmes, and splits Knitting Orders across free compatible machines.'
        ),
    )
