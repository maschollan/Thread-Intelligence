<template>
  <div class="d-flex flex-column flex-lg-row h-100 overflow-hidden">
    <!-- Sidebar (hidden on mobile, collapsed toggle) -->
    <aside
      class="sidebar flex-shrink-0"
      :class="{ 'show-sidebar': sidebarOpen }"
    >
      <div class="brand p-3 text-white text-center">
        <span class="fw-bold fs-4">Threads<span class="text-primary">Intel</span></span>
      </div>
      <nav class="nav flex-column p-2">
        <router-link
          v-for="item in navItems"
          :key="item.name"
          :to="item.path"
          class="nav-link"
          :class="{ active: $route.path === item.path }"
          @click="closeSidebar"
        >
          <i :class="item.icon" class="me-2"></i>
          {{ item.label }}
        </router-link>
      </nav>
      <div class="mt-auto p-3 text-muted small text-center">
        v1.0.0 · Fase 1-8
      </div>
    </aside>

    <!-- Mobile overlay -->
    <div
      v-if="sidebarOpen"
      class="sidebar-overlay position-fixed top-0 start-0 w-100 h-100 bg-black bg-opacity-50"
      @click="closeSidebar"
    ></div>

    <!-- Main content -->
    <main class="flex-grow-1 overflow-auto">
      <nav class="navbar navbar-expand-lg navbar-light bg-white border-bottom shadow-sm">
        <div class="container-fluid px-3">
          <button
            class="navbar-toggler d-lg-none"
            type="button"
            @click="toggleSidebar"
          >
            <span class="navbar-toggler-icon"></span>
          </button>
          <span class="navbar-brand fw-semibold">
            Threads Local Social Listening
          </span>
          <div class="d-flex align-items-center ms-auto">
            <span class="badge bg-success me-3">Backend: Online</span>
          </div>
        </div>
      </nav>

      <div class="container-fluid px-4 py-3">
        <router-view />
      </div>
    </main>
  </div>
</template>

<script setup>
import { ref } from "vue";

const sidebarOpen = ref(false);

const toggleSidebar = () => {
  sidebarOpen.value = !sidebarOpen.value;
};

const closeSidebar = () => {
  sidebarOpen.value = false;
};

const navItems = [
  { name: "overview", label: "Overview", path: "/", icon: "bi bi-speedometer2" },
  { name: "keywords", label: "Keywords", path: "/keywords", icon: "bi bi-tag" },
  { name: "relationships", label: "Relationships", path: "/relationships", icon: "bi bi-share" },
  { name: "trends", label: "Trends", path: "/trends", icon: "bi bi-graph-up" },
  { name: "posts", label: "Posts", path: "/posts", icon: "bi bi-chat" },
  { name: "gathering", label: "Gathering", path: "/gathering", icon: "bi bi-cloud-download" },
  { name: "settings", label: "Settings", path: "/settings", icon: "bi bi-gear" },
];
</script>

<style scoped>
.sidebar {
  width: 260px;
  background-color: #212529;
  height: 100vh;
  position: fixed;
  left: 0;
  top: 0;
  z-index: 1000;
  transition: transform 0.2s ease;
  transform: translateX(-100%);
}

.sidebar.show-sidebar {
  transform: translateX(0);
}

@media (min-width: 992px) {
  .sidebar {
    transform: translateX(0);
    position: relative;
    height: auto;
    min-height: 100vh;
  }
}

.nav-link {
  color: rgba(255, 255, 255, 0.75);
  border-radius: 6px;
  margin: 2px 4px;
}

.nav-link:hover,
.nav-link.active {
  color: #fff;
  background-color: rgba(255, 255, 255, 0.1);
}

.brand {
  font-size: 1.25rem;
  letter-spacing: 0.5px;
}

.sidebar-overlay {
  z-index: 999;
}
</style>
