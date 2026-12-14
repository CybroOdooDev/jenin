/** @odoo-module **/

import { Component, onWillStart, signal } from "@odoo/owl";
import { getColor } from "@web/core/colors/colors";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useChart } from "@web/core/utils/chart_hook";
import { useService } from "@web/core/utils/hooks";

export class KnittingDashboard extends Component {
    static template = "textile_knitting.KnittingDashboard";

    loading = signal(true);
    data = signal(null);

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");

        this.statusChart = useChart(() => this.getStatusChartConfig());
        this.fabricChart = useChart(() => this.getFabricChartConfig());

        onWillStart(async () => {
            await this.loadData();
        });
    }

    async loadData() {
        this.loading.set(true);
        try {
            const result = await this.orm.call("knitting.dashboard", "get_dashboard_data", []);
            this.data.set(result);
        } finally {
            this.loading.set(false);
        }
    }

    async onRefresh() {
        await this.loadData();
    }

    getStatusChartConfig() {
        const data = this.data();
        if (!data) {
            return { type: "doughnut", data: { labels: [], datasets: [] } };
        }
        const { labels, values } = data.charts.order_status;
        return {
            type: "doughnut",
            data: {
                labels,
                datasets: [
                    {
                        data: values,
                        backgroundColor: labels.map((_, idx) => getColor(idx, "light")),
                        borderWidth: 1,
                    },
                ],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                cutout: "62%",
                plugins: {
                    legend: {
                        position: "bottom",
                    },
                },
            },
        };
    }

    getFabricChartConfig() {
        const data = this.data();
        if (!data) {
            return { type: "bar", data: { labels: [], datasets: [] } };
        }
        const { labels, orders, quantities } = data.charts.top_fabrics;
        return {
            type: "bar",
            data: {
                labels,
                datasets: [
                    {
                        label: _t("Knitting Orders"),
                        data: orders,
                        backgroundColor: getColor(0, "light"),
                        borderRadius: 4,
                    },
                ],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        display: false,
                    },
                    tooltip: {
                        callbacks: {
                            afterLabel: (ctx) => {
                                const qty = quantities[ctx.dataIndex] || 0;
                                return _t("Produced Qty: %s", qty);
                            },
                        },
                    },
                },
                scales: {
                    y: {
                        beginAtZero: true,
                        ticks: {
                            precision: 0,
                        },
                    },
                },
            },
        };
    }

    openList(model, name, domain) {
        this.action.doAction({
            type: "ir.actions.act_window",
            name,
            res_model: model,
            views: [
                [false, "list"],
                [false, "form"],
            ],
            domain: domain || [],
            target: "current",
        });
    }
}

registry.category("actions").add("textile_knitting.knitting_dashboard", KnittingDashboard);
