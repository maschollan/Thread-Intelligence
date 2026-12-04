import { describe, it, expect } from "vitest";

import * as api from "@/services/api";

describe("Frontend API Service", () => {
  it("should export getHealth function", () => {
    expect(typeof api.getHealth).toBe("function");
  });

  it("should export getOverviewStats function", () => {
    expect(typeof api.getOverviewStats).toBe("function");
  });

  it("should export keywords API functions", () => {
    expect(typeof api.getKeywords).toBe("function");
    expect(typeof api.discoverKeywords).toBe("function");
    expect(typeof api.getKeywordPosts).toBe("function");
    expect(typeof api.searchKeyword).toBe("function");
    expect(typeof api.searchAllKeywords).toBe("function");
    expect(typeof api.getSearchJobs).toBe("function");
    expect(typeof api.getSearchJob).toBe("function");
    expect(typeof api.getKeywordSearchJobs).toBe("function");
  });

  it("should export relationships API functions", () => {
    expect(typeof api.getRelationships).toBe("function");
    expect(typeof api.getRelationshipGraph).toBe("function");
    expect(typeof api.getRelationshipClusters).toBe("function");
    expect(typeof api.calculateRelationships).toBe("function");
    expect(typeof api.getStrengthClassification).toBe("function");
  });

  it("should export trends API functions", () => {
    expect(typeof api.getNationalTrends).toBe("function");
    expect(typeof api.getRegionalTrends).toBe("function");
    expect(typeof api.getRegions).toBe("function");
    expect(typeof api.getEmergingTrends).toBe("function");
    expect(typeof api.getTrendTimeline).toBe("function");
    expect(typeof api.getTrendSnapshots).toBe("function");
    expect(typeof api.getTrendClassification).toBe("function");
  });

  it("should export summaries API functions", () => {
    expect(typeof api.generateSummary).toBe("function");
    expect(typeof api.getLatestSummary).toBe("function");
    expect(typeof api.getSummaryTypes).toBe("function");
  });

  it("should export posts API functions", () => {
    expect(typeof api.getPosts).toBe("function");
    expect(typeof api.getPostDetail).toBe("function");
    expect(typeof api.getPostReplies).toBe("function");
  });

  it("should export gathering API functions", () => {
    expect(typeof api.startGathering).toBe("function");
    expect(typeof api.stopGathering).toBe("function");
    expect(typeof api.getGatheringStatus).toBe("function");
    expect(typeof api.getGatheringHistory).toBe("function");
    expect(typeof api.getGatheringJob).toBe("function");
  });

  it("should export automation API functions", () => {
    expect(typeof api.getAutomationStatus).toBe("function");
    expect(typeof api.toggleAutomation).toBe("function");
    expect(typeof api.updateAutomationSettings).toBe("function");
    expect(typeof api.triggerAutomationJob).toBe("function");
    expect(typeof api.runFullPipeline).toBe("function");
  });

  it("should export settings API functions", () => {
    expect(typeof api.getSettings).toBe("function");
    expect(typeof api.updateSettings).toBe("function");
  });

  it("should export import API functions", () => {
    expect(typeof api.importCSV).toBe("function");
    expect(typeof api.importJSON).toBe("function");
  });

  it("should export auth API functions", () => {
    expect(typeof api.authConnect).toBe("function");
    expect(typeof api.authStatus).toBe("function");
    expect(typeof api.authDisconnect).toBe("function");
  });
});
