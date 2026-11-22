"""Validated contracts shared by HTTP, service calls and future integration adapters."""
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)


class KnownConditions(Contract):
    equipment: str = Field(default="", max_length=120)
    condition: str = Field(default="", max_length=120)


class BusinessContext(KnownConditions):
    file_id: str = Field(default="", max_length=160)
    channel_id: str = Field(default="", max_length=80)
    measurement_point: str = Field(default="", max_length=120)
    source: str = Field(default="", max_length=120)


class Feature(Contract):
    name: str = Field(min_length=1, max_length=80)
    value: float | str
    unit: str = Field(default="", max_length=40)
    source: str = Field(default="", max_length=120)

    @field_validator("value")
    @classmethod
    def value_length(cls, value):
        if isinstance(value, str) and len(value) > 120:
            raise ValueError("特征值过长；请传计算结果，不传原始波形")
        return value


class Prediction(Contract):
    label: str = Field(min_length=1, max_length=80)
    confidence: float | None = Field(default=None, ge=0, le=1)
    source: str = Field(min_length=1, max_length=120)


class SignalFacts(BusinessContext):
    features: list[Feature] = Field(default_factory=list, max_length=24)
    predictions: list[Prediction] = Field(default_factory=list, max_length=6)
    self_test_status: str = Field(default="", max_length=80)

    @model_validator(mode="after")
    def require_source(self):
        if self.features or self.predictions or self.self_test_status:
            if not self.source:
                raise ValueError("信号结果必须注明 source，预测不代表已确认故障")
        return self


class HistoryMessage(Contract):
    role: Literal['user', 'assistant']
    content: str = Field(min_length=1, max_length=8000)


class AskRequest(Contract):
    question: str = Field(min_length=1, max_length=1500)
    known_conditions: KnownConditions = Field(default_factory=KnownConditions)
    business_context: BusinessContext = Field(default_factory=BusinessContext)
    signal_facts: SignalFacts = Field(default_factory=SignalFacts)
    generate: bool = True
    use_knowledge: bool = True
    history: list[HistoryMessage] = Field(default_factory=list, max_length=12)
    knowledge_filters: 'KnowledgeFilters' = Field(default_factory=lambda: KnowledgeFilters())


CategoryKey = Annotated[str, Field(pattern=r"^(loose_parts|rotating|valves|other_primary|cat_[a-f0-9]{32})$")]
SingleDomain = CategoryKey | Literal["unassigned"]
CategoryList = Annotated[list[CategoryKey], Field(max_length=100)]


def category_keys(metadata):
    if metadata.get("domains") is not None:
        return metadata["domains"]
    legacy = metadata.get("domain")
    return [legacy] if legacy and legacy != "unassigned" else []


def category_metadata(keys):
    keys = list(dict.fromkeys(keys))
    return {"domains": keys, "domain": keys[0] if keys else "unassigned"}


class KnowledgeFilters(Contract):
    document_id: str = Field(default='', max_length=100)
    domain: SingleDomain | Literal[""] = ""
    language: Literal['', 'zh', 'en', 'bilingual', 'unknown'] = ''

AskRequest.model_rebuild()


SourceKind = Literal["project_document", "standard", "research", "case_report", "public_notice", "reference", "example"]


class SourceMetadata(Contract):
    source_kind: SourceKind = "reference"
    source_url: str = Field(default="", max_length=2000)
    publisher: str = Field(default="", max_length=200)
    applicability_status: Literal["unknown", "reference_only", "confirmed"] = "unknown"
    scope: str = Field(default="", max_length=1200)
    usage_note: str = Field(default="", max_length=600)
    domain: SingleDomain = "unassigned"
    domains: CategoryList | None = None

    @model_validator(mode="after")
    def align_categories(self):
        if self.domains is not None:
            self.domains = list(dict.fromkeys(self.domains))
            self.domain = self.domains[0] if self.domains else "unassigned"
        return self
    language: Literal['zh', 'en', 'bilingual', 'unknown'] = 'unknown'
    material_type: Literal['literature', 'patent', 'design_report', 'book', 'standard', 'manual', 'case_report', 'reference'] = 'reference'
    access_status: Literal['publicly_available', 'authorized', 'unconfirmed'] = 'unconfirmed'


class IngestRequest(Contract):
    filename: str = Field(min_length=1, max_length=240)
    content_base64: str = Field(max_length=26_666_672)
    title: str = Field(default="", max_length=240)
    version: str = Field(min_length=1, max_length=120)
    equipment: str = Field(default="", max_length=120)
    condition: str = Field(default="", max_length=120)
    metadata: SourceMetadata = Field(default_factory=SourceMetadata)
    source_id: str | None = Field(default=None, min_length=1, max_length=40)
    new_source: bool = False

    @model_validator(mode='after')
    def source_choice(self):
        if self.source_id and self.new_source:
            raise ValueError('新增资料和更新已有资料不能同时选择')
        return self


class PublishRequest(Contract):
    document_id: str = Field(min_length=1, max_length=100)
    reviewed: bool
    acknowledge_warnings: bool = False
    count_as_qualified: bool = False
    review_note: str = Field(default="", max_length=1000)


class WithdrawRequest(Contract):
    document_id: str = Field(min_length=1, max_length=100)
    reason: str = Field(min_length=1, max_length=1000)


class ReindexRequest(Contract):
    document_id: str | None = Field(default=None, min_length=1, max_length=100)


class MetadataEditRequest(Contract):
    title: str | None = Field(default=None, min_length=1, max_length=240)
    version: str | None = Field(default=None, min_length=1, max_length=120)
    equipment: str | None = Field(default=None, max_length=120)
    condition: str | None = Field(default=None, max_length=120)
    domain: SingleDomain | None = None
    language: Literal['zh','en','bilingual','unknown'] | None = None
    material_type: Literal['literature','patent','design_report','book','standard','manual','case_report','reference'] | None = None
    source_url: str | None = Field(default=None, max_length=2000)
    publisher: str | None = Field(default=None, max_length=200)
    scope: str | None = Field(default=None, max_length=1200)
    usage_note: str | None = Field(default=None, max_length=600)
    access_status: Literal['publicly_available','authorized','unconfirmed'] | None = None
    note: str = Field(default='', max_length=600)


class CategoryAssignment(Contract):
    domains: CategoryList
    previous: CategoryList


class CategoryName(Contract):
    label: str = Field(min_length=1, max_length=60)


class CompareRequest(Contract):
    base: str = Field(min_length=1, max_length=100)
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=12, ge=1, le=50)
