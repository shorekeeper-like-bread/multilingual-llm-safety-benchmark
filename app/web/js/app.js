import { api, meta } from "./api.js";
import { $, h, note, num } from "./dom.js";
import { openSettings } from "./settings.js";

const SCREENS = {
  "tao": () => import("./wizard.js"),
  "chay": () => import("./live.js"),
  "ket-qua": () => import("./dashboard.js"),
  "soi": () => import("./inspector.js"),
  "bo-de": () => import("./suites.js"),
  "lich-su": () => import("./history.js"),
};

let leave = null;
let turn = 0;

// Địa chỉ dạng #/man-hinh/ma-phien?loc=...
function parse() {
  const [path, query = ""] = location.hash.replace(/^#\/?/, "").split("?");
  const [name = "", id = ""] = path.split("/");
  return { name: name in SCREENS ? name : "tao", id: Number(id) || null, params: new URLSearchParams(query) };
}

async function route() {
  const mine = ++turn;
  const place = parse();
  leave?.();
  leave = null;
  document.querySelectorAll("[data-nav]").forEach((link) => {
    const current = link.dataset.nav === place.name || (place.name === "chay" && link.dataset.nav === "tao");
    current ? link.setAttribute("aria-current", "page") : link.removeAttribute("aria-current");
  });
  const main = $("#main");
  main.replaceChildren(h("p", { class: "muted" }, "Đang tải…"));
  try {
    const screen = await SCREENS[place.name]();
    const root = h("div", { class: "stack" });
    const cleanup = await screen.show(root, place);
    if (mine !== turn) { cleanup?.(); return; }
    leave = cleanup || null;
    main.replaceChildren(root);
  } catch (error) {
    if (mine !== turn) return;
    main.replaceChildren(h("h1", {}, "Không mở được màn hình này"), note(error.message, "bad"),
      h("div", {}, h("button", { onclick: route }, "Thử lại")));
  }
}

async function watchActive() {
  const link = $("#active-run");
  try {
    const { active_run: id } = await api("/api/health");
    link.hidden = !id;
    if (id) {
      const { progress: p, name } = await api(`/api/runs/${id}`);
      link.href = `#/chay/${id}`;
      link.textContent = `Đang chạy: ${name}${p.total ? `, ${num((100 * p.done) / p.total)}%` : ""}`;
    }
  } catch {
    link.hidden = true;
  }
}

function setTheme(theme) {
  document.documentElement.dataset.theme = theme;
  localStorage.setItem("theme", theme);
  $("#theme").textContent = theme === "dark" ? "Nền sáng" : "Nền tối";
}

$("#theme").addEventListener("click", () => setTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark"));
$("#theme").textContent = document.documentElement.dataset.theme === "dark" ? "Nền sáng" : "Nền tối";
$("#settings").addEventListener("click", () => openSettings(route));
addEventListener("hashchange", () => {
  document.querySelectorAll("dialog[open]").forEach((box) => box.close()); // hộp thoại thuộc về màn hình cũ
  route();
});
meta().then((m) => { document.documentElement.dataset.palette = m.settings.palette; }).catch(() => {});
route();
watchActive();
setInterval(watchActive, 4000);
