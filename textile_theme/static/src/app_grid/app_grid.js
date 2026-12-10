import { Component, proxy, signal, useEffect, useListener } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";
import { NavBar } from "@web/webclient/navbar/navbar";

export class TextileAppGrid extends Component {
    static template = "textile_theme.AppGrid";

    searchInputRef = signal.ref();

    setup() {
        this.menuService = useService("menu");
        this.state = proxy({
            isOpen: false,
            query: "",
        });

        useListener(this.env.bus, "TEXTILE_THEME:TOGGLE_APP_GRID", () => {
            this.state.isOpen = !this.state.isOpen;
            if (this.state.isOpen) {
                this.state.query = "";
            }
        });
        useListener(this.env.bus, "TEXTILE_THEME:CLOSE_APP_GRID", () => {
            this.state.isOpen = false;
        });
        useListener(this.env.bus, "ACTION_MANAGER:UI-UPDATED", () => {
            this.state.isOpen = false;
        });
        useListener(window, "keydown", (ev) => {
            if (ev.key === "Escape" && this.state.isOpen) {
                this.state.isOpen = false;
            }
        });

        useEffect(
            () => {
                if (this.state.isOpen) {
                    this.searchInputRef()?.focus();
                }
            },
            () => [this.state.isOpen]
        );
    }

    get apps() {
        const allApps = this.menuService.getApps();
        const q = this.state.query.trim().toLowerCase();
        if (!q) {
            return allApps;
        }
        return allApps.filter((app) => (app.name || "").toLowerCase().includes(q));
    }

    isActive(app) {
        return this.menuService.getCurrentApp()?.id === app.id;
    }

    getAppInitials(app) {
        return ((app.name || "?").trim().slice(0, 2) || "?").toUpperCase();
    }

    getAppHref(app) {
        if (!app.actionID) {
            return `#menu_id=${app.id}`;
        }
        return `/odoo/${app.actionPath || "action-" + app.actionID}`;
    }

    onSearchInput(ev) {
        this.state.query = ev.target.value;
    }

    onSearchKeydown(ev) {
        if (ev.key === "Enter" && this.apps.length) {
            ev.preventDefault();
            this.onAppClick(this.apps[0]);
        }
    }

    clearQuery() {
        this.state.query = "";
        this.searchInputRef()?.focus();
    }

    close() {
        this.state.isOpen = false;
    }

    async onAppClick(app) {
        this.state.isOpen = false;
        await this.menuService.selectMenu(app);
    }
}

patch(NavBar.prototype, {
    toggleTextileAppGrid() {
        this.env.bus.trigger("TEXTILE_THEME:TOGGLE_APP_GRID");
    },
});

