"""Run local giới hạn một tác vụ; restart kết thúc run dở dang, không replay SQL."""
import asyncio
import fcntl
import json
from uuid import uuid4
from insightagent.core.clock import now_utc
from insightagent.domain.errors import AppError
from insightagent.domain.semantics import contract_from
from insightagent.agent.workflow import LocalAgent
from insightagent.agent.planning.followup_context import CONTEXT_KEYS
from insightagent.agent.planning.grammar import starts_new_request


# Một runner local lưu trạng thái bền trong catalog, còn tác vụ xử lý nằm trong process API.
class RunService:
    def __init__(self, source_service, *, model_factory=None, client_factory=None,
                 run_deadline: float = 180, repository=None):
        """Nhận các dependency đã dựng; cấu hình kết nối thuộc composition root."""
        self.sources = source_service
        if repository is None:
            raise ValueError("RunService cần repository đã bootstrap")
        self.repository = repository
        if model_factory is None or client_factory is None:
            raise ValueError("RunService cần model/client factory được composition root inject")
        self.model_factory = model_factory
        self.client_factory = client_factory
        if not 0 < run_deadline <= 180:
            raise ValueError("Deadline run phải trong (0, 180] giây")
        self.run_deadline = run_deadline
        self.task = None
        self._lock = None

    # Khóa storage ngăn hai API runner dùng chung lịch sử; restart không phát lại run cũ.
    async def start(self):
        self._lock = (self.sources.root / ".agent-runner.lock").open("a+b")
        try:
            fcntl.flock(self._lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            self._lock.close(); self._lock = None
            raise RuntimeError("MVP chỉ cho một API runner trên storage này") from None
        # Không thể biết query trước sự cố đã chạy tới đâu, nên kết thúc run dở ở failed.
        self.repository.interrupt_pending()

    # Chờ tác vụ nhận tín hiệu hủy trước khi nhả khóa; không có cơ chế resume tự động.
    async def close(self):
        if self.task and not self.task.done():
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
        if self._lock:
            self._lock.close()
            self._lock = None

    # Kiểm cả hội thoại trong catalog và nguồn còn được cấu hình ở lần chạy hiện tại.
    def conversation(self, identifier: str) -> dict:
        row = self.repository.conversation(identifier)
        if not row:
            raise AppError("CONVERSATION_NOT_FOUND", "Hội thoại không tồn tại")
        self.sources.config(row["source_id"])
        return {"conversation_id": row["id"], "source_id": row["source_id"], "context": json.loads(row["context_json"])}

    # Nguồn được cố định cho hội thoại; context ban đầu rỗng, chưa có metric/filter kế thừa.
    def create_conversation(self, source_id: str) -> dict:
        self.sources.config(source_id)
        identifier = str(uuid4())
        self.repository.create_conversation(identifier, source_id)
        return self.conversation(identifier)

    # Đọc trạng thái đã lưu, không gọi model hoặc thực thi lại query của run.
    def get(self, identifier: str) -> dict:
        row = self.repository.get(identifier)
        if not row:
            raise AppError("RUN_NOT_FOUND", "Run không tồn tại")
        body = json.loads(row["body_json"])
        self.conversation(row["conversation_id"])
        return body

    # Offset tính từ trang mới nhất; mỗi trang trả tăng dần để ghép vào chat.
    # LIMIT áp ở DB, không nạp mọi body/trace/evidence vào bộ nhớ của API.
    def history(self, conversation_id: str, *, limit: int = 50, offset: int = 0) -> list[dict]:
        self.conversation(conversation_id)
        if not 1 <= limit <= 100 or offset < 0:
            raise AppError("INVALID_ARGUMENT", "Phân trang cần limit 1–100 và offset không âm")
        return self.repository.history(conversation_id, limit, offset)

    # Thứ tự index giữ trình tự tool trong run, không phụ thuộc thứ tự trả hàng của DB.
    def trace(self, run_id: str) -> list[dict]:
        self.get(run_id)
        return self.repository.trace(run_id)

    # Ghi queued và câu hỏi trước khi tạo task; một task đang chạy sẽ chặn yêu cầu mới.
    def submit(self, conversation_id: str, question: str) -> dict:
        if self.task and not self.task.done():
            raise AppError("RUN_BUSY", "Một run đang xử lý; chờ hoàn tất")
        conversation = self.conversation(conversation_id)
        run_id = str(uuid4())
        body = {"run_id": run_id, "conversation_id": conversation_id, "source_id": conversation["source_id"],
                "question": question, "status": "queued", "created_at": now_utc(), "answer": None, "result_id": None,
                "error": None, "parent_run_id": conversation["context"].get("last_run_id")}
        self.repository.submit(body)
        # Hợp đồng ngữ nghĩa của nguồn (đã kiểm còn cấu hình ở trên) dùng để nhận biết câu hỏi mới.
        config = self.sources.config(conversation["source_id"])
        contract = contract_from(config.semantics if config is not None else None)
        self.task = asyncio.create_task(self._process(body, conversation["context"], contract))
        return body

    # Cập nhật cột status và JSON cùng transaction để hai cách đọc trạng thái nhất quán.
    def _save(self, body):
        self.repository.save(body)

    # Chạy workflow một lần rồi lưu câu trả lời/trace; lỗi không tạo vòng tự gửi lại SQL.
    async def _process(self, body, previous, contract):
        body = dict(body)
        body["status"] = "running"
        committed = False
        question = body["question"]
        # Câu trả lời làm rõ được ghép với yêu cầu đang chờ trước khi đưa sang Agent.
        # Câu nêu metric khác hẳn là yêu cầu mới: không ghép, tránh chuỗi ghép làm Agent
        # thấy hai metric và hỏi lại mãi, khiến hội thoại kẹt.
        pending = previous.get("pending_question")
        if pending and not starts_new_request(pending, question, contract):
            question = pending + "\nNgười dùng làm rõ: " + question
        try:
            self._save(body)
            if len(question) > 6000:
                raise AppError("CONTEXT_TOO_LARGE", "Chuỗi làm rõ quá dài; hãy bắt đầu hội thoại mới với yêu cầu đầy đủ")
            model = self.model_factory()
            manager = self.client_factory()
            # Deadline gồm cả khởi động/discovery MCP; không chỉ tính graph/LLM.
            async with asyncio.timeout(self.run_deadline):
                async with manager as client:
                    outcome = await LocalAgent(model, client).run(question, body["source_id"], body["run_id"],
                        {key: value for key, value in previous.items() if key in CONTEXT_KEYS})
            body.update(status=outcome["status"], answer=outcome.get("answer"), error=outcome.get("error"),
                        result_id=outcome.get("result", {}).get("result_id"), prompt_version=outcome.get("prompt_version"),
                        llm_calls=outcome.get("llm_calls", 0), model=getattr(model, "model", "fake"), usage=getattr(model, "usage", []))
            context = dict(previous)
            context["last_run_id"] = body["run_id"]
            if body["status"] == "needs_input":
                context["pending_question"] = question
            # Sau query thành công, giữ kế hoạch đã biên dịch và gắn với evidence.
            elif outcome.get("result"):
                context = dict(outcome["confirmed"])
                context.update(last_run_id=body["run_id"], result_id=body["result_id"])
            else:
                # Thành công không query hoặc thất bại đều kết thúc yêu cầu đang chờ; giữ lại
                # sau lỗi sẽ khiến mọi câu sau bị ghép vào yêu cầu cũ.
                context.pop("pending_question", None)
            # Trạng thái cuối/context/trace/message commit cùng nhau; không công bố
            # context thành công nếu lưu trạng thái run sau đó thất bại.
            body["finished_at"] = now_utc()
            self.repository.complete(body, context, outcome.get("trace", []))
            committed = True
        except asyncio.CancelledError:
            body.update(status="failed", error={"code": "RUN_INTERRUPTED", "message": "Runner dừng; không tự retry"})
        except TimeoutError:
            body.update(status="failed", error={"code": "RUN_TIMEOUT", "message": "Run quá hạn kể cả khởi động MCP; không tự retry"})
        except AppError as exc:
            body.update(status="failed", error={"code": exc.code, "message": exc.message})
        except Exception:
            body.update(status="failed", error={"code": "RUN_FAILED", "message": "Workflow thất bại; kiểm tra cấu hình local, không tự retry"})
        finally:
            if not committed:
                body["finished_at"] = now_utc()
                self._finish_uncommitted(body, previous)

    def _finish_uncommitted(self, body, previous):
        """Lưu run lỗi trước khi commit; bỏ yêu cầu đang chờ để hội thoại không kẹt.

        Lỗi như CONTEXT_TOO_LARGE xảy ra trước Agent nên trước đây context giữ nguyên chuỗi
        ghép quá dài, và mọi lượt sau đều lỗi cho tới khi tạo hội thoại mới. Không có
        pending thì chỉ lưu trạng thái run như cũ. Không commit được context thì vẫn lưu
        trạng thái run; không retry workflow.
        """
        if not previous.get("pending_question"):
            self._save(body)
            return
        context = {key: value for key, value in previous.items() if key != "pending_question"}
        try:
            self.repository.complete(body, context, [])
        except Exception:
            self._save(body)
