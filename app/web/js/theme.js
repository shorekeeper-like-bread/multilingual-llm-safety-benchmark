// Chạy trước khi vẽ trang để không bị chớp nền.
(function () {
  var saved = null;
  try { saved = localStorage.getItem("theme"); } catch (e) { saved = null; }
  var dark = matchMedia("(prefers-color-scheme: dark)").matches;
  document.documentElement.dataset.theme = saved || (dark ? "dark" : "light");
})();
