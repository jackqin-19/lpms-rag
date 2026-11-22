import hashlib
import io
import json
from pathlib import Path
import tempfile
from datetime import timedelta
from unittest.mock import patch
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TransactionTestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient
from backend.knowledge.models import Revision, ProcessingTask, Unit
from backend.knowledge.service import get_rag
from rag_system.application import Rag
from rag_system.config import load_config
from tests.helpers import FakeClient

class WorkspaceApiTests(TransactionTestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='zhiju-postgres-test-')
        self.override=override_settings(KNOWLEDGE_ORIGINALS=Path(self.temp.name),KNOWLEDGE_PAGE_PREVIEWS=Path(self.temp.name)/'previews')
        self.override.enable();self.addCleanup(self.temp.cleanup);self.addCleanup(self.override.disable)
        self.rag=Rag(load_config(),client=FakeClient())
        self.api_patch=patch('backend.knowledge.views.get_rag',return_value=self.rag);self.api_patch.start();self.addCleanup(self.api_patch.stop)
        self.client=APIClient(enforce_csrf_checks=True)
        response=self.client.get('/api/bootstrap');self.assertEqual(response.status_code,200)
        self.headers={'HTTP_X_CSRFTOKEN':response.data['csrf_token']}
    def post(self,path,data):return self.client.post('/api/'+path,data,format='json',**self.headers)
    def add_doc(self,content='模拟测试原文，不能作为工程依据。',domain='loose_parts'):
        row=self.rag.ingest('simulation.md',content.encode(),version='SIMULATED-1',metadata={'domain':domain,'language':'zh'})
        self.rag.publish(row['id'],acknowledge_warnings=True)
        return row
    def test_postgres_status_has_real_empty_counts_and_requested_stack(self):
        response=self.client.get('/api/status');self.assertEqual(response.status_code,200)
        self.assertEqual(response.data['database'],'PostgreSQL');self.assertEqual(response.data['published'],0)
        self.assertEqual(len(response.data['directions']),4)
        self.assertEqual(response.data['stack']['react'],'19.2.5')
    def test_csrf_is_required_even_in_local_anonymous_workspace(self):
        response=APIClient(enforce_csrf_checks=True).post('/api/ask',{'question':'模拟问题'},format='json')
        self.assertEqual(response.status_code,403)
        self.assertEqual(self.post('ask',{'question':'模拟问题','generate':False}).status_code,200)
    def test_cross_origin_and_nonlocal_requests_are_rejected(self):
        self.assertEqual(self.client.post('/api/ask',{'question':'模拟问题'},format='json',HTTP_ORIGIN='https://external.example',**self.headers).status_code,403)
        self.assertEqual(self.client.get('/api/documents',REMOTE_ADDR='203.0.113.5').status_code,403)
    def test_domain_filter_does_not_leak_other_device_direction(self):
        self.add_doc(domain='rotating')
        response=self.post('retrieve',{'question':'模拟测试原文','knowledge_filters':{'domain':'valves'}})
        self.assertEqual(response.status_code,200);self.assertFalse(response.data['evidence'])
        response=self.post('retrieve',{'question':'模拟测试原文','knowledge_filters':{'domain':'rotating'}})
        self.assertEqual(len(response.data['evidence']),1)
    def test_original_export_and_units_preserve_body_and_fingerprint(self):
        row=self.add_doc();doc=self.client.get('/api/document/'+row['id']).data
        self.assertEqual(doc['sha256'],hashlib.sha256('模拟测试原文，不能作为工程依据。'.encode()).hexdigest())
        response=self.client.get('/api/original/'+row['id']);self.assertEqual(response.status_code,200)
        self.assertEqual(b''.join(response.streaming_content),'模拟测试原文，不能作为工程依据。'.encode())
        response.close()
        units=self.client.get('/api/document/'+row['id']+'/units').data
        self.assertEqual(units[0]['content'],'模拟测试原文，不能作为工程依据。')
        self.assertEqual(self.client.get('/api/document/'+row['id']+'/export').data['source']['status'],'published')
    def test_publish_new_version_switches_atomically_and_keeps_history(self):
        old=self.add_doc();new=self.rag.ingest('simulation.md','新模拟原文。'.encode(),version='SIMULATED-2')
        self.assertEqual(Revision.objects.get(pk=old['id']).status,'published')
        result=self.post('publish',{'document_id':new['id'],'reviewed':True,'acknowledge_warnings':True})
        self.assertEqual(result.status_code,200);self.assertEqual(Revision.objects.get(pk=old['id']).status,'superseded')
        self.assertEqual(Revision.objects.filter(status='published').count(),1)
        self.assertEqual(len(self.client.get('/api/document/'+new['id']+'/history').data['versions']),2)
        task=ProcessingTask.objects.get(pk=result.data['index_task_id'])
        self.assertEqual(task.kind,'reindex');self.assertEqual(task.status,'queued')
        with patch('backend.knowledge.management.commands.rag_worker.get_rag',return_value=self.rag):call_command('rag_worker',once=True,verbosity=0)
        task.refresh_from_db();self.assertEqual(task.status,'completed')
        self.assertEqual(Unit.objects.filter(revision_id=new['id'],vector__isnull=False).count(),1)
        repeated=self.post('publish',{'document_id':new['id'],'reviewed':True,'acknowledge_warnings':True,'review_note':'模拟补充说明'})
        self.assertNotIn('index_task_id',repeated.data)
        self.assertEqual(ProcessingTask.objects.count(),1)
    def test_publish_and_index_queue_commit_together(self):
        old=self.add_doc();new=self.rag.ingest('simulation.md','另一个模拟处理版本。'.encode(),version='SIMULATED-2')
        with patch('backend.knowledge.views.ProcessingTask.objects.create',side_effect=RuntimeError('simulated queue unavailable')):
            with self.assertRaises(RuntimeError):self.post('publish',{'document_id':new['id'],'reviewed':True,'acknowledge_warnings':True})
        self.assertEqual(Revision.objects.get(pk=old['id']).status,'published')
        self.assertEqual(Revision.objects.get(pk=new['id']).status,'draft')
    def test_withdraw_removes_from_retrieval_without_deleting_original(self):
        row=self.add_doc();self.assertEqual(self.post('withdraw',{'document_id':row['id'],'reason':'模拟测试撤回'}).status_code,200)
        self.assertFalse(self.post('retrieve',{'question':'模拟原文'}).data['evidence'])
        response=self.client.get('/api/original/'+row['id']);self.assertEqual(response.status_code,200);response.close()
    def test_upload_is_queued_and_worker_creates_draft_not_auto_publication(self):
        file=SimpleUploadedFile('simulation-en.txt',b'SIMULATED SOFTWARE TEST. Pump condition reference fixture only.')
        response=self.client.post('/api/ingest',{'file':file,'version':'SIMULATED-1','metadata':json.dumps({'domain':'rotating','language':'en'})},format='multipart',**self.headers)
        self.assertEqual(response.status_code,202);self.assertEqual(Revision.objects.count(),0)
        with patch('backend.knowledge.management.commands.rag_worker.get_rag',return_value=self.rag):call_command('rag_worker',once=True,verbosity=0)
        task=ProcessingTask.objects.get(pk=response.data['id']);self.assertEqual(task.status,'completed')
        doc=Revision.objects.get(pk=task.result['id']);self.assertEqual(doc.status,'draft');self.assertEqual(doc.metadata['language'],'en')
        self.assertEqual(self.client.get('/api/status').data['directions'][1]['drafts'],1)
    def test_scanned_pdf_failure_is_recorded_without_replacing_published_knowledge(self):
        self.add_doc()
        from pypdf import PdfWriter
        writer=PdfWriter();writer.add_blank_page(width=200,height=200);raw=io.BytesIO();writer.write(raw)
        file=SimpleUploadedFile('simulation-scan.pdf',raw.getvalue(),content_type='application/pdf')
        response=self.client.post('/api/ingest',{'file':file,'version':'SIMULATED-SCAN'},format='multipart',**self.headers)
        self.assertEqual(response.status_code,202)
        with patch('backend.knowledge.management.commands.rag_worker.get_rag',return_value=self.rag):call_command('rag_worker',once=True,verbosity=0)
        task=ProcessingTask.objects.get(pk=response.data['id']);self.assertEqual(task.status,'failed');self.assertIn('OCR',task.error)
        self.assertEqual(Revision.objects.filter(status='published').count(),1)
    def test_contract_errors_and_missing_documents_are_explicit(self):
        self.assertEqual(self.post('ask',{'question':'模拟问题','invented_field':True}).status_code,400)
        self.assertEqual(self.post('ask',{'question':'模拟问题','knowledge_filters':{'domain':'invented'}}).status_code,400)
        self.assertEqual(self.client.get('/api/document/not-a-source').status_code,404)
    def test_normal_assistant_answer_does_not_search_or_require_citations(self):
        with patch.object(self.rag.client,'generate_chat',return_value=('模型直接回答',{})), \
             patch.object(self.rag.retriever,'retrieve',side_effect=AssertionError('不应检索')):
            response=self.post('ask',{'question':'普通输入','use_knowledge':False})
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.data['answer'],'模型直接回答')
        self.assertEqual(response.data['evidence'],[])
        self.assertTrue(response.data['stats']['retrieval_skipped'])
        self.assertEqual(response.data['notices'],[])
    def test_knowledge_switch_forces_retrieval_before_one_generation(self):
        self.add_doc()
        with patch.object(self.rag.client,'generate_chat',side_effect=AssertionError('开启必须先检索')), \
             patch.object(self.rag.client,'generate_with_knowledge',wraps=self.rag.client.generate_with_knowledge) as generate:
            response=self.post('ask',{'question':'模拟测试原文','use_knowledge':True})
        self.assertEqual(response.status_code,200)
        self.assertFalse(response.data['stats']['retrieval_skipped'])
        self.assertTrue(response.data['evidence'])
        generate.assert_called_once()
    def test_retrieve_endpoint_ignores_generation_and_disabled_switch(self):
        self.add_doc()
        with patch.object(self.rag.client,'generate_chat',side_effect=AssertionError('仅检索不生成')), \
             patch.object(self.rag.client,'generate_with_knowledge',side_effect=AssertionError('仅检索不生成')):
            response=self.post('retrieve',{'question':'模拟测试原文','generate':True,'use_knowledge':False})
        self.assertEqual(response.status_code,200)
        self.assertFalse(response.data['stats']['retrieval_skipped'])
        self.assertEqual(response.data['response_kind'],'knowledge')
    def test_vector_storage_and_model_version_survive_postgres_roundtrip(self):
        row=self.add_doc();self.assertEqual(self.rag.reindex()['indexed'],1)
        unit=Unit.objects.get(revision_id=row['id']);self.assertEqual(unit.vector,[1.0,0.5,0.25])
        self.assertEqual(self.rag.status()['embedded'],1)
    def test_resource_sync_preserves_original_vectors_and_old_revision(self):
        from rag_system.services.resource_export import load_published_snapshot,write_resource_package,seal_package
        from rag_system.services.resource_sync import build_sync_plan,apply_sync_plan
        item=self.add_doc();self.rag.reindex()
        snapshot=load_published_snapshot();package=Path(self.temp.name)/'resource-package'
        write_resource_package(snapshot,Path(self.temp.name),package);seal_package(package)
        plan=build_sync_plan(package,snapshot)
        original=Unit.objects.get(revision_id=item['id']);before=(original.content,list(original.vector))
        changed=apply_sync_plan(plan,'仅模拟原文与版本同步验证，未作专业签收',publish=True)
        new=changed['results'][0]['revision_id']
        self.assertNotEqual(new,item['id'])
        self.assertEqual(Revision.objects.get(pk=item['id']).status,'superseded')
        self.assertFalse(Revision.objects.get(pk=new).qualified)
        current=Unit.objects.get(revision_id=new)
        self.assertEqual((current.content,current.vector),before)
        self.assertFalse(current.metadata['resource_review']['professional_acceptance'])
        with self.assertRaisesRegex(ValueError,'计划失效'):apply_sync_plan(plan,'过期模拟计划',publish=True)
    def test_resource_sync_holds_defect_from_search_without_deleting_original(self):
        from rag_system.services.resource_export import load_published_snapshot,write_resource_package,seal_package
        from rag_system.services.resource_sync import build_sync_plan,apply_sync_plan
        item=self.add_doc('模拟资料的保护范围另行界定。');snapshot=load_published_snapshot()
        package=Path(self.temp.name)/'held-package';write_resource_package(snapshot,Path(self.temp.name),package);seal_package(package)
        apply_sync_plan(build_sync_plan(package,snapshot),'仅模拟排除套话，不删除原件',publish=True)
        self.assertTrue(Unit.objects.filter(revision_id=item['id']).exists())
        evidence,_,_=self.rag.retrieve('模拟资料保护范围',semantic=False)
        self.assertEqual(evidence,[])
        self.assertEqual(self.rag.status()['body_han_chars'],0)
    def test_html_original_is_not_executable_in_workspace_origin(self):
        raw='<p>模拟原件</p><script>document.title="模拟脚本"</script>'.encode()
        item=self.rag.repository.create_revision('simulated-source.html',raw,'模拟HTML','SIMULATED-HTML',
            '*','*',{},'模拟正文','simulated',[],[{'heading':'模拟','location':'模拟HTML','content':'模拟正文','metadata':{}}])
        response=self.client.get('/api/original/'+item['id'])
        self.addCleanup(response.close)
        self.assertEqual(response.status_code,200)
        self.assertEqual(response['Content-Type'],'text/plain; charset=utf-8')
        self.assertIn("sandbox",response['Content-Security-Policy'])
    def test_reindex_queue_coalesces_duplicate_requests(self):
        first=self.post('reindex',{});second=self.post('reindex',{})
        self.assertEqual(first.status_code,202);self.assertEqual(first.data['id'],second.data['id'])
    def test_explicit_version_upload_keeps_source_even_when_file_is_renamed(self):
        old=self.add_doc();other=self.rag.ingest('another.txt',b'SIMULATED other source',version='OTHER')
        file=SimpleUploadedFile('renamed-version.txt',b'SIMULATED changed source text')
        result=self.client.post('/api/ingest',{'file':file,'version':'SIMULATED-2','source_id':old['source_id']},format='multipart',**self.headers)
        self.assertEqual(result.status_code,202)
        with patch('backend.knowledge.management.commands.rag_worker.get_rag',return_value=self.rag):call_command('rag_worker',once=True,verbosity=0)
        task=ProcessingTask.objects.get(pk=result.data['id']);self.assertEqual(task.status,'completed')
        new=Revision.objects.get(pk=task.result['id'])
        self.assertEqual(new.source_id,old['source_id']);self.assertNotEqual(new.source_id,other['source_id'])
        self.assertEqual(new.original_filename,'renamed-version.txt');self.assertEqual(new.status,'draft')
        self.assertEqual(Revision.objects.get(pk=old['id']).status,'published')
        detail=self.client.get('/api/document/'+new.id).data
        self.assertEqual(detail['filename'],'renamed-version.txt');self.assertEqual(detail['source_filename'],'simulation.md')
        self.assertEqual(len(self.client.get('/api/document/'+new.id+'/history').data['versions']),2)
        original=self.client.get('/api/original/'+new.id);self.addCleanup(original.close)
        self.assertEqual(b''.join(original.streaming_content),b'SIMULATED changed source text')
    def test_explicit_new_collision_or_missing_target_does_not_enqueue(self):
        self.add_doc()
        for extra in ({'new_source':True},{'source_id':'missing'},{'source_id':'missing','new_source':True}):
            response=self.client.post('/api/ingest',{'file':SimpleUploadedFile('simulation.md',b'SIMULATED'),'version':'2',**extra},format='multipart',**self.headers)
            self.assertEqual(response.status_code,400)
        self.assertEqual(ProcessingTask.objects.count(),0);self.assertEqual(Revision.objects.count(),1)
    def test_pdf_reading_blocks_report_empty_page_without_claiming_full_content(self):
        from pypdf import PdfWriter
        from pypdf.generic import NameObject,DictionaryObject,DecodedStreamObject
        writer=PdfWriter();page=writer.add_blank_page(width=200,height=200)
        font=DictionaryObject({NameObject('/Type'):NameObject('/Font'),NameObject('/Subtype'):NameObject('/Type1'),NameObject('/BaseFont'):NameObject('/Helvetica')})
        page[NameObject('/Resources')]=DictionaryObject({NameObject('/Font'):DictionaryObject({NameObject('/F1'):writer._add_object(font)})})
        stream=DecodedStreamObject();stream.set_data(b'BT /F1 12 Tf 20 150 Td (SIMULATED visible text) Tj ET')
        page[NameObject('/Contents')]=writer._add_object(stream);writer.add_blank_page(width=200,height=200)
        raw=io.BytesIO();writer.write(raw)
        row=self.rag.ingest('simulated-pages.pdf',raw.getvalue(),version='SIMULATED')
        detail=self.client.get('/api/document/'+row['id']).data
        self.assertEqual(detail['coverage']['mode'],'file_text');self.assertFalse(detail['coverage']['completeness_verified'])
        self.assertEqual(detail['coverage']['pdf_pages_total'],2);self.assertEqual(detail['coverage']['empty_pdf_pages'],[2])
        self.assertEqual(len(detail['reading_blocks']),2);self.assertIn('SIMULATED visible text',detail['reading_blocks'][0]['text'])
        self.assertEqual(detail['reading_blocks'][1]['text'],'');self.assertEqual(detail['reading_blocks'][1]['pdf_pages'],[2])
        response=self.client.get('/api/original/'+row['id']);self.addCleanup(response.close)
        self.assertEqual(response['X-Frame-Options'],'DENY')
        self.assertEqual(self.client.get('/api/document/'+row['id']+'/page/0').status_code,400)
        self.assertEqual(self.client.get('/api/document/'+row['id']+'/page/3').status_code,400)
        import shutil
        from django.conf import settings
        if settings.PDF_PREVIEW_RENDERER or shutil.which('pdftoppm'):
            preview=self.client.get('/api/document/'+row['id']+'/page/1');self.addCleanup(preview.close)
            self.assertEqual(preview.status_code,200);image=b''.join(preview.streaming_content)
            self.assertTrue(image.startswith(b'\x89PNG'));self.assertGreater(len(image),100)
            cached=self.client.get('/api/document/'+row['id']+'/page/1');self.addCleanup(cached.close)
            self.assertEqual(b''.join(cached.streaming_content),image)
            self.assertEqual(self.rag.repository.original_path(detail).read_bytes(),raw.getvalue())
    def test_selected_import_is_never_presented_as_full_file(self):
        units=[{'heading':'模拟','location':'PDF第7页 · 模拟[0001]','content':'模拟已选原文','metadata':{'pdf_page':7,'retrieval_status':'withheld','resource_review':{'withheld_reasons':['source_internal_difference_pending_review']}}}]
        row=self.rag.repository.create_revision('simulated-selection.txt',b'SIMULATED raw source','模拟选段','SIMULATED','*','*',{},'模拟已选原文','prepared-units',[],units)
        detail=self.client.get('/api/document/'+row['id']).data
        self.assertEqual(detail['coverage']['mode'],'selected');self.assertIsNone(detail['coverage']['pdf_pages_total'])
        self.assertFalse(detail['coverage']['completeness_verified']);self.assertTrue(detail['reading_blocks'][0]['withheld'])
        self.assertIn('差异',detail['reading_blocks'][0]['withheld_reasons'][0])
    def test_readiness_counts_active_units_and_does_not_reuse_old_index_version(self):
        row=self.add_doc();unit=Unit.objects.get(revision_id=row['id'])
        Unit.objects.create(revision_id=row['id'],id='simulated-held',sequence=1,heading='模拟',location='模拟位置',content='模拟暂停',metadata={'retrieval_status':'withheld'})
        version=self.rag.config['embedding'].get('index_version',self.rag.config['embedding']['model'])
        ProcessingTask.objects.create(kind='reindex',label='模拟旧索引失败',status='failed',payload={'revision_id':row['id'],'index_version':'DIFFERENT-INDEX'})
        detail=self.client.get('/api/document/'+row['id']).data
        self.assertEqual(detail['retrieval_readiness']['state'],'pending');self.assertTrue(detail['retrieval_readiness']['keyword_ready'])
        unit.vector=[1.0,0.0];unit.embed_model=version;unit.save()
        detail=self.client.get('/api/document/'+row['id']).data
        self.assertEqual(detail['retrieval_readiness']['state'],'ready')
        self.assertEqual(detail['retrieval_readiness']['total_chunks'],1);self.assertEqual(detail['retrieval_readiness']['ready_chunks'],1)
    def test_targeted_index_failure_and_retry_have_specific_document_status(self):
        self.assertEqual(self.post('reindex',{'document_id':''}).status_code,400)
        self.assertEqual(self.post('reindex',{'unexpected':True}).status_code,400)
        row=self.add_doc();version=self.rag.config['embedding'].get('index_version',self.rag.config['embedding']['model'])
        ProcessingTask.objects.create(kind='reindex',label='模拟失败',status='failed',error='模拟连接失败',payload={'revision_id':row['id'],'index_version':version})
        detail=self.client.get('/api/document/'+row['id']).data
        self.assertEqual(detail['retrieval_readiness']['state'],'failed')
        first=self.post('reindex',{'document_id':row['id']});second=self.post('reindex',{'document_id':row['id']})
        self.assertEqual(first.status_code,202);self.assertEqual(first.data['id'],second.data['id'])
        self.assertEqual(first.data['revision_id'],row['id'])
        self.assertEqual(self.client.get('/api/document/'+row['id']).data['retrieval_readiness']['state'],'queued')
        with patch('backend.knowledge.management.commands.rag_worker.get_rag',return_value=self.rag):call_command('rag_worker',once=True,verbosity=0)
        self.assertEqual(self.client.get('/api/document/'+row['id']).data['retrieval_readiness']['state'],'ready')
    def test_optional_categories_and_custom_filtered_retrieval(self):
        label = '模拟分类 A'
        created = self.post('categories', {'label': label})
        self.assertEqual(created.status_code, 201)
        tag = created.data['key']
        self.assertEqual(self.post('categories', {'label':'模拟分类 Ａ'}).status_code, 400)
        self.assertEqual(self.post('categories', {'label':'主泵与旋转机械'}).status_code, 400)
        self.assertIn(tag, [item['key'] for item in self.client.get('/api/categories').data])
        row = self.add_doc(domain='valves')
        unit = Unit.objects.get(revision_id=row['id'])
        path = 'document/' + row['id'] + '/categories'
        def hits(domain):
            response = self.post('retrieve', {'question':'模拟测试原文','knowledge_filters':{'domain':domain}})
            self.assertEqual(response.status_code, 200)
            return {item['doc_id'] for item in response.data['evidence']}
        self.assertEqual(hits('valves'), {row['id']})
        self.assertEqual(self.post(path, {'previous':['valves'],'domains':[tag,'valves',tag]}).data['domains'], [tag,'valves'])
        self.assertEqual(self.post(path, {'previous':['valves'],'domains':[]}).status_code, 409)
        self.assertEqual(self.post(path, {'previous':[tag,'valves'],'domains':['cat_'+'f'*32]}).status_code, 400)
        for domain in (tag, 'valves', ''):
            self.assertEqual(hits(domain), {row['id']})
        self.assertEqual(hits('unassigned'), set())
        self.assertEqual(self.post(path, {'previous':[tag,'valves'],'domains':[]}).status_code, 200)
        self.assertEqual(hits('unassigned'), {row['id']})
        self.assertEqual(hits(''), {row['id']})
        self.assertEqual(hits(tag), set())
        self.assertEqual(Unit.objects.get(revision_id=row['id']).id, unit.id)
        self.assertEqual(Revision.objects.count(), 1)
        self.assertEqual(Revision.objects.get(pk=row['id']).status, 'published')
        for name, tags in [('multi',[tag,'rotating']), ('blank',[])]:
            fields = {'file':SimpleUploadedFile(name+'.txt', b'SIMULATED test source'), 'version':'SIM',
                      'metadata':json.dumps({'domains': tags})}
            result = self.client.post('/api/ingest', fields, format='multipart', **self.headers)
            self.assertEqual(result.status_code, 202)
            with patch('backend.knowledge.management.commands.rag_worker.get_rag',return_value=self.rag):
                call_command('rag_worker',once=True,verbosity=0)
            task = ProcessingTask.objects.get(pk=result.data['id'])
            self.assertEqual(task.status, 'completed', task.error)
            meta = Revision.objects.get(pk=task.result['id']).metadata
            self.assertEqual(meta['domains'], tags)
            self.assertEqual(meta['domain'], tags[0] if tags else 'unassigned')

    def test_expired_worker_lease_recovers_a_pending_index_job(self):
        job=ProcessingTask.objects.create(kind='reindex',label='模拟恢复任务',status='running',attempts=1,lease_until=timezone.now()-timedelta(minutes=1))
        with patch('backend.knowledge.management.commands.rag_worker.get_rag',return_value=self.rag):call_command('rag_worker',once=True,verbosity=0)
        job.refresh_from_db();self.assertEqual(job.status,'completed');self.assertEqual(job.attempts,2)
    def test_metadata_correction_creates_draft_and_reuses_only_matching_embedding_input(self):
        original=self.add_doc();self.rag.reindex();before=Revision.objects.get(pk=original['id'])
        result=self.post('document/'+before.id+'/metadata',{'domain':'valves','source_url':'https://example.org/simulated','note':'模拟登记修正'})
        self.assertEqual(result.status_code,200);self.assertEqual(result.data['vectors_reused'],1)
        new=Revision.objects.get(pk=result.data['id']);before.refresh_from_db()
        self.assertEqual(new.source_id,before.source_id);self.assertEqual(new.status,'draft');self.assertEqual(before.status,'published')
        self.assertEqual((new.sha256,new.body,new.processing),(before.sha256,before.body,before.processing))
        self.assertEqual(before.metadata['domain'],'loose_parts');self.assertEqual(new.metadata['domain'],'valves')
        self.assertFalse(new.qualified)
        renamed=self.post('document/'+new.id+'/metadata',{'title':'模拟更正后的题名'})
        self.assertEqual(renamed.status_code,200);self.assertEqual(renamed.data['vectors_reused'],0)
        self.assertIsNone(Unit.objects.get(revision_id=renamed.data['id']).vector)
        count=Revision.objects.count()
        self.assertEqual(self.post('document/'+before.id+'/metadata',{'title':'模拟过期修改'}).status_code,400)
        self.assertEqual(Revision.objects.count(),count)
        current=self.rag.document(renamed.data['id'])
        unchanged=self.post('document/'+current['id']+'/metadata',{'title':current['title']})
        self.assertTrue(unchanged.data['unchanged']);self.assertEqual(Revision.objects.count(),count)
        self.assertEqual(self.post('document/'+current['id']+'/metadata',{'body':'不能通过此接口改正文'}).status_code,400)
    def test_failed_ingest_retries_from_retained_original_without_reentering_metadata(self):
        response=self.client.post('/api/ingest',{'file':SimpleUploadedFile('simulated-retry.txt',b'SIMULATED retry source'),'version':'SIMULATED','new_source':True,'metadata':json.dumps({'domain':'valves','language':'en'})},format='multipart',**self.headers)
        with patch('backend.knowledge.management.commands.rag_worker.get_rag',return_value=self.rag),patch.object(self.rag,'ingest',side_effect=ValueError('模拟瞬时失败')):call_command('rag_worker',once=True,verbosity=0)
        failed=ProcessingTask.objects.get(pk=response.data['id']);self.assertEqual(failed.status,'failed')
        first=self.post('task/'+failed.id+'/retry',{});second=self.post('task/'+failed.id+'/retry',{})
        self.assertEqual(first.status_code,202);self.assertEqual(first.data['id'],second.data['id'])
        retry=ProcessingTask.objects.get(pk=first.data['id']);self.assertEqual(retry.payload,failed.payload);self.assertEqual(retry.retry_of_id,failed.id)
        with patch('backend.knowledge.management.commands.rag_worker.get_rag',return_value=self.rag):call_command('rag_worker',once=True,verbosity=0)
        retry.refresh_from_db();self.assertEqual(retry.status,'completed')
        doc=Revision.objects.get(pk=retry.result['id']);self.assertEqual(doc.status,'draft');self.assertEqual(doc.metadata['domain'],'valves')
        again=self.post('task/'+failed.id+'/retry',{});self.assertEqual(again.data['id'],retry.id);self.assertEqual(ProcessingTask.objects.count(),2)
        parent=self.client.get('/api/task/'+failed.id).data;self.assertEqual(parent['latest_retry']['document_id'],doc.id)
        self.assertEqual(self.post('task/'+retry.id+'/retry',{}).status_code,400)
    def test_retry_rejects_missing_original_and_input_changes(self):
        job=ProcessingTask.objects.create(kind='ingest',status='failed',label='模拟丢失原件',payload={'sha256':'a'*64,'suffix':'.txt'})
        self.assertEqual(self.post('task/'+job.id+'/retry',{}).status_code,400)
        self.assertEqual(self.post('task/'+job.id+'/retry',{'version':'不能改参数'}).status_code,400)
        running=ProcessingTask.objects.create(kind='ingest',status='running',label='模拟处理中')
        self.assertEqual(self.post('task/'+running.id+'/retry',{}).status_code,400)
        self.assertEqual(ProcessingTask.objects.count(),2)
    def test_compare_reports_stored_text_and_metadata_and_rejects_other_source(self):
        old=self.add_doc('模拟旧正文：1.0 mV，不报警。')
        new=self.rag.ingest('simulation.md','模拟新正文：10 MV，报警。'.encode(),version='SIMULATED-2')
        result=self.client.get('/api/document/'+new['id']+'/compare',{'base':old['id'],'page_size':1})
        self.assertEqual(result.status_code,200);self.assertEqual(result.data['summary']['changed'],1)
        self.assertIn('1.0 mV',result.data['rows'][0]['before']['content']);self.assertIn('10 MV',result.data['rows'][0]['after']['content'])
        self.assertIn('version',[item['field'] for item in result.data['metadata_changes']])
        other=self.rag.ingest('other.md',b'SIMULATED other source',version='OTHER')
        self.assertEqual(self.client.get('/api/document/'+new['id']+'/compare',{'base':other['id']}).status_code,400)
    def test_http_document_filter_is_exact_and_rejects_draft(self):
        old=self.add_doc('模拟波动指标。');other=self.rag.ingest('other.md','模拟波动指标。'.encode(),version='OTHER');self.rag.publish(other['id'],acknowledge_warnings=True)
        result=self.post('retrieve',{'question':'模拟波动指标','knowledge_filters':{'document_id':old['id']}})
        self.assertEqual({item['doc_id'] for item in result.data['evidence']},{old['id']})
        draft=self.rag.ingest('draft.md','模拟波动指标。'.encode(),version='DRAFT')
        self.assertFalse(self.post('retrieve',{'question':'模拟波动指标','knowledge_filters':{'document_id':draft['id']}}).data['evidence'])
    def test_twice_interrupted_job_is_failed_explicitly(self):
        job=ProcessingTask.objects.create(kind='reindex',label='模拟失败任务',status='running',attempts=2,lease_until=timezone.now()-timedelta(minutes=1))
        call_command('rag_worker',once=True,verbosity=0)
        job.refresh_from_db();self.assertEqual(job.status,'failed');self.assertIsNotNone(job.finished_at)
