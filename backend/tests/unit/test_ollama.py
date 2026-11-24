"""Kiểm adapter và schema bằng HTTP giả, không gọi model/cloud thật."""
import json
import unittest
from unittest.mock import patch
from insightagent.agent.providers.ollama import OllamaModel
from insightagent.agent.planning.schema import prepare_request
from insightagent.agent.planning import QueryPlanDraft
from insightagent.domain.models import LiveError


class OllamaContractTests(unittest.IsolatedAsyncioTestCase):
    async def generate(self, *, question='Doanh thu GBP thuộc KPI?', previous=None, seed=None, extra=None):
        captured = []
        draft = QueryPlanDraft(metric='revenue', table='retail.order_lines', currency='GBP').model_dump()
        if extra:
            draft.update(extra)
        class Response:
            def raise_for_status(self):
                pass
            def json(self):
                return {'model': 'fake', 'message': {'content': json.dumps(draft)}, 'done_reason': 'stop'}
        class Client:
            async def __aenter__(self):
                return self
            async def __aexit__(self, *args):
                pass
            async def post(self, url, *, json):
                captured.append((url, json))
                return Response()
        payload = {'question':question, 'previous':previous or {},
                   'columns': {'retail.order_lines':['id','net_amount','currency'], 'retail.orders':['id','eligible']}}
        with patch('insightagent.agent.providers.ollama.httpx.AsyncClient', return_value=Client()):
            result = await OllamaModel(seed=seed).generate(prepare_request(QueryPlanDraft, 'Extract a plan', payload))
        return result, captured[0][1]

    async def test_backend_owns_status_and_schema_pins_tables_currency_and_seed(self):
        result, body = await self.generate(seed=0)
        properties = body['format']['properties']
        self.assertNotIn('status', properties)
        self.assertNotIn('clarification', properties)
        self.assertEqual(properties['table']['enum'], ['retail.order_lines', 'retail.orders'])
        self.assertEqual(properties['currency']['enum'], ['GBP'])
        self.assertEqual(body['format']['required'], list(properties))
        self.assertEqual(body['options']['seed'], 0)
        self.assertFalse(body['think'])
        self.assertEqual(result.currency, 'GBP')
        self.assertEqual(json.loads(body['messages'][0]['content'].split('\nJSON schema:\n')[1]), body['format'])

    async def test_absent_currency_is_null_and_followup_uses_confirmed_currency(self):
        _, body = await self.generate(question='Đếm dòng thuộc KPI?')
        self.assertEqual(body['format']['properties']['currency']['enum'], [None])
        self.assertNotIn('seed', body['options'])
        _, body = await self.generate(question='Còn tháng trước?', previous={'currency':'USD'})
        self.assertEqual(body['format']['properties']['currency']['enum'], ['USD'])

    async def test_model_cannot_send_its_own_routing_status(self):
        with self.assertRaisesRegex(LiveError, 'LLM_INVALID_OUTPUT'):
            await self.generate(extra={'status':'ready'})

    async def test_invalid_iso_shape_is_not_silently_accepted(self):
        with self.assertRaisesRegex(LiveError, 'LLM_INVALID_OUTPUT'):
            await self.generate(extra={'period_end':'2:00:00'})

    async def test_no_cloud_and_no_silent_context_truncation(self):
        with self.assertRaises(ValueError):
            OllamaModel('https://example.com')
        with self.assertRaisesRegex(LiveError, 'CONTEXT_TOO_LARGE'):
            await self.generate(question='a'*5000)

    async def test_schema_bounds_do_not_replace_business_validation(self):
        from insightagent.agent.planning import QueryPlan, planning_bounds, ground_plan
        from tests.helpers.live import context
        hints = planning_bounds('Doanh thu GBP tháng 1/2026?', {}, context())
        self.assertEqual(hints, {'columns':False,'count_distinct':False,'group_by':False,'filters':False,'order_by':False})
        # Giả lập model bỏ qua hints vẫn không được execute: backend giữ kiểm kỳ/tiền tệ.
        with self.assertRaisesRegex(LiveError, 'PLAN_NEEDS_INPUT'):
            ground_plan(QueryPlan(status='ready', metric='revenue', table='retail.order_lines', currency='GBP'),
                        'Doanh thu GBP tháng 1/2026?', {}, context())
        allowed = planning_bounds('Liệt kê id và quantity của dòng có quantity âm', {}, context())
        self.assertTrue(allowed['columns'])
        self.assertTrue(allowed['filters'])
