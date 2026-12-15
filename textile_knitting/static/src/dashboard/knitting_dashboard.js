/** @odoo-module **/

import { Component, onWillStart, signal } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useChart } from "@web/core/utils/chart_hook";
import { useService } from "@web/core/utils/hooks";

const TEXTILE_CHART_COLORS = ["#1E3A5F", "#0D7A7E", "#3B7EA1", "#D97706", "#2A4D7A", "#198754"];

export class KnittingDashboard extends Component {
    static template = "textile_knitting.KnittingDashboard";

    loading = signal(true);
    data = signal(null);
    lastUpdated = signal("");
    period = signal("this_month");

    periods = [
        { key: "today", label: _t("Today") },
        { key: "this_week", label: _t("This Week") },
        { key: "this_month", label: _t("This Month") },
        { key: "all", label: _t("All") },
    ];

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
            const result = await this.orm.call("knitting.dashboard", "get_dashboard_data", [
                this.period(),
            ]);
            this.data.set(result);
            this.lastUpdated.set(
                new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })
            );
        } finally {
            this.loading.set(false);
        }
    }

    async onRefresh() {
        await this.loadData();
    }

    async setPeriod(key) {
        if (this.period() === key) {
            return;
        }
        this.period.set(key);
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
                        backgroundColor: labels.map((_, idx) => TEXTILE_CHART_COLORS[idx % TEXTILE_CHART_COLORS.length]),
                        borderWidth: 2,
                        borderColor: "#ffffff",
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
                        backgroundColor: "#1E3A5F",
                        hoverBackgroundColor: "#0D7A7E",
                        borderRadius: 8,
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
