import tempfile
import unittest
from pathlib import Path
from pypdf import PdfWriter
from pypdf.generic import NameObject, DictionaryObject, DecodedStreamObject

from scripts.prepare_pdf_passages import prepare


class PdfPassagePreparationTests(unittest.TestCase):
    def pdf(self, path):
        writer=PdfWriter();page=writer.add_blank_page(width=600,height=800)
        font=DictionaryObject({NameObject('/Type'):NameObject('/Font'),NameObject('/Subtype'):NameObject('/Type1'),NameObject('/BaseFont'):NameObject('/Helvetica')})
        page[NameObject('/Resources')]=DictionaryObject({NameObject('/Font'):DictionaryObject({NameObject('/F1'):writer._add_object(font)})})
        stream=DecodedStreamObject()
        stream.set_data(b'BT /F1 12 Tf 50 750 Td (SIMULATED start) Tj 0 -20 Td (Wrapped-) Tj 0 -20 Td (word with -1.0 mV and 10 MV.) Tj 0 -20 Td (SIMULATED end) Tj ET')
        page[NameObject('/Contents')]=writer._add_object(stream)
        with path.open('wb') as out:writer.write(out)
    def test_explicit_source_range_and_numeric_symbols_survive_linewrap_repair(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'simulated.pdf';self.pdf(path)
            result=prepare(path,[{'id':'synthetic','first_page':1,'last_page':1,'start':'SIMULATED start','end':'SIMULATED end','heading':'SIMULATED selection'}])
        content=result['units'][0]['content']
        self.assertIn('Wrappedword',content);self.assertIn('-1.0 mV and 10 MV',content)
        self.assertEqual(result['units'][0]['metadata']['pdf_pages'],[1]);self.assertFalse(result['database_modified'])
    def test_missing_anchor_and_out_of_range_pages_fail_explicitly(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'simulated.pdf';self.pdf(path)
            item={'id':'synthetic','first_page':1,'last_page':1,'start':'MISSING','heading':'SIMULATED'}
            with self.assertRaises(ValueError):prepare(path,[item])
            item.update(first_page=2,last_page=2)
            with self.assertRaises(ValueError):prepare(path,[item])
