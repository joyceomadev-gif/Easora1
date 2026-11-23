/** @odoo-module **/

import { Component, useState, onMounted, onWillUnmount, onWillStart } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { session } from "@web/session";
import { loadIconsConfig, getGlyphForApp } from "./icons";

export class ZgilHome extends Component {
    static template = "zgil_theme.Home";
    static props = ["*"];
    static path = "home";

    setup() {
        this.menuService = useService("menu");
        this.actionService = useService("action");

        this.state = useState({
            searchTerm: "",
        });

        onWillStart(async () => {
            await loadIconsConfig();
        });

        onMounted(() => {
            document.body.classList.add("zg-home-active");
            if (this.menuService && typeof this.menuService.setCurrentMenu === "function") {
                this.menuService.setCurrentMenu(null);
            }
        });

        onWillUnmount(() => {
            document.body.classList.remove("zg-home-active");
        });
    }

    /**
     * User's first name for personal greeting
     */
    get userName() {
        return (session.name || session.username || "").trim();
    }

    /**
     * Minimal greeting based on time of day: "Good Afternoon, Name"
     */
    get greeting() {
        const hour = new Date().getHours();
        const period = hour < 12 ? "Morning" : hour < 18 ? "Afternoon" : "Evening";
        const rawFirst = this.userName.split(/\s+/)[0] || "";
        const firstName = rawFirst ? rawFirst.charAt(0).toUpperCase() + rawFirst.slice(1) : "";
        return `Good ${period}${firstName ? ", " + firstName : ""}`;
    }

    /**
     * User's accessible apps from Odoo's menuService
     */
    get apps() {
        return this.menuService.getApps().map((app) => {
            const iconPath = getGlyphForApp(app);
            return {
                id: app.id,
                xmlid: app.xmlid,
                name: app.name,
                iconPath,
                webIconData: app.webIconData,
                rawApp: app,
            };
        });
    }

    /**
     * Real-time filtered modules based on search input
     */
    get filteredApps() {
        const term = this.state.searchTerm.trim().toLowerCase();
        if (!term) {
            return this.apps;
        }
        return this.apps.filter((app) => app.name.toLowerCase().includes(term));
    }

    /**
     * Navigate directly to the selected module
     */
    async openApp(appItem) {
        const app = appItem.rawApp;
        const tree = this.menuService.getMenuAsTree(app.id);

        const findActionableNode = (node) => {
            if (!node) {
                return null;
            }
            if (node.actionID) {
                return node;
            }
            for (const child of node.childrenTree || []) {
                const found = findActionableNode(child);
                if (found) {
                    return found;
                }
            }
            return null;
        };

        const target = findActionableNode(tree) || app;

        if (target.actionID) {
            await this.actionService.doAction(target.actionID, {
                clearBreadcrumbs: true,
            });
            this.menuService.setCurrentMenu(target);
        } else {
            await this.menuService.selectMenu(target);
        }
    }

    /**
     * Keyboard accessibility: Enter or Space activates card
     */
    onKeydown(event, appItem) {
        if (event.key === "Enter" || event.key === " ") {
            event.preventDefault();
            this.openApp(appItem);
        }
    }
}

registry.category("actions").add("zgil_home", ZgilHome);
registry.category("actions").add("zgil_theme.Home", ZgilHome);
