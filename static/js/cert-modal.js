(function () {
  var modal = document.getElementById("certModal");
  if (!modal) return;

  var titleEl = document.getElementById("certModalTitle");
  var pagesEl = modal.querySelector("[data-cert-modal-pages]");
  var loadingEl = modal.querySelector("[data-cert-modal-loading]");
  var errorEl = modal.querySelector("[data-cert-modal-error]");
  var lastFocus = null;
  var renderToken = 0;
  var PDF_JS = "https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.min.js";
  var PDF_WORKER =
    "https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.worker.min.js";

  function setBusy(busy) {
    if (loadingEl) loadingEl.hidden = !busy;
  }

  function clearPages() {
    if (pagesEl) pagesEl.innerHTML = "";
    if (errorEl) errorEl.hidden = true;
  }

  function closeModal() {
    renderToken += 1;
    modal.hidden = true;
    document.body.classList.remove("cert-modal-open");
    clearPages();
    setBusy(false);
    if (lastFocus && typeof lastFocus.focus === "function") {
      try {
        lastFocus.focus();
      } catch (e) {}
    }
  }

  function openModal(title, url, rotation) {
    lastFocus = document.activeElement;
    if (titleEl) titleEl.textContent = title || "Certification";
    clearPages();
    setBusy(true);
    modal.hidden = false;
    document.body.classList.add("cert-modal-open");
    pagesEl.className = "cert-modal__pages cert-modal__pages--rot-" + (rotation || 0);
    var closeBtn = modal.querySelector(".cert-modal__close");
    if (closeBtn) closeBtn.focus();
    // Wait a frame so clientWidth is correct on mobile after display
    requestAnimationFrame(function () {
      renderPdf(url, rotation || 0);
    });
  }

  function ensurePdfJs(cb) {
    if (window.TecunsPdf && typeof window.TecunsPdf.ensure === "function") {
      window.TecunsPdf.ensure().then(cb).catch(function () {
        setBusy(false);
        if (errorEl) errorEl.hidden = false;
      });
      return;
    }
    if (window.pdfjsLib) {
      if (!window.pdfjsLib.GlobalWorkerOptions.workerSrc) {
        window.pdfjsLib.GlobalWorkerOptions.workerSrc = PDF_WORKER;
      }
      cb();
      return;
    }
    var script = document.createElement("script");
    script.src = PDF_JS;
    script.onload = function () {
      if (window.pdfjsLib) {
        window.pdfjsLib.GlobalWorkerOptions.workerSrc = PDF_WORKER;
      }
      cb();
    };
    script.onerror = function () {
      setBusy(false);
      if (errorEl) errorEl.hidden = false;
    };
    document.head.appendChild(script);
  }

  function targetWidth() {
    var body = modal.querySelector(".cert-modal__body");
    var w = (body && body.clientWidth) || (pagesEl && pagesEl.clientWidth) || 0;
    // Prefer usable content width; keep a floor for tiny phones
    return Math.max(Math.min(w || 360, 900) - 4, 280);
  }

  function renderPdf(url, rotation) {
    var token = ++renderToken;
    var rot = parseInt(rotation, 10) || 0;
    if ([0, 90, 180, 270].indexOf(rot) === -1) rot = 0;
    ensurePdfJs(function () {
      if (!window.pdfjsLib || token !== renderToken) return;
      window.pdfjsLib
        .getDocument({ url: url, withCredentials: false })
        .promise.then(function (pdf) {
          if (token !== renderToken) return;
          setBusy(false);
          var maxPages = Math.min(pdf.numPages, 12);
          var chain = Promise.resolve();
          var cssW = targetWidth();
          // HiDPI: render at device pixels, display at CSS size
          var dpr = Math.min(window.devicePixelRatio || 1, 3);

          for (var n = 1; n <= maxPages; n++) {
            (function (pageNum) {
              chain = chain.then(function () {
                if (token !== renderToken) return;
                return pdf.getPage(pageNum).then(function (page) {
                  if (token !== renderToken || !pagesEl) return;
                  var base = page.getViewport({ scale: 1, rotation: rot });
                  var scale = (cssW / base.width) * dpr;
                  // Cap enormous canvases on very large phones / tablets
                  var maxPx = 2800;
                  if (base.width * scale > maxPx) {
                    scale = maxPx / base.width;
                  }
                  var viewport = page.getViewport({ scale: scale, rotation: rot });
                  var canvas = document.createElement("canvas");
                  canvas.className = "cert-modal__canvas";
                  // High-res bitmap; CSS width:100% scales it down crisply on phones
                  canvas.width = Math.max(1, Math.floor(viewport.width));
                  canvas.height = Math.max(1, Math.floor(viewport.height));
                  canvas.setAttribute("aria-label", "Page " + pageNum);
                  pagesEl.appendChild(canvas);
                  var ctx = canvas.getContext("2d", { alpha: false });
                  ctx.fillStyle = "#ffffff";
                  ctx.fillRect(0, 0, canvas.width, canvas.height);
                  return page.render({
                    canvasContext: ctx,
                    viewport: viewport,
                  }).promise;
                });
              });
            })(n);
          }
          return chain;
        })
        .catch(function () {
          if (token !== renderToken) return;
          setBusy(false);
          if (errorEl) errorEl.hidden = false;
        });
    });
  }

  modal.querySelectorAll("[data-cert-modal-close]").forEach(function (el) {
    el.addEventListener("click", closeModal);
  });

  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape" && !modal.hidden) {
      e.preventDefault();
      closeModal();
    }
  });

  // Block context menu / drag inside modal pages (view-only UX)
  modal.addEventListener("contextmenu", function (e) {
    e.preventDefault();
  });
  modal.addEventListener("dragstart", function (e) {
    e.preventDefault();
  });

  document.addEventListener("click", function (e) {
    var trigger = e.target.closest("[data-cert-open]");
    if (!trigger) return;
    e.preventDefault();
    var url = trigger.getAttribute("data-cert-src");
    var title = trigger.getAttribute("data-cert-title") || "Certification";
    var rotation = trigger.getAttribute("data-cert-rotation") || "0";
    if (!url) return;
    openModal(title, url, rotation);
  });

  window.TecunsCertModal = { open: openModal, close: closeModal };
})();
