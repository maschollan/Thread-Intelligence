"""Relationship routes (co-occurrence, graph, topic clusters)."""

from typing import Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_db_session
from app.services.relationships.relationship_service import (
    RelationshipService,
    STRONG_THRESHOLD,
    MODERATE_THRESHOLD,
    WEAK_THRESHOLD,
)

router = APIRouter(prefix="/relationships", tags=["Relationships"])


@router.get("")
def get_relationships(
    db: Session = Depends(get_db_session),
    min_strength: float = Query(0.0, ge=0.0, le=1.0),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    """Get keyword relationships (co-occurrence) with optional strength filter."""
    service = RelationshipService(db)
    try:
        result = service.calculate_cooccurrence(commit=False)
        relationships = result["relationships"]

        # Apply min_strength filter
        filtered = [
            r for r in relationships if r["relationship_strength"] >= min_strength
        ]

        # Pagination
        total = len(filtered)
        paginated = filtered[offset : offset + limit]

        return {
            "relationships": paginated,
            "total": total,
            "limit": limit,
            "offset": offset,
            "min_strength": min_strength,
            "message": f"Found {total} relationships (min_strength={min_strength})",
        }
    finally:
        service.close()


@router.get("/graph")
def get_relationship_graph(
    db: Session = Depends(get_db_session),
    min_strength: float = Query(0.0, ge=0.0, le=1.0),
    max_nodes: Optional[int] = Query(None, ge=1, le=500),
):
    """Get relationship graph in ECharts format.

    Returns nodes and edges suitable for ECharts Graph visualization.
    Node size represents keyword frequency; edge thickness represents strength.
    """
    service = RelationshipService(db)
    try:
        graph_data = service.graph_to_echarts(
            min_strength=min_strength, max_nodes=max_nodes
        )
        return graph_data
    finally:
        service.close()


@router.get("/graph/clusters")
def get_topic_clusters(
    db: Session = Depends(get_db_session),
    min_strength: float = Query(0.0, ge=0.0, le=1.0),
):
    """Get topic clusters from the relationship graph.

    Uses NetworkX connected components to identify topic clusters.
    """
    service = RelationshipService(db)
    try:
        G = service.build_graph(min_strength=min_strength)
        clusters = service.calculate_topic_clusters(G)
        return clusters
    finally:
        service.close()


@router.post("/calculate")
def calculate_relationships(
    db: Session = Depends(get_db_session),
    commit: bool = Query(True),
):
    """Calculate and persist keyword co-occurrence relationships.

    Recalculates all relationships from current post-keyword associations.
    """
    service = RelationshipService(db)
    try:
        result = service.calculate_cooccurrence(commit=commit)
        return result
    finally:
        service.close()


@router.get("/classification")
def get_strength_classification():
    """Get relationship strength classification thresholds."""
    return {
        "thresholds": {
            "strong": STRONG_THRESHOLD,
            "moderate": MODERATE_THRESHOLD,
            "weak": WEAK_THRESHOLD,
        },
        "classifications": [
            {"name": "strong", "min": STRONG_THRESHOLD, "max": 1.0},
            {"name": "moderate", "min": MODERATE_THRESHOLD, "max": STRONG_THRESHOLD},
            {"name": "weak", "min": WEAK_THRESHOLD, "max": MODERATE_THRESHOLD},
            {"name": "very_weak", "min": 0.0, "max": WEAK_THRESHOLD},
        ],
    }
