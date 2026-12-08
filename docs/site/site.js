(function () {
  var toggle = document.querySelector('[data-menu-toggle]');
  var sidebar = document.querySelector('.sidebar');
  if (toggle && sidebar) {
    toggle.addEventListener('click', function () {
      var open = sidebar.classList.toggle('is-open');
      toggle.setAttribute('aria-expanded', String(open));
    });
  }

  document.querySelectorAll('[data-print]').forEach(function (button) {
    button.addEventListener('click', function () {
      window.print();
    });
  });

  document.querySelectorAll('a[href^="http"]').forEach(function (link) {
    if (link.hostname !== window.location.hostname) {
      link.setAttribute('target', '_blank');
      link.setAttribute('rel', 'noopener noreferrer');
    }
  });
})();

// «Назад до списку»: якщо прийшли зі сторінки цього ж сайту — повертаємося туди
// (зі збереженою позицією прокрутки), інакше йдемо на сторінку спринту.
document.querySelectorAll('[data-back]').forEach(function (link) {
  link.addEventListener('click', function (event) {
    try {
      var ref = document.referrer ? new URL(document.referrer) : null;
      if (ref && ref.origin === window.location.origin && !/\/p\/s\d-\d+\.html$/.test(ref.pathname) && window.history.length > 1) {
        event.preventDefault();
        window.history.back();
      }
    } catch (e) { /* звичайний перехід за href */ }
  });
});
