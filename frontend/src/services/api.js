import axios from "axios";

const API_BASE = import.meta.env.VITE_API_BASE || "/api/v1";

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

// ------------------------------------------------------------------
// Keywords
// ------------------------------------------------------------------
export const getKeywords = (params) => api.get("/keywords", { params });
export const discoverKeywords = (data) =>
  api.post("/keywords/discover", data);
export const getKeywordPosts = (keywordId) =>
  api.get(`/keywords/${keywordId}/posts`);
export const searchKeyword = (keywordId, params) =>
  api.post(`/keywords/${keywordId}/search`, null, { params });
export const searchAllKeywords = (params) =>
  api.post("/keywords/search-all", null, { params });
export const getSearchJobs = (params) => api.get("/keywords/search-jobs", { params });
export const getSearchJob = (jobId) => api.get(`/keywords/search-jobs/${jobId}`);
export const getKeywordSearchJobs = (keywordId) =>
  api.get(`/keywords/${keywordId}/search-jobs`);

// ------------------------------------------------------------------
// Relationships
// ------------------------------------------------------------------
export const getRelationships = (params) =>
  api.get("/relationships", { params });
export const getRelationshipGraph = (params) =>
  api.get("/relationships/graph", { params });
export const getRelationshipClusters = () =>
  api.get("/relationships/graph/clusters");
export const calculateRelationships = () =>
  api.post("/relationships/calculate");
export const getStrengthClassification = () =>
  api.get("/relationships/classification");

// ------------------------------------------------------------------
// Trends
// ------------------------------------------------------------------
export const getNationalTrends = (params) =>
  api.get("/trends/national", { params });
export const getRegionalTrends = (params) =>
  api.get("/trends/regional", { params });
export const getRegions = () => api.get("/trends/regions");
export const getEmergingTrends = (params) =>
  api.get("/trends/emerging", { params });
export const getTrendTimeline = (params) =>
  api.get("/trends/timeline", { params });
export const getTrendSnapshots = (params) =>
  api.get("/trends/snapshots", { params });
export const getTrendClassification = () =>
  api.get("/trends/classification");

// ------------------------------------------------------------------
// Summaries
// ------------------------------------------------------------------
export const generateSummary = (data) => api.post("/summaries/generate", data);
export const getLatestSummary = (params) =>
  api.get("/summaries/latest", { params });
export const getSummaryTypes = () => api.get("/summaries/types");

// ------------------------------------------------------------------
// Posts
// ------------------------------------------------------------------
export const getPosts = (params) => api.get("/posts", { params });
export const getPostDetail = (postId) => api.get(`/posts/${postId}`);
export const getPostReplies = (postId) =>
  api.get(`/posts/${postId}/replies`);

// ------------------------------------------------------------------
// Gathering
// ------------------------------------------------------------------
export const startGathering = () => api.post("/gathering/start");
export const stopGathering = () => api.post("/gathering/stop");
export const getGatheringStatus = () => api.get("/gathering/status");
export const getGatheringHistory = (params) =>
  api.get("/gathering/history", { params });
export const getGatheringJob = (jobId) => api.get(`/gathering/${jobId}`);

// ------------------------------------------------------------------
// Automation
// ------------------------------------------------------------------
export const getAutomationStatus = () => api.get("/automation/status");
export const toggleAutomation = (enable) =>
  api.post("/automation/toggle", null, { params: { enable } });
export const updateAutomationSettings = (params) =>
  api.put("/automation/settings", null, { params });
export const triggerAutomationJob = (jobId) =>
  api.post(`/automation/trigger/${jobId}`);
export const runFullPipeline = () => api.post("/automation/full-pipeline");

// ------------------------------------------------------------------
// Settings
// ------------------------------------------------------------------
export const getSettings = () => api.get("/settings");
export const updateSettings = (data) => api.put("/settings", data);

// ------------------------------------------------------------------
// Import
// ------------------------------------------------------------------
export const importCSV = (file) => {
  const formData = new FormData();
  formData.append("file", file);
  return api.post("/import/csv", formData, {
    headers: { "Content-Type": "multipart/form-data" },
  });
};
export const importJSON = (file) => {
  const formData = new FormData();
  formData.append("file", file);
  return api.post("/import/json", formData, {
    headers: { "Content-Type": "multipart/form-data" },
  });
};

// ------------------------------------------------------------------
// Auth
// ------------------------------------------------------------------
export const authConnect = () => api.get("/auth/threads/connect");
export const authStatus = () => api.get("/auth/threads/status");
export const authDisconnect = () => api.post("/auth/threads/disconnect");

export default api;
