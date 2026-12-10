/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { PivotRenderer } from "@web/views/pivot/pivot_renderer";
import { useService } from "@web/core/utils/hooks";

const WEAVING_MODEL_TO_REPORT_TYPE = {
    "textile.production.planning": "planning",
    "textile.weaving.shift.entry": "production",
    "mrp.production": "mrp_production",
    "mrp.workorder": "workorder",
    "textile.material.requisition": "material_requisition",
};

patch(PivotRenderer.prototype, {
    setup() {
        super.setup(...arguments);
        this.actionService = useService("action");
    },

    get showWeavingPrintButton() {
        const resModel = this.env.searchModel?.resModel;
        if (!resModel || !(resModel in WEAVING_MODEL_TO_REPORT_TYPE)) {
            return false;
        }
        if (resModel === "mrp.production") {
            const domainStr = JSON.stringify([
                ...(this.props.model?.metaData?.domain || []),
                ...(this.env.searchModel?.globalDomain || []),
            ]);
            return domainStr.includes("production_planning_id");
        }
        return true;
    },

    onClickPrintWeaving() {
        const resModel = this.env.searchModel?.resModel;
        const reportType = WEAVING_MODEL_TO_REPORT_TYPE[resModel] || "production";
        this.actionService.doAction("textile_weaving.action_weaving_report_wizard", {
            additionalContext: {
                default_report_type: reportType,
            },
        });
    },
});
