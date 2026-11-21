import copy
import unittest
from rag_system.models.validation_scope import validation_scope, validation_scope_issues


class ValidationScopeTests(unittest.TestCase):
    def evidence(self):
        return [{'citation':'E1','content':'The real dataset was collected from industrial control valves. Future work will validate the method with operating plant data.','unit_metadata':{}}]

    def test_quotes_are_literal_and_do_not_change_source(self):
        evidence=self.evidence();before=copy.deepcopy(evidence)
        scope=validation_scope('What dataset was used for validation?', evidence)
        self.assertEqual(len(scope['E1']),2)
        self.assertTrue(all(q in evidence[0]['content'] for q in scope['E1']))
        self.assertEqual(evidence,before)

    def test_unrelated_and_incomplete_sources_do_not_add_reading_cues(self):
        self.assertFalse(validation_scope('What are the model components?',self.evidence()))
        evidence=self.evidence();evidence[0]['unit_metadata']['clause_incomplete']=True
        self.assertFalse(validation_scope('数据集来自哪里？',evidence))

    def test_only_cited_industrial_dataset_omission_is_flagged(self):
        answer='The real dataset came from the benchmark [E1].'
        self.assertTrue(validation_scope_issues(answer,self.evidence(),'Where did the real case dataset come from?'))
        self.assertFalse(validation_scope_issues(answer,self.evidence(),'What are the model components?'))
        self.assertFalse(validation_scope_issues(answer.replace('E1','E2'),self.evidence(),'What dataset?'))
        self.assertFalse(validation_scope_issues(answer.replace('real dataset','industrial dataset'),self.evidence(),'What dataset?'))
        self.assertFalse(validation_scope_issues('数据来自工业控制阀[E1]。',self.evidence(),'数据集来源是什么？'))

    def test_synthetic_dataset_is_not_relabelled_as_industrial(self):
        evidence=[{'citation':'E1','content':'A synthetic dataset was generated for a simulated plant.'}]
        self.assertFalse(validation_scope_issues('A synthetic dataset was used [E1].',evidence,'What dataset?'))
