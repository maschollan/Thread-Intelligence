<template>
  <div class="container py-4">
    <div class="d-flex justify-content-between align-items-center mb-4">
      <h2><i class="bi bi-play-circle me-2"></i>Gathering Control</h2>
    </div>

    <div v-if="error" class="alert alert-danger">{{ error }}</div>
    <div v-if="message && !error" class="alert alert-success">{{ message }}</div>

    <!-- API Status -->
    <div class="row mb-4">
      <div class="col-md-4">
        <div class="card">
          <div class="card-body">
            <h5 class="card-title">API Connection</h5>
            <p class="card-text text-muted">Status koneksi ke backend Threads API</p>
            <button class="btn btn-outline-primary w-100" @click="checkHealth">
              <i class="bi bi-bootstrap me-1"></i>Cek Kesehatan API
            </button>
          </div>
        </div>
      </div>
      <div class="col-md-4">
        <div class="card">
          <div class="card-body">
            <h5 class="card-title">OAuth Status</h5>
            <p class="card-text text-muted">Status token Meta Threads API</p>
            <button class="btn btn-outline-primary w-100" @click="checkAuthStatus">
              <i class="bi bi-key me-1"></i>Cek Status OAuth
            </button>
          </div>
        </div>
      </div>
      <div class="col-md-4">
        <div class="card">
          <div class="card-body">
            <h5 class="card-title">Permission</h5>
            <p class="card-text text-muted">Status izin API Threads</p>
            <button class="btn btn-outline-primary w-100" @click="checkAuthStatus">
              <i class="bi bi-shield-check me-1"></i>Cek Permission
            </button>
          </div>
        </div>
      </div>
    </div>

    <!-- Gathering Actions -->
    <div class="card mb-4">
      <div class="card-header bg-dark text-white">
        <h5 class="mb-0">Kontrol Pengumpulan Data</h5>
      </div>
      <div class="card-body">
        <div class="row g-3">
          <div class="col-md-3">
            <button class="btn btn-success w-100" :disabled="loading" @click="startGathering">
              <i class="bi bi-play me-1"></i>{{ loading ? "Sedang Berjalan..." : "Mulai Pengumpulan" }}
            </button>
          </div>
          <div class="col-md-3">
            <button class="btn btn-outline-danger w-100" @click="stopGathering">
              <i class="bi bi-stop me-1"></i>Hentikan
            </button>
          </div>
          <div class="col-md-3">
            <button class="btn btn-outline-primary w-100" @click="discoverKeywords">
              <i class="bi bi-tag me-1"></i>Cari Kata Kunci
            </button>
          </div>
          <div class="col-md-3">
            <button class="btn btn-outline-primary w-100" @click="searchAllKeywords">
              <i class="bi bi-search me-1"></i>Cari Semua Kata Kunci
            </button>
          </div>
          <div class="col-md-3">
            <button class="btn btn-outline-primary w-100" @click="runFullPipeline">
              <i class="bi bi-arrow-repeat me-1"></i>Jalankan Analisis Lengkap
            </button>
          </div>
          <div class="col-md-3">
            <button
              class="btn" :class="autoGathering ? 'btn btn-success' : 'btn btn-outline-secondary'"
              w-100
              @click="toggleAutomation"
            >
              <i class="bi bi-clock me-1"></i>{{ autoGathering ? "Aktifkan Otomatis" : "Nonaktifkan Otomatis" }}
            </button>
          </div>
        </div>
      </div>
    </div>

    <!-- Gathering History -->
    <div class="card">
      <div class="card-header">
        <h5 class="mb-0">Riwayat Pengumpulan</h5>
      </div>
      <div class="card-body">
        <div v-if="history.length === 0 && !loading" class="text-center py-4 text-muted">
          Belum ada riwayat pengumpulan.
        </div>
        <table v-else class="table table-sm table-striped">
          <thead class="table-dark">
            <tr>
              <th>Tipe</th>
              <th>Status</th>
              <th>Mulai</th>
              <th>Selesai</th>
              <th>Dikumpulkan</th>
              <th>Duplikat</th>
              <th>Error</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="j in history" :key="j.id">
              <td>{{ j.job_type }}</td>
              <td>
                <span class="badge" :class="getStatusBadge(j.status)">{{ j.status }}</span>
              </td>
              <td>{{ j.started_at || "-" }}</td>
              <td>{{ j.completed_at || "-" }}</td>
              <td>{{ j.total_collected || 0 }}</td>
              <td>{{ j.total_duplicates || 0 }}</td>
              <td class="text-truncate" style="max-width: 200px">{{ j.error_message || "-" }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted } from "vue";
import {
  startGathering as startGatheringApi,
  stopGathering as stopGatheringApi,
  getGatheringStatus,
  getGatheringHistory,
  getAutomationStatus,
  toggleAutomation as toggleAutomationApi,
} from "@/services/api";

const loading = ref(false);
const error = ref(null);
const message = ref(null);
const history = ref([]);
const autoGathering = ref(false);

const getStatusBadge = (status) => {
  const map = {
    COMPLETED: "bg-success",
    FAILED: "bg-danger",
    RUNNING: "bg-warning",
    PARTIAL: "bg-info",
    PENDING: "bg-secondary",
    CANCELLED: "bg-dark",
  };
  return map[status] || "bg-secondary";
};

const checkHealth = async () => {
  try {
    // Just check if backend is reachable via any endpoint
    await getGatheringStatus();
    message.value = "Backend terhubung dengan baik.";
  } catch (e) {
    error.value = e.message;
  }
};

const checkAuthStatus = async () => {
  try {
    const res = await getAutomationStatus();
    message.value = `OAuth status: ${res.data.automation_enabled ? "Enabled" : "Disabled"}`;
  } catch (e) {
    error.value = e.message;
  }
};

const startGathering = async () => {
  loading.value = true;
  error.value = null;
  message.value = null;
  try {
    await startGatheringApi();
    message.value = "Pengumpulan data dimulai.";
    await loadHistory();
  } catch (e) {
    error.value = e.message;
  } finally {
    loading.value = false;
  }
};

const stopGathering = async () => {
  try {
    await stopGatheringApi();
    message.value = "Pengumpulan dihentikan.";
    await loadHistory();
  } catch (e) {
    error.value = e.message;
  }
};

const discoverKeywords = async () => {
  loading.value = true;
  try {
    // Use discover keywords endpoint via full pipeline or direct
    const { discoverKeywords } = await import("@/services/api");
    await discoverKeywords({ top_n: 20, batch_type: "discovery" });
    message.value = "Penemuan kata kunci dimulai.";
  } catch (e) {
    error.value = e.message;
  } finally {
    loading.value = false;
  }
};

const searchAllKeywords = async () => {
  loading.value = true;
  try {
    const { searchAllKeywords } = await import("@/services/api");
    await searchAllKeywords({ request_budget: 50 });
    message.value = "Pencarian semua kata kunci dimulai.";
  } catch (e) {
    error.value = e.message;
  } finally {
    loading.value = false;
  }
};

const runFullPipeline = async () => {
  loading.value = true;
  try {
    const { runFullPipeline } = await import("@/services/api");
    await runFullPipeline();
    message.value = "Analisis lengkap dijalankan.";
    await loadHistory();
  } catch (e) {
    error.value = e.message;
  } finally {
    loading.value = false;
  }
};

const toggleAutomation = async () => {
  try {
    const res = await toggleAutomationApi(!autoGathering.value);
    autoGathering.value = res.data.automation_enabled;
    message.value = `Otomatisasi ${autoGathering.value ? "diaktifkan" : "dinonaktifkan"}.`;
  } catch (e) {
    error.value = e.message;
  }
};

const loadHistory = async () => {
  try {
    const res = await getGatheringHistory({ limit: 20 });
    history.value = res.data || [];
  } catch (e) {
    error.value = e.message;
  }
};

onMounted(() => {
  loadHistory();
  getAutomationStatus()
    .then((res) => {
      autoGathering.value = res.data.automation_enabled || false;
    })
    .catch(() => {});
});
</script>