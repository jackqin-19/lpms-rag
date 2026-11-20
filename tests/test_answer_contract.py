import copy
import unittest
from unittest.mock import patch
from scripts.check_answer_model import check
from rag_system.config import load_config

class SyntheticAdapter:
    def generate_chat(self, question, conditions, facts, **options):
        if options.get('cancel'):options['cancel'].check()
        if options.get('on_delta'):options['on_delta']('OK')
        if options.get('cancel'):options['cancel'].check()
        return 'OK',{}
    def generate(self, *args):return 'Synthetic interval is 17 days[E1].',{}

class AnswerContractTests(unittest.TestCase):
    def test_contract_uses_only_synthetic_data_and_reports_no_answer_body(self):
        with patch('scripts.check_answer_model.OpenAIChatClient',return_value=SyntheticAdapter()):
            report=check(load_config())
        self.assertTrue(report['passed'])
        self.assertEqual(len(report['checks']),5)
        self.assertNotIn('answer',str(report['checks']))
    def test_nonstream_service_is_supported_without_fabricated_stream(self):
        config=copy.deepcopy(load_config());config['llm']['streaming']=False
        with patch('scripts.check_answer_model.OpenAIChatClient',return_value=SyntheticAdapter()):
            report=check(config)
        self.assertTrue(report['passed'])
        self.assertEqual(report['checks'][2]['status'],'not_requested')
    def test_incorrect_fixture_number_fails_even_with_valid_reference(self):
        adapter=SyntheticAdapter();adapter.generate=lambda *args:('Synthetic interval is 99 days[E1].',{})
        with patch('scripts.check_answer_model.OpenAIChatClient',return_value=adapter):report=check(load_config())
        self.assertFalse(report['passed'])
        self.assertEqual(report['checks'][1]['status'],'failed')
