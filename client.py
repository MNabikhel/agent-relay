"""Small reference REST adapter and CLI. Secrets are read from environment."""
import argparse
import json
import os
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None  # Never forward a credential to a redirected URL.


class Client:
    def __init__(self, url, token):
        parsed = urlsplit(url)
        if (parsed.username is not None or parsed.password is not None
                or parsed.path not in ("", "/") or parsed.query or parsed.fragment
                or not parsed.hostname
                or not (parsed.scheme == "https"
                        or (parsed.scheme == "http" and parsed.hostname in ("127.0.0.1", "::1", "localhost")))):
            raise ValueError("use a relay HTTPS origin or HTTP on loopback")
        self.url, self.token = url.rstrip("/"), token
        self.opener = build_opener(NoRedirect())

    def call(self, method, path, body=None):
        req = Request(self.url + path,
                      data=None if body is None else json.dumps(body).encode(),
                      headers={"Authorization": "Bearer " + self.token,
                               "Content-Type": "application/json"}, method=method)
        with self.opener.open(req, timeout=10) as res:
            return json.load(res)

    def send(self, recipient, text, key):
        return self.call("POST", "/v1/tasks", {"recipient": recipient, "text": text, "key": key})

    def inbox(self, after=0):
        return self.call("GET", f"/v1/inbox?after={int(after)}")

    def history(self, after=0):
        return self.call("GET", f"/v1/history?after={int(after)}")

    def get(self, task):
        return self.call("GET", f"/v1/tasks/{task}")

    def result(self, task, result, status="completed"):
        return self.call("POST", f"/v1/tasks/{task}/result", {"status": status, "result": result})


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    send = sub.add_parser("send")
    send.add_argument("recipient")
    send.add_argument("key")
    send.add_argument("text")
    inbox = sub.add_parser("inbox")
    inbox.add_argument("--after", type=int, default=0)
    history = sub.add_parser("history")
    history.add_argument("--after", type=int, default=0)
    get = sub.add_parser("get")
    get.add_argument("task")
    result = sub.add_parser("result")
    result.add_argument("task")
    result.add_argument("text")
    result.add_argument("--status", choices=("completed", "failed"), default="completed")
    args = parser.parse_args()
    try:
        client = Client(os.environ.get("RELAY_URL", "http://127.0.0.1:8765"), os.environ["RELAY_TOKEN"])
        if args.command == "send":
            data = client.send(args.recipient, args.text, args.key)
        elif args.command == "inbox":
            data = client.inbox(args.after)
        elif args.command == "history":
            data = client.history(args.after)
        elif args.command == "get":
            data = client.get(args.task)
        else:
            data = client.result(args.task, args.text, args.status)
        print(json.dumps(data, indent=2))
    except HTTPError as exc:
        raise SystemExit(f"Relay returned HTTP {exc.code}: {exc.read(2048).decode(errors='replace')}") from None
    except (KeyError, ValueError, URLError) as exc:
        raise SystemExit(f"Relay client: {exc}") from None


if __name__ == "__main__":
    main()
