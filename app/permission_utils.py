ROLE_ACCESS = {
    "employee": ["public_internal"],
    "manager": ["public_internal", "manager_only"],
    "hr_admin": ["public_internal", "manager_only", "hr_only"],
    "external": []
}


def allowed_access_levels(role: str) -> list[str]:
    """Access levels a role may read. Unknown roles get nothing (deny by default)."""
    return list(ROLE_ACCESS.get(role, []))


def is_allowed(payload: dict, role: str) -> bool:
    return payload.get("access_level") in allowed_access_levels(role)
