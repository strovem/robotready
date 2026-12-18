"""Loopback-only Studio launcher. Keep the chosen socket until shutdown."""
import errno
import socket

import uvicorn


def bind_local(preferred: int = 8765) -> socket.socket:
    sock = socket.socket()
    try:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            sock.bind(("127.0.0.1", preferred))
        except OSError as exc:
            if exc.errno != errno.EADDRINUSE and getattr(exc, "winerror", None) not in (10013, 10048):
                raise
            print(f"{preferred} kullanilamiyor. Mevcut uygulama acik kalacak.", flush=True)
            sock.bind(("127.0.0.1", 0))
        sock.listen()
        return sock
    except BaseException:
        sock.close()
        raise


def main(app="robotready.api.app:app", *, access_log=True):
    with bind_local() as sock:
        port = sock.getsockname()[1]
        config = uvicorn.Config(app, host="127.0.0.1",
                                port=port, use_colors=False, access_log=access_log,
                                proxy_headers=False)
        server = uvicorn.Server(config)
        print(f"RobotReady - http://127.0.0.1:{port}/ - Durdurmak icin Ctrl+C", flush=True)
        server.run(sockets=[sock])
        if not server.started:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
