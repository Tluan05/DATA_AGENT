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
    """LLM duy nhất là Ollama local; không có API key, không chuyển câu hỏi lên cloud."""
    def test_defaults_to_local_ollama_and_rejects_cloud_providers(self):
        from insightagent.core.settings import llm_settings_from_env
        with patch.dict(os.environ, {}, clear=True):
            settings = llm_settings_from_env()
            self.assertEqual((settings.model, settings.base_url), (None, None))
        with patch.dict(os.environ, {"INSIGHTAGENT_LLM_PROVIDER": "Ollama", "INSIGHTAGENT_LLM_MODEL": "qwen3:4b-instruct",
                                     "INSIGHTAGENT_OLLAMA_URL": "http://127.0.0.1:11435"}, clear=True):
            settings = llm_settings_from_env()
            self.assertEqual((settings.model, settings.base_url), ("qwen3:4b-instruct", "http://127.0.0.1:11435"))
        for unsupported in ("groq", "gemini", "openai"):
            with self.subTest(provider=unsupported), patch.dict(os.environ, {"INSIGHTAGENT_LLM_PROVIDER": unsupported}, clear=True):
                with self.assertRaises(ValueError):
                    llm_settings_from_env()

    def test_model_factory_creates_local_model_and_rejects_remote_url(self):
        from insightagent.bootstrap import model_factory_from_settings
        from insightagent.core.settings import LLMSettings
        from insightagent.domain.errors import LiveError
        model = model_factory_from_settings(LLMSettings())()
        self.assertEqual((model.provider, model.model, model.base_url), ("ollama", "qwen3:4b-instruct", "http://127.0.0.1:11434"))
        container = model_factory_from_settings(LLMSettings("qwen3:4b", "http://host.docker.internal:11434"))()
        self.assertEqual(container.model, "qwen3:4b")
        # Tạo factory không mở kết nối; địa chỉ ngoài máy local chỉ bị từ chối khi tạo model cho lượt chat.
        factory = model_factory_from_settings(LLMSettings(None, "https://api.groq.com"))
        with self.assertRaises(LiveError) as raised:
            factory()
        self.assertEqual(raised.exception.code, "LLM_CONFIG")
