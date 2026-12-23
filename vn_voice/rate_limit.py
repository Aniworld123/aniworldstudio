"""Giới hạn tần suất gọi API. Chỉ dùng thư viện chuẩn của Python."""
import threading
import time
from collections import defaultdict, deque
from typing import Deque, Dict


class RateLimiter:
    """Cửa sổ trượt trong bộ nhớ. Trên serverless mỗi instance đếm riêng,
    nên đây là lớp chặn cơ bản chứ không phải giới hạn tuyệt đối."""

    def __init__(self):
        self._hits: Dict[str, Deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def hit(self, key: str, limit: int, window: float) -> bool:
        """Ghi nhận một lần gọi; trả về False nếu đã vượt giới hạn."""
        now = time.monotonic()
        with self._lock:
            q = self._hits[key]
            while q and now - q[0] > window:
                q.popleft()
            if len(q) >= limit:
                return False
            q.append(now)
            return True

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()
