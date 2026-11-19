"""Deterministic, bounded context building. Predictions are optional search hints."""
from dataclasses import dataclass, field
import json

from rag_system.contracts import AskRequest


@dataclass
class RetrievalContext:
    question: str
    filters: dict = field(default_factory=dict)
    context_query: str = ""
    prediction_query: str = ""
    used: dict = field(default_factory=dict)
    warnings: list = field(default_factory=list)
    knowledge_filters: dict = field(default_factory=dict)

    def public(self):
        return {"question": self.question, "filters": self.filters, "knowledge_filters": self.knowledge_filters, "context_query": self.context_query,
                "prediction_query": self.prediction_query, "used_fields": self.used,
                "prediction_policy": "仅用于补充召回，不作事实、不硬过滤；保留原问题召回"}


def build_context(request: AskRequest):
    facts = request.signal_facts.model_dump()
    business = request.business_context.model_dump()
    known = request.known_conditions.model_dump()
    if len(json.dumps(facts, ensure_ascii=False)) > 6000:
        raise ValueError("信号结果过长，请只传计算结果与来源，不传原始波形")
    context = RetrievalContext(request.question)
    context.knowledge_filters = request.knowledge_filters.model_dump(exclude_defaults=True)
    for key in ("equipment", "condition"):
        values = {value for value in (known.get(key), business.get(key), facts.get(key)) if value and value != "*"}
        if len(values) > 1:
            raise ValueError(f"{key}在已知条件、业务上下文或信号结果中不一致，请核对后重试")
        if values:
            context.filters[key] = next(iter(values))
    for key in ("file_id", "channel_id", "measurement_point"):
        a, b = business.get(key), facts.get(key)
        if a and b and a != b:
            raise ValueError(f"{key}在业务上下文与信号结果中不一致")
        if a or b:
            context.used[key] = a or b
    # File and channel IDs scope the current observation, but aren't assumed to
    # be words in manuals. Measurement-point names can be useful retrieval terms.
    hints = list(context.filters.values())
    if context.used.get("measurement_point"):
        hints.append(context.used["measurement_point"])
    feature_names = list(dict.fromkeys(feature.name for feature in request.signal_facts.features))
    if feature_names:
        context.used["feature_names"] = feature_names
        hints.extend(feature_names)
    if facts["self_test_status"]:
        hints.append("自检 " + facts["self_test_status"])
        context.used["self_test_status"] = facts["self_test_status"]
    if hints:
        context.context_query = request.question + "\n监测背景：" + "；".join(hints)
    previous_questions = [item.content for item in request.history if item.role == 'user'][-2:]
    if previous_questions:
        context.context_query = (context.context_query or request.question) + '\n历史提问线索（不是事实）：' + '；'.join(previous_questions)[-1500:]
        context.used['history_question_count'] = len(previous_questions)
    labels = list(dict.fromkeys(prediction.label for prediction in request.signal_facts.predictions))
    if labels:
        context.prediction_query = request.question + "\n待核实预测线索：" + "；".join(labels)
        context.used["prediction_labels"] = labels
        context.warnings.append("分类预测仅补充检索，未作为已确认故障或资料适用性条件。")
    context.used.update(context.filters)
    return context
