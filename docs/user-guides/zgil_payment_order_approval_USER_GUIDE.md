# ZGIL Payment Order Approval (`zgil_payment_order_approval`) — End-User Guide

## 1. Overview
`zgil_payment_order_approval` integrates OCA multi-tier approval (`tier.validation`) onto batch **Payment Orders** (`account.payment.order`). It blocks confirming a draft payment order or generating payment files until all required approvals are completed.

> **Scope:** This guide covers only the custom features added or changed by this module. For standard features and out-of-the-box options that this module does not change, use the vendor's official user documentation with the built-in help in the application.

---

## 2. User Roles & Permissions
| Role / Group | Key Capabilities |
|---|---|
| **Accountant** (`account.group_account_user`) | Create draft Payment Orders and click **Request Validation**. |
| **Payment Approver / Approval Manager** (`zgil_approval.group_payment_approver`, `zgil_approval.group_approval_manager`) | Approve or reject Payment Orders in the tier validation banner. |

---

## 3. Prerequisites & Configuration (Do This First)

### 3.1 Standard Easorar Master Data
1. **Company & Journals (`Accounting → Configuration → Journals`):** Configure Bank journals and payment methods (`Inbound`/`Outbound`) used by `account_payment_order`.
2. **Vendors / Customers & Open Bills:** Ensure partner bank accounts and open posted bills/invoices exist to include in payment orders.

### 3.2 Approval Rule Setup
1. *(Approval Manager)* Open `Approvals → Tier Definitions → New`.
2. Select Model **Payment Order** (`account.payment.order`), set any domain/amount condition, and assign a reviewer group (e.g., **Payment Approver**).

---

## 4. Menu & Route Reference
| Menu Path | What It Does |
|---|---|
| `Accounting → Vendors / Customers → Payment Orders` | Create, validate, confirm, and generate batch payment orders. |
| `Approvals → Tier Definitions` | *(Approval Manager)* Configure tier approval rules for `account.payment.order`. |
| `Approvals → Authorization History` | View read-only history of all payment order approvals and rejections. |

---

## 5. Step-by-Step Workflows

### 5.1 Submitting & Approving a Payment Order (`*Role: Accountant → Payment Approver*`)
1. *(Accountant)* Open `Accounting → Vendors → Payment Orders → New`, select payment mode and add vendor bill lines.
2. Click **Request Validation** in the tier validation banner.
   - **Expect:** Status stays `Draft` and a pending review is created for the configured **Payment Approver** (`Validation Status: Waiting`).
3. *(Payment Approver)* Open the Payment Order and click **Validate / Approve** in the tier banner.
   - **Expect:** `Validation Status` changes to `Validated`.
4. *(Accountant)* Click **Confirm** (`draft2open`) and **Generate Payment File** (`open2generated`).
   - **Expect:** Payment order moves to `Open` / `Generated` without errors.

---

## 6. Known Limits & Troubleshooting

### Known Limits
- **Requires Active Tier Definition:** If no active `tier.definition` exists for `account.payment.order`, payment orders confirm without tier approval.

### Troubleshooting
- **Cannot confirm or generate payment file (`ValidationError`):** Check the tier validation banner at the top of the Payment Order form; all required reviewers must click **Approve** first.
- **No "Request Validation" button appears:** Confirm an active `tier.definition` exists for `account.payment.order` and matches the payment order's domain.
