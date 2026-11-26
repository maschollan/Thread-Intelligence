import axios from "axios";

const API_BASE = import.meta.env.VITE_API_BASE || "/api";

const api = axios.create({
  baseURL: API_BASE,
  timeout: 10000,
  headers: {
    "Content-Type": "application/json",
  },
});

// Response error handling: surface backend error messages.
api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response) {
      const msg =
        error.response.data?.detail ||
        error.response.data?.message ||
        `HTTP ${error.response.status}`;
      return Promise.reject(new Error(msg));
    }
    if (error.code === "ECONNREFUSED") {
      return Promise.reject(
        new Error("Tidak dapat terhubung ke backend (pastikan FastAPI berjalan)")
      );
    }
    return Promise.reject(error);
  }
);

/**
 * Health check endpoint (root level, not under /api).
 */
export const getHealth = () => axios.get("/health");

/**
 * Dashboard overview statistics.
 */
export const getOverviewStats = () => api.get("/dashboard/overview");

export default api;
