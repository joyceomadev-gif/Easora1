# ZGIL Stock & Warehouse Controls (`zgil_stock_ext`) — End-User Guide

## 1. Overview
`zgil_stock_ext` enforces strict per-warehouse access control, blocks negative stock on internal transfers, tracks transfer discrepancies, provides a **Goods in Transit** report, suggests surplus warehouses for reordering, and logs **Offline POS Negative Stock Exceptions** for manager resolution.

> **Scope:** This guide covers only the custom features added or changed by this module. For standard features and out-of-the-box options that this module does not change, use the vendor's official user documentation with the built-in help in the application.

---

## 2. User Roles & Permissions
| Role / Group | Key Capabilities |
|---|---|
| **Warehouse User** (`stock.group_stock_user`) | Access **only** warehouses in **Allowed Warehouses** (empty = zero access). View **Transfer Discrepancy Report** and **Goods in Transit**. |
| **Inventory Manager** (`stock.group_stock_manager`) | All Warehouse User rights (scoped to Allowed Warehouses) plus **Offline POS Negative Stock Exceptions** and the **Resolve** button. |
| **POS User** (`point_of_sale.group_pos_user`) | Automatically inherits access to warehouses of their assigned POS configs and active POS sessions in addition to **Allowed Warehouses**. |
| **System Admin / Approval Managers** | Unrestricted warehouse visibility (`Internal Transfer Approver` / `Inventory Adjustment Approver` can view/approve pickings & quants). |

---

## 3. Prerequisites & Configuration (Do This First)

### 3.1 Standard Easorar Master Data
1. **Warehouses & Locations (`Inventory → Configuration → Warehouses`):** Create warehouses and configure `Transit` locations if using inter-warehouse transit.
2. **Products (`Inventory → Products → Products`):** Configure storable products (`Goods`, `Track Inventory = True`) and set `au_restrict_negative_stock` rules.
3. **Users (`Settings → Users & Companies → Users`):** Create warehouse users and assign them to `Inventory → User` or `Administrator`.

### 3.2 Warehouse Access Assignment
- Open each non-admin user under `Settings → Users → Warehouse Access (INV-05)` and assign their **Allowed Warehouses**. *(New users start with zero warehouse access until assigned.)*

---

## 4. Menu & Route Reference
| Menu Path | What It Does |
|---|---|
| `Inventory → Reporting → Transfer Discrepancy Report` | List & Pivot of pickings with `Short`, `Over`, or `Damaged` discrepancy reasons. |
| `Inventory → Reporting → Goods in Transit` | Read-only view of positive stock currently in `Transit` locations. |
| `Inventory → Reporting → Offline POS Negative Stock Exceptions` | *(Inventory Manager)* Lists stock shortages created by offline POS syncs (red = `Open`, green = `Resolved`). |

---

## 5. Step-by-Step Workflows

### 5.1 Internal Transfers & Discrepancy Logging (`*Role: Warehouse User*`)
1. Create and validate an **Internal Transfer** (`stock.picking`).
   - **Expect:** If source location stock is insufficient and negative stock is blocked, validation raises an error.
2. If received quantities differ, open the **Transfer Discrepancy (INV-20)** tab on the picking, select **Discrepancy Reason** (`Short`, `Over`, or `Damaged`), and enter **Discrepancy Notes**.
   - **Expect:** The picking appears in `Inventory → Reporting → Transfer Discrepancy Report`.

### 5.2 Resolving Offline POS Negative Stock Exceptions (`*Role: Inventory Manager*`)
1. Open `Inventory → Reporting → Offline POS Negative Stock Exceptions`.
   - **Expect:** Any offline POS order that synced with insufficient stock shows as `Open` (red) with `Available Qty`, `Required Qty`, and `Shortage Qty`.
2. Replenish or adjust physical stock, then click **Resolve** on the exception row.
   - **Expect:** Row status changes to `Resolved` (green).

---

## 6. Known Limits & Troubleshooting

### Known Limits
- **Surplus Warehouse Suggestion (`INV-26`):** `stock.warehouse.orderpoint.action_suggest_surplus_source()` computes `zgil_suggested_surplus_wh_id` on the model, with no dedicated UI button in the reordering rule view.
- **Strict Empty Default:** Non-admin users without `Allowed Warehouses` see zero warehouses, pickings, and quants.

### Troubleshooting
- **User sees 0 warehouses/pickings:** Open `Settings → Users → Warehouse Access (INV-05)` and add their **Allowed Warehouses**.
