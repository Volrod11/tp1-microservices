from datetime import datetime, timedelta, timezone
import jwt
from auth_config import JWT_AUDIENCE, JWT_ISSUER, JWT_SECRET


def create_access_token(user_id: str) -> str:
    claims = {
        "sub": user_id,
        "iss": JWT_ISSUER,
        "aud": JWT_AUDIENCE,
        "exp": datetime.now(timezone.utc) + timedelta(minutes=15),
    }
    return jwt.encode(claims, JWT_SECRET, algorithm="HS256")


if __name__ == "__main__":
    print(create_access_token("ana"))
