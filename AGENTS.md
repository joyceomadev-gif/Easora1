# Architecture & Styling Rules

## 1. Separation of Concerns: Theme Module vs. Feature/Portal Modules

- **Theme Module (`zgil_theme`) Responsibility:**
  - The theme's sole purpose is to establish **global themes, design tokens, framework overrides, and system-wide de-branding**.
  - **Do NOT** target or micro-manage specific feature module pages, dashboards, or views directly from the theme module.
  - The theme owns:
    - Design tokens & SCSS primary variables (`$primary`, `$o-brand-odoo`, `$component-active-bg`, `$form-check-input-checked-bg-color`, `$font-family-base`).
    - Global framework layouts (`web.frontend_layout`, `portal.portal_layout`, `web.login_layout`, `web.NavBar`).
    - Base typography (Inter), rounded radiuses, global button classes, and empty-state illustrations (`smiling_face.svg`, `neutral_face.svg`).

- **Feature Modules (`saas_master`, `portal`, `point_of_sale`, custom modules) Responsibility:**
  - Whenever a view, template, dashboard, or portal page is defined in a feature module, it must **inherit the global style** naturally.
  - Use standard semantic HTML and Bootstrap/Odoo classes (`btn btn-primary`, `card`, `border-primary`, `bg-primary`, `text-primary`, `form-check-input`, `badge bg-primary`).
  - **Never** hardcode inline CSS colors (e.g. `style="background-color: #0F6B63;"` or `style="color: #0F6B63;"`) inside feature templates.
  - **Never** inject direct color overrides via JavaScript (e.g. `card.style.borderColor = '#0F6B63'`); use semantic CSS classes (such as `.border-primary` or state classes) instead.
  - This ensures all feature modules automatically adapt to global theme updates without requiring per-module styling patches.

## 2. Verification & Testing Standards
- **No Live Preview**: Never use the live preview tool.
- All testing and UI inspection must be performed strictly via headless Node.js Puppeteer scripts (`scratch/*.js`), capturing screenshots to the conversation artifact directory for review.
