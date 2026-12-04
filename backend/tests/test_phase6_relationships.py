"""Tests for Phase 6 — Relationship Analysis."""

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.database.session import SessionLocal, engine
from app.database.base import Base
from app.api.dependencies import get_db_session
from app.services.relationships.relationship_service import (
    RelationshipService,
    STRONG_THRESHOLD,
    MODERATE_THRESHOLD,
    WEAK_THRESHOLD,
)
from app.models.keyword import Keyword
from app.models.post import Post
from app.models.source import Source
from app.models.post_keyword import PostKeyword


@pytest.fixture(scope="function")
def db():
    Base.metadata.create_all(bind=engine)
    session = SessionLocal()
    yield session
    session.close()
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def sample_data(db):
    """Create sample data: source, posts, keywords, and post-keyword associations."""
    source = Source(name="Test", provider="test", status="active")
    db.add(source)
    db.commit()
    db.refresh(source)

    # Create posts
    posts = []
    for i in range(5):
        post = Post(
            external_id=f"ext_{i}",
            source_id=source.id,
            username=f"user{i}",
            content=f"Post content {i}",
            is_reply=False,
        )
        db.add(post)
        posts.append(post)
    db.commit()

    # Create keywords
    keywords = []
    for i, kw_name in enumerate(["teknologi", "politik", "educasi", "olahraga"]):
        kw = Keyword(keyword=kw_name, normalized_keyword=kw_name)
        db.add(kw)
        keywords.append(kw)
    db.commit()

    # Create associations:
    # Post 0: teknologi, politik
    # Post 1: teknologi, educasi
    # Post 2: teknologi, politik, educasi
    # Post 3: olahraga
    # Post 4: teknologi, olahraga
    assoc_map = {
        0: [0, 1],   # teknologi, politik
        1: [0, 2],   # teknologi, educasi
        2: [0, 1, 2], # teknologi, politik, educasi
        3: [3],      # olahraga
        4: [0, 3],   # teknologi, olahraga
    }
    for post_idx, keyword_indices in assoc_map.items():
        for kw_idx in keyword_indices:
            assoc = PostKeyword(
                post_id=posts[post_idx].id,
                keyword_id=keywords[kw_idx].id,
                relevance_score=1.0,
            )
            db.add(assoc)
    db.commit()

    return {
        "source": source,
        "posts": posts,
        "keywords": keywords,
    }


# ------------------------------------------------------------------
# Threshold constants
# ------------------------------------------------------------------
def test_strength_thresholds():
    assert STRONG_THRESHOLD == 0.7
    assert MODERATE_THRESHOLD == 0.4
    assert WEAK_THRESHOLD == 0.1


# ------------------------------------------------------------------
# RelationshipService tests
# ------------------------------------------------------------------
def test_calculate_cooccurrence(db, sample_data):
    service = RelationshipService(db)
    result = service.calculate_cooccurrence(commit=False)
    service.close()

    assert result["total_keywords"] == 4
    assert result["total_pairs"] > 0
    assert len(result["relationships"]) > 0

    # Check teknologi-politik relationship exists (co-occur in posts 0, 2)
    rel_pairs = {(r["keyword_a"], r["keyword_b"]) for r in result["relationships"]}
    assert ("teknologi", "politik") in rel_pairs or ("politik", "teknologi") in rel_pairs

    # Check teknologi-educasi relationship exists (co-occur in posts 1, 2)
    assert ("teknologi", "educasi") in rel_pairs or ("educasi", "teknologi") in rel_pairs

    # Check olahraga-teknologi relationship exists (co-occur in post 4)
    assert ("olahraga", "teknologi") in rel_pairs or ("teknologi", "olahraga") in rel_pairs

    # Check olahraga-politik does NOT exist (never co-occur)
    assert ("olahraga", "politik") not in rel_pairs and ("politik", "olahraga") not in rel_pairs

    # Verify Jaccard scores are valid
    for rel in result["relationships"]:
        assert 0.0 <= rel["jaccard_score"] <= 1.0
        assert 0.0 <= rel["relationship_strength"] <= 1.0
        assert rel["cooccurrence_count"] > 0


def test_calculate_cooccurrence_no_unsupported_relationships(db, sample_data):
    """Relationships with co-occurrence 0 should not be included."""
    service = RelationshipService(db)
    result = service.calculate_cooccurrence(commit=False)
    service.close()

    for rel in result["relationships"]:
        assert rel["cooccurrence_count"] > 0


def test_calculate_cooccurrence_deterministic(db, sample_data):
    """Same data should produce same results."""
    service = RelationshipService(db)
    result1 = service.calculate_cooccurrence(commit=False)
    result2 = service.calculate_cooccurrence(commit=False)
    service.close()

    rels1 = [(r["keyword_a"], r["keyword_b"], r["jaccard_score"]) for r in result1["relationships"]]
    rels2 = [(r["keyword_a"], r["keyword_b"], r["jaccard_score"]) for r in result2["relationships"]]
    assert rels1 == rels2


def test_jaccard_score_calculation(db, sample_data):
    """Verify Jaccard score formula: J(A,B) = count(A and B) / count(A or B)."""
    service = RelationshipService(db)
    result = service.calculate_cooccurrence(commit=False)
    service.close()

    # teknologi appears in posts: 0, 1, 2, 4 (4 posts)
    # politik appears in posts: 0, 2 (2 posts)
    # Co-occurrence (teknologi & politik): posts 0, 2 = 2
    # Union (teknologi | politik): posts 0, 1, 2, 4 = 4
    # Jaccard = 2/4 = 0.5

    for rel in result["relationships"]:
        pair = tuple(sorted([rel["keyword_a"], rel["keyword_b"]]))
        if pair == ("politik", "teknologi"):
            assert rel["cooccurrence_count"] == 2
            assert abs(rel["jaccard_score"] - 0.5) < 0.001
            break
    else:
        pytest.fail("politik-teknologi relationship not found")


def test_strength_classification():
    assert RelationshipService.strength_classification(0.8) == "strong"
    assert RelationshipService.strength_classification(0.5) == "moderate"
    assert RelationshipService.strength_classification(0.2) == "weak"
    assert RelationshipService.strength_classification(0.05) == "very_weak"
    assert RelationshipService.strength_classification(0.0) == "very_weak"


def test_build_graph_empty(db):
    service = RelationshipService(db)
    G = service.build_graph()
    service.close()

    assert G.number_of_nodes() == 0
    assert G.number_of_edges() == 0


def test_build_graph_with_data(db, sample_data):
    service = RelationshipService(db)
    service.calculate_cooccurrence(commit=True)
    G = service.build_graph(min_strength=0.0)
    service.close()

    assert G.number_of_nodes() > 0
    assert G.number_of_edges() > 0

    # Verify node attributes
    for node_id in G.nodes:
        node_data = G.nodes[node_id]
        assert "label" in node_data
        assert "frequency" in node_data
        assert "relevance" in node_data

    # Verify edge attributes
    for source, target in G.edges:
        edge_data = G.edges[source, target]
        assert "cooccurrence_count" in edge_data
        assert "jaccard_score" in edge_data
        assert "relationship_strength" in edge_data
        assert "classification" in edge_data


def test_graph_to_echarts_empty(db):
    service = RelationshipService(db)
    result = service.graph_to_echarts()
    service.close()

    assert result["nodes"] == []
    assert result["edges"] == []
    assert result["stats"]["total_nodes"] == 0
    assert result["stats"]["total_edges"] == 0
    assert "No relationships found" in result["stats"]["message"]


def test_graph_to_echarts_with_data(db, sample_data):
    service = RelationshipService(db)
    service.calculate_cooccurrence(commit=True)
    result = service.graph_to_echarts(min_strength=0.0)
    service.close()

    assert result["stats"]["total_nodes"] > 0
    assert result["stats"]["total_edges"] > 0

    # Verify node structure for ECharts
    for node in result["nodes"]:
        assert "id" in node
        assert "name" in node
        assert "value" in node  # Node size
        assert "frequency" in node

    # Verify edge structure for ECharts
    for edge in result["edges"]:
        assert "source" in edge
        assert "target" in edge
        assert "value" in edge  # Edge thickness
        assert "lineStyle" in edge
        assert "width" in edge["lineStyle"]


def test_graph_min_strength_filter(db, sample_data):
    service = RelationshipService(db)
    service.calculate_cooccurrence(commit=True)

    # Get all edges at min_strength=0
    result_all = service.graph_to_echarts(min_strength=0.0)
    total_all = result_all["stats"]["total_edges"]

    # Get edges at high min_strength
    result_filtered = service.graph_to_echarts(min_strength=0.9)
    total_filtered = result_filtered["stats"]["total_edges"]

    service.close()

    assert total_filtered <= total_all


def test_graph_max_nodes_limit(db, sample_data):
    service = RelationshipService(db)
    service.calculate_cooccurrence(commit=True)

    result_unlimited = service.graph_to_echarts(min_strength=0.0, max_nodes=None)
    result_limited = service.graph_to_echarts(min_strength=0.0, max_nodes=2)

    service.close()

    assert result_limited["stats"]["total_nodes"] <= 2
    assert result_limited["stats"]["total_nodes"] <= result_unlimited["stats"]["total_nodes"]


def test_calculate_topic_clusters_empty(db):
    service = RelationshipService(db)
    result = service.calculate_topic_clusters()
    service.close()

    assert result["clusters"] == []
    assert result["total_clusters"] == 0


def test_calculate_topic_clusters_with_data(db, sample_data):
    service = RelationshipService(db)
    service.calculate_cooccurrence(commit=True)
    G = service.build_graph(min_strength=0.0)
    result = service.calculate_topic_clusters(G)
    service.close()

    assert result["total_clusters"] > 0
    assert len(result["clusters"]) == result["total_clusters"]

    for cluster in result["clusters"]:
        assert "cluster_id" in cluster
        assert "name" in cluster
        assert "keyword_count" in cluster
        assert "keywords" in cluster
        assert cluster["keyword_count"] == len(cluster["keywords"])

    # Clusters should be sorted by keyword count descending
    counts = [c["keyword_count"] for c in result["clusters"]]
    assert counts == sorted(counts, reverse=True)


# ------------------------------------------------------------------
# API route tests
# ------------------------------------------------------------------
def test_api_get_relationships(db, sample_data):
    # Calculate and persist relationships first
    service = RelationshipService(db)
    service.calculate_cooccurrence(commit=True)
    service.close()

    app.dependency_overrides[get_db_session] = lambda: db
    client = TestClient(app)
    try:
        response = client.get("/api/v1/relationships?min_strength=0.0")
        assert response.status_code == 200
        data = response.json()
        assert "relationships" in data
        assert "total" in data
        assert data["total"] > 0
    finally:
        app.dependency_overrides.clear()


def test_api_get_relationships_min_strength_filter(db, sample_data):
    service = RelationshipService(db)
    service.calculate_cooccurrence(commit=True)
    service.close()

    app.dependency_overrides[get_db_session] = lambda: db
    client = TestClient(app)
    try:
        # High min_strength should return fewer results
        response_high = client.get("/api/v1/relationships?min_strength=0.9")
        response_low = client.get("/api/v1/relationships?min_strength=0.0")

        data_high = response_high.json()
        data_low = response_low.json()

        assert data_high["total"] <= data_low["total"]
    finally:
        app.dependency_overrides.clear()


def test_api_get_relationship_graph(db, sample_data):
    service = RelationshipService(db)
    service.calculate_cooccurrence(commit=True)
    service.close()

    app.dependency_overrides[get_db_session] = lambda: db
    client = TestClient(app)
    try:
        response = client.get("/api/v1/relationships/graph")
        assert response.status_code == 200
        data = response.json()
        assert "nodes" in data
        assert "edges" in data
        assert "stats" in data
        assert data["stats"]["total_nodes"] > 0
        assert data["stats"]["total_edges"] > 0
    finally:
        app.dependency_overrides.clear()


def test_api_get_relationship_graph_empty(db):
    app.dependency_overrides[get_db_session] = lambda: db
    client = TestClient(app)
    try:
        response = client.get("/api/v1/relationships/graph")
        assert response.status_code == 200
        data = response.json()
        assert data["nodes"] == []
        assert data["edges"] == []
        assert "No relationships found" in data["stats"]["message"]
    finally:
        app.dependency_overrides.clear()


def test_api_get_topic_clusters(db, sample_data):
    service = RelationshipService(db)
    service.calculate_cooccurrence(commit=True)
    service.close()

    app.dependency_overrides[get_db_session] = lambda: db
    client = TestClient(app)
    try:
        response = client.get("/api/v1/relationships/graph/clusters")
        assert response.status_code == 200
        data = response.json()
        assert "clusters" in data
        assert "total_clusters" in data
        assert data["total_clusters"] > 0
    finally:
        app.dependency_overrides.clear()


def test_api_calculate_relationships(db, sample_data):
    app.dependency_overrides[get_db_session] = lambda: db
    client = TestClient(app)
    try:
        response = client.post("/api/v1/relationships/calculate")
        assert response.status_code == 200
        data = response.json()
        assert "relationships" in data
        assert "total_pairs" in data
        assert data["total_pairs"] > 0
    finally:
        app.dependency_overrides.clear()


def test_api_strength_classification(db):
    app.dependency_overrides[get_db_session] = lambda: db
    client = TestClient(app)
    try:
        response = client.get("/api/v1/relationships/classification")
        assert response.status_code == 200
        data = response.json()
        assert "thresholds" in data
        assert "classifications" in data
        assert data["thresholds"]["strong"] == 0.7
        assert data["thresholds"]["moderate"] == 0.4
        assert data["thresholds"]["weak"] == 0.1
    finally:
        app.dependency_overrides.clear()
