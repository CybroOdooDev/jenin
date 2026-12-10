/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { PivotRenderer } from "@web/views/pivot/pivot_renderer";
import { useService } from "@web/core/utils/hooks";

patch(PivotRenderer.prototype, {
    setup() {
        super.setup(...arguments);
        this.actionService = useService("action");
    },

    onClickPrintKnitting() {
        const resModel = this.env.searchModel.resModel;
        const reportType = resModel === "knitting.program" ? "program" : "production";
        this.actionService.doAction("textile_knitting.action_knitting_report_wizard", {
            additionalContext: {
                default_report_type: reportType,
            },
        });
    },
});
