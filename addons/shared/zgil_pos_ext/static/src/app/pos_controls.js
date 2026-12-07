/* global Sha1 */

import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";
import { PosStore } from "@point_of_sale/app/services/pos_store";
import { PosOrder } from "@point_of_sale/app/models/pos_order";
import { NumberPopup } from "@point_of_sale/app/components/popups/number_popup/number_popup";
import { makeAwaitable } from "@point_of_sale/app/utils/make_awaitable_dialog";

patch(PosOrder.prototype, {
    serializeForORM() {
        const res = super.serializeForORM(...arguments);
        if (this._zgilDiscountApproverPin) {
            res.zgil_discount_approver_pin = this._zgilDiscountApproverPin;
        }
        if (this._zgilPriceApproverPin) {
            res.zgil_price_approver_pin = this._zgilPriceApproverPin;
        }
        return res;
    },
});

patch(PosStore.prototype, {
    async _zgilLogException(actionType, order, details, approver = null, approverPin = null) {
        try {
            const cashier = this.getCashier ? this.getCashier() : null;
            await this.data.call("zgil.pos.audit.log", "log_pos_exception", [{
                session_id: this.session?.id || false,
                order_id: typeof order?.id === "number" ? order.id : false,
                order_uuid: order?.uuid || false,
                pos_reference: order?.pos_reference || order?.name || order?.uuid || "",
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

    _zgilIsManagerCashier() {
        const cashier = this.getCashier ? this.getCashier() : null;
        return cashier?._role === "manager";
    },

    async setDiscountFromUI(line, val) {
        const numVal = parseFloat(val || 0);
        const maxDiscount = this.config?.zgil_max_cashier_discount_pct ?? 100.0;
        let auth = null;
        if (!this._zgilIsManagerCashier() && numVal > maxDiscount) {
            auth = await this._zgilRequireManagerPin(
                _t("Manager PIN Required for Discount > %s%%", maxDiscount)
            );
            if (!auth) {
                return false;
            }
        }
        const res = await super.setDiscountFromUI(line, val);
        if (auth?.pin && line?.order_id) {
            line.order_id._zgilDiscountApproverPin = auth.pin;
        }
        if (numVal > 0 && line) {
            await this._zgilLogException(
                "discount_override",
                line.order_id,
                _t("Discount %s%% applied to %s", numVal, line.product_id?.display_name || "line"),
                auth?.approver || null,
                auth?.pin || null
            );
        }
        return res;
    },

    async setUnitPriceFromUI(line, val) {
        const prevPrice = line ? line.get_unit_price?.() ?? line.price_unit : null;
        const res = await super.setUnitPriceFromUI(line, val);
        const numVal = parseFloat(val || 0);
        if (line && prevPrice !== null && numVal !== prevPrice) {
            const isMgr = this._zgilIsManagerCashier();
            let auth = null;
            if (!isMgr) {
                auth = await this._zgilRequireManagerPin(_t("Manager PIN Required for Price Override"));
                if (!auth) {
                    await super.setUnitPriceFromUI(line, prevPrice);
                    return false;
                }
                if (auth.pin && line.order_id) {
                    line.order_id._zgilPriceApproverPin = auth.pin;
                }
            }
            await this._zgilLogException(
                "price_override",
                line.order_id,
                _t("Price changed from %s to %s on %s", prevPrice, numVal, line.product_id?.display_name || "line"),
                auth?.approver || null,
                auth?.pin || null
            );
        }
        return res;
    },

    async pay() {
        const order = this.getOrder();
        if (
            typeof navigator !== "undefined" &&
            navigator.onLine &&
            order &&
            (this.config?.zgil_block_negative_stock || this.config?.zgil_block_expired_lots)
        ) {
            const linesPayload = (order.get_orderlines?.() || order.lines || []).map((l) => ({
                product_id: l.product_id?.id || false,
                qty: l.qty || 0,
                lot_names: (l.pack_lot_ids || []).map((pl) => pl.lot_name).filter(Boolean),
            }));
            try {
                const check = await this.data.call(
                    "pos.config",
                    "zgil_check_online_stock_and_lots",
                    [[this.config.id], linesPayload]
                );
                if (check && !check.ok) {
                    this.notification.add(check.reason || _t("Order blocked by stock/lot control."), {
                        type: "danger",
                    });
                    return false;
                }
            } catch {
                // Offline fallback (POS-40 offline exempt per Conflict C3)
            }
        }
        return await super.pay(...arguments);
    },
});
