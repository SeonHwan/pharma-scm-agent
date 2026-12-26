import threading
import time
from collections import defaultdict, deque


class RateLimiter:
    def __init__(self, max_requests, window_s=60.0, clock=time.monotonic):
        self.max, self.window, self.clock = max_requests, window_s, clock
        self._hits = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key):
        now = self.clock()
        with self._lock:
            q = self._hits[key]
            while q and now - q[0] >= self.window:
                q.popleft()
            if len(q) >= self.max:
                return False, max(1, int(self.window - (now - q[0])) + 1)
            q.append(now)
            return True, 0
