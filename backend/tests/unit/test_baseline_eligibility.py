"""Fixture biến thể phải bắt được SQL quên điều kiện loại trừ."""
from tests.helpers.paths import ROOT
import csv
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from tests.helpers.services import dataset_service as DatasetService
from insightagent.services.file_queries import execute_query


class EligibilityTests(unittest.TestCase):
    def test_excluded_order_changes_reference_revenue(self):
        root = ROOT
        reader = csv.DictReader(io.StringIO((root / "fixtures/kpi_reference.csv").read_text()))
        rows = list(reader)
        # Chỉ đổi bản sao trong bộ nhớ, không sửa byte fixture đã gắn semantic mapping.
        for row in rows:
            if row["order_id"] == "O01":
                row["eligible"] = "0"
        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=reader.fieldnames)
        writer.writeheader(); writer.writerows(rows)
        questions = json.loads((root / "evaluation/questions.json").read_text())["questions"]
        sql = next(q["sql"] for q in questions if q["id"] == "Q07")
        with TemporaryDirectory() as directory:
            service = DatasetService(Path(directory))
            item = service.ingest(io.BytesIO(output.getvalue().encode()), "variant.csv")
            result = execute_query(service, item["dataset_id"], 1, sql)
            self.assertEqual(result["rows"][0]["value"], "500.00")
            service.catalog.engine.dispose()
