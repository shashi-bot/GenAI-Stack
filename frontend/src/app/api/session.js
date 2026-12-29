import { createCipheriv, createDecipheriv, createHash, randomBytes } from "node:crypto";

const cookieName = process.env.NODE_ENV === "production"
  ? "__Secure-genai_access"
  : "genai_access";
const maxAgeSeconds = 29 * 60;

function key() {
  const secret = process.env.BFF_SESSION_KEY;
  if (!secret || secret.length < 32) {
    throw new Error("BFF_SESSION_KEY must contain at least 32 characters");
  }
  return createHash("sha256").update(secret).digest();
}

export function readAccessToken(request) {
  const raw = request.headers.get("cookie")?.split(";")
    .map((part) => part.trim())
    .find((part) => part.startsWith(`${cookieName}=`))
    ?.slice(cookieName.length + 1);
  if (!raw) return null;
  try {
    const data = Buffer.from(raw, "base64url");
    if (data.length < 29) return null;
    const iv = data.subarray(0, 12);
    const tag = data.subarray(12, 28);
    const encrypted = data.subarray(28);
    const decipher = createDecipheriv("aes-256-gcm", key(), iv);
    decipher.setAuthTag(tag);
    return Buffer.concat([decipher.update(encrypted), decipher.final()]).toString("utf8");
  } catch {
    return null;
  }
}

export function setAccessCookie(headers, token) {
  const iv = randomBytes(12);
  const cipher = createCipheriv("aes-256-gcm", key(), iv);
  const encrypted = Buffer.concat([cipher.update(token, "utf8"), cipher.final()]);
  const value = Buffer.concat([iv, cipher.getAuthTag(), encrypted]).toString("base64url");
  const secure = process.env.NODE_ENV === "production" ? "; Secure" : "";
  headers.append("set-cookie", `${cookieName}=${value}; HttpOnly; SameSite=Lax; Path=/api; Max-Age=${maxAgeSeconds}${secure}`);
}

export function clearAccessCookie(headers) {
  const secure = process.env.NODE_ENV === "production" ? "; Secure" : "";
  headers.append("set-cookie", `${cookieName}=; HttpOnly; SameSite=Lax; Path=/api; Max-Age=0${secure}`);
}
