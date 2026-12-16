/** @odoo-module **/

import { Component, onWillStart, proxy } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useChart } from "@web/core/utils/chart_hook";
import { useService } from "@web/core/utils/hooks";
import { getTextileThemeColors } from "@textile_base/theme_colors";

export class WeavingDashboard extends Component {
    static template = "textile_weaving.WeavingDashboard";

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = proxy({
            period: "month",
            data: {
                planning: {},
                manufacturing: {},
                shift: { by_shift: [] },
                looms: [],
                requisition_enabled: false,
                requisitions: {},
                daily_trend: [],
                active_mos: [],
            },
        });

        this.trendChart = useChart(() => this.getTrendChartConfig());

        onWillStart(async () => {
            await this.loadData("month");
        });
    }

    async loadData(period = this.state.period) {
        this.state.period = period;
        const result = await this.orm.call(
            "textile.production.planning",
            "get_weaving_dashboard_data",
            [period]
        );
        this.state.data = result;
    }

    getTrendChartConfig() {
        const trend = this.state.data.daily_trend || [];
        const themeColors = getTextileThemeColors();
        return {
            type: "line",
            data: {
                labels: trend.length ? trend.map((r) => r.date) : ["No Data"],
                datasets: [
                    {
                        label: "Produced",
                        data: trend.length ? trend.map((r) => r.produced) : [0],
                        borderColor: themeColors.primary,
                        backgroundColor: `rgba(${themeColors.primaryRgb}, 0.14)`,
                        fill: true,
                        tension: 0.3,
                    },
                    {
                        label: "Waste",
                        data: trend.length ? trend.map((r) => r.waste) : [0],
                        borderColor: "#D9534F",
                        backgroundColor: "rgba(217, 83, 79, 0.12)",
                        fill: true,
                        tension: 0.3,
                    },
                ],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: { position: "bottom" },
                },
                scales: {
                    y: { beginAtZero: true },
                },
            },
        };
    }

    async onChangePeriod(period) {
        await this.loadData(period);
    }

    openList(resModel, name, domain = []) {
        this.action.doAction({
            type: "ir.actions.act_window",
            name,
            res_model: resModel,
            views: [[false, "list"], [false, "form"]],
            domain,
            target: "current",
        });
    }

    openRecord(resModel, resId, name = "") {
        this.action.doAction({
            type: "ir.actions.act_window",
            name,
            res_model: resModel,
            res_id: resId,
            views: [[false, "form"]],
            target: "current",
        });
    }

    createRecord(resModel, name) {
        this.action.doAction({
            type: "ir.actions.act_window",
            name,
            res_model: resModel,
            views: [[false, "form"]],
            target: "current",
        });
    }
}

registry.category("actions").add("textile_weaving.dashboard", WeavingDashboard);
