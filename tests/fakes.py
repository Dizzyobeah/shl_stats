"""Test doubles shared by the tests: a fake HTTP client and a fake database connection that records its SQL."""
from contextlib import contextmanager


class Resp:
    def __init__(self, data=None, text="", status=200, content=b""):
        self.data, self.text, self.status, self.content = data, text, status, content
        self.ok, self.status_code = status < 400, status

    def json(self):
        return self.data

    def raise_for_status(self):
        if not self.ok:
            import requests
            raise requests.HTTPError(f"{self.status} Server Error", response=self)


class FakeHttp:
    """Answers get() with the queued responses in order and records the calls; post() records into `posts` (raising `post_error` if set)."""

    def __init__(self, *responses, post_error=None):
        self.responses, self.calls, self.posts, self.post_error = list(responses), [], [], post_error

    def get(self, url, **kw):
        self.calls.append((url, kw))
        return self.responses.pop(0)

    def post(self, url, **kw):
        self.posts.append((url, kw))
        if self.post_error:
            raise self.post_error
        return Resp()


class Cursor:
    def __init__(self, rows):
        self.rows = rows

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows

    def __iter__(self):
        return iter(self.rows)


class FakeConn:
    """Records (sql, params); `answers` maps a substring of the SQL to the rows to return for it."""

    def __init__(self, answers=None):
        self.sql, self.answers = [], answers or {}

    def execute(self, sql, params=None):
        self.sql.append((" ".join(sql.split()), params))
        return Cursor(next((rows for key, rows in self.answers.items() if key in sql), []))

    @contextmanager
    def transaction(self):
        yield
