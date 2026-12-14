/** @odoo-module **/

import { Component, onWillStart, proxy } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useChart } from "@web/core/utils/chart_hook";
import { useService } from "@web/core/utils/hooks";

export class WeavingDashboard extends Component {
    static template = "textile_weaving.WeavingDashboard";

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = proxy({
            period: "month",
            loading: true,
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
        this.statusChart = useChart(() => this.getStatusChartConfig());
        this.loomChart = useChart(() => this.getLoomChartConfig());

        onWillStart(async () => {
            await this.loadData("month");
        });
    }

    async loadData(period = this.state.period) {
        this.state.loading = true;
        this.state.period = period;
        try {
            const result = await this.orm.call(
                "textile.production.planning",
                "get_weaving_dashboard_data",
                [period]
            );
            this.state.data = result;
        } finally {
            this.state.loading = false;
        }
    }

    getTrendChartConfig() {
        const trend = this.state.data.daily_trend || [];
        return {
            type: "line",
            data: {
                labels: trend.length ? trend.map((r) => r.date) : ["No Data"],
                datasets: [
                    {
                        label: "Produced",
                        data: trend.length ? trend.map((r) => r.produced) : [0],
                        borderColor: "#0D7A7E",
                        backgroundColor: "rgba(13, 122, 126, 0.14)",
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

    getStatusChartConfig() {
        const p = this.state.data.planning || {};
        const values = [p.draft || 0, p.waiting_material || 0, p.confirmed || 0, p.done || 0];
        const hasValues = values.some((v) => v > 0);
        return {
            type: "doughnut",
            data: {
                labels: hasValues
                    ? ["Draft", "Waiting Material", "Confirmed", "Done"]
                    : ["No Plans"],
                datasets: [
                    {
                        data: hasValues ? values : [1],
                        backgroundColor: hasValues
                            ? ["#8B95A5", "#D97706", "#0D7A7E", "#1E3A5F"]
                            : ["#EBF0F5"],
                    },
                ],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: { position: "bottom" },
                },
            },
        };
    }

    getLoomChartConfig() {
        const looms = this.state.data.looms || [];
        return {
            type: "bar",
            data: {
                labels: looms.length ? looms.map((l) => l.name) : ["No Machines"],
                datasets: [
                    {
                        label: "Produced Qty",
                        data: looms.length ? looms.map((l) => l.produced_qty) : [0],
                        backgroundColor: "#0D7A7E",
                    },
                    {
                        label: "Waste Qty",
                        data: looms.length ? looms.map((l) => l.waste_qty) : [0],
                        backgroundColor: "#1E3A5F",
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
