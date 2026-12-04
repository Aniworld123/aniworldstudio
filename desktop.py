import threading
import time
import uvicorn
import webbrowser

from app import app


def start_server():
    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="warning")


if __name__ == "__main__":
    t = threading.Thread(target=start_server, daemon=True)
    t.start()
    time.sleep(1.2)

    try:
        import webview
        webview.create_window(
            "VN Regional Voice Studio Pro",
            "http://127.0.0.1:8000",
            width=1200,
            height=800,
        )
        webview.start()
    except ImportError:
        webbrowser.open("http://127.0.0.1:8000")
        t.join()
