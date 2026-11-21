import hashlib
from rag_system.contracts import AskRequest
from tests.helpers import RagTestCase


class RevisionFilterTests(RagTestCase):
    def add_reference(self,filename,text='模拟波动指标与主泵报警说明。',publish=True):
        row=self.rag.ingest(filename,text.encode(),version='SIMULATED',metadata={'domain':'rotating','language':'zh'})
        if publish:self.rag.publish(row['id'],acknowledge_warnings=True)
        return row
    def test_selected_revision_is_hard_boundary_for_keyword_and_semantic_candidates(self):
        selected=self.add_reference('selected.md');self.add_reference('other.md');self.rag.reindex()
        request=AskRequest(question='模拟波动指标与主泵报警',generate=False,knowledge_filters={'document_id':selected['id']},
            signal_facts={'source':'模拟分类器','predictions':[{'label':'其他故障','source':'模拟分类器'}]})
        result=self.rag.qa.ask(request)
        self.assertTrue(result['evidence']);self.assertEqual({item['doc_id'] for item in result['evidence']},{selected['id']})
        self.assertEqual(result['retrieval_context']['question'],request.question)
        self.assertEqual(result['retrieval_context']['knowledge_filters']['document_id'],selected['id'])
    def test_missing_draft_and_withdrawn_revisions_never_fall_back_to_another_source(self):
        self.add_reference('other.md');draft=self.add_reference('draft.md',publish=False)
        withdrawn=self.add_reference('withdrawn.md');self.rag.withdraw(withdrawn['id'],'模拟停用')
        for revision in ('missing',draft['id'],withdrawn['id']):
            with self.subTest(revision=revision):
                result=self.rag.qa.ask(AskRequest(question='模拟波动指标',generate=False,knowledge_filters={'document_id':revision}))
                self.assertFalse(result['evidence']);self.assertIn('selected_revision_unavailable',[item['code'] for item in result['notices']])
    def test_old_revision_not_replaced_by_new_published_version(self):
        old=self.add_reference('versioned.md');self.add_reference('versioned.md','模拟新版波动指标。')
        result=self.rag.qa.ask(AskRequest(question='模拟波动指标',generate=False,knowledge_filters={'document_id':old['id']}))
        self.assertFalse(result['evidence'])
    def test_paragraph_locator_can_bind_to_selected_patent_without_rewriting_question(self):
        code='CN123456789B';raw=b'SIMULATED patent'
        source={'id':code,'sha256':hashlib.sha256(raw).hexdigest(),'original_path':code+'.pdf','title':'模拟专利','code':code}
        units=[{'source_id':code,'content':'模拟第一段。','clause':'[0001]','pdf_page':1},{'source_id':code,'content':'模拟第二段。','clause':'[0002]','pdf_page':2}]
        row=self.rag.ingest_prepared(source,units,raw);self.rag.publish(row['id'],acknowledge_warnings=True)
        result=self.rag.qa.ask(AskRequest(question='[0002]讲什么？',generate=False,knowledge_filters={'document_id':row['id']}))
        self.assertEqual(len(result['evidence']),1);self.assertEqual(result['evidence'][0]['unit_metadata']['clause'],'[0002]')
        self.assertEqual(result['retrieval_context']['question'],'[0002]讲什么？')
