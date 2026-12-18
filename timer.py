import time

class RoundTimer:
    """Usa time.monotonic (independe da atualização visual)."""
    def __init__(self, duration=150):
        self.duration = duration
        self.t0 = None
        self.launch_time = None
        self.finished = False

    def start(self):
        if self.t0 is None:
            self.t0 = time.monotonic()

    @property
    def running(self):
        return self.t0 is not None and not self.finished

    def elapsed(self):
        return 0.0 if self.t0 is None else min(time.monotonic() - self.t0, self.duration)

    def remaining(self):
        return self.duration - self.elapsed()

    def finish_launches(self):
        if self.t0 is None or self.launch_time is not None:
            return False  # sem finalização duplicada
        self.launch_time = self.elapsed()
        return True

    def check_end(self):
        if self.running and self.remaining() <= 0:
            self.finished = True
            return True
        return False

def fmt(sec):
    sec = max(0, sec); return f"{int(sec//60):02d}:{sec%60:04.1f}"
