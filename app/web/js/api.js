export class ApiError extends Error {
  constructor(status, detail) {
    super(detail?.message || "Máy chủ trả về lỗi không rõ.");
    this.status = status;
    this.detail = detail || {};
  }
}

export async function api(path, { method = "GET", body, raw } = {}) {
  const options = { method, headers: {} };
  if (raw !== undefined) options.body = raw;
  else if (body !== undefined) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  let response;
  try {
    response = await fetch(path, options);
  } catch {
    throw new ApiError(0, { message: "Mất kết nối với phần mềm. Kiểm tra cửa sổ run.bat còn mở không." });
  }
  const type = response.headers.get("content-type") || "";
  const data = type.includes("json") ? await response.json() : await response.text();
  if (!response.ok) throw new ApiError(response.status, typeof data === "object" ? data.detail : null);
  return data;
}

let metaPromise;
export const meta = () => (metaPromise ??= api("/api/meta").catch((error) => { metaPromise = undefined; throw error; }));
export const forgetMeta = () => { metaPromise = undefined; };

// Chạy một việc nền ở máy chủ và báo tiến trình cho tới khi xong.
export async function followJob(job, onChange) {
  while (job.status === "RUNNING") {
    onChange(job);
    await new Promise((r) => setTimeout(r, 700));
    job = await api(`/api/jobs/${job.id}`);
  }
  onChange(job);
  if (job.status === "FAILED") throw new ApiError(500, { message: job.message });
  return job;
}
