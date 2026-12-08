# -*- coding: utf-8 -*-
{
    'name': 'Textile Gate Pass',
    'version': '20.0.1.0.0',
    'summary': 'Numbered gate-in / gate-out passes for Textile receipts and deliveries',
    'description': """
Textile Gate Pass
=================
Adapted from the ``gatepass_slip`` module by Cybrosys Techno Solutions (LGPL-3).

* Gate pass number from a sequence (GP/<year>/00001), stamped on first print.
* Reuses Transporter, LR/GR No. and Vehicle No. from ``textile_purchase``.
* Inward slip for receipts, outward slip for delivery orders.
* Lot / batch and secondary-unit quantities on the product table.
""",
    'category': 'Manufacturing',
    'author': 'Textile ERP (based on gatepass_slip by Cybrosys Techno Solutions)',
    'depends': ['stock', 'textile_purchase'],
    'data': [
        'data/gatepass_sequence.xml',
        'report/gatepass_reports.xml',
        'report/gatepass_templates.xml',
        'views/stock_picking_views.xml',
    ],
    'license': 'LGPL-3',
    'installable': True,
    'application': False,
    'auto_install': False,
}
