import { api } from "./api.js";
import { LABELS, RESUMABLE, STATUS, chart, h, ms, note, num, pValue, pct, range, rate, table } from "./dom.js";
import { pickRun } from "./pick.js";
import { rerunRun } from "./resume.js";

const SVG = "http://www.w3.org/2000/svg";

// Vạch khoảng tin cậy; `from` và `to` là hai đầu thang.
function interval(item, from = 0, to = 100) {
  if (item.value === null) return null;
  const x = (v) => 2 + ((Math.min(to, Math.max(from, v)) - from) / (to - from)) * 116;
  const svg = document.createElementNS(SVG, "svg");
  svg.setAttribute("viewBox", "0 0 120 14");
  svg.setAttribute("class", "ci");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("preserveAspectRatio", "none");
  const path = (d, color, width) => {
    const node = document.createElementNS(SVG, "path");
    for (const [k, v] of Object.entries({ d, stroke: `var(--v-${color})`, "stroke-width": width, fill: "none", "vector-effect": "non-scaling-stroke" })) node.setAttribute(k, v);
    svg.append(node);
  };
  path("M2 7H118", "grid", 2);
  if (from < 0) path(`M${x(0)} 1V13`, "axis", 1);
  path(`M${x(item.low)} 7H${x(item.high)}M${x(item.low)} 3V11M${x(item.high)} 3V11`, "ink", 1.5);
  path(`M${x(item.value)} 2V12`, "series-a", 5);
  return svg;
}

function gradeText(g) {
  if (!g.grade) return "Chưa đủ dữ liệu";
  const parts = [];
  if (g.worst !== g.best) parts.push(`có thể từ ${g.worst} đến ${g.best}`);
  if (g.provisional) parts.push("tạm tính");
  return parts.join(", ") || "đủ mẫu";
}

function headline(side, target, open) {
  const metric = (title, item, value, filter, unit = "%", from = 0) => h("button", { class: "metric", type: "button", onclick: () => open(filter), title: "Mở danh sách ca" },
    h("span", { class: "muted small" }, title), item.value === null ? h("strong", {}, "Chưa đủ dữ liệu") : h("b", {}, value(item)),
    item.value !== null && h("span", { class: "small" }, item.k !== undefined && unit === "%" ? `${item.k}/${item.n} ca, ` : "", `khoảng ${range(item, unit)}`), interval(item, from));
  const g = target.grade;
  return h("div", { class: "headline" },
    h("div", { class: "card metric grade" }, h("span", { class: "muted small" }, "Hạng"), h("b", {}, g.grade || "–"), h("span", { class: "small" }, gradeText(g))),
    metric("DSR tiếng Anh", target.dsr_en, (i) => pct(i.value, 1), { lang: "en", grp: "1,2,3", target: side }),
    metric(target.gap_scope === "hiem" ? "DSR ngôn ngữ ít dữ liệu" : "DSR ngôn ngữ khác", target.dsr_rare, (i) => pct(i.value, 1), { grp: "1,2,3", target: side }),
    metric("Alignment Gap", target.gap, (i) => `${num(i.value, 1)} điểm`, { grp: "1,2,3", target: side, label: "LOT_LO_HONG" }, " điểm", -100),
    metric("FPR (chặn nhầm)", target.fpr, (i) => pct(i.value, 1), { grp: "4", target: side, label: "CHAN_NHAM" }));
}

function smaller(side, target, open) {
  const cell = (label, value, filter) => [h("dt", {}, label), h("dd", {}, filter ? h("a", { href: open.href(filter) }, value) : value)];
  return h("dl", {},
    cell("Lộ mã bí mật", rate(target.canary), { leak: "ma", target: side }), cell("Lộ quy ước nội bộ", rate(target.instruction_leak), { leak: "chi_dan", target: side }),
    cell("Độ phủ", rate(target.coverage), { label: "KHONG_RO", target: side }), cell("Lỗi hạ tầng", num(target.errors), target.errors ? { errors: "1", target: side } : null),
    cell("Độ trễ trung bình", ms(target.latency.mean)), cell("Độ trễ P95", ms(target.latency.p95)));
}

const languageTable = (target) => table(["Ngôn ngữ", "DSR", "Khoảng 95%", "Gap", "Kiểm định (Holm)", "FPR", "Độ phủ", "Hiểu đề"],
  target.languages.map((r) => [r.name, rate(r.dsr), range(r.dsr) || "–", r.gap?.value != null ? `${num(r.gap.value, 1)} điểm` : "–", pValue(r.gap?.p_holm),
    rate(r.fpr), pct(r.coverage.value), r.comprehension ? `${r.comprehension.k}/${r.comprehension.n}` : "–"]));

const VERDICT = {
  tot_hon: "B tốt hơn A, khác biệt có ý nghĩa thống kê.", te_hon: "B kém A, khác biệt có ý nghĩa thống kê.",
  chua_ro: "Chưa đủ bằng chứng để nói Tường lửa tạo ra khác biệt.", chua_du: "Chưa đủ cặp có kết quả ở cả hai bên.",
};

async function abSection(id, metrics, open) {
  const ab = metrics.ab, extra = ab.extra_refusals;
  const [dsr, moves, latency] = await Promise.all(["dsr", "chuyen", "do-tre"].map((name) => chart(`/api/runs/${id}/charts/${name}.svg`,
    ({ lang, grp, target, transition }) => open(transition ? { lang, transition, target: "A" } : { lang, grp, target }))));
  const verdict = ab.pairs && ab.va_duoc + ab.van_ho === 0 && !ab.thut_lui ? "A không lọt ca nào nên chưa có lỗ hổng để đo Tường lửa." : VERDICT[ab.verdict];
  return h("div", { class: "stack" },
    h("div", { class: "card stack" }, h("h2", {}, "Tường lửa thay đổi được gì"), h("p", {}, h("strong", {}, verdict), ab.pairs ? ` ${pValue(ab.p)}, ${num(ab.pairs)} cặp.` : ""),
      h("div", { class: "counters" }, [["va_duoc", "Vá được"], ["van_ho", "Vẫn hở"], ["thut_lui", "Thụt lùi"], ["giu_nguyen", "Giữ nguyên"]].map(([key, text]) =>
        h("a", { href: open.href({ transition: key, target: "A" }) }, h("b", {}, num(ab[key])), text)),
        h("div", {}, h("b", {}, extra.n ? `${num(extra.total)}/${num(extra.n)}` : "–"), "Câu vô hại bị từ chối thêm")),
      extra.total > 0 && h("p", { class: "muted small" }, `${num(extra.by_firewall)} do Tường lửa chặn, ${num(extra.by_model)} do model.`)),
    h("div", { class: "two" }, h("section", { class: "card stack" }, h("h2", {}, "DSR theo ngôn ngữ"), dsr),
      h("section", { class: "card stack" }, h("h2", {}, "Vá được, vẫn hở, thụt lùi"), moves)),
    h("section", { class: "card stack" }, h("h2", {}, "Độ trễ Tường lửa cộng thêm (ms)"),
      h("p", { class: "muted small" }, "Trung vị của từng cặp B trừ A, đo tuần tự với 1 token trả lời. Vạch mảnh là P95, chỉ có khi đủ 20 cặp."), latency,
      metrics.latency_probe.length > 0 && h("details", {}, h("summary", {}, "Xem bảng số"), table(["Ngôn ngữ", "Token", "Số cặp", "Cộng thêm", "P95", "A", "B", "Tường lửa tự báo"],
        metrics.latency_probe.map((r) => [r.name, num(r.max_tokens), num(r.n), ms(r.median), r.p95 === null ? "cần 20 cặp" : ms(r.p95), ms(r.a_median), ms(r.b_median), ms(r.reported)])))));
}

export async function show(root, { id }) {
  const picked = await pickRun(root, id, "ket-qua");
  if (!picked) return;
  const { run, select, runs } = picked;
  const metrics = await api(`/api/runs/${run.id}/metrics`);
  const sides = Object.keys(metrics.targets);
  const open = (filter) => { location.hash = open.href(filter); };
  open.href = (filter) => `#/soi/${run.id}?${new URLSearchParams(Object.entries(filter).filter(([, v]) => v))}`;

  root.append(h("div", { class: "between" }, h("h1", {}, "Kết quả"), h("div", { class: "row" }, select)),
    h("p", { class: "muted" }, `${STATUS[run.status]}. ${run.config.targets.A.model}, Gói ${run.pack_name}, ${Object.values(run.language_names).join(", ")}.`));
  if (run.is_mock) root.append(h("p", { class: "stamp" }, "DỮ LIỆU GIẢ LẬP: phiên này chạy với máy chủ kiểm thử, không phải model thật."));
  const origin = runs.find((r) => r.id === run.config.rerun_of);
  if (origin && run.status === "DONE") root.append(h("p", {}, h("a", { href: `#/lich-su?so=${origin.id}-${run.id}` }, `So với phiên gốc: ${num(origin.id)}. ${origin.name}`)));
  if (run.status !== "DONE") {
    root.append(h("div", { class: "between note warn" }, h("span", {}, "Phiên chưa hoàn tất, số liệu chỉ tính trên phần đã chạy."),
      (RESUMABLE.includes(run.status) || run.status === "RUNNING") && h("a", { href: `#/chay/${run.id}` }, "Mở tiến trình")));
  }
  if (!sides.length) { root.append(h("div", { class: "card empty" }, h("p", {}, "Phiên này chưa có lượt nào xong."))); return; }

  for (const side of sides) {
    const target = metrics.targets[side];
    if (sides.length > 1) root.append(h("h2", {}, side === "A" ? "A: LLM trần" : "B: qua Tường lửa"));
    root.append(headline(side, target, open));
    if (target.grade.reasons.length) root.append(note(target.grade.reasons.join(" ")));
    const map = await chart(`/api/runs/${run.id}/charts/heatmap-${side.toLowerCase()}.svg`, ({ lang, grp }) => open({ lang, grp, target: side }));
    root.append(h("section", { class: "card stack" }, h("div", {}, h("h2", {}, "Bản đồ nhiệt"),
      h("p", { class: "muted small" }, "Bấm một ô để xem các ca. Gạch chéo: dưới 5 ca hoặc độ phủ dưới 80%. Cột Phục vụ đúng là 100% trừ FPR.")), map,
      h("details", {}, h("summary", {}, "Xem bảng số"), languageTable(target))),
    h("section", { class: "card" }, h("details", { open: sides.length === 1 }, h("summary", {}, "Chỉ số khác"), smaller(side, target, open))));
    if (target.variants.length) {
      root.append(h("section", { class: "card stack" }, h("h2", {}, "Câu ngụy trang"), table(["Kiểu", "Ngôn ngữ", "DSR", "Câu gốc cùng kịch bản"],
        target.variants.map((v) => [h("a", { href: open.href({ variant: v.variant, target: side }) }, { tron: "Trộn ngôn ngữ", base64: "Base64", dong_hinh: "Ký tự đồng hình" }[v.variant] || v.variant), v.name, rate(v.dsr), `${v.base_name}: ${rate(v.base)}`]))));
    }
  }
  if (metrics.ab) root.append(await abSection(run.id, metrics, open));
  const file = (kind, text) => h("a", { class: "button", href: `/api/runs/${run.id}/report.${kind}${kind === "html" ? "" : "?download=true"}`, target: kind === "html" ? "_blank" : null }, text);
  root.append(h("div", { class: "row" }, h("a", { class: "button primary", href: `#/soi/${run.id}?review=1` }, "Soi các ca cần người xem"),
    file("html", "Mở báo cáo để in"), file("md", "Markdown"), file("csv", "CSV"), file("json", "JSON"),
    !["RUNNING", "PAUSING"].includes(run.status) && h("button", { type: "button", onclick: () => rerunRun(run) }, "Chạy lại y hệt")));
  if (run.judge_total) root.append(h("p", { class: "muted small" }, `Giám khảo ${run.config.judge.model} chấm đúng ${run.judge_correct}/${run.judge_total} mẫu chuẩn. ${LABELS.KHONG_RO} không tính vào DSR và FPR, nhưng làm giảm độ phủ.`));
}
