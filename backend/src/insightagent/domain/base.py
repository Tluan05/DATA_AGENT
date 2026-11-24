"""Hợp đồng model chung không phụ thuộc storage/transport."""
from pydantic import BaseModel, ConfigDict


# Từ chối trường ngoài hợp đồng để lỗi tên thuộc tính không bị bỏ qua âm thầm.
class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


