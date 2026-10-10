import json
from contextlib import contextmanager
from pathlib import Path
import sqlite3
import time
import uuid

SEED = [
    ("T-101", "登录失败 Login failure", "高优先级：客户在重置密码后无法登录。请检查会话缓存。", "open", "high"),
    ("T-102", "账单重复 Billing duplicate", "客户报告同一订单出现两条账单，需要人工核对。", "open", "high"),
    ("T-103", "导出慢 Export slow", "导出一万行数据耗时较长，需要进一步复现。", "open", "normal"),
    ("T-104", "暗色主题 Dark mode", "希望支持暗色界面，属于功能建议。", "open", "low"),
]
STATUSES = {"open", "in_progress", "resolved"}


class ConflictError(ValueError):
    pass


class Store:
    def __init__(self, path: str | Path):
        self.path = str(path)
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS tickets (id TEXT PRIMARY KEY, title TEXT, body TEXT, status TEXT, priority TEXT, version INTEGER DEFAULT 0);
                CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, prompt TEXT, mode TEXT, status TEXT, summary TEXT, trace TEXT, usage TEXT, created REAL);
                CREATE TABLE IF NOT EXISTS proposals (id TEXT PRIMARY KEY, run_id TEXT, ticket_id TEXT, old_status TEXT, new_status TEXT, reason TEXT, version INTEGER, state TEXT, created REAL);
            """)
            db.executemany("INSERT OR IGNORE INTO tickets(id,title,body,status,priority) VALUES (?,?,?,?,?)", SEED)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def tickets(self):
        with self.connect() as db:
            return [dict(row) for row in db.execute("SELECT * FROM tickets ORDER BY id")]

    def get_ticket(self, ticket_id: str) -> dict:
        with self.connect() as db:
            row = db.execute("SELECT * FROM tickets WHERE id=?", (ticket_id,)).fetchone()
        if row is None:
            raise ValueError("Unknown ticket")
        return dict(row)

    def search(self, query: str):
        if not isinstance(query, str) or len(query) > 200:
            raise ValueError("Query must be a string of at most 200 characters")
        query = query.lower().strip()
        return [t for t in self.tickets() if not query or query in (t["title"] + t["body"] + t["priority"]).lower()]

    def create_run(self, prompt: str, mode: str) -> str:
        run_id = uuid.uuid4().hex
        with self.connect() as db:
            db.execute("INSERT INTO runs VALUES (?,?,?,?,?,?,?,?)", (run_id, prompt, mode, "running", "", "[]", "{}", time.time()))
        return run_id

    def save_run(self, run_id: str, status: str, summary: str, trace: list, usage: dict):
        with self.connect() as db:
            db.execute("UPDATE runs SET status=?,summary=?,trace=?,usage=? WHERE id=?",
                       (status, summary, json.dumps(trace, ensure_ascii=False), json.dumps(usage), run_id))
            if status == "failed":
                db.execute("UPDATE proposals SET state='cancelled' WHERE run_id=? AND state='pending'", (run_id,))

    def get_run(self, run_id: str):
        with self.connect() as db:
            row = db.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
            if row is None:
                raise ValueError("Unknown run")
            result = dict(row)
            result["trace"] = json.loads(result["trace"])
            result["usage"] = json.loads(result["usage"])
            result["proposals"] = [dict(p) for p in db.execute("SELECT * FROM proposals WHERE run_id=? ORDER BY created,id", (run_id,))]
        return result

    def propose(self, run_id: str, ticket_id: str, new_status: str, reason: str):
        if not isinstance(new_status, str) or new_status not in STATUSES:
            raise ValueError("Invalid status")
        if not isinstance(reason, str) or not 1 <= len(reason.strip()) <= 500:
            raise ValueError("Reason must contain 1–500 characters")
        ticket = self.get_ticket(ticket_id)
        if ticket["status"] == new_status:
            raise ValueError("Ticket already has that status")
        proposal_id = uuid.uuid4().hex
        with self.connect() as db:
            if db.execute("SELECT id FROM runs WHERE id=? AND status='running'", (run_id,)).fetchone() is None:
                raise ValueError("Run is not active")
            db.execute("INSERT INTO proposals VALUES (?,?,?,?,?,?,?,?,?)", (
                proposal_id, run_id, ticket_id, ticket["status"], new_status, reason.strip(), ticket["version"], "pending", time.time()))
        return {"proposal_id": proposal_id, "ticket_id": ticket_id, "old_status": ticket["status"],
                "new_status": new_status, "state": "pending", "note": "No change applied. User approval is required."}

    def decide(self, proposal_id: str, approve: bool):
        if type(approve) is not bool:
            raise ValueError("approve must be a boolean")
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT p.*, r.status AS run_status FROM proposals p JOIN runs r ON r.id=p.run_id WHERE p.id=?", (proposal_id,)).fetchone()
            if row is None:
                raise ValueError("Unknown proposal")
            if row["state"] != "pending" or row["run_status"] != "completed":
                raise ConflictError("Proposal is not pending or run has not completed")
            if time.time() - row["created"] > 3600:
                raise ConflictError("Proposal expired after one hour; run the agent again")
            if approve:
                changed = db.execute("UPDATE tickets SET status=?,version=version+1 WHERE id=? AND version=? AND status=?",
                                     (row["new_status"], row["ticket_id"], row["version"], row["old_status"])).rowcount
                if not changed:
                    raise ConflictError("Ticket changed since proposal; run the agent again")
            state = "approved" if approve else "rejected"
            db.execute("UPDATE proposals SET state=? WHERE id=?", (state, proposal_id))
            run = db.execute("SELECT trace FROM runs WHERE id=?", (row["run_id"],)).fetchone()
            trace = json.loads(run["trace"])
            trace.append({"event": "human_decision", "proposal_id": proposal_id, "state": state, "time": time.time()})
            db.execute("UPDATE runs SET trace=? WHERE id=?", (json.dumps(trace, ensure_ascii=False), row["run_id"]))
        return {"proposal_id": proposal_id, "state": state, "ticket": self.get_ticket(row["ticket_id"])}
