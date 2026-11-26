/** @odoo-module **/

import { ReceiptHeader } from "@point_of_sale/app/screens/receipt_screen/receipt/receipt_header/receipt_header";
import { patch } from "@web/core/utils/patch";

// Known prefix for Odoo's default camera placeholder image (base/static/img/res_company_logo.png resized to 256x256)
const DEFAULT_PLACEHOLDER_PREFIX = "iVBORw0KGgoAAAANSUhEUgAAAQAAAAEACAYAAABccqhmAAAACXBIWXMAAAsTAAALEwEAmpwYAAAXcE";

patch(ReceiptHeader.prototype, {
    get hasCustomLogo() {
        if (this.order?.company?.uses_default_logo) {
            return false;
        }
        const logo = this.order?.config?.uiState?.receiptLogoDataUrl || this.logoUrl;
        if (!logo) {
            return false;
        }
        if (
            logo.includes(DEFAULT_PLACEHOLDER_PREFIX) ||
            logo.includes("placeholder.png") ||
            logo.includes("res_company_logo.png")
        ) {
            return false;
        }
        return true;
    },
});
