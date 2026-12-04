"""Keyword relationship analysis service (PLAN.md section 9).

Implements keyword co-occurrence analysis:
- Two keywords are related when they appear in the same post or reply.
- Calculates: co-occurrence count, document frequency, Jaccard similarity,
  relationship strength.
- Jaccard similarity: J(A,B) = count(A and B) / count(A or B)
- Uses NetworkX for graph construction.
"""

import logging
import math
from collections import defaultdict
from typing import Optional

import networkx as nx
from sqlalchemy.orm import Session

from app.models.keyword import Keyword
from app.models.post_keyword import PostKeyword
from app.models.keyword_relationship import KeywordRelationship
from app.models.post import Post
from app.database.session import SessionLocal

logger = logging.getLogger("threads_intelligence.relationships")

# Relationship strength thresholds
STRONG_THRESHOLD = 0.7
MODERATE_THRESHOLD = 0.4
WEAK_THRESHOLD = 0.1


class RelationshipService:
    """Calculates keyword co-occurrence relationships and builds NetworkX graph."""

    def __init__(self, db: Optional[SessionLocal] = None):
        self.db = db or SessionLocal()

    # ------------------------------------------------------------------
    # Co-occurrence calculation
    # ------------------------------------------------------------------
    def calculate_cooccurrence(self, commit: bool = True) -> dict:
        """Calculate co-occurrence between all pairs of keywords.

        Two keywords are related when they appear in the same post or reply.

        Returns:
            dict with relationships, total_pairs, and statistics.
        """
        # Get all post-keyword associations
        associations = (
            self.db.query(PostKeyword.post_id, PostKeyword.keyword_id)
            .all()
        )

        # Build keyword -> set of post_ids mapping
        keyword_posts: dict[int, set[int]] = defaultdict(set)
        for post_id, keyword_id in associations:
            keyword_posts[keyword_id].add(post_id)

        keyword_ids = list(keyword_posts.keys())
        keyword_map = {
            kid: self.db.query(Keyword).filter(Keyword.id == kid).first()
            for kid in keyword_ids
        }

        relationships = []
        total_pairs = 0

        for i in range(len(keyword_ids)):
            for j in range(i + 1, len(keyword_ids)):
                kw_a_id = keyword_ids[i]
                kw_b_id = keyword_ids[j]

                posts_a = keyword_posts[kw_a_id]
                posts_b = keyword_posts[kw_b_id]

                # Co-occurrence: posts containing BOTH keywords
                cooccurrence_count = len(posts_a & posts_b)

                if cooccurrence_count == 0:
                    # No relationship — skip (no unsupported relationships)
                    continue

                # Document frequency: posts containing A OR B
                union_count = len(posts_a | posts_b)

                # Jaccard similarity: J(A,B) = count(A and B) / count(A or B)
                jaccard_score = cooccurrence_count / union_count if union_count > 0 else 0.0

                # Relationship strength: combination of co-occurrence and Jaccard
                # Strength = Jaccard * log(1 + cooccurrence_count) / max_possible
                relationship_strength = self._calculate_strength(
                    cooccurrence_count, jaccard_score
                )

                total_pairs += 1

                kw_a = keyword_map[kw_a_id]
                kw_b = keyword_map[kw_b_id]

                relationships.append({
                    "keyword_a_id": kw_a_id,
                    "keyword_b_id": kw_b_id,
                    "keyword_a": kw_a.keyword if kw_a else f"keyword_{kw_a_id}",
                    "keyword_b": kw_b.keyword if kw_b else f"keyword_{kw_b_id}",
                    "cooccurrence_count": cooccurrence_count,
                    "document_frequency_union": union_count,
                    "jaccard_score": round(jaccard_score, 4),
                    "relationship_strength": round(relationship_strength, 4),
                })

        # Sort by relationship strength descending
        relationships.sort(key=lambda x: x["relationship_strength"], reverse=True)

        # Persist to database
        if commit and relationships:
            self._save_relationships(relationships)

        return {
            "relationships": relationships,
            "total_pairs": total_pairs,
            "total_keywords": len(keyword_ids),
            "message": f"Calculated {total_pairs} relationships from {len(keyword_ids)} keywords",
        }

    # ------------------------------------------------------------------
    # Relationship strength calculation
    # ------------------------------------------------------------------
    @staticmethod
    def _calculate_strength(
        cooccurrence_count: int,
        jaccard_score: float,
    ) -> float:
        """Calculate relationship strength.

        Strength combines Jaccard similarity with co-occurrence frequency.
        Formula: strength = jaccard * log1p(cooccurrence) / log1p(max_cooccurrence)
        Normalized to [0, 1].
        """
        if cooccurrence_count <= 0 or jaccard_score <= 0:
            return 0.0

        # Use log scaling to prevent high-frequency pairs from dominating
        strength = jaccard_score * math.log1p(cooccurrence_count)
        # Normalize by max possible (approximate)
        max_strength = math.log1p(max(cooccurrence_count, 1))
        if max_strength > 0:
            strength = strength / max_strength

        return min(max(strength, 0.0), 1.0)

    @staticmethod
    def strength_classification(strength: float) -> str:
        """Classify relationship strength into categories."""
        if strength >= STRONG_THRESHOLD:
            return "strong"
        if strength >= MODERATE_THRESHOLD:
            return "moderate"
        if strength >= WEAK_THRESHOLD:
            return "weak"
        return "very_weak"

    # ------------------------------------------------------------------
    # Database persistence
    # ------------------------------------------------------------------
    def _save_relationships(self, relationships: list[dict]) -> None:
        """Save calculated relationships to the database."""
        from datetime import datetime

        now = datetime.now()

        # Clear existing relationships (full recalculation)
        self.db.query(KeywordRelationship).delete()
        self.db.flush()

        for rel in relationships:
            relationship = KeywordRelationship(
                keyword_a_id=rel["keyword_a_id"],
                keyword_b_id=rel["keyword_b_id"],
                cooccurrence_count=rel["cooccurrence_count"],
                jaccard_score=rel["jaccard_score"],
                relationship_strength=rel["relationship_strength"],
                calculated_at=now,
            )
            self.db.add(relationship)

        self.db.commit()

    # ------------------------------------------------------------------
    # NetworkX graph construction
    # ------------------------------------------------------------------
    def build_graph(
        self,
        min_strength: float = 0.0,
        max_nodes: Optional[int] = None,
    ) -> nx.Graph:
        """Build a NetworkX graph from calculated relationships.

        Nodes: keywords with frequency and relevance score.
        Edges: keyword pairs with co-occurrence, Jaccard, strength.

        Args:
            min_strength: Minimum relationship strength for an edge to be included.
            max_nodes: Maximum number of nodes (top by frequency).

        Returns:
            nx.Graph object ready for ECharts visualization.
        """
        # Get all persisted relationships
        relationships = (
            self.db.query(KeywordRelationship)
            .filter(KeywordRelationship.relationship_strength >= min_strength)
            .all()
        )

        if not relationships:
            return nx.Graph()

        # Get keyword details for nodes
        keyword_ids = set()
        for rel in relationships:
            keyword_ids.add(rel.keyword_a_id)
            keyword_ids.add(rel.keyword_b_id)

        keywords = {
            kw.id: kw
            for kw in self.db.query(Keyword).filter(Keyword.id.in_(keyword_ids)).all()
        }

        # Build graph
        G = nx.Graph()

        # Add nodes
        for kw_id in keyword_ids:
            kw = keywords.get(kw_id)
            if not kw:
                continue

            # Count associated posts for node size (frequency)
            post_count = (
                self.db.query(PostKeyword)
                .filter(PostKeyword.keyword_id == kw_id)
                .count()
            )

            # Get relevance score from latest keyword discovery (approximate)
            # Use co-occurrence total as relevance proxy
            relevance = sum(
                rel.relationship_strength
                for rel in relationships
                if (rel.keyword_a_id == kw_id or rel.keyword_b_id == kw_id)
            )

            G.add_node(
                kw_id,
                label=kw.keyword if kw else f"keyword_{kw_id}",
                keyword=kw.keyword if kw else f"keyword_{kw_id}",
                frequency=post_count,
                relevance=round(relevance, 4),
                cluster=0,  # Default cluster; topic clustering in Phase 6.5
            )

        # Add edges
        for rel in relationships:
            kw_a = keywords.get(rel.keyword_a_id)
            kw_b = keywords.get(rel.keyword_b_id)
            if not kw_a or not kw_b:
                continue

            if rel.keyword_a_id not in G or rel.keyword_b_id not in G:
                continue

            G.add_edge(
                rel.keyword_a_id,
                rel.keyword_b_id,
                cooccurrence_count=rel.cooccurrence_count,
                jaccard_score=rel.jaccard_score,
                relationship_strength=rel.relationship_strength,
                classification=self.strength_classification(
                    rel.relationship_strength
                ),
                weight=rel.relationship_strength,  # For NetworkX layout algorithms
            )

        # Limit nodes if max_nodes specified
        if max_nodes and G.number_of_nodes() > max_nodes:
            # Keep nodes with highest frequency
            node_freq = {
                n: G.nodes[n].get("frequency", 0) for n in G.nodes
            }
            top_nodes = sorted(node_freq, key=node_freq.get, reverse=True)[:max_nodes]
            nodes_to_remove = [n for n in G.nodes if n not in top_nodes]
            G.remove_nodes_from(nodes_to_remove)

        return G

    # ------------------------------------------------------------------
    # Graph to ECharts format
    # ------------------------------------------------------------------
    def graph_to_echarts(
        self,
        G: Optional[nx.Graph] = None,
        min_strength: float = 0.0,
        max_nodes: Optional[int] = None,
    ) -> dict:
        """Convert NetworkX graph to ECharts graph format.

        Returns:
            dict with 'nodes' and 'edges' lists for ECharts.
        """
        if G is None:
            G = self.build_graph(min_strength=min_strength, max_nodes=max_nodes)

        if G.number_of_nodes() == 0:
            return {
                "nodes": [],
                "edges": [],
                "stats": {
                    "total_nodes": 0,
                    "total_edges": 0,
                    "message": "No relationships found. Collect data and run keyword discovery first.",
                },
            }

        # Build ECharts nodes
        nodes = []
        max_freq = max(
            (G.nodes[n].get("frequency", 0) for n in G.nodes), default=1
        )
        for node_id in G.nodes:
            node_data = G.nodes[node_id]
            freq = node_data.get("frequency", 0)
            # Node size scales with frequency (min 10, max 50)
            size = 10 + (freq / max_freq) * 40 if max_freq > 0 else 10

            nodes.append({
                "id": str(node_id),
                "name": node_data.get("label", f"keyword_{node_id}"),
                "keyword": node_data.get("keyword", ""),
                "value": size,  # Node size represents frequency
                "frequency": freq,
                "relevance": node_data.get("relevance", 0),
                "cluster": node_data.get("cluster", 0),
                "category": node_data.get("cluster", 0),  # ECharts uses category for color
            })

        # Build ECharts edges
        edges = []
        max_strength = max(
            (G.edges[e].get("relationship_strength", 0) for e in G.edges), default=1
        )
        for source, target in G.edges:
            edge_data = G.edges[source, target]
            strength = edge_data.get("relationship_strength", 0)
            # Edge thickness scales with strength (min 1, max 10)
            thickness = 1 + (strength / max_strength) * 9 if max_strength > 0 else 1

            edges.append({
                "source": str(source),
                "target": str(target),
                "name": f"{edge_data.get('keyword_a', '')} ↔ {edge_data.get('keyword_b', '')}",
                "cooccurrence_count": edge_data.get("cooccurrence_count", 0),
                "jaccard_score": edge_data.get("jaccard_score", 0),
                "relationship_strength": strength,
                "classification": edge_data.get("classification", "very_weak"),
                "value": thickness,  # Edge thickness represents strength
                "lineStyle": {
                    "width": thickness,
                },
            })

        stats = {
            "total_nodes": G.number_of_nodes(),
            "total_edges": G.number_of_edges(),
            "min_strength": min_strength,
            "max_strength": round(max_strength, 4),
            "message": f"Graph with {G.number_of_nodes()} keywords and {G.number_of_edges()} relationships",
        }

        return {
            "nodes": nodes,
            "edges": edges,
            "stats": stats,
        }

    # ------------------------------------------------------------------
    # Topic clustering (simple connected components)
    # ------------------------------------------------------------------
    def calculate_topic_clusters(
        self,
        G: Optional[nx.Graph] = None,
    ) -> dict:
        """Calculate topic clusters using NetworkX connected components.

        Each connected component represents a topic cluster.
        """
        if G is None:
            G = self.build_graph()

        if G.number_of_nodes() == 0:
            return {
                "clusters": [],
                "total_clusters": 0,
                "message": "No graph available for clustering",
            }

        components = list(nx.connected_components(G))
        clusters = []

        for idx, component in enumerate(components):
            cluster_keywords = []
            for node_id in component:
                node_data = G.nodes[node_id]
                cluster_keywords.append({
                    "id": str(node_id),
                    "keyword": node_data.get("keyword", ""),
                    "frequency": node_data.get("frequency", 0),
                })

            clusters.append({
                "cluster_id": idx,
                "name": f"Topic Cluster {idx + 1}",
                "keyword_count": len(cluster_keywords),
                "keywords": cluster_keywords,
            })

        # Sort clusters by keyword count descending
        clusters.sort(key=lambda c: c["keyword_count"], reverse=True)

        return {
            "clusters": clusters,
            "total_clusters": len(clusters),
            "message": f"Found {len(clusters)} topic clusters",
        }

    def close(self):
        self.db.close()


__all__ = [
    "RelationshipService",
    "STRONG_THRESHOLD",
    "MODERATE_THRESHOLD",
    "WEAK_THRESHOLD",
]
