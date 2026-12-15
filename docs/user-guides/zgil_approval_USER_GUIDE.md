# ZGIL Unified Approval Engine (`zgil_approval`) — End-User Guide

## 1. Overview
`zgil_approval` enforces Segregation-of-Duties (SoD) multi-tier approvals across **Payments**, **Purchase Requests**, **Internal Stock Transfers**, and **Inventory Adjustments**, and provides a centralized read-only **Authorization History** audit log.

> **Scope:** This guide covers only the custom features added or changed by this module. For standard features and out-of-the-box options that this module does not change, use the vendor's official user documentation with the built-in help in the application.

---

## 2. User Roles & Permissions
| Role / Group (`Approvals (SoD)`) | Key Capabilities |
|---|---|
| **Internal Transfer Approver** (`group_internal_transfer_approver`) | Review and approve/reject internal stock transfers (`stock.picking`). |
| **Inventory Adjustment Approver** (`group_inventory_adjustment_approver`) | Review and approve/reject inventory adjustments (`stock.quant`). |
| **Payment Approver** (`group_payment_approver`) | Review and approve/reject vendor/customer payments (`account.payment`). |
| **Requisition Approver** (`group_requisition_approver`) | Review and approve/reject purchase requisitions (`purchase.request`). |
| **Approval Manager** (`group_approval_manager`) | Includes all 4 approver groups above, plus full CRUD on **Tier Definitions** and access to **Settings → Approvals**. |
| **All Internal Users** (`base.group_user`) | Submit records for approval and view **Approvals → Authorization History**. |

---

## 3. Prerequisites & Configuration (Do This First)

### 3.1 Standard Easorar Master Data
1. **Users (`Settings → Users & Companies → Users`):** Create separate user accounts for preparers vs. approvers (Segregation of Duties) and assign the appropriate `Approvals (SoD)` group.
2. **Products & Journals:** Ensure products have `Cost` (`standard_price`) for inventory adjustment value checks, and Bank/Cash journals exist for payments.

### 3.2 Module Configuration
1. **Tier Definitions (`Approvals → Tier Definitions`):**
   - *(Approval Manager)* Create active `tier.definition` rules for `account.payment`, `purchase.request`, `stock.picking`, `stock.quant`, or `account.move`. (An inactive sample rule `Manual Journal Entry Approval (GL-03 Sample)` is provided.)
2. **Inventory Adjustment Threshold (`Settings → Approvals`):**
   - *(Approval Manager)* Set **Inventory Adjustment Approval Threshold** (`zgil_approval.inventory_adjustment_threshold`). Adjustments below `|diff_qty| * standard_price` skip tier approval; adjustments at or above it require approval.

---

## 4. Menu & Route Reference
| Menu Path | What It Does |
|---|---|
| `Approvals → Authorization History` | Read-only audit log of all tier reviews (filterable by `Approved`, `Rejected`, `Pending`, `Waiting`; groupable by Model, Reviewer, Status, Date). |
| `Approvals → Tier Definitions` | *(Approval Manager)* Configure approval rules, domains, and reviewer groups. |
| `Settings → Approvals` | *(Approval Manager)* Configure `Inventory Adjustment Approval Threshold`. |

---

## 5. Step-by-Step Workflows

### 5.1 Approving Payments, Purchase Requests, and Internal Transfers (`*Role: Preparer → Assigned Approver*`)
1. *(Preparer)* Create a Payment (`account.payment`), Purchase Request (`purchase.request` in `To Approve`), or Internal Transfer (`stock.picking` with `Operation Type = Internal`), and click **Request Validation**.
   - **Expect:** A tier review banner appears (`Validation Status: Waiting`), and **Confirm / Approve / Validate** is blocked until approved.
   - *(Note: Receipts and Delivery Orders are not gated by `zgil_approval`—only `Internal` transfers are.)*
2. *(Approver)* Open the record (or find it in `Approvals → Authorization History`) and click **Approve**.
   - **Expect:** `Validation Status` changes to `Validated`, and the preparer can now **Post / Approve / Validate** the record.

### 5.2 Inventory Adjustments & Tamper Protection (`*Role: Warehouse User → Inventory Adjustment Approver*`)
1. *(Warehouse User)* Enter a counted quantity in `Inventory → Operations → Physical Inventory` where `|diff_qty| * standard_price >= threshold`, then click **Request Validation**.
   - **Expect:** **Apply** is blocked until approved.
2. *(Inventory Adjustment Approver)* Click **Approve**.
   - **Expect:** `zgil_approved_diff_value` and `zgil_approved_qty` are snapshotted. Clicking **Apply** succeeds.
3. If someone edits the counted quantity or cost after approval (`diff > 1e-4`):
   - **Expect:** Clicking **Apply** raises a `ValidationError`, clears existing reviews, resets the snapshot, and forces re-approval.

---

## 6. Known Limits & Troubleshooting

### Known Limits
- **Internal Transfers Only:** `stock.picking` tier validation only triggers for `picking_type_code == 'internal'`.
- **Snapshot Tamper Lock:** Any quantity/value change on an approved `stock.quant` invalidates the approval automatically.

### Troubleshooting
- **Action blocked with "Validation required":** Click **Request Validation** and have the assigned Approver approve the tier banner before retrying.
- **Inventory adjustment requires re-approval:** The counted quantity or product cost changed after approval; click **Request Validation** again.
