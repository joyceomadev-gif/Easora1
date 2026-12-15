# ZGIL Fixed Asset Controls (`zgil_asset_ext`) — End-User Guide

## 1. Overview
`zgil_asset_ext` adds physical location and custodian tracking with an auditable **Transfer History** on fixed assets, plus a **Physical Asset Verification** tick-list workflow for periodic asset counts.

> **Scope:** This guide covers only the custom features added or changed by this module. For standard features and out-of-the-box options that this module does not change, use the vendor's official user documentation with the built-in help in the application.

---

## 2. User Roles & Permissions
| Role / Group | Key Capabilities |
|---|---|
| **Accountant** (`account.group_account_user`) | View/update asset locations and transfer logs; create, populate, and complete **Asset Verification** counts (cannot delete verification records). |
| **Accounting Manager** (`account.group_account_manager`) | Full Accountant capabilities plus standard asset management. |

*(Multi-company rules isolate all transfer logs and verification records by `company_id`.)*

---

## 3. Prerequisites & Configuration (Do This First)

### 3.1 Standard Easorar Master Data
1. **Company (`Settings → General Settings → Companies`):** Confirm your active company and currency.
2. **Users (`Settings → Users & Companies → Users`):** Assign asset accountants to `Accounting → Accountant` (`account.group_account_user`).
3. **Asset Categories & Fixed Assets (`Accounting → Configuration → Asset Types` & `Accounting → Accounting → Assets`):** Create asset types and confirm/validate at least one fixed asset so its status is `Running` (`open`).

---

## 4. Menu & Route Reference
| Menu Path | What It Does |
|---|---|
| `Accounting → Accounting → Assets` | Manage fixed assets and view/update the **Location & Transfers (FA-10)** tab. |
| `Accounting → Accounting → Asset Verification (FA-13)` | Create, populate, and complete periodic physical asset verification counts. |

---

## 5. Step-by-Step Workflows

### 5.1 Recording Asset Location & Custodian (`*Role: Accountant*`)
1. Open `Accounting → Accounting → Assets` and select an asset.
2. Open the **Location & Transfers (FA-10)** tab.
3. Enter or review **Physical Location** (`zgil_location`) and **Department / Custodian** (`zgil_department`), then save.
   - **Expect:** Changes are tracked in the chatter. When transfers are recorded via `action_transfer`, a read-only row is appended to **Transfer History (FA-10)** showing `Transfer Date`, `From Location`, `To Location`, `From/To Department`, `Transferred By`, and `Notes`.

### 5.2 Physical Asset Verification Count (`*Role: Accountant*`)
1. Open `Accounting → Accounting → Asset Verification (FA-13)` and click **New**.
2. Enter **Reference** (e.g., `Q4 2026 Asset Count`) and **Verification Date**.
3. Click **Populate Open Assets**.
   - **Expect:** All `Running` (`open`) assets in the current company that are not yet on the sheet are added as lines with their **Expected Location** pre-filled.
4. For each asset line during the physical count:
   - Tick **Physically Verified** if present.
   - Select **Condition** (`Good`, `Fair`, `Damaged`, or `Missing`) and enter **Notes** if applicable.
5. Click **Complete Verification**.
   - **Expect:** Status changes from `In Progress` (`draft`) to `Completed` (`done`).

---

## 6. Known Limits & Troubleshooting

### Known Limits
- **Transfer History Logging:** Editing `Physical Location` directly on the asset form tracks the field in chatter; creating a structured row in `Transfer History (FA-10)` uses the model's `action_transfer()` helper (there is no separate "Transfer Asset" wizard button in the UI).
- **No Unlink on Verifications:** Accountants cannot delete verification records once created.

### Troubleshooting
- **"Populate Open Assets" adds 0 lines:** Verify your assets under `Accounting → Accounting → Assets` belong to the active company and are in `Running` (`open`) state (not `Draft` or `Closed`).
- **Cannot click "Populate Open Assets":** The verification record is already in `Completed` (`done`) state. Create a new verification record for the next count.
