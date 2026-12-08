(function () {
  function initCarousel(root) {
    var cards = Array.prototype.slice.call(root.querySelectorAll(".certs-carousel__card"));
    var dots = Array.prototype.slice.call(root.querySelectorAll(".certs-carousel__dot"));
    var prevBtn = root.querySelector("[data-certs-prev]");
    var nextBtn = root.querySelector("[data-certs-next]");
    if (!cards.length) return;

    var startAttr = parseInt(root.getAttribute("data-start-index") || "0", 10);
    var index = isNaN(startAttr) ? 0 : startAttr;
    var total = cards.length;
    if (index < 0 || index >= total) index = 0;
    var touchStartX = null;

    function normalize(i) {
      return ((i % total) + total) % total;
    }

    function relativePos(i, current) {
      var d = i - current;
      if (d > total / 2) d -= total;
      if (d < -total / 2) d += total;
      return d;
    }

    function render() {
      cards.forEach(function (card, i) {
        card.classList.remove(
          "is-center",
          "is-left",
          "is-right",
          "is-far-left",
          "is-far-right"
        );
        var d = relativePos(i, index);
        if (d === 0) card.classList.add("is-center");
        else if (d === -1) card.classList.add("is-left");
        else if (d === 1) card.classList.add("is-right");
        else if (d < 0) card.classList.add("is-far-left");
        else card.classList.add("is-far-right");
        card.setAttribute("aria-hidden", d === 0 ? "false" : "true");
      });
      dots.forEach(function (dot, i) {
        var on = i === index;
        dot.classList.toggle("is-active", on);
        dot.setAttribute("aria-selected", on ? "true" : "false");
      });
    }

    function goTo(i) {
      index = normalize(i);
      render();
    }

    function next() {
      goTo(index + 1);
    }

    function prev() {
      goTo(index - 1);
    }

    if (prevBtn) prevBtn.addEventListener("click", prev);
    if (nextBtn) nextBtn.addEventListener("click", next);

    dots.forEach(function (dot) {
      dot.addEventListener("click", function () {
        goTo(parseInt(dot.getAttribute("data-goto"), 10) || 0);
      });
    });

    cards.forEach(function (card) {
      card.addEventListener("click", function (e) {
        if (!card.classList.contains("is-center")) {
          e.preventDefault();
          e.stopPropagation();
          goTo(parseInt(card.getAttribute("data-index"), 10) || 0);
          return;
        }
        // Center card: let cert-modal.js handle [data-cert-open]
      });

      card.addEventListener("keydown", function (e) {
        if (e.key !== "Enter" && e.key !== " ") return;
        if (!card.classList.contains("is-center")) {
          e.preventDefault();
          goTo(parseInt(card.getAttribute("data-index"), 10) || 0);
          return;
        }
        e.preventDefault();
        if (window.TecunsCertModal && typeof window.TecunsCertModal.open === "function") {
          window.TecunsCertModal.open(
            card.getAttribute("data-cert-title") || "Certification",
            card.getAttribute("data-cert-src"),
            card.getAttribute("data-cert-rotation") || "0"
          );
        }
      });
    });

    root.addEventListener(
      "keydown",
      function (e) {
        if (e.key === "ArrowRight") {
          e.preventDefault();
          next();
        } else if (e.key === "ArrowLeft") {
          e.preventDefault();
          prev();
        }
      },
      true
    );

    root.addEventListener(
      "touchstart",
      function (e) {
        if (!e.changedTouches || !e.changedTouches.length) return;
        touchStartX = e.changedTouches[0].clientX;
      },
      { passive: true }
    );

    root.addEventListener(
      "touchend",
      function (e) {
        if (touchStartX == null || !e.changedTouches || !e.changedTouches.length) return;
        var dx = e.changedTouches[0].clientX - touchStartX;
        touchStartX = null;
        if (Math.abs(dx) < 40) return;
        if (dx < 0) next();
        else prev();
      },
      { passive: true }
    );

    root.setAttribute("tabindex", "0");
    render();
  }

  document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll("[data-certs-carousel]").forEach(initCarousel);
  });
})();
