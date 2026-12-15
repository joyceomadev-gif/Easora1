# ZGIL Purchase & Requisition Controls (`zgil_purchase_ext`) — End-User Guide

## 1. Overview
`zgil_purchase_ext` strengthens procurement controls with cross-warehouse stock warnings on Purchase Requests, confirmed PO revision locking, mandatory cancellation reasons, outstanding PO line tracking, delivery schedule notes, and a **Supplier Scorecard**.

> **Scope:** This guide covers only the custom features added or changed by this module. For standard features and out-of-the-box options that this module does not change, use the vendor's official user documentation with the built-in help in the application.

---

## 2. User Roles & Permissions
| Role / Group | Key Capabilities |
|---|---|
| **Purchase User** (`purchase.group_purchase_user`) | Create/confirm POs (pickings are created automatically without needing direct warehouse operator access), create PO revisions, track outstanding lines, and view **Supplier Scorecard**. |
| **Purchase Administrator** (`purchase.group_purchase_manager`) | Full purchase configuration and order management. |

---

## 3. Prerequisites & Configuration (Do This First)

### 3.1 Standard Easorar Master Data
1. **Users (`Settings → Users & Companies → Users`):** Assign procurement staff to `Purchase → User` or `Administrator`.
2. **Vendors (`Purchase → Orders → Vendors`):** Create supplier records.
3. **Products & Warehouses (`Inventory → Products` & `Inventory → Configuration → Warehouses`):** Create storable products and multiple warehouses (for cross-warehouse stock warnings).
4. **Planned Dates:** Populate `Expected Arrival` (`date_planned`) on POs so on-time delivery metrics calculate accurately.

---

## 4. Menu & Route Reference
| Menu Path | What It Does |
|---|---|
| `Purchase → Orders → Outstanding PO Lines` | List & Pivot of confirmed/done PO lines where `Outstanding Qty > 0`. |
| `Purchase → Reporting → Supplier Scorecard` | Read-only SQL scorecard showing **Confirmed POs**, **Completed Receipts**, **On-Time Receipts**, **On-Time Delivery (%)**, and **Avg Price Variance (%)**. |

---

## 5. Step-by-Step Workflows

### 5.1 Multi-Warehouse Stock Check on Purchase Requests (`*Role: Purchase User*`)
1. Create a Purchase Request (`Purchase Requests → New`) and add a storable product line.
   - **Expect:** **Other Warehouse Stock** and **Stock Warning** display on-hand and forecasted quantities in other warehouses of the same company so you can transfer stock instead of buying if surplus exists.

### 5.2 Confirmed PO Revision Lock & `Create Revision` (`*Role: Purchase User*`)
1. Confirm a Purchase Order (`purchase` / `done`).
   - **Expect:** Adding new product lines or editing `product_qty` / `price_unit` is blocked (`ValidationError`).
2. Click **Create Revision** in the PO header to amend it.
   - **Expect:** **Revision** increments (`zgil_revision`), any `tier.validation` reviews are cleared and logged, and the PO returns to **RFQ (`draft`)** for editing and re-confirmation.

### 5.3 Cancelling a PO & Tracking Backorders (`*Role: Purchase User*`)
1. Enter a **Cancellation Reason** (`zgil_cancel_reason`) on the PO, then click **Cancel**.
   - **Expect:** PO cancels cleanly unless a linked receipt is `Done` or a linked vendor bill is `Posted`.
2. Use **Delivery Schedule / Split Note** on PO lines and open `Purchase → Orders → Outstanding PO Lines` to monitor unreceived quantities (`product_qty - qty_received`).

---

## 6. Known Limits & Troubleshooting

### Known Limits
- **Supplier Scorecard is Read-Only:** Backed by a SQL view (`_auto = False`); reflects only confirmed/done POs, completed receipts (`date_done`), and posted vendor bills.

### Troubleshooting
- **"Cannot modify lines on confirmed PO":** Click **Create Revision** to return the PO to draft first.
- **"Cancellation Reason is required":** Fill in `Cancellation Reason` before clicking **Cancel**.
- **"Cannot cancel PO with done receipt / posted bill":** Return/reverse the receipt or credit/reset the bill first.
