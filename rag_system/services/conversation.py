"""Exact courtesy/help intents; substantive questions always retain RAG routing."""
import unicodedata


GREETINGS = frozenset({
    "你好", "您好", "嗨", "哈喽", "早上好", "下午好", "晚上好", "早安", "午安", "晚安",
    "在吗", "有人吗", "hello", "hi", "hey",
})
THANKS = frozenset({"谢谢", "谢谢你", "谢谢您", "多谢", "感谢", "thanks", "thankyou", "thx"})
HELP = frozenset({
    "你是谁", "你能做什么", "你可以做什么", "你有什么功能", "怎么用", "如何使用",
    "使用说明", "帮助", "help", "介绍一下你自己", "介绍一下你的功能",
})


def conversation_reply(question):
    # Match the entire normalized message, never a greeting substring. In
    # particular, "你好，请分析主泵报警" remains a professional question.
    normalized = "".join(char for char in unicodedata.normalize("NFKC", question).casefold()
                         if not char.isspace() and not unicodedata.category(char).startswith("P"))
    if normalized in GREETINGS:
        return ("greeting", "日常对话",
                "你好！我是知据，可以帮你检索核电一回路设备监测与故障诊断资料，并提供原文出处。\n\n"
                "你可以直接提问，例如：电动阀门卡滞可以结合哪些信号判断？")
    if normalized in THANKS:
        return "thanks", "日常对话", "不客气！需要查资料、定位原文或继续提问时，直接告诉我。"
    help_query = normalized
    for greeting in GREETINGS:
        if normalized.startswith(greeting):
            remainder = normalized[len(greeting):]
            if remainder.startswith("请问"):
                remainder = remainder[2:]
            if remainder in HELP:
                help_query = remainder
                break
    if help_query in HELP:
        return ("help", "使用引导",
                "我是知据，帮助你查询核电一回路松脱部件、主泵、关键阀门及其他关键设备的专业资料。\n\n"
                "直接输入具体问题；需要时选择设备方向，或补充测点、工况和信号分析结果。"
                "可用“本地模型组织回答”查看带引用的解释，也可切换“仅检索原文”核对资料。\n\n"
                "例如：CN112687407B中，主泵仪表数据和监测点编码分别从哪里读取？")
    return None
