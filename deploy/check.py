"""Validate resolved Compose settings without printing any secret values."""

import json
import re
import sys


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def validate(config):
    services = config["services"]
    require(set(services) == {"api", "voice", "db", "tunnel"}, "Unexpected VPS services")
    for name, spec in services.items():
        require(not spec.get("ports") and spec.get("network_mode") != "host",
                f"{name} must not publish any ports")
    require(config["networks"]["data"].get("internal") and
            set(services["db"]["networks"]) == {"data"} and
            "data" not in services["tunnel"]["networks"], "Check database isolation")
    db = services["db"]["environment"]
    admin, app = db["POSTGRES_PASSWORD"], db["APP_DB_PASSWORD"]
    require(admin != app and min(len(admin), len(app)) >= 32,
            "Use two different randomly generated database passwords of at least 32 characters")
    for name in ("api", "voice"):
        env = services[name]["environment"]
        require(env["PGUSER"] == "swadhyay_app" and env["PGPASSWORD"] == app,
                f"Use the restricted database role for {name}")
        require(env["SECURE_COOKIE"] == "true", "Secure cookies required")
        require(all(re.fullmatch(r"https://[a-z0-9-]+(?:\.[a-z0-9-]+)+", origin)
                    for origin in env["ALLOWED_ORIGINS"].split(",")),
                "Use exact HTTPS frontend origins without spaces or trailing slashes")
    api = services["api"]["environment"]
    secret = api.get("API_SHARED_SECRET", "")
    require(re.fullmatch(r"[0-9a-f]{64}", secret) and
            secret not in (admin, app, api["SARVAM_API_KEY"], services["tunnel"]["environment"]["TUNNEL_TOKEN"]),
            "Use a separate API_SHARED_SECRET generated with openssl rand -hex 32")
    require(api["SMTP_HOST"] not in ("inbox", "localhost", "127.0.0.1") and
            api["SMTP_PORT"].isdigit() and 0 < int(api["SMTP_PORT"]) <= 65535 and
            int(api["SMTP_PORT"]) != 465 and "@" in api["SMTP_FROM"],
            "Set a real STARTTLS relay, its port (usually 587), and a verified sender")
    require(bool(api["SMTP_USER"]) == bool(api["SMTP_PASSWORD"]),
            "Set both SMTP_USER and SMTP_PASSWORD for authenticated relays")


if __name__ == "__main__":
    try:
        validate(json.load(sys.stdin))
    except json.JSONDecodeError:
        raise SystemExit("Compose could not resolve the VPS configuration") from None
    print("VPS configuration checks passed")
