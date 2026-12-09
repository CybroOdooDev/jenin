# -*- coding: utf-8 -*-
from datetime import timedelta

from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models


class TextileDashboard(models.AbstractModel):
    _name = 'textile.dashboard'
    _description = 'Textile ERP Executive Dashboard'

    @api.model
    def _get_date_bounds(self, date_range):
        today = fields.Date.context_today(self)
        if date_range == 'last_30_days':
            start_date = today - timedelta(days=30)
            label = _('Last 30 Days')
        elif date_range == 'last_6_months':
            start_date = (today.replace(day=1) - relativedelta(months=5))
            label = _('Last 6 Months')
        elif date_range == 'this_year':
            start_date = today.replace(month=1, day=1)
            label = _('This Year')
        else:
            start_date = today.replace(day=1)
            label = _('This Month')
        return start_date, today, label

    @api.model
    def get_dashboard_data(self, date_range='this_month'):
        company = self.env.company
        company_id = company.id
        currency_symbol = company.currency_id.symbol or ''
        today = fields.Date.context_today(self)
        start_date, end_date, range_label = self._get_date_bounds(date_range)
        start_dt_str = fields.Datetime.to_string(start_date)

        Mo = self.env['mrp.production']
        Workorder = self.env['mrp.workorder']
        SaleOrder = self.env['sale.order']
        PurchaseOrder = self.env['purchase.order']
        Picking = self.env['stock.picking']
        Product = self.env['product.product']
        Workcenter = self.env['mrp.workcenter']
        MaintReq = self.env['maintenance.request']
        Orderpoint = self.env['stock.warehouse.orderpoint']

        # ---------------------------------------------------------------------
        # 1. Production (Knitting & Weaving)
        # ---------------------------------------------------------------------
        base_mo_domain = [('company_id', '=', company_id)]
        has_prod_type = 'production_type' in Mo._fields
        has_weaving_plan = 'production_planning_id' in Mo._fields

        if has_prod_type:
            knitting_active_domain = base_mo_domain + [
                ('production_type', '=', 'knitting'),
                ('state', 'in', ('confirmed', 'progress', 'to_close')),
            ]
            knitting_done_domain = base_mo_domain + [
                ('production_type', '=', 'knitting'),
                ('state', '=', 'done'),
                ('date_finished', '>=', start_dt_str),
            ]
        else:
            knitting_active_domain = [('id', '=', 0)]
            knitting_done_domain = [('id', '=', 0)]

        if has_weaving_plan:
            weaving_active_domain = base_mo_domain + [
                ('production_planning_id', '!=', False),
                ('state', 'in', ('confirmed', 'progress', 'to_close')),
            ]
            weaving_done_domain = base_mo_domain + [
                ('production_planning_id', '!=', False),
                ('state', '=', 'done'),
                ('date_finished', '>=', start_dt_str),
            ]
        else:
            weaving_active_domain = [('id', '=', 0)]
            weaving_done_domain = [('id', '=', 0)]

        active_knitting_count = Mo.search_count(knitting_active_domain)
        active_weaving_count = Mo.search_count(weaving_active_domain)
        active_production_total = active_knitting_count + active_weaving_count

        knitting_done_mos = Mo.search(knitting_done_domain)
        weaving_done_mos = Mo.search(weaving_done_domain)
        knitting_done_count = len(knitting_done_mos)
        weaving_done_count = len(weaving_done_mos)
        knitting_done_qty = round(sum(knitting_done_mos.mapped('qty_produced')), 2)
        weaving_done_qty = round(sum(weaving_done_mos.mapped('qty_produced')), 2)

        # ---------------------------------------------------------------------
        # 2. Sales & Purchases (filtered by date_range)
        # ---------------------------------------------------------------------
        sales_range_domain = [
            ('company_id', '=', company_id),
            ('state', 'in', ('sale', 'done')),
            ('date_order', '>=', start_dt_str),
        ]
        if 'is_textile_order' in SaleOrder._fields:
            sales_range_domain.append(('is_textile_order', '=', True))
        sales_in_range = SaleOrder.search(sales_range_domain)
        sales_range_total = round(sum(sales_in_range.mapped('amount_total')), 2)

        to_deliver_sales = sales_in_range.filtered(
            lambda so: so.delivery_status != 'full'
        ) if 'delivery_status' in SaleOrder._fields else sales_in_range
        delivered_count = len(sales_in_range) - len(to_deliver_sales)
        fulfillment_rate = (
            round((delivered_count / len(sales_in_range)) * 100.0, 1)
            if sales_in_range else 0.0
        )

        open_po_domain = [
            ('company_id', '=', company_id),
            ('state', '=', 'purchase'),
        ]
        open_pos = PurchaseOrder.search(open_po_domain)
        open_po_total = round(sum(open_pos.mapped('amount_total')), 2)
        pending_receipts_domain = [
            ('company_id', '=', company_id),
            ('picking_type_code', '=', 'incoming'),
            ('state', 'in', ('assigned', 'confirmed', 'waiting')),
        ]
        pending_receipts_count = Picking.search_count(pending_receipts_domain)

        # ---------------------------------------------------------------------
        # 3. Quality, Lab & Wastage (optional modules)
        # ---------------------------------------------------------------------
        QualityAlert = self.env.get('textile.quality.alert')
        QualityCheck = self.env.get('textile.quality.check')
        DyeBatch = self.env.get('textile.dye.batch')

        open_qc_alerts = 0
        qc_alert_domain = [('company_id', '=', company_id)]
        if QualityAlert is not None:
            if 'stage_id' in QualityAlert._fields:
                qc_alert_domain.append(('stage_id.done', '=', False))
            open_qc_alerts = QualityAlert.search_count(qc_alert_domain)

        pending_qc_checks = 0
        failed_qc_checks = 0
        total_qc_checks = 0
        qc_failed_domain = [('company_id', '=', company_id)]
        if QualityCheck is not None:
            pending_qc_checks = QualityCheck.search_count([
                ('company_id', '=', company_id),
                ('quality_state', '=', 'none'),
            ])
            qc_failed_domain = [
                ('company_id', '=', company_id),
                ('quality_state', '=', 'fail'),
            ]
            failed_qc_checks = QualityCheck.search_count(qc_failed_domain)
            total_qc_checks = QualityCheck.search_count([
                ('company_id', '=', company_id),
                ('quality_state', 'in', ('pass', 'fail')),
            ])

        qc_rejection_rate = (
            round((failed_qc_checks / total_qc_checks) * 100.0, 1)
            if total_qc_checks else 0.0
        )

        # Average knitting process loss % in range
        avg_wastage_pct = 0.0
        if has_prod_type and 'process_loss_pct' in Mo._fields:
            logged_knit_mos = Mo.search(base_mo_domain + [
                ('production_type', '=', 'knitting'),
                ('total_logged_qty', '>', 0),
                ('state', '!=', 'cancel'),
            ])
            if logged_knit_mos:
                avg_wastage_pct = round(
                    sum(logged_knit_mos.mapped('process_loss_pct')) / len(logged_knit_mos), 2
                )

        active_dye_batches = 0
        dye_domain = [('company_id', '=', company_id), ('state', 'in', ('confirmed', 'dyeing'))]
        if DyeBatch is not None:
            active_dye_batches = DyeBatch.search_count(dye_domain)

        # ---------------------------------------------------------------------
        # 4. Inventory & Capacity Levels (with Orderpoint target scaling)
        # ---------------------------------------------------------------------
        def _stock_level_row(material_code, label, fallback_uom='kg'):
            if 'material_type' not in Product._fields:
                return {
                    'label': label,
                    'value': f"0.00 {fallback_uom}",
                    'has_target': False,
                    'pct': 0.0,
                    'target_label': _('No target set'),
                    'color': 'bg-secondary',
                }
            products = Product.search([
                ('material_type', '=', material_code),
                '|', ('company_id', '=', False), ('company_id', '=', company_id),
            ])
            uom_totals = {}
            for prod in products:
                uname = prod.uom_id.name or fallback_uom
                uom_totals[uname] = uom_totals.get(uname, 0.0) + prod.qty_available

            non_zero = [(uname, round(val, 2)) for uname, val in uom_totals.items() if val]
            if non_zero:
                value_str = ' · '.join(f"{val:,.2f} {uname}" for uname, val in non_zero)
            else:
                default_uom = next(iter(uom_totals), fallback_uom)
                value_str = f"0.00 {default_uom}"

            qty = round(sum(products.mapped('qty_available')), 2)
            orderpoints = Orderpoint.search([
                ('product_id', 'in', products.ids),
                ('company_id', '=', company_id),
            ])
            target_qty = sum(orderpoints.mapped('product_max_qty'))
            if target_qty > 0 and len(uom_totals) <= 1:
                pct = min(100.0, round((qty / target_qty) * 100.0, 1))
                uom_label = next(iter(uom_totals), fallback_uom)
                return {
                    'label': label,
                    'value': value_str,
                    'has_target': True,
                    'pct': pct,
                    'target_label': f"{pct}% of {target_qty:,.0f} {uom_label} max",
                    'color': 'bg-success' if pct >= 50 else ('bg-warning' if pct >= 25 else 'bg-danger'),
                }
            return {
                'label': label,
                'value': value_str,
                'has_target': False,
                'pct': 0.0,
                'target_label': _('On Hand'),
                'color': 'bg-secondary',
            }

        # Knitting & Weaving machine utilization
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

        # Weaving workcenters (non-knitting workcenters)
        weaving_wc_domain = ['|', ('company_id', '=', False), ('company_id', '=', company_id)]
        if 'is_knitting_machine' in Workcenter._fields:
            weaving_wc_domain = [('is_knitting_machine', '=', False)] + weaving_wc_domain
        weaving_wcs = Workcenter.search(weaving_wc_domain)
        total_weaving_machines = len(weaving_wcs)
        running_weaving_wos = Workorder.search([
            ('company_id', '=', company_id),
            ('state', '=', 'progress'),
            ('workcenter_id', 'in', weaving_wcs.ids),
        ])
        running_weaving_machines = len(running_weaving_wos.mapped('workcenter_id'))
        weaving_util_pct = (
            min(100.0, round((running_weaving_machines / total_weaving_machines) * 100.0, 1))
            if total_weaving_machines else 0.0
        )

        levels = [
            _stock_level_row('yarn', _('Raw Yarn Stock'), 'kg'),
            _stock_level_row('greige_fabric', _('Greige Fabric Stock'), 'kg'),
            _stock_level_row('finished_fabric', _('Finished Fabric Stock'), 'm'),
            {
                'label': _('Knitting Machine Utilization'),
                'value': f"{running_knitting_machines} / {total_knitting_machines} Running",
                'has_target': True,
                'pct': knitting_util_pct,
                'target_label': f"{knitting_util_pct}%",
                'color': 'bg-primary',
            },
            {
                'label': _('Weaving Loom Utilization'),
                'value': f"{running_weaving_machines} / {total_weaving_machines} Running",
                'has_target': True,
                'pct': weaving_util_pct,
                'target_label': f"{weaving_util_pct}%",
                'color': 'bg-info',
            },
            {
                'label': _('Order Fulfillment Rate'),
                'value': f"{fulfillment_rate}%",
                'has_target': True,
                'pct': fulfillment_rate,
                'target_label': f"{delivered_count} / {len(sales_in_range)} orders",
                'color': 'bg-success',
            },
        ]

        # ---------------------------------------------------------------------
        # 5. Operational Alerts & Queue (optional modules)
        # ---------------------------------------------------------------------
        shortage_slips = 0
        shortage_knit_ids = []
        KnitReq = self.env.get('knitting.material.requisition')
        if KnitReq is not None:
            reqs = KnitReq.search([
                ('company_id', '=', company_id),
                ('state', 'in', ('submitted', 'approved')),
            ])
            shortage_recs = reqs.filtered(lambda r: r.has_shortage)
            shortage_slips += len(shortage_recs)
            shortage_knit_ids = shortage_recs.ids
        WeaveReq = self.env.get('textile.material.requisition')
        if WeaveReq is not None and 'state' in WeaveReq._fields:
            shortage_slips += WeaveReq.search_count([
                ('state', 'in', ('draft', 'submitted', 'approved')),
            ])

        maint_domain = [
            ('company_id', '=', company_id),
            ('stage_id.fold', '=', False),
        ]
        open_maintenance = MaintReq.search_count(maint_domain)

        pending_gatepasses = 0
        gatepass_domain = [
            ('company_id', '=', company_id),
            ('picking_type_code', 'in', ('incoming', 'outgoing')),
            ('state', 'in', ('assigned', 'confirmed', 'waiting')),
        ]
        if 'gatepass_no' in Picking._fields:
            gatepass_domain.append(('gatepass_no', '=', False))
            pending_gatepasses = Picking.search_count(gatepass_domain)

        employees_domain = [('company_id', '=', company_id)]
        employees_total = self.env['hr.employee'].search_count(employees_domain)

        # ---------------------------------------------------------------------
        # 6. Cross-Module Charts
        # ---------------------------------------------------------------------
        months_labels = []
        sales_series = []
        purchase_series = []
        for offset in range(5, -1, -1):
            m_start = (today.replace(day=1) - relativedelta(months=offset))
            m_next = m_start + relativedelta(months=1)
            months_labels.append(m_start.strftime('%b'))
            m_sales_domain = [
                ('company_id', '=', company_id),
                ('state', 'in', ('sale', 'done')),
                ('date_order', '>=', fields.Datetime.to_string(m_start)),
                ('date_order', '<', fields.Datetime.to_string(m_next)),
            ]
            if 'is_textile_order' in SaleOrder._fields:
                m_sales_domain.append(('is_textile_order', '=', True))
            m_sales = SaleOrder.search(m_sales_domain)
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
            'range_label': range_label,
            'kpis': {
                'active_production': active_production_total,
                'active_knitting': active_knitting_count,
                'active_weaving': active_weaving_count,
                'sales_range_total': sales_range_total,
                'to_deliver_count': len(to_deliver_sales),
                'open_po_total': open_po_total,
                'pending_receipts': pending_receipts_count,
                'open_qc_alerts': open_qc_alerts + failed_qc_checks,
                'pending_qc_checks': pending_qc_checks,
            },
            'levels': levels,
            'alerts': {
                'shortage_slips': shortage_slips,
                'open_maintenance': open_maintenance,
                'pending_gatepasses': pending_gatepasses,
                'failed_qc_checks': failed_qc_checks,
                'qc_rejection_rate': qc_rejection_rate,
                'avg_wastage_pct': avg_wastage_pct,
                'active_dye_batches': active_dye_batches,
                'employees_total': employees_total,
            },
            'charts': {
                'dept_output': {
                    'labels': [_('Knitting Orders'), _('Weaving Orders')],
                    'values': [knitting_done_count, weaving_done_count],
                    'quantities': [knitting_done_qty, weaving_done_qty],
                    'total_orders': knitting_done_count + weaving_done_count,
                },
                'sales_purchase': {
                    'labels': months_labels,
                    'sales': sales_series,
                    'purchases': purchase_series,
                },
            },
            'domains': {
                'active_production': [('id', 'in', (Mo.search(knitting_active_domain) | Mo.search(weaving_active_domain)).ids)],
                'sales_range': sales_range_domain,
                'to_deliver_sales': [('id', 'in', to_deliver_sales.ids)],
                'open_pos': open_po_domain,
                'pending_receipts': pending_receipts_domain,
                'qc_alerts': qc_alert_domain,
                'qc_failed': qc_failed_domain,
                'shortage_knit': [('id', 'in', shortage_knit_ids)],
                'open_maintenance': maint_domain,
                'pending_gatepasses': gatepass_domain,
                'dye_batches': dye_domain,
                'employees': employees_domain,
            },
            'installed': {
                'quality_alert': QualityAlert is not None,
                'quality_check': QualityCheck is not None,
                'knit_req': KnitReq is not None,
                'dye_batch': DyeBatch is not None,
            },
        }
