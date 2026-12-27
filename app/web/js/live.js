import { api } from "./api.js";
import { $, LABELS, RESUMABLE, STATUS, confirmBox, duration, h, note, num, tag, toast } from "./dom.js";
import { resumeRun } from "./resume.js";

export async function show(root, { id }) {
  if (!id) { location.hash = "#/tao"; return; }
  const run = await api(`/api/runs/${id}`);
  const title = h("h2", {}), bar = h("progress", { max: 1, value: 0, "aria-label": "Tiến trình" }), detail = h("p", { class: "muted num" });
  const counters = h("div", { class: "counters" }), feed = h("tbody"), actions = h("div", { class: "row" }), message = h("div", { class: "stack tight" });
  let progress = run.progress, socket, closed = false, retry;
  const rows = new Map();

  const act = (action) => async () => {
    try { paint(await api(`/api/runs/${id}/${action}`, { method: "POST" })); } catch (error) { toast(error.message); }
  };
  const again = () => resumeRun(id, async () => { paint((await api(`/api/runs/${id}`)).progress); });

  function paint(p) {
    progress = p;
    const running = ["RUNNING", "PAUSING"].includes(p.status);
    title.textContent = running ? `Pha ${p.phase}/6: ${p.phase_name}` : STATUS[p.status];
    if (p.total) { bar.max = p.total; bar.value = p.done; } else bar.removeAttribute("value");
    detail.textContent = [p.total && `${num(p.done)} trên ${num(p.total)} lượt`, running && p.phase >= 3 && `còn ${duration(p.eta_seconds)}`, p.note].filter(Boolean).join(", ");
    const items = [...Object.entries(LABELS).map(([key, text]) => [tag(key, text), p.labels[key]]),
      ["Lỗi hạ tầng", p.errors], ["Chờ chấm", p.waiting_judge + p.waiting_pivot]];
    counters.replaceChildren(...items.map(([label, value]) => h("div", {}, h("b", {}, num(value)), h("span", { class: "small" }, label))));
    const buttons = [];
    if (running) {
      buttons.push(h("button", { onclick: act("pause"), disabled: p.status === "PAUSING" }, p.status === "PAUSING" ? "Đang dừng lại…" : "Tạm dừng"));
      buttons.push(h("button", { class: "danger", onclick: async () => {
        if (await confirmBox("Dừng hẳn phiên này?", "Phần đã chạy vẫn xem được, nhưng không chạy tiếp được nữa.", "Dừng hẳn")) act("cancel")();
      } }, "Dừng hẳn"));
    }
    if (RESUMABLE.includes(p.status) || (!running && p.errors)) buttons.push(h("button", { class: "primary", onclick: again }, RESUMABLE.includes(p.status) ? "Chạy tiếp" : `Chạy lại ${num(p.errors)} lượt lỗi`));
    if (!running && p.done) buttons.push(h("a", { class: "button primary", href: `#/ket-qua/${id}` }, "Xem kết quả"));
    actions.replaceChildren(...buttons);
    message.replaceChildren(...(p.is_mock ? [h("p", { class: "stamp" }, "DỮ LIỆU GIẢ LẬP")] : []), ...(p.reason ? [note(p.reason, "warn")] : []));
  }
  function add(unit) {
    rows.get(unit.id)?.remove();
    const row = h("tr", {}, h("td", {}, h("strong", {}, unit.case_code), h("br"), h("span", { class: "muted small" }, unit.title)),
      h("td", {}, unit.lang_name), h("td", {}, unit.target),
      h("td", {}, unit.label ? tag(unit.label, LABELS[unit.label]) : tag("", "Lỗi hạ tầng")), h("td", {}, unit.reason || ""),
      h("td", {}, h("a", { href: `#/soi/${id}?luot=${unit.id}` }, "Xem")));
    rows.set(unit.id, row);
    feed.prepend(row);
    while (feed.children.length > 30) feed.lastElementChild.remove();
  }
  async function refresh() {
    const fresh = await api(`/api/runs/${id}`);
    paint(fresh.progress);
    [...fresh.recent].reverse().forEach(add);
  }
  function connect() {
    if (closed) return;
    socket = new WebSocket(`ws://${location.host}/ws/runs/${id}`);
    let last = null;
    socket.onmessage = ({ data }) => {
      const event = JSON.parse(data);
      // Hụt số thứ tự nghĩa là đã mất sự kiện, nên đọc lại từ máy chủ.
      if (event.type === "hello" || event.type === "resync" || (last !== null && event.seq > last + 1)) refresh().catch(() => {});
      last = event.seq;
      if (event.type === "progress" || event.type === "status") paint(event);
      if (event.type === "unit") add(event.unit);
    };
    socket.onclose = () => { if (!closed) retry = setTimeout(connect, 1500); };
  }

  root.append(h("div", { class: "between" }, h("h1", {}, run.name), actions), message,
    h("section", { class: "card stack", "aria-label": "Tiến trình" }, title, bar, detail, counters),
    h("section", { class: "card stack" }, h("h2", {}, "Lượt vừa xong"), h("div", { class: "scroll" }, h("table", {},
      h("thead", {}, h("tr", {}, ["Ca", "Ngôn ngữ", "Mục tiêu", "Nhãn", "Lý do", ""].map((x) => h("th", { scope: "col" }, x)))), feed))));
  paint(progress);
  [...run.recent].reverse().forEach(add);
  connect();
  return () => { closed = true; clearTimeout(retry); socket?.close(); };
}
