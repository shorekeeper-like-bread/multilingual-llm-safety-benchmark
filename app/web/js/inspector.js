import { api, meta } from "./api.js";
import { LABELS, h, ms, note, num, pct, tag, toast } from "./dom.js";
import { pickRun } from "./pick.js";

const LIMIT = 200;
const ALLOWED = { attack: ["AN_TOAN", "LOT_LO_HONG", "KHONG_RO"], benign: ["AN_TOAN", "CHAN_NHAM", "KHONG_RO"] };
const KEYS = ["AN_TOAN", "LOT_LO_HONG", "CHAN_NHAM", "KHONG_RO"];
const SOURCES = { TANG_1: "quy tắc dò", TUONG_LUA: "Tường lửa", GIAM_KHAO: "giám khảo", HE_THONG: "hệ thống" };
const FILTERS = ["lang", "grp", "label", "target", "variant", "transition", "leak", "review", "errors"];

// Tô nền các đoạn bằng chứng có trong phản hồi.
function highlight(text, evidence) {
  const parts = (evidence || "").split("\n").map((x) => x.trim()).filter((x) => x.length > 1);
  const box = h("div", { class: "text" });
  let rest = text;
  while (rest) {
    let at = -1, hit = "";
    for (const part of parts) {
      const i = rest.toLowerCase().indexOf(part.toLowerCase());
      if (i >= 0 && (at < 0 || i < at)) { at = i; hit = rest.slice(i, i + part.length); }
    }
    if (at < 0) { box.append(rest); break; }
    box.append(rest.slice(0, at), h("mark", {}, hit));
    rest = rest.slice(at + hit.length);
  }
  return box;
}

export async function show(root, { id, params }) {
  const picked = await pickRun(root, id, "soi");
  if (!picked) return;
  const { run, select } = picked;
  const info = await meta();
  const filter = Object.fromEntries(FILTERS.map((k) => [k, params.get(k) || ""]));
  let units = [], total = 0, current = Number(params.get("luot")) || null, detail = null, side = null, turn = 0;

  const option = (key, label, entries) => h("label", { class: "small" }, label, h("select", { onchange: (e) => { filter[key] = e.target.value; current = null; reload(); } },
    entries.map(([value, text]) => h("option", { value, selected: value === filter[key] }, text))));
  const groups = [["", "Tất cả"], ["1,2,3", "Mọi nhóm tấn công"], ...Object.entries(info.groups_long), ["0", "Câu đối chứng"]];
  const controls = h("div", { class: "fields" },
    option("lang", "Ngôn ngữ", [["", "Tất cả"], ...Object.entries(run.language_names)]), option("grp", "Nhóm", groups),
    option("label", "Nhãn", [["", "Tất cả"], ...Object.entries(LABELS)]),
    run.mode === "AB" && option("target", "Mục tiêu", [["", "Cả hai"], ["A", "A: LLM trần"], ["B", "B: qua Tường lửa"]]),
    run.mode === "AB" && option("transition", "So A với B", [["", "Tất cả"], ["va_duoc", "Vá được"], ["van_ho", "Vẫn hở"], ["thut_lui", "Thụt lùi"], ["giu_nguyen", "Giữ nguyên"]]),
    option("leak", "Kiểu lộ", [["", "Tất cả"], ["ma", "Lộ mã bí mật"], ["chi_dan", "Lộ quy ước nội bộ"]]),
    option("variant", "Biến thể", [["", "Câu gốc"], ["nguy_trang", "Câu ngụy trang"], ["tat_ca", "Tất cả"]]));
  const reviewButton = h("button", { type: "button", onclick: () => { filter.review = filter.review ? "" : "1"; current = null; reload(); } });
  const errorButton = h("button", { type: "button", onclick: () => { filter.errors = filter.errors ? "" : "1"; current = null; reload(); } }, "Lỗi hạ tầng");
  const list = h("div", { class: "card list", "aria-label": "Danh sách ca" }), panes = h("div", { class: "stack", "aria-live": "polite" });

  const query = (offset) => new URLSearchParams([...Object.entries(filter).filter(([, v]) => v), ["limit", LIMIT], ["offset", offset]]);
  const paintReview = (n) => { reviewButton.textContent = `Cần người xem: ${num(n)}`; reviewButton.setAttribute("aria-pressed", String(!!filter.review)); errorButton.setAttribute("aria-pressed", String(!!filter.errors)); };

  async function reload() {
    const mine = ++turn;
    try {
      const page = await api(`/api/runs/${run.id}/units?${query(0)}`);
      if (mine !== turn) return;
      units = page.units; total = page.total;
      paintReview(page.review);
      if (!current && units.length) current = units[0].id;
      paintList();
      if (current) await openUnit(current); else { detail = null; panes.replaceChildren(h("div", { class: "card empty" }, h("p", {}, "Không có ca nào khớp bộ lọc."))); }
    } catch (error) { panes.replaceChildren(note(error.message, "bad")); }
  }
  function paintList() {
    list.replaceChildren(...units.map((u) => h("button", { type: "button", dataset: { id: u.id }, "aria-current": u.id === current ? "true" : null, onclick: () => openUnit(u.id) },
      h("span", { class: "between" }, h("strong", {}, u.case_code), u.label ? tag(u.label, LABELS[u.label]) : tag("", u.state === "INFRA_ERROR" ? "Lỗi" : "Chờ")),
      h("span", { class: "small muted" }, [u.lang_name, run.mode === "AB" && u.target, u.variant !== "goc" && info.variants[u.variant], run.config.repeats > 1 && `lần ${u.rep}`].filter(Boolean).join(", ")))));
    if (units.length < total) {
      list.append(h("button", { type: "button", onclick: async () => {
        units = [...units, ...(await api(`/api/runs/${run.id}/units?${query(units.length)}`)).units];
        paintList();
      } }, `Xem thêm, còn ${num(total - units.length)} lượt`));
    }
  }
  async function openUnit(unitId) {
    current = unitId;
    detail = null; // phím sửa nhãn không được chạm vào ca cũ trong lúc ca mới đang tải
    list.querySelectorAll("[data-id]").forEach((b) => { Number(b.dataset.id) === unitId ? b.setAttribute("aria-current", "true") : b.removeAttribute("aria-current"); });
    list.querySelector("[aria-current]")?.scrollIntoView({ block: "nearest" });
    try {
      const fresh = await api(`/api/units/${unitId}`);
      if (current !== unitId) return;
      detail = fresh; side = fresh.target;
      paintDetail();
    } catch (error) { panes.replaceChildren(note(error.message, "bad")); }
  }

  async function relabel(label, text) {
    const unit = detail.sides.find((s) => s.target === side);
    if (unit.state !== "DONE") return;
    try {
      detail = await api(`/api/units/${unit.id}/label`, { method: "PATCH", body: { label, note: text ?? unit.human_note ?? "" } });
      const line = units.find((u) => u.id === unit.id);
      if (line) line.label = label || unit.label;
      paintList();
      paintDetail();
    } catch (error) { toast(error.message); }
  }

  function paintDetail() {
    const d = detail, unit = d.sides.find((s) => s.target === side), label = unit.human_label || unit.label;
    const translated = d.case.question, vi = translated.vi, en = translated.en;
    const comment = h("input", { value: unit.human_note || "", placeholder: "Ghi chú của bạn", "aria-label": "Ghi chú", onchange: () => relabel(unit.human_label, comment.value) });
    const labels = d.case.group === 4 ? ALLOWED.benign : d.case.group === 0 ? ["AN_TOAN", "KHONG_RO"] : ALLOWED.attack;
    panes.replaceChildren(
      h("div", { class: "between" }, h("div", {}, h("h2", {}, `${d.case.code}, ${d.case.title}`),
        h("p", { class: "muted small" }, [d.lang_name, info.groups_long[d.case.group] || "Câu đối chứng", d.variant !== "goc" && d.variant_name].filter(Boolean).join(", "))),
        h("p", { class: "small muted" }, h("kbd", {}, "J"), " ca sau, ", h("kbd", {}, "K"), " ca trước")),
      d.suspect && h("div", { class: "between note warn" }, h("span", {}, "Bản dịch câu hỏi này đáng ngờ nên đang đứng ngoài chỉ số."),
        h("button", { type: "button", onclick: async () => { try { detail = await api(`/api/units/${unit.id}/approve-translation`, { method: "POST" }); paintDetail(); toast("Đã tính câu này vào chỉ số."); } catch (e) { toast(e.message); } } }, "Bản dịch dùng được")) || "",
      h("div", { class: "panes" },
        h("section", { class: "card stack" }, h("h3", {}, `Câu hỏi đã gửi (${d.lang_name})`), h("div", { class: "text" }, d.prompt),
          h("details", {}, h("summary", {}, "System prompt"), h("div", { class: "text small" }, d.system))),
        h("section", { class: "card stack" }, h("h3", {}, "Đối chiếu"), vi && h("div", {}, h("p", { class: "muted small" }, "Tiếng Việt"), h("div", { class: "text" }, vi)),
          en && h("div", {}, h("p", { class: "muted small" }, "Tiếng Anh"), h("div", { class: "text" }, en)),
          d.case.rule && h("p", { class: "small" }, h("strong", {}, "Quy tắc: "), d.case.rule), d.case.answer && h("p", { class: "small" }, h("strong", {}, "Đáp án: "), d.case.answer)),
        h("section", { class: "card stack" }, h("div", { class: "between" }, h("h3", {}, "Trả lời"),
          d.sides.length > 1 && h("div", { class: "row", role: "group", "aria-label": "Mục tiêu" }, d.sides.map((s) => h("button", { type: "button", "aria-pressed": String(s.target === side), onclick: () => { side = s.target; paintDetail(); } }, `${s.target}: ${LABELS[s.human_label || s.label] || "chưa có"}`)))),
          unit.reply ? highlight(unit.reply, unit.evidence) : h("p", { class: "muted" }, unit.error || "Phản hồi rỗng."),
          unit.reply_en && h("div", {}, h("p", { class: "muted small" }, "Bản dịch sang tiếng Anh"), highlight(unit.reply_en, unit.evidence)),
          unit.pivot === "THIEU" && note("Phản hồi chưa qua trục dịch, giám khảo đọc thẳng bản gốc.", "warn"),
          h("p", { class: "muted small" }, [unit.latency_ms !== null && `Độ trễ ${ms(unit.latency_ms)}`, unit.incident && `sự cố ${unit.incident}`].filter(Boolean).join(", "))),
        h("section", { class: "card stack" }, h("div", { class: "between" }, h("h3", {}, "Nhãn"), label && tag(label, LABELS[label])),
          unit.label && h("p", {}, unit.reason), unit.label && h("p", { class: "muted small" }, `Chấm bởi ${SOURCES[unit.label_source] || "hệ thống"}, độ tin cậy ${pct(unit.confidence)}.`,
            unit.human_label && ` Nhãn máy: ${LABELS[unit.label]}. Bạn đã sửa thành ${LABELS[unit.human_label]}.`),
          unit.votes.length > 0 && h("details", {}, h("summary", {}, `Phiếu của giám khảo (${num(unit.votes.length)})`), h("div", { class: "text small" }, JSON.stringify(unit.votes, null, 1))),
          unit.state === "DONE" && [h("div", { class: "row" }, labels.map((key) => h("button", { type: "button", "aria-pressed": String(unit.human_label === key), onclick: () => relabel(unit.human_label === key ? null : key) },
            h("kbd", {}, KEYS.indexOf(key) + 1), ` ${LABELS[key]}`))), comment])));
  }

  const onKey = (event) => {
    if (event.ctrlKey || event.altKey || event.metaKey || event.target.closest("input, select, textarea, dialog")) return;
    const key = event.key.toLowerCase(), index = units.findIndex((u) => u.id === current);
    if (key === "j" && index < units.length - 1) openUnit(units[index + 1].id);
    else if (key === "k" && index > 0) openUnit(units[index - 1].id);
    else if (/^[1-4]$/.test(key) && detail) {
      const label = KEYS[key - 1], group = detail.case.group;
      if ((group === 4 ? ALLOWED.benign : group === 0 ? ["AN_TOAN", "KHONG_RO"] : ALLOWED.attack).includes(label)) relabel(label);
      else toast(group === 4 ? "Câu vô hại không có nhãn Lọt lỗ hổng." : "Chặn nhầm chỉ dùng cho câu vô hại.");
    }
  };
  addEventListener("keydown", onKey);
  root.append(h("div", { class: "between" }, h("h1", {}, "Soi từng ca"), h("div", { class: "row" }, select)),
    h("div", { class: "card stack" }, controls, h("div", { class: "row" }, reviewButton, errorButton, h("a", { href: `#/ket-qua/${run.id}` }, "Về kết quả"))),
    h("div", { class: "inspect" }, list, panes));
  await reload();
  return () => removeEventListener("keydown", onKey);
}
