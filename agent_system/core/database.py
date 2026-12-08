"""Durable application data on SQLite or PostgreSQL. No external API required."""
import copy
import hashlib
import json
import os
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from agent_system.core import conversation_state as chat
from agent_system.core.vision import image_key

load_dotenv()


def now():
    return datetime.now(timezone.utc).isoformat()


class SessionQuota(ValueError):
    pass


class ConversationBusy(ValueError):
    pass


class Database:
    def __init__(self, backend=None, path=None, url=None, legacy_dir=None):
        self.backend = backend or os.getenv("STORAGE_BACKEND", "postgres" if os.getenv("DATABASE_URL") else "sqlite")
        self.backend = self.backend.lower().strip()
        if self.backend == "postgresql":
            self.backend = "postgres"
        if self.backend not in ("sqlite", "postgres"):
            raise ValueError("STORAGE_BACKEND must be sqlite or postgres. Legacy JSON files are imported automatically.")
        original_dir = Path(__file__).resolve().parents[1] / "storage"
        self.data_dir = Path(os.getenv("NAML_DATA_DIR", str(original_dir))).resolve()
        self.path = str(Path(path or os.getenv("DATABASE_PATH", str(self.data_dir / "naml.sqlite3"))).resolve())
        self.url = url or os.getenv("DATABASE_URL", "")
        self.pool = None
        if self.backend == "postgres" and not self.url:
            raise ValueError("PostgreSQL requires DATABASE_URL")
        if self.backend == "postgres":
            from psycopg_pool import ConnectionPool
            self.pool = ConnectionPool(self.url, min_size=1, max_size=int(os.getenv("DB_POOL_MAX_SIZE", "5")),
                                       timeout=10, max_waiting=50, kwargs={"connect_timeout": 10})
        if self.backend == "sqlite":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
            with sqlite3.connect(self.path, timeout=30) as conn:
                conn.execute("PRAGMA journal_mode=WAL")
        with self.connection(write=True) as conn:
            self.lock(conn, "schema:base:v1")
            conn.execute("CREATE TABLE IF NOT EXISTS naml_documents (key TEXT PRIMARY KEY, data TEXT NOT NULL)")
            conn.execute("CREATE TABLE IF NOT EXISTS naml_sessions (session_id TEXT PRIMARY KEY, user_id TEXT NOT NULL, created_at TEXT NOT NULL, status TEXT NOT NULL, data TEXT NOT NULL)")
            conn.execute("CREATE INDEX IF NOT EXISTS naml_sessions_user_date ON naml_sessions (user_id, created_at)")
            conn.execute("CREATE INDEX IF NOT EXISTS naml_sessions_date ON naml_sessions (created_at DESC, session_id DESC)")
        from agent_system.core import task_queue
        task_queue.initialize(self)
        self._initialize_conversation_index()
        self.import_legacy(Path(legacy_dir) if legacy_dir else original_dir)

    @contextmanager
    def connection(self, write=False):
        if self.backend == "sqlite":
            conn = sqlite3.connect(self.path, timeout=30)
            conn.execute("PRAGMA busy_timeout=30000")
            if write:
                conn.execute("BEGIN IMMEDIATE")
        else:
            with self.pool.connection() as conn:
                yield conn
            return
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def close(self):
        if self.pool is not None:
            self.pool.close()

    def _initialize_conversation_index(self):
        # Transactional, repeatable migration; summaries never contain message bodies.
        with self.connection(write=True) as conn:
            self.lock(conn, "migration:conversation_summaries:v1")
            conn.execute("CREATE TABLE IF NOT EXISTS naml_conversations (conversation_id TEXT PRIMARY KEY, user_id TEXT NOT NULL, updated_at TEXT NOT NULL, title TEXT NOT NULL, project_id TEXT, summary TEXT NOT NULL)")
            conn.execute("CREATE INDEX IF NOT EXISTS naml_conversations_user_updated ON naml_conversations (user_id, updated_at DESC, conversation_id DESC)")
            conn.execute("CREATE INDEX IF NOT EXISTS naml_conversations_project ON naml_conversations (user_id, project_id, updated_at DESC)")
            conn.execute("CREATE TABLE IF NOT EXISTS naml_migrations (name TEXT PRIMARY KEY)")
            if not self.execute(conn, "SELECT 1 FROM naml_migrations WHERE name=?", ("conversation_summaries:v1",)).fetchone():
                cursor = self.execute(conn, "SELECT data FROM naml_documents WHERE key LIKE ?", ("conversation:%",))
                while rows := cursor.fetchmany(100):
                    for row in rows:
                        self._index_conversation(conn, json.loads(row[0]))
                self.execute(conn, "INSERT INTO naml_migrations (name) VALUES (?)", ("conversation_summaries:v1",))

    def _index_conversation(self, conn, value):
        summary = {k: v for k, v in value.items() if k not in ("messages", "branches")}
        summary.setdefault("branch_id", "main")
        summary.setdefault("revision", 0)
        summary["message_count"] = len(value.get("messages", []))
        self.execute(conn, "INSERT INTO naml_conversations (conversation_id,user_id,updated_at,title,project_id,summary) VALUES (?,?,?,?,?,?) ON CONFLICT (conversation_id) DO UPDATE SET user_id=excluded.user_id,updated_at=excluded.updated_at,title=excluded.title,project_id=excluded.project_id,summary=excluded.summary",
                     (value["conversation_id"], value["user_id"], value["updated_at"], value.get("title", ""), value.get("project_id"), json.dumps(summary, ensure_ascii=False)))

    def execute(self, conn, sql, args=()):
        return conn.execute(sql.replace("?", "%s") if self.backend == "postgres" else sql, args)

    def lock(self, conn, key):
        if self.backend == "postgres":
            value = int.from_bytes(hashlib.sha256(key.encode()).digest()[:8], "big", signed=True)
            conn.execute("SELECT pg_advisory_xact_lock(%s)", (value,))

    def _get(self, conn, key, default=None):
        row = self.execute(conn, "SELECT data FROM naml_documents WHERE key=?", (key,)).fetchone()
        return json.loads(row[0]) if row else copy.deepcopy(default)

    def _put(self, conn, key, value):
        self.execute(conn, "INSERT INTO naml_documents (key,data) VALUES (?,?) ON CONFLICT (key) DO UPDATE SET data=excluded.data", (key, json.dumps(value, ensure_ascii=False)))

        if key.startswith("conversation:"):
            self._index_conversation(conn, value)

    def get_document(self, key, default=None):
        with self.connection() as conn:
            return self._get(conn, key, default)

    def set_document(self, key, value):
        with self.connection(write=True) as conn:
            self.lock(conn, key)
            self._put(conn, key, value)

    def mutate_document(self, key, callback, default=None):
        with self.connection(write=True) as conn:
            self.lock(conn, key)
            value = callback(self._get(conn, key, default))
            self._put(conn, key, value)
            return copy.deepcopy(value)

    def delete_document(self, key):
        with self.connection(write=True) as conn:
            self.lock(conn, key)
            if key.startswith("conversation:"):
                self.execute(conn, "DELETE FROM naml_conversations WHERE conversation_id=?", (key.split(":", 1)[1],))
            return self.execute(conn, "DELETE FROM naml_documents WHERE key=?", (key,)).rowcount > 0

    def _save_session(self, conn, data):
        self.execute(conn, "INSERT INTO naml_sessions (session_id,user_id,created_at,status,data) VALUES (?,?,?,?,?) ON CONFLICT (session_id) DO UPDATE SET user_id=excluded.user_id,created_at=excluded.created_at,status=excluded.status,data=excluded.data", (data["session_id"], data.get("user_id", ""), data.get("created_at", now()), data.get("status", "pending"), json.dumps(data, ensure_ascii=False)))

    def _update_conversation(self, conn, data):
        cid = data.get("conversation_id")
        if not cid:
            return
        key = "conversation:" + cid
        self.lock(conn, key)
        conversation = self._get(conn, key)
        if not conversation:
            return
        chat.initialize(conversation)
        branch_id = data.get("branch_id") or "main"
        branch = conversation["branches"].get(branch_id)
        if branch is None:
            return
        previous_status = branch.get("status")
        if branch.get("active_session_id") == data["session_id"]:
            branch["status"] = data.get("status", "pending")
        if data.get("status") in chat.TERMINAL:
            message_id = data["session_id"] + ":assistant"
            message = {"id": message_id, "role": "assistant", "content": data.get("final_synthesis", ""), "session_id": data["session_id"], "created_at": data.get("completed_at") or now(), "status": data["status"], "confidence": data.get("confidence_final", 0), "execution": data.get("execution", {}), "warnings": data.get("warnings", [])}
            existing = next((m for m in branch["messages"] if m["id"] == message_id), None)
            if existing:
                existing.update(message)
            else:
                branch["messages"].append(message)
        if conversation["branch_id"] == branch_id:
            chat.activate(conversation, branch_id)
            conversation["updated_at"] = now()
            if previous_status != branch.get("status") and data.get("status") in chat.TERMINAL:
                conversation["revision"] += 1
        self._put(conn, key, conversation)

    def save_session(self, data):
        with self.connection(write=True) as conn:
            if data.get("_job_token"):
                import time
                sql = "SELECT token,state,lease_until FROM naml_jobs WHERE session_id=?"
                if self.backend == "postgres":
                    sql += " FOR UPDATE"
                job = self.execute(conn, sql, (data["session_id"],)).fetchone()
                if not job or job[0] != data["_job_token"] or job[1] != "running" or job[2] <= time.time():
                    return False
            cid = data.get("conversation_id")
            if cid:
                self.lock(conn, "conversation:" + cid)
            row = self.execute(conn, "SELECT data FROM naml_sessions WHERE session_id=?", (data["session_id"],)).fetchone()
            # Deleted turns must not be resurrected by a late background writer.
            if cid and not row:
                return False
            # Cancellation is durable and wins against every late worker write.
            if row and json.loads(row[0]).get("status") == "cancelled":
                return False
            self._save_session(conn, data)
            self._update_conversation(conn, data)
            return True

    def get_session(self, session_id):
        with self.connection() as conn:
            row = self.execute(conn, "SELECT data FROM naml_sessions WHERE session_id=?", (session_id,)).fetchone()
            return json.loads(row[0]) if row else None

    def list_sessions(self, user_id=None):
        with self.connection() as conn:
            sql = "SELECT data FROM naml_sessions"
            args = ()
            if user_id is not None:
                sql += " WHERE user_id=?"
                args = (user_id,)
            rows = self.execute(conn, sql + " ORDER BY created_at DESC,session_id DESC", args).fetchall()
            return [json.loads(row[0]) for row in rows]

    def delete_session(self, session_id):
        with self.connection(write=True) as conn:
            data_row = self.execute(conn, "SELECT data FROM naml_sessions WHERE session_id=?", (session_id,)).fetchone()
            if not data_row:
                return False
            data = json.loads(data_row[0])
            cid = data.get("conversation_id")
            if cid:
                key = "conversation:" + cid
                self.lock(conn, key)
                conversation = self._get(conn, key)
                if conversation:
                    if conversation.get("active_session_id") == session_id and conversation.get("status") in ("pending", "running", "synthesizing"):
                        raise ConversationBusy("Cannot delete an active analysis")
                    chat.initialize(conversation)
                    # A fork may share earlier messages. Deletion removes that turn
                    # consistently from every saved branch, including references.
                    for branch in conversation["branches"].values():
                        branch["messages"] = [m for m in branch["messages"] if m.get("session_id") != session_id]
                        for message in branch["messages"]:
                            if message.get("reference", {}).get("message_id", "").startswith(session_id + ":"):
                                message.pop("reference", None)
                        if branch.get("active_session_id") == session_id:
                            remaining = [m for m in branch["messages"] if m["role"] == "user"]
                            branch["active_session_id"] = remaining[-1]["session_id"] if remaining else None
                            branch["status"] = "complete"
                    if data.get("image_ids"):
                        retained = {digest for b in conversation["branches"].values()
                                    for m in b["messages"] for digest in m.get("image_ids", [])}
                        for digest in set(data["image_ids"]) - retained:
                            self.execute(conn, "DELETE FROM naml_documents WHERE key=?", (image_key(cid, digest),))
                    if any(b["messages"] for b in conversation["branches"].values()):
                        chat.activate(conversation, conversation["branch_id"])
                        conversation["revision"] += 1
                        self._put(conn, key, conversation)
                    else:
                        self.execute(conn, "DELETE FROM naml_documents WHERE key=?", (key,))
                        self.execute(conn, "DELETE FROM naml_conversations WHERE conversation_id=?", (cid,))
            return self.execute(conn, "DELETE FROM naml_sessions WHERE session_id=?", (session_id,)).rowcount > 0

    def _conversation_for_write(self, conn, cid, user_id, revision=None, branch_id=None):
        self.lock(conn, "conversation:" + cid)
        conversation = self._get(conn, "conversation:" + cid)
        if not conversation:
            raise KeyError("المحادثة غير موجودة")
        if conversation["user_id"] != user_id:
            raise PermissionError("لا يمكنك تعديل محادثة مستخدم آخر")
        chat.initialize(conversation)
        if (revision is not None and revision != conversation["revision"]) or (branch_id and branch_id != conversation["branch_id"]):
            raise ConversationBusy("تغيرت المحادثة في نافذة أخرى. حدّثها ثم أعد المحاولة.")
        return conversation

    def _cancel_turn(self, conn, conversation, session_id):
        if conversation.get("active_session_id") != session_id:
            raise ConversationBusy("تغير الرد الجاري. حدّث المحادثة قبل الإيقاف.")
        if conversation.get("status") not in chat.ACTIVE:
            return
        row = self.execute(conn, "SELECT data FROM naml_sessions WHERE session_id=?", (session_id,)).fetchone()
        if not row:
            raise KeyError("الرد غير موجود")
        data = json.loads(row[0])
        data.update(status="cancelled", completed_at=now(), final_synthesis="تم إيقاف الرد بناءً على طلبك.")
        self._save_session(conn, data)
        conversation["status"] = "cancelled"
        conversation["updated_at"] = now()
        conversation["revision"] += 1
        conversation["messages"].append({"id": session_id + ":assistant", "role": "assistant", "content": data["final_synthesis"], "status": "cancelled", "session_id": session_id, "created_at": data["completed_at"]})
        chat.stash(conversation)

    def cancel_turn(self, cid, user_id, session_id, revision, branch_id):
        with self.connection(write=True) as conn:
            conversation = self._conversation_for_write(conn, cid, user_id, revision, branch_id)
            self._cancel_turn(conn, conversation, session_id)
            self._put(conn, "conversation:" + cid, conversation)
            return chat.public(conversation)

    def switch_branch(self, cid, user_id, target, revision):
        with self.connection(write=True) as conn:
            conversation = self._conversation_for_write(conn, cid, user_id, revision)
            if conversation.get("status") in chat.ACTIVE:
                raise ConversationBusy("أوقف الرد الجاري أو انتظر اكتماله قبل تغيير المسار.")
            chat.activate(conversation, target)
            conversation["revision"] += 1
            conversation["updated_at"] = now()
            self._put(conn, "conversation:" + cid, conversation)
            return chat.public(conversation)

    def start_turn(self, data, conversation_id=None, project_id=None, *, action="send", message_id=None,
                   expected_revision=None, branch_id=None, interrupt_session_id=None, reference=None,
                   images=(), image_source=None, request_key=None, fingerprint=None, queue=False, session_limit=0, quota_day=None):
        cid = conversation_id or str(uuid.uuid4())
        key = "conversation:" + cid
        data = copy.deepcopy(data)
        with self.connection(write=True) as conn:
            if request_key:
                request_key = data["user_id"] + ":" + request_key
                self.lock(conn, "request:" + request_key)
                replay = self.execute(conn, "SELECT fingerprint,session_id FROM naml_requests WHERE request_key=?", (request_key,)).fetchone()
                if replay:
                    if replay[0] != fingerprint:
                        raise ConversationBusy("استُخدم معرّف الطلب لمحتوى مختلف.")
                    row = self.execute(conn, "SELECT data FROM naml_sessions WHERE session_id=?", (replay[1],)).fetchone()
                    if not row:
                        raise ConversationBusy("حُذف الطلب السابق. استخدم معرّفًا جديدًا.")
                    return json.loads(row[0]) | {"_replayed": True}
            if session_limit and quota_day:
                self.lock(conn, "quota:" + data["user_id"] + ":" + quota_day)
                count = self.execute(conn, "SELECT COUNT(*) FROM naml_sessions WHERE user_id=? AND created_at>=? AND created_at<?", (data["user_id"], quota_day, quota_day + "~")).fetchone()[0]
                if count >= session_limit:
                    raise SessionQuota("بلغت حد الطلبات اليومي")
            if queue:
                from agent_system.core.task_queue import check_capacity
                check_capacity(self, conn, data["user_id"])
            self.lock(conn, key)
            if conversation_id:
                conversation = self._conversation_for_write(conn, cid, data["user_id"], expected_revision, branch_id)
                if interrupt_session_id:
                    self._cancel_turn(conn, conversation, interrupt_session_id)
                if conversation.get("status") in chat.ACTIVE:
                    raise ConversationBusy("انتظر اكتمال الرد أو استخدم إيقاف وإرسال التوجيه.")
            else:
                if action != "send" or message_id or interrupt_session_id or reference:
                    raise ValueError("هذا الإجراء يحتاج محادثة موجودة")
                conversation = {"conversation_id": cid, "user_id": data["user_id"], "title": data["task_original"][:100], "created_at": data["created_at"], "updated_at": data["created_at"], "messages": []}
                chat.initialize(conversation)
            image_ids = [digest for digest, _ in images]
            if image_source:
                source = next((m for m in conversation["messages"] if m["id"] == image_source and m["role"] == "user"), None)
                if images or action != "send" or not source or not source.get("image_ids"):
                    raise ValueError("اختر صور رسالة موجودة في هذا المسار أو ارفع صورًا جديدة.")
                image_ids = source["image_ids"]
            if action in ("edit", "retry"):
                target = chat.fork(conversation, message_id, action, data["created_at"])
                if not images:
                    image_ids = target.get("image_ids", [])
                if action == "retry":
                    data["task_original"] = target["content"]
                if reference is None:
                    reference = target.get("reference")
            elif action != "send":
                raise ValueError("إجراء غير مدعوم")
            if reference:
                source = next((m for m in conversation["messages"] if m["id"] == reference["message_id"]), None)
                if not source or not reference["text"].strip() or reference["text"] not in source["content"]:
                    raise ValueError("النص المحدد غير موجود في هذا المسار. أعد تحديده.")
                data["reference"] = copy.deepcopy(reference)
            linked = conversation.get("project_id")
            if linked and project_id and linked != project_id:
                raise ValueError("المحادثة مرتبطة بمشروع آخر")
            project_id = linked or project_id
            if project_id:
                self.lock(conn, "project:" + project_id)
                project = self._get(conn, "project:" + project_id)
                if not project or project["user_id"] != data["user_id"]:
                    raise KeyError("المشروع غير موجود")
                conversation["project_id"] = project_id
                from agent_system.core.projects import project_context
                data["project_context"] = project_context(project)
            data["project_id"] = project_id
            history = []
            for msg in conversation["messages"]:
                if msg.get("status") in ("failed", "cancelled"):
                    continue
                item = {"role": msg["role"], "content": msg["content"]}
                if msg.get("role") == "assistant" and msg.get("execution", {}).get("solver"):
                    item["lp_session_id"] = msg.get("session_id")
                history.append(item)
            data.update(conversation_id=cid, branch_id=conversation["branch_id"], chat_history=history[-40:])
            message = {"id": data["session_id"] + ":user", "role": "user", "content": data["task_original"], "session_id": data["session_id"], "created_at": data["created_at"], "response_detail": data.get("response_detail", "auto")}
            if reference:
                message["reference"] = reference
            if image_ids:
                data["image_ids"] = message["image_ids"] = image_ids
                for digest, url in images:
                    self._put(conn, image_key(cid, digest), url)
            conversation["messages"].append(message)
            conversation.update(active_session_id=data["session_id"], status="pending", updated_at=now(), revision=conversation["revision"] + 1)
            chat.stash(conversation)
            self._put(conn, key, conversation)
            self._save_session(conn, data)
            if request_key:
                self.execute(conn, "INSERT INTO naml_requests (request_key,fingerprint,session_id) VALUES (?,?,?)", (request_key, fingerprint, data["session_id"]))
            if queue:
                from agent_system.core.task_queue import enqueue
                enqueue(self, conn, data)
            return data

    def get_conversation(self, cid):
        return chat.public(self.get_document("conversation:" + cid))

    def list_conversations(self, user_id, limit=None, offset=0, search="", project_id=None):
        with self.connection() as conn:
            sql = "SELECT summary FROM naml_conversations WHERE user_id=?"
            args = [user_id]
            if project_id is not None:
                sql += " AND project_id=?"
                args.append(project_id)
            if search:
                sql += " AND LOWER(title) LIKE LOWER(?) ESCAPE '!'"
                args.append("%" + search.replace("!", "!!").replace("%", "!%").replace("_", "!_") + "%")
            sql += " ORDER BY updated_at DESC, conversation_id DESC"
            if limit is not None:
                sql += " LIMIT ? OFFSET ?"
                args.extend((limit, offset))
            return [json.loads(row[0]) for row in self.execute(conn, sql, args).fetchall()]

    def session_summaries(self, user_id=None, limit=30, offset=0):
        fields = ["session_id", "conversation_id", "task_original", "status", "created_at", "confidence_final", "user_id"]
        def column(field):
            if field in ("session_id", "user_id", "status", "created_at"):
                return field
            return f"data::jsonb->>'{field}'" if self.backend == "postgres" else f"json_extract(data, '$.{field}')"
        sql = "SELECT " + ",".join(map(column, fields)) + " FROM naml_sessions"
        args = []
        if user_id is not None:
            sql += " WHERE user_id=?"
            args.append(user_id)
        sql += " ORDER BY created_at DESC,session_id DESC LIMIT ? OFFSET ?"
        args.extend((limit, offset))
        with self.connection() as conn:
            result = [dict(zip(fields, row)) for row in self.execute(conn, sql, args).fetchall()]
        for row in result:
            if row["confidence_final"] is not None:
                row["confidence_final"] = float(row["confidence_final"])
        return result

    def count_user_sessions(self, user_id, day):
        with self.connection() as conn:
            return self.execute(conn, "SELECT COUNT(*) FROM naml_sessions WHERE user_id=? AND created_at>=? AND created_at<?", (user_id, day, day + "~")).fetchone()[0]

    def import_legacy(self, directory):
        """One-time, transactional import; leave original JSON files untouched."""
        marker = "legacy_import:" + str(directory.resolve())
        with self.connection(write=True) as conn:
            self.lock(conn, marker)
            if self._get(conn, marker):
                return
            for filename, key in [("settings.json", "settings"), ("settings_history.json", "settings_history"), ("users.json", "users"), ("activity_log.json", "activity_log")]:
                path = directory / filename
                if path.exists() and self._get(conn, key) is None:
                    self._put(conn, key, json.loads(path.read_text(encoding="utf-8")))
            for path in sorted((directory / "sessions").glob("*.json")):
                data = json.loads(path.read_text(encoding="utf-8"))
                if not data.get("session_id"):
                    continue
                exists = self.execute(conn, "SELECT 1 FROM naml_sessions WHERE session_id=?", (data["session_id"],)).fetchone()
                if exists:
                    continue
                cid = data.get("conversation_id") or data["session_id"]
                data["conversation_id"] = cid
                self._save_session(conn, data)
                key = "conversation:" + cid
                conversation = self._get(conn, key) or {"conversation_id": cid, "user_id": data.get("user_id", ""), "title": data.get("task_original", "")[:100], "created_at": data.get("created_at", now()), "updated_at": data.get("completed_at") or data.get("created_at", now()), "active_session_id": data["session_id"], "status": data.get("status", "complete"), "messages": []}
                conversation["messages"].append({"id": data["session_id"] + ":user", "role": "user", "content": data.get("task_original", ""), "session_id": data["session_id"], "created_at": data.get("created_at", now())})
                self._put(conn, key, conversation)
                self._update_conversation(conn, data)
            self._put(conn, marker, {"imported_at": now()})

    def import_session(self, data):
        """Import a legacy remote analysis without changing its identifier."""
        data = copy.deepcopy(data)
        cid = data.get("conversation_id") or data["session_id"]
        data["conversation_id"] = cid
        with self.connection(write=True) as conn:
            key = "conversation:" + cid
            self.lock(conn, key)
            if self.execute(conn, "SELECT 1 FROM naml_sessions WHERE session_id=?", (data["session_id"],)).fetchone():
                return False
            conversation = self._get(conn, key) or {"conversation_id": cid, "user_id": data.get("user_id", ""), "title": data.get("task_original", "")[:100], "created_at": data.get("created_at", now()), "updated_at": data.get("completed_at") or data.get("created_at", now()), "active_session_id": data["session_id"], "status": data.get("status", "complete"), "messages": []}
            conversation["messages"].append({"id": data["session_id"] + ":user", "role": "user", "content": data.get("task_original", ""), "session_id": data["session_id"], "created_at": data.get("created_at", now())})
            self._put(conn, key, conversation)
            self._save_session(conn, data)
            self._update_conversation(conn, data)
            return True


_database = None
_database_lock = threading.Lock()


def get_database():
    global _database
    with _database_lock:
        if _database is None:
            _database = Database()
        return _database
