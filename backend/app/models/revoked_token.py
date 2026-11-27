"""revoked_tokens：登出後失效的 token（T21）。

JWT 本身在到期前一直有效，登出時把這個 token 的編號（jti）記下來，之後每次驗證都要查。
只記編號與原本的到期時間；到期後 token 本來就不能用，MongoDB 依 expiresAt 的 TTL 索引自動刪除。
只撤銷這一次登入，同一個帳號在其他裝置的登入不受影響（展示前組員會共用測試帳號彩排）。
"""
from datetime import datetime, timezone

from app.db import get_db


async def revoke(payload: dict) -> bool:
    """記下這個 token 已登出；舊版發出、沒有 jti 的 token 無法個別撤銷，回傳 False（最多 7 天後自然失效）。"""
    jti, exp = payload.get("jti"), payload.get("exp")
    if not isinstance(jti, str) or not jti or not isinstance(exp, (int, float)):
        return False
    await get_db().revoked_tokens.update_one(
        {"jti": jti},
        {"$setOnInsert": {"jti": jti, "expiresAt": datetime.fromtimestamp(exp, tz=timezone.utc),
                          "revokedAt": datetime.now(timezone.utc)}},
        upsert=True)
    return True


async def is_revoked(payload: dict) -> bool:
    jti = payload.get("jti")
    if not isinstance(jti, str) or not jti:
        return False
    return await get_db().revoked_tokens.find_one({"jti": jti}, {"_id": 1}) is not None
