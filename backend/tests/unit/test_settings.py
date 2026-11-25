"""Cấu hình DB đọc mật khẩu từ secret file, không cần URL chứa secret trong env."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from insightagent.core.settings import database_url_from_env, load_dotenv
from insightagent.core.paths import workspace_root


class SettingsTests(unittest.TestCase):
    # Dựng URL PostgreSQL từ secret chứa ký tự đặc biệt trong thư mục tạm.
    # Kiểm tra mật khẩu được giữ đúng, host mặc định là db và chuỗi URL che mật khẩu.
    def test_secret_file_builds_database_url_with_special_characters(self):
        with TemporaryDirectory() as directory:
            secret = Path(directory) / "password"
            secret.write_text("a:b@c/d\n")
            with patch.dict("os.environ", {
                "INSIGHTAGENT_DB_PASSWORD_FILE": str(secret),
                "POSTGRES_USER": "insightagent",
                "POSTGRES_DB": "insightagent",
            }, clear=True):
                url = database_url_from_env()
            self.assertEqual(url.password, "a:b@c/d")
            self.assertEqual(url.host, "db")
            self.assertNotIn("a:b@c/d", str(url))

    # Cung cấp đồng thời DATABASE_URL và các biến PostgreSQL local.
    # Xác nhận URL được chỉ định trực tiếp có độ ưu tiên cao hơn.
    def test_explicit_url_precedes_local_postgres_password(self):
        with patch.dict("os.environ", {
            "DATABASE_URL": "sqlite:///local.sqlite3",
            "POSTGRES_PASSWORD": "local-password",
            "POSTGRES_USER": "postgres",
            "POSTGRES_DB": "other",
        }, clear=True):
            self.assertEqual(database_url_from_env(), "sqlite:///local.sqlite3")

    # Chỉ định secret không tồn tại dù đã có DATABASE_URL dự phòng.
    # Xác nhận FileNotFoundError được báo để tránh âm thầm dùng cấu hình khác.
    def test_missing_secret_fails_instead_of_falling_back(self):
        with patch.dict("os.environ", {
            "DATABASE_URL": "sqlite:///local.sqlite3",
            "INSIGHTAGENT_DB_PASSWORD_FILE": "/missing/insightagent-secret",
        }, clear=True):
            with self.assertRaises(FileNotFoundError):
                database_url_from_env()

    # Cấu hình user/database PostgreSQL nhưng bỏ mật khẩu.
    # Xác nhận lỗi thiếu POSTGRES_PASSWORD thay vì tự chuyển sang SQLite.
    def test_incomplete_postgres_config_does_not_silently_use_sqlite(self):
        with patch.dict("os.environ", {"POSTGRES_USER": "insightagent",
                                        "POSTGRES_DB": "insightagent"}, clear=True):
            with self.assertRaisesRegex(ValueError, "POSTGRES_PASSWORD"):
                database_url_from_env()

    # Tạo .env tạm có biến mới và biến trùng với môi trường tiến trình.
    # Xác nhận chỉ nạp khi gọi hàm và không ghi đè giá trị môi trường đã có.
    def test_loading_env_is_explicit_and_preserves_process_values(self):
        with TemporaryDirectory() as directory:
            env_path = Path(directory) / ".env"
            env_path.write_text("INSIGHTAGENT_DATA_DIR=from_file\nAPI_PORT=8100\n")
            with patch.dict("os.environ", {"API_PORT": "8200"}, clear=True):
                self.assertNotIn("INSIGHTAGENT_DATA_DIR", os.environ)
                load_dotenv(env_path)
                self.assertEqual(os.environ["API_PORT"], "8200")
                self.assertEqual(os.environ["INSIGHTAGENT_DATA_DIR"], "from_file")

    def test_workspace_explicit_root_precedes_project_markers(self):
        with TemporaryDirectory() as directory:
            explicit = Path(directory) / "explicit-app-root"
            with patch.dict("os.environ", {"INSIGHTAGENT_PROJECT_ROOT": str(explicit)}, clear=True):
                self.assertEqual(workspace_root(), explicit.resolve())
            self.assertFalse(explicit.exists())

    def test_foreign_pyproject_does_not_override_source_checkout_or_load_its_env(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            foreign = root / "foreign"
            foreign.mkdir()
            (foreign / "pyproject.toml").write_text('[project]\nname = "other-project"\n')
            (foreign / ".env").write_text("INSIGHTAGENT_PATH_TEST_FOREIGN=must-not-load\n")
            checkout = root / "checkout"
            package = checkout / "backend/src/insightagent/core"
            package.mkdir(parents=True)
            (checkout / "pyproject.toml").write_text('[project]\nname = "insightagent"\n')
            source = package / "paths.py"
            source.touch()
            # Giả lập checkout nguồn khác cwd, không đọc .env thật của repository.
            with patch.dict("os.environ", {}, clear=True), \
                 patch("insightagent.core.paths.__file__", str(source)), \
                 patch("pathlib.Path.cwd", return_value=foreign):
                self.assertEqual(workspace_root(), checkout)
                load_dotenv()
                self.assertNotIn("INSIGHTAGENT_PATH_TEST_FOREIGN", os.environ)

    def test_workspace_recognizes_only_matching_source_marker_and_wheel_falls_back_to_cwd(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            foreign = root / "foreign"
            foreign.mkdir()
            (foreign / "pyproject.toml").write_text('[project]\nname = "insightagent"\n')
            wheel = root / "installed/insightagent/core/paths.py"
            wheel.parent.mkdir(parents=True)
            wheel.touch()
            # Cùng tên project nhưng không có source marker chưa được coi là checkout.
            with patch.dict("os.environ", {}, clear=True), \
                 patch("insightagent.core.paths.__file__", str(wheel)), \
                 patch("pathlib.Path.cwd", return_value=foreign):
                self.assertEqual(workspace_root(start=wheel), foreign)
            (foreign / "backend/src/insightagent").mkdir(parents=True)
            with patch.dict("os.environ", {}, clear=True):
                self.assertEqual(workspace_root(start=foreign), foreign)


if __name__ == "__main__":
    unittest.main()


class LLMSettingsTests(unittest.TestCase):
    """Groq là LLM duy nhất; key chỉ đọc từ file, không gửi lên cloud khi người dùng tưởng chạy local."""
    def test_defaults_to_groq_key_in_secrets_and_rejects_other_providers(self):
        from insightagent.core.settings import llm_settings_from_env
        with patch.dict(os.environ, {}, clear=True):
            settings = llm_settings_from_env()
            self.assertEqual((settings.model, settings.api_key_file), (None, workspace_root() / ".secrets" / "groq_api_key"))
        with patch.dict(os.environ, {"INSIGHTAGENT_LLM_PROVIDER": "Groq", "INSIGHTAGENT_LLM_MODEL": "qwen/qwen3.8-27b",
                                     "INSIGHTAGENT_LLM_API_KEY_FILE": "/run/secrets/groq"}, clear=True):
            settings = llm_settings_from_env()
            self.assertEqual((settings.model, settings.api_key_file), ("qwen/qwen3.8-27b", Path("/run/secrets/groq")))
        for unsupported in ("ollama", "gemini"):
            with self.subTest(provider=unsupported), patch.dict(os.environ, {"INSIGHTAGENT_LLM_PROVIDER": unsupported}, clear=True):
                with self.assertRaises(ValueError):
                    llm_settings_from_env()

    def test_secret_file_must_exist_and_is_never_echoed(self):
        from insightagent.core.settings import read_secret_file
        with TemporaryDirectory() as directory:
            path = Path(directory) / "key"
            with self.assertRaises(ValueError):
                read_secret_file(path)
            path.write_text("  \n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "rỗng"):
                read_secret_file(path)
            path.write_text("secret-value\n", encoding="utf-8")
            self.assertEqual(read_secret_file(path), "secret-value")

    def test_model_factory_reads_key_lazily_once_and_reports_missing_key(self):
        from insightagent.bootstrap import model_factory_from_settings
        from insightagent.core.settings import LLMSettings
        from insightagent.domain.errors import LiveError
        with TemporaryDirectory() as directory:
            key_file = Path(directory) / "groq_api_key"
            # Tạo factory không đọc key: API vẫn khởi động được khi chưa cấu hình LLM.
            factory = model_factory_from_settings(LLMSettings(None, key_file))
            with self.assertRaises(LiveError) as raised:
                factory()
            self.assertEqual(raised.exception.code, "LLM_CONFIG")
            key_file.write_text("secret-value\n", encoding="utf-8")
            model = factory()
            key_file.unlink()  # Đã đọc một lần; lượt sau không đọc lại file.
            again = factory()
            self.assertEqual((model.provider, model.model, again.model), ("groq", "openai/gpt-oss-20b", "openai/gpt-oss-20b"))
            self.assertNotIn("secret-value", repr(model))
