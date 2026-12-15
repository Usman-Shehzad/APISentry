"""Role ladder for function-level authorization tests. A higher rank may do everything a lower one may."""

ROLES = ("user", "manager", "admin")
RANK = {role: i for i, role in enumerate(ROLES)}
ROLE_PATTERN = "^(user|manager|admin)$"

# Paths that usually mean "privileged": used only to *suggest* a minimum role, never applied silently.
ADMIN_HINTS = ("/admin", "/internal", "/management", "/manage", "/superuser", "/staff", "/backoffice")


def suggest_min_role(path: str) -> str | None:
    lowered = path.lower()
    return "admin" if any(f"{h}/" in f"{lowered}/" for h in ADMIN_HINTS) else None
