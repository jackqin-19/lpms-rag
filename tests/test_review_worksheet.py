import unittest

from scripts.review_worksheet import DECISION_FIELDS, summarize


class ReviewWorksheetTests(unittest.TestCase):
    def setUp(self):
        self.units = [{'unit_id': name, 'source_revision_id': 'rev', 'source_code': 'source',
                       'exclusion_reasons': [], 'count_eligibility': 'candidate', 'content': '相同的句子。'}
                      for name in ('a', 'b')]
        self.rows = [{'条目标识': unit['unit_id'], '正文指纹': 'test', **dict.fromkeys(DECISION_FIELDS, ''),
                      '决定': '待审'} for unit in self.units]
        self.approval = dict(zip(DECISION_FIELDS, ('是', '是', '是', '模拟核对依据', '模拟审校人', '通过')))

    def test_approved_subset_is_deduplicated_independently(self):
        for first in ('待审', '通过'):
            sheet = [{**row, **self.approval} for row in self.rows]
            sheet[0]['决定'] = first
            self.assertEqual(summarize(sheet, self.rows, self.units)['表内通过正文去重汉字'], 5)

    def test_incomplete_or_modified_records_are_rejected(self):
        for sheet in ([self.rows[0]], [self.rows[0]] * 2,
                      [self.rows[0], {**self.rows[1], '正文指纹': 'changed'}],
                      [self.rows[0], {**self.rows[1], **self.approval, '独立语义完整': ''}]):
            with self.assertRaises(ValueError):
                summarize(sheet, self.rows, self.units)
