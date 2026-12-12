(function () {
  if (!Object.hasOwn(HTMLElement.prototype, "popover")) {
    const polyfill = document.createElement("script");
    polyfill.src = "https://unpkg.com/@oddbird/popover-polyfill@0.7.0/dist/popover.min.js";
    polyfill.defer = true;
    document.head.appendChild(polyfill);
  }

  const header = document.querySelector(".site-header");
  const inner = header ? header.querySelector(".header-inner") : null;
  const menu = document.getElementById("site-menu");

  if (!header || !inner || !menu) {
    return;
  }

  let lastCollapsedWidth = 0;

  function syncNavLayout() {
    const isCurrentlyWide = header.classList.contains("is-wide");
    const currentWidth = header.clientWidth;

    if (!isCurrentlyWide && currentWidth <= lastCollapsedWidth) {
      return;
    }

    const wasOpen = menu.hasAttribute("popover") && menu.matches(":popover-open");
    header.classList.add("is-measuring");
    menu.removeAttribute("popover");
    header.classList.add("is-wide");

    const fitsInline = inner.scrollWidth <= inner.clientWidth + 1;

    if (fitsInline) {
      lastCollapsedWidth = 0;
    } else {
      header.classList.remove("is-wide");
      menu.setAttribute("popover", "auto");
      lastCollapsedWidth = currentWidth;
      if (wasOpen && typeof menu.showPopover === "function") {
        try {
          menu.showPopover();
        } catch (_err) {
          // Ignore if popover API is still initializing
        }
      }
    }

    requestAnimationFrame(function () {
      header.classList.remove("is-measuring");
    });
  }

  if (typeof ResizeObserver === "function") {
    const observer = new ResizeObserver(syncNavLayout);
    observer.observe(header);
    observer.observe(menu);
  } else {
    window.addEventListener("resize", syncNavLayout);
  }

  if (document.fonts && document.fonts.ready) {
    document.fonts.ready.then(syncNavLayout);
  }

  syncNavLayout();
})();
