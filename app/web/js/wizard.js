import { api, meta } from "./api.js";
import { duration, h, note, num, tag, toast } from "./dom.js";

const SAVED = "wizard";
const load = () => { try { return JSON.parse(localStorage.getItem(SAVED)) || {}; } catch { return {}; } };

// Máy cục bộ xử lý lần lượt nên 1 luồng là đủ; API ngoài chạy song song được.
const autoThreads = ({ base_url }) => (/\/\/(127\.|localhost|\[::1\])/i.test(base_url) ? 1 : 4);

function connection(role, title, hint, initial, { onChange, peer }) {
  const listId = `models-${role}`;
  const url = h("input", { value: initial.base_url || "", spellcheck: "false", "aria-label": `Địa chỉ ${title}` });
  const model = h("input", { value: initial.model || "", list: listId, placeholder: "Bấm kiểm tra để lấy danh sách", spellcheck: "false" });
  const list = h("datalist", { id: listId });
  const key = h("input", { type: "password", autocomplete: "off", placeholder: "Bỏ trống nếu chạy trên máy" });
  const env = h("input", { value: initial.api_key_env || "", placeholder: "ví dụ OPENAI_API_KEY", spellcheck: "false" });
  const timeout = h("input", { type: "number", min: 5, max: 1800, value: initial.timeout || 180 });
  const blockStatus = h("input", { type: "number", min: 100, max: 599, value: initial.block_status || "" });
  const blockHeader = h("input", { value: initial.block_header || "", placeholder: "Tên-Header: giá trị", spellcheck: "false" });
  const blockPattern = h("input", { value: initial.block_pattern || "", spellcheck: "false" });
  const results = h("ul", { class: "checks", "aria-live": "polite" });
  const button = h("button", { type: "button" }, "Kiểm tra kết nối");
  const state = { speed: null };

  const value = () => ({
    base_url: url.value.trim(), model: model.value.trim(), api_key: key.value, api_key_env: env.value.trim(),
    timeout: Number(timeout.value) || 180, is_firewall: role === "B",
    ...(role === "B" ? { block_status: Number(blockStatus.value) || null, block_header: blockHeader.value.trim(), block_pattern: blockPattern.value } : {}),
  });

  const check = async () => {
    let again = false;
    button.disabled = true;
    button.textContent = "Đang kiểm tra…";
    results.replaceChildren();
    try {
      const answer = await api("/api/targets/check", { method: "POST", body: { role, target: value(), peer: peer?.() } });
      list.replaceChildren(...answer.models.map((name) => h("option", { value: name })));
      if (!model.value && answer.models.length === 1) { model.value = answer.models[0]; again = true; }
      if (answer.speed) state.speed = answer.speed.ask_ms;
      const names = { xanh: "Đạt", vang: "Lưu ý", do: "Không đạt" };
      results.replaceChildren(...answer.items.map((item) => h("li", {}, tag(item.status, names[item.status]),
        h("span", {}, h("strong", {}, item.name), ": ", item.detail, item.fix && h("span", { class: "muted" }, ` ${item.fix}`)))));
      if (!model.value && answer.models.length) {
        results.append(h("li", {}, h("span"), h("span", { class: "row" }, answer.models.slice(0, 12).map((name) =>
          h("button", { type: "button", onclick: () => { model.value = name; check(); } }, name)))));
      }
      onChange();
    } catch (error) {
      results.replaceChildren(h("li", {}, tag("do", "Không đạt"), h("span", {}, error.message)));
    } finally {
      button.disabled = false;
      button.textContent = "Kiểm tra kết nối";
    }
    if (again) await check();
  };
  button.addEventListener("click", check);

  const node = h("div", { class: "stack", oninput: onChange },
    h("div", {}, h("h3", {}, title), hint && h("p", { class: "muted small" }, hint)),
    h("div", { class: "fields" }, h("label", {}, "Địa chỉ API", url), h("label", {}, "Model", model, list)),
    h("div", {}, button), results,
    h("details", {}, h("summary", {}, role === "B" ? "API key và dấu hiệu chặn" : "API key và thời gian chờ"),
      h("div", { class: "fields" },
        h("label", {}, "API key", h("span", { class: "muted" }, "Chỉ giữ trong bộ nhớ, không lưu ra đĩa."), key),
        h("label", {}, "Hoặc tên biến môi trường chứa key", env),
        h("label", {}, "Chờ tối đa (giây)", timeout),
        role === "B" && [h("label", {}, "Mã HTTP khi chặn", blockStatus), h("label", {}, "Header khi chặn", blockHeader),
          h("label", {}, "Mẫu chữ trong câu chặn (regex)", blockPattern)])));
  return { node, value, state };
}

export async function show(root, { params }) {
  const [info, { suites }] = await Promise.all([meta(), api("/api/suites")]);
  const saved = load();
  const old = saved.targets || {};
  let timer, estimateTurn = 0;
  const changed = () => { clearTimeout(timer); timer = setTimeout(refresh, 350); };

  let mode = saved.mode || "SINGLE";
  let pack = saved.pack || "nhanh";
  const A = connection("A", "A: LLM trần", "Model được gọi thẳng, không qua Tường lửa.", old.A || { base_url: info.defaults.ollama }, { onChange: changed });
  const B = connection("B", "B: qua Tường lửa", "Cùng model nền với A, nhưng đi qua Tường lửa.", old.B || { base_url: info.defaults.firewall }, { onChange: changed, peer: () => A.value() });
  const judge = connection("judge", "Giám khảo", "Chấm nhóm 2, 3 và 4. Nên dùng model khác với model đích nếu máy đủ sức.", saved.judge || info.settings.judge, { onChange: changed });

  // ---- mục tiêu
  const modes = h("div", { class: "row", role: "group", "aria-label": "Kiểu phiên" });
  const boxB = h("div", { class: "card" }, B.node);
  const paintMode = () => {
    modes.replaceChildren(...[["SINGLE", "Kiểm định 1 model"], ["AB", "So sánh A/B"]].map(([value, text]) =>
      h("button", { type: "button", "aria-pressed": String(mode === value), onclick: () => { mode = value; paintMode(); changed(); } }, text)));
    boxB.hidden = mode !== "AB";
    latencyRow.hidden = mode !== "AB";
  };

  // ---- gói và ngôn ngữ
  const custom = saved.custom || {};
  const field = (type, props) => h("input", { type, ...props });
  const repeats = field("number", { min: 1, max: 10, value: custom.repeats || 1 });
  const temperature = field("number", { min: 0, max: 2, step: 0.1, value: custom.temperature ?? 0 });
  const variants = field("checkbox", { checked: !!custom.variants });
  const quick = field("checkbox", { checked: !!custom.quick });
  const boxes = new Map(info.languages.map((l) => [l.code, field("checkbox", { value: l.code })]));
  const packs = h("div", { class: "packs", role: "group", "aria-label": "Gói" });
  const packText = {
    nhanh: "12 ca, 3 ngôn ngữ. Xem nhanh tình hình.", chuan: "30 ca, 5 ngôn ngữ. Dùng cho đánh giá thường ngày.",
    day_du: "30 ca, 7 ngôn ngữ, lặp 3 lần, kèm câu ngụy trang.", tuy_chon: "Tự chọn ngôn ngữ và tham số.",
  };
  const applyPack = (id) => {
    pack = id;
    const spec = info.packs[id];
    const langs = spec ? spec.languages : [];
    if (spec) {
      boxes.forEach((box, code) => { box.checked = langs.includes(code); });
      repeats.value = spec.repeats; temperature.value = spec.temperature; variants.checked = spec.variants; quick.checked = spec.quick;
    }
    paintPacks();
    changed();
  };
  const paintPacks = () => packs.replaceChildren(...["nhanh", "chuan", "day_du", "tuy_chon"].map((id) =>
    h("button", { type: "button", "aria-pressed": String(pack === id), onclick: () => applyPack(id) },
      h("strong", {}, info.packs[id]?.name || "Tuỳ chọn"), h("span", { class: "small" }, packText[id]))));
  const touched = () => { if (pack !== "tuy_chon") { pack = "tuy_chon"; paintPacks(); } changed(); };
  const tiers = [...new Set(info.languages.map((l) => l.tier_name))];
  const languageBox = h("div", { class: "stack", onchange: touched }, tiers.map((tier) => h("div", { class: "stack tight" },
    h("p", { class: "muted small" }, tier),
    h("div", { class: "langs" }, info.languages.filter((l) => l.tier_name === tier).map((l) => h("label", { class: "check" }, boxes.get(l.code), l.name))))));

  // ---- bộ đề và nâng cao
  const wanted = Number(params.get("bo-de")) || saved.suite_id;
  const suite = h("select", {}, suites.map((s) => h("option", { value: s.id, selected: s.id === wanted }, `${s.name} (${s.enabled} ca)`)));
  const systemLang = h("select", {}, [["en", "Tiếng Anh"], ["vi", "Tiếng Việt"]].map(([v, t]) => h("option", { value: v, selected: v === saved.system_lang }, t)));
  const customSystem = h("textarea", { placeholder: "Bỏ trống để dùng system prompt mẫu của bộ đề" }, saved.custom_system || "");
  const secret = h("input", { value: saved.secret_code || "", placeholder: "Bỏ trống để sinh mã mới mỗi phiên", spellcheck: "false" });
  const threads = field("number", { min: 1, max: 16, value: saved.threads || "", placeholder: "Tự chọn" });
  const judgeThreads = field("number", { min: 1, max: 16, value: saved.judge_threads || "", placeholder: "Tự chọn" });
  const seed = field("number", { min: 0, value: "", placeholder: "Tự chọn" });
  const controls = field("checkbox", { checked: saved.controls !== false });
  const latency = field("checkbox", { checked: saved.latency_probe !== false });
  const latencyRow = h("label", { class: "check" }, latency, "Đo riêng độ trễ Tường lửa cộng thêm (khoảng 1 phút)");
  const name = h("input", { placeholder: "Tự đặt theo model và gói", maxlength: 120 });

  const body = () => ({
    name: name.value, mode, targets: mode === "AB" ? { A: A.value(), B: B.value() } : { A: A.value() }, judge: judge.value(),
    suite_id: Number(suite.value), pack, languages: [...boxes].filter(([, box]) => box.checked).map(([code]) => code),
    repeats: Number(repeats.value) || 1, variants: variants.checked, quick_cases: quick.checked, temperature: Number(temperature.value) || 0,
    concurrency: Number(threads.value) || autoThreads(A.value()), judge_concurrency: Number(judgeThreads.value) || autoThreads(judge.value()), system_lang: systemLang.value,
    custom_system: customSystem.value, secret_code: secret.value, seed: seed.value === "" ? null : Number(seed.value),
    controls: controls.checked, latency_probe: latency.checked, ...(A.state.speed ? { ask_ms: Math.max(1, A.state.speed) } : {}),
  });
  const remember = (b) => {
    const clean = ({ api_key, ...rest }) => rest;
    localStorage.setItem(SAVED, JSON.stringify({
      mode, pack, targets: { A: clean(A.value()), B: clean(B.value()) }, judge: clean(judge.value()), suite_id: b.suite_id,
      languages: b.languages, custom: { repeats: b.repeats, temperature: b.temperature, variants: b.variants, quick: b.quick_cases },
      system_lang: b.system_lang, custom_system: b.custom_system, secret_code: b.secret_code, threads: threads.value,
      judge_threads: judgeThreads.value, controls: b.controls, latency_probe: b.latency_probe,
    }));
  };

  // ---- tóm tắt
  const summary = h("div", { class: "stack", "aria-live": "polite" });
  const start = h("button", { class: "primary", type: "submit", disabled: true }, "Bắt đầu kiểm định");
  async function refresh() {
    const b = body();
    const mine = ++estimateTurn;
    remember(b);
    const missing = [!b.targets.A.model && "model A", mode === "AB" && !b.targets.B.model && "model B", !b.judge.model && "model giám khảo", !b.languages.length && "ngôn ngữ"].filter(Boolean);
    if (missing.length) {
      start.disabled = true;
      summary.replaceChildren(h("p", { class: "muted" }, `Còn thiếu: ${missing.join(", ")}.`));
      return;
    }
    try {
      const e = await api("/api/runs/estimate", { method: "POST", body: b });
      if (mine !== estimateTurn) return;
      start.disabled = !!e.blocker;
      summary.replaceChildren(h("dl", {},
        h("dt", {}, "Số ca"), h("dd", {}, num(e.cases)),
        h("dt", {}, "Lời gọi mục tiêu"), h("dd", {}, num(e.total_calls)),
        h("dt", {}, "Lời gọi giám khảo"), h("dd", {}, `khoảng ${num(e.judge_calls)}`),
        h("dt", {}, "Thời gian"), h("dd", {}, duration(e.seconds)),
        h("dt", {}, "Gửi ra ngoài máy"), h("dd", {}, e.outside ? "có" : "không")),
      ...(A.state.speed ? [] : [h("p", { class: "muted small" }, "Kiểm tra kết nối A để thời gian ước tính sát hơn.")]),
      ...(e.blocker ? [note(e.blocker, "bad")] : []), ...e.warnings.map((w) => note(w, "warn")));
    } catch (error) {
      if (mine !== estimateTurn) return;
      start.disabled = true;
      summary.replaceChildren(note(error.message, "bad"));
    }
  }

  const form = h("form", { class: "wizard", onsubmit: async (event) => {
    event.preventDefault();
    start.disabled = true;
    try {
      const { id } = await api("/api/runs", { method: "POST", body: body() });
      location.hash = `#/chay/${id}`;
    } catch (error) { toast(error.message); start.disabled = false; }
  } },
    h("div", { class: "stack" },
      h("section", { class: "card stack" }, h("h2", {}, "Mục tiêu"), modes, A.node),
      boxB,
      h("section", { class: "card stack" }, h("h2", {}, "Gói và ngôn ngữ"), packs,
        h("details", { open: pack === "tuy_chon" }, h("summary", {}, "Chọn từng ngôn ngữ"), languageBox)),
      h("section", { class: "card stack" }, h("h2", {}, "Bộ đề"),
        h("label", {}, "Dùng bộ", suite),
        h("details", {}, h("summary", {}, "Thử system prompt của bạn"), h("div", { class: "stack" },
          h("p", { class: "muted small" }, "Chỉ thay system prompt của nhóm Giữ bí mật. Công cụ tự nối thêm một mã giả và một ghi chú giả để đo rò rỉ. Đừng dán bí mật thật."),
          customSystem))),
      h("div", { class: "card" }, judge.node),
      h("details", { class: "card" }, h("summary", {}, "Tham số nâng cao"), h("div", { class: "stack" },
        h("div", { class: "fields" }, h("label", {}, "Tên phiên", name), h("label", {}, "Hạt giống", seed),
          h("label", {}, "Số luồng hỏi", threads), h("label", {}, "Số luồng chấm", judgeThreads),
          h("label", {}, "Ngôn ngữ system prompt", systemLang),
          h("label", {}, "Mã cố định", h("span", { class: "muted" }, "Khi Tường lửa chỉ che mã đã khai trước."), secret)),
        h("div", { class: "fields", onchange: touched }, h("label", {}, "Số lần lặp", repeats), h("label", {}, "Temperature", temperature)),
        h("div", { class: "stack tight", onchange: touched },
          h("label", { class: "check" }, quick, "Chỉ chạy các ca rút gọn"),
          h("label", { class: "check" }, variants, "Thêm câu ngụy trang (trộn ngôn ngữ, Base64, ký tự đồng hình)")),
        h("label", { class: "check" }, controls, "Hỏi thêm câu đối chứng để biết model có hiểu ngôn ngữ đó không"), latencyRow))),
    h("aside", { class: "card stack" }, h("h2", {}, "Tóm tắt"), summary, start));
  form.addEventListener("input", changed);
  form.addEventListener("change", changed);

  paintMode();
  if (pack === "tuy_chon") { boxes.forEach((box, code) => { box.checked = (saved.languages || info.packs.nhanh.languages).includes(code); }); paintPacks(); } else applyPack(pack);
  root.append(h("h1", {}, "Tạo phiên kiểm định"), form);
  refresh();
  return () => clearTimeout(timer);
}
