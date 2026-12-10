import { Component, onWillDestroy, proxy, signal, useEffect, useListener } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";
import { NavBar } from "@web/webclient/navbar/navbar";

export class TextileAppGrid extends Component {
    static template = "textile_base.AppGrid";

    searchInputRef = signal.ref();

    setup() {
        this.menuService = useService("menu");
        this.titleService = useService("title");
        this.state = proxy({
            isOpen: false,
            query: "",
        });

        useListener(this.env.bus, "TEXTILE_THEME:OPEN_APP_GRID", () => {
            this.state.isOpen = true;
            this.state.query = "";
        });
        useListener(this.env.bus, "ACTION_MANAGER:UI-UPDATED", () => {
            this.state.isOpen = false;
        });

        useEffect(
            () => {
                document.body.classList.toggle("o_textile_home_menu_open", this.state.isOpen);
                if (this.state.isOpen) {
                    const parts = this.titleService.getParts();
                    const cleared = Object.fromEntries(Object.keys(parts).map((k) => [k, null]));
                    this.titleService.setParts({ ...cleared, zopenerp: "Odoo" });
                    this.searchInputRef()?.focus();
                } else {
                    this.titleService.setParts({ zopenerp: null });
                }
            },
            () => [this.state.isOpen]
        );

        onWillDestroy(() => {
            document.body.classList.remove("o_textile_home_menu_open");
        });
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

    async onAppClick(app) {
        this.state.isOpen = false;
        this.titleService.setParts({ zopenerp: null });
        await this.menuService.selectMenu(app);
    }
}

patch(NavBar.prototype, {
    openTextileAppGrid() {
        this.env.bus.trigger("TEXTILE_THEME:OPEN_APP_GRID");
    },
});

