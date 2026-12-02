from pydantic import BaseModel


class AnalysisSummary(BaseModel):
    """What one analysis run did to the API's findings."""

    findings: int  # detected in this run
    created: int  # new
    updated: int  # already known, refreshed
    resolved: int  # previously detected, no longer present in the spec -> marked fixed
    by_severity: dict[str, int]
