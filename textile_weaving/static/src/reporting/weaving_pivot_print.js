/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { PivotRenderer } from "@web/views/pivot/pivot_renderer";
import { useService } from "@web/core/utils/hooks";

patch(PivotRenderer.prototype, {
    setup() {
        super.setup(...arguments);
        this.actionService = useService("action");
    },

    onClickPrintWeaving() {
        const resModel = this.env.searchModel.resModel;
        const reportType = resModel === "textile.production.planning" ? "planning" : "production";
        this.actionService.doAction("textile_weaving.action_weaving_report_wizard", {
            additionalContext: {
                default_report_type: reportType,
            },
        });
    },
});
