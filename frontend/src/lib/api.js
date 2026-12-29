import axios from "axios";

const baseURL = "";
const raw = axios.create({ baseURL, withCredentials: true });
const api = axios.create({ baseURL, withCredentials: true });
let refreshPromise = null;

for (const client of [raw, api]) {
  client.defaults.headers.common["X-Requested-With"] = "XMLHttpRequest";
}

export function refreshSession() {
  refreshPromise ||= raw.post("/api/auth/refresh").finally(() => {
    refreshPromise = null;
  });
  return refreshPromise;
}

api.interceptors.response.use(
  (response) => response.data,
  async (error) => {
    const request = error.config;
    if (
      error.response?.status !== 401 ||
      request?._retried ||
      (request?.url?.startsWith("/api/auth/") && request?.url !== "/api/auth/me")
    ) {
      return Promise.reject(error);
    }
    request._retried = true;
    try {
      await refreshSession();
      return api(request);
    } catch (refreshError) {
      window.dispatchEvent(new Event("genai:session-expired"));
      return Promise.reject(refreshError);
    }
  },
);

export { raw };
export default api;
