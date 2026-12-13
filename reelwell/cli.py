"""`reelwell serve`, `reelwell create-key`, and `reelwell local` (optional local Mac playback helper)."""
from __future__ import annotations

import argparse
import sys


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="reelwell", description="Reelwell — Every cut, one room.")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("serve", help="run the Reelwell server")
    s.add_argument("--host")
    s.add_argument("--port", type=int)

    k = sub.add_parser("create-key", help="create an rwk_ API key for an account")
    k.add_argument("--email", required=True)
    k.add_argument("--name", default="CLI")
    k.add_argument("--read", action="store_true")

    a = p.parse_args(argv)
    if a.cmd == "serve":
        import uvicorn
        from .app import create_app
        from .config import Settings

        st = Settings.from_env()
        uvicorn.run(create_app(st), host=a.host or st.bind, port=a.port or st.port, proxy_headers=False)
        return 0

    if a.cmd == "create-key":
        from .auth import Auth
        from .config import Settings
        from .db import DB

        st = Settings.from_env()
        auth = Auth(DB(st.data / "reelwell.sqlite"))
        u = auth.find_user(a.email)
        if not u:
            print(f"No account with email {a.email}.", file=sys.stderr)
            return 2
        raw, _ = auth.issue(u["id"], "key", a.name, "read" if a.read else "full")
        print(raw)
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
