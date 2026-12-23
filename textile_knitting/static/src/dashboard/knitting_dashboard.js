/** @odoo-module **/

import { Component, onMounted, onPatched, onWillStart, onWillUnmount, useRef, useState } from "@odoo/owl";
import { loadJS } from "@web/core/assets";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

const TEXTILE_CHART_COLORS = ["#7B113A", "#A3164B", "#D97706", "#198754", "#6B7280", "#5C0A28"];

export class KnittingDashboard extends Component {
    static template = "textile_knitting.KnittingDashboard";

    periods = [
        { key: "today", label: _t("Today") },
        { key: "this_week", label: _t("This Week") },
        { key: "this_month", label: _t("This Month") },
        { key: "all", label: _t("All") },
    ];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({
            loading: true,
            data: null,
            lastUpdated: "",
            period: "this_month",
        });

        this.statusChartRef = useRef("statusChart");
        this.fabricChartRef = useRef("fabricChart");
        this._charts = {};

        onWillStart(async () => {
            await Promise.all([
                loadJS("/web/static/lib/Chart/Chart.js"),
                this.loadData(),
            ]);
        });
        onMounted(() => this._renderCharts());
        onPatched(() => this._renderCharts());
        onWillUnmount(() => this._destroyCharts());
    }

    _destroyCharts() {
        for (const chart of Object.values(this._charts)) {
            chart?.destroy();
        }
        this._charts = {};
    }

    _renderCharts() {
        if (!window.Chart) {
            return;
        }
        this._destroyCharts();
        const chartConfigs = [
            ["status", this.statusChartRef.el, () => this.getStatusChartConfig()],
            ["fabric", this.fabricChartRef.el, () => this.getFabricChartConfig()],
        ];
        for (const [key, canvas, getConfig] of chartConfigs) {
            if (canvas) {
                this._charts[key] = new window.Chart(canvas, getConfig());
            }
        }
    }

    async loadData() {
        this.state.loading = true;
        try {
            const result = await this.orm.call("knitting.dashboard", "get_dashboard_data", [
                this.state.period,
            ]);
            this.state.data = result;
            this.state.lastUpdated = new Date().toLocaleTimeString([], {
                hour: "2-digit",
                minute: "2-digit",
            });
        } finally {
            this.state.loading = false;
        }
    }

    async onRefresh() {
        await this.loadData();
    }

    async setPeriod(key) {
        if (this.state.period === key) {
            return;
        }
        this.state.period = key;
        await this.loadData();
    }

    getStatusChartConfig() {
        const data = this.state.data;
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
        const data = this.state.data;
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
                        backgroundColor: "#7B113A",
                        hoverBackgroundColor: "#A3164B",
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
