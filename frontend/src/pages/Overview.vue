<template>
  <div class="overview-page">
    <!-- Header -->
    <div class="d-flex justify-content-between align-items-center mb-4">
      <div>
        <h1 class="h3 mb-0 text-dark">Overview</h1>
        <p class="text-muted mb-0">Ringkasan data dan status aplikasi</p>
      </div>
      <div class="text-end">
        <button class="btn btn-primary" @click="refreshStats">
          <i class="bi bi-arrow-clockwise me-1"></i> Segarkan
        </button>
      </div>
    </div>

    <!-- Alert: API connection status -->
    <div class="alert alert-info mb-4">
      <i class="bi bi-info-circle me-2"></i>
      Status koneksi backend: <strong>{{ apiStatus }}</strong>. 
      <span v-if="apiError" class="text-danger ms-2">{{ apiError }}</span>
    </div>

    <!-- Stat cards -->
    <div class="row g-3 mb-4">
      <div class="col-md-3">
        <div class="card stat-card h-100">
          <div class="card-body">
            <div class="text-muted small text-uppercase fw-bold">Total Posts</div>
            <div class="fs-3 fw-bold">{{ stats.total_posts }}</div>
          </div>
        </div>
      </div>
      <div class="col-md-3">
        <div class="card stat-card h-100">
          <div class="card-body">
            <div class="text-muted small text-uppercase fw-bold">Total Replies</div>
            <div class="fs-3 fw-bold">{{ stats.total_replies }}</div>
          </div>
        </div>
      </div>
      <div class="col-md-3">
        <div class="card stat-card h-100">
          <div class="card-body">
            <div class="text-muted small text-uppercase fw-bold">Unique Keywords</div>
            <div class="fs-3 fw-bold">{{ stats.unique_keywords }}</div>
          </div>
        </div>
      </div>
      <div class="col-md-3">
        <div class="card stat-card h-100">
          <div class="card-body">
            <div class="text-muted small text-uppercase fw-bold">Gathering Sessions</div>
            <div class="fs-3 fw-bold">{{ stats.gathering_sessions }}</div>
          </div>
        </div>
      </div>
    </div>

    <!-- Status info -->
    <div class="row g-3">
      <div class="col-md-6">
        <div class="card h-100">
          <div class="card-header fw-bold">Last Gathering</div>
          <div class="card-body">
            <p class="mb-1">{{ stats.last_gathering || "- (belum ada)" }}</p>
            <p class="text-muted small mb-0">{{ stats.automation_status || "Automation: inactive" }}</p>
          </div>
        </div>
      </div>
      <div class="col-md-6">
        <div class="card h-100">
          <div class="card-header fw-bold">Database</div>
          <div class="card-body">
            <p class="mb-1">SQLite (WAL mode)</p>
            <p class="text-muted small mb-0">Local storage only</p>
          </div>
        </div>
      </div>
    </div>

    <!-- Empty state hint -->
    <div v-if="stats.total_posts === 0" class="mt-5 text-center p-5 border rounded bg-light">
      <i class="bi bi-inbox display-4 text-muted mb-3"></i>
      <h5 class="text-muted">Belum ada data yang terkumpul</h5>
      <p class="text-muted">Gunakan fitur import atau gathering untuk memulai pengumpulan data.</p>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted } from "vue";
import { getHealth, getOverviewStats } from "@/services/api";

const apiStatus = ref("checking");
const apiError = ref(null);
const stats = ref({
  total_posts: 0,
  total_replies: 0,
  unique_keywords: 0,
  gathering_sessions: 0,
  last_gathering: null,
  automation_status: "inactive",
});

const refreshStats = async () => {
  apiStatus.value = "checking";
  try {
    const [healthRes, statsRes] = await Promise.all([
      getHealth(),
      getOverviewStats(),
    ]);
    apiStatus.value =
      healthRes.data?.status === "healthy" ? "online" : "degraded";
    apiError.value = null;
    if (statsRes.data) {
      stats.value = { ...stats.value, ...statsRes.data };
    }
  } catch (error) {
    apiStatus.value = "offline";
    apiError.value = error.message || "Gagal mengambil statistik";
  }
};

onMounted(() => {
  refreshStats();
});
</script>

<style scoped>
.overview-page {
  animation: fadeIn 0.3s ease;
}
@keyframes fadeIn {
  from { opacity: 0; transform: translateY(4px); }
  to { opacity: 1; transform: translateY(0); }
}
.stat-card {
  border: none;
  box-shadow: 0 2px 4px rgba(0,0,0,0.05);
}
.stat-card .fs-3 {
  color: #0d6efd;
}
</style>
