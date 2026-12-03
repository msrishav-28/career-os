"""Provision the CRM foreign-key target after schema migration."""

import asyncio
from sqlalchemy import text
from config.settings import settings
from db.session import engine


async def main():
    owner = settings.OWNER_USER_ID
    if owner is None:
        raise SystemExit("Set OWNER_USER_ID before starting the backend")
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO users (id, email) VALUES (:id, :email) ON CONFLICT (id) DO NOTHING"
            ),
            {"id": owner, "email": f"{owner}@owner.invalid"},
        )
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
