"""Vòng đời process worker cô lập có deadline, dùng chung cho DuckDB và PostgreSQL."""
import subprocess
import sys


def run_worker(module: str, payload: str, timeout: float, *,
               timeout_error: Exception, failure_error: Exception) -> str:
    """Chạy `python -m module` đúng một lần, gửi payload qua stdin và trả stdout.

    Quá hạn thì terminate, chờ 0,5 giây rồi kill để thu hồi process thật trước khi
    raise `timeout_error`; exit code khác 0 raise `failure_error`. Không retry vì sau
    khi ngắt worker, trạng thái truy vấn là không xác định. Caller dựng sẵn lỗi để
    mỗi engine giữ mã/thông điệp riêng.
    """
    with subprocess.Popen([sys.executable, "-m", module], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True) as process:
        try:
            output, _ = process.communicate(payload, timeout=timeout)
        except subprocess.TimeoutExpired:
            process.terminate()
            try:
                process.communicate(timeout=0.5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.communicate()
            raise timeout_error from None
        if process.returncode != 0:
            raise failure_error
    return output
