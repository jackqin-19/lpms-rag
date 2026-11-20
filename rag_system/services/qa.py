"""Keep retrieval, generation and verification states distinct."""
import time

from rag_system.models.client import ContextBudgetExceeded
from rag_system.retrieval.context import build_context
import re
from contextlib import contextmanager
from rag_system.models.client import REFUSAL
from rag_system.models.streaming import GenerationCancelled


@contextmanager
def inference_slot(lock, cancel=None):
    if cancel is None:
        with lock:
            yield
        return
    while not lock.acquire(timeout=0.1):
        cancel.check()
    try:
        cancel.check()
        yield
    finally:
        lock.release()


class QAService:
    def __init__(self, repository, retriever, client, config, model_lock):
        self.repository, self.retriever, self.client, self.config, self.model_lock = repository, retriever, client, config, model_lock

    def ask(self, request, on_delta=None, cancel=None, on_status=None):
        start = time.perf_counter()
        context = build_context(request)
        conditions = {**request.business_context.model_dump(exclude_defaults=True), **context.filters}
        facts = request.signal_facts.model_dump(exclude_defaults=True)
        options = {}
        if request.history:options['history'] = request.history
        if on_delta:options['on_delta'] = on_delta
        if cancel:options['cancel'] = cancel
        def phase(label, **extra):
            if cancel:cancel.check()
            if on_status:on_status({'phase':label,**extra})
        if request.generate and not request.use_knowledge:
            phase('waiting')
            with inference_slot(self.model_lock,cancel):
                phase('generating')
                answer, usage = self.client.generate_chat(request.question, conditions, facts, **options)
            if cancel:cancel.check()
            if not answer:raise RuntimeError("模型返回空回答")
            self.repository.audit_answer(request.question, [], "本地模型回答", [], context.used)
            return {"answer":answer,"mode":"本地模型回答","response_kind":"assistant","evidence":[],"warnings":[],"notices":[],
                "signal_facts":facts,"retrieval_context":context.public(),
                "validation":{"reference_ids":"not_applicable","claim_support":"not_automatically_verified"},
                "stats":{"retrieval_skipped":True,"streaming_enabled":bool(on_delta and self.config['llm'].get('streaming',True)),"lexical_candidates":0,"semantic_candidates":0,"retrieved_evidence_count":0,
                    "generation_evidence_count":0,"elapsed_seconds":round(time.perf_counter()-start,2),"usage":usage},
                "model":self.config["llm"]["model"]}
        phase('waiting')
        with inference_slot(self.model_lock,cancel):
            phase('retrieving')
            evidence, warnings, stats = self.retriever.retrieve(context)
            phase('evidence',evidence=evidence)
            notices = stats.pop("notices", [])

            def warn(code, message, display="warning"):
                warnings.append(message)
                notices.append({"code": code, "message": message, "display": display})
            stats["retrieved_evidence_count"] = len(evidence)
            stats["generation_evidence_count"] = 0
            stats["retrieval_skipped"] = False
            stats["history_fallback_attempted"] = False
            stats["history_fallback_used"] = False
            stats["streaming_enabled"] = bool(on_delta and request.generate and self.config['llm'].get('streaming',True))
            mode, usage = "缺少证据", {}
            validation = {"reference_ids": "not_applicable", "claim_support": "not_automatically_verified"}
            if not evidence:
                if stats.get("missing_document_ids"):
                    answer = "当前可检索范围未找到指定资料：" + "、".join(stats["missing_document_ids"]) + "。请提供对应版本原件；不能用其他文献替代回答。"
                elif stats.get("missing_source_locators"):
                    answer = "当前已发布知识中未找到指定段落：" + "、".join(item["document"]+item["clause"] for item in stats["missing_source_locators"]) + "。请核对原件和入库覆盖；不能用其他段落代替回答。"
                elif stats.get("ambiguous_source_locators"):
                    answer = "请同时指定资料公开号和说明书段号；不同文献可能有相同段号，当前不能确定你指的是哪份资料。"
                else:
                    answer = "当前已发布资料中没有找到可用证据。请补充资料或核对监测背景，不能据此判断故障或给出工程阈值。"
            else:
                answer = "\n\n".join(f'[{item["citation"]}] {item["content"]}' for item in evidence)
                mode = "原文摘录"
                if request.generate:
                    phase('generating')
                    conditions = {**request.business_context.model_dump(exclude_defaults=True), **context.filters}
                    candidates = list(evidence)
                    while candidates:
                        try:
                            answer, usage = self.client.generate_with_knowledge(request.question, conditions, facts, candidates, stats, **options)
                            if answer == REFUSAL and request.history:
                                # One bounded second attempt, with the same current
                                # question and evidence. Old model interpretations
                                # can distract a small model from a valid passage.
                                # Do not reretrieve, weaken citation checks, or
                                # stream unchecked second text onto the first draft.
                                stats['history_fallback_attempted'] = True
                                phase('generating', retry_without_history=True)
                                retry_options = {key:value for key,value in options.items() if key not in ('history','on_delta')}
                                try:
                                    retry_answer, retry_usage = self.client.generate_with_knowledge(
                                        request.question, conditions, facts, candidates, stats, **retry_options)
                                    usage = {**usage, 'history_retry': retry_usage}
                                    if retry_answer != REFUSAL:
                                        answer = retry_answer
                                        stats['history_fallback_used'] = True
                                        warn('history_context_retried', '本轮去除历史回答影响后重试生成；当前问题与取回的原文片段保持不变。', 'detail')
                                except GenerationCancelled:
                                    raise
                                except Exception:
                                    # Keep the original refusal if the retry cannot
                                    # pass the same adapter and evidence checks.
                                    warn('history_context_retry_failed', '去除历史后的重试未采用，保留本轮资料不足说明。', 'detail')
                            used_citations=usage.get('generation_evidence_citations')
                            if used_citations is not None:
                                candidates=[e for e in candidates if e['citation'] in used_citations]
                            dropped = len(evidence) - len(candidates)
                            if dropped:
                                warn("context_reduced", f"上下文预算受限，本次使用{len(candidates)}份证据（检索共{len(evidence)}份，片段完整性另见标记）；需要更全面依据时请细化问题或查看原文。", "detail")
                            evidence = candidates
                            mode = "本地模型生成"
                            stats["generation_evidence_count"] = len(evidence)
                            validation["reference_ids"] = "checked" if re.search(r"\[E\d+\]",answer) else "not_applicable"
                            partial = usage.get('answer_partial_fallback', {})
                            if partial.get('used'):
                                validation['answer_completeness'] = 'partial'
                                warn('partial_answer_retained', '本次只保留部分回答；其余解释未采用，请结合标出的原文继续核对。')
                            alignment=usage.get('reference_alignment',{})
                            if alignment:
                                validation['reference_alignment']=alignment['status']
                                if alignment['status']=='unavailable':
                                    warn('reference_alignment_unavailable','引用的相似度辅助检查未完成；仍需逐项核对原文。','detail')
                                elif alignment['status']=='needs_review':
                                    warn('reference_alignment_needs_review','部分回答的引用与其他原段存在相似度偏差，需要核对；当前解释尚未确认由所引原文支持。')
                            if validation["reference_ids"] == "checked":
                                warn("reference_ids_checked", "引用编号已检查；每项结论是否被原文支持仍需核对，不代表自动完成专业审查。", "detail")
                            break
                        except GenerationCancelled:
                            raise
                        except ContextBudgetExceeded:
                            # This exception is raised before HTTP. No oversized
                            # prompt is sent and no source text is cut mid-unit.
                            removable = next((index for index in range(len(candidates)-1, -1, -1)
                                              if not candidates[index].get("selection_required")), None)
                            if removable is None:
                                warn("required_context_fallback", "全部指定资料/段落无法一起放入当前模型预算，保留原文；不删掉必要依据后生成完整结论。")
                                break
                            candidates = candidates[:removable] + candidates[removable+1:]
                            if not candidates:
                                warn("context_fallback", "即使一份证据也超过当前输入预算，返回原文摘录；请缩短问题或信号结果。")
                        except Exception as error:
                            warn("generation_fallback", "模型生成未采用，返回原文摘录：" + str(error)[:220])
                            break
        if request.generate and not evidence:
            try:
                with inference_slot(self.model_lock,cancel):
                    generated, usage = self.client.generate_with_knowledge(request.question, conditions, facts, [], stats, **options)
                    if generated != REFUSAL:
                        answer = generated
            except GenerationCancelled:
                raise
            except Exception:
                warnings.append("模型未能组织回答，保留检索结果与资料缺口说明。")
                notices.append({"code":"generation_fallback","message":warnings[-1],"display":"warning"})
        if request.generate and evidence and stats.get('missing_document_ids') and re.search(r'\[E\d+\]',answer):
            # Source availability is a retrieval fact. Do not let a generic
            # all-or-nothing refusal contradict an already cited partial answer.
            answer=re.sub(r'(?m)^[ \t]*'+re.escape(REFUSAL)+r'[ \t]*$', '',answer).strip()
            answer+='\n\n未取得指定资料：'+'、'.join(stats['missing_document_ids'])+'。上文仅依据已取回资料，尚不能完成涉及缺失资料的比较。'
            validation['source_coverage']='partial'
        if cancel:cancel.check()
        self.repository.audit_answer(request.question, evidence, mode, warnings, context.used)
        return {"answer": answer, "mode": mode, "response_kind": "assistant" if request.generate else "knowledge", "evidence": evidence, "warnings": warnings, "notices": notices,
            "signal_facts": request.signal_facts.model_dump(exclude_defaults=True),
            "retrieval_context": context.public(), "validation": validation,
            "stats": {**stats, "elapsed_seconds": round(time.perf_counter()-start, 2), "usage": usage},
            "model": self.config["llm"]["model"]}
