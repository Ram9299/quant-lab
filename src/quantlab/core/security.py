import hmac
from typing import Literal

from fastapi import Depends, HTTPException, Security, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from quantlab.core.config import settings

bearer_scheme = HTTPBearer(auto_error=False)
Role = Literal["viewer", "operator"]


def require_role(required: Role):
    async def _verify(
        creds: HTTPAuthorizationCredentials | None = Security(bearer_scheme),
    ) -> dict[str, str]:
        if required == "viewer":
            return {"role": "viewer"}

        expected = settings.operator_token
        if not creds or not expected:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing operator bearer token.",
            )
        if not hmac.compare_digest(creds.credentials, expected):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid operator token.",
            )
        return {"role": "operator"}

    return Depends(_verify)