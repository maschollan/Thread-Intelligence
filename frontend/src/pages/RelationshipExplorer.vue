<template>
  <div class="container py-4">
    <div class="d-flex justify-content-between align-items-center mb-4">
      <h2><i class="bi bi-share me-2"></i>Topic Relationship</h2>
      <button
        class="btn btn-primary"
        :disabled="loading"
        @click="calculateRelationships"
      >
        <i class="bi bi-calculate me-1"></i>{{ loading ? "Menghitung..." : "Hitung Hubungan" }}
      </button>
    </div>

    <div v-if="error" class="alert alert-danger">{{ error }}</div>
    <div v-if="message && !error" class="alert alert-info">{{ message }}</div>

    <!-- Controls -->
    <div class="card mb-4">
      <div class="card-body">
        <div class="row g-3 align-items-center">
          <div class="col-md-3">
            <label class="form-label small">Minimum Strength</label>
            <select class="form-select form-select-sm" v-model="minStrength">
              <option value="0">Semua</option>
              <option value="0.1">Very Weak (≥ 0.1)</option>
              <option value="0.4">Weak (≥ 0.4)</option>
              <option value="0.7">Strong (≥ 0.7)</option>
            </select>
          </div>
          <div class="col-md-3">
            <label class="form-label small">Max Nodes</label>
            <select class="form-select form-select-sm" v-model="maxNodes">
              <option value="50">50</option>
              <option value="100">100</option>
              <option value="200">200</option>
            </select>
          </div>
          <div class="col-md-3">
            <label class="form-label small">&nbsp;</label>
            <button class="btn btn-outline-secondary w-100" @click="refreshGraph">
              <i class="bi bi-arrow-clockwise me-1"></i>Refresh Graph
            </button>
          </div>
        </div>
      </div>
    </div>

    <!-- Empty state -->
    <div v-if="!loading && (!graph || graph.nodes.length === 0) && !error" class="text-center py-5">
      <div class="text-muted">
        <i class="bi bi-share fs-1 mb-3"></i>
        <p>Belum ada hubungan kata kunci. Kumpulkan data dan jalankan analisis hubungan terlebih dahulu.</p>
      </div>
    </div>

    <!-- Graph container -->
    <div v-else class="card">
      <div class="card-body p-0">
        <div ref="graphContainer" class="graph-container" style="height: 600px;"></div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, watch } from "vue";
import * as echarts from "echarts";
import {
  getRelationshipGraph,
  calculateRelationships as calculateApi,
  getStrengthClassification,
} from "@/services/api";

const graphContainer = ref(null);
const graph = ref({ nodes: [], edges: [] });
const loading = ref(false);
const error = ref(null);
const message = ref(null);
const minStrength = ref("0");
const maxNodes = ref("50");

const instance = ref(null);

const fetchGraph = async () => {
  try {
    const res = await getRelationshipGraph({
      min_strength: parseFloat(minStrength.value),
      max_nodes: parseInt(maxNodes.value),
    });
    graph.value = res.data || { nodes: [], edges: [] };
    renderGraph();
  } catch (e) {
    error.value = e.message;
  }
};

const renderGraph = () => {
  if (!instance.value) {
    instance.value = echarts.init(graphContainer.value);
  }

  const nodes = graph.value.nodes.map((n) => ({
    id: String(n.id),
    name: n.name,
    value: n.value || n.frequency || 1,
    category: n.cluster ?? 0,
  }));

  const edges = graph.value.edges.map((e) => ({
    source: String(e.source),
    target: String(e.target),
    value: e.relationship_strength || e.value || 1,
    lineStyle: {
      width: Math.max(1, (e.relationship_strength || e.value || 0.1) * 10),
    },
  }));

  const categories = [...new Set(graph.value.nodes.map((n) => n.cluster ?? 0))].map(
    (c, i) => ({ name: `Cluster ${c}` })
  );

  const option = {
    backgroundColor: "#fff",
    tooltip: {},
    animation: true,
    series: [
      {
        type: "graph",
        layout: "force",
        data: nodes,
        links: edges,
        categories: categories,
        roam: true,
        label: {
          show: true,
          position: "right",
          fontSize: 12,
        },
        edgeSymbol: ["none", "none"],
        edgeLabel: {
          fontSize: 10,
        },
        force: {
          repulsion: 100,
          edgeLength: 100,
        },
        lineStyle: {
          curveness: 0.2,
          opacity: 0.8,
        },
        emphasis: {
          focus: "adjacency",
          lineStyle: {
            width: 10,
          },
        },
      },
    ],
  };

  instance.value.setOption(option);
  window.addEventListener("resize", () => instance.value.resize());
};

const calculateRelationships = async () => {
  loading.value = true;
  error.value = null;
  message.value = null;
  try {
    const res = await calculateApi();
    message.value = res.data.message || "Hubungan kata kunci berhasil dihitung.";
    await fetchGraph();
  } catch (e) {
    error.value = e.message;
  } finally {
    loading.value = false;
  }
};

const refreshGraph = () => {
  fetchGraph();
};

onMounted(() => {
  fetchGraph();
});

watch(
  [minStrength, maxNodes],
  () => {
    fetchGraph();
  },
  { deep: true }
);
</script>

<style scoped>
.graph-container {
  width: 100%;
  height: 600px;
}
</style>