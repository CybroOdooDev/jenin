# -*- coding: utf-8 -*-
from datetime import timedelta

from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models


class TextileDashboard(models.AbstractModel):
    _name = 'textile.dashboard'
    _description = 'Textile ERP Executive Dashboard'

    @api.model
    def _get_date_bounds(self, date_range):
        """Return (start_date, end_date, label). start_date is False for 'all_time'."""
        today = fields.Date.context_today(self)
        if date_range == 'all_time':
            return False, today, _('All Time')
        if date_range == 'last_7_days':
            start_date = today - timedelta(days=7)
            label = _('Last Week')
        elif date_range == 'last_30_days':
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
    def get_dashboard_data(self, date_range='this_month', orders_range=None):
        """Dashboard payload.

        :param date_range: period for sales KPIs and order fulfillment.
        :param orders_range: period for the completed-orders breakdown
            (defaults to ``date_range``).
        """
        company = self.env.company
        company_id = company.id
        currency_symbol = company.currency_id.symbol or ''
        today = fields.Date.context_today(self)
        start_date, end_date, range_label = self._get_date_bounds(date_range)
        orders_start, _orders_end, orders_label = self._get_date_bounds(orders_range or date_range)

        def _since(field_name, start):
            return [(field_name, '>=', fields.Datetime.to_string(start))] if start else []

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
        # 1. Production (Knitting, Weaving & Spinning)
        # ---------------------------------------------------------------------
        base_mo_domain = [('company_id', '=', company_id)]
        has_prod_type = 'production_type' in Mo._fields
        has_weaving_plan = 'production_planning_id' in Mo._fields
        has_is_weaving = 'is_weaving_order' in Mo._fields
        has_spinning_plan = 'spinning_plan_id' in Mo._fields
        has_is_spinning = 'is_spinning_order' in Mo._fields

        if has_prod_type:
            knitting_active_domain = base_mo_domain + [
                ('production_type', '=', 'knitting'),
                ('state', 'in', ('confirmed', 'progress', 'to_close')),
            ]
            knitting_done_domain = base_mo_domain + [
                ('production_type', '=', 'knitting'),
                ('state', '=', 'done'),
            ] + _since('date_finished', orders_start)
        else:
            knitting_active_domain = [('id', '=', 0)]
            knitting_done_domain = [('id', '=', 0)]

        if has_weaving_plan and has_is_weaving:
            weaving_filter = ['|', ('is_weaving_order', '=', True), ('production_planning_id', '!=', False)]
        elif has_weaving_plan:
            weaving_filter = [('production_planning_id', '!=', False)]
        elif has_is_weaving:
            weaving_filter = [('is_weaving_order', '=', True)]
        else:
            weaving_filter = False

        if weaving_filter:
            weaving_active_domain = base_mo_domain + weaving_filter + [
                ('state', 'in', ('confirmed', 'progress', 'to_close')),
            ]
            weaving_done_domain = base_mo_domain + weaving_filter + [
                ('state', '=', 'done'),
            ] + _since('date_finished', orders_start)
        else:
            weaving_active_domain = [('id', '=', 0)]
            weaving_done_domain = [('id', '=', 0)]

        if has_spinning_plan and has_is_spinning:
            spinning_filter = ['|', ('is_spinning_order', '=', True), ('spinning_plan_id', '!=', False)]
        elif has_spinning_plan:
            spinning_filter = [('spinning_plan_id', '!=', False)]
        elif has_is_spinning:
            spinning_filter = [('is_spinning_order', '=', True)]
        else:
            spinning_filter = False

        if spinning_filter:
            spinning_active_domain = base_mo_domain + spinning_filter + [
                ('state', 'in', ('confirmed', 'progress', 'to_close')),
            ]
            spinning_done_domain = base_mo_domain + spinning_filter + [
                ('state', '=', 'done'),
            ] + _since('date_finished', orders_start)
        else:
            spinning_active_domain = [('id', '=', 0)]
            spinning_done_domain = [('id', '=', 0)]

        active_knitting_count = Mo.search_count(knitting_active_domain)
        active_weaving_count = Mo.search_count(weaving_active_domain)
        active_spinning_count = Mo.search_count(spinning_active_domain)
        active_production_total = (
            active_knitting_count + active_weaving_count + active_spinning_count
        )

        knitting_done_mos = Mo.search(knitting_done_domain)
        weaving_done_mos = Mo.search(weaving_done_domain)
        spinning_done_mos = Mo.search(spinning_done_domain)
        knitting_done_count = len(knitting_done_mos)
        weaving_done_count = len(weaving_done_mos)
        spinning_done_count = len(spinning_done_mos)
        knitting_done_qty = round(sum(knitting_done_mos.mapped('qty_produced')), 2)
        weaving_done_qty = round(sum(weaving_done_mos.mapped('qty_produced')), 2)
        spinning_done_qty = round(sum(spinning_done_mos.mapped('qty_produced')), 2)

        # ---------------------------------------------------------------------
        # 2. Sales & Purchases (filtered by date_range)
        # ---------------------------------------------------------------------
        sales_range_domain = [
            ('company_id', '=', company_id),
            ('state', 'in', ('sale', 'done')),
        ] + _since('date_order', start_date)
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
        if 'is_material_po' in PurchaseOrder._fields:
            open_po_domain.append(('is_material_po', '=', True))
        open_pos = PurchaseOrder.search(open_po_domain)
        open_po_total = round(sum(open_pos.mapped('amount_total')), 2)
        pending_receipts_domain = [
            ('company_id', '=', company_id),
            ('picking_type_code', '=', 'incoming'),
            ('state', 'in', ('assigned', 'confirmed', 'waiting')),
        ]
        if 'is_material_po' in PurchaseOrder._fields:
            pending_receipts_domain.append(('purchase_id.is_material_po', '=', True))
        pending_receipts_count = Picking.search_count(pending_receipts_domain)

        # ---------------------------------------------------------------------
        # 3. Quality, Lab & Wastage (optional modules)
        # ---------------------------------------------------------------------
        QualityAlert = self.env.get('textile.quality.alert')
        QualityCheck = self.env.get('textile.quality.check')
        DyeBatch = self.env.get('textile.dye.batch')

        open_qc_alerts = 0
        qc_alerts_critical = 0
        qc_alerts_high = 0
        qc_alerts_normal = 0
        qc_alert_domain = [('company_id', '=', company_id)]
        qc_alerts_critical_domain = list(qc_alert_domain)
        qc_alerts_high_domain = list(qc_alert_domain)
        qc_alerts_normal_domain = list(qc_alert_domain)
        if QualityAlert is not None:
            if 'stage_id' in QualityAlert._fields:
                qc_alert_domain.append(('stage_id.done', '=', False))
            open_qc_alerts = QualityAlert.search_count(qc_alert_domain)
            if 'priority' in QualityAlert._fields:
                qc_alerts_critical_domain = qc_alert_domain + [('priority', '=', '3')]
                qc_alerts_high_domain = qc_alert_domain + [('priority', '=', '2')]
                qc_alerts_normal_domain = qc_alert_domain + [('priority', 'not in', ('2', '3'))]
                qc_alerts_critical = QualityAlert.search_count(qc_alerts_critical_domain)
                qc_alerts_high = QualityAlert.search_count(qc_alerts_high_domain)
                qc_alerts_normal = QualityAlert.search_count(qc_alerts_normal_domain)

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
        # 4. Inventory on Hand & Capacity (with Orderpoint target scaling)
        # ---------------------------------------------------------------------
        def _stock_row(material_code, label, initials, description, fallback_uom='kg'):
            row = {
                'key': material_code,
                'initials': initials,
                'label': label,
                'value': f"0.00 {fallback_uom}",
                'sub': description,
                'tag': _('Out of stock'),
                'tag_level': 'danger',
                'domain': False,
            }
            if 'material_type' not in Product._fields:
                row.update(tag=_('Not tracked'), tag_level='muted')
                return row
            product_domain = [
                ('material_type', '=', material_code),
                '|', ('company_id', '=', False), ('company_id', '=', company_id),
            ]
            products = Product.search(product_domain)
            row['domain'] = product_domain
            uom_totals = {}
            for prod in products:
                uname = prod.uom_id.name or fallback_uom
                uom_totals[uname] = uom_totals.get(uname, 0.0) + prod.qty_available

            non_zero = [(uname, round(val, 2)) for uname, val in uom_totals.items() if val]
            if non_zero:
                # Primary figure: the material's natural unit if stocked, else the largest.
                primary = next((x for x in non_zero if x[0] == fallback_uom), None) \
                    or max(non_zero, key=lambda x: x[1])
                row['value'] = f"{primary[1]:,.2f} {primary[0]}"
                others = [x for x in non_zero if x is not primary]
                if others:
                    row['sub'] = ' · '.join(f"{val:,.2f} {uname}" for uname, val in others)
                row.update(tag=_('On hand'), tag_level='success')
            else:
                row['value'] = f"0.00 {next(iter(uom_totals), fallback_uom)}"

            qty = sum(products.mapped('qty_available'))
            orderpoints = Orderpoint.search([
                ('product_id', 'in', products.ids),
                ('company_id', '=', company_id),
            ])
            target_qty = sum(orderpoints.mapped('product_max_qty'))
            if target_qty > 0 and len(uom_totals) <= 1 and qty > 0:
                pct = min(100.0, round((qty / target_qty) * 100.0, 1))
                if pct < 25:
                    row.update(tag=_('Low stock'), tag_level='danger')
                elif pct < 50:
                    row.update(tag=_('Running low'), tag_level='warning')
            return row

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

        # Spinning workcenters (marked with spinning_stage)
        spinning_wcs = Workcenter.browse()
        if 'spinning_stage' in Workcenter._fields:
            spinning_wcs = Workcenter.search([
                ('spinning_stage', '!=', False),
                '|', ('company_id', '=', False), ('company_id', '=', company_id),
            ])
        total_spinning_machines = len(spinning_wcs)
        running_spinning_wos = Workorder.search([
            ('company_id', '=', company_id),
            ('state', '=', 'progress'),
            ('workcenter_id', 'in', spinning_wcs.ids),
        ]) if spinning_wcs else Workorder.browse()
        running_spinning_machines = len(running_spinning_wos.mapped('workcenter_id'))
        spinning_util_pct = (
            min(100.0, round((running_spinning_machines / total_spinning_machines) * 100.0, 1))
            if total_spinning_machines else 0.0
        )

        # Weaving workcenters (non-knitting and non-spinning workcenters)
        weaving_wc_domain = ['|', ('company_id', '=', False), ('company_id', '=', company_id)]
        if 'is_knitting_machine' in Workcenter._fields:
            weaving_wc_domain = [('is_knitting_machine', '=', False)] + weaving_wc_domain
        if 'spinning_stage' in Workcenter._fields:
            weaving_wc_domain = [('spinning_stage', '=', False)] + weaving_wc_domain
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

        stock = [
            _stock_row('raw_fiber', _('Raw Fiber'), 'RF', _('Fiber stores'), 'kg'),
            _stock_row('yarn', _('Raw Yarn'), 'RY', _('Yarn stores'), 'kg'),
            _stock_row('greige_fabric', _('Greige Fabric'), 'GF', _('Awaiting processing'), 'kg'),
            _stock_row('finished_fabric', _('Finished Fabric'), 'FF', _('Ready to ship'), 'm'),
            {
                'key': 'dye_batches',
                'initials': 'DB',
                'label': _('Dye Batches'),
                'value': str(active_dye_batches),
                'sub': _('In process'),
                'tag': _('Active') if active_dye_batches else _('Idle'),
                'tag_level': 'success' if active_dye_batches else 'muted',
                'domain': dye_domain if DyeBatch is not None else False,
            },
        ]

        capacity = {
            'knitting_running': running_knitting_machines,
            'knitting_total': total_knitting_machines,
            'knitting_pct': knitting_util_pct,
            'weaving_running': running_weaving_machines,
            'weaving_total': total_weaving_machines,
            'weaving_pct': weaving_util_pct,
            'spinning_running': running_spinning_machines,
            'spinning_total': total_spinning_machines,
            'spinning_pct': spinning_util_pct,
            'fulfillment_rate': fulfillment_rate,
            'delivered_count': delivered_count,
            'sales_count': len(sales_in_range),
            'avg_wastage_pct': avg_wastage_pct,
        }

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
        SpinReq = self.env.get('textile.spinning.material.requisition')
        if SpinReq is not None and 'state' in SpinReq._fields:
            shortage_slips += SpinReq.search_count([
                ('company_id', '=', company_id),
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
            m_purchase_domain = [
                ('company_id', '=', company_id),
                ('state', 'in', ('purchase', 'done')),
                ('date_order', '>=', fields.Datetime.to_string(m_start)),
                ('date_order', '<', fields.Datetime.to_string(m_next)),
            ]
            if 'is_material_po' in PurchaseOrder._fields:
                m_purchase_domain.append(('is_material_po', '=', True))
            m_purchases = PurchaseOrder.search(m_purchase_domain)
            sales_series.append(round(sum(m_sales.mapped('amount_total')), 2))
            purchase_series.append(round(sum(m_purchases.mapped('amount_total')), 2))

        return {
            'currency_symbol': currency_symbol,
            'range_label': range_label,
            'kpis': {
                'active_production': active_production_total,
                'active_knitting': active_knitting_count,
                'active_weaving': active_weaving_count,
                'active_spinning': active_spinning_count,
                'sales_range_total': sales_range_total,
                'to_deliver_count': len(to_deliver_sales),
                'open_po_total': open_po_total,
                'open_po_count': len(open_pos),
                'pending_receipts': pending_receipts_count,
                'open_qc_alerts': open_qc_alerts,
                'qc_alert_count': open_qc_alerts,
                'qc_alerts_critical': qc_alerts_critical,
                'qc_alerts_high': qc_alerts_high,
                'qc_alerts_normal': qc_alerts_normal,
                'failed_qc_checks': failed_qc_checks,
                'pending_qc_checks': pending_qc_checks,
            },
            'orders_label': orders_label,
            'stock': stock,
            'capacity': capacity,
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
                    'labels': [_('Knitting Orders'), _('Weaving Orders'), _('Spinning Orders')],
                    'values': [knitting_done_count, weaving_done_count, spinning_done_count],
                    'quantities': [knitting_done_qty, weaving_done_qty, spinning_done_qty],
                    'total_orders': knitting_done_count + weaving_done_count + spinning_done_count,
                },
                'sales_purchase': {
                    'labels': months_labels,
                    'sales': sales_series,
                    'purchases': purchase_series,
                },
            },
            'domains': {
                'active_production': [('id', 'in', (Mo.search(knitting_active_domain) | Mo.search(weaving_active_domain) | Mo.search(spinning_active_domain)).ids)],
                'active_knitting': knitting_active_domain,
                'active_weaving': weaving_active_domain,
                'active_spinning': spinning_active_domain,
                'sales_range': sales_range_domain,
                'to_deliver_sales': [('id', 'in', to_deliver_sales.ids)],
                'open_pos': open_po_domain,
                'pending_receipts': pending_receipts_domain,
                'qc_alerts': qc_alert_domain,
                'qc_alerts_critical': qc_alerts_critical_domain,
                'qc_alerts_high': qc_alerts_high_domain,
                'qc_alerts_normal': qc_alerts_normal_domain,
                'qc_failed': qc_failed_domain,
                'shortage_knit': [('id', 'in', shortage_knit_ids)],
                'open_maintenance': maint_domain,
                'pending_gatepasses': gatepass_domain,
                'dye_batches': dye_domain,
                'employees': employees_domain,
                'completed_orders': [('id', 'in', (knitting_done_mos | weaving_done_mos | spinning_done_mos).ids)],
                'knitting_machines': [('is_knitting_machine', '=', True)] if 'is_knitting_machine' in Workcenter._fields else [],
                'weaving_machines': [('id', 'in', weaving_wcs.ids)],
                'spinning_machines': [('id', 'in', spinning_wcs.ids)],
            },
            'installed': {
                'quality_alert': QualityAlert is not None,
                'quality_check': QualityCheck is not None,
                'knit_req': KnitReq is not None,
                'dye_batch': DyeBatch is not None,
            },
        }
