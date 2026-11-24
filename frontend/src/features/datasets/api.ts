import { request } from "../../lib/http";
import type { DatasetVersion } from "./types";

// Upload CSV thành dataset mới hoặc version mới; trình duyệt tự tạo multipart boundary.
export function uploadCsv(
  file: File,
  datasetId?: string,
  signal?: AbortSignal,
) {
  const body = new FormData();
  body.append("file", file);
  const path = datasetId
    ? `/datasets/${encodeURIComponent(datasetId)}/versions`
    : "/datasets";
  return request<DatasetVersion>(path, { method: "POST", body, signal });
}

// Lấy đúng phiên bản đã chọn; không giả định đây là version mới nhất trên server.
export function getVersion(
  datasetId: string,
  version: number,
  signal?: AbortSignal,
) {
  return request<DatasetVersion>(
    `/datasets/${encodeURIComponent(datasetId)}/versions/${version}`,
    { signal },
  );
}
