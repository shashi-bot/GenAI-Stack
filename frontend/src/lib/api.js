import axios from "axios";

const baseURL = import.meta.env.VITE_API_URL || "http://localhost:8000";
const raw = axios.create({ baseURL, withCredentials: true });
const api = axios.create({ baseURL, withCredentials: true });
let accessToken = null;
let refreshPromise = null;

export function setAccessToken(token) {
  accessToken = token;
}

export function getAccessToken() {
  return accessToken;
}

api.interceptors.request.use((config) => {
  if (accessToken) config.headers.Authorization = `Bearer ${accessToken}`;
  return config;
});

api.interceptors.response.use(
  (response) => response.data,
  async (error) => {
    const request = error.config;
    if (
      error.response?.status !== 401 ||
      request?._retried ||
      request?.url?.startsWith("/api/auth/")
    ) {
      return Promise.reject(error);
    }
    request._retried = true;
    try {
      refreshPromise ||= raw.post("/api/auth/refresh").finally(() => {
        refreshPromise = null;
      });
      const response = await refreshPromise;
      setAccessToken(response.data.access_token);
      request.headers.Authorization = `Bearer ${accessToken}`;
      return api(request);
    } catch (refreshError) {
      setAccessToken(null);
      window.dispatchEvent(new Event("genai:session-expired"));
      return Promise.reject(refreshError);
    }
  },
);

export { raw };
export default api;
