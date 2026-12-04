<template>
  <div class="container py-4">
    <div class="d-flex justify-content-between align-items-center mb-4">
      <h2><i class="bi bi-gear me-2"></i>Settings</h2>
    </div>

    <div v-if="error" class="alert alert-danger">{{ error }}</div>
    <div v-if="message && !error" class="alert alert-success">{{ message }}</div>

    <div class="row">
      <!-- OAuth -->
      <div class="col-md-6">
        <div class="card mb-4">
          <div class="card-header bg-dark text-white">
            <h5 class="mb-0">Threads OAuth Configuration</h5>
          </div>
          <div class="card-body">
            <p class="text-muted small">Konfigurasi OAuth untuk Meta Threads API. Dapatkan APP ID dan APP SECRET dari <a href="https://developers.facebook.com/" target="_blank" rel="noopener">Meta Developer Portal</a>.</p>
            <div class="mb-3">
              <label class="form-label">APP ID</label>
              <input class="form-control" v-model="settings.threads_app_id" placeholder="your_app_id" />
            </div>
            <div class="mb-3">
              <label class="form-label">APP SECRET</label>
              <input class="form-control" type="password" v-model="settings.threads_app_secret" placeholder="your_app_secret" />
            </div>
            <div class="mb-3">
              <label class="form-label">Redirect URI</label>
              <input class="form-control" v-model="settings.threads_redirect_uri" readonly bg-light />
            </div>
            <div class="alert alert-warning small">
              Simpan nilai ini ke berkas `backend/.env` dan restart aplikasi agar berlaku.
            </div>
          </div>
        </div>
      </div>

      <!-- Automation -->
      <div class="col-md-6">
        <div class="card mb-4">
          <div class="card-header bg-dark text-white">
            <h5 class="mb-0">Automation Settings</h5>
          </div>
          <div class="card-body">
            <div class="mb-3 form-check">
              <input class="form-check-input" type="checkbox" id="automationEnabled" v-model="automationEnabled" />
              <label class="form-check-label" for="automationEnabled">Enable automatic gathering</label>
            </div>
            <div class="mb-3">
              <label class="form-label">Gathering Interval (minutes)</label>
              <select class="form-select form-select-sm" v-model="gatheringInterval">
                <option value="5">5 minutes</option>
                <option value="15">15 minutes</option>
                <option value="30">30 minutes</option>
                <option value="60">60 minutes</option>
                <option value="120">120 minutes</option>
              </select>
              <div class="form-text">Minimum 5 minutes. Changes apply after saving.</div>
            </div>
            <button class="btn btn-primary" @click="saveSettings">
              <i class="bi bi-save me-1"></i>Save Settings
            </button>
          </div>
        </div>
      </div>
    </div>

    <!-- Database -->
    <div class="row">
      <div class="col-12">
        <div class="card mb-4">
          <div class="card-header bg-dark text-white">
            <h5 class="mb-0">Database</h5>
          </div>
          <div class="card-body">
            <p class="text-muted small">Database SQLite disimpan di `data/database/threads.db`.</p>
            <div class="row g-3">
              <div class="col-md-4">
                <button class="btn btn-outline-primary w-100" @click="backupDatabase">
                  <i class="bi bi-save me-1"></i>Backup Database
                </button>
              </div>
              <div class="col-md-4">
                <button class="btn btn-outline-primary w-100" @click="restoreDatabase">
                  <i class="bi bi-upload me-1"></i>Restore Database
                </button>
              </div>
              <div class="col-md-4">
                <button class="btn btn-outline-danger w-100" @click="clearAllData">
                  <i class="bi bi-trash me-1"></i>Clear All Data
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted } from "vue";
import {
  getAutomationStatus,
  updateAutomationSettings,
  toggleAutomation as toggleAutomationApi,
} from "@/services/api";

const settings = ref({
  threads_app_id: "",
  threads_app_secret: "",
  threads_redirect_uri: "http://localhost:8000/api/v1/auth/threads/callback",
});

const automationEnabled = ref(false);
const gatheringInterval = ref("60");
const loading = ref(false);
const error = ref(null);
const message = ref(null);

const loadStatus = async () => {
  try {
    const res = await getAutomationStatus();
    automationEnabled.value = res.data.automation_enabled || false;
    gatheringInterval.value = String(res.data.gathering_interval_minutes || 60);
  } catch (e) {
    error.value = e.message;
  }
};

const saveSettings = async () => {
  loading.value = true;
  error.value = null;
  message.value = null;
  try {
    await updateAutomationSettings({
      gathering_interval_minutes: parseInt(gatheringInterval.value),
    });
    await toggleAutomationApi(automationEnabled.value);
    message.value = "Pengaturan berhasil disimpan.";
  } catch (e) {
    error.value = e.message;
  } finally {
    loading.value = false;
  }
};

const backupDatabase = async () => {
  try {
    message.value = "Fitur backup database akan tersedia dalam versi mendatang.";
  } catch (e) {
    error.value = e.message;
  }
};

const restoreDatabase = async () => {
  try {
    message.value = "Fitur restore database akan tersedia dalam versi mendatang.";
  } catch (e) {
    error.value = e.message;
  }
};

const clearAllData = async () => {
  if (!confirm("Yakin ingin menghapus semua data? Tindakan tidak dapat diurungkan.")) return;
  try {
    message.value = "Fitur clear data akan tersedia dalam versi mendatang.";
  } catch (e) {
    error.value = e.message;
  }
};

onMounted(() => {
  loadStatus();
});
</script>