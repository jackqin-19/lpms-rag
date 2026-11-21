import copy
import unittest

from rag_system.services.literal_answers import restore_optional_enumeration
from rag_system.services.answer_parts import compact_repeated_claims


class LiteralEnumerationTests(unittest.TestCase):
    def evidence(self):
        return [{'citation':'E1','doc_id':'synthetic','content':
                 '在一个示例中，模拟设备设有模拟部件；\n'
                 '所述模拟信息包括所述甲传感器采集的甲信息、所述乙传感器采集的乙信息，以及所述丙模块采集的丙信息中的至少一项。',
                 'unit_metadata':{}}]
    question='模拟信息有哪些来源？请简要列举。'

    def test_complete_literal_set_restores_the_original_group_without_changing_evidence(self):
        evidence=self.evidence();before=copy.deepcopy(evidence)
        answer='甲传感器采集的甲信息、乙传感器采集的乙信息，以及丙模块采集的丙信息[E1]。'
        fixed=restore_optional_enumeration(answer,evidence,self.question)
        self.assertIn('中的至少一项[E1]',fixed)
        self.assertIn(evidence[0]['content'].splitlines()[-1][:-1],fixed)
        self.assertEqual(evidence,before)

    def test_numbered_lists_and_repeated_source_subjects_are_the_same_literal_set(self):
        answer='1. 所述模拟信息包括所述甲传感器采集的甲信息[E1]；\n2. 所述模拟信息包括乙传感器采集的乙信息[E1]；\n3. 所述模拟信息包括丙模块采集的丙信息[E1]。'
        self.assertIn('至少一项',restore_optional_enumeration(answer,self.evidence(),self.question))

    def test_subsets_new_facts_mandatory_language_and_unknown_numbers_are_not_recovered(self):
        full='甲传感器采集的甲信息、乙传感器采集的乙信息，以及丙模块采集的丙信息[E1]。'
        for answer in (full.replace('、乙传感器采集的乙信息',''),
                       '必须同时具备'+full, '在模拟工况下'+full,full+'阈值为1.0[E1]。',full.replace('甲信息','丁信息')):
            with self.subTest(answer=answer):
                self.assertEqual(restore_optional_enumeration(answer,self.evidence(),self.question),answer)

    def test_conditions_comparisons_quotes_incomplete_and_different_sources_are_not_recovered(self):
        full='甲传感器采集的甲信息、乙传感器采集的乙信息，以及丙模块采集的丙信息[E1]。'
        for question in ('模拟信息有哪些来源？请保留示例前提。','模拟信息与别的来源有何区别？','请逐字引用模拟信息有哪些来源。','其他信息有哪些来源？'):
            self.assertEqual(restore_optional_enumeration(full,self.evidence(),question),full)
        evidence=self.evidence();evidence[0]['unit_metadata']['clause_incomplete']=True
        self.assertEqual(restore_optional_enumeration(full,evidence,self.question),full)
        evidence=self.evidence()+[{'citation':'E2','doc_id':'another','content':'模拟其他来源。'}]
        self.assertEqual(restore_optional_enumeration(full,evidence,self.question),full)

    def test_decimal_points_signs_and_unit_case_remain_part_of_exact_item_matching(self):
        evidence=[{'citation':'E1','doc_id':'synthetic','content':'模拟信息包括1.0 mV模拟值、-2 MV模拟值中的至少一项。'}]
        for answer in ('10 mV模拟值、-2 MV模拟值[E1]。','1.0 MV模拟值、-2 MV模拟值[E1]。','1.0 mV模拟值、2 MV模拟值[E1]。'):
            self.assertEqual(restore_optional_enumeration(answer,evidence,self.question),answer)


class ContainedOperationTests(unittest.TestCase):
    def test_question_label_with_already_present_literal_operation_is_removed(self):
        operation='将模拟特征量与模拟设备不同状态下的模拟信号进行对应'
        original='取得模拟输入；'+operation+'，形成模拟结果。'
        evidence=[{'citation':'E1','doc_id':'synthetic','content':original}]
        first='取得模拟输入；将所述模拟特征量与模拟设备不同状态下的模拟信号进行对应，形成模拟结果[E1]'
        duplicate='模拟特征量与模拟信号的关系是'+operation+'[E1]。'
        answer,removed=compact_repeated_claims(first+'。'+duplicate,evidence,'模拟步骤有哪些？请说明模拟特征量与模拟信号的关系。')
        self.assertEqual(removed,1);self.assertEqual(answer,first+'。')

    def test_new_scope_different_reference_or_nonliteral_tail_is_preserved(self):
        operation='将模拟特征量与模拟设备不同状态下的模拟信号进行对应'
        evidence=[{'citation':'E1','doc_id':'synthetic','content':operation},
                  {'citation':'E2','doc_id':'synthetic','content':operation}]
        first=operation+'，形成模拟结果[E1]。'
        for lead,tail,ref in [('模拟关系',operation,'E2'),('高温条件下的关系',operation,'E1'),
                              ('模拟关系',operation.replace('不同状态','1.0 mV状态'),'E1')]:
            draft=first+lead+'是'+tail+'['+ref+']。'
            question='请说明'+lead+'。'
            self.assertEqual(compact_repeated_claims(draft,evidence,question),(draft,0))
