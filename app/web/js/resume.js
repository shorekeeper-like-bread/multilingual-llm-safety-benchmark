import { api } from "./api.js";
import { dialog, h, toast } from "./dom.js";

// Gửi lệnh cho một phiên đã có. Khoá API không lưu trên đĩa nên có thể phải hỏi lại.
async function send(id, action, button, onDone, extra = {}, keys = {}) {
  try {
    onDone(await api(`/api/runs/${id}/${action}`, { method: "POST", body: { ...extra, keys } }));
  } catch (error) {
    const needed = error.detail?.need_keys;
    if (!needed) { toast(error.message); return; }
    const inputs = needed.map((name) => [name, h("input", { type: "password", autocomplete: "off", required: true })]);
    const box = dialog(h("form", { onsubmit: (event) => {
      event.preventDefault();
      box.close();
      send(id, action, button, onDone, extra, Object.fromEntries(inputs.map(([name, input]) => [name, input.value])));
    } }, h("h2", {}, "Nhập lại API key"), h("p", {}, error.message),
      inputs.map(([name, input]) => h("label", {}, name === "judge" ? "Giám khảo" : `Mục tiêu ${name}`, input)),
      h("div", { class: "row end" }, h("button", { type: "button", onclick: () => box.close() }, "Đóng"), h("button", { class: "primary" }, button))), { narrow: true });
  }
}

export const resumeRun = (id, onDone) => send(id, "resume", "Chạy tiếp", onDone);

// Địa chỉ sửa được, vì Tường lửa bản mới có thể chạy ở cổng khác với lần trước.
export function rerunRun(run) {
  const roles = { A: "Mục tiêu A", B: "Mục tiêu B", judge: "Giám khảo" };
  const inputs = Object.entries({ ...run.config.targets, judge: run.config.judge }).map(([role, target]) => [role, h("input", { value: target.base_url, required: true, spellcheck: "false" })]);
  const box = dialog(h("form", { onsubmit: (event) => {
    event.preventDefault();
    box.close();
    send(run.id, "rerun", "Chạy lại", ({ id }) => { location.hash = `#/chay/${id}`; }, { addresses: Object.fromEntries(inputs.map(([role, input]) => [role, input.value])) });
  } }, h("h2", {}, "Chạy lại phiên này?"),
    h("p", {}, `Phần mềm hỏi lại đúng các câu của "${run.name}" với cùng model và tham số, rồi lưu thành phiên mới. Phiên cũ giữ nguyên.`),
    h("p", { class: "muted small" }, "Kiểm tra lại địa chỉ: máy chủ có thể đã đổi cổng từ lần trước."),
    inputs.map(([role, input]) => h("label", {}, `${roles[role]} (${role === "judge" ? run.config.judge.model : run.config.targets[role].model})`, input)),
    h("div", { class: "row end" }, h("button", { type: "button", onclick: () => box.close() }, "Không"), h("button", { class: "primary" }, "Chạy lại"))), { narrow: true });
}
