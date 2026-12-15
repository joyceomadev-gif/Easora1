# ZGIL Finance Controls (`zgil_finance_ext`) — End-User Guide

## 1. Overview
`zgil_finance_ext` adds 3-way Purchase Order / Receipt / Vendor Bill matching with payment-hold enforcement, Withholding Tax (WHT) certificate generation, PO advance payment tracking, warehouse branch analytic propagation, and an **Inventory Valuation vs. GL** reconciliation wizard.

> **Scope:** This guide covers only the custom features added or changed by this module. For standard features and out-of-the-box options that this module does not change, use the vendor's official user documentation with the built-in help in the application.

---

## 2. User Roles & Permissions
| Role / Group | Key Capabilities |
|---|---|
| **Accountant** (`account.group_account_user`) | View 3-way match status, print WHT certificates, link supplier payments to POs, and run **Inventory Valuation vs. GL** check. |
| **Billing / Accounting Manager** (`account.group_account_manager`) | All Accountant capabilities plus **Release Payment Hold** on mismatched vendor bills. |

---

## 3. Prerequisites & Configuration (Do This First)

### 3.1 Standard Easorar Master Data
1. **Company & Chart of Accounts (`Settings → Companies` & `Accounting → Configuration → Chart of Accounts`):** Confirm active company, currency, and stock valuation accounts on product categories.
2. **Users (`Settings → Users & Companies → Users`):** Assign finance staff to `Accounting → Accountant` or `Accounting Manager`.
3. **Products & Warehouses (`Inventory → Products` & `Inventory → Configuration → Warehouses`):** Configure storable products (`is_storable = True`) and warehouses.
4. **WHT Taxes (`Accounting → Configuration → Taxes`):** Create WHT purchase/payment taxes with a negative tax rate or `"WHT"` in the tax name.

### 3.2 Module Configuration
1. **3-Way Matching Policy (`Accounting → Configuration → Settings → ZGIL 3-Way Invoice Matching`):**
   - **Matching Mode:** `Payment Hold` *(default — posts bill and sets Payment Hold on mismatch)*, `Block Posting` *(blocks posting)*, or `No Check`.
   - **Quantity Tolerance (%)** & **Price Tolerance (%):** Default `0.0%`.
2. **Branch Analytics (`Inventory → Configuration → Warehouses`):** Set **Branch Analytic Account** (`Branch Analytics (ANA-09)`) on each warehouse so stock valuation journal items inherit it automatically.

---

## 4. Menu & Route Reference
| Menu Path | What It Does |
|---|---|
| `Accounting → Reporting → Inventory Valuation vs. GL` | Opens the reconciliation wizard comparing internal storable `stock.quant` value against posted GL balances per stock valuation account. |
| `Accounting → Configuration → Settings` | Configure 3-way matching mode and qty/price tolerances. |

---

## 5. Step-by-Step Workflows

### 5.1 3-Way Matching & Payment Hold (`*Role: Accountant → Accounting Manager*`)
1. *(Accountant)* Create a Vendor Bill from a Purchase Order (storable products) and open the **3-Way Matching & WHT** group.
   - **Expect:** `Match Status` shows `Matched` if `qty_invoiced <= qty_received * (1 + qty_tol)` and price variance `<= price_tol`; otherwise `Mismatch`. Services/non-PO lines show `Not Applicable`.
2. Click **Confirm** (`action_post`).
   - **Expect:** Under `Payment Hold` mode, a `Mismatch` bill posts and sets `Payment Hold = True`. Any attempt to register payment, post a supplier payment, or reconcile lines against that bill raises a `ValidationError`. Under `Block Posting`, posting itself is blocked.
3. *(Accounting Manager)* Review the variance on the bill and click **Release Payment Hold**.
   - **Expect:** `Payment Hold` clears, **Hold Released By** records your user, and payments can now be registered/posted.

### 5.2 Withholding Tax (WHT) Certificates (`*Role: Accountant*`)
1. Post a Vendor Bill (`in_invoice`) with a WHT tax (`zgil_wht_amount > 0`), or post an outbound Supplier Payment with **Linked Purchase Order**, **WHT Rate (%)**, and **WHT Deducted**.
   - **Expect:** `WHT Certificate No.` (`WHT/YYYY/XXXX`) is auto-assigned on post.
2. Click **WHT Certificate** in the header.
   - **Expect:** Downloads the QWeb PDF WHT Certificate.

### 5.3 Inventory Valuation vs. GL Check (`*Role: Accountant*`)
1. Open `Accounting → Reporting → Inventory Valuation vs. GL`.
   - **Expect:** Displays **Stock Valuation Account**, **Inventory Valuation**, **Posted GL Balance**, **Variance (Val - GL)**, and **Total Absolute Variance**.
2. Click **Refresh** after posting stock moves or journal entries.
   - **Expect:** Balances recalculate live.

---

## 6. Known Limits & Troubleshooting

### Known Limits
- **Storable Lines Only:** 3-way matching evaluates storable (`is_storable`) PO-linked lines; service lines and standalone bills remain `Not Applicable`.
- **Unlinked Supplier Payments:** Posting an unlinked outbound payment for a vendor who has *any* posted open bill on `Payment Hold` is blocked until that bill's hold is released.

### Troubleshooting
- **Payment blocked by Payment Hold:** Receive remaining goods on the PO, adjust the bill, or have an **Accounting Manager** click **Release Payment Hold**.
- **WHT Certificate button not visible:** Ensure `zgil_wht_amount > 0` (tax has negative rate or `"WHT"` in its name) and the bill/payment is posted.
