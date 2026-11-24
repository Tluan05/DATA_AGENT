"""Public catalog facade; schema/engine/repositories có module sở hữu riêng."""
from insightagent.core.clock import now_utc
from insightagent.database.catalog.schema import metadata, datasets, versions, live_sources, conversations, analysis_runs, messages, tool_calls
from insightagent.database.catalog.connection import Catalog as CatalogConnection
from insightagent.database.catalog.repositories.datasets import DatasetRepository


class Catalog(CatalogConnection):
    """Giữ API dataset legacy bằng delegation, không sao chép SQL repository."""
    def __init__(self, database_url):
        super().__init__(database_url)
        self.datasets = DatasetRepository(self.engine)

    def get_dataset(self, dataset_id, owner):
        return self.datasets.get_dataset(dataset_id, owner)

    def get_version(self, dataset_id, version, owner):
        return self.datasets.get_version(dataset_id, version, owner)

    def next_version(self, dataset_id):
        return self.datasets.next_version(dataset_id)

    def insert_version(self, dataset, version):
        return self.datasets.insert_version(dataset, version)
