"""Tạo PostgreSQL demo riêng; không dùng Compose/volume catalog hiện tại."""
import argparse
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import time
from uuid import uuid4
import psycopg
from insightagent.database.postgres.demo import SEMANTIC_VERSION, bootstrap, apply_batch, manifest, semantic_contract
from insightagent.semantic import contract_sha256


def wait_for_database(port: int, password: str, timeout: float = 30.0) -> None:
    """Đợi DB demo đọc được trong deadline; chỉ SELECT, không chạy lại bootstrap/batch."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with psycopg.connect(host="127.0.0.1", port=port, dbname="retail_demo", user="postgres",
                                 password=password, connect_timeout=2,
                                 options="-c statement_timeout=2000 -c default_transaction_read_only=on") as connection:
                connection.execute("SELECT 1").fetchone()
            return
        except psycopg.OperationalError:
            # Lỗi kết nối trong giai đoạn startup chỉ cho phép thử lại readiness, không phát lại SQL ghi.
            remaining = deadline - time.monotonic()
            if remaining > 0:
                time.sleep(min(0.5, remaining))
    raise SystemExit("PostgreSQL demo chưa sẵn sàng trong deadline; không tự nạp lại dữ liệu.")


def free_local_port() -> int:
    """Xin hệ điều hành một cổng localhost đang trống để publish cố định cho demo persistent.

    Có khe hở nhỏ giữa lúc đóng socket và docker run; nếu cổng bị chiếm thì docker run
    lỗi và init dọn container như các lỗi khởi tạo khác, không tự thử cổng khác.
    """
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def write_state(path: Path, state: dict) -> None:
    """Lưu trạng thái nguyên vẹn trước thao tác Docker; không ghi secret vào file này."""
    pending = path.with_suffix(".pending")
    pending.write_text(json.dumps(state, indent=2), encoding="utf-8")
    pending.replace(path)


def owns_container(state: dict) -> bool:
    """Demo mới cần đúng token lần init; trạng thái cũ vẫn dùng tên và nhãn vai trò."""
    name = state["container"]
    if not name.startswith("insightagent-demo-"):
        return False
    if token := state.get("instance_token"):
        labels = json.loads(subprocess.check_output(
            ["docker", "inspect", "--format", "{{json .Config.Labels}}", name], text=True))
        return isinstance(labels, dict) and labels.get("insightagent.role") == "isolated-demo" and labels.get("insightagent.instance") == token
    label = subprocess.check_output(
        ["docker", "inspect", "--format", '{{index .Config.Labels "insightagent.role"}}', name], text=True).strip()
    return label == "isolated-demo"


def cleanup_failed_init(state: dict) -> str:
    """Chỉ xóa container có token đã xác minh; luôn giữ volume và cấu hình để kiểm tra."""
    try:
        # docker run có thể thất bại do trùng tên: nhãn vai trò riêng chưa đủ chứng minh sở hữu.
        if not state.get("instance_token") or not owns_container(state):
            return "unverified"
        subprocess.run(["docker", "rm", "-f", state["container"]], check=True, stdout=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError, ValueError, TypeError):
        # Không che lỗi init gốc và không cố xóa khi Docker/metadata không xác minh được.
        return "unverified"
    return "removed"


# Điều khiển demo qua thư mục cấu hình riêng; init tạo container và tài khoản,
# các lệnh còn lại dùng trạng thái đã lưu thay vì đọc cấu hình DB mặc định.
def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["init", "update", "stop", "start"])
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--variant", type=int, choices=[0, 1, 2], default=0)
    parser.add_argument("--persistent", action="store_true", help="Volume riêng để giữ demo qua lần khởi động máy")
    parser.add_argument("--port", type=int, default=0, help="Cổng localhost; 0 để Docker chọn")
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("Cổng phải thuộc 0–65535")
    directory = args.directory.resolve()
    state_file = directory / "demo-state.json"
    if args.action == "init":
        # Từ chối thư mục đã có nội dung để không ghi đè cấu hình hoặc secret cũ.
        directory.mkdir(parents=True, exist_ok=True)
        if any(directory.iterdir()):
            raise SystemExit("Chọn thư mục rỗng riêng cho demo; không ghi đè.")
        admin, reader = secrets.token_hex(32), secrets.token_hex(32)
        for name, value in [("admin.secret", admin), ("reader.secret", reader)]:
            target = directory / name
            with open(target, "x", encoding="utf-8", opener=lambda path, flags: os.open(path, flags, 0o600)) as stream:
                stream.write(value)
        name = "insightagent-demo-" + uuid4().hex[:10]
        token = uuid4().hex
        # Volume được giữ qua stop/start; tmpfs chỉ dành cho demo tạm, mất dữ liệu khi dừng.
        volume = name + "-data" if args.persistent else None
        storage = ["--mount", f"type=volume,src={volume},dst=/var/lib/postgresql/data"] if volume else ["--tmpfs", "/var/lib/postgresql/data"]
        # Một instance là một nguồn riêng dù dùng cùng fixture; variant/hash chỉ mô tả dữ liệu seed.
        source_id = str(uuid4())
        # Demo persistent cần cổng host cố định: publish "127.0.0.1::5432" khiến Docker chọn
        # cổng mới mỗi lần start, làm demo-state.json và sources.json trỏ vào cổng chết.
        port = args.port or (free_local_port() if volume else 0)
        state = {"container": name, "port": port, "volume": volume, "source_id": source_id,
                 "instance_token": token, "phase": "initializing", **manifest(args.variant)}
        # Ghi trước docker run: lỗi lấy cổng/readiness vẫn có trạng thái để cleanup an toàn.
        write_state(state_file, state)
        try:
            subprocess.run(["docker", "run", "-d", "--name", name,
                            "--label", "insightagent.role=isolated-demo", "--label", f"insightagent.instance={token}", "--memory", "512m",
                            "--cpus", "2", "--mount", f"type=bind,src={directory / 'admin.secret'},dst=/run/secrets/admin,readonly",
                            "-e", "POSTGRES_PASSWORD_FILE=/run/secrets/admin", "-e", "POSTGRES_DB=retail_demo",
                            "-p", f"127.0.0.1:{port or ''}:5432", *storage, "postgres:17-alpine"],
                           check=True, stdout=subprocess.DEVNULL)
            address = subprocess.check_output(["docker", "port", name, "5432"], text=True).strip()
            port = int(address.rsplit(":", 1)[1])
            state["port"] = port
            write_state(state_file, state)
            wait_for_database(port, admin)
            # Bootstrap đúng một lần sau readiness; lỗi ghi/commit không dẫn đến tự chạy lại.
            with psycopg.connect(host="127.0.0.1", port=port, dbname="retail_demo", user="postgres", password=admin, connect_timeout=3) as connection:
                bootstrap(connection, reader, variant=args.variant)
            # Config chỉ tham chiếu secret file; không công bố thông tin xác thực trong catalog/prompt.
            source = {"source_id": source_id, "name": f"Bán hàng giả lập {args.variant}", "host": "127.0.0.1", "port": port,
                      "database": "retail_demo", "user": "insight_reader", "password_file": str(directory / "reader.secret"),
                      "schema_name": "retail", "tables": ["customers", "orders", "order_lines", "products"],
                      "semantic_version": SEMANTIC_VERSION, "semantic_sha256": contract_sha256(SEMANTIC_VERSION),
                      "semantics": semantic_contract()}
            (directory / "sources.json").write_text(json.dumps([source], ensure_ascii=False, indent=2), encoding="utf-8")
            state["phase"] = "ready"
            write_state(state_file, state)
        except BaseException:
            # Kể cả timeout/SystemExit hoặc Ctrl+C cũng không để container vừa tạo bị thất lạc.
            state.update(phase="failed", cleanup=cleanup_failed_init(state))
            try:
                write_state(state_file, state)
            except OSError:
                pass  # Trạng thái ban đầu vẫn chỉ đúng tài nguyên; giữ lỗi init gốc.
            raise
        print(f"Đã tạo nguồn demo; cấu hình: {directory / 'sources.json'}")
    else:
        state = json.loads(state_file.read_text(encoding="utf-8"))
        if args.action != "stop" and state.get("phase", "ready") != "ready":
            raise SystemExit("Demo chưa init thành công; chỉ được stop để dọn đúng container đã đăng ký.")
        if args.action in {"stop", "start"}:
            if args.action == "stop" and state.get("cleanup") == "removed":
                print("Container init thất bại đã được dọn; giữ cấu hình và volume nếu có.")
                return
            name = state["container"]
            # Kiểm cả tên và nhãn trước thao tác vòng đời, tránh tác động container khác.
            if not owns_container(state):
                raise SystemExit("Từ chối container không thuộc demo này")
            if args.action == "start":
                if not state.get("volume"):
                    raise SystemExit("Demo tmpfs không khôi phục được; tạo demo mới ở thư mục khác.")
                subprocess.run(["docker", "start", name], check=True, stdout=subprocess.DEVNULL)
                # Demo tạo trước khi ghim cổng vẫn bị Docker đổi cổng; báo rõ thay vì chờ timeout.
                address = subprocess.check_output(["docker", "port", name, "5432"], text=True).strip()
                published = int(address.rsplit(":", 1)[1])
                if published != state["port"]:
                    raise SystemExit(f"Docker đã đổi cổng demo từ {state['port']} sang {published} (demo tạo trước khi "
                                     "ghim cổng); sources.json không còn đúng. Hãy tạo demo persistent mới.")
                wait_for_database(state["port"], (directory / "admin.secret").read_text(encoding="utf-8"))
                print("PostgreSQL demo đã sẵn sàng; giữ dữ liệu, source_id và cấu hình kết nối.")
            elif state.get("volume"):
                subprocess.run(["docker", "stop", name], check=True, stdout=subprocess.DEVNULL)
                print("Đã dừng demo; giữ container và volume để start lại.")
            else:
                subprocess.run(["docker", "rm", "-f", name], check=True, stdout=subprocess.DEVNULL)
                print("Đã dừng đúng container demo; giữ cấu hình và báo cáo.")
        else:
            # Quyền ghi chỉ dùng trong script demo; apply_batch tự kiểm marker để không nạp lặp.
            with psycopg.connect(host="127.0.0.1", port=state["port"], dbname="retail_demo", user="postgres",
                                 password=(directory / "admin.secret").read_text(encoding="utf-8"), connect_timeout=3) as connection:
                print("Đã áp dụng batch" if apply_batch(connection) else "Batch đã tồn tại, không ghi lặp")


if __name__ == "__main__":
    main()
