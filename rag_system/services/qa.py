"""Keep retrieval, generation and verification states distinct."""
import time

from rag_system.models.client import ContextBudgetExceeded
from rag_system.retrieval.context import build_context


class QAService:
    def __init__(self, repository, retriever, client, config, model_lock):
        self.repository, self.retriever, self.client, self.config, self.model_lock = repository, retriever, client, config, model_lock

    def ask(self, request):
        start = time.perf_counter()
        context = build_context(request)
        with self.model_lock:
            evidence, warnings, stats = self.retriever.retrieve(context)
            notices = stats.pop("notices", [])

            def warn(code, message, display="warning"):
                warnings.append(message)
                notices.append({"code": code, "message": message, "display": display})
            stats["retrieved_evidence_count"] = len(evidence)
            stats["generation_evidence_count"] = 0
            mode, usage = "缺少证据", {}
            validation = {"reference_ids": "not_applicable", "claim_support": "not_automatically_verified"}
            if not evidence:
                if stats.get("missing_document_ids"):
                    answer = "当前可检索范围未找到指定资料：" + "、".join(stats["missing_document_ids"]) + "。请提供对应版本原件；不能用其他文献替代回答。"
                else:
                    answer = "当前已发布资料中没有找到可用证据。请补充资料或核对监测背景，不能据此判断故障或给出工程阈值。"
            else:
                answer = "\n\n".join(f'[{item["citation"]}] {item["content"]}' for item in evidence)
                mode = "原文摘录"
                # A partial set of explicitly requested documents cannot support
                # a complete comparison. Keep available originals and the gap.
                if request.generate and not stats.get("missing_document_ids"):
                    conditions = {**request.business_context.model_dump(exclude_defaults=True), **context.filters}
                    candidates = list(evidence)
                    while candidates:
                        try:
                            answer, usage = self.client.generate(request.question, conditions,
                                request.signal_facts.model_dump(exclude_defaults=True), candidates)
                            dropped = len(evidence) - len(candidates)
                            if dropped:
                                warn("context_reduced", f"上下文预算受限，本次使用前{len(candidates)}份证据（检索共{len(evidence)}份，片段完整性另见标记）；需要更全面依据时请细化问题或查看原文。", "detail")
                            evidence = candidates
                            mode = "本地模型生成"
                            stats["generation_evidence_count"] = len(evidence)
                            validation["reference_ids"] = "checked"
                            warn("reference_ids_checked", "引用编号已检查；每项结论是否被原文支持仍需核对，不代表自动完成专业审查。", "detail")
                            break
                        except ContextBudgetExceeded:
                            # This exception is raised before HTTP. No oversized
                            # prompt is sent and no source text is cut mid-unit.
                            candidates = candidates[:-1]
                            if not candidates:
                                warn("context_fallback", "即使一份证据也超过当前输入预算，返回原文摘录；请缩短问题或信号结果。")
                        except Exception as error:
                            warn("generation_fallback", "模型生成未采用，返回原文摘录：" + str(error)[:220])
                            break
        self.repository.audit_answer(request.question, evidence, mode, warnings, context.used)
        return {"answer": answer, "mode": mode, "evidence": evidence, "warnings": warnings, "notices": notices,
            "signal_facts": request.signal_facts.model_dump(exclude_defaults=True),
            "retrieval_context": context.public(), "validation": validation,
            "stats": {**stats, "elapsed_seconds": round(time.perf_counter()-start, 2), "usage": usage},
            "model": self.config["llm"]["model"]}
