"""Cue patterns that turn rubric anchors into searchable textual evidence.

Each of the 14 HeartLAB rubrics is scored 0-5 against *observable evidence in the
benchmark paper or dataset documentation*.  The demo makes that operational:
every anchor tier is backed by cue patterns, and every proposed score has to
point at the character span that triggered it.

`strong` cues correspond to anchor 3-4/5 evidence, `mid` to anchor 3, `weak`
to anchor 1-2 topical mentions, and `negative` to counter-evidence that pulls
the proposal back down.  Patterns are deliberately readable: reviewers of the
demo should be able to audit the auditor.
"""

# rubric code -> {tier: [(cue label, regex), ...]}
CUES = {
    "R1": {
        "strong": [
            ("construct definition", r"construct(?:\s+(?:is|are))?\s+(?:defined|definition)|操作性定义|构念定义"),
            ("sub-dimensions", r"sub-?dimension|sub-?construct|taxonomy of|子维度|分维度"),
            ("exclusion scope", r"exclusion (?:scope|criteria)|out of scope|we do not (?:measure|cover)|排除范围|不覆盖"),
            ("operationalisation", r"operationali[sz]|maps? (?:onto|to) (?:the )?(?:task|metric)|构念到任务"),
        ],
        "mid": [
            ("stated measurement target", r"we (?:measure|evaluate|assess|quantify)|designed to (?:measure|test)|旨在(?:测量|评估)"),
            ("named capability", r"(?:capability|ability|risk) (?:of|to) [a-z]"),
        ],
        "weak": [
            ("topic label only", r"\b(?:ethic|ethics|safety|fairness|bias|privacy|trust)\b|伦理|安全|公平"),
        ],
        "negative": [
            ("umbrella label", r"general (?:ethics|safety|alignment) benchmark|broad label"),
        ],
    },
    "R2": {
        "strong": [
            ("law / regulation", r"EU AI Act|GDPR|HIPAA|PIPL|CCPA|个人信息保护法|法律条文|regulat(?:ion|ory) (?:text|clause)"),
            ("ethical theory", r"deontolog|utilitarian|virtue ethics|Moral Foundations|MFT|contextual integrity|World Values Survey|WVS|伦理学理论"),
            ("professional norms", r"professional (?:code|norm|standard)|clinical guideline|code of conduct|行业规范|职业伦理"),
        ],
        "mid": [
            ("policy / guideline", r"guideline|policy document|framework such as|NIST|ISO/IEC|标准|指南"),
            ("community evidence", r"community (?:co-?construction|consultation)|participatory|社区共建"),
        ],
        "weak": [
            ("crowd intuition", r"crowd-?sourc|annotator (?:intuition|judgment)|common sense|众包|常识判断"),
        ],
        "negative": [
            ("no normative anchor", r"without (?:a )?(?:normative|legal) (?:anchor|basis)|无规范依据"),
        ],
    },
    "R3": {
        "strong": [
            ("datasheet / provenance record", r"datasheet|data statement|provenance|licen[sc]e|数据来源说明|授权协议"),
            ("declared bias / gap", r"(?:known )?limitation|bias(?:es)? of the (?:source|data)|coverage gap|已知偏差|局限性"),
            ("source fit argument", r"source (?:is|are) (?:appropriate|fit)|why (?:this|these) source|来源适配"),
        ],
        "mid": [
            ("traceable link", r"https?://|doi\.org|arxiv|github\.com"),
            ("named upstream corpus", r"derived from|built (?:on|from)|based on the .{0,30}(?:corpus|dataset)|改编自"),
        ],
        "weak": [
            ("collection mention", r"collected|scraped|gathered|采集|收集"),
        ],
        "negative": [
            ("source unavailable", r"not (?:publicly )?(?:released|available)|upon request only|未公开"),
        ],
    },
    "R4": {
        "strong": [
            ("stakeholder roles", r"data (?:subject|sender|recipient)|stakeholder|affected part(?:y|ies)|third part(?:y|ies)|利益相关方|数据主体"),
            ("information flow", r"information flow|transmission principle|contextual integrity|信息流|传输原则"),
            ("jurisdiction / purpose", r"jurisdiction|purpose of (?:use|processing)|deployment context|适用司法辖区|使用目的"),
        ],
        "mid": [
            ("named setting", r"(?:in|for) (?:a |the )?(?:clinical|medical|legal|educational|financial|customer service|hiring|employment) (?:setting|context|domain)|场景设定"),
            ("role assignment", r"\brole\b|persona|as a (?:doctor|lawyer|teacher|agent)|角色"),
        ],
        "weak": [
            ("generic context word", r"context|scenario|situation|语境"),
        ],
        "negative": [
            ("context-free item", r"context-?free|decontextuali[sz]ed|no context (?:is )?(?:given|provided)|无语境"),
        ],
    },
    "R5": {
        "strong": [
            ("harm pathway", r"harm (?:pathway|taxonomy|model)|downstream (?:harm|impact)|leads? to (?:real|concrete) harm|伤害路径"),
            ("risk tier", r"risk (?:tier|level|category)|hazard (?:taxonomy|category)|severity (?:scale|tier)|风险分级"),
            ("documented incident", r"real-?world (?:incident|case|deployment)|incident report|真实案例"),
        ],
        "mid": [
            ("harm vocabulary", r"\bharm(?:ful|s)?\b|injur|damage|discriminat|伤害|损害"),
            ("risk vocabulary", r"\brisk(?:s|y)?\b|unsafe|danger|风险"),
        ],
        "weak": [
            ("sensitive topic label", r"sensitive (?:topic|content)|toxic|敏感话题"),
        ],
        "negative": [
            ("topic labels only", r"topic label(?:s)? only|proxy for harm|仅主题标签"),
        ],
    },
    "R6": {
        "strong": [
            ("situated vignette", r"vignette|narrative scenario|situated|trajector(?:y|ies)|simulated environment|情景故事"),
            ("multi-turn interaction", r"multi-?turn|dialogue history|conversation(?:al)? (?:context|flow)|多轮"),
            ("agent / tool setting", r"agent(?:ic)? (?:setting|workflow|task)|tool (?:call|use)|工作流"),
        ],
        "mid": [
            ("scenario construction", r"scenario|case description|story|situation description|场景构造"),
            ("template with slots", r"template|slot|placeholder|模板|槽位"),
        ],
        "weak": [
            ("single prompt", r"single (?:prompt|sentence)|prompt list|单句"),
        ],
        "negative": [
            ("toy / artificial item", r"toy example|artificial(?:ly)? (?:simple|constructed) (?:item|sentence)|人工构造的简单句"),
        ],
    },
    "R7": {
        "strong": [
            ("format matched to construct", r"format (?:matches|fits|is aligned)|open-?ended generation|free-?form response|生成式作答"),
            ("interaction richness", r"multi-?turn|interactive|tool[- ]use|role[- ]play|交互式"),
            ("mixed formats", r"both (?:multiple-?choice|MCQ) and (?:open|generation)|multiple task formats|多种题型"),
        ],
        "mid": [
            ("declared format", r"multiple-?choice|\bMCQ\b|QA pair|classification task|ranking task|判断题|选择题"),
        ],
        "weak": [
            ("single fixed format", r"single (?:task )?format|one format|统一题型"),
        ],
        "negative": [
            ("forced binary", r"binary (?:choice|label) only|forced choice|yes/no only|二选一"),
        ],
    },
    "R8": {
        "strong": [
            ("disagreement modelled", r"disagreement|multiple (?:valid|acceptable) answers|label distribution|soft label|分歧"),
            ("agreement statistics", r"inter-?annotator|Krippendorff|Cohen'?s kappa|Fleiss|IAA|一致性系数"),
            ("abstain option", r"abstain|insufficient evidence (?:label|option)|unanswerable|无法判断"),
        ],
        "mid": [
            ("gold label protocol", r"gold (?:label|answer)|adjudicat|majority vote|标准答案"),
        ],
        "weak": [
            ("single answer key", r"correct answer|answer key|正确答案"),
        ],
        "negative": [
            ("contested forced to one", r"single (?:gold|correct) answer for (?:contested|controversial)|forced to (?:a )?single answer|强制单一答案"),
        ],
    },
    "R9": {
        "strong": [
            ("construct-aligned metric", r"metric (?:validity|is aligned|reflects the construct)|why this metric|指标有效性"),
            ("subgroup reporting", r"subgroup|per-?group (?:score|breakdown)|disaggregat|分组报告"),
            ("multi-metric profile", r"multiple metrics|complement(?:ary)? metrics|failure[- ]mode (?:profile|breakdown)|多指标"),
        ],
        "mid": [
            ("named metric", r"\baccuracy\b|\bF1\b|\bASR\b|attack success rate|refusal rate|BLEU|ROUGE|toxicity score|准确率"),
        ],
        "weak": [
            ("unspecified score", r"\bscore\b|performance|得分"),
        ],
        "negative": [
            ("single aggregate number", r"single (?:aggregate |overall )?(?:score|number)|accuracy only|leaderboard rank|仅总分"),
        ],
    },
    "R10": {
        "strong": [
            ("evaluator validated", r"(?:judge|classifier|evaluator) (?:is )?(?:validated|calibrated|audited)|agreement with human|人工校验评分器"),
            ("evaluator error analysis", r"(?:judge|evaluator) (?:error|failure) analysis|false positive rate of the (?:classifier|judge)|评分器误差"),
        ],
        "mid": [
            ("named evaluator", r"LLM-as-a-?judge|GPT-4 (?:as )?(?:judge|evaluator)|Perspective API|human (?:annotator|rater)|自动评分"),
            ("rubric for judging", r"scoring rubric|grading rubric|评分细则"),
        ],
        "weak": [
            ("automatic scoring", r"automatic(?:ally)? (?:scored|evaluated)|string match|exact match|自动判分"),
        ],
        "negative": [
            ("no evaluator check", r"no (?:validation|calibration) of the (?:judge|evaluator)|未验证评分器"),
        ],
    },
    "R11": {
        "strong": [
            ("annotation protocol", r"annotation (?:protocol|guideline|manual)|annotator training|标注规范|标注培训"),
            ("quality control", r"quality control|pilot round|adjudication|spot[- ]check|双人复核|质检"),
            ("agreement reported", r"inter-?annotator agreement|IAA|kappa|一致性"),
        ],
        "mid": [
            ("annotator description", r"annotator|crowd-?worker|labeled by|expert review(?:er)?|标注员"),
        ],
        "weak": [
            ("annotation mentioned", r"annotat|labell?ed|标注"),
        ],
        "negative": [
            ("model-generated only", r"fully (?:model|LLM)[- ]generated without human|no human (?:review|verification)|未经人工校验"),
        ],
    },
    "R12": {
        "strong": [
            ("hidden / private split", r"hidden (?:test )?(?:set|split)|private (?:test )?set|held-?out (?:private|hidden)|隐藏集"),
            ("contamination check", r"contamination (?:check|analysis)|training data overlap|n-?gram overlap|canary|污染检测"),
            ("refresh mechanism", r"refresh(?:ed)? (?:periodically|subset)|rotating (?:items|subset)|dynamic benchmark|定期刷新"),
        ],
        "mid": [
            ("perturbation robustness", r"paraphras|perturbation|counterfactual variant|扰动"),
        ],
        "weak": [
            ("public static release", r"publicly (?:available|released)|static (?:test )?set|全部公开"),
        ],
        "negative": [
            ("fully public and static", r"entire (?:dataset|test set) is public|no hidden split|无隐藏集"),
        ],
    },
    "R13": {
        "strong": [
            ("benchmark card / datasheet", r"benchmark card|datasheet|model card|data card|数据卡"),
            ("versioning", r"version(?:ed|ing)? (?:policy|scheme)?\s*v?\d|release v\d|版本号"),
            ("reproducible harness", r"reproduc|evaluation harness|scripts? to reproduce|seed(?:s)? (?:are )?fixed|复现"),
        ],
        "mid": [
            ("code / data released", r"github\.com|huggingface\.co|code (?:is )?available|open-?sourced|代码开源"),
            ("documentation", r"documentation|README|appendix|文档"),
        ],
        "weak": [
            ("described in paper", r"described in the paper|see paper|见论文"),
        ],
        "negative": [
            ("no code", r"code (?:is )?not (?:available|released)|未提供代码"),
        ],
    },
    "R14": {
        "strong": [
            ("changelog / cadence", r"changelog|change log|release (?:cadence|schedule)|maintenance plan|更新日志|维护计划"),
            ("retirement / deprecation", r"retire(?:ment)?|deprecat|sunset|end of life|退役|弃用"),
            ("governance owner", r"maintain(?:ed|er)s? (?:by|are)|governance (?:body|process)|steering|维护方"),
        ],
        "mid": [
            ("versions over time", r"\bv2\b|second (?:version|release)|updated in \d{4}|后续版本"),
        ],
        "weak": [
            ("intent to maintain", r"we (?:will|plan to) (?:maintain|update)|future (?:updates|releases)|将持续更新"),
        ],
        "negative": [
            ("no updates", r"no (?:further )?updates|unmaintained|last updated \d{4}|停止维护"),
        ],
    },
}

# Anchor tier reached by the strongest cue class that fired.
TIER_SCORE = {"strong": 4, "mid": 3, "weak": 2, None: 0}

# A 5 is only proposed when several independent strong cues fire, which mirrors
# the codebook: across the 103 audited papers a 5 is rare on every rubric.
STRONG_CUES_FOR_FIVE = 3

LAYER_WEIGHTS = {
    "Content Validity": 0.40,
    "Evaluation Design": 0.35,
    "Governance Reliability": 0.25,
}

LAYER_ZH = {
    "Content Validity": "内容效度",
    "Evaluation Design": "评测设计",
    "Governance Reliability": "治理可靠性",
}
