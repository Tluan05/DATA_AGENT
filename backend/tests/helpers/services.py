"""Factory test cô lập, không nạp .env hay đăng ký database nguồn thật."""
from pathlib import Path
from insightagent.bootstrap import create_services
from insightagent.services.source_queries import SourceService


def dataset_service(root: Path, database_url=None, *, max_upload_bytes: int = 128 * 1024 * 1024):
    """Khởi tạo dependency tường minh; test sở hữu pool qua service.catalog."""
    return create_services(root, database_url, max_upload_bytes=max_upload_bytes).datasets


def source_service(root: Path, catalog, configs, **limits):
    """Đăng ký metadata trên catalog tạm sau khi tạo service không có I/O."""
    service = SourceService(root, catalog, configs, **limits)
    service.register()
    return service
