from __future__ import annotations

import uvicorn

from app.net import freeze_listen_config


def main() -> None:
    host, port = freeze_listen_config()
    uvicorn.run("app.main:app", host=host, port=port, reload=False)


if __name__ == "__main__":
    main()
