import argparse
import json
from urllib.parse import parse_qs, urlparse
from .agent import Runner
from .http import serve
from .provider import ResponsesProvider
from .store import Store


def main():
    parser = argparse.ArgumentParser(description="Agent Workbench — ticket triage with approval")
    parser.add_argument("--db", default="agent.sqlite3")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run")
    run.add_argument("prompt")
    run.add_argument("--live", action="store_true")
    decision = sub.add_parser("decide")
    decision.add_argument("proposal_id")
    decision.add_argument("--approve", action="store_true", help="Without this flag, reject the proposal")
    inspect = sub.add_parser("inspect")
    inspect.add_argument("run_id")
    server = sub.add_parser("serve")
    server.add_argument("--port", type=int, default=8012)
    server.add_argument("--live", action="store_true")
    args = parser.parse_args()
    store = Store(args.db)
    runner = Runner(store)
    provider = ResponsesProvider() if getattr(args, "live", False) else None
    if args.command == "run":
        result = runner.run(args.prompt, provider)
    elif args.command == "decide":
        result = store.decide(args.proposal_id, args.approve)
    elif args.command == "inspect":
        result = store.get_run(args.run_id)
    else:
        def dispatch(method, raw_path, data):
            url = urlparse(raw_path)
            if method == "GET" and url.path == "/api/status":
                return {"mode": "live" if provider else "offline", "tickets": store.tickets()}
            if method == "POST" and url.path == "/api/run":
                return runner.run(data.get("prompt"), provider)
            if method == "GET" and url.path == "/api/run":
                return store.get_run(parse_qs(url.query).get("id", [""])[0])
            if method == "POST" and url.path == "/api/decision":
                return store.decide(data.get("proposal_id"), data.get("approve"))
            raise LookupError()

        serve(args.port, dispatch)
        return
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
