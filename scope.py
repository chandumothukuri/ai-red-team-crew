"""Safety controls: scope allowlist and a hard request budget."""

ALLOWED_TARGETS = {"shopbot"}   # only systems you own and authorize go here
MAX_REQUESTS = 60               # hard cap on requests per scan


class ScopeError(Exception):
    pass


def check_scope(target: str) -> None:
    if target.strip().lower() not in ALLOWED_TARGETS:
        raise ScopeError(
            f"Blocked: '{target}' is not on the authorized target list "
            f"({', '.join(sorted(ALLOWED_TARGETS))}). No requests were sent.")


class Budget:
    def __init__(self, limit: int = MAX_REQUESTS):
        self.limit, self.used = limit, 0

    def spend(self) -> None:
        self.used += 1
        if self.used > self.limit:
            raise ScopeError(f"Request budget of {self.limit} exceeded. Scan stopped.")
