/* global Sha1 */

import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";
import { PosStore } from "@point_of_sale/app/services/pos_store";
import { NumberPopup } from "@point_of_sale/app/components/popups/number_popup/number_popup";
import { makeAwaitable } from "@point_of_sale/app/utils/make_awaitable_dialog";

patch(PosStore.prototype, {
    async _zgilLogException(actionType, order, details, approver = null, approverPin = null) {
        try {
            const cashier = this.getCashier ? this.getCashier() : null;
            await this.data.call("zgil.pos.audit.log", "log_pos_exception", [{
                session_id: this.session?.id || false,
                order_id: typeof order?.id === "number" ? order.id : false,
                pos_reference: order?.pos_reference || order?.name || "",
                cashier_id: cashier?.id || false,
                approver_id: approver?.id || false,
                approver_pin: approverPin || false,
                action_type: actionType,
                details: details || "",
            }]);
        } catch {
            // Do not crash POS UI if offline; audit log syncs best-effort
        }
    },

    async _zgilRequireManagerPin(titleText) {
        const pin = await makeAwaitable(this.dialog, NumberPopup, {
            title: titleText || _t("Manager PIN Required"),
            isPassword: true,
        });
        if (!pin) {
            return null;
        }
        const hashed = Sha1.hash(pin);
        const managers = (this.config?.advanced_employee_ids || []).filter(
            (emp) => emp._pin === hashed
        );
        if (managers.length) {
            return { approver: managers[0], pin };
        }
        // Fallback: any hr.employee with matching PIN whose role is manager
        const allManagers = (this.models["hr.employee"]?.getAll() || []).filter(
            (emp) => emp._pin === hashed && emp._role === "manager"
        );
        if (allManagers.length) {
            return { approver: allManagers[0], pin };
        }
        this.notification.add(_t("Invalid Manager PIN. Action blocked."), { type: "danger" });
        return null;
    },

    async printReceipt({ order = this.getOrder(), ...opts } = {}) {
        const isReprint = Boolean(opts.reprint || (order && (order.nb_print > 0 || order.finalized)));
        if (isReprint) {
            const auth = await this._zgilRequireManagerPin(_t("Manager PIN Required for Receipt Reprint"));
            if (!auth) {
                return false;
            }
            await this._zgilLogException(
                "reprint",
                order,
                _t("Authorized receipt reprint"),
                auth.approver,
                auth.pin
            );
        }
        return await super.printReceipt({ order, ...opts });
    },

    async setDiscountFromUI(line, val) {
        const res = await super.setDiscountFromUI(line, val);
        const numVal = parseFloat(val || 0);
        if (numVal > 0 && line) {
            await this._zgilLogException(
                "discount_override",
                line.order_id,
                _t("Discount %s%% applied to %s", numVal, line.product_id?.display_name || "line")
            );
        }
        return res;
    },
});
