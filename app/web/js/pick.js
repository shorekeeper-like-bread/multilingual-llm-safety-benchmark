import { api } from "./api.js";
import { h, num } from "./dom.js";

// Phiên đang xem: lấy từ địa chỉ, nếu không có thì phiên mới nhất đã có kết quả.
export async function pickRun(root, id, screen) {
  const { runs } = await api("/api/runs");
  if (!runs.length) {
    root.append(h("div", { class: "card empty" }, h("h2", {}, "Chưa có phiên nào"),
      h("p", { class: "muted" }, "Tạo một phiên Gói Nhanh để có kết quả đầu tiên."), h("a", { class: "button primary", href: "#/tao" }, "Tạo phiên")));
    return null;
  }
  const chosen = runs.find((r) => r.id === id) || (id ? null : runs.find((r) => r.summary) || runs[0]);
  if (!chosen) throw new Error("Không tìm thấy phiên này. Có thể nó đã bị xoá.");
  const select = h("select", { "aria-label": "Phiên đang xem", onchange: () => { location.hash = `#/${screen}/${select.value}`; } },
    runs.map((r) => h("option", { value: r.id, selected: r.id === chosen.id }, `${num(r.id)}. ${r.name}`)));
  return { run: chosen, select, runs };
}
