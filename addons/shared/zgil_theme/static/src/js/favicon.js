/** @odoo-module **/

const ZGIL_FAVICON_SVG = "/zgil_theme/static/src/img/zgil-mark.svg";

function enforceZgilFavicon() {
    const existingIcons = document.querySelectorAll("link[rel*='icon']");
    let hasZgil = false;

    existingIcons.forEach((el) => {
        const href = el.getAttribute("href") || "";
        if (!href.includes("zgil")) {
            el.setAttribute("type", "image/svg+xml");
            el.setAttribute("href", ZGIL_FAVICON_SVG);
        }
        hasZgil = true;
    });

    if (!hasZgil) {
        const link = document.createElement("link");
        link.rel = "shortcut icon";
        link.type = "image/svg+xml";
        link.href = ZGIL_FAVICON_SVG;
        document.head.appendChild(link);
    }
}

function updateBrandedTitle() {
    if (document.title && document.title.includes("Odoo")) {
        document.title = document.title.replace(/\bOdoo\b/g, "Easorar");
    }
}

if (typeof document !== "undefined" && document.head) {
    enforceZgilFavicon();
    updateBrandedTitle();

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", () => {
            enforceZgilFavicon();
            updateBrandedTitle();
        });
    }

    // Guard against any dynamic framework changes during loading or routing
    const observer = new MutationObserver(() => {
        const icons = document.querySelectorAll("link[rel*='icon']");
        icons.forEach((el) => {
            const href = el.getAttribute("href") || "";
            if (href && !href.includes("zgil")) {
                el.setAttribute("type", "image/svg+xml");
                el.setAttribute("href", ZGIL_FAVICON_SVG);
            }
        });
        updateBrandedTitle();
    });

    observer.observe(document.head, {
        childList: true,
        subtree: true,
        attributes: true,
        attributeFilter: ["href", "rel"],
    });

    const titleElement = document.querySelector("title");
    if (titleElement) {
        new MutationObserver(updateBrandedTitle).observe(titleElement, {
            characterData: true,
            childList: true,
            subtree: true,
        });
    }
}
