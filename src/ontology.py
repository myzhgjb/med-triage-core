"""症状本体：症状 → 科室权重知识图谱（纯 dict 实现）。

借鉴 openmed / AI-Healthcare-System 的临床决策支持思路，把常见症状、
可能就诊科室、紧急度权重和适用人群组织成一张可查询的知识图谱。
每个症状的形状：

    {
      "departments": {"呼吸内科": 5, "耳鼻喉科": 2},  # 科室 -> 匹配权重
      "urgency": 1~5,                                  # 症状紧急度权重
      "population": "all" / "adult" / "child",         # 适用人群
      "category": "呼吸" / "心血管" / ...               # 归类，用于相关症状查询
    }

权重为教学用经验值，不代表真实临床概率。
"""

from __future__ import annotations

# 标准症状 -> 本体条目
SYMPTOM_DATA: dict[str, dict] = {
    # ---- 呼吸 / 耳鼻喉 ----
    "发热": {"departments": {"感染科": 4, "呼吸内科": 3, "儿科": 2, "急诊科": 1}, "urgency": 3, "population": "all", "category": "全身"},
    "咳嗽": {"departments": {"呼吸内科": 5, "耳鼻喉科": 2, "儿科": 1}, "urgency": 2, "population": "all", "category": "呼吸"},
    "咳痰": {"departments": {"呼吸内科": 5}, "urgency": 2, "population": "all", "category": "呼吸"},
    "咽痛": {"departments": {"耳鼻喉科": 5, "呼吸内科": 2}, "urgency": 1, "population": "all", "category": "耳鼻喉"},
    "鼻塞": {"departments": {"耳鼻喉科": 5}, "urgency": 1, "population": "all", "category": "耳鼻喉"},
    "流涕": {"departments": {"耳鼻喉科": 5, "儿科": 1}, "urgency": 1, "population": "all", "category": "耳鼻喉"},
    "呼吸困难": {"departments": {"急诊科": 5, "呼吸内科": 5, "心血管内科": 2}, "urgency": 5, "population": "all", "category": "呼吸"},
    "胸闷": {"departments": {"心血管内科": 4, "呼吸内科": 3, "急诊科": 2}, "urgency": 3, "population": "all", "category": "心血管"},
    # ---- 心血管 / 神经 ----
    "胸痛": {"departments": {"心血管内科": 5, "急诊科": 5, "呼吸内科": 2}, "urgency": 5, "population": "all", "category": "心血管"},
    "心悸": {"departments": {"心血管内科": 5}, "urgency": 3, "population": "all", "category": "心血管"},
    "头痛": {"departments": {"神经内科": 4, "全科医学科": 2, "急诊科": 1}, "urgency": 2, "population": "all", "category": "神经"},
    "剧烈头痛": {"departments": {"急诊科": 5, "神经内科": 4}, "urgency": 5, "population": "all", "category": "神经"},
    "头晕": {"departments": {"神经内科": 4, "耳鼻喉科": 2, "心血管内科": 1}, "urgency": 2, "population": "all", "category": "神经"},
    "眩晕": {"departments": {"耳鼻喉科": 4, "神经内科": 3}, "urgency": 2, "population": "all", "category": "神经"},
    "意识障碍": {"departments": {"急诊科": 5, "神经内科": 4}, "urgency": 5, "population": "all", "category": "神经"},
    "抽搐": {"departments": {"急诊科": 5, "神经内科": 4, "儿科": 2}, "urgency": 5, "population": "all", "category": "神经"},
    "肢体无力": {"departments": {"神经内科": 5, "急诊科": 4}, "urgency": 5, "population": "all", "category": "神经"},
    "言语不清": {"departments": {"神经内科": 5, "急诊科": 4}, "urgency": 5, "population": "all", "category": "神经"},
    # ---- 消化 / 泌尿 ----
    "腹痛": {"departments": {"消化内科": 4, "外科": 3, "急诊科": 2, "儿科": 1}, "urgency": 3, "population": "all", "category": "消化"},
    "腹泻": {"departments": {"消化内科": 5, "感染科": 2, "儿科": 2}, "urgency": 2, "population": "all", "category": "消化"},
    "恶心": {"departments": {"消化内科": 4}, "urgency": 1, "population": "all", "category": "消化"},
    "呕吐": {"departments": {"消化内科": 4, "儿科": 2, "急诊科": 1}, "urgency": 2, "population": "all", "category": "消化"},
    "黄疸": {"departments": {"消化内科": 4, "肝胆外科": 3}, "urgency": 3, "population": "all", "category": "消化"},
    "尿频尿急": {"departments": {"泌尿外科": 5, "肾内科": 2}, "urgency": 2, "population": "all", "category": "泌尿"},
    "腰痛": {"departments": {"骨科": 3, "泌尿外科": 3, "肾内科": 2}, "urgency": 2, "population": "all", "category": "泌尿"},
    "血尿": {"departments": {"泌尿外科": 5, "肾内科": 3}, "urgency": 3, "population": "all", "category": "泌尿"},
    # ---- 皮肤 / 外科 / 骨科 ----
    "皮疹": {"departments": {"皮肤科": 5, "儿科": 3, "急诊科": 1}, "urgency": 2, "population": "all", "category": "皮肤"},
    "瘙痒": {"departments": {"皮肤科": 5}, "urgency": 1, "population": "all", "category": "皮肤"},
    "红斑": {"departments": {"皮肤科": 5}, "urgency": 1, "population": "all", "category": "皮肤"},
    "水疱": {"departments": {"皮肤科": 5, "急诊科": 1}, "urgency": 2, "population": "all", "category": "皮肤"},
    "外伤": {"departments": {"外科": 5, "急诊科": 3}, "urgency": 3, "population": "all", "category": "外科"},
    "伤口出血": {"departments": {"外科": 5, "急诊科": 4}, "urgency": 4, "population": "all", "category": "外科"},
    "大出血": {"departments": {"急诊科": 5, "外科": 3}, "urgency": 5, "population": "all", "category": "外科"},
    "骨折": {"departments": {"骨科": 5, "外科": 3, "急诊科": 2}, "urgency": 4, "population": "all", "category": "外科"},
    # ---- 儿科 / 内分泌 / 全身 ----
    "哭闹不安": {"departments": {"儿科": 5}, "urgency": 2, "population": "child", "category": "儿科"},
    "发育迟缓": {"departments": {"儿科": 5}, "urgency": 1, "population": "child", "category": "儿科"},
    "多饮多尿": {"departments": {"内分泌科": 5, "肾内科": 2}, "urgency": 2, "population": "all", "category": "内分泌"},
    "消瘦": {"departments": {"内分泌科": 4, "消化内科": 2}, "urgency": 2, "population": "all", "category": "内分泌"},
    "乏力": {"departments": {"全科医学科": 4, "内分泌科": 1}, "urgency": 1, "population": "all", "category": "全身"},
}

# 口语化别名 -> 标准症状名
SYNONYMS: dict[str, str] = {
    "发烧": "发热", "拉肚子": "腹泻", "胸口痛": "胸痛", "心口痛": "胸痛",
    "喘不上气": "呼吸困难", "肚子痛": "腹痛", "晕倒": "意识障碍",
    "出疹子": "皮疹", "心慌": "心悸", "头疼": "头痛", "没力气": "乏力",
    "流鼻血": "伤口出血", "抽筋": "抽搐",
}


class SymptomOntology:
    """症状本体查询接口。"""

    def __init__(self, data: dict[str, dict] | None = None):
        self.data = {k: dict(v) for k, v in (data or SYMPTOM_DATA).items()}

    def has(self, name: str) -> bool:
        return self.normalize(name) in self.data

    def get(self, name: str) -> dict | None:
        """查询症状条目；不存在返回 None。"""
        return self.data.get(self.normalize(name))

    def add(self, name: str, departments: dict[str, float], urgency: int,
            population: str = "all", category: str = "其他") -> None:
        """新增或覆盖一个症状条目。"""
        self.data[name] = {
            "departments": dict(departments),
            "urgency": urgency,
            "population": population,
            "category": category,
        }

    def normalize(self, name: str) -> str:
        """别名归一化；同时去除首尾空白。"""
        key = (name or "").strip()
        return SYNONYMS.get(key, key)

    def normalize_many(self, names: list[str]) -> tuple[list[str], list[str]]:
        """批量归一化，返回（已认识到症状, 未识别症状）。去重且保持顺序。"""
        known: list[str] = []
        unknown: list[str] = []
        for raw in names:
            std = self.normalize(raw)
            if std in self.data:
                if std not in known:
                    known.append(std)
            elif raw and raw not in unknown:
                unknown.append(raw)
        return known, unknown

    def departments_for(self, name: str) -> dict[str, float]:
        entry = self.get(name)
        return dict(entry["departments"]) if entry else {}

    def urgency_of(self, name: str) -> int:
        entry = self.get(name)
        return entry["urgency"] if entry else 1

    def available_for(self, population: str) -> list[str]:
        """按人群筛选可用症状（adult / child）。"""
        return [
            name for name, entry in self.data.items()
            if entry["population"] in {"all", population}
        ]

    def related(self, name: str) -> list[str]:
        """同一 category 下的其他症状。"""
        entry = self.get(name)
        if not entry:
            return []
        return [
            other for other, item in self.data.items()
            if other != name and item["category"] == entry["category"]
        ]

    def all_symptoms(self) -> list[str]:
        return list(self.data)
