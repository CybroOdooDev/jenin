/** @odoo-module **/

import { Component, onMounted, onPatched, onWillStart, onWillUnmount, useRef, useState } from "@odoo/owl";
import { loadJS } from "@web/core/assets";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { getTextileThemeColors } from "@textile_base/theme_colors";

export class SpinningDashboard extends Component {
    static template = "textile_spinning.SpinningDashboard";

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({
            period: "month",
            loading: true,
            data: {
                planning: {},
                manufacturing: {},
                shift: { by_shift: [] },
                machines: [],
                requisition_enabled: false,
                requisitions: {},
                daily_trend: [],
                active_mos: [],
            },
        });

        this.trendChartRef = useRef("trendChart");
        this.statusChartRef = useRef("statusChart");
        this.shiftChartRef = useRef("shiftChart");
        this._charts = {};

        onWillStart(async () => {
            await Promise.all([
                loadJS("/web/static/lib/Chart/Chart.js"),
                this.loadData("month"),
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
            ["trend", this.trendChartRef.el, () => this.getTrendChartConfig()],
            ["status", this.statusChartRef.el, () => this.getStatusChartConfig()],
            ["shift", this.shiftChartRef.el, () => this.getShiftChartConfig()],
        ];
        for (const [key, canvas, getConfig] of chartConfigs) {
            if (canvas) {
                this._charts[key] = new window.Chart(canvas, getConfig());
            }
        }
    }

    async loadData(period = this.state.period) {
        this.state.loading = true;
        this.state.period = period;
        try {
            const result = await this.orm.call(
                "textile.spinning.plan",
                "get_spinning_dashboard_data",
                [period]
            );
            this.state.data = result;
        } finally {
            this.state.loading = false;
        }
    }

    getTrendChartConfig() {
        const trend = this.state.data.daily_trend || [];
        const themeColors = getTextileThemeColors();
        return {
            type: "line",
            data: {
                labels: trend.length ? trend.map((r) => r.date) : [_t("No Data")],
                datasets: [
                    {
                        label: _t("Produced"),
                        data: trend.length ? trend.map((r) => r.produced) : [0],
                        borderColor: themeColors.primary,
                        backgroundColor: `rgba(${themeColors.primaryRgb}, 0.14)`,
                        fill: true,
                        tension: 0.3,
                    },
                    {
                        label: _t("Waste"),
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
        const themeColors = getTextileThemeColors();
        const values = [p.draft || 0, p.waiting_material || 0, p.confirmed || 0, p.done || 0];
        const hasValues = values.some((v) => v > 0);
        return {
            type: "doughnut",
            data: {
                labels: hasValues
                    ? [_t("Draft"), _t("Waiting Fibers"), _t("Confirmed"), _t("Done")]
                    : [_t("No Plans")],
                datasets: [
                    {
                        data: hasValues ? values : [1],
                        backgroundColor: hasValues
                            ? ["#8B95A5", "#D97706", themeColors.primary, "#198754"]
                            : ["#EBF0F5"],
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
                    legend: { position: "bottom" },
                },
            },
        };
    }

    getShiftChartConfig() {
        const shifts = (this.state.data.shift && this.state.data.shift.by_shift) || [];
        const themeColors = getTextileThemeColors();
        return {
            type: "bar",
            data: {
                labels: shifts.length ? shifts.map((s) => s.label) : [_t("No Shifts")],
                datasets: [
                    {
                        label: _t("Produced"),
                        data: shifts.length ? shifts.map((s) => s.produced || 0) : [0],
                        backgroundColor: themeColors.primary,
                        borderRadius: 6,
                    },
                    {
                        label: _t("Waste"),
                        data: shifts.length ? shifts.map((s) => s.waste || 0) : [0],
                        backgroundColor: "#D9534F",
                        borderRadius: 6,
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

registry.category("actions").add("textile_spinning.dashboard", SpinningDashboard);
