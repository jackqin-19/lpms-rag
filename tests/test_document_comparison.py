import unittest
from rag_system.documents.comparison import compare_units


def unit(text,index=0,paused=False):
    return {'id':f'simulated-{index}','content':text,'location':f'模拟位置{index}','metadata':{'retrieval_status':'withheld' if paused else 'active'}}


class DocumentComparisonTests(unittest.TestCase):
    def test_number_unit_and_negation_differences_are_not_normalized_away(self):
        before=[unit('模拟条件：-1.0 mV，不报警。')]
        after=[unit('模拟条件：10 MV，报警。')]
        summary,rows=compare_units(before,after)
        self.assertEqual(summary['changed'],1);self.assertEqual(rows[0]['before']['content'],before[0]['content'])
        self.assertEqual(rows[0]['after']['content'],after[0]['content'])
    def test_added_removed_and_pause_changes_are_separate(self):
        before=[unit('模拟删除'),unit('模拟保留',1),unit('模拟改状态',2)]
        after=[unit('模拟保留'),unit('模拟改状态',1,True),unit('模拟新增',2)]
        summary,rows=compare_units(before,after)
        self.assertEqual(summary,{'unchanged':1,'changed':0,'added':1,'removed':1,'availability_changed':1})
        self.assertEqual({row['kind'] for row in rows},{'added','removed','availability_changed'})
    def test_same_text_duplicates_stay_separate_and_large_comparison_is_bounded(self):
        summary,_=compare_units([unit('重复模拟'),unit('重复模拟',1)],[unit('重复模拟')])
        self.assertEqual(summary['unchanged'],1);self.assertEqual(summary['removed'],1)
        with self.assertRaises(ValueError):compare_units([unit('模拟')]*8001,[])
