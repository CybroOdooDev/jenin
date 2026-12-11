{
    'name': 'Textile Costing',
    'version': '20.0.1.2.0',
    'summary': 'Manufacturing, expense and subcontract cost reporting',
    'category': 'Manufacturing',
    'depends': ['mrp_account', 'hr_expense', 'mrp_subcontracting_purchase'],
    'data': [
        'security/ir.access.csv',
        'views/mrp_production_views.xml',
        'views/account_move_views.xml',
        'views/hr_expense_views.xml',
        'views/subcontract_mrp_production_views.xml',
    ],
    'pre_init_hook': 'pre_init_hook',
    'license': 'LGPL-3',
    'installable': True,
}
