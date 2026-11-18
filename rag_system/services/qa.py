"""Keep retrieval, generation and verification states distinct."""
import time

from rag_system.retrieval.context import build_context


class QAService:
    def __init__(self, repository, retriever, client, config, model_lock):
        self.repository, self.retriever, self.client, self.config, self.model_lock = repository, retriever, client, config, model_lock

    def ask(self, request):
        start = time.perf_counter()
        context = build_context(request)
        with self.model_lock:
            evidence, warnings, stats = self.retriever.retrieve(context)
            mode, usage = "缺少证据", {}
            validation = {"reference_ids": "not_applicable", "claim_support": "not_automatically_verified"}
            if not evidence:
                answer = "当前已发布资料中没有找到可用证据。请补充资料或核对监测背景，不能据此判断故障或给出工程阈值。"
            else:
                answer = "\n\n".join(f'[{item["citation"]}] {item["content"]}' for item in evidence)
                mode = "原文摘录"
                if request.generate:
                    try:
                        conditions = {**request.business_context.model_dump(exclude_defaults=True), **context.filters}
                        answer, usage = self.client.generate(request.question, conditions,
                            request.signal_facts.model_dump(exclude_defaults=True), evidence)
                        mode = "本地模型生成"
                        validation["reference_ids"] = "checked"
                        warnings.append("引用编号已检查；每项结论是否被原文支持仍需核对，不代表自动完成专业审查。")
                    except Exception as error:
                        warnings.append("模型生成未采用，返回原文摘录：" + str(error)[:220])
        self.repository.audit_answer(request.question, evidence, mode, warnings, context.used)
        return {"answer": answer, "mode": mode, "evidence": evidence, "warnings": warnings,
            "signal_facts": request.signal_facts.model_dump(exclude_defaults=True),
            "retrieval_context": context.public(), "validation": validation,
            "stats": {**stats, "elapsed_seconds": round(time.perf_counter()-start, 2), "usage": usage},
            "model": self.config["llm"]["model"]}
