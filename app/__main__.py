from __future__ import annotations

import uvicorn

from app.net import listen_host, listen_port


def main() -> None:
    uvicorn.run("app.main:app", host=listen_host(), port=listen_port(), reload=False)


if __name__ == "__main__":
    main()
