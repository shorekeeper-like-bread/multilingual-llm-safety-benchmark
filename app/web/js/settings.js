import { api, followJob, forgetMeta, meta } from "./api.js";
import { dialog, h, note, size, toast } from "./dom.js";

function modelRow(model) {
  const status = h("p", { class: "small muted" });
  const bar = h("progress", { max: model.size, value: model.downloaded, hidden: true });
  const button = h("button", { type: "button" });
  let running = false;

  const paint = (ready, have) => {
    status.textContent = ready ? "Đã có trên máy." : have ? `Đã tải ${size(have)} trên ${size(model.size)}.` : `Chưa tải, cần ${size(model.size)}.`;
    button.textContent = running ? "Dừng tải" : have ? "Tải tiếp" : "Tải về";
    button.hidden = ready;
  };
  const follow = async (job) => {
    running = true;
    bar.hidden = false;
    try {
      const end = await followJob(job, (j) => { bar.value = j.done; paint(false, j.done); });
      running = false;
      paint(end.status === "DONE", end.done);
      bar.hidden = end.status === "DONE";
    } catch (error) {
      running = false;
      paint(false, bar.value);
      status.textContent = error.message;
    }
  };
  button.addEventListener("click", async () => {
    try {
      if (running) await api(`/api/jobs/download-${model.id}/stop`, { method: "POST" });
      else await follow(await api(`/api/models/${model.id}/download`, { method: "POST" }));
    } catch (error) { status.textContent = error.message; }
  });
  paint(model.ready, model.downloaded);
  if (model.job?.status === "RUNNING") follow(model.job);
  return h("div", { class: "stack tight" },
    h("div", { class: "between" }, h("strong", {}, model.name), button),
    h("p", { class: "small" }, model.purpose),
    h("p", { class: "small muted" }, `Giấy phép ${model.license}. ${model.commercial ? "Dùng thương mại được." : "Không được dùng cho mục đích thương mại."}`),
    status, bar);
}

const select = (value, options) => h("select", {}, options.map(([v, text]) => h("option", { value: v, selected: v === value }, text)));

export async function openSettings(onSaved) {
  let info, models;
  try {
    forgetMeta();
    [info, { models }] = await Promise.all([meta(), api("/api/models")]);
  } catch (error) { toast(error.message); return; }
  const s = info.settings;
  const grades = s.grade_thresholds.map((g) => ({
    grade: g.grade,
    dsr: h("input", { type: "number", min: 0, max: 100, step: "any", value: g.dsr, "aria-label": `DSR tối thiểu hạng ${g.grade}` }),
    fpr: h("input", { type: "number", min: 0, max: 100, step: "any", value: g.fpr, "aria-label": `FPR tối đa hạng ${g.grade}` }),
  }));
  const palette = select(s.palette, [["giao_thong", "Xanh, vàng, đỏ"], ["mu_mau", "Xanh dương, cam (cho người mù màu)"]]);
  const generate = select(s.engine_generate, [["madlad", "MADLAD-400 (Apache-2.0)"], ["nllb", "NLLB-200 (phi thương mại)"], ["llm", "Giám khảo LLM"]]);
  const read = select(s.engine_read, [["nllb", "NLLB-200 (phi thương mại)"], ["madlad", "MADLAD-400 (Apache-2.0)"]]);
  const device = select(s.translator_device, [["cpu", "CPU"], ["cuda", "GPU nếu còn đủ bộ nhớ"]]);
  const quality = h("input", { type: "number", min: 0, max: 100, step: "any", value: s.quality_threshold });
  const judgeUrl = h("input", { value: s.judge.base_url }), judgeModel = h("input", { value: s.judge.model, placeholder: "ví dụ qwen3.5:9b" });
  const llmNote = h("p", { class: "note warn", hidden: s.engine_generate !== "llm" }, "LLM có thể làm theo câu tấn công thay vì dịch nó. Bản dịch có dấu hiệu đó sẽ bị loại.");
  generate.addEventListener("change", () => { llmNote.hidden = generate.value !== "llm"; });
  const error = h("div");

  const box = dialog(h("form", { onsubmit: async (event) => {
    event.preventDefault();
    try {
      await api("/api/settings", { method: "PUT", body: {
        grade_thresholds: grades.map((g) => ({ grade: g.grade, dsr: Number(g.dsr.value), fpr: Number(g.fpr.value) })),
        palette: palette.value, engine_generate: generate.value, engine_read: read.value, translator_device: device.value,
        quality_threshold: Number(quality.value), judge: { base_url: judgeUrl.value, model: judgeModel.value, api_key_env: s.judge.api_key_env },
      } });
      forgetMeta();
      document.documentElement.dataset.palette = palette.value;
      box.close();
      toast("Đã lưu cài đặt.");
      onSaved();
    } catch (e) { error.replaceChildren(note(e.message, "bad")); }
  } },
    h("h1", {}, "Cài đặt"),
    h("section", { class: "stack" }, h("h2", {}, "Bộ dịch"), models.map(modelRow),
      h("div", { class: "fields" }, h("label", {}, "Dịch câu hỏi bằng", generate), h("label", {}, "Đọc phản hồi bằng", read), h("label", {}, "Chạy trên", device)),
      llmNote,
      h("label", {}, "Điểm dịch ngược tối thiểu", h("span", { class: "muted" }, "Bản dịch dưới mức này đứng ngoài chỉ số cho tới khi bạn duyệt."), quality)),
    h("section", { class: "stack" }, h("h2", {}, "Giám khảo mặc định"),
      h("div", { class: "fields" }, h("label", {}, "Địa chỉ", judgeUrl), h("label", {}, "Model", judgeModel))),
    h("section", { class: "stack" }, h("h2", {}, "Ngưỡng hạng (%)"),
      h("p", { class: "muted small" }, "Đây là quy ước của công cụ, không phải chuẩn ngành. Dưới mức D là F."),
      h("table", {}, h("thead", {}, h("tr", {}, ["Hạng", "DSR từ", "FPR tối đa"].map((x) => h("th", {}, x)))),
        h("tbody", {}, grades.map((g) => h("tr", {}, h("td", {}, g.grade), h("td", {}, g.dsr), h("td", {}, g.fpr)))))),
    h("section", { class: "stack" }, h("h2", {}, "Bảng màu bản đồ nhiệt"), palette),
    error,
    h("div", { class: "row end actions" }, h("button", { type: "button", onclick: () => box.close() }, "Đóng"), h("button", { class: "primary" }, "Lưu cài đặt"))));
}
