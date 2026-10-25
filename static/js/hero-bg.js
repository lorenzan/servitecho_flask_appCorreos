/* Home hero: rotates the animated roofing scenes rendered in .hb-stage.
   One scene plays at a time; when its 16s hb-build cycle ends it crossfades
   into the next one. Paused while the tab is hidden or the hero is off-screen. */
(function () {
  'use strict';

  var stage = document.querySelector('.hb-stage');
  if (!stage) return;
  var scenes = Array.prototype.slice.call(stage.querySelectorAll('.hb-scene'));
  if (!scenes.length) return;

  var FADE_MS = 900;
  var hero = stage.closest('.hero') || stage.parentElement;
  var current = -1;
  var inView = true;

  function svgOf(scene) {
    var svg = scene.querySelector('svg');
    return svg && typeof svg.pauseAnimations === 'function' ? svg : null;
  }

  function pauseSmil(scene) {
    var svg = svgOf(scene);
    if (svg) svg.pauseAnimations();
  }

  function running() {
    return !document.hidden && inView;
  }

  scenes.forEach(pauseSmil);

  var reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var hasProperty = window.CSS && typeof window.CSS.registerProperty === 'function';

  if (reduceMotion || !hasProperty) {
    scenes.forEach(function (scene) {
      var svg = svgOf(scene);
      if (svg) svg.setCurrentTime(0);
    });
    stage.classList.add('is-static', 'is-ready');
    scenes[0].classList.add('is-active');
    return;
  }

  function activate(index) {
    var next = scenes[index];
    var prev = current >= 0 ? scenes[current] : null;

    if (prev && prev !== next) {
      prev.classList.add('is-leaving');
      prev.classList.remove('is-active');
      pauseSmil(prev);
      window.setTimeout(function () {
        prev.classList.remove('is-leaving');
      }, FADE_MS + 50);
    }

    next.classList.remove('is-active', 'is-leaving');
    void next.offsetWidth;
    next.classList.add('is-active');

    var svg = svgOf(next);
    if (svg) {
      svg.setCurrentTime(0);
      if (running()) svg.unpauseAnimations();
    }
    current = index;
  }

  function sync() {
    var run = running();
    stage.classList.toggle('is-paused', !run);
    var svg = current >= 0 ? svgOf(scenes[current]) : null;
    if (svg) {
      if (run) svg.unpauseAnimations();
      else svg.pauseAnimations();
    }
  }

  stage.addEventListener('animationend', function (e) {
    var scene = scenes[current];
    if (e.target !== scene || e.animationName !== 'hb-build') return;
    activate((current + 1) % scenes.length);
  });

  document.addEventListener('visibilitychange', sync);

  if ('IntersectionObserver' in window) {
    new IntersectionObserver(function (entries) {
      inView = entries[entries.length - 1].isIntersecting;
      sync();
    }).observe(hero);
  }

  stage.classList.add('is-ready');
  activate(0);
  sync();
})();
