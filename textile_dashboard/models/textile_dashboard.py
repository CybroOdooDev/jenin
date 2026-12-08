# -*- coding: utf-8 -*-
from datetime import timedelta

from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models


class TextileDashboard(models.AbstractModel):
    _name = 'textile.dashboard'
    _description = 'Textile ERP Executive Dashboard'

    @api.model
    def get_dashboard_data(self):
        company = self.env.company
        company_id = company.id
        currency_symbol = company.currency_id.symbol or ''
        today = fields.Date.context_today(self)
        month_start = today.replace(day=1)

        Mo = self.env['mrp.production']
        SaleOrder = self.env['sale.order']
        PurchaseOrder = self.env['purchase.order']
        Picking = self.env['stock.picking']
        Product = self.env['product.product']
        Workcenter = self.env['mrp.workcenter']
        MaintReq = self.env['maintenance.request']

        # ---------------------------------------------------------------------
        # 1. Production (Knitting & Weaving)
        # ---------------------------------------------------------------------
        base_mo_domain = [('company_id', '=', company_id)]
        active_mo_states = ('confirmed', 'progress', 'to_close')
        has_prod_type = 'production_type' in Mo._fields
        has_prod_planning = 'production_planning_id' in Mo._fields

        if has_prod_type:
            knitting_active_domain = base_mo_domain + [
                ('production_type', '=', 'knitting'),
                ('state', 'in', active_mo_states),
            ]
            knitting_done_mos = Mo.search(base_mo_domain + [
                ('production_type', '=', 'knitting'),
                ('state', '=', 'done'),
            ])
        else:
            knitting_active_domain = [('id', '=', 0)]
            knitting_done_mos = Mo.browse()

        if has_prod_planning:
            weaving_active_domain = base_mo_domain + [
                ('production_planning_id', '!=', False),
                ('state', 'in', active_mo_states),
            ]
            weaving_done_mos = Mo.search(base_mo_domain + [
                ('production_planning_id', '!=', False),
                ('state', '=', 'done'),
            ])
        else:
            weaving_active_domain = [('id', '=', 0)]
            weaving_done_mos = Mo.browse()

        if has_prod_type and has_prod_planning:
            active_production_domain = base_mo_domain + [
                ('state', 'in', active_mo_states),
                '|',
                ('production_type', '=', 'knitting'),
                ('production_planning_id', '!=', False),
            ]
        elif has_prod_type:
            active_production_domain = knitting_active_domain
        elif has_prod_planning:
            active_production_domain = weaving_active_domain
        else:
            active_production_domain = [('id', '=', 0)]

        active_knitting_count = Mo.search_count(knitting_active_domain)
        active_weaving_count = Mo.search_count(weaving_active_domain)
        active_production_total = active_knitting_count + active_weaving_count

        # ---------------------------------------------------------------------
        # 2. Sales & Purchases
        # ---------------------------------------------------------------------
        sales_month_domain = [
            ('company_id', '=', company_id),
            ('state', 'in', ('sale', 'done')),
            ('date_order', '>=', fields.Datetime.to_string(month_start)),
        ]
        sales_month = SaleOrder.search(sales_month_domain)
        sales_month_total = round(sum(sales_month.mapped('amount_total')), 2)

        all_confirmed_sales = SaleOrder.search([
            ('company_id', '=', company_id),
            ('state', 'in', ('sale', 'done')),
        ])
        to_deliver_sales = all_confirmed_sales.filtered(
            lambda so: so.delivery_status != 'full'
        ) if 'delivery_status' in SaleOrder._fields else all_confirmed_sales
        delivered_count = len(all_confirmed_sales) - len(to_deliver_sales)
        fulfillment_rate = (
            round((delivered_count / len(all_confirmed_sales)) * 100.0, 1)
            if all_confirmed_sales else 0.0
        )

        open_po_domain = [
            ('company_id', '=', company_id),
            ('state', '=', 'purchase'),
        ]
        open_pos = PurchaseOrder.search(open_po_domain)
        open_po_total = round(sum(open_pos.mapped('amount_total')), 2)
        pending_receipts_count = Picking.search_count([
            ('company_id', '=', company_id),
            ('picking_type_code', '=', 'incoming'),
            ('state', 'in', ('assigned', 'confirmed', 'waiting')),
        ])

        # ---------------------------------------------------------------------
        # 3. Quality & Lab Alerts (optional modules)
        # ---------------------------------------------------------------------
        QualityAlert = self.env.get('textile.quality.alert')
        QualityCheck = self.env.get('textile.quality.check')
        DyeBatch = self.env.get('textile.dye.batch')

        open_qc_alerts = 0
        if QualityAlert is not None:
            open_qc_alerts = QualityAlert.search_count([
                ('company_id', '=', company_id),
                ('stage_id.done', '=', False),
            ]) if 'stage_id' in QualityAlert._fields else QualityAlert.search_count([
                ('company_id', '=', company_id),
            ])

        pending_qc_checks = 0
        failed_qc_checks = 0
        if QualityCheck is not None:
            pending_qc_checks = QualityCheck.search_count([
                ('company_id', '=', company_id),
                ('quality_state', '=', 'none'),
            ])
            failed_qc_checks = QualityCheck.search_count([
                ('company_id', '=', company_id),
                ('quality_state', '=', 'fail'),
            ])

        active_dye_batches = 0
        if DyeBatch is not None:
            active_dye_batches = DyeBatch.search_count([
                ('company_id', '=', company_id),
                ('state', 'in', ('confirmed', 'dyeing')),
            ])

        # ---------------------------------------------------------------------
        # 4. Inventory & Capacity Levels
        # ---------------------------------------------------------------------
        has_material_type = 'material_type' in Product._fields
        yarn_qty = 0.0
        greige_qty = 0.0
        finished_qty = 0.0
        if has_material_type:
            yarn_qty = round(sum(Product.search([
                ('material_type', '=', 'yarn'),
                '|', ('company_id', '=', False), ('company_id', '=', company_id),
            ]).mapped('qty_available')), 2)
            greige_qty = round(sum(Product.search([
                ('material_type', '=', 'greige_fabric'),
                '|', ('company_id', '=', False), ('company_id', '=', company_id),
            ]).mapped('qty_available')), 2)
            finished_qty = round(sum(Product.search([
                ('material_type', '=', 'finished_fabric'),
                '|', ('company_id', '=', False), ('company_id', '=', company_id),
            ]).mapped('qty_available')), 2)

        max_stock = max(yarn_qty, greige_qty, finished_qty, 1.0)

        # Machine utilization
        total_knitting_machines = 0
        running_knitting_machines = 0
        if 'is_knitting_machine' in Workcenter._fields:
            total_knitting_machines = Workcenter.search_count([
                ('is_knitting_machine', '=', True),
                '|', ('company_id', '=', False), ('company_id', '=', company_id),
            ])
        KnitLog = self.env.get('knitting.production.log')
        if KnitLog is not None:
            running_knitting_machines = len(KnitLog.search([
                ('company_id', '=', company_id),
                ('state', '=', 'running'),
            ]).mapped('machine_id'))
        knitting_util_pct = (
            min(100.0, round((running_knitting_machines / total_knitting_machines) * 100.0, 1))
            if total_knitting_machines else 0.0
        )

        # ---------------------------------------------------------------------
        # 5. Operational Alerts & Queue (optional modules)
        # ---------------------------------------------------------------------
        shortage_slips = 0
        KnitReq = self.env.get('knitting.material.requisition')
        if KnitReq is not None:
            reqs = KnitReq.search([
                ('company_id', '=', company_id),
                ('state', 'in', ('submitted', 'approved')),
            ])
            shortage_slips += len(reqs.filtered(lambda r: r.has_shortage))
        WeaveReq = self.env.get('textile.material.requisition')
        if WeaveReq is not None and 'state' in WeaveReq._fields:
            shortage_slips += WeaveReq.search_count([
                ('state', 'in', ('draft', 'submitted', 'approved')),
            ])

        open_maintenance = MaintReq.search_count([
            ('company_id', '=', company_id),
            ('stage_id.fold', '=', False),
        ])

        pending_gatepasses = 0
        if 'gatepass_no' in Picking._fields:
            pending_gatepasses = Picking.search_count([
                ('company_id', '=', company_id),
                ('state', 'in', ('assigned', 'confirmed', 'waiting')),
                ('gatepass_no', '=', False),
            ])

        employees_total = self.env['hr.employee'].search_count([
            ('company_id', '=', company_id),
        ])

        # ---------------------------------------------------------------------
        # 6. Cross-Module Charts
        # ---------------------------------------------------------------------
        knitting_output = round(sum(knitting_done_mos.mapped('qty_produced')), 2)
        weaving_output = round(sum(weaving_done_mos.mapped('qty_produced')), 2)

        months_labels = []
        sales_series = []
        purchase_series = []
        for offset in range(5, -1, -1):
            m_start = (today.replace(day=1) - relativedelta(months=offset))
            m_next = m_start + relativedelta(months=1)
            months_labels.append(m_start.strftime('%b'))
            m_sales = SaleOrder.search([
                ('company_id', '=', company_id),
                ('state', 'in', ('sale', 'done')),
                ('date_order', '>=', fields.Datetime.to_string(m_start)),
                ('date_order', '<', fields.Datetime.to_string(m_next)),
            ])
            m_purchases = PurchaseOrder.search([
                ('company_id', '=', company_id),
                ('state', 'in', ('purchase', 'done')),
                ('date_order', '>=', fields.Datetime.to_string(m_start)),
                ('date_order', '<', fields.Datetime.to_string(m_next)),
            ])
            sales_series.append(round(sum(m_sales.mapped('amount_total')), 2))
            purchase_series.append(round(sum(m_purchases.mapped('amount_total')), 2))

        return {
            'currency_symbol': currency_symbol,
            'kpis': {
                'active_production': active_production_total,
                'active_knitting': active_knitting_count,
                'active_weaving': active_weaving_count,
                'sales_month_total': sales_month_total,
                'to_deliver_count': len(to_deliver_sales),
                'open_po_total': open_po_total,
                'pending_receipts': pending_receipts_count,
                'open_qc_alerts': open_qc_alerts + failed_qc_checks,
                'pending_qc_checks': pending_qc_checks,
            },
            'levels': [
                {
                    'label': _('Raw Yarn Stock'),
                    'value': f"{yarn_qty:,.2f} kg",
                    'pct': round((yarn_qty / max_stock) * 100.0, 1) if yarn_qty else 0.0,
                    'color': 'bg-primary',
                },
                {
                    'label': _('Greige Fabric Stock'),
                    'value': f"{greige_qty:,.2f} kg",
                    'pct': round((greige_qty / max_stock) * 100.0, 1) if greige_qty else 0.0,
                    'color': 'bg-info',
                },
                {
                    'label': _('Finished Fabric Stock'),
                    'value': f"{finished_qty:,.2f}",
                    'pct': round((finished_qty / max_stock) * 100.0, 1) if finished_qty else 0.0,
                    'color': 'bg-success',
                },
                {
                    'label': _('Knitting Machine Utilization'),
                    'value': f"{running_knitting_machines} / {total_knitting_machines} Running",
                    'pct': knitting_util_pct,
                    'color': 'bg-primary',
                },
                {
                    'label': _('Order Fulfillment Rate'),
                    'value': f"{fulfillment_rate}%",
                    'pct': fulfillment_rate,
                    'color': 'bg-success',
                },
            ],
            'alerts': {
                'shortage_slips': shortage_slips,
                'open_maintenance': open_maintenance,
                'pending_gatepasses': pending_gatepasses,
                'failed_qc_checks': failed_qc_checks,
                'active_dye_batches': active_dye_batches,
                'employees_total': employees_total,
            },
            'charts': {
                'dept_output': {
                    'labels': [_('Knitting'), _('Weaving')],
                    'values': [knitting_output, weaving_output],
                },
                'sales_purchase': {
                    'labels': months_labels,
                    'sales': sales_series,
                    'purchases': purchase_series,
                },
            },
            'domains': {
                'active_production': active_production_domain,
                'sales_month': sales_month_domain,
                'open_pos': open_po_domain,
                'open_maintenance': [('company_id', '=', company_id), ('stage_id.fold', '=', False)],
                'pending_receipts': [
                    ('company_id', '=', company_id),
                    ('picking_type_code', '=', 'incoming'),
                    ('state', 'in', ('assigned', 'confirmed', 'waiting')),
                ],
                'employees': [('company_id', '=', company_id)],
            },
        }
