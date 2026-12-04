import socket
import threading
import time
import webbrowser
import uvicorn

from app import app


def find_free_port(preferred: int = 8000) -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        if s.connect_ex(("127.0.0.1", preferred)) != 0:
            return preferred
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_for_server(port: int, timeout: float = 15.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", port)) == 0:
                return True
        time.sleep(0.25)
    return False


def start_server(port: int):
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    port = find_free_port(8000)
    t = threading.Thread(target=start_server, args=(port,), daemon=True)
    t.start()

    wait_for_server(port, timeout=15.0)
    url = f"http://127.0.0.1:{port}"

    try:
        import webview
        webview.create_window(
            "VN Regional Voice Studio Pro",
            url,
            width=1240,
            height=820,
        )
        webview.start()
    except ImportError:
        webbrowser.open(url)
        t.join()
