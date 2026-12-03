from pydantic import BaseModel


class AuthTestSummary(BaseModel):
    tested: int  # endpoints probed
    skipped_mutating: int  # secured endpoints not probed because they change data
    skipped_unsecured: int  # endpoints not declared as requiring authentication
    unreachable: int  # requests that failed to connect
    findings: int
    created: int
    resolved: int  # earlier findings on probed endpoints that no longer reproduce
