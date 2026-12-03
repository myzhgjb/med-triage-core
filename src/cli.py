"""CLI 演示入口：3 个模拟病例 → 分诊 → 科室推荐 + 紧急度 + 红旗告警。

用法：python -m src.cli demo
"""

from __future__ import annotations

import sys
from pathlib import Path

from .ontology import SymptomOntology
from .record import TriageRecord
from .triage import RedFlagRule, RedFlagRules, TriageEngine

LOG_PATH = Path(__file__).resolve().parent.parent / "logs" / "triage_records.json"

CASES = [
    {"name": "病例一：普通感冒", "symptoms": ["咳嗽", "咽痛", "鼻塞", "流涕"], "age": 28, "population": "adult"},
    {"name": "病例二：急性胸痛（红旗）", "symptoms": ["胸痛", "呼吸困难", "胸闷"], "age": 58, "population": "adult"},
    {"name": "病例三：儿童皮疹", "symptoms": ["皮疹", "发热"], "age": 5, "population": "child"},
]


def _line(n: int = 64) -> None:
    print("=" * n)


def _show(title: str, result) -> None:
    print(f"\n{title}")
    print(f"  输入症状: {', '.join(result.symptoms)}")
    if result.unknown:
        print(f"  未识别: {', '.join(result.unknown)}")
    print("  科室推荐（top3）:")
    for i, rec in enumerate(result.recommendations, 1):
        print(f"    {i}. {rec['department']:<8} 权重 {rec['score']:>5}  置信度 {rec['confidence']:>5}%")
    u = result.urgency
    print(f"  紧急度: {u.label}  |  {u.description}")
    print(f"    分级依据: {u.reason}")
    print(f"    处置建议: {u.advice}")
    if result.red_flags:
        print(f"  [红旗告警] {' / '.join(result.red_flags)}")
    print(f"  综合建议: {result.advice}")


def demo() -> None:
    _line()
    print("med-triage-core 智能分诊助手演示")
    _line()
    engine = TriageEngine()
    store = TriageRecord()

    # 1) 核心演示：3 个模拟病例
    print("\n[1] 三个模拟病例分诊")
    for case in CASES:
        result = engine.triage(
            case["symptoms"], age=case["age"], population=case["population"]
        )
        _show(case["name"], result)
        store.add(result, case["age"], case["population"])

    # 2) 别名归一化
    print("\n[2] 口语化症状别名归一化")
    onto = SymptomOntology()
    for raw in ["发烧", "胸口痛", "拉肚子", "没力气"]:
        print(f"  {raw:<6} -> {onto.normalize(raw):<6} 入本体: {onto.has(raw)}")
    r = engine.triage(["发烧", "头疼"], age=30)
    print(f"  分诊输入 ['发烧','头疼'] -> 归一化 {r.symptoms}，top1: "
          f"{r.recommendations[0]['department'] if r.recommendations else '无'}")

    # 3) 可配置红旗规则
    print("\n[3] 可配置红旗规则（命中即强制升级）")
    rules = RedFlagRules()
    rules.add(RedFlagRule("严重腹泻呕吐", ("腹泻", "呕吐"), 2, "警惕脱水与电解质紊乱"))
    e2 = TriageEngine(red_flags=rules)
    before = engine.triage(["腹泻", "呕吐"], age=30)
    after = e2.triage(["腹泻", "呕吐"], age=30)
    print(f"  默认规则: 紧急度 {before.urgency.label}，红旗 {before.red_flags}")
    print(f"  新增规则: 紧急度 {after.urgency.label}，红旗 {after.red_flags}")
    print(f"  移除规则: {rules.remove('严重腹泻呕吐')} -> 再次分诊 "
          f"{e2.triage(['腹泻','呕吐'], 30).urgency.label}")

    # 4) 记录统计
    print("\n[4] 分诊记录与统计")
    stats = store.stats()
    print(f"  记录总数: {stats['total']}")
    print(f"  科室分布: {stats['by_department']}")
    print(f"  急诊级别分布: {stats['by_urgency']}")
    print(f"  红旗命中: {stats['red_flag_count']} 例，其中 I/II 级 {stats['urgent_count']} 例")
    print(f"  平均 top1 置信度: {stats['avg_confidence']}%")
    path = store.save(LOG_PATH)
    print(f"  已持久化: {path}")
    print(f"  重新加载: {TriageRecord(LOG_PATH).load()} 条")

    print("\n演示完成。")


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "demo"
    if cmd == "demo":
        demo()
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
