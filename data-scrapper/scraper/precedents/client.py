"""Polite HTTP client for supremecourt.gov.bd.

One connection, at least MIN_DELAY seconds (plus jitter) between any two requests, only
inside the night window in Dhaka, and a hard stop after MAX_CONSECUTIVE_ERRORS failures.
No automatic retries: a failure is counted, waited out and reported, never hammered.
"""

import random
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import requests

DHAKA = ZoneInfo("Asia/Dhaka")
MIN_DELAY = 5.0
JITTER = 2.0
NIGHT_START_HOUR = 22  # 22:00 Dhaka
NIGHT_END_HOUR = 6  # 06:00 Dhaka
MAX_CONSECUTIVE_ERRORS = 3
ERROR_PAUSE = 60.0
MAX_PDF_BYTES = 40 * 1024 * 1024
TIMEOUT = (15, 90)
USER_AGENT = "PokkhoAI-precedents-pilot/0.1 (research crawler; 1 request per 5s; night hours)"


class StopCrawl(Exception):
    """Raised when the crawl must stop: outside the night window or too many errors."""


def in_night_window(now: datetime | None = None) -> bool:
    hour = (now or datetime.now(DHAKA)).astimezone(DHAKA).hour
    return hour >= NIGHT_START_HOUR or hour < NIGHT_END_HOUR


class PoliteClient:
    def __init__(self, *, min_delay: float = MIN_DELAY, enforce_night: bool = True, sleep=time.sleep, clock=time.monotonic):
        if min_delay < MIN_DELAY:
            raise ValueError(f"min_delay must be at least {MIN_DELAY}s")
        self.min_delay = min_delay
        self.enforce_night = enforce_night
        self._sleep = sleep
        self._clock = clock
        self._last = None
        self.errors_in_a_row = 0
        self.requests_made = 0
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": USER_AGENT, "Accept-Language": "en,bn;q=0.8"})

    def _wait_turn(self) -> None:
        if self.enforce_night and not in_night_window():
            raise StopCrawl("outside the night window (22:00-06:00 Asia/Dhaka); resume later")
        if self._last is not None:
            gap = self.min_delay + random.uniform(0, JITTER)
            remaining = gap - (self._clock() - self._last)
            if remaining > 0:
                self._sleep(remaining)
        self.requests_made += 1

    def _failed(self, reason: str) -> None:
        self.errors_in_a_row += 1
        if self.errors_in_a_row >= MAX_CONSECUTIVE_ERRORS:
            raise StopCrawl(f"{self.errors_in_a_row} errors in a row, last: {reason}")
        self._sleep(ERROR_PAUSE * self.errors_in_a_row)

    def get(self, url: str, *, pdf: bool = False) -> requests.Response | None:
        """One GET. Returns the response, or None after a counted failure.

        The gap is measured from the END of the previous request (body fully read), so a
        slow download never lets the next request go out early.
        """
        self._wait_turn()
        try:
            return self._get(url, pdf=pdf)
        finally:
            self._last = self._clock()

    def _get(self, url: str, *, pdf: bool) -> requests.Response | None:
        try:
            response = self.session.get(url, timeout=TIMEOUT, stream=pdf)
        except requests.RequestException as exc:
            self._failed(type(exc).__name__)
            return None
        if response.status_code != 200:
            response.close()
            self._failed(f"HTTP {response.status_code}")
            return None
        if pdf:
            body = response.raw.read(MAX_PDF_BYTES + 1, decode_content=True)
            response.close()
            if len(body) > MAX_PDF_BYTES or not body.startswith(b"%PDF"):
                self._failed("not a PDF or too large")
                return None
            response._content = body
        self.errors_in_a_row = 0
        return response
