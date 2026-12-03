# med-triage-core — 智能分诊助手（核心实现）

> 用 Python 标准库实现一个基于症状本体的分诊引擎：科室 top3 推荐与置信度、急诊 I-V 级分类、可配置红旗规则强制升级、分诊记录持久化与统计。零第三方依赖，开箱即跑。

本项目属于「GitHub 简历贡献系列 · 医疗领域」，借鉴 openmed / AI-Healthcare-System 一类临床决策支持系统的思想：把症状与科室、紧急度组织成可查询知识，再用规则与打分把患者主诉转成可解释的分诊建议。这里抽取其核心工程内核，做成一个能读懂、能运行、能测试、能改的完整实现。

> ⚠️ 本项目仅用于工程教学与演示，权重与规则为经验值，任何分诊结果都不可用于真实临床决策。

## 一、它解决什么问题

| 痛点 | 本项目的解法 |
| --- | --- |
| 患者主诉口语化，科室难对应 | `SymptomOntology` 症状-科室-权重图谱 + 别名归一化 |
| 该挂哪个科、有没有更可能的科室 | `TriageEngine` 科室打分排序，返回 top3 与置信度 |
| 危急症状被普通症状淹没 | `RedFlagRules` 命中即强制升级到 I/II 级 |
| 紧急度说法不一 | `UrgencyClassifier` 统一为急诊 I-V 五级 + 处置建议 |
| 分诊过后无沉淀 | `TriageRecord` 持久化记录 + 统计分布 |

## 二、核心架构

```
  患者主诉（症状列表 + 年龄 + 人群）
        │
        ▼
  SymptomOntology：别名归一化 → 人群过滤 → 症状 → {科室: 权重}
        │
        ├──► TriageEngine：逐症状累加科室权重 → 排序 → top3 + 置信度
        │
        ├──► RedFlagRules：规则集匹配（含年龄条件），命中即强制升级
        │
        └──► UrgencyClassifier：红旗优先，否则按症状紧急度权重 → I~V 级
                    │
                    ▼
              TriageResult（科室推荐 + 紧急度 + 红旗告警 + 综合建议）
                    │
                    ▼
              TriageRecord（JSON 持久化 + 科室/级别/红旗统计）
```

关键设计：

- **纯 dict 知识图谱**：约 40 个症状覆盖内科、外科、急诊、儿科、皮肤科、神经、消化、耳鼻喉、泌尿、内分泌等；每个症状带科室权重、紧急度、适用人群与类别。
- **红旗优先**：`RedFlagRules` 是可增删的规则集，规则要求症状「全部命中」且满足年龄条件，命中后无论普通打分多低都强制提升到 I/II 级。
- **可解释置信度**：top3 置信度按科室权重占全部匹配权重的比例计算，用户能看到分数和百分比依据。
- **人群边界**：标注为 `child` 的症状（如「哭闹不安」）只会出现在儿科分诊中，成人输入自动过滤。

## 三、目录结构

```
med-triage/
├── src/
│   ├── __init__.py
│   ├── ontology.py   # SymptomOntology 知识图谱与别名
│   ├── triage.py     # TriageEngine / UrgencyClassifier / RedFlagRules
│   ├── record.py     # TriageRecord 持久化与统计
│   └── cli.py        # 三病例演示入口
├── tests/
│   ├── test_triage.py      # 13 项单元测试
│   └── make_screenshots.py # 截图生成脚本（需 Pillow）
├── screenshots/
│   ├── 01-cli-demo.png
│   └── 02-unit-tests.png
├── .gitignore
└── README.md
```

## 四、运行过程（本人实测，Windows + Python 3.13）

### 环境要求

仅需 Python 3.10+，无需 pip 安装任何包。生成截图时才需要 Pillow（可选）。

### 步骤 1：运行三病例分诊演示

```bash
cd med-triage
python -m src.cli demo
```

实际输出见截图 `screenshots/01-cli-demo.png`：

![CLI 演示](screenshots/01-cli-demo.png)

演示依次完成四件事，以下为实测摘录：

1. 三个模拟病例分诊（普通感冒 / 急性胸痛 / 儿童皮疹）

```
病例二：急性胸痛（红旗）
  输入症状: 胸痛, 呼吸困难, 胸闷
  科室推荐（top3）:
    1. 急诊科      权重  12.0  置信度  36.4%
    2. 心血管内科    权重  11.0  置信度  33.3%
    3. 呼吸内科     权重  10.0  置信度  30.3%
  紧急度: I 级 · 濒危
    分级依据: 红旗命中：胸痛伴呼吸困难、急性冠脉综合征风险、呼吸困难
  [红旗告警] 胸痛伴呼吸困难 / 急性冠脉综合征风险 / 呼吸困难

病例三：儿童皮疹
  紧急度: II 级 · 危重   [红旗告警] 儿童皮疹伴发热
```

2. 口语别名归一化：`发烧→发热`、`胸口痛→胸痛`、`拉肚子→腹泻`
3. 可配置红旗规则：新增「严重腹泻呕吐」后由 V 级升为 II 级，删除后回到 V 级
4. 分诊记录统计：

```
记录总数: 3
科室分布: {'耳鼻喉科': 1, '急诊科': 1, '儿科': 1}
急诊级别分布: {'I': 1, 'II': 1, 'V': 1}
红旗命中: 2 例，其中 I/II 级 2 例
平均 top1 置信度: 42.7%
已持久化: logs/triage_records.json  重新加载: 3 条
```

### 步骤 2：运行单元测试

```bash
python -m unittest discover -s tests -v
```

实际输出见截图 `screenshots/02-unit-tests.png`：

![单元测试](screenshots/02-unit-tests.png)

13 项测试全部通过，覆盖：本体查询与权重、别名归一化、相关症状与人群筛选、科室打分排序、top3 置信度、未知症状、空输入、I-V 分级边界、红旗强制升级、规则可配置增删、儿童红旗、记录统计、JSON 持久化往返。

### 步骤 3：在代码中调用

```python
from src.triage import TriageEngine
from src.record import TriageRecord

engine = TriageEngine()
result = engine.triage(["发烧", "胸痛"], age=60)
print(result.to_dict())       # 完整结构化结果
print(result.recommendations) # 科室 top3 + 置信度
print(result.urgency.label)   # 急诊级别
TriageRecord("logs/records.json").add(result, 60).save()
```

### 步骤 4：重新生成截图（可选）

```bash
pip install pillow
python tests/make_screenshots.py
```

脚本复用真实 CLI / unittest 输出渲染 PNG，字体 `C:/Windows/Fonts/msyh.ttc`，中文不会变成方块。

## 五、和原版的差距

这是教学向精简实现，刻意省略了：

- 真实临床决策支持系统依赖的大规模医学知识库、模型推理与循证指南；
- NLP 实体抽取（本项目接收已结构化的症状列表，只做别名归一化，不做自由文本 NER）；
- 电子病历对接、医生反馈闭环与权限审计。

保留的是核心思想——**知识图谱 + 可解释打分 + 红旗优先 + 分级处置**，代码约 600 行，适合作为临床决策支持 / 分诊类项目的入口。

## 六、许可

MIT — 可自由使用、修改、商用。
