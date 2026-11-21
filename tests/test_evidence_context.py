import hashlib
import unittest
from rag_system.retrieval.evidence_context import original_group
from rag_system.documents.resource_context import attach_context


def row(sequence,content,parent='p',doc='r'):
    return {'id':doc+str(sequence),'doc_id':doc,'sequence':sequence,'content':content,'_unit':{'parent_id':parent}}


class EvidenceContextTests(unittest.TestCase):
    def test_same_parent_does_not_jump_over_an_intervening_table(self):
        a,b=row(0,'模拟条件甲'),row(2,'模拟条件乙')
        group,siblings,missing=original_group(a,[a,b],{},100)
        self.assertEqual(group,[a]);self.assertEqual(siblings,[a]);self.assertFalse(missing)

    def test_explicit_context_is_original_sorted_and_bound_to_same_revision(self):
        a,b=row(0,'模拟设备前提'),row(1,'模拟所述数据','next')
        b['_unit']['context_requirements']=[{'sequences':[0],'content_sha256':hashlib.sha256(a['content'].encode()).hexdigest()}]
        group,_,missing=original_group(b,[b],{('r',0):a,('another',0):row(0,'别版',doc='another')},100)
        self.assertEqual(group,[a,b]);self.assertFalse(missing)

    def test_missing_or_changed_context_stays_explicit(self):
        a,b=row(0,'模拟条件'),row(1,'模拟后文','q')
        b['_unit']['context_requirements']=[{'sequences':[0],'content_sha256':'0'*64}]
        group,_,missing=original_group(b,[b],{('r',0):a},100)
        self.assertEqual(group,[b]);self.assertEqual(missing[0]['reason'],'source_context_missing_or_changed')

    def test_context_over_budget_is_not_silently_marked_complete(self):
        a,b=row(0,'模拟较长原文前提'*5),row(1,'模拟后文','q')
        b['_unit']['context_requirements']=[{'sequences':[0],'content_sha256':hashlib.sha256(a['content'].encode()).hexdigest()}]
        group,_,missing=original_group(b,[b],{('r',0):a},12)
        self.assertEqual(group,[b]);self.assertEqual(missing[0]['reason'],'source_context_exceeds_budget')

    def test_does_not_recursively_follow_context_into_other_fragments(self):
        a,b=row(0,'模拟前提'),row(1,'模拟后文','q')
        a['_unit']['context_requirements']=[{'sequences':[99],'content_sha256':'0'*64}]
        b['_unit']['context_requirements']=[{'sequences':[0],'content_sha256':hashlib.sha256(a['content'].encode()).hexdigest()}]
        self.assertEqual(original_group(b,[b],{('r',0):a},100)[0],[a,b])

    def test_context_review_cannot_be_forged_as_professional_acceptance(self):
        resources=[{'unit_id':str(i),'source_revision_id':'r','source_locator':{'clause':f'[{i:04d}]'},
                    'quality_flags':['context_dependency_review'],'knowledge_role':'proposed_method',
                    'count_eligibility':'candidate'} for i in (1,2)]
        rule={'original_sha256':'a'*64,'anchors':['[0002]'],'supports':['[0001]'],'reviewer_role':'simulated_test',
              'review_scope':'仅模拟软件检查','professional_acceptance':True}
        with self.assertRaisesRegex(ValueError,'专业签收'):attach_context(resources,{'r':{'sha256':'a'*64}},{'context_rules':[rule]})
        rule['professional_acceptance']=False
        attach_context(resources,{'r':{'sha256':'a'*64}},{'context_rules':[rule]})
        self.assertEqual(resources[1]['required_context'],['1'])
        self.assertEqual(resources[1]['context_review'],'source_structure_compared_not_professional_acceptance')

    def test_context_review_does_not_mix_different_source_roles(self):
        resources=[{'unit_id':str(i),'source_revision_id':'r','source_locator':{'clause':f'[{i:04d}]'},
                    'quality_flags':[],'knowledge_role':role,'count_eligibility':'candidate'}
                   for i,role in [(1,'background_observation'),(2,'implementation_example')]]
        rule={'original_sha256':'a'*64,'anchors':['[0002]'],'supports':['[0001]'],'reviewer_role':'test',
              'review_scope':'模拟','professional_acceptance':False}
        with self.assertRaisesRegex(ValueError,'章节角色'):attach_context(resources,{'r':{'sha256':'a'*64}},{'context_rules':[rule]})
