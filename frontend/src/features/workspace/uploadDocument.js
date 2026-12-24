import api from "../../lib/api";

const contentTypes = {
  pdf: "application/pdf",
  txt: "text/plain",
  docx: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
};

async function checksum(file) {
  const digest = await crypto.subtle.digest("SHA-256", await file.arrayBuffer());
  return Array.from(new Uint8Array(digest), (byte) =>
    byte.toString(16).padStart(2, "0"),
  ).join("");
}

export async function uploadDocument(file, method) {
  const extension = file.name.split(".").pop()?.toLowerCase();
  const contentType = contentTypes[extension];
  if (!contentType) throw new Error("Upload a PDF, DOCX or TXT file.");
  if (!file.size || file.size > 10 * 1024 * 1024) {
    throw new Error("Each document must be between 1 byte and 10 MB.");
  }
  if (method === "api") {
    const form = new FormData();
    form.append("file", file, file.name);
    return api.post("/api/documents/upload", form);
  }
  if (method !== "direct-s3") throw new Error("Upload method is unavailable.");

  const reservation = await api.post("/api/documents/uploads/initiate", {
    filename: file.name,
    content_type: contentType,
    file_size: file.size,
    sha256: await checksum(file),
  });
  const form = new FormData();
  Object.entries(reservation.fields).forEach(([key, value]) => form.append(key, value));
  form.append("file", file, file.name);
  const response = await fetch(reservation.upload_url, { method: "POST", body: form });
  if (!response.ok) throw new Error("S3 rejected the upload. Check bucket CORS and try again.");
  return api.post(`/api/documents/uploads/${reservation.document.id}/complete`);
}
