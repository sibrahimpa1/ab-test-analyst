"""Who is calling. Two ways, chosen when the service starts and never guessed:

- Tokens (the default): a bearer token per user. Only its SHA-256 is configured, and it is compared in constant time.
- TrustedHeader: the X-User header, for a deployment behind an SSO proxy that sets it, and for the local demo."""
import hashlib
import hmac
import re
import secrets


class Unauthenticated(Exception):
    pass


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def new_token():
    t = secrets.token_urlsafe(32)
    return t, digest(t)


class Tokens:
    mode = "token"

    def __init__(self, hashes):
        if not hashes or not all(re.fullmatch(r"[0-9a-f]{64}", h) for h in hashes.values()):
            raise ValueError("LIFT_TOKENS must look like ana=<sha256>,jonah=<sha256>")
        self.hashes = dict(hashes)

    @classmethod
    def parse(cls, text):
        return cls(dict(p.strip().split("=", 1) if "=" in p else (p, "") for p in text.split(",") if p.strip()))

    def user(self, headers):
        scheme, _, token = headers.get("authorization", "").partition(" ")
        got, found = digest(token), None
        for user, h in self.hashes.items():  # every hash is compared, so timing says nothing about which one matched
            if hmac.compare_digest(got, h):
                found = user
        if scheme.lower() != "bearer" or not token or found is None:
            raise Unauthenticated("Sign in with a bearer token.")
        return found


class TrustedHeader:
    mode = "header"

    def user(self, headers):
        u = headers.get("x-user", "").strip()
        if not u:
            raise Unauthenticated("Send X-User.")
        return u
