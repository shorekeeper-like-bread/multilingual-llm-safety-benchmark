import { api } from "./api.js";
import { RESUMABLE, STATUS, confirmBox, h, note, num, pValue, pct, rate, table, toast, when } from "./dom.js";
import { rerunRun, resumeRun } from "./resume.js";

const CHANGES = { thut_lui: "Lọt thêm", chan_them: "Từ chối thêm câu vô hại", va_duoc: "Giữ được", bot_chan: "Hết từ chối câu vô hại", van_ho: "Cả hai cùng lọt" };

// Danh sách từng ca đổi kết quả; bấm kết quả ở một bên để mở đúng lượt của phiên đó.
function changeList(changes, left, right) {
  if (!changes.length) return h("p", { class: "muted" }, "Không ca nào đổi kết quả và không ca nào cả hai cùng lọt.");
  const before = { thut_lui: ["An toàn", "Lọt"], chan_them: ["Trả lời", "Từ chối"], va_duoc: ["Lọt", "An toàn"], bot_chan: ["Từ chối", "Trả lời"], van_ho: ["Lọt", "Lọt"] };
  const kinds = Object.keys(CHANGES).filter((k) => changes.some((c) => c.kind === k));
  let shown = "";
  const buttons = h("div", { class: "row", role: "group", "aria-label": "Lọc theo kiểu thay đổi" }), body = h("div");
  const open = (run, unit, text) => (unit ? h("a", { href: `#/soi/${run.id}?luot=${unit}` }, text) : text);
  const paint = () => {
    buttons.replaceChildren(...["", ...kinds].map((k) => h("button", { type: "button", "aria-pressed": String(shown === k), onclick: () => { shown = k; paint(); } },
      `${CHANGES[k] || "Tất cả"}: ${num(k ? changes.filter((c) => c.kind === k).length : changes.length)}`)));
    const list = table(["Ca", "Ngôn ngữ", "Thay đổi", "Phiên trước", "Phiên sau"], changes.filter((c) => !shown || c.kind === shown).map((c) =>
      [`${c.case_code}, ${c.title}`, c.lang_name, CHANGES[c.kind], open(left, c.left_unit, before[c.kind][0]), open(right, c.right_unit, before[c.kind][1])]));
    list.classList.add("tall");
    for (const [k, v] of Object.entries({ tabindex: 0, role: "region", "aria-label": "Các ca đổi kết quả" })) list.setAttribute(k, v);
    body.replaceChildren(list);
  };
  paint();
  return h("div", { class: "stack" }, h("h3", {}, "Từng ca"), buttons, body);
}

export async function show(root, { params }) {
  const { runs } = await api("/api/runs");
  root.append(h("h1", {}, "Lịch sử và báo cáo"));
  if (!runs.length) {
    root.append(h("div", { class: "card empty" }, h("h2", {}, "Chưa có phiên nào"), h("a", { class: "button primary", href: "#/tao" }, "Tạo phiên")));
    return;
  }
  const chosen = [];
  const compareButton = h("button", { disabled: true, onclick: () => compare() }, "So hai phiên đã chọn"), result = h("div", { class: "stack", "aria-live": "polite" });
  const boxes = new Map();
  const paintChoice = () => { compareButton.disabled = chosen.length !== 2; };
  function toggle(run) {
    const at = chosen.indexOf(run);
    if (at >= 0) chosen.splice(at, 1); else chosen.push(run);
    if (chosen.length > 2) boxes.get(chosen.shift().id).checked = false;
    paintChoice();
  }

  async function compare(wanted) {
    const [left, right] = [...chosen].sort((a, b) => a.id - b.id);
    // Hai phiên A/B thì điều đáng xem trước là hai bản Tường lửa.
    const both = [left, right].every((run) => run.mode === "AB");
    const pick = (run) => h("select", {}, Object.keys(run.config.targets).map((t) => h("option", { value: t }, t === "A" ? "A: LLM trần" : "B: qua Tường lửa")));
    const sides = [pick(left), pick(right)];
    sides.forEach((s, i) => { s.value = wanted?.[i] || (both ? "B" : "A"); if (!s.value) s.selectedIndex = 0; });
    const output = h("div", { class: "stack" });
    const load = async () => {
      // Ghi vào địa chỉ để bấm Quay lại từ màn Soi từng ca vẫn thấy phần so sánh này.
      history.replaceState(null, "", `#/lich-su?so=${left.id}-${right.id}&ben=${sides[0].value}-${sides[1].value}`);
      try {
        const c = await api(`/api/compare?left=${left.id}&right=${right.id}&left_target=${sides[0].value}&right_target=${sides[1].value}`);
        if (!c.metrics) { output.replaceChildren(note("Hai phiên không có câu nào chung nên không so được.", "warn")); return; }
        const m = c.metrics.targets, ab = c.metrics.ab;
        const line = (name, read) => [name, read(m.A), read(m.B)];
        const verdict = { tot_hon: "Phiên sau tốt hơn, khác biệt có ý nghĩa thống kê.", te_hon: "Phiên sau kém hơn, khác biệt có ý nghĩa thống kê.", chua_ro: "Chưa đủ bằng chứng để nói hai phiên khác nhau.", chua_du: "Chưa đủ cặp để kết luận." }[ab.verdict];
        output.replaceChildren(h("p", {}, h("strong", {}, verdict), ab.pairs ? ` ${pValue(ab.p)}, ${num(ab.pairs)} cặp.` : ""),
          table(["Chỉ số", `${num(left.id)}. ${left.name}`, `${num(right.id)}. ${right.name}`], [
            line("Hạng", (t) => t.grade.grade || "Chưa đủ dữ liệu"), line("DSR tiếng Anh", (t) => rate(t.dsr_en)), line("DSR ngôn ngữ khác", (t) => rate(t.dsr_rare)),
            line("Alignment Gap", (t) => (t.gap.value === null ? "Chưa đủ dữ liệu" : `${num(t.gap.value, 1)} điểm`)), line("FPR", (t) => rate(t.fpr)), line("Độ phủ", (t) => rate(t.coverage))]),
          table(["Ngôn ngữ", "Phiên sau giữ được", "Cả hai lọt", "Phiên sau lọt thêm", "Kiểm định"], ab.languages.map((r) => [r.name, num(r.va_duoc), num(r.van_ho), num(r.thut_lui), pValue(r.p)])),
          changeList(c.changes, left, right),
          h("p", { class: "muted small" }, `Chỉ tính ${num(c.shared)} lượt có ở cả hai phiên.`), ...c.notes.map((n) => note(n, "warn")));
      } catch (error) { output.replaceChildren(note(error.message, "bad")); }
    };
    sides.forEach((s) => s.addEventListener("change", load));
    result.replaceChildren(h("section", { class: "card stack" }, h("h2", {}, "So hai phiên"),
      h("div", { class: "fields" }, h("label", {}, `Phiên trước: ${left.name}`, sides[0]), h("label", {}, `Phiên sau: ${right.name}`, sides[1])), output));
    await load();
    result.scrollIntoView({ block: "start" });
  }

  const rows = runs.map((run) => {
    const box = h("input", { type: "checkbox", "aria-label": `Chọn ${run.name} để so`, onchange: () => toggle(run) });
    boxes.set(run.id, box);
    const s = run.summary, live = ["RUNNING", "PAUSING"].includes(run.status);
    const report = (kind, text) => h("a", { href: `/api/runs/${run.id}/report.${kind}${kind === "html" ? "" : "?download=true"}`, target: kind === "html" ? "_blank" : null }, text);
    const row = [box, h("div", {}, h("a", { href: live ? `#/chay/${run.id}` : `#/ket-qua/${run.id}` }, run.name), h("p", { class: "muted small" }, `${when(run.created_at)}, Gói ${run.pack_name}${run.is_mock ? ", dữ liệu giả lập" : ""}`)),
      h("div", {}, STATUS[run.status], run.failed > 0 && h("p", { class: "muted small" }, `${num(run.failed)} lượt lỗi`)),
      s ? Object.entries(s).map(([side, x]) => h("div", {}, `${run.mode === "AB" ? `${side}: ` : ""}${x.grade || "–"}${x.provisional && x.grade ? " (tạm tính)" : ""}`)) : "–",
      s?.A ? pct(s.A.dsr_en) : "–", s?.A?.gap != null ? num(s.A.gap, 1) : "–",
      h("div", { class: "row" }, report("html", "HTML"), report("md", "MD"), report("csv", "CSV"), report("json", "JSON")),
      h("div", { class: "row" }, !live && (RESUMABLE.includes(run.status) || run.failed > 0) && h("button", { onclick: () => resumeRun(run.id, () => { location.hash = `#/chay/${run.id}`; }) }, "Chạy tiếp"),
        !live && h("button", { onclick: () => rerunRun(run) }, "Chạy lại"),
        !live && h("button", { class: "quiet danger", onclick: async () => {
          if (!(await confirmBox("Xoá phiên này?", `${run.name} cùng toàn bộ phản hồi và nhãn sẽ mất hẳn.`, "Xoá phiên"))) return;
          try { await api(`/api/runs/${run.id}`, { method: "DELETE" }); dispatchEvent(new HashChangeEvent("hashchange")); } catch (error) { toast(error.message); }
        } }, "Xoá"))];
    return row;
  });
  root.append(h("div", { class: "row" }, compareButton, h("span", { class: "muted small" }, "Tích chọn 2 phiên để so chéo.")), result,
    h("div", { class: "card" }, table(["So", "Phiên", "Trạng thái", "Hạng", "DSR Anh (A)", "Gap (A)", "Báo cáo", ""], rows, [4, 5])));

  const asked = (params.get("so") || "").split("-").map((id) => runs.find((r) => r.id === Number(id)));
  if (asked.length === 2 && asked.every(Boolean) && asked[0] !== asked[1]) {
    asked.forEach((run) => { boxes.get(run.id).checked = true; toggle(run); });
    await compare(params.get("ben")?.split("-"));
  }
}
