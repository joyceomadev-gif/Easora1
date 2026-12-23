/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { registry } from "@web/core/registry";
import { _t } from "@web/core/l10n/translation";
import { WebClient } from "@web/webclient/webclient";
import { MessagingMenu } from "@mail/core/public_web/messaging_menu";
import { Dialog } from "@web/core/dialog/dialog";
import { RPCErrorDialog } from "@web/core/errors/error_dialogs";

// 1. Set WebClient title prefix cleanly (avoids initial "Odoo" flash before favicon.js runs)
patch(WebClient.prototype, {
    setup() {
        super.setup(...arguments);
        if (this.title && typeof this.title.setParts === "function") {
            this.title.setParts({ zopenerp: "Easorar" });
        }
    },
});

// 1b. Rebrand MessagingMenu PWA prompt ("Install Odoo" -> "Install Easorar")
patch(MessagingMenu.prototype, {
    get installationRequest() {
        return {
            ...super.installationRequest,
            displayName: _t("Install Easorar"),
        };
    },
});

// 2. Remove Odoo-branded items from the top-right user menu
const userMenuRegistry = registry.category("user_menuitems");
for (const key of ["documentation", "support", "odoo_account"]) {
    if (userMenuRegistry.contains(key)) {
        userMenuRegistry.remove(key);
    }
}

// 3. De-brand Odoo error / warning / session dialog titles without mutating frozen Owl props
function replaceOdooBrand(str) {
    if (typeof str === "string" && str.includes("Odoo")) {
        return str
            .replace(/\bOdooBot\b/g, "EasorarBot")
            .replace(/\bOdoo's\b/g, "Easorar's")
            .replace(/\bOdoo\b/g, "Easorar");
    }
    return str;
}

if (Dialog.defaultProps) {
    Dialog.defaultProps.title = "Easorar";
}

patch(RPCErrorDialog.prototype, {
    setup() {
        super.setup(...arguments);
        if (typeof this.title === "string") {
            this.title = replaceOdooBrand(this.title);
        }
    },
});

const errorDialogsRegistry = registry.category("error_dialogs");
for (const [, DialogComponent] of errorDialogsRegistry.getEntries()) {
    if (DialogComponent && typeof DialogComponent.title === "string") {
        DialogComponent.title = replaceOdooBrand(DialogComponent.title);
    }
}

// 3b. Wrap notification service so all core toasts (push permission, barcode camera, etc.) say Easorar
const servicesRegistry = registry.category("services");
if (servicesRegistry.contains("notification")) {
    const notificationService = servicesRegistry.get("notification");
    if (notificationService && typeof notificationService.start === "function") {
        const origStart = notificationService.start;
        notificationService.start = function () {
            const api = origStart.apply(this, arguments);
            if (api && typeof api.add === "function") {
                const origAdd = api.add.bind(api);
                api.add = function (message, options) {
                    const cleanMsg = replaceOdooBrand(message);
                    const cleanOpts =
                        options && typeof options.title === "string"
                            ? { ...options, title: replaceOdooBrand(options.title) }
                            : options;
                    return origAdd(cleanMsg, cleanOpts);
                };
            }
            return api;
        };
    }
}

// 4. Scrub "Odoo" mentions in rendered dialog bodies/titles (e.g. session expired messages)
function scrubDialogNode(root) {
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    let node;
    while ((node = walker.nextNode())) {
        if (node.nodeValue && node.nodeValue.includes("Odoo")) {
            node.nodeValue = node.nodeValue
                .replace(/\bOdooBot\b/g, "EasorarBot")
                .replace(/\bOdoo's\b/g, "Easorar's")
                .replace(/\bOdoo\b/g, "Easorar");
        }
    }
}

if (typeof document !== "undefined" && document.body) {
    const dialogObserver = new MutationObserver((mutations) => {
        for (const mutation of mutations) {
            for (const added of mutation.addedNodes) {
                if (added.nodeType !== Node.ELEMENT_NODE) continue;
                const dialogs = added.matches?.(".o_dialog, .modal-dialog")
                    ? [added]
                    : added.querySelectorAll?.(".o_dialog, .modal-dialog") || [];
                for (const dlg of dialogs) {
                    scrubDialogNode(dlg);
                }
            }
        }
    });
    dialogObserver.observe(document.body, { childList: true, subtree: true });
}
