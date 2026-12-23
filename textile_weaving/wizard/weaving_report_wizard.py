# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
import base64
import io

from odoo import fields, models
from odoo.exceptions import UserError

try:
    import xlsxwriter
except ImportError:
    xlsxwriter = None


class WeavingReportWizard(models.TransientModel):
    _name = 'weaving.report.wizard'
    _description = 'Weaving Report Wizard'

    report_type = fields.Selection(
        [
            ('planning', 'Weaving Planning'),
            ('production', 'Weaving Shift Production'),
            ('mrp_production', 'Weaving Orders'),
            ('workorder', 'Operations / Work Orders'),
            ('material_requisition', 'Material Requisitions'),
        ],
        required=True,
        default='planning',
    )
    date_from = fields.Date()
    date_to = fields.Date()
    fabric_id = fields.Many2one(
        'product.product',
        domain="[('material_type', '=', 'greige_fabric')]",
    )
    state = fields.Selection(
        [
            ('all', 'All'),
            ('draft', 'Draft'),
            ('confirmed', 'Confirmed'),
        ],
        default='all',
        required=True,
    )
    workcenter_id = fields.Many2one('mrp.workcenter', string='Loom / Machine')
    shift = fields.Selection(
        [
            ('shift_a', 'Shift A (Morning)'),
            ('shift_b', 'Shift B (Evening)'),
            ('shift_c', 'Shift C (Night)'),
        ],
    )
    operator_id = fields.Many2one('hr.employee')

    def _get_planning_records(self):
        domain = []
        if self.date_from:
            domain.append(('planning_date', '>=', self.date_from))
        if self.date_to:
            domain.append(('planning_date', '<=', self.date_to))
        if self.fabric_id:
            domain.append(('fabric_id', '=', self.fabric_id.id))
        if self.state and self.state != 'all':
            domain.append(('state', '=', self.state))
        return self.env['textile.production.planning'].search(domain, order='planning_date desc, id desc')

    def _get_production_records(self):
        domain = []
        if self.date_from:
            domain.append(('date', '>=', self.date_from))
        if self.date_to:
            domain.append(('date', '<=', self.date_to))
        if self.fabric_id:
            domain.append(('fabric_id', '=', self.fabric_id.id))
        if self.state and self.state != 'all':
            domain.append(('state', '=', self.state))
        if self.workcenter_id:
            domain.append(('workcenter_id', '=', self.workcenter_id.id))
        if self.shift:
            domain.append(('shift', '=', self.shift))
        if self.operator_id:
            domain.append(('operator_id', '=', self.operator_id.id))
        return self.env['textile.weaving.shift.entry'].search(domain, order='date desc, id desc')

    def _get_mrp_production_records(self):
        domain = [('production_planning_id', '!=', False)]
        if self.date_from:
            domain.append(('date_start', '>=', fields.Datetime.to_datetime(self.date_from)))
        if self.date_to:
            domain.append(('date_start', '<=', fields.Datetime.to_datetime(f'{self.date_to} 23:59:59')))
        if self.fabric_id:
            domain.append(('product_id', '=', self.fabric_id.id))
        return self.env['mrp.production'].search(domain, order='date_start desc, id desc')

    def _get_workorder_records(self):
        domain = [('production_id.production_planning_id', '!=', False)]
        if self.date_from:
            domain.append(('date_start', '>=', fields.Datetime.to_datetime(self.date_from)))
        if self.date_to:
            domain.append(('date_start', '<=', fields.Datetime.to_datetime(f'{self.date_to} 23:59:59')))
        if self.fabric_id:
            domain.append(('product_id', '=', self.fabric_id.id))
        if self.workcenter_id:
            domain.append(('workcenter_id', '=', self.workcenter_id.id))
        return self.env['mrp.workorder'].search(domain, order='id desc')

    def _get_requisition_records(self):
        domain = []
        if self.date_from:
            domain.append(('request_date', '>=', self.date_from))
        if self.date_to:
            domain.append(('request_date', '<=', self.date_to))
        return self.env['textile.material.requisition'].search(domain, order='request_date desc, id desc')

    def _get_report_title(self):
        self.ensure_one()
        return dict(self._fields['report_type'].selection).get(self.report_type, 'Weaving Report')

    def _get_report_payload(self):
        """Return structured title, columns, rows, and totals for PDF & XLSX rendering."""
        self.ensure_one()
        if self.report_type == 'planning':
            records = self._get_planning_records()
            state_labels = dict(
                self.env['textile.production.planning']._fields['state']._description_selection(self.env)
            )
            columns = [
                {'key': 'reference', 'label': 'Reference', 'type': 'text'},
                {'key': 'date', 'label': 'Planning Date', 'type': 'text'},
                {'key': 'fabric', 'label': 'Fabric', 'type': 'text'},
                {'key': 'total_ends', 'label': 'Total Ends', 'type': 'float', 'sum': True},
                {'key': 'planned_length', 'label': 'Planned Length', 'type': 'float', 'sum': True},
                {'key': 'state', 'label': 'State', 'type': 'text'},
            ]
            rows = [{
                'reference': rec.name or '',
                'date': str(rec.planning_date or ''),
                'fabric': rec.fabric_id.display_name or '',
                'total_ends': float(rec.total_ends or 0.0),
                'planned_length': float(rec.planned_length or 0.0),
                'state': state_labels.get(rec.state, rec.state or ''),
            } for rec in records]
        elif self.report_type == 'production':
            records = self._get_production_records()
            state_labels = dict(
                self.env['textile.weaving.shift.entry']._fields['state']._description_selection(self.env)
            )
            shift_labels = dict(
                self.env['textile.weaving.shift.entry']._fields['shift']._description_selection(self.env)
            )
            columns = [
                {'key': 'reference', 'label': 'Reference', 'type': 'text'},
                {'key': 'date', 'label': 'Date', 'type': 'text'},
                {'key': 'shift', 'label': 'Shift', 'type': 'text'},
                {'key': 'workcenter', 'label': 'Loom / Machine', 'type': 'text'},
                {'key': 'fabric', 'label': 'Fabric', 'type': 'text'},
                {'key': 'operator', 'label': 'Operator', 'type': 'text'},
                {'key': 'produced_qty', 'label': 'Produced Qty', 'type': 'float', 'sum': True},
                {'key': 'waste_qty', 'label': 'Waste Qty', 'type': 'float', 'sum': True},
                {'key': 'downtime_minutes', 'label': 'Downtime (min)', 'type': 'float', 'sum': True},
                {'key': 'state', 'label': 'State', 'type': 'text'},
            ]
            rows = [{
                'reference': rec.name or '',
                'date': str(rec.date or ''),
                'shift': shift_labels.get(rec.shift, rec.shift or ''),
                'workcenter': rec.workcenter_id.display_name or '',
                'fabric': rec.fabric_id.display_name or '',
                'operator': rec.operator_id.name or '',
                'produced_qty': float(rec.produced_qty or 0.0),
                'waste_qty': float(rec.waste_qty or 0.0),
                'downtime_minutes': float(rec.downtime_minutes or 0.0),
                'state': state_labels.get(rec.state, rec.state or ''),
            } for rec in records]
        elif self.report_type == 'mrp_production':
            records = self._get_mrp_production_records()
            state_labels = dict(self.env['mrp.production']._fields['state']._description_selection(self.env))
            columns = [
                {'key': 'reference', 'label': 'Reference', 'type': 'text'},
                {'key': 'date', 'label': 'Start Date', 'type': 'text'},
                {'key': 'plan', 'label': 'Weaving Planning', 'type': 'text'},
                {'key': 'fabric', 'label': 'Fabric', 'type': 'text'},
                {'key': 'planned_qty', 'label': 'Planned Qty', 'type': 'float', 'sum': True},
                {'key': 'produced_qty', 'label': 'Produced Qty', 'type': 'float', 'sum': True},
                {'key': 'state', 'label': 'State', 'type': 'text'},
            ]
            rows = [{
                'reference': rec.name or '',
                'date': rec.date_start.strftime('%Y-%m-%d') if rec.date_start else '',
                'plan': rec.production_planning_id.name or '',
                'fabric': rec.product_id.display_name or '',
                'planned_qty': float(rec.product_qty or 0.0),
                'produced_qty': float(rec.qty_producing or 0.0),
                'state': state_labels.get(rec.state, rec.state or ''),
            } for rec in records]
        elif self.report_type == 'workorder':
            records = self._get_workorder_records()
            state_labels = dict(self.env['mrp.workorder']._fields['state']._description_selection(self.env))
            columns = [
                {'key': 'workorder', 'label': 'Work Order', 'type': 'text'},
                {'key': 'production', 'label': 'Weaving Order', 'type': 'text'},
                {'key': 'operation', 'label': 'Operation', 'type': 'text'},
                {'key': 'workcenter', 'label': 'Loom / Machine', 'type': 'text'},
                {'key': 'duration_expected', 'label': 'Expected (min)', 'type': 'float', 'sum': True},
                {'key': 'duration', 'label': 'Actual (min)', 'type': 'float', 'sum': True},
                {'key': 'state', 'label': 'State', 'type': 'text'},
            ]
            rows = [{
                'workorder': rec.name or '',
                'production': rec.production_id.name or '',
                'operation': rec.operation_id.name or '',
                'workcenter': rec.workcenter_id.display_name or '',
                'duration_expected': float(rec.duration_expected or 0.0),
                'duration': float(rec.duration or 0.0),
                'state': state_labels.get(rec.state, rec.state or ''),
            } for rec in records]
        else:
            records = self._get_requisition_records()
            state_labels = dict(
                self.env['textile.material.requisition']._fields['state']._description_selection(self.env)
            )
            columns = [
                {'key': 'reference', 'label': 'Requisition No.', 'type': 'text'},
                {'key': 'request_date', 'label': 'Request Date', 'type': 'text'},
                {'key': 'required_date', 'label': 'Required Date', 'type': 'text'},
                {'key': 'plan', 'label': 'Weaving Planning', 'type': 'text'},
                {'key': 'requested_by', 'label': 'Requested By', 'type': 'text'},
                {'key': 'state', 'label': 'State', 'type': 'text'},
            ]
            rows = [{
                'reference': rec.name or '',
                'request_date': str(rec.request_date or ''),
                'required_date': str(rec.required_date or ''),
                'plan': rec.production_planning_id.name or '',
                'requested_by': rec.requested_by.name or '',
                'state': state_labels.get(rec.state, rec.state or ''),
            } for rec in records]

        totals = {
            col['key']: sum(row[col['key']] for row in rows)
            for col in columns
            if col.get('sum')
        }
        return {
            'title': self._get_report_title(),
            'columns': columns,
            'rows': rows,
            'totals': totals,
        }

    def action_print_pdf(self):
        self.ensure_one()
        return self.env.ref('textile_weaving.action_report_weaving').report_action(self)

    def action_export_xlsx(self):
        self.ensure_one()
        if not xlsxwriter:
            raise UserError(self.env._('xlsxwriter library is required to export XLSX.'))

        payload = self._get_report_payload()
        columns = payload['columns']
        rows = payload['rows']
        totals = payload['totals']

        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        header_fmt = workbook.add_format({
            'bold': True, 'bg_color': '#800D37', 'font_color': '#FFFFFF', 'border': 1
        })
        cell_fmt = workbook.add_format({'border': 1})
        num_fmt = workbook.add_format({'border': 1, 'num_format': '#,##0.00'})
        total_fmt = workbook.add_format({'bold': True, 'border': 1, 'num_format': '#,##0.00', 'bg_color': '#F2F2F2'})

        sheet = workbook.add_worksheet(payload['title'][:31])
        for col_idx, col in enumerate(columns):
            sheet.write(0, col_idx, col['label'], header_fmt)

        for row_idx, line in enumerate(rows, start=1):
            for col_idx, col in enumerate(columns):
                val = line[col['key']]
                fmt = num_fmt if col['type'] == 'float' else cell_fmt
                sheet.write(row_idx, col_idx, val, fmt)

        if totals:
            total_row = len(rows) + 1
            first_sum_idx = next(idx for idx, col in enumerate(columns) if col.get('sum'))
            if first_sum_idx > 0:
                sheet.write(total_row, first_sum_idx - 1, 'Total', header_fmt)
            for col_idx, col in enumerate(columns):
                if col.get('sum'):
                    sheet.write(total_row, col_idx, totals[col['key']], total_fmt)

        sheet.autofit()
        workbook.close()
        output.seek(0)

        filename = f'weaving_{self.report_type}_report.xlsx'
        attachment = self.env['ir.attachment'].create({
            'name': filename,
            'type': 'binary',
            'datas': base64.b64encode(output.read()),
            'mimetype': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        })
        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/{attachment.id}?download=true',
            'target': 'self',
        }
