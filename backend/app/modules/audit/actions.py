"""Audit action names: "<category>.<verb>". The category drives the filter in the UI."""


class Action:
    API_CREATED = "api.created"
    API_UPDATED = "api.updated"
    API_DELETED = "api.deleted"
    API_AUTHORIZATION_GRANTED = "api.authorization_granted"
    API_AUTHORIZATION_REVOKED = "api.authorization_revoked"
    ENDPOINT_CREATED = "endpoint.created"
    ENDPOINT_DELETED = "endpoint.deleted"
    SPEC_IMPORTED = "spec.imported"
    SPEC_ANALYZED = "spec.analyzed"
    AUTH_TEST_RUN = "authtest.run"
    JWT_ANALYZED = "jwt.analyzed"
    IDENTITY_CREATED = "identity.created"
    IDENTITY_UPDATED = "identity.updated"
    IDENTITY_DELETED = "identity.deleted"
    OBJECTREF_CREATED = "objectref.created"
    OBJECTREF_DELETED = "objectref.deleted"
    BOLA_TEST_RUN = "bola.run"
    SCAN_LAUNCHED = "scan.launched"
    FINDING_STATUS_CHANGED = "finding.status_changed"
    ORG_CREATED = "org.created"
    ORG_RENAMED = "org.renamed"
    MEMBER_ROLE_CHANGED = "member.role_changed"
    MEMBER_REMOVED = "member.removed"
    MEMBER_LEFT = "member.left"
    INVITATION_CREATED = "invitation.created"
    INVITATION_REVOKED = "invitation.revoked"
    INVITATION_ACCEPTED = "invitation.accepted"


CATEGORIES = ["api", "identity", "objectref", "bola", "scan", "endpoint", "spec", "authtest", "jwt", "finding", "org", "member", "invitation"]
