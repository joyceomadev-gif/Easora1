/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { registry } from "@web/core/registry";
import { WebClient } from "@web/webclient/webclient";

// 1. Set WebClient title prefix cleanly (avoids initial "Odoo" flash before favicon.js runs)
patch(WebClient.prototype, {
    setup() {
        super.setup(...arguments);
        if (this.title && typeof this.title.setParts === "function") {
            this.title.setParts({ zopenerp: "Easorar" });
        }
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
function replaceOdooTitle(str) {
    if (typeof str === "string" && str.includes("Odoo")) {
        return str.replace(/\bOdoo\b/g, "Easorar");
    }
    return str;
}

const errorDialogsRegistry = registry.category("error_dialogs");
for (const [, DialogComponent] of errorDialogsRegistry.getEntries()) {
    if (DialogComponent && typeof DialogComponent.title === "string") {
        DialogComponent.title = replaceOdooTitle(DialogComponent.title);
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
