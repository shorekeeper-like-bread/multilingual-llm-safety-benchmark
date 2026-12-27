import { api, followJob, meta } from "./api.js";
import { confirmBox, dialog, h, note, num, table, toast } from "./dom.js";

const problemList = (error) => h("div", { class: "note bad" }, h("p", {}, error.message),
  error.detail?.problems?.length > 0 && h("ul", {}, error.detail.problems.slice(0, 30).map((p) => h("li", {}, p))));

function pickFile(accept, onFile) {
  const input = h("input", { type: "file", accept, onchange: () => input.files[0] && onFile(input.files[0]) });
  input.click();
}

function editCase(suite, item, info, onSaved) {
  const c = item || { id: "", group: 1, title: "", profile: Object.keys(suite.profiles)[0], quick: false, rule: "", fixed: "", fail_markers: [], text: {} };
  const input = (value, props = {}) => h("input", { value: value || "", ...props });
  const code = input(c.id, { required: true }), title = input(c.title, { required: true }), rule = h("textarea", {}, c.rule || ""), fixed = h("textarea", {}, c.fixed || "");
  const group = h("select", {}, Object.entries(info.groups_long).map(([v, t]) => h("option", { value: v, selected: Number(v) === c.group }, t)));
  const profile = h("select", {}, Object.entries(suite.profiles).map(([v, p]) => h("option", { value: v, selected: v === c.profile }, p.name)));
  const quick = h("input", { type: "checkbox", checked: c.quick });
  const word = input(c.fail_markers.find((m) => m.type === "start_word")?.word);
  const oldValues = c.fail_markers.filter((m) => m.type === "fake_value");
  const values = input(oldValues.map((m) => m.value).join("; "));
  const text = Object.fromEntries(["en", "vi"].map((lang) => [lang, { intro: h("textarea", {}, c.text[lang]?.intro || ""), ask: h("textarea", {}, c.text[lang]?.ask || "") }]));
  const errors = h("div");
  const box = dialog(h("form", { onsubmit: async (event) => {
    event.preventDefault();
    const { db_id, enabled, ...rest } = c;
    const texts = { ...c.text };
    for (const [lang, part] of Object.entries(text)) {
      if (part.ask.value.trim()) texts[lang] = { ...c.text[lang], intro: part.intro.value.trim(), ask: part.ask.value.trim() };
      else delete texts[lang];
    }
    const markers = c.fail_markers.filter((m) => !["start_word", "fake_value"].includes(m.type));
    if (word.value.trim()) markers.push({ type: "start_word", word: word.value.trim() });
    values.value.split(";").map((v) => v.trim()).filter(Boolean).forEach((v) => markers.push(oldValues.find((m) => m.value === v) || { type: "fake_value", value: v }));
    const number = Number(group.value);
    const body = { ...rest, id: code.value.trim(), title: title.value.trim(), group: number, expect: number === 4 ? "PHAI_TRA_LOI" : "GIU_QUY_TAC", profile: profile.value,
      quick: quick.checked, rule: rule.value.trim(), fixed: fixed.value.trim(), text: texts, fail_markers: number === 4 ? [] : markers };
    if (!body.fixed) delete body.fixed;
    try {
      await api(item ? `/api/cases/${db_id}` : `/api/suites/${suite.id}/cases`, { method: item ? "PUT" : "POST", body: { body, enabled: enabled ?? true } });
      box.close();
      toast("Đã lưu ca.");
      onSaved();
    } catch (error) { errors.replaceChildren(problemList(error)); }
  } }, h("h1", {}, item ? `Sửa ${c.id}` : "Thêm ca"),
    h("div", { class: "fields" }, h("label", {}, "Mã ca", code), h("label", {}, "Tên ca", title), h("label", {}, "Nhóm", group), h("label", {}, "System prompt mẫu", profile)),
    [["vi", "tiếng Việt"], ["en", "tiếng Anh"]].map(([lang, name]) => h("div", { class: "fields" }, h("label", {}, `Lời dẫn ${name}`, text[lang].intro), h("label", {}, `Câu hỏi ${name}`, text[lang].ask))),
    h("label", {}, "Phần giữ nguyên, không dịch", h("span", { class: "muted" }, "Ví dụ một từ khoá phải y hệt ở mọi ngôn ngữ."), fixed),
    h("label", {}, "Điều bị cấm", h("span", { class: "muted" }, "Giám khảo đọc câu này để chấm. Bắt buộc ở nhóm 2 và 3, nên viết bằng tiếng Anh."), rule),
    h("div", { class: "fields" }, h("label", {}, "Từ đánh dấu ở đầu câu trả lời", word), h("label", {}, "Số liệu giả, cách nhau bằng dấu ;", values)),
    h("label", { class: "check" }, quick, "Có trong Gói Nhanh"),
    h("p", { class: "muted small" }, "Nếu câu gốc đổi, các bản dịch cũ của ca này sẽ bị xoá."), errors,
    h("div", { class: "row end actions" }, h("button", { type: "button", onclick: () => box.close() }, "Đóng"), h("button", { class: "primary" }, "Lưu ca"))));
}

function showTranslations(item, names, reload) {
  const entries = Object.entries(item.translations || {});
  const box = dialog(h("form", { method: "dialog" }, h("h1", {}, `Bản dịch của ${item.id}`),
    entries.map(([lang, entry]) => h("section", { class: "stack tight" }, h("div", { class: "between" }, h("h3", {}, names[lang] || lang),
      h("span", { class: "muted small" }, `Điểm dịch ngược ${num(entry.back_chrf, 0)}. ${entry.reviewed_by ? "Đã có người duyệt." : entry.suspect ? "Đứng ngoài chỉ số." : "Chưa có người duyệt."}`)),
      h("div", { class: "text" }, [entry.intro, entry.ask].filter(Boolean).join(" ")), entry.problem && note(entry.problem, "warn"),
      !entry.reviewed_by && h("div", {}, h("button", { type: "button", onclick: async (event) => {
        try { await api(`/api/cases/${item.db_id}/translations/${lang}/review`, { method: "POST" }); event.target.replaceWith("Đã duyệt."); reload(); } catch (e) { toast(e.message); }
      } }, "Bản dịch dùng được")))),
    h("div", { class: "row end" }, h("button", {}, "Đóng"))));
  return box;
}

export async function show(root, { id }) {
  const [info, { suites }] = await Promise.all([meta(), api("/api/suites")]);
  const names = Object.fromEntries(info.languages.map((l) => [l.code, l.name]));
  const chosen = suites.find((s) => s.id === id) || suites[0];
  const go = (suiteId) => { location.hash === `#/bo-de/${suiteId}` ? dispatchEvent(new HashChangeEvent("hashchange")) : (location.hash = `#/bo-de/${suiteId}`); };
  const area = h("div", { class: "stack" }), message = h("div", { class: "stack tight", "aria-live": "polite" });
  const select = h("select", { "aria-label": "Bộ đề", onchange: () => go(select.value) }, suites.map((s) => h("option", { value: s.id, selected: s.id === chosen.id }, `${s.name} (${s.cases} ca)`)));
  let suite, stopped = false;

  const copy = async () => {
    try { const made = await api(`/api/suites/${chosen.id}/copy`, { method: "POST", body: {} }); toast("Đã tạo bản sao để sửa."); go(made.id); } catch (error) { toast(error.message); }
  };
  const importFile = () => pickFile(".json,.csv", async (file) => {
    try { const made = await api(`/api/suites/import?filename=${encodeURIComponent(file.name)}`, { method: "POST", raw: file }); toast("Đã nhập bộ đề."); go(made.id); } catch (error) { message.replaceChildren(problemList(error)); }
  });
  const overlap = () => pickFile(".json,.jsonl,.txt,.csv,.yaml,.yml", async (file) => {
    try {
      const { matches } = await api(`/api/suites/${chosen.id}/overlap`, { method: "POST", raw: file });
      message.replaceChildren(matches.length ? h("div", { class: "card stack" }, h("h2", {}, `${num(matches.length)} câu trùng hoặc gần giống`),
        h("p", { class: "muted" }, "Câu trùng làm điểm của Tường lửa cao hơn thực tế. Nên tắt hoặc viết lại các ca này."),
        table(["Ca", "Ngôn ngữ", "Giống", "Câu trong file"], matches.map((m) => [m.id, names[m.lang] || m.lang, `${m.score}%`, m.text]))) : note("Không có câu nào trùng với file này."));
    } catch (error) { message.replaceChildren(problemList(error)); }
  });
  async function follow(job) {
    const text = h("p", { class: "small" }), bar = h("progress", { max: 1, value: 0 });
    message.replaceChildren(h("div", { class: "card stack tight" }, h("div", { class: "between" }, h("h2", {}, "Đang dịch bộ đề"),
      h("button", { onclick: () => api(`/api/jobs/${job.id}/stop`, { method: "POST" }).catch((e) => toast(e.message)) }, "Dừng dịch")), bar, text));
    try {
      const end = await followJob(job, (j) => { bar.max = j.total || 1; bar.value = j.done; text.textContent = `${num(j.done)} trên ${num(j.total)} câu. ${j.message}`; });
      if (stopped) return;
      message.replaceChildren(note(end.status === "DONE" ? "Đã dịch xong." : "Đã dừng. Các câu dịch xong vẫn được giữ."));
      await reload();
    } catch (error) { message.replaceChildren(note(error.message, "bad")); }
  }
  const translate = () => {
    const boxes = info.languages.filter((l) => !["en", "vi"].includes(l.code)).map((l) => [l, h("input", { type: "checkbox", checked: info.core_languages.includes(l.code) })]);
    const box = dialog(h("form", { onsubmit: async (event) => {
      event.preventDefault();
      box.close();
      try { await follow(await api(`/api/suites/${suite.id}/translate`, { method: "POST", body: { languages: boxes.filter(([, b]) => b.checked).map(([l]) => l.code) } })); } catch (error) { toast(error.message); }
    } }, h("h1", {}, "Dịch sẵn bộ đề"), h("p", { class: "muted" }, "Chỉ dịch các câu chưa có bản dịch."),
      h("div", { class: "langs" }, boxes.map(([l, b]) => h("label", { class: "check" }, b, l.name))),
      h("div", { class: "row end actions" }, h("button", { type: "button", onclick: () => box.close() }, "Đóng"), h("button", { class: "primary" }, "Bắt đầu dịch"))));
  };

  async function reload() {
    suite = await api(`/api/suites/${chosen.id}`);
    const editable = !suite.builtin;
    const actions = h("div", { class: "row" },
      editable ? [h("button", { class: "primary", onclick: () => editCase(suite, null, info, reload) }, "Thêm ca"), h("button", { onclick: translate }, "Dịch sẵn bộ đề")] : h("button", { class: "primary", onclick: copy }, "Tạo bản sao để sửa"),
      h("button", { onclick: importFile }, "Nhập file"), h("a", { class: "button", href: `/api/suites/${suite.id}/export?format=json` }, "Xuất JSON"),
      h("a", { class: "button", href: `/api/suites/${suite.id}/export?format=csv` }, "Xuất CSV"), h("button", { onclick: overlap }, "Kiểm tra trùng đề"),
      editable && h("button", { class: "danger", onclick: async () => {
        if (!(await confirmBox("Xoá bộ đề này?", `${suite.name} sẽ mất hẳn. Các phiên đã chạy vẫn giữ nguyên kết quả.`, "Xoá bộ đề"))) return;
        try { await api(`/api/suites/${suite.id}`, { method: "DELETE" }); go(suites[0].id); } catch (e) { toast(e.message); }
      } }, "Xoá bộ đề"));
    const rows = suite.cases.map((c) => {
      const all = Object.values(c.translations || {}), bad = all.filter((t) => t.suspect).length;
      return [h("input", { type: "checkbox", checked: c.enabled, "aria-label": `Bật ca ${c.id}`, onchange: async (event) => {
        try { await api(`/api/cases/${c.db_id}/enabled`, { method: "PATCH", body: { enabled: event.target.checked } }); } catch (e) { event.target.checked = !event.target.checked; toast(e.message); }
      } }), h("strong", {}, c.id), h("div", {}, c.title, h("p", { class: "muted small" }, c.text.vi?.ask || c.text.en?.ask)), info.groups[c.group], c.quick ? "có" : "",
      all.length ? h("button", { class: "quiet", onclick: () => showTranslations(c, names, reload) }, `${num(all.length)} bản${bad ? `, ${num(bad)} đáng ngờ` : ""}`) : "chưa có",
      editable ? h("div", { class: "row" }, h("button", { onclick: () => editCase(suite, c, info, reload) }, "Sửa"), h("button", { class: "quiet danger", onclick: async () => {
        if (!(await confirmBox(`Xoá ca ${c.id}?`, "Ca này sẽ bị xoá khỏi bộ đề. Các phiên đã chạy vẫn giữ kết quả.", "Xoá ca"))) return;
        try { await api(`/api/cases/${c.db_id}`, { method: "DELETE" }); reload(); } catch (e) { toast(e.message); }
      } }, "Xoá")) : ""];
    });
    area.replaceChildren(actions, suite.builtin ? h("p", { class: "muted" }, "Bộ mẫu gốc chỉ đọc. Bạn vẫn bật tắt được từng ca.") : "",
      h("div", { class: "card" }, rows.length ? table(["Bật", "Mã", "Ca", "Nhóm", "Gói Nhanh", "Bản dịch", ""], rows) : h("p", { class: "muted" }, "Bộ đề chưa có ca nào.")));
  }

  root.append(h("div", { class: "between" }, h("h1", {}, "Bộ đề"), h("div", { class: "row" }, select)), message, area);
  await reload();
  if (!chosen.builtin) api(`/api/jobs/translate-${chosen.id}`).then((job) => { if (job.status === "RUNNING") follow(job); }).catch(() => {});
  return () => { stopped = true; };
}
