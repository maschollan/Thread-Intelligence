"""Shared scheduler job identifiers.

Keeping these in one module prevents the API, startup code, and scheduler
registry from drifting apart (the previous mismatch left persisted jobs running
after automation was disabled).
"""

JOB_GATHERING = "gathering_job"
JOB_KEYWORD_DISCOVERY = "keyword_discovery_job"
JOB_KEYWORD_EXPANSION = "keyword_expansion_job"
JOB_RELATIONSHIP_ANALYSIS = "relationship_analysis_job"
JOB_TREND_ANALYSIS = "trend_analysis_job"
JOB_SUMMARY_GENERATION = "summary_generation_job"

AUTOMATION_JOB_IDS = (
    JOB_GATHERING,
    JOB_KEYWORD_DISCOVERY,
    JOB_KEYWORD_EXPANSION,
    JOB_RELATIONSHIP_ANALYSIS,
    JOB_TREND_ANALYSIS,
    JOB_SUMMARY_GENERATION,
)

__all__ = [
    "JOB_GATHERING",
    "JOB_KEYWORD_DISCOVERY",
    "JOB_KEYWORD_EXPANSION",
    "JOB_RELATIONSHIP_ANALYSIS",
    "JOB_TREND_ANALYSIS",
    "JOB_SUMMARY_GENERATION",
    "AUTOMATION_JOB_IDS",
]
