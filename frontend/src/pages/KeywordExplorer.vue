<template>
  <div class="container py-4">
    <div class="d-flex justify-content-between align-items-center mb-4">
      <h2><i class="bi bi-tag me-2"></i>Keyword Explorer</h2>
      <button
        class="btn btn-primary"
        :disabled="loading"
        @click="discoverKeywords"
      >
        <i class="bi bi-search me-1"></i>{{ loading ? "Memproses..." : "Cari Kata Kunci" }}
      </button>
    </div>

    <!-- Alerts -->
    <div v-if="error" class="alert alert-danger">{{ error }}</div>
    <div v-if="message && !error" class="alert alert-info">{{ message }}</div>

    <!-- Empty state -->
    <div v-if="!loading && keywords.length === 0 && !error" class="text-center py-5">
      <div class="text-muted">
        <i class="bi bi-tag fs-1 mb-3"></i>
        <p>Belum ada kata kunci. Klik "Cari Kata Kunci" untuk menemukan kata kunci dari postingan yang terkumpul.</p>
      </div>
    </div>

    <!-- Keywords table -->
    <div v-else>
      <div class="table-responsive">
        <table class="table table-striped table-hover">
          <thead class="table-dark">
            <tr>
              <th>#</th>
              <th>Kata Kunci</th>
              <th>Frekuensi</th>
              <th>Post Unik</th>
              <th>Skor Relevansi</th>
              <th>Status Pencarian</th>
              <th>Aksi</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(kw, index) in keywords" :key="kw.id || index">
              <td>{{ index + 1 }}</td>
              <td>
                <strong>{{ kw.keyword }}</strong>
                <span v-if="kw.normalized_keyword" class="text-muted small d-block">({{ kw.normalized_keyword }})</span>
              </td>
              <td>{{ kw.frequency || 0 }}</td>
              <td>{{ kw.unique_post_count || 0 }}</td>
              <td>
                <span class="badge" :class="getRelevanceBadge(kw.relevance_score)">
                  {{ (kw.relevance_score || 0).toFixed(3) }}
                </span>
              </td>
              <td>
                <span class="badge" :class="getStatusBadge(kw.search_status)">
                  {{ kw.search_status || "NOT_STARTED" }}
                </span>
              </td>
              <td>
                <button
                  class="btn btn-sm btn-outline-primary me-1"
                  @click="viewKeywordPosts(kw)"
                  title="Lihat postingan"
                >
                  <i class="bi bi-card-text"></i>
                </button>
                <button
                  v-if="kw.search_status !== 'RUNNING'"
                  class="btn btn-sm btn-outline-success"
                  @click="searchKeyword(kw)"
                  title="Cari kata kunci ini"
                >
                  <i class="bi bi-search"></i>
                </button>
              </td>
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
  getKeywords,
  discoverKeywords as discoverKeywordsApi,
  searchKeyword as searchKeywordApi,
} from "@/services/api";

const keywords = ref([]);
const loading = ref(false);
const error = ref(null);
const message = ref(null);

const getRelevanceBadge = (score) => {
  const s = score || 0;
  if (s >= 0.6) return "bg-success";
  if (s >= 0.3) return "bg-warning";
  return "bg-secondary";
};

const getStatusBadge = (status) => {
  const map = {
    COMPLETED: "bg-success",
    FAILED: "bg-danger",
    RUNNING: "bg-warning",
    PARTIAL: "bg-info",
    QUEUED: "bg-secondary",
    NOT_STARTED: "bg-light text-dark",
  };
  return map[status] || "bg-secondary";
};

const fetchKeywords = async () => {
  try {
    const res = await getKeywords({ limit: 50 });
    keywords.value = res.data || [];
  } catch (e) {
    error.value = e.message;
  }
};

const discoverKeywords = async () => {
  loading.value = true;
  error.value = null;
  message.value = null;
  try {
    const res = await discoverKeywordsApi({ top_n: 20, batch_type: "discovery" });
    message.value = res.data.message || "Kata kunci berhasil ditemukan.";
    await fetchKeywords();
  } catch (e) {
    error.value = e.message;
  } finally {
    loading.value = false;
  }
};

const searchKeyword = async (kw) => {
  loading.value = true;
  try {
    await searchKeywordApi(kw.id, { max_posts: 25 });
    message.value = `Pencarian untuk "${kw.keyword}" dimulai.`;
    await fetchKeywords();
  } catch (e) {
    error.value = e.message;
  } finally {
    loading.value = false;
  }
};

const viewKeywordPosts = (kw) => {
  // Navigate to post explorer filtered by keyword
  const url = new URL(window.location);
  url.pathname = "/posts";
  url.searchParams.set("keyword", kw.keyword);
  window.location.href = url.toString();
};

onMounted(() => {
  fetchKeywords();
});
</script>