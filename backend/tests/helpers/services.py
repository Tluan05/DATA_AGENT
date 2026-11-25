"""Factory test cô lập, không nạp .env hay đăng ký database nguồn thật."""
from pathlib import Path
from insightagent.bootstrap import ServiceBundle, create_services
from insightagent.services.source_queries import SourceService


def service_bundle(root: Path, database_url=None) -> ServiceBundle:
    """Bootstrap catalog/storage tạm tường minh; test sở hữu pool qua `bundle.close()`."""
    return create_services(root, database_url)


def source_service(root: Path, catalog, configs, **limits):
    """Đăng ký metadata trên catalog tạm sau khi tạo service không có I/O."""
    service = SourceService(root, catalog, configs, **limits)
    service.register()
    return service
