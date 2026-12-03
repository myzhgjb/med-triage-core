"""分诊引擎：科室打分排序、红旗规则、急诊分级 I-V。

RedFlagRules 是可配置规则集：一旦命中即强制提升紧急度，覆盖按症状
紧急度权重得出的普通分级，避免致命症状被低权重症状稀释。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .ontology import SymptomOntology


@dataclass
class RedFlagRule:
    name: str
    symptoms: tuple[str, ...]   # 需全部命中
    level: int                  # 强制提升到的急诊级别（1 最高）
    description: str
    min_age: int | None = None
    max_age: int | None = None


DEFAULT_RULES: list[RedFlagRule] = [
    RedFlagRule("急性冠脉综合征风险", ("胸痛",), 2, "胸痛需紧急排除心肌梗死 / 肺栓塞"),
    RedFlagRule("胸痛伴呼吸困难", ("胸痛", "呼吸困难"), 1, "警惕心梗 / 肺栓塞 / 气胸，立即急救"),
    RedFlagRule("意识障碍", ("意识障碍",), 1, "气道与循环需立即评估"),
    RedFlagRule("大出血", ("大出血",), 1, "失血性休克风险，立即复苏"),
    RedFlagRule("卒中征象", ("肢体无力", "言语不清"), 1, "疑似急性脑卒中，需卒中绿色通道"),
    RedFlagRule("抽搐发作", ("抽搐",), 2, "需紧急控制发作并查找病因"),
    RedFlagRule("剧烈头痛", ("剧烈头痛",), 2, "警惕颅内出血 / 脑膜炎"),
    RedFlagRule("儿童皮疹伴发热", ("皮疹", "发热"), 2, "警惕脑膜炎球菌感染，max_age=12", None, 12),
    RedFlagRule("呼吸困难", ("呼吸困难",), 2, "需紧急评估氧合与呼吸衰竭风险"),
]


class RedFlagRules:
    """可配置红旗规则集。"""

    def __init__(self, rules: list[RedFlagRule] | None = None):
        self.rules: list[RedFlagRule] = list(rules if rules is not None else DEFAULT_RULES)

    def match(self, symptoms: list[str], age: int | None = None) -> list[RedFlagRule]:
        """返回命中的规则，按 level 升序（最紧急在前）。"""
        present = set(symptoms)
        hits: list[RedFlagRule] = []
        for rule in self.rules:
            if not set(rule.symptoms) <= present:
                continue
            if rule.min_age is not None and age is not None and age < rule.min_age:
                continue
            if rule.max_age is not None and age is not None and age > rule.max_age:
                continue
            hits.append(rule)
        return sorted(hits, key=lambda r: r.level)

    def add(self, rule: RedFlagRule) -> None:
        self.rules.append(rule)

    def remove(self, name: str) -> bool:
        """按名称删除规则，返回是否删除成功。"""
        before = len(self.rules)
        self.rules = [r for r in self.rules if r.name != name]
        return len(self.rules) < before

    def names(self) -> list[str]:
        return [r.name for r in self.rules]


LEVEL_META: dict[int, tuple[str, str]] = {
    1: ("I 级 · 濒危", "立即就地抢救并呼叫急救 120"),
    2: ("II 级 · 危重", "10 分钟内由急诊医生接诊"),
    3: ("III 级 · 急症", "30 分钟内就诊"),
    4: ("IV 级 · 亚急症", "60 分钟内就诊或当日门诊"),
    5: ("V 级 · 非急症", "可预约门诊，择期就诊"),
}


@dataclass
class Urgency:
    level: int
    label: str
    description: str
    advice: str
    reason: str = ""

    def to_dict(self) -> dict:
        return {
            "level": self.level,
            "label": self.label,
            "description": self.description,
            "advice": self.advice,
            "reason": self.reason,
        }


class UrgencyClassifier:
    """急诊五级分类：红旗优先，其余按症状紧急度权重判断。"""

    def classify(
        self,
        symptoms: list[str],
        age: int = 30,
        red_flags: list[RedFlagRule] | None = None,
        ontology: SymptomOntology | None = None,
    ) -> Urgency:
        red_flags = red_flags or []
        ontology = ontology or SymptomOntology()

        if any(r.level == 1 for r in red_flags):
            level = 1
        elif any(r.level == 2 for r in red_flags):
            level = 2
        else:
            weights = [ontology.urgency_of(s) for s in symptoms]
            max_u = max(weights, default=1)
            total_u = sum(weights)
            if max_u >= 5:
                level = 3
            elif max_u >= 4 or (total_u >= 6 and max_u >= 3):
                level = 4
            else:
                level = 5

        label, advice = LEVEL_META[level]
        if red_flags:
            reason = "红旗命中：" + "、".join(r.name for r in red_flags)
            description = "；".join(r.description for r in red_flags)
        else:
            weights = [ontology.urgency_of(s) for s in symptoms]
            reason = f"症状紧急度权重：最高 {max(weights, default=1)}，合计 {sum(weights)}"
            description = "未命中红旗规则，按症状紧急度综合判断"
        return Urgency(level, label, description, advice, reason)


@dataclass
class TriageResult:
    symptoms: list[str]
    unknown: list[str]
    recommendations: list[dict] = field(default_factory=list)
    urgency: Urgency | None = None
    red_flags: list[str] = field(default_factory=list)
    advice: str = ""

    def to_dict(self) -> dict:
        return {
            "symptoms": self.symptoms,
            "unknown": self.unknown,
            "recommendations": self.recommendations,
            "urgency": self.urgency.to_dict() if self.urgency else None,
            "red_flags": self.red_flags,
            "advice": self.advice,
        }


class TriageEngine:
    """输入症状列表，输出科室 top-k 推荐 + 紧急度 + 红旗告警。"""

    def __init__(
        self,
        ontology: SymptomOntology | None = None,
        red_flags: RedFlagRules | None = None,
        urgency: UrgencyClassifier | None = None,
    ):
        self.ontology = ontology or SymptomOntology()
        self.red_flags = red_flags or RedFlagRules()
        self.urgency = urgency or UrgencyClassifier()

    def triage(
        self,
        symptoms: list[str],
        age: int = 30,
        population: str = "adult",
        top_k: int = 3,
    ) -> TriageResult:
        """主入口：症状归一化 → 人群过滤 → 科室打分 → 红旗 → 分级。"""
        known, unknown = self.ontology.normalize_many(symptoms)
        if population == "child":
            # 儿童只保留本体中标注为 all / child 的症状
            allowed = set(self.ontology.available_for("child"))
            known = [s for s in known if s in allowed]

        scores: dict[str, float] = {}
        for symptom in known:
            for dept, weight in self.ontology.departments_for(symptom).items():
                scores[dept] = scores.get(dept, 0.0) + weight

        ranked = sorted(scores.items(), key=lambda item: (-item[1], item[0]))
        total = sum(scores.values())
        recommendations = [
            {
                "department": dept,
                "score": round(score, 1),
                "confidence": round(score / total * 100, 1) if total else 0.0,
            }
            for dept, score in ranked[:top_k]
        ]

        flags = self.red_flags.match(known, age)
        urgency = self.urgency.classify(known, age, flags, self.ontology)

        if flags:
            advice = "存在红旗症状：" + "、".join(r.name for r in flags) + "；" + urgency.advice
        elif not recommendations:
            advice = "症状未匹配到明确科室，建议先到全科医学科 / 全科门诊评估。"
        else:
            advice = (
                f"建议优先就诊 {recommendations[0]['department']}；"
                f"如症状持续或加重请及时复诊。"
            )
        return TriageResult(known, unknown, recommendations, urgency, [r.name for r in flags], advice)
