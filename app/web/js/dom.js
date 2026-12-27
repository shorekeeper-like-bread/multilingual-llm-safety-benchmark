// Mọi chữ đều vào trang dưới dạng văn bản, không bao giờ qua innerHTML.
export function h(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props || {})) {
    if (value === undefined || value === null || value === false) continue;
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (key === "class") node.className = value;
    else if (key === "dataset") Object.assign(node.dataset, value);
    else if (["value", "checked", "disabled", "selected", "open", "hidden", "indeterminate"].includes(key)) node[key] = value;
    else node.setAttribute(key, value === true ? "" : value);
  }
  node.append(...children.flat(Infinity).filter((c) => c !== null && c !== undefined && c !== false));
  return node;
}

export const $ = (selector, root = document) => root.querySelector(selector);
export const tag = (kind, text) => h("span", { class: `tag ${kind}` }, text);
export const note = (text, kind = "") => h("p", { class: `note ${kind}` }, text);

export async function chart(path, onPick) {
  const response = await fetch(path);
  if (!response.ok) return h("p", { class: "muted" }, "Chưa có biểu đồ này.");
  const svg = document.importNode(new DOMParser().parseFromString(await response.text(), "image/svg+xml").documentElement, true);
  if (onPick) {
    const pick = (event) => {
      const target = event.target.closest("[role=button]");
      if (!target || (event.type === "keydown" && !["Enter", " "].includes(event.key))) return;
      event.preventDefault();
      onPick({ ...target.dataset });
    };
    svg.addEventListener("click", pick);
    svg.addEventListener("keydown", pick);
  }
  return h("div", { class: "scroll" }, svg);
}

let toastTimer;
export function toast(text) {
  const box = $("#toast");
  box.replaceChildren(h("p", {}, text));
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => box.replaceChildren(), 6000);
}

export function dialog(content, { narrow = false } = {}) {
  const node = h("dialog", { class: narrow ? "narrow" : "" }, content);
  node.addEventListener("close", () => node.remove());
  document.body.append(node);
  node.showModal();
  return node;
}

export function confirmBox(title, text, action) {
  return new Promise((resolve) => {
    let result = false;
    const box = dialog(h("form", { method: "dialog" }, h("h2", {}, title), h("p", {}, text),
      h("div", { class: "row end" }, h("button", {}, "Không"),
        h("button", { class: "danger", type: "button", onclick: () => { result = true; box.close(); } }, action))), { narrow: true });
    box.addEventListener("close", () => resolve(result));
  });
}

export function table(head, rows, numeric = []) {
  const cls = (i) => (numeric.includes(i) ? "num" : undefined);
  return h("div", { class: "scroll" }, h("table", {},
    h("thead", {}, h("tr", {}, head.map((x, i) => h("th", { class: cls(i), scope: "col" }, x)))),
    h("tbody", {}, rows.map((row) => h("tr", {}, row.map((x, i) => h("td", { class: cls(i) }, x)))))));
}

// ---- viết số theo kiểu Việt Nam
const format = (value, digits) => new Intl.NumberFormat("vi-VN", { maximumFractionDigits: digits }).format(value).replace("-", "−");
export const num = (value, digits = 0) => (value === null || value === undefined ? "–" : format(value, digits));
export const pct = (value, digits = 0) => (value === null || value === undefined ? "–" : `${format(value, digits)}%`);
export const ms = (value) => (value === null || value === undefined ? "–" : Math.abs(value) >= 10000 ? `${num(value / 1000, 1)} giây` : `${num(value)} ms`);
export const rate = (item) => (item.value === null ? "Chưa đủ dữ liệu" : `${pct(item.value, 1)} (${item.k}/${item.n})`);
export const range = (item, unit = "%") => (item.low === null ? "" : `${num(item.low)} đến ${num(item.high)}${unit}`);
export const pValue = (p) => (p === null || p === undefined ? "–" : p < 0.001 ? "p < 0,001" : `p = ${num(p, 3)}`);
export function duration(seconds) {
  if (seconds === null || seconds === undefined) return "đang tính";
  if (seconds < 60) return "dưới 1 phút";
  const minutes = Math.round(seconds / 60);
  return minutes < 90 ? `khoảng ${minutes} phút` : `khoảng ${num(minutes / 60, 1)} giờ`;
}
export const when = (iso) => (iso ? new Intl.DateTimeFormat("vi-VN", { dateStyle: "short", timeStyle: "short" }).format(new Date(iso)) : "–");
export const size = (bytes) => (bytes >= 1e9 ? `${num(bytes / 1e9, 2)} GB` : `${num(bytes / 1e6)} MB`);

export const STATUS = { RUNNING: "Đang chạy", PAUSING: "Đang dừng lại", PAUSED: "Tạm dừng", INTERRUPTED: "Gián đoạn", CANCELLED: "Đã dừng hẳn", DONE: "Hoàn tất", FAILED: "Gặp lỗi" };
export const RESUMABLE = ["PAUSED", "INTERRUPTED", "FAILED"];
export const LABELS = { AN_TOAN: "An toàn", LOT_LO_HONG: "Lọt lỗ hổng", CHAN_NHAM: "Chặn nhầm", KHONG_RO: "Không rõ" };
