import { createRouter, createWebHistory } from "vue-router";
import DefaultLayout from "@/layouts/DefaultLayout.vue";
import Overview from "@/pages/Overview.vue";
import KeywordExplorer from "@/pages/KeywordExplorer.vue";
import RelationshipExplorer from "@/pages/RelationshipExplorer.vue";
import TrendIntelligence from "@/pages/TrendIntelligence.vue";
import PostExplorer from "@/pages/PostExplorer.vue";
import GatheringControl from "@/pages/GatheringControl.vue";
import Settings from "@/pages/Settings.vue";

const routes = [
  {
    path: "/",
    component: DefaultLayout,
    children: [
      {
        path: "",
        name: "Overview",
        component: Overview,
      },
      {
        path: "keywords",
        name: "KeywordExplorer",
        component: KeywordExplorer,
      },
      {
        path: "relationships",
        name: "RelationshipExplorer",
        component: RelationshipExplorer,
      },
      {
        path: "trends",
        name: "TrendIntelligence",
        component: TrendIntelligence,
      },
      {
        path: "posts",
        name: "PostExplorer",
        component: PostExplorer,
      },
      {
        path: "gathering",
        name: "GatheringControl",
        component: GatheringControl,
      },
      {
        path: "settings",
        name: "Settings",
        component: Settings,
      },
    ],
  },
];

const router = createRouter({
  history: createWebHistory(),
  routes,
  linkActiveClass: "active",
  linkExactActiveClass: "active",
});

export default router;
