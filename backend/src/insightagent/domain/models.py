"""Facade DTO ổn định; định nghĩa canonical nằm ở base/sources/results."""
from insightagent.domain.base import StrictModel
from insightagent.domain.sources import ColumnInfo, RelationInfo, TableInfo, SourceContext, SourceTableList
from insightagent.domain.results import LiveResult
from insightagent.domain.errors import LiveError
