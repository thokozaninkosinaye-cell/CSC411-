"""Short-lived signed JWT access tokens (HS256).

An officer exchanges a long-lived API key once (POST /api/v1/auth/token) for a token that expires
quickly, then sends `Authorization: Bearer <token>`. The algorithm is pinned on verification
(prevents "alg: none" and algorithm-confusion attacks) and exp/iat/sub/role claims are mandatory."""
import time
import uuid

import jwt

ALGORITHM = "HS256"
ISSUER = "legal-status-checker"


def issue(secret, officer, role, ttl):
    now = int(time.time())
    payload = {"iss": ISSUER, "sub": officer, "role": role, "iat": now, "exp": now + int(ttl),
               "jti": uuid.uuid4().hex}
    return jwt.encode(payload, secret, algorithm=ALGORITHM)


def verify(secret, token):
    """Returns the claims or raises jwt.PyJWTError."""
    return jwt.decode(token, secret, algorithms=[ALGORITHM], issuer=ISSUER,
                      options={"require": ["exp", "iat", "sub", "role"]})
