# -*- coding: utf-8 -*-
import io

from odoo import _
from odoo.http import Controller, request, route
from odoo.http.stream import content_disposition


class SaleCommissionTargetExportController(Controller):
    @route('/textile_commission/export/targets/<int:plan_id>', type='http', auth='user', readonly=True)
    def export_targets(self, plan_id):
        plan = request.env['sale.commission.plan'].browse(plan_id)
        target_ids = plan.target_commission_ids
        headers = [_('Performance'), _('Commission'), _('Currency')]
        return self._generate_xlsx(filename=plan.name, target_ids=target_ids, headers=headers)

    def _interpolate_target(self, target_rate, sorted_rates, values_by_rate):
        """Linearly interpolate commission amount for an intermediate target_rate."""
        x1 = x2 = y1 = y2 = None
        for rate in sorted_rates:
            if rate > target_rate:
                x2 = rate
                y2 = values_by_rate[rate][1]
                break
            x1 = rate
            y1 = values_by_rate[rate][1]
        if x1 is None or x2 is None or x2 == x1:
            return 0
        return y1 + (y2 - y1) / (x2 - x1) * (target_rate - x1)

    def _generate_rows(self, target_ids):
        """Generate performance table rows at every 10% step plus configured breakpoints."""
        if not target_ids:
            return []
        values_by_rate = {}
        sorted_rates = []
        currency_name = target_ids[0].currency_id.name or ''
        last_target = None
        for target in target_ids.sorted('target_rate'):
            row = [target.target_rate * 100, target.amount, currency_name]
            values_by_rate[target.target_rate] = row
            sorted_rates.append(target.target_rate)
            last_target = target
        target_max = last_target.target_rate + 0.1
        all_rates = sorted(set(
            [x / 100 for x in range(0, int(target_max * 100), 10) if x / 100 <= last_target.target_rate]
            + sorted_rates
        ))
        all_rows = []
        for rate in all_rates:
            row_val = values_by_rate.get(rate)
            if not row_val:
                amount = self._interpolate_target(rate, sorted_rates, values_by_rate)
                row_val = [rate * 100, amount, currency_name]
            all_rows.append(row_val)
        return all_rows

    def _generate_xlsx(self, filename='', target_ids=None, headers=None):
        import xlsxwriter  # noqa: PLC0415

        buffer = io.BytesIO()
        workbook = xlsxwriter.Workbook(buffer, {'in_memory': True})
        worksheet = workbook.add_worksheet()
        worksheet.write_row(0, 0, headers)
        rows = self._generate_rows(target_ids)
        column_widths = [len(header) for header in headers]
        for row_idx, row in enumerate(rows, start=1):
            worksheet.write_row(row_idx, 0, row)
            for col_idx, cell_value in enumerate(row):
                column_widths[col_idx] = max(column_widths[col_idx], len(str(cell_value)))
        for col_idx, width in enumerate(column_widths):
            worksheet.set_column(col_idx, col_idx, width)
        workbook.close()
        content = buffer.getvalue()
        buffer.close()
        response_headers = [
            ('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
            ('Content-Disposition', content_disposition(f'Targets - {filename}.xlsx')),
        ]
        return request.make_response(content, response_headers)

