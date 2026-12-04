<template>
  <div class="container py-4">
    <div class="d-flex justify-content-between align-items-center mb-4">
      <h2><i class="bi bi-graph-up me-2"></i>Trend Intelligence</h2>
    </div>

    <div v-if="error" class="alert alert-danger">{{ error }}</div>

    <ul class="nav nav-tabs mb-4">
      <li class="nav-item">
        <button class="nav-link" :class="{ active: activeTab === 'national' }" @click="activeTab = 'national'">
          Nasional
        </button>
      </li>
      <li class="nav-item">
        <button class="nav-link" :class="{ active: activeTab === 'regional' }" @click="activeTab = 'regional'">
          Regional
        </button>
      </li>
    </ul>

    <!-- National -->
    <div v-if="activeTab === 'national'">
      <div class="row mb-4">
        <div class="col-md-3">
          <label class="form-label small">Time Window</label>
          <select class="form-select form-select-sm" v-model="window">
            <option value="1h">1 Jam</option>
            <option value="6h">6 Jam</option>
            <option value="24h">24 Jam</option>
            <option value="7d">7 Hari</option>
            <option value="30d">30 Hari</option>
          </select>
        </div>
        <div class="col-md-3">
          <label class="form-label small">Limit</label>
          <select class="form-select form-select-sm" v-model="limit">
            <option value="10">10</option>
            <option value="20">20</option>
            <option value="50">50</option>
          </select>
        </div>
      </div>

      <div v-if="nationalTrends.length === 0 && !loading" class="text-center py-4 text-muted">
        Tidak ada data tren nasional. Kumpulkan data terlebih dahulu.
      </div>

      <div v-else>
        <table class="table table-striped table-hover">
          <thead class="table-dark">
            <tr>
              <th>#</th>
              <th>Keyword</th>
              <th>Post Volume</th>
              <th>Growth Rate</th>
              <th>Classification</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(t, index) in nationalTrends" :key="index">
              <td>{{ index + 1 }}</td>
              <td><strong>{{ t.keyword }}</strong></td>
              <td>{{ t.post_count || 0 }}</td>
              <td>
                <span class="badge" :class="getGrowthBadge(t.growth_rate)">
                  {{ t.growth_rate !== null ? (t.growth_rate * 100).toFixed(1) + "%" : "N/A" }}
                </span>
              </td>
              <td>
                <span class="badge" :class="getClassBadge(t.classification)">
                  {{ t.classification || "-" }}
                </span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- Regional -->
    <div v-if="activeTab === 'regional'">
      <div class="row mb-4">
        <div class="col-md-3">
          <label class="form-label small">Region</label>
          <select class="form-select form-select-sm" v-model="regionId">
            <option value="">Pilih wilayah...</option>
            <option v-for="r in regions" :key="r.id" :value="r.id">{{ r.name }}</option>
          </select>
        </div>
        <div class="col-md-3">
          <label class="form-label small">Time Window</label>
          <select class="form-select form-select-sm" v-model="window">
            <option value="1h">1 Jam</option>
            <option value="6h">6 Jam</option>
            <option value="24h">24 Jam</option>
            <option value="7d">7 Hari</option>
            <option value="30d">30 Hari</option>
          </select>
        </div>
        <div class="col-md-3">
          <label class="form-label small">Limit</label>
          <select class="form-select form-select-sm" v-model="limit">
            <option value="10">10</option>
            <option value="20">20</option>
            <option value="50">50</option>
          </select>
        </div>
      </div>

      <div v-if="!regionId" class="alert alert-info">
        Pilih sebuah wilayah dari daftar di atas.
      </div>

      <div v-if="regionId && regionalTrends.length === 0 && !loading" class="text-center py-4 text-muted">
        Tidak ada data tren regional untuk wilayah ini.
      </div>

      <div v-if="regionId && regionalTrends.length > 0">
        <table class="table table-striped table-hover">
          <thead class="table-dark">
            <tr>
              <th>#</th>
              <th>Keyword</th>
              <th>Post Volume</th>
              <th>Growth Rate</th>
              <th>Classification</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(t, index) in regionalTrends" :key="index">
              <td>{{ index + 1 }}</td>
              <td><strong>{{ t.keyword }}</strong></td>
              <td>{{ t.post_count || 0 }}</td>
              <td>
                <span class="badge" :class="getGrowthBadge(t.growth_rate)">
                  {{ t.growth_rate !== null ? (t.growth_rate * 100).toFixed(1) + "%" : "N/A" }}
                </span>
              </td>
              <td>
                <span class="badge" :class="getClassBadge(t.classification)">
                  {{ t.classification || "-" }}
                </span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, watch } from "vue";
import { getNationalTrends, getRegionalTrends, getRegions } from "@/services/api";

const activeTab = ref("national");
const window = ref("24h");
const limit = ref("20");
const regionId = ref("");

const nationalTrends = ref([]);
const regionalTrends = ref([]);
const regions = ref([]);
const loading = ref(false);
const error = ref(null);

const getGrowthBadge = (rate) => {
  const r = rate || 0;
  if (r >= 0.5) return "bg-success";
  if (r >= 0.2) return "bg-info";
  if (r > -0.2) return "bg-secondary";
  return "bg-danger";
};

const getClassBadge = (cls) => {
  const map = {
    EMERGING: "bg-success",
    RISING: "bg-info",
    STABLE: "bg-secondary",
    DECLINING: "bg-danger",
  };
  return map[cls] || "bg-secondary";
};

const fetchNationalTrends = async () => {
  loading.value = true;
  try {
    const res = await getNationalTrends({ window: window.value, limit: parseInt(limit.value) });
    nationalTrends.value = res.data || [];
  } catch (e) {
    error.value = e.message;
  } finally {
    loading.value = false;
  }
};

const fetchRegionalTrends = async () => {
  if (!regionId.value) return;
  loading.value = true;
  try {
    const res = await getRegionalTrends({
      region_id: parseInt(regionId.value),
      window: window.value,
      limit: parseInt(limit.value),
    });
    regionalTrends.value = res.data || [];
  } catch (e) {
    error.value = e.message;
  } finally {
    loading.value = false;
  }
};

const fetchRegions = async () => {
  try {
    const res = await getRegions();
    regions.value = res.data || [];
  } catch (e) {
    error.value = e.message;
  }
};

onMounted(() => {
  fetchRegions();
  fetchNationalTrends();
});

watch(window, () => {
  if (activeTab.value === "national") fetchNationalTrends();
  else if (regionId.value) fetchRegionalTrends();
});

watch(limit, () => {
  if (activeTab.value === "national") fetchNationalTrends();
  else if (regionId.value) fetchRegionalTrends();
});

watch(regionId, () => {
  if (activeTab.value === "regional") fetchRegionalTrends();
});
</script>