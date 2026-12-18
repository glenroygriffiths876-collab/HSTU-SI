"""Activate an individually issued staff login from a trusted, private handover."""
import json
import re

from fastapi import HTTPException

from .auth import origin, username_rule
from .content import text
from .store import db, initialize, log


FORMAT = "hstu.staff-account.v1"
MAX_PROFILE_BYTES = 4096


def activate_staff(raw):
    if len(raw) > MAX_PROFILE_BYTES:
        raise ValueError("The staff activation file is too large.")
    try:
        profile = json.loads(raw)
    except (ValueError, UnicodeError):
        raise ValueError("Choose a valid HSTU staff activation file.") from None
    required = {"format", "origin", "id", "username", "name", "role", "temporary_password_verifier"}
    if not isinstance(profile, dict) or set(profile) != required or profile["format"] != FORMAT:
        raise ValueError("Choose an HSTU staff activation file in the supported format.")
    if profile["origin"] != origin():
        raise ValueError("This account was issued for another site. Check the deployment's HSTU_ORIGIN.")
    ident, verifier = profile["id"], profile["temporary_password_verifier"]
    if not isinstance(ident, str) or not re.fullmatch(r"[a-f0-9]{32}", ident):
        raise ValueError("The staff activation file has an invalid account identifier.")
    if not isinstance(verifier, str) or not re.fullmatch(r"[a-f0-9]{32}\$[a-f0-9]{128}", verifier):
        raise ValueError("The staff activation file has an invalid password verifier.")
    if profile["role"] not in ("manager", "editor", "reviewer"):
        raise ValueError("Choose a content manager, editor or reviewer activation file.")
    try:
        username = username_rule(profile["username"])
        name = text(profile["name"], 150, required=True)
    except HTTPException as exc:
        raise ValueError(exc.detail) from None

    initialize()
    with db(True) as conn:
        matches = conn.execute(
            "SELECT id, username FROM users WHERE id=? OR username=?", (ident, username)
        ).fetchall()
        if matches:
            if len(matches) == 1 and matches[0]["id"] == ident and matches[0]["username"] == username:
                return False
            raise ValueError("A different account already uses that name or identifier.")
        conn.execute(
            "INSERT INTO users(id,username,name,role,password,must_change) VALUES(?,?,?,?,?,1)",
            (ident, username, name, profile["role"], verifier),
        )
        log(conn, None, "Activated staff account", ident, username)
    return True
