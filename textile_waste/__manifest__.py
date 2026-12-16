{
    'name': 'Textile Waste Management',
    'version': '20.0.1.0.0',
    'category': 'Manufacturing',
    'summary': 'Track textile process waste, rejected material handling, waste store stock, and disposal.',
    'description': """
Unified Waste Management for Textile ERP:
- Record Usable/Recyclable, Saleable Scrap/Seconds, and Disposal waste across Spinning, Weaving, Knitting, Dyeing, and QC.
- Automatically capture draft waste records from shift production entries and knitting production logs, or convert rejected lots from Deviations.
- Move usable/saleable waste into a Waste Store location or write off disposal waste to Scrap (with full costing integration).
- Track final handling (Reuse, Recycle, Sale to Waste Buyer, Vendor Return, or ETP/Scrap Disposal) and analyze waste by stage, reason, and machine.
""",
    'author': 'Cybrosys Techno Solutions',
    'depends': ['textile_base', 'stock', 'mrp', 'mail'],
    'data': [
        'security/ir.access.csv',
        'data/textile_waste_sequences.xml',
        'data/textile_waste_data.xml',
        'views/textile_waste_reason_views.xml',
        'views/textile_waste_views.xml',
        'views/textile_waste_reporting_views.xml',
        'views/mrp_production_views.xml',
        'views/stock_picking_views.xml',
        'views/res_config_settings_views.xml',
        'views/menus.xml',
    ],
    'uninstall_hook': 'uninstall_hook',
    'license': 'LGPL-3',
    'installable': True,
    'application': False,
    'auto_install': False,
}
