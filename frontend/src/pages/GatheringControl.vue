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
            <template v-if="authStatus.connected">
              <p class="mb-1">
                <span class="badge bg-success me-1">Terhubung</span>
                <strong v-if="authStatus.username">@{{ authStatus.username }}</strong>
              </p>
              <p class="small text-muted mb-2">
                Token berlaku sampai: {{ formatDate(authStatus.expires_at) }}
              </p>
              <button class="btn btn-outline-danger w-100" @click="disconnectThreads">
                <i class="bi bi-plug me-1"></i>Putuskan Akun Threads
              </button>
            </template>
            <template v-else>
              <p class="card-text text-muted small">
                Hubungkan akun Threads untuk mengaktifkan pencarian kata kunci.
              </p>
              <button
                class="btn btn-primary w-100"
                :disabled="connecting"
                @click="connectThreads"
              >
                <i class="bi bi-threads me-1"></i>
                {{ connecting ? "Mengarahkan..." : "Hubungkan Akun Threads" }}
              </button>
            </template>
            <button class="btn btn-link btn-sm w-100 mt-2" @click="loadAuthStatus">
              <i class="bi bi-arrow-clockwise me-1"></i>Muat ulang status
            </button>
          </div>
        </div>
      </div>
      <div class="col-md-4">
        <div class="card">
          <div class="card-body">
            <h5 class="card-title">Permission</h5>
            <p class="card-text text-muted small">Status izin API Threads</p>
            <template v-if="authStatus.connected">
              <span
                class="badge"
                :class="authStatus.keyword_search_granted ? 'bg-success' : 'bg-warning text-dark'"
              >
                {{ authStatus.keyword_search_granted ? "Keyword search aktif" : "Keyword search belum disetujui" }}
              </span>
              <div class="small text-muted mt-2">
                {{ authStatus.scopes && authStatus.scopes.length ? authStatus.scopes.join(", ") : "Scope tidak tersedia" }}
              </div>
            </template>
            <p v-else class="small text-muted mb-0">Menunggu koneksi OAuth.</p>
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
              class="btn w-100"
              :class="autoGathering ? 'btn-success' : 'btn-outline-secondary'"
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
import { useRoute, useRouter } from "vue-router";
import {
  startGathering as startGatheringApi,
  stopGathering as stopGatheringApi,
  getGatheringStatus,
  getGatheringHistory,
  getAutomationStatus,
  toggleAutomation as toggleAutomationApi,
  authConnect as authConnectApi,
  authStatus as getAuthStatusApi,
  authDisconnect as authDisconnectApi,
} from "@/services/api";

const route = useRoute();
const router = useRouter();

const loading = ref(false);
const connecting = ref(false);
const error = ref(null);
const message = ref(null);
const history = ref([]);
const autoGathering = ref(false);
const authStatus = ref({
  connected: false,
  username: null,
  expires_at: null,
  scopes: [],
  keyword_search_granted: false,
});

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

const formatDate = (value) => {
  if (!value) return "-";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString("id-ID");
};

const loadAuthStatus = async () => {
  try {
    const res = await getAuthStatusApi();
    authStatus.value = res.data || { connected: false, scopes: [] };
  } catch (e) {
    error.value = e.message;
  }
};

const connectThreads = async () => {
  connecting.value = true;
  error.value = null;
  message.value = null;
  try {
    const res = await authConnectApi();
    const authUrl = res.data.auth_url || res.data.authorization_url;
    if (!authUrl) {
      throw new Error("Backend tidak mengembalikan URL OAuth.");
    }
    window.location.href = authUrl;
  } catch (e) {
    error.value = e.message;
  } finally {
    connecting.value = false;
  }
};

const disconnectThreads = async () => {
  if (!confirm("Putuskan akun Threads dari aplikasi ini?")) return;
  error.value = null;
  message.value = null;
  try {
    await authDisconnectApi();
    message.value = "Akun Threads berhasil diputuskan.";
    await loadAuthStatus();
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

const oauthErrorMessages = {
  state_invalid: "Sesi OAuth tidak valid atau sudah kedaluwarsa. Silakan hubungkan ulang.",
  access_denied: "Izin akses Threads ditolak.",
  missing_code: "Kode otorisasi Threads tidak ditemukan.",
  not_configured: "Kredensial Threads belum diisi di backend/.env.",
  token_exchange_failed: "Pertukaran token dengan Threads gagal. Periksa log backend.",
};

onMounted(() => {
  if (route.query.connected === "1") {
    const username = route.query.username ? ` (@${route.query.username})` : "";
    message.value = `Akun Threads${username} berhasil terhubung.`;
    if (route.query.keyword_search === "0") {
      message.value +=
        " Izin keyword search belum disetujui; pencarian hanya mencakup konten yang diizinkan.";
    }
    router.replace({ path: "/gathering" });
  } else if (route.query.oauth_error) {
    error.value =
      oauthErrorMessages[route.query.oauth_error] ||
      "Koneksi OAuth gagal. Silakan coba lagi.";
    router.replace({ path: "/gathering" });
  }

  loadHistory();
  loadAuthStatus();
  getAutomationStatus()
    .then((res) => {
      autoGathering.value = res.data.automation_enabled || false;
    })
    .catch(() => {});
});
</script>