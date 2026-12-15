# Easorar Theme (`zgil_theme`) — End-User Guide

## 1. Overview
`zgil_theme` provides the unified **Easorar** visual identity across the backend, customer portal, login screen, database manager, PDF reports, email buttons, and Point of Sale receipts. It replaces the default vendor branding with the Easorar teal palette (`#0F6B63` primary, `#E4F1EF` mint), `Inter` typography, a custom Home app launcher (`zgil_home`), and a left vertical sidebar.

> **Scope:** This guide covers only the custom features added or changed by this module. For standard features and out-of-the-box options that this module does not change, use the vendor's official user documentation with the built-in help in the application.

---

## 2. User Roles & Permissions
No custom security groups are required:
- **All Internal Users (`base.group_user`):** Use the Easorar Home launcher, vertical sidebar, `/easorar` routes, and branded PDF/POS outputs.
- **Portal Users (`base.group_portal`):** See the branded portal header, custom SVG portal cards, and *Powered by Easorar* footer.
- **System Administrators (`base.group_system`):** Configure `zgil_theme.app_icons` and Company logo / email button colors.

---

## 3. Prerequisites & Configuration (Do This First)

### 3.1 Standard Easorar Master Data
1. **Company (`Settings → General Settings → Companies`):** Confirm your active company name, address, and custom logo (if overriding the default Easorar logo).
2. **Users (`Settings → Users & Companies → Users`):** Ensure internal users are created (`share=False`); `zgil_theme` sets their default home action to `zgil_theme.action_zgil_home` on install.

### 3.2 Theme Configuration
1. **App Icons (`Settings → Technical → Parameters → System Parameters`):**
   - *Role: System Admin* — Confirm `zgil_theme.app_icons` is `True` to enable Easorar 24px SVG glyphs and `tile-128` app icons.
2. **Email Template Button Colors (`Settings → General Settings → Companies → Email Templates`):**
   - **Button Text** defaults to `#FFFFFF` and **Button Color** defaults to `#0F6B63`.

---

## 4. Menu & Route Reference
| Menu Path / URL | What It Does |
|---|---|
| `/easorar/home` | Default landing page (`zgil_home`) with greeting, real-time module search, and app card grid. |
| `/easorar/<subpath>` | Branded backend URLs (legacy default backend URLs automatically `301` redirect here). |
| `/web/login` | Branded login screen (`zg-auth`, Easorar mark, *Powered by Jetsoft* footer). |
| `/web/database/manager` | Branded Database Manager (`zg-dbm`, Easorar logo/title, `/easorar?db=` links). |
| `/my/home` | Branded Customer Portal with custom SVG cards and *Powered by Easorar* footer. |

---

## 5. Step-by-Step Workflows

### 5.1 Launching & Searching Apps (`*Role: Any Internal User*`)
1. Log in at `/web/login`.
   - **Expect:** You land on `/easorar/home` with a time-of-day greeting (`Good Morning / Afternoon / Evening, <FirstName>`) and the app card grid.
2. Type an app name (e.g., `Invoicing` or `Inventory`) into the search box and press `Enter` or click the card.
   - **Expect:** The grid filters live as you type; opening the app displays the left vertical sidebar with submenus opening to the right.
3. Click **Home** in the top-left of any screen (or press `H`).
   - **Expect:** You return immediately to `/easorar/home`.

### 5.2 Verifying Branded Outputs (`*Role: System Admin / Sales / POS User*`)
1. Print any standard PDF (e.g., Invoice or Quotation) using Standard/Striped/Boxed/Bold external layout.
   - **Expect:** Header displays your custom company logo, or the Easorar logo if `uses_default_logo` is active; portal/global footers display *Powered by Easorar*.
2. Print a POS receipt.
   - **Expect:** Receipt header uses your company/Easorar logo instead of the default vendor logo, and the default vendor footer is replaced.

---

## 6. Known Limits & Troubleshooting

### Known Limits
- **Browser Asset Cache:** After upgrading `zgil_theme` SCSS/JS files, users may need a hard refresh (`Ctrl+Shift+R`) or clearing `web.assets_%` attachments if old styles persist.
- **Database Manager Footer:** Only the login page (`/web/login`) shows *Powered by Jetsoft*; portal and global frontend footers show *Powered by Easorar*.

### Troubleshooting
- **Legacy default icons still appear in the app grid:** Check `Settings → Technical → Parameters → System Parameters` for `zgil_theme.app_icons = True`, then refresh the browser.
- **Users land on Discuss instead of Home:** Open `Settings → Users & Companies → Users`, check **Home Action** (`action_id`), and set it to `Home` (`zgil_theme.action_zgil_home`).
