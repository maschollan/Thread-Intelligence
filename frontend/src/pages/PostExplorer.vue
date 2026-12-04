<template>
  <div class="container py-4">
    <div class="d-flex justify-content-between align-items-center mb-4">
      <h2><i class="bi bi-chat-text me-2"></i>Post Explorer</h2>
    </div>

    <div v-if="error" class="alert alert-danger">{{ error }}</div>

    <!-- Filters -->
    <div class="card mb-4">
      <div class="card-body">
        <form @submit.prevent="fetchPosts" class="row g-3">
          <div class="col-md-3">
            <label class="form-label small">Keyword</label>
            <input class="form-control form-control-sm" v-model="filters.keyword" placeholder="Filter kata kunci" />
          </div>
          <div class="col-md-3">
            <label class="form-label small">Date From</label>
            <input class="form-control form-control-sm" type="date" v-model="filters.date_from" />
          </div>
          <div class="col-md-3">
            <label class="form-label small">Date To</label>
            <input class="form-control form-control-sm" type="date" v-model="filters.date_to" />
          </div>
          <div class="col-md-3 d-flex align-items-end">
            <button class="btn btn-primary w-100">Filter</button>
          </div>
        </form>
      </div>
    </div>

    <!-- Pagination info -->
    <div v-if="posts.length > 0" class="d-flex justify-content-between align-items-center mb-2">
      <span class="text-muted">Menampilkan {{ posts.length }} postingan</span>
      <nav>
        <ul class="pagination mb-0">
          <li class="page-item" :class="{ disabled: page === 1 }">
            <a class="page-link" href="#" @click.prevent="prevPage">Sebelumnya</a>
          </li>
          <li class="page-item">
            <span class="page-link">Halaman {{ page }}</span>
          </li>
          <li class="page-item" :class="{ disabled: !hasNext }">
            <a class="page-link" href="#" @click.prevent="nextPage">Selanjutnya</a>
          </li>
        </ul>
      </nav>
    </div>

    <!-- Empty state -->
    <div v-if="!loading && posts.length === 0 && !error" class="text-center py-5">
      <div class="text-muted">
        <i class="bi bi-inbox fs-1 mb-3"></i>
        <p>Tidak ada postingan ditemukan.</p>
      </div>
    </div>

    <!-- Posts list -->
    <div v-else>
      <div class="list-group list-group-flush">
        <div v-for="post in posts" :key="post.id" class="list-group-item border-start border-primary border-3">
          <div class="d-flex justify-content-between align-items-start">
            <div>
              <h6 class="mb-1">{{ post.username || "anonymous" }}</h6>
              <p class="mb-1">{{ post.content }}</p>
              <small class="text-muted">{{ post.created_at || post.collected_at }}</small>
            </div>
            <div class="text-end">
              <button class="btn btn-sm btn-outline-primary" @click="viewPost(post)">
                <i class="bi bi-eye me-1"></i>Detail
              </button>
            </div>
          </div>
          <div v-if="post.associated_keywords && post.associated_keywords.length > 0" class="mt-2">
            <span v-for="kw in post.associated_keywords" :key="kw" class="badge bg-light text-dark me-1">{{ kw }}</span>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted } from "vue";
import { getPosts } from "@/services/api";

const posts = ref([]);
const loading = ref(false);
const error = ref(null);
const page = ref(1);
const hasNext = ref(false);
const filters = ref({
  keyword: "",
  date_from: "",
  date_to: "",
});

const fetchPosts = async () => {
  loading.value = true;
  error.value = null;
  try {
    const res = await getPosts({
      page: page.value,
      limit: 20,
      keyword: filters.value.keyword,
      date_from: filters.value.date_from,
      date_to: filters.value.date_to,
    });
    posts.value = res.data.posts || res.data || [];
    hasNext.value = res.data.has_next || false;
  } catch (e) {
    error.value = e.message;
  } finally {
    loading.value = false;
  }
};

const prevPage = async () => {
  if (page.value > 1) {
    page.value--;
    await fetchPosts();
  }
};

const nextPage = async () => {
  if (hasNext.value) {
    page.value++;
    await fetchPosts();
  }
};

const viewPost = (post) => {
  // Placeholder: could open a modal or navigate to detail page
  alert("Detail postingan:\n" + post.content);
};

onMounted(() => {
  fetchPosts();
});
</script>