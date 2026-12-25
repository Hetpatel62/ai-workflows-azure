import os

def env(name, default=""):
    return os.getenv(name, default)

def role_for(code: str) -> str:
    """Role is decided on the server from a secret access code."""
    for role in ("manager", "staff"):
        secret = env(f"{role.upper()}_CODE")
        if secret and code == secret:
            return role
    return "public"

AUDIENCES = {"public": ["public"], "staff": ["public", "staff"],
             "manager": ["public", "staff", "manager"]}
