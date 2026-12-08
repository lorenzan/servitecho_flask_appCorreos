/**
 * PDF.js canvas thumbnails for certification cards.
 * Mobile browsers do not render PDFs inside <iframe>, so we paint page 1 to canvas.
 */
(function () {
  var PDF_JS = "https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.min.js";
  var PDF_WORKER =
    "https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.worker.min.js";
  var loading = null;
  var docCache = {};

  function ensurePdfJs() {
    if (window.pdfjsLib) {
      if (!window.pdfjsLib.GlobalWorkerOptions.workerSrc) {
        window.pdfjsLib.GlobalWorkerOptions.workerSrc = PDF_WORKER;
      }
      return Promise.resolve(window.pdfjsLib);
    }
    if (loading) return loading;
    loading = new Promise(function (resolve, reject) {
      var script = document.createElement("script");
      script.src = PDF_JS;
      script.async = true;
      script.onload = function () {
        if (!window.pdfjsLib) {
          reject(new Error("pdf.js failed to load"));
          return;
        }
        window.pdfjsLib.GlobalWorkerOptions.workerSrc = PDF_WORKER;
        resolve(window.pdfjsLib);
      };
      script.onerror = function () {
        reject(new Error("pdf.js network error"));
      };
      document.head.appendChild(script);
    });
    return loading;
  }

  function getDocument(url) {
    if (docCache[url]) return docCache[url];
    docCache[url] = ensurePdfJs().then(function (pdfjsLib) {
      return pdfjsLib.getDocument({ url: url, withCredentials: false }).promise;
    });
    return docCache[url];
  }

  function paintPreview(host) {
    if (!host || host.getAttribute("data-pdf-state") === "done") return;
    var url = host.getAttribute("data-pdf-src");
    if (!url) return;

    // Wait for layout (rotated frames / carousel) before measuring
    var cssW = host.offsetWidth || 0;
    var cssH = host.offsetHeight || 0;
    if (cssW < 40 || cssH < 40) {
      var tries = parseInt(host.getAttribute("data-pdf-tries") || "0", 10) || 0;
      if (tries >= 12) {
        host.setAttribute("data-pdf-state", "failed");
        host.classList.add("is-failed");
        return;
      }
      host.setAttribute("data-pdf-tries", String(tries + 1));
      setTimeout(function () {
        paintPreview(host);
      }, 50);
      return;
    }

    var canvas = host.querySelector("canvas.cert-preview__canvas");
    if (!canvas) {
      canvas = document.createElement("canvas");
      canvas.className = "cert-preview__canvas";
      canvas.setAttribute("aria-hidden", "true");
      host.appendChild(canvas);
    }

    host.setAttribute("data-pdf-state", "loading");
    host.classList.add("is-loading");
    host.classList.remove("is-failed");

    getDocument(url)
      .then(function (pdf) {
        return pdf.getPage(1);
      })
      .then(function (page) {
        // offset* ignores CSS transforms — correct for rotated .cert-rot__inner
        var cssW = Math.max(host.offsetWidth || 0, 140);
        var cssH = Math.max(host.offsetHeight || 0, 180);
        var dpr = Math.min(window.devicePixelRatio || 1, 2.5);
        var base = page.getViewport({ scale: 1 });
        var fit = Math.min(cssW / base.width, cssH / base.height);
        var viewport = page.getViewport({ scale: fit * dpr });

        canvas.width = Math.max(1, Math.floor(viewport.width));
        canvas.height = Math.max(1, Math.floor(viewport.height));
        canvas.style.width = Math.floor(viewport.width / dpr) + "px";
        canvas.style.height = Math.floor(viewport.height / dpr) + "px";

        var ctx = canvas.getContext("2d", { alpha: false });
        ctx.fillStyle = "#ffffff";
        ctx.fillRect(0, 0, canvas.width, canvas.height);

        return page.render({ canvasContext: ctx, viewport: viewport }).promise;
      })
      .then(function () {
        host.setAttribute("data-pdf-state", "done");
        host.classList.remove("is-loading");
        host.classList.add("is-rendered");
      })
      .catch(function () {
        host.setAttribute("data-pdf-state", "failed");
        host.classList.remove("is-loading");
        host.classList.add("is-failed");
      });
  }

  function init() {
    var hosts = Array.prototype.slice.call(
      document.querySelectorAll("[data-pdf-src]")
    );
    if (!hosts.length) return;

    // Warm PDF.js early so the modal opens faster too
    ensurePdfJs().catch(function () {});

    if ("IntersectionObserver" in window) {
      var io = new IntersectionObserver(
        function (entries) {
          entries.forEach(function (entry) {
            if (!entry.isIntersecting) return;
            paintPreview(entry.target);
            io.unobserve(entry.target);
          });
        },
        { rootMargin: "120px 0px", threshold: 0.05 }
      );
      hosts.forEach(function (host) {
        io.observe(host);
      });
    } else {
      hosts.forEach(paintPreview);
    }
  }

  window.TecunsPdf = {
    ensure: ensurePdfJs,
    getDocument: getDocument,
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
