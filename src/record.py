"""分诊记录：持久化保存与统计（内存 + 可选 JSON 文件）。"""

from __future__ import annotations

import json
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

from .triage import TriageResult

LEVEL_TAG = {1: "I", 2: "II", 3: "III", 4: "IV", 5: "V"}


@dataclass
class RecordEntry:
    """一条分诊记录。"""

    id: str
    ts: str
    age: int
    population: str
    symptoms: list[str]
    top_department: str
    urgency_level: int
    red_flags: list[str]
    confidence: float


class TriageRecord:
    """分诊记录的增删查与统计。"""

    def __init__(self, path: str | Path | None = None):
        self.path = Path(path) if path else None
        self.records: list[RecordEntry] = []

    def add(self, result: TriageResult, age: int, population: str = "adult") -> RecordEntry:
        top = result.recommendations[0] if result.recommendations else None
        entry = RecordEntry(
            id=uuid.uuid4().hex[:8],
            ts=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            age=age,
            population=population,
            symptoms=list(result.symptoms),
            top_department=top["department"] if top else "未匹配",
            urgency_level=result.urgency.level if result.urgency else 5,
            red_flags=list(result.red_flags),
            confidence=top["confidence"] if top else 0.0,
        )
        self.records.append(entry)
        return entry

    def all(self) -> list[RecordEntry]:
        return list(self.records)

    def last(self, n: int = 5) -> list[RecordEntry]:
        return self.records[-n:]

    def stats(self) -> dict:
        """汇总统计：总数、科室分布、急诊级别分布、红旗命中数、平均置信度。"""
        if not self.records:
            return {"total": 0}
        by_dept: dict[str, int] = {}
        by_urgency: dict[str, int] = {}
        for r in self.records:
            by_dept[r.top_department] = by_dept.get(r.top_department, 0) + 1
            tag = LEVEL_TAG.get(r.urgency_level, str(r.urgency_level))
            by_urgency[tag] = by_urgency.get(tag, 0) + 1
        return {
            "total": len(self.records),
            "by_department": dict(sorted(by_dept.items(), key=lambda x: -x[1])),
            "by_urgency": dict(sorted(by_urgency.items())),
            "red_flag_count": sum(1 for r in self.records if r.red_flags),
            "urgent_count": sum(1 for r in self.records if r.urgency_level <= 2),
            "avg_confidence": round(
                sum(r.confidence for r in self.records) / len(self.records), 1
            ),
        }

    def save(self, path: str | Path | None = None) -> Path:
        """保存为 JSON 文件；未指定路径时使用构造时的 path。"""
        target = Path(path) if path else self.path
        if target is None:
            raise ValueError("未指定持久化路径")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps([asdict(r) for r in self.records], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return target

    def load(self, path: str | Path | None = None) -> int:
        """从 JSON 文件加载，返回记录条数。"""
        target = Path(path) if path else self.path
        if target is None or not target.exists():
            return 0
        data = json.loads(target.read_text(encoding="utf-8"))
        self.records = [RecordEntry(**item) for item in data]
        return len(self.records)

    def clear(self) -> None:
        self.records.clear()
