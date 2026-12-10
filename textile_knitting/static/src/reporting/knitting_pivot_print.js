/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { PivotRenderer } from "@web/views/pivot/pivot_renderer";
import { useService } from "@web/core/utils/hooks";

const KNITTING_MODEL_TO_REPORT_TYPE = {
    "knitting.program": "program",
    "mrp.production": "production",
    "knitting.production.log": "production_log",
    "knitting.machine.break": "machine_break",
    "knitting.material.requisition": "material_requisition",
};

patch(PivotRenderer.prototype, {
    setup() {
        super.setup(...arguments);
        this.actionService = useService("action");
    },

    get showKnittingPrintButton() {
        const resModel = this.env.searchModel?.resModel;
        if (!resModel || !(resModel in KNITTING_MODEL_TO_REPORT_TYPE)) {
            return false;
        }
        if (resModel === "mrp.production") {
            const domainStr = JSON.stringify([
                ...(this.props.model?.metaData?.domain || []),
                ...(this.env.searchModel?.globalDomain || []),
            ]);
            return domainStr.includes("knitting");
        }
        return true;
    },

    onClickPrintKnitting() {
        const resModel = this.env.searchModel?.resModel;
        const reportType = KNITTING_MODEL_TO_REPORT_TYPE[resModel] || "production";
        this.actionService.doAction("textile_knitting.action_knitting_report_wizard", {
            additionalContext: {
                default_report_type: reportType,
            },
        });
    },
});
