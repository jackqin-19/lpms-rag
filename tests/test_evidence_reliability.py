import json
from pathlib import Path
import unittest
from unittest.mock import patch

from rag_system.models.budget import estimate_tokens
from rag_system.models.client import OpenAIChatClient, ContextBudgetExceeded, ModelClient
from rag_system.models.streaming import Cancellation, GenerationCancelled
from rag_system.retrieval.scope import parse_scope
from rag_system.services.grounding import grounding_issues, strip_unprovided_expansions, normalize_quantified_list
from rag_system.services.reference_review import claim_spans, alignment_hints
from tests.helpers import RagTestCase


class RegisteredReports(RagTestCase):
    def test_budget_can_drop_supplementary_english_passage_but_keeps_named_primary(self):
        self.add_document('# Primary\nSynthetic cooling test observations.\n# Supplement\nSynthetic cooling background.',
                          version='10.1234/fixture',metadata={'language':'en'})
        def generate(question,conditions,facts,evidence):
            if len(evidence)>1:raise ContextBudgetExceeded('Synthetic reply reserve')
            return 'Synthetic answer[E1].',{}
        with patch.object(self.client,'generate',side_effect=generate):
            result=self.rag.ask('10.1234/fixture cooling test observations')
        self.assertEqual(result['mode'],'本地模型生成')
        self.assertEqual(len(result['evidence']),1)
        self.assertTrue(result['evidence'][0]['selection_required'])
        self.assertIn('test observations',result['evidence'][0]['content'])
        self.assertTrue(any(n['code']=='context_reduced' for n in result['notices']))
    def add_bilingual_fixture(self, with_original=True):
        import hashlib
        raw=b'Synthetic source for bilingual unit fixture.'
        source={'id':'LAB-BILINGUAL-2026','code':'LAB-BILINGUAL-2026','original_path':'bilingual.txt',
                'title':'Synthetic bilingual fixture','language':'bilingual','sha256':hashlib.sha256(raw).hexdigest()}
        units=[]
        if with_original:
            units.append({'source_id':source['id'],'content':'Synthetic original evidence about test-only cooling.',
                'parent_id':'shared','entity_type':'literature_paragraph','heading':'Original','location':'Synthetic original'})
        units.append({'source_id':source['id'],'content':'模拟测试冷却的译文辅助。','parent_id':'shared',
                      'entity_type':'translation_auxiliary','heading':'辅助译文','location':'Synthetic translation'})
        doc=self.rag.ingest_prepared(source,units,raw);self.rag.publish(doc['id'],acknowledge_warnings=True)
        return doc

    def test_language_filters_include_bilingual_originals_and_translation_stays_with_original(self):
        wanted=self.add_bilingual_fixture()
        for language in ('en','zh','bilingual'):
            evidence,_,_=self.rag.retrieve('模拟测试冷却',semantic=False,knowledge_filters={'language':language})
            self.assertEqual({e['doc_id'] for e in evidence},{wanted['id']})
            self.assertIn('Synthetic original evidence',evidence[0]['content'])
            self.assertIn('译文辅助',evidence[0]['content'])

    def test_auxiliary_translation_is_not_returned_without_original_or_under_too_small_budget(self):
        self.add_bilingual_fixture(with_original=False)
        self.assertFalse(self.rag.retrieve('模拟测试冷却',semantic=False)[0])
        self.add_bilingual_fixture()
        self.config['retrieval']['max_english_evidence_chars']=25
        evidence,_,_=self.rag.retrieve('模拟测试冷却',semantic=False)
        self.assertFalse(any('译文辅助' in e['content'] for e in evidence))
    def test_report_codes_and_layout_aliases_never_leak_to_another_source(self):
        report = self.add_document('Synthetic cooling inspection evidence.', filename='report.md',
                                   version='LAB-REPORT-2026-001',metadata={'language':'en'})
        self.add_document('Synthetic cooling inspection evidence.',filename='other.md',version='LAB-REPORT-2026-002')
        for label in ('LAB-REPORT-2026-001', 'lab report 2026 001', 'ＬＡＢ－ＲＥＰＯＲＴ－２０２６－００１'):
            evidence,_,stats=self.rag.retrieve(label+' cooling inspection',semantic=False)
            self.assertEqual({e['doc_id'] for e in evidence},{report['id']})
            self.assertEqual(stats['requested_document_ids'],['LAB-REPORT-2026-001'])

    def test_unknown_nrc_version_returns_no_substitute(self):
        self.add_document('Synthetic cooling inspection evidence.',version='NRC-RIS-26-001')
        result=self.rag.ask('NRC RIS 26-999 cooling inspection',generate=False)
        self.assertFalse(result['evidence'])
        self.assertEqual(result['stats']['missing_document_ids'],['NRC-RIS-26-999'])

    def test_label_prefix_and_title_topic_are_not_source_selectors(self):
        aliases={'LAB-REPORT-2026-001':'LAB-REPORT-2026-001'}
        self.assertFalse(parse_scope('LAB-REPORT-2026-0012 cooling',registered=aliases).documents)
        scope=parse_scope('LAB-REPORT-2026-001 cooling',registered=aliases)
        self.assertEqual(scope.ranking_question,'cooling')

    def test_chinese_question_can_recall_a_named_english_report_below_monolingual_cutoff(self):
        wanted=self.add_document('Synthetic English cooling evidence.',version='LAB-REPORT-2026-001',metadata={'language':'en'})
        rows=self.rag.repository.published_units()
        self.rag.repository.save_vectors(rows,[[.45,.893] for _ in rows],self.config['embedding']['model'])
        with patch.object(self.client,'embed',side_effect=lambda texts:[[1,0] for _ in texts]) as embed:
            evidence,_,_=self.rag.retrieve('LAB-REPORT-2026-001 对冷却问题有什么说明？')
        self.assertEqual({e['doc_id'] for e in evidence},{wanted['id']})
        self.assertIn('LAB-REPORT-2026-001',embed.call_args.args[0][0])


class ReviewChecks(RagTestCase):
    def evidence(self):
        self.add_document('Synthetic monitoring evidence. The abbreviation ABC is not expanded.',metadata={'language':'en'})
        return self.rag.retrieve('monitoring evidence',semantic=False)[0]

    def test_bilingual_payload_preserves_original_and_omits_redundant_locations_and_empty_gaps(self):
        self.add_document('Synthetic original bilingual evidence.',metadata={'language':'bilingual'})
        evidence=self.rag.retrieve('Synthetic original bilingual evidence',semantic=False)[0]
        evidence[0]['location']='模拟冗长定位'*1000
        evidence[0]['unit_metadata']['parent_id']='synthetic-parent'
        response={'choices':[{'message':{'content':'Synthetic answer[E1].'},'finish_reason':'stop'}]}
        with patch.object(OpenAIChatClient,'_complete',return_value=response) as complete:
            OpenAIChatClient(self.config).generate('Synthetic question',{}, {},evidence,retrieval_stats={'missing_document_ids':[]})
        data=json.loads(complete.call_args.args[0]['messages'][-1]['content'])
        self.assertEqual(data['evidence'][0]['location'],'synthetic-parent')
        self.assertEqual(data['evidence'][0]['original_text'],evidence[0]['content'])
        self.assertEqual(data['retrieval_coverage'],{})

    def test_combined_citations_keep_source_identity_and_unknown_ids_are_still_rejected(self):
        evidence=self.evidence();evidence.append({**evidence[0],'citation':'E2'})
        response={'choices':[{'message':{'content':'Synthetic answer[E1,E2].'},'finish_reason':'stop'}]}
        with patch.object(OpenAIChatClient,'_complete',return_value=response):
            answer,_=OpenAIChatClient(self.config).generate('Synthetic question',{}, {},evidence)
        self.assertEqual(answer,'Synthetic answer[E1][E2].')
        response['choices'][0]['message']['content']='Synthetic answer[E1,E99].'
        with patch.object(OpenAIChatClient,'_complete',return_value=response):
            with self.assertRaisesRegex(RuntimeError,'有效引用'):
                OpenAIChatClient(self.config).generate('Synthetic question',{}, {},evidence)

    def test_invalid_citation_repairs_once_against_same_evidence_without_second_stream(self):
        evidence=self.evidence();calls=[];shown=[]
        def complete(payload,on_delta=None,cancel=None):
            calls.append((payload,on_delta))
            text='Bad reference[E99].' if len(calls)==1 else 'Synthetic monitoring evidence[E1].'
            if on_delta:on_delta(text)
            return {'choices':[{'message':{'content':text},'finish_reason':'stop'}],'usage':{}}
        with patch.object(OpenAIChatClient,'_complete',side_effect=complete):
            answer,usage=OpenAIChatClient(self.config).generate('Synthetic question',{}, {},evidence,on_delta=shown.append)
        self.assertEqual(len(calls),2)
        self.assertIsNone(calls[1][1])
        self.assertEqual(answer,'Synthetic monitoring evidence[E1].')
        first=json.loads(calls[0][0]['messages'][-1]['content'])
        second=json.loads(calls[1][0]['messages'][-1]['content'])
        self.assertEqual(first['evidence'],second['evidence'])
        self.assertEqual(first['question'],second['question'])
        self.assertEqual(list(first)[-1],'question')
        self.assertTrue(usage['answer_repair']['completed'])

    def test_failed_repair_is_bounded_and_cancellation_is_not_retried(self):
        evidence=self.evidence()
        invalid={'choices':[{'message':{'content':'Bad reference[E99].'},'finish_reason':'stop'}]}
        with patch.object(OpenAIChatClient,'_complete',return_value=invalid) as complete:
            with self.assertRaisesRegex(RuntimeError,'有效引用'):
                OpenAIChatClient(self.config).generate('Synthetic question',{}, {},evidence)
        self.assertEqual(complete.call_count,2)
        with patch.object(OpenAIChatClient,'_complete',side_effect=GenerationCancelled()) as complete:
            with self.assertRaises(GenerationCancelled):
                OpenAIChatClient(self.config).generate('Synthetic question',{}, {},evidence,cancel=Cancellation())
        self.assertEqual(complete.call_count,1)

    def test_truncated_final_never_becomes_an_accepted_answer(self):
        response={'choices':[{'message':{'content':'Synthetic answer[E1].'},'finish_reason':'length'}]}
        with patch.object(OpenAIChatClient,'_complete',return_value=response) as complete:
            with self.assertRaisesRegex(RuntimeError,'长度上限'):
                OpenAIChatClient(self.config).generate('Synthetic question',{}, {},self.evidence())
        self.assertEqual(complete.call_count,2)

    def test_unprovided_acronym_expansion_is_rejected(self):
        evidence=[{'citation':'E1','content':'Synthetic monitoring excludes ABCs.'}]
        self.assertTrue(grounding_issues('It excludes ABCs (Invented Technical Name)[E1].',evidence))
        self.assertFalse(grounding_issues('It excludes ABCs[E1].',evidence))
        evidence[0]['content']+=' ABCs (Actual Technical Name).'
        self.assertFalse(grounding_issues('ABCs (Actual Technical Name)[E1].',evidence))

    def test_expansion_removal_preserves_unknown_label_and_actual_definitions(self):
        evidence=[{'citation':'E1','content':'Synthetic text excludes ABCs.'}]
        self.assertEqual(strip_unprovided_expansions('机型为ABCs（虚构的中文全称）[E1]。',evidence),'机型为ABCs[E1]。')
        evidence[0]['content']+=' ABCs (Actual Technical Name).'
        answer='ABCs (Actual Technical Name)[E1].'
        self.assertEqual(strip_unprovided_expansions(answer,evidence),answer)

    def test_hyphenated_labels_are_not_mistaken_for_new_limits(self):
        evidence=[{'citation':'E1','content':'No further action is necessary.'}]
        self.assertFalse(grounding_issues('Closure of GSI-23 is discussed[E1].',evidence))
        self.assertFalse(grounding_issues('该文件关闭GSI-23议题[E1]。',evidence))
        self.assertTrue(grounding_issues('The new limit is 23 mA[E1].',evidence))
        self.assertTrue(grounding_issues('校验数值为X-9.5[E1]。',evidence))

    def test_budget_allows_english_evidence_but_still_rejects_oversized_input(self):
        self.assertLess(estimate_tokens('Synthetic English monitoring evidence. '*60),len('Synthetic English monitoring evidence. '*60))
        self.assertGreaterEqual(estimate_tokens('核电监测'*1000),8000)
        with patch.object(OpenAIChatClient,'_complete') as complete:
            with self.assertRaises(ContextBudgetExceeded):
                OpenAIChatClient(self.config).generate('核电监测'*3000,{}, {},self.evidence())
        complete.assert_not_called()

    def test_tight_repair_budget_keeps_original_and_uses_base_model_options(self):
        self.config['llm']['context_window']=1800
        client=OpenAIChatClient(self.config)
        response={'choices':[{'message':{'content':'Synthetic answer[E1].'},'finish_reason':'stop'}]}
        with patch.object(client,'_complete',return_value=response) as complete:
            evidence=self.evidence()
            client._generate_once('Synthetic question',{}, {},evidence)
            client._generate_once('Synthetic question',{}, {},evidence,repair_note='Synthetic repair')
        self.assertEqual(complete.call_count,2)
        payload=complete.call_args.args[0]
        self.assertEqual(payload['reasoning_effort'],self.config['llm']['extra_body']['reasoning_effort'])
        self.assertEqual(json.loads(payload['messages'][-1]['content'])['evidence'][0]['original_text'],evidence[0]['content'])

    def test_repair_inference_options_do_not_change_chat_or_normal_knowledge_answer(self):
        self.config['llm']['extra_body']={'reasoning_effort':'none'}
        self.config['llm']['repair_extra_body']={'reasoning_effort':'low'}
        self.config['llm']['repair_max_tokens']=1536
        client=OpenAIChatClient(self.config)
        valid={'choices':[{'message':{'content':'Synthetic answer[E1].'},'finish_reason':'stop'}]}
        with patch.object(client,'_complete',return_value=valid) as complete:
            client.generate_chat('Synthetic question',{}, {})
            chat=complete.call_args.args[0]
            client.generate('Synthetic question',{}, {},self.evidence())
            knowledge=complete.call_args.args[0]
        self.assertEqual(chat['reasoning_effort'],'none')
        self.assertEqual(knowledge['reasoning_effort'],'none')
        invalid={'choices':[{'message':{'content':'Invalid reference[E99].'},'finish_reason':'stop'}]}
        with patch.object(client,'_complete',side_effect=[invalid,valid]) as complete:
            client.generate('Synthetic question',{}, {},self.evidence())
        self.assertEqual(complete.call_args_list[0].args[0]['reasoning_effort'],'none')
        self.assertEqual(complete.call_args_list[1].args[0]['reasoning_effort'],'low')
        self.assertLessEqual(complete.call_args_list[1].args[0]['max_tokens'],1536)

    def test_bold_acronym_expansion_is_removed_without_losing_label(self):
        evidence=[{'citation':'E1','content':'Synthetic text excludes ABCs.'}]
        self.assertEqual(strip_unprovided_expansions('Includes **ABCs** (Invented Name)[E1].',evidence),'Includes ABCs[E1].')
        self.assertTrue(grounding_issues('The closure eliminates the need to perform further coping analyses[E1].',
                        [{'citation':'E1','content':'No further action is necessary regarding coping analyses.'}]))

    def test_similarity_check_only_proposes_a_candidate_and_never_changes_text(self):
        answer='Synthetic fact[E1].'
        evidence=[{'citation':'E1','doc_id':'a'},{'citation':'E2','doc_id':'a'}]
        hints=alignment_hints(answer,evidence,claim_spans(answer),[[1,0],[0,1],[1,0]])
        self.assertEqual(hints[0]['candidate_reference'],'E2')
        self.assertEqual(answer,'Synthetic fact[E1].')
        self.assertFalse(alignment_hints(answer,evidence,claim_spans(answer),[[1,0],[1,0],[1,0]]))

    def test_similarity_flag_never_rewrites_answer_or_calls_model_again(self):
        client=ModelClient(self.config)
        evidence=[{'citation':'E1','doc_id':'a','content':'First synthetic source.'},
                  {'citation':'E2','doc_id':'a','content':'Second synthetic source.'}]
        with patch.object(client.chat,'generate_with_knowledge',return_value=('Synthetic fact[E1].',{})) as generate, \
             patch.object(client,'embed',return_value=[[1,0],[0,1],[1,0]]):
            answer,usage=client.generate_with_knowledge('Synthetic question',{}, {},evidence,{})
        self.assertEqual(answer,'Synthetic fact[E1].')
        self.assertEqual(generate.call_count,1)
        self.assertEqual(usage['reference_alignment']['status'],'needs_review')
        self.assertFalse(usage['reference_alignment']['semantic_support_proven'])

    def test_known_scope_errors_are_checked_against_their_actual_citation(self):
        evidence=[{'citation':'E1','content':'No further action is necessary regarding coping analyses.'},
                  {'citation':'E2','content':'N-16 is not reliable at low power.'},
                  {'citation':'E3','content':'Once the reactor trips, N-16 quickly decays away.'}]
        self.assertTrue(grounding_issues('针对这类情况的分析不再需要[E1]。',evidence))
        self.assertFalse(grounding_issues('相关分析不需进一步行动[E1]。',evidence))
        self.assertTrue(grounding_issues('N-16迅速衰减[E2]。',evidence))
        self.assertFalse(grounding_issues('N-16迅速衰减[E3]。',evidence))
        self.assertTrue(grounding_issues('这说明密封风险已经得到处理[E1]。',evidence))
        self.assertFalse(grounding_issues('不能说明密封风险已经得到处理[E1]。',evidence))
        self.assertFalse(grounding_issues('该文件并未表示不再需要机组风险分析[E1]。',evidence))
        self.assertFalse(grounding_issues('The closure does not eliminate the need to perform further analyses[E1].',evidence))

    def test_named_source_refusal_retries_once_with_same_originals_and_no_second_stream(self):
        from rag_system.models.client import REFUSAL
        client=OpenAIChatClient(self.config);evidence=self.evidence()
        first={'choices':[{'message':{'content':REFUSAL},'finish_reason':'stop'}]}
        second={'choices':[{'message':{'content':'Synthetic answer[E1].'},'finish_reason':'stop'}]}
        with patch.object(client,'_complete',side_effect=[first,second]) as complete:
            answer,usage=client.generate_with_knowledge('Synthetic question',{}, {},evidence,{'requested_document_ids':['LAB-2026-001']},on_delta=lambda text:None)
        self.assertEqual(answer,'Synthetic answer[E1].')
        self.assertEqual(complete.call_count,2)
        self.assertIsNone(complete.call_args.args[1])
        self.assertTrue(usage['named_source_retry']['used'])
        with patch.object(client,'_complete',return_value=first) as complete:
            client.generate_with_knowledge('Synthetic question',{}, {},evidence,
                {'requested_document_ids':['LAB-2026-001'],'missing_source_locators':['missing']})
        self.assertEqual(complete.call_count,2)

    def test_embedding_failure_is_visible_and_does_not_invent_a_repair(self):
        client=ModelClient(self.config)
        evidence=[{'citation':'E1','doc_id':'a','content':'First source.'},{'citation':'E2','doc_id':'a','content':'Second source.'}]
        with patch.object(client.chat,'generate_with_knowledge',return_value=('Synthetic fact[E1].',{})) as generate, \
             patch.object(client,'embed',side_effect=RuntimeError('Synthetic failure')):
            answer,usage=client.generate_with_knowledge('Synthetic question',{}, {},evidence,{})
        self.assertEqual(generate.call_count,1)
        self.assertEqual(usage['reference_alignment']['status'],'unavailable')

    def test_unprovided_patent_identifier_is_rejected_without_rewriting(self):
        evidence=[{'citation':'E1','version':'CN123456789B','content':'Synthetic monitoring statement.'}]
        self.assertTrue(grounding_issues('CN12345678B describes monitoring[E1].',evidence))
        self.assertFalse(grounding_issues('CN123456789B describes monitoring[E1].',evidence))

    def test_focused_repair_preserves_explicit_clauses_and_comparison_sources(self):
        client=OpenAIChatClient(self.config)
        ev=self.evidence()
        extra={**ev[0],'citation':'E2','selection_required':True}
        invalid={'choices':[{'message':{'content':'Unsupported reference[E99].'},'finish_reason':'stop'}]}
        valid={'choices':[{'message':{'content':'Synthetic answer[E1].'},'finish_reason':'stop'}]}
        with patch.object(client,'_complete',side_effect=[invalid,valid]) as complete:
            _,usage=client.generate('Synthetic question',{}, {},ev+[extra])
        self.assertEqual(usage['generation_evidence_citations'],['E1','E2'])
        payload=json.loads(complete.call_args.args[0]['messages'][-1]['content'])
        self.assertEqual(len(payload['evidence']),2)

    def test_distinct_monitoring_conditions_are_not_merged(self):
        evidence=[{'citation':'E1','content':'N-16 monitoring is not considered reliable at low power. Indications may be questionable since they are calibrated for a specific mix.'}]
        self.assertTrue(grounding_issues('N-16在低功率或停堆后不可靠，因为低功率水平不足[E1]。',evidence))
        self.assertTrue(grounding_issues('这导致校准失效[E1]。',evidence))
        self.assertFalse(grounding_issues('N-16在低功率时不可靠[E1]。',evidence))

    def test_shared_predicate_is_used_for_first_source_in_comparison(self):
        self.add_document('# 模拟标题\n模型训练说明。\n# 模拟类别\n触发信号类别包括模拟信号甲、模拟信号乙两类。',
                          version='CN123456789A',title='模拟软件测试资料')
        evidence,_,stats=self.rag.retrieve('CN123456789A和CN999999999A的触发信号类别有哪些区别？',semantic=False)
        self.assertTrue(evidence)
        self.assertIn('模拟信号甲',evidence[0]['content'])
        self.assertEqual(stats['missing_document_ids'],['CN999999999A'])

    def test_partial_source_instructions_keep_original_question_and_missing_version(self):
        client=OpenAIChatClient(self.config)
        valid={'choices':[{'message':{'content':'Synthetic answer[E1].'},'finish_reason':'stop'}]}
        with patch.object(client,'_complete',return_value=valid) as complete:
            client.generate_with_knowledge('Original synthetic comparison?',{}, {},self.evidence(),
                {'requested_document_ids':['LAB-2026-001','LAB-2026-002'],'missing_document_ids':['LAB-2026-002']})
        messages=complete.call_args.args[0]['messages']
        self.assertIn('本轮有部分指定资料未获取',messages[0]['content'])
        data=json.loads(messages[-1]['content'])
        self.assertEqual(data['question'],'Original synthetic comparison?')
        self.assertEqual(data['retrieval_coverage']['missing_document_ids'],['LAB-2026-002'])

    def test_comparison_keeps_time_limit_of_valve_sticking_condition(self):
        evidence=[{'citation':'E1','content':'在第一时间阈值内，力矩达到阈值且阀位参数为零。'}]
        self.assertTrue(grounding_issues('卡滞判断依据力矩达到阈值且阀位参数为零[E1]。',evidence,'比较两种系统的卡滞判断依据。'))
        self.assertFalse(grounding_issues('卡滞判断要求在第一时间阈值内，力矩达到阈值且阀位参数为零[E1]。',evidence,'比较卡滞判断依据。'))

    def test_answer_model_change_keeps_existing_vectors_and_published_sources(self):
        import copy
        from rag_system.application import Rag
        self.add_document('Synthetic monitoring interval is 17 days.',version='TEST-2026-001')
        self.rag.reindex()
        before=[(r['id'],r['vector'],r['embed_model']) for r in self.rag.repository.published_units()]
        changed=copy.deepcopy(self.config);changed['llm']['model']='synthetic-replacement-model'
        replacement=Rag(changed,database=Path(self.temp.name)/'knowledge.db',client=self.client)
        after=[(r['id'],r['vector'],r['embed_model']) for r in replacement.repository.published_units()]
        self.assertEqual(before,after)
        self.assertEqual(replacement.config['embedding'],self.config['embedding'])

    def test_partial_answer_replaces_standalone_total_refusal_with_exact_source_gap(self):
        from rag_system.models.client import REFUSAL
        self.add_document('模拟软件资料：监测依据为模拟输入。',version='CN123456789A')
        with patch.object(self.client,'generate',return_value=('Synthetic fact[E1].\n'+REFUSAL,{})):
            result=self.rag.ask('CN123456789A和CN999999999A的监测依据是什么？')
        self.assertIn('Synthetic fact[E1]',result['answer'])
        self.assertNotIn(REFUSAL,result['answer'])
        self.assertIn('CN999999999A',result['answer'])
        self.assertEqual(result['validation']['source_coverage'],'partial')

    def test_optional_source_enumeration_keeps_at_least_one_qualifier(self):
        evidence=[{'citation':'E1','content':'模拟输入包括模拟甲、模拟乙以及模拟丙中的至少一项。'}]
        self.assertTrue(grounding_issues('输入包括模拟甲、模拟乙以及模拟丙[E1]。',evidence))
        self.assertFalse(grounding_issues('输入包括模拟甲、模拟乙以及模拟丙中的至少一项[E1]。',evidence))

    def test_literal_optional_list_restores_only_its_own_source_qualifier(self):
        evidence=[{'citation':'E1','content':'模拟输入包括模拟甲、模拟乙以及模拟丙中的至少一项。模拟无关说明。'}]
        answer='模拟甲[E1]\n模拟乙[E1]\n模拟丙[E1]'
        self.assertIn('以下信息中的至少一项',normalize_quantified_list(answer,evidence))
        self.assertFalse(grounding_issues(normalize_quantified_list(answer,evidence),evidence))
        unrelated='模拟甲[E1]\n模拟无关说明[E1]'
        self.assertEqual(normalize_quantified_list(unrelated,evidence),unrelated)
        subset='模拟甲[E1]\n模拟乙[E1]'
        self.assertEqual(normalize_quantified_list(subset,evidence),subset)
