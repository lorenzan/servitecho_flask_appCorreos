(function () {
  var modal = document.getElementById("certModal");
  if (!modal) return;

  var titleEl = document.getElementById("certModalTitle");
  var pagesEl = modal.querySelector("[data-cert-modal-pages]");
  var loadingEl = modal.querySelector("[data-cert-modal-loading]");
  var errorEl = modal.querySelector("[data-cert-modal-error]");
  var lastFocus = null;
  var renderToken = 0;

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
    renderPdf(url, rotation || 0);
  }

  function ensurePdfJs(cb) {
    if (window.pdfjsLib) {
      cb();
      return;
    }
    var script = document.createElement("script");
    script.src = "https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.min.js";
    script.onload = function () {
      if (window.pdfjsLib) {
        window.pdfjsLib.GlobalWorkerOptions.workerSrc =
          "https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.worker.min.js";
      }
      cb();
    };
    script.onerror = function () {
      setBusy(false);
      if (errorEl) errorEl.hidden = false;
    };
    document.head.appendChild(script);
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
          for (var n = 1; n <= maxPages; n++) {
            (function (pageNum) {
              chain = chain.then(function () {
                if (token !== renderToken) return;
                return pdf.getPage(pageNum).then(function (page) {
                  if (token !== renderToken || !pagesEl) return;
                  var base = page.getViewport({ scale: 1, rotation: rot });
                  var targetW = Math.min(pagesEl.clientWidth || 720, 900);
                  var scale = targetW / base.width;
                  var viewport = page.getViewport({ scale: scale, rotation: rot });
                  var canvas = document.createElement("canvas");
                  canvas.className = "cert-modal__canvas";
                  canvas.width = viewport.width;
                  canvas.height = viewport.height;
                  canvas.setAttribute("aria-label", "Page " + pageNum);
                  pagesEl.appendChild(canvas);
                  return page.render({
                    canvasContext: canvas.getContext("2d"),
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
