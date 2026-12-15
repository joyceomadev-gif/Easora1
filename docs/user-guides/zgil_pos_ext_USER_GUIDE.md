# ZGIL POS Core Controls (`zgil_pos_ext`) — End-User Guide

## 1. Overview
`zgil_pos_ext` adds supervisor PIN controls in the Point of Sale UI (for discount caps, price overrides, and receipt reprints), cash-variance tolerance and supervisor approval on session closing, online negative-stock and expired-lot blocking, branch analytic propagation, an **Offline Sync Monitor**, a **Daily Sales Summary**, and an **Exception Audit Log**.

> **Scope:** This guide covers only the custom features added or changed by this module. For standard features and out-of-the-box options that this module does not change, use the vendor's official user documentation with the built-in help in the application.

---

## 2. User Roles & Permissions
| Role / Group | Key Capabilities |
|---|---|
| **POS User / Cashier** (`point_of_sale.group_pos_user`) | Operate POS, view **Daily Sales Summary** and **Offline Sync Monitor**. Subject to Manager PIN for discounts above cap, unit price changes, and receipt reprints. Cannot delete POS orders. |
| **POS Manager** (`point_of_sale.group_pos_manager`) | All Cashier rights plus **Exception Audit Log**, **Approve Cash Variance** on sessions, and deleting `draft` POS orders. Bypasses Manager PIN prompts. |

---

## 3. Prerequisites & Configuration (Do This First)

### 3.1 Standard Easorar Master Data
1. **Users & Employees (`Settings → Users` & `Employees`):** Create POS cashiers and POS Managers, link employees in POS, and set Manager PINs (`advanced_employee_ids` or `hr.employee` with `Manager` role).
2. **Products & Lots (`Inventory → Products`):** Enable inventory tracking and expiration dates on perishable/lot-tracked products.
3. **Analytic Accounts & Payment Methods (`Accounting → Configuration`):** Create branch analytic accounts and POS payment methods.

### 3.2 POS Configuration (`Point of Sale → Configuration → Point of Sale`)
Open each POS config and set **ZGIL Controls & Analytics**:
- **Branch Analytic Account:** Propagates 100% analytic distribution to POS order lines, invoices, and session closing entries.
- **Max Cashier Discount (%):** Default `10.0%`.
- **Cash Variance Tolerance:** Difference allowed at close without a **Cash Variance Reason**.
- **Supervisor Cash Variance Limit:** Difference above which a **POS Manager** must click **Approve Cash Variance** (`0.0` = disabled).
- **Block Online Negative Stock** (default `True`) & **Block Expired Lots** (default `True`).

---

## 4. Menu & Route Reference
| Menu Path | What It Does |
|---|---|
| `Point of Sale → Reporting → Daily Sales Summary` | SQL-backed daily sales breakdown by POS Config, Cashier, Employee, and Payment Method (List & Pivot). |
| `Point of Sale → Reporting → Exception Audit Log` | *(POS Manager)* Read-only audit log of `Reprints`, `Price Overrides`, `Discount Overrides`, `Refunds`, `Order Cancels`, and `Cash Variances`. |
| `Point of Sale → Reporting → Offline Sync Monitor` | Tracks `Pending`, `Synced`, and `Failed` offline POS orders (`Mark Synced` button). |

---

## 5. Step-by-Step Workflows

### 5.1 Register PIN Overrides & Stock/Lot Checks (`*Role: POS Cashier → POS Manager*`)
1. *(Cashier)* Apply a discount `> Max Cashier Discount (%)`, change a unit price, or reprint a finalized receipt.
   - **Expect:** A **Manager PIN** popup appears. Entering a valid Manager PIN authorizes the action and logs an entry in **Exception Audit Log**. Cancelling reverts the price change.
2. *(Cashier)* Click **Pay** while online.
   - **Expect:** Stock availability and lot expiry are checked via RPC; insufficient stock or expired lots block payment with a danger notification.

### 5.2 Closing a POS Session (`*Role: POS Cashier → POS Manager*`)
1. Count cash and close the session.
   - **Expect:** If `|cash_difference| > Cash Variance Tolerance`, closing requires **Cash Variance Reason** on `pos.session`.
2. If `|cash_difference| > Supervisor Cash Variance Limit`:
   - **Expect:** Closing is blocked until a **POS Manager** opens the session and clicks **Approve Cash Variance** (logs a `cash_variance` audit entry).

---

## 6. Known Limits & Troubleshooting

### Known Limits
- **Offline Fallback:** When `navigator.onLine` is false, live stock/lot checks are skipped at the register; shortages on sync are logged to `zgil_stock_ext`'s **Offline POS Negative Stock Exceptions**.
- **Audit Log is Immutable:** `zgil.pos.audit.log` is read-only (`create/edit/delete` disabled in UI).

### Troubleshooting
- **Manager PIN rejected:** Ensure the approving employee is in `advanced_employee_ids` (or `hr.employee` with `_role == 'manager'`) and has a PIN configured.
- **Failed offline order:** Open `Point of Sale → Reporting → Offline Sync Monitor` (default filter: `Failed`), inspect `Error Message`, reconcile, and click **Mark Synced**.
