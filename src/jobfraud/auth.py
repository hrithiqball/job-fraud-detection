"""Sign-in checks for the API.

Users sign in with Clerk in the browser, which sends a short-lived session token
(an RS256 JWT) with every API call. We check it here against Clerk's public keys
(JWKS). RS256 verification is done in pure Python so the Worker needs no extra
packages.

The admin is separate from Clerk: one email and password from the Worker's
settings, exchanged for a random session token kept (hashed) in D1.
"""

import base64
import hashlib
import hmac
import json
import secrets
import time

# DER prefix of an EMSA-PKCS1-v1_5 SHA-256 DigestInfo (RFC 8017, section 9.2).
_SHA256_PREFIX = bytes.fromhex("3031300d060960864801650304020105000420")
LEEWAY = 10  # seconds of clock skew allowed
ADMIN_SESSION_SECONDS = 8 * 3600


class AuthError(Exception):
    pass


def b64url_decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def frontend_api(publishable_key: str) -> str:
    """Clerk's publishable key is `pk_test_` or `pk_live_` plus base64("<frontend api host>$")."""
    try:
        encoded = publishable_key.split("_", 2)[2]
        host = base64.b64decode(encoded + "=" * (-len(encoded) % 4)).decode()
    except (IndexError, ValueError, UnicodeDecodeError) as e:
        raise AuthError("CLERK_PUBLISHABLE_KEY is not a valid publishable key") from e
    if not host.endswith("$"):
        raise AuthError("CLERK_PUBLISHABLE_KEY is not a valid publishable key")
    return host[:-1]


def rs256_verify(message: bytes, signature: bytes, n: int, e: int) -> bool:
    k = (n.bit_length() + 7) // 8
    if len(signature) != k:
        return False
    s = int.from_bytes(signature, "big")
    if s >= n:
        return False
    em = pow(s, e, n).to_bytes(k, "big")
    t = _SHA256_PREFIX + hashlib.sha256(message).digest()
    expected = b"\x00\x01" + b"\xff" * (k - len(t) - 3) + b"\x00" + t
    return hmac.compare_digest(em, expected)


def verify_jwt(token: str, jwks: dict, *, issuer: str, authorized_parties=(), now=None) -> dict:
    """Return the claims of a valid Clerk session token, or raise AuthError."""
    try:
        head_b64, body_b64, sig_b64 = token.split(".")
        header = json.loads(b64url_decode(head_b64))
        claims = json.loads(b64url_decode(body_b64))
        signature = b64url_decode(sig_b64)
    except ValueError as e:
        raise AuthError("malformed token") from e
    if header.get("alg") != "RS256":
        raise AuthError("unsupported token algorithm")
    key = next((k for k in jwks.get("keys", []) if k.get("kid") == header.get("kid")), None)
    if key is None or key.get("kty") != "RSA":
        raise AuthError("unknown signing key")
    n = int.from_bytes(b64url_decode(key["n"]), "big")
    e = int.from_bytes(b64url_decode(key["e"]), "big")
    if not rs256_verify(f"{head_b64}.{body_b64}".encode(), signature, n, e):
        raise AuthError("bad signature")

    now = time.time() if now is None else now
    if claims.get("exp", 0) < now - LEEWAY:
        raise AuthError("token expired")
    if claims.get("nbf", 0) > now + LEEWAY:
        raise AuthError("token not yet valid")
    if claims.get("iss") != issuer:
        raise AuthError("wrong issuer")
    if authorized_parties and claims.get("azp") and claims["azp"] not in authorized_parties:
        raise AuthError("token issued for another site")
    if not claims.get("sub"):
        raise AuthError("token has no user")
    return claims


class ClerkVerifier:
    """Verifies tokens for one Clerk application, caching its public keys."""

    def __init__(self, publishable_key: str, fetch_json, authorized_parties=()):
        host = frontend_api(publishable_key)
        self.issuer = f"https://{host}"
        self.jwks_url = f"https://{host}/.well-known/jwks.json"
        self.fetch_json = fetch_json
        self.authorized_parties = tuple(authorized_parties)
        self._jwks = None

    async def verify(self, token: str) -> dict:
        if self._jwks is None:
            self._jwks = await self.fetch_json(self.jwks_url)
        try:
            return verify_jwt(token, self._jwks, issuer=self.issuer,
                              authorized_parties=self.authorized_parties)
        except AuthError as e:
            if str(e) != "unknown signing key":
                raise
            # Clerk rotated its keys: fetch them once more.
            self._jwks = await self.fetch_json(self.jwks_url)
            return verify_jwt(token, self._jwks, issuer=self.issuer,
                              authorized_parties=self.authorized_parties)


def check_admin_login(email: str, password: str, admin_email: str, admin_password: str) -> bool:
    if not admin_email or not admin_password:
        return False
    ok_email = hmac.compare_digest(email.strip().lower().encode(), admin_email.strip().lower().encode())
    ok_password = hmac.compare_digest(password.encode(), admin_password.encode())
    return ok_email and ok_password


def new_admin_token() -> tuple[str, str, int]:
    """(token for the browser, hash to store, expiry as unix time)."""
    token = secrets.token_urlsafe(32)
    return token, hash_token(token), int(time.time()) + ADMIN_SESSION_SECONDS


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
