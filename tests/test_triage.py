"""med-triage-core 单元测试：本体查询、打分排序、急诊分级、红旗、记录统计。

运行：python -m unittest discover -s tests -v
"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.cli import CASES  # noqa: E402
from src.ontology import SymptomOntology  # noqa: E402
from src.record import TriageRecord  # noqa: E402
from src.triage import (  # noqa: E402
    RedFlagRule,
    RedFlagRules,
    TriageEngine,
    UrgencyClassifier,
)

ROOT = Path(__file__).resolve().parent.parent


class TestOntologyQueries(unittest.TestCase):
    def test_get_and_weights(self):
        onto = SymptomOntology()
        self.assertTrue(onto.has("胸痛"))
        self.assertEqual(onto.urgency_of("胸痛"), 5)
        self.assertEqual(onto.departments_for("胸痛")["急诊科"], 5)
        self.assertIsNone(onto.get("不存在的症状"))
        self.assertFalse(onto.has("不存在的症状"))

    def test_alias_normalization(self):
        onto = SymptomOntology()
        self.assertEqual(onto.normalize("胸口痛"), "胸痛")
        self.assertEqual(onto.normalize("发烧"), "发热")
        self.assertTrue(onto.has("拉肚子"))
        self.assertEqual(onto.normalize_many(["发烧", "咳嗽", "火星病"]),
                         (["发热", "咳嗽"], ["火星病"]))

    def test_related_and_population(self):
        onto = SymptomOntology()
        self.assertIn("咳痰", onto.related("咳嗽"))
        self.assertIn("哭闹不安", onto.available_for("child"))
        self.assertIn("咳嗽", onto.all_symptoms())


class TestEngine(unittest.TestCase):
    def test_department_scoring_order(self):
        result = TriageEngine().triage(["咳嗽", "咳痰", "咽痛"], age=30)
        self.assertEqual(result.recommendations[0]["department"], "呼吸内科")
        self.assertGreater(
            result.recommendations[0]["score"], result.recommendations[1]["score"]
        )

    def test_top3_and_confidence(self):
        result = TriageEngine().triage(["胸痛", "呼吸困难", "胸闷"], age=58)
        self.assertEqual(len(result.recommendations), 3)
        total = sum(r["confidence"] for r in result.recommendations)
        self.assertLessEqual(total, 100.1)
        self.assertGreater(total, 90)

    def test_unknown_symptoms(self):
        result = TriageEngine().triage(["咳嗽", "外星病"], age=30)
        self.assertEqual(result.symptoms, ["咳嗽"])
        self.assertEqual(result.unknown, ["外星病"])

    def test_empty_input(self):
        result = TriageEngine().triage([], age=30)
        self.assertEqual(result.recommendations, [])
        self.assertEqual(result.urgency.level, 5)
        self.assertIn("全科", result.advice)


class TestUrgency(unittest.TestCase):
    def test_levels(self):
        clf = UrgencyClassifier()
        self.assertEqual(clf.classify([]).level, 5)
        self.assertEqual(clf.classify(["咳嗽", "咽痛", "鼻塞"]).level, 5)
        self.assertEqual(clf.classify(["骨折"]).level, 4)
        self.assertEqual(clf.classify(["咳嗽", "发热", "胸闷"]).level, 4)

    def test_redflag_force_escalation(self):
        engine = TriageEngine()
        mild = engine.triage(["胸闷"], age=58)
        severe = engine.triage(["胸痛", "呼吸困难", "胸闷"], age=58)
        self.assertEqual(mild.urgency.level, 5)  # 胸闷单独为 V 级
        self.assertEqual(severe.urgency.level, 1)  # 红旗强制提升为 I 级
        self.assertIn("胸痛伴呼吸困难", severe.red_flags)
        self.assertIn("急救", severe.advice)

    def test_configurable_rules(self):
        rules = RedFlagRules()
        engine = TriageEngine(red_flags=rules)
        base = engine.triage(["腹泻", "呕吐"], age=30).urgency.level
        rules.add(RedFlagRule("严重腹泻呕吐", ("腹泻", "呕吐"), 2, "警惕脱水"))
        hit = engine.triage(["腹泻", "呕吐"], age=30)
        self.assertEqual(hit.urgency.level, 2)
        self.assertIn("严重腹泻呕吐", hit.red_flags)
        self.assertTrue(rules.remove("严重腹泻呕吐"))
        self.assertFalse(rules.remove("严重腹泻呕吐"))
        self.assertEqual(engine.triage(["腹泻", "呕吐"], age=30).urgency.level, base)

    def test_pediatric_redflag(self):
        engine = TriageEngine()
        child = engine.triage(["皮疹", "发热"], age=5, population="child")
        adult = engine.triage(["皮疹", "发热"], age=30, population="adult")
        self.assertEqual(child.urgency.level, 2)
        self.assertIn("儿童皮疹伴发热", child.red_flags)
        self.assertEqual(adult.urgency.level, 5)
        self.assertEqual(adult.red_flags, [])


class TestRecord(unittest.TestCase):
    def test_stats(self):
        engine = TriageEngine()
        store = TriageRecord()
        for case in CASES:
            store.add(engine.triage(case["symptoms"], case["age"], case["population"]),
                      case["age"], case["population"])
        stats = store.stats()
        self.assertEqual(stats["total"], 3)
        self.assertEqual(stats["red_flag_count"], 2)
        self.assertEqual(stats["urgent_count"], 2)
        self.assertIn("V", stats["by_urgency"])
        self.assertGreater(stats["avg_confidence"], 0)
        self.assertEqual(len(store.last(2)), 2)

    def test_persistence(self):
        engine = TriageEngine()
        store = TriageRecord()
        store.add(engine.triage(["咳嗽"], 30), 30)
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            path = Path(tmp) / "records.json"
            store.save(path)
            loaded = TriageRecord(path)
            self.assertEqual(loaded.load(), 1)
            self.assertEqual(loaded.all()[0].symptoms, ["咳嗽"])
        empty = TriageRecord(ROOT / "logs" / "not_exists.json")
        self.assertEqual(empty.load(), 0)


if __name__ == "__main__":
    unittest.main()
