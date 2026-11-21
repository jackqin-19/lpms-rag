import tempfile
import unittest
from pathlib import Path

from scripts.prepare_jats_article import prepare


class JatsPreparationTests(unittest.TestCase):
    def xml(self, body):
        return ('<article><front><article-meta><article-id pub-id-type="doi">10.simulated/fixture</article-id>'
                '<title-group><article-title>SIMULATED article</article-title></title-group>'
                '<permissions><license>https://creativecommons.org/licenses/by/4.0/</license></permissions>'
                '</article-meta></front><body>'+body+'</body></article>').encode()
    def run_prepare(self, raw):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'simulated.xml';path.write_bytes(raw)
            return prepare(path)
    def test_paragraph_boundaries_and_formula_exclusions_are_explicit(self):
        raw=self.xml('<sec id="s"><title>SIMULATED section</title><p>Complete simulated source paragraph.</p>'
                     '<p>A formula <inline-formula><math>x</math></inline-formula> cannot be flattened.</p></sec>')
        result=self.run_prepare(raw)
        self.assertEqual([u['content'] for u in result['units']],['Complete simulated source paragraph.'])
        self.assertEqual(len(result['excluded']),1)
        self.assertFalse(result['database_modified']);self.assertFalse(result['professional_acceptance'])
    def test_table_rows_preserve_headers_values_subscripts_and_missing_rows(self):
        body='<table-wrap id="t"><label>Table 1</label><caption><p>SIMULATED values.</p></caption><table><tr><th>Name</th><th>Value</th></tr><tr><td>R<sub>o</sub></td><td>-1.0 mV</td></tr><tr><td>Missing value</td></tr></table></table-wrap>'
        result=self.run_prepare(self.xml(body))
        self.assertEqual(len(result['units']),1)
        self.assertIn('Name = R_{o}; Value = -1.0 mV',result['units'][0]['content'])
        self.assertEqual(len(result['excluded']),1)
    def test_unclear_rights_merged_cells_and_unmatched_pdf_are_never_silently_accepted(self):
        raw=self.xml('<table-wrap id="t"><table><tr><th colspan="2">SIMULATED header</th></tr><tr><td>A</td><td>B</td></tr></table></table-wrap>')
        result=self.run_prepare(raw);self.assertFalse(result['units']);self.assertTrue(result['excluded'])
        with self.assertRaises(ValueError):self.run_prepare(raw.replace(b'licenses/by/4.0',b'licenses/by-nc-nd/4.0'))

    def test_list_items_stay_with_their_source_introduction(self):
        raw=self.xml('<sec id="s"><title>SIMULATED section</title><p>The simulated options include:</p>'
                     '<list><list-item><p>First simulated option.</p></list-item><list-item><p>Second simulated option.</p></list-item></list></sec>')
        result=self.run_prepare(raw)
        combined=' '.join(u['content'] for u in result['units'])
        self.assertIn('options include:',combined);self.assertIn('First simulated option.',combined);self.assertIn('Second simulated option.',combined)
        self.assertEqual(len({u['metadata']['parent_id'] for u in result['units']}),1)
