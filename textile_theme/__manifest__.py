# -*- coding: utf-8 -*-
{
    'name': 'Textile Theme',
    'version': '20.0.1.0.0',
    'category': 'Theme/Backend',
    'summary': 'Industrial Indigo & Loom Teal backend theme with collapsible sidebar for Textile ERP.',
    'author': 'Textile ERP',
    'license': 'LGPL-3',
    'depends': ['web', 'textile_base'],
    'data': [
        'data/textile_theme_menus.xml',
    ],
    'assets': {
        'web._assets_primary_variables': [
            (
                'before',
                'web/static/src/scss/primary_variables.scss',
                'textile_theme/static/src/scss/primary_variables.scss',
            ),
        ],
        'web.assets_backend': [
            'textile_theme/static/src/scss/theme.scss',
            'textile_theme/static/src/app_rail/app_rail.scss',
            'textile_theme/static/src/app_rail/app_rail.js',
            'textile_theme/static/src/app_rail/app_rail.xml',
            'textile_theme/static/src/app_grid/app_grid.scss',
            'textile_theme/static/src/app_grid/app_grid.js',
            'textile_theme/static/src/app_grid/app_grid.xml',
        ],
    },
    'installable': True,
    'application': False,
    'auto_install': False,
}

