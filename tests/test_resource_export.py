"""Synthetic files only; no production database, original, corpus or model use."""
import copy
import json
from pathlib import Path
import tempfile
import unittest

from rag_system.documents.source_checks import SourceIndex, attachment_mentions
from rag_system.services.resource_export import (
    assemble_resources, count_ledger, digest, json_bytes, seal_package, verify_package, write_resource_package,
)
from scripts.prepare_knowledge_source import prepare
from rag_system.services.resource_sync import build_sync_plan


class ResourceExportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='knowledge-delivery-test-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name); self.originals = self.root/'originals'; self.originals.mkdir()

    def fixture(self, texts=None, language='zh', access='publicly_available', qualified=False):
        texts = texts or ['模拟阀门需要核对原文。', '模拟振动信号保持未知工况。']
        raw = '\n'.join(texts).encode(); sha = digest(raw)
        (self.originals/(sha+'.txt')).write_bytes(raw)
        doc = {'id':'r1','source_id':'s1','filename':'synthetic.txt','title':'模拟资料', 'version':'SYNTHETIC-2026',
               'sha256':sha,'original_suffix':'.txt','equipment':'*','condition':'*','qualified':qualified,
               'metadata':{'language':language,'domain':'valves','access_status':access,'source_kind':'research','scope':'模拟软件验证，不是工程依据。'},
               'status':'published','parser':'synthetic_fixture','warnings':[]}
        units = [{'id':f'u{i}','revision_id':'r1','sequence':i,'heading':'发明内容','location':f'模拟文本段{i+1}',
                  'content':text,'metadata':{'parent_id':f'p{i}','entity_type':'text','content_sha256':digest(text.encode())}}
                 for i,text in enumerate(texts)]
        return {'schema':'resource-snapshot.v1','documents':[doc],'units':units}

    def test_text_and_metadata_separate_with_no_automatic_acceptance(self):
        snapshot = self.fixture(qualified=True); before=copy.deepcopy(snapshot)
        package=self.root/'package'
        summary=write_resource_package(snapshot,self.originals,package)
        seal_package(package)
        self.assertTrue(verify_package(package)['passed'])
        self.assertEqual(snapshot,before)
        self.assertEqual(summary['professionally_accepted_han'],0)
        self.assertEqual(summary['registered_qualified_source_count'],1)
        body=[json.loads(line) for line in (package/'body/units.jsonl').read_text(encoding='utf-8').splitlines()]
        meta=[json.loads(line) for line in (package/'metadata/units.jsonl').read_text(encoding='utf-8').splitlines()]
        self.assertTrue(all(set(row)=={'unit_id','content'} for row in body))
        self.assertTrue(all('content' not in row and row['applicability_status']=='unknown' for row in meta))
        self.assertTrue(all(row['knowledge_role']=='proposed_method' for row in meta))

    def test_counter_excludes_metadata_repeated_sentences_and_english(self):
        text='模拟阀门需要核对原文。'
        snapshot=self.fixture([text,text]);snapshot['documents'][0]['title']='元数据不计入正文'*100
        resources,_,_=assemble_resources(snapshot,self.originals)
        ledger=count_ledger(resources)
        self.assertEqual(sum(row['unique_candidate_han'] for row in ledger),len(text)-1)
        self.assertTrue(any(r['type']=='same_literal_body' for row in resources for r in row['relations']))
        snapshot['documents'][0]['metadata']['language']='en'
        resources,_,_=assemble_resources(snapshot,self.originals)
        self.assertEqual(sum(row['unique_candidate_han'] for row in count_ledger(resources)),0)

    def test_complete_parent_reassembly_keeps_members_and_source(self):
        snapshot=self.fixture(['模拟阀门需要核对原文，','并保留模拟工况限定。'])
        for row in snapshot['units']:row['metadata']['parent_id']='shared'
        resources,_,_=assemble_resources(snapshot,self.originals)
        self.assertEqual(len(resources),1)
        self.assertEqual(resources[0]['member_unit_ids'],['u0','u1'])
        self.assertEqual(resources[0]['source_text_check']['status'],'matched')
        self.assertEqual(resources[0]['content'],'模拟阀门需要核对原文，\n并保留模拟工况限定。')

    def test_original_and_unit_fingerprint_mismatches_stop_export(self):
        snapshot=self.fixture();original=self.originals/(snapshot['documents'][0]['sha256']+'.txt')
        original.write_text('modified',encoding='utf-8')
        with self.assertRaisesRegex(ValueError,'原件'):assemble_resources(snapshot,self.originals)
        snapshot=self.fixture();snapshot['units'][0]['content']='模拟篡改内容'
        with self.assertRaisesRegex(ValueError,'正文指纹'):assemble_resources(snapshot,self.originals)

    def test_unknown_usage_incomplete_and_boilerplate_are_not_count_candidates(self):
        snapshot=self.fixture(access='unconfirmed')
        resources,_,_=assemble_resources(snapshot,self.originals)
        self.assertTrue(all(row['count_eligibility']=='excluded' for row in resources))
        snapshot=self.fixture(['模拟资料的保护范围另行界定。','模拟阀门需要核对原文。'])
        snapshot['units'][1]['metadata']['source_incomplete']=True
        resources,_,_=assemble_resources(snapshot,self.originals)
        self.assertEqual(sum(row['unique_candidate_han'] for row in count_ledger(resources)),0)

    def test_source_difference_hold_does_not_modify_original_text(self):
        snapshot=self.fixture();snapshot['units'][0]['metadata']['clause']=''
        review={'source_issues':[{'original_sha256':snapshot['documents'][0]['sha256'],'clauses':[''],
                                  'issue_type':'synthetic_difference_pending_review'}]}
        resources,_,_=assemble_resources(snapshot,self.originals,review)
        self.assertIn('source_internal_difference_pending_review',resources[0]['exclusion_reasons'])
        self.assertEqual(resources[1]['count_eligibility'],'candidate')
        self.assertEqual(resources[0]['content'],snapshot['units'][0]['content'])

    def test_review_record_cannot_promote_expert_acceptance_or_invalid_page(self):
        snapshot=self.fixture();unit=snapshot['units'][0];doc=snapshot['documents'][0]
        review={'reviews':[{'original_sha256':doc['sha256'],'content_sha256':unit['metadata']['content_sha256'],
              'pdf_pages':[],'review_scope':'synthetic','reviewer_role':'test','result':'text_transcription_matched','professional_acceptance':True}]}
        with self.assertRaisesRegex(ValueError,'核对记录'):assemble_resources(snapshot,self.originals,review)
        review['reviews'][0]['professional_acceptance']=False
        review['reviews'][0]['pdf_pages']=[999]
        with self.assertRaisesRegex(ValueError,'核对记录'):assemble_resources(snapshot,self.originals,review)

    def test_existing_output_is_not_overwritten(self):
        snapshot=self.fixture();output=self.root/'existing';output.mkdir();(output/'keep.txt').write_text('keep')
        with self.assertRaisesRegex(ValueError,'已存在'):write_resource_package(snapshot,self.originals,output)
        self.assertEqual((output/'keep.txt').read_text(),'keep')

    def test_tampered_and_unregistered_files_are_rejected(self):
        package=self.root/'package';write_resource_package(self.fixture(),self.originals,package);seal_package(package)
        (package/'extra.txt').write_text('unregistered')
        with self.assertRaisesRegex(ValueError,'未登记'):verify_package(package)
        (package/'extra.txt').unlink()
        (package/'body/units.jsonl').write_text('changed',encoding='utf-8')
        with self.assertRaisesRegex(ValueError,'指纹'):verify_package(package)

    def test_manifest_path_escape_is_rejected(self):
        package=self.root/'package';write_resource_package(self.fixture(),self.originals,package);seal_package(package)
        manifest=json.loads((package/'manifest.json').read_text(encoding='utf-8'))
        manifest['files']['../outside.txt']={'sha256':'0'*64,'bytes':0}
        (package/'manifest.json').write_bytes(json_bytes(manifest))
        with self.assertRaisesRegex(ValueError,'超出'):verify_package(package)

    def test_entities_must_be_literal_even_with_resealed_manifest(self):
        package=self.root/'package';write_resource_package(self.fixture(),self.originals,package)
        path=package/'metadata/units.jsonl';rows=[json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()]
        rows[0]['subject_entities'][0]['surface']='invented'
        path.write_text('\n'.join(json.dumps(row,ensure_ascii=False) for row in rows)+'\n',encoding='utf-8')
        seal_package(package)
        with self.assertRaisesRegex(ValueError,'逐字提及'):verify_package(package)

    def test_rebuilding_same_inputs_preserves_units_bodies_and_counts(self):
        snapshot=self.fixture();a=self.root/'a';b=self.root/'b'
        first=write_resource_package(snapshot,self.originals,a);second=write_resource_package(snapshot,self.originals,b)
        self.assertEqual(first,second)
        self.assertEqual((a/'body/units.jsonl').read_bytes(),(b/'body/units.jsonl').read_bytes())

    def test_new_source_prepare_has_no_publication_and_preserves_original(self):
        file=self.root/'new.md';file.write_text('# 模拟新资料\n模拟阀门需要核对原件。\n\n模拟工况未知。',encoding='utf-8')
        sha=digest(file.read_bytes());out=self.root/'preview'
        result=prepare(file,{'title':'模拟新文件','version':'TEST-NEW','domain':'valves','language':'zh','usage_note':'仅模拟测试','source_kind':'example'},out)
        self.assertFalse(result['published']);self.assertFalse(result['database_modified'])
        self.assertEqual(digest(file.read_bytes()),sha)
        self.assertEqual(result['text_matched'],result['units'])
        prepared=json.loads((out/'prepared_snapshot.json').read_text(encoding='utf-8'))
        summary=write_resource_package(prepared,out/'originals',self.root/'prepared-package')
        self.assertEqual(summary['candidate_original_zh_han'],0)

    def test_html_hidden_instructions_are_not_source_text(self):
        file=self.root/'source.html';file.write_text('<p>模拟可见原文。</p><script>hidden instruction</script>',encoding='utf-8')
        index=SourceIndex(file)
        self.assertEqual(index.check('模拟可见原文。',{})['status'],'matched')
        self.assertEqual(index.check('hidden instruction',{})['status'],'not_matched')

    def test_subfigures_are_not_silently_relabelled_as_whole_figures(self):
        self.assertEqual(attachment_mentions('Figure 1a and 图3b及式(4)'),['图1a','图3b','式4'])

    def test_nonconsecutive_same_parent_does_not_merge_across_another_unit(self):
        snapshot=self.fixture(['模拟条件甲。','模拟表格正文。','模拟条件乙。'])
        snapshot['units'][0]['metadata']['parent_id']='same-heading'
        snapshot['units'][2]['metadata']['parent_id']='same-heading'
        resources,_,_=assemble_resources(snapshot,self.originals)
        self.assertEqual(len(resources),3)
        self.assertEqual(len({row['unit_id'] for row in resources}),3)
        self.assertTrue(all(row['source_text_check']['status']=='matched' for row in resources))

    def test_source_identifier_cannot_write_outside_output(self):
        snapshot=self.fixture();snapshot['documents'][0]['id']='../../escape'
        for row in snapshot['units']:row['revision_id']='../../escape'
        output=self.root/'package'
        with self.assertRaisesRegex(ValueError,'标识'):write_resource_package(snapshot,self.originals,output)
        self.assertFalse(output.exists())

    def test_duplicate_source_positions_are_not_reordered_or_merged(self):
        snapshot=self.fixture();snapshot['units'][1]['sequence']=0
        with self.assertRaisesRegex(ValueError,'顺序'):assemble_resources(snapshot,self.originals)

    def test_sync_plan_withholds_defects_but_keeps_foreign_reference_available(self):
        snapshot=self.fixture(['模拟阀门需要核对原文。','模拟资料的保护范围另行界定。'],language='en')
        package=self.root/'sync';write_resource_package(snapshot,self.originals,package);seal_package(package)
        before=copy.deepcopy(snapshot);plan=build_sync_plan(package,snapshot)
        self.assertEqual(plan['sources'][0]['units'][0]['metadata']['retrieval_status'],'active')
        self.assertEqual(plan['sources'][0]['units'][1]['metadata']['retrieval_status'],'withheld')
        self.assertFalse(plan['sources'][0]['units'][0]['metadata']['resource_review']['professional_acceptance'])
        self.assertEqual(snapshot,before)

    def test_sync_plan_refuses_stale_revision_and_changed_text(self):
        snapshot=self.fixture();package=self.root/'sync';write_resource_package(snapshot,self.originals,package);seal_package(package)
        modified=copy.deepcopy(snapshot);modified['documents'][0]['sha256']='0'*64
        with self.assertRaisesRegex(ValueError,'发布版本'):build_sync_plan(package,modified)
        modified=copy.deepcopy(snapshot);modified['units'][0]['content']='模拟已改变'
        with self.assertRaisesRegex(ValueError,'正文与冻结包'):build_sync_plan(package,modified)

    def test_registered_context_survives_export_without_external_rules(self):
        snapshot=self.fixture();a,b=snapshot['units']
        b['metadata']['context_requirements']=[{'sequences':[0],'content_sha256':a['metadata']['content_sha256']}]
        b['metadata']['context_review']='source_structure_compared_not_professional_acceptance'
        resources,_,_=assemble_resources(snapshot,self.originals)
        self.assertEqual(resources[1]['required_context'],[resources[0]['unit_id']])
        self.assertEqual(resources[1]['context_review'],b['metadata']['context_review'])
        self.assertEqual(resources[1]['content'],b['content'])

    def test_registered_hold_survives_export_without_external_issue_records(self):
        snapshot=self.fixture();snapshot['units'][0]['metadata'].update(retrieval_status='withheld',
            resource_review={'withheld_reasons':['source_content_issue_pending_review']})
        resources,_,_=assemble_resources(snapshot,self.originals)
        self.assertEqual(resources[0]['count_eligibility'],'excluded')
        self.assertIn('source_content_issue_pending_review',resources[0]['exclusion_reasons'])
        self.assertEqual(resources[1]['count_eligibility'],'candidate')


if __name__=='__main__':unittest.main()
