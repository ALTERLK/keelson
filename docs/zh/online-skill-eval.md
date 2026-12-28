# 在线 Skills 评测

`/skill-eval` 用真实使用中留下的记录检查每个 Skill：历史回复是否符合这个 Skill 写明的要求，后来有没有被检索和使用。规则没有通过时，它还会生成候选改法并试跑。所有结果只写进评测产物，不会改写、删除或归档正在使用的 `SKILL.md`。

代码在 `keelson/online_skill_eval.py`。

| 名词 | 含义 |
|------|------|
| `provenance` | 来源记录：这个 Skill 从哪段对话来，当时做了什么决定 |
| `usage stats` | 使用统计：被检索、被判为相关、被实际使用的次数 |
| `replay` | 从历史对话里整理出来的评测样本 |
| `rule` | 从 Skill 文本里得到的一条检查要求 |
| `LLM judge` | 让模型判断一条回复是否满足一条规则 |
| `lineage` | 同一个 Skill 的来源、样本、规则、使用统计和评测记录合起来的一条主线 |
| `champion` | 本地评测记录里表现最好的健康版本 |

## 流程

![在线 Skills 评测架构](../assets/architecture/14-online-skill-eval-llm-judge.svg)

![在线 Skills 评测流程图](../assets/architecture/15-online-skill-eval-flow.svg)

```text
读取 provenance、usage stats 和当前的 Skills，按 Skill 名称归成 lineage
  -> 把历史对话整理成 replay 样本，写入样本池
  -> 从 SKILL.md 得到检查规则
  -> 用规则检查样本里的历史回复
  -> 有规则没通过时，生成候选改法，重新生成回复再评一次
  -> 结合检索和使用统计，给出状态
  -> 判断能否记为 champion，写出报告
```

## 运行

在终端界面里：

```text
/skill-eval
```

或者直接运行模块：

```text
python -m keelson.online_skill_eval
```

| 路径 | 能否调用模型 | LLM judge 规则和候选改法 | 适用场景 |
|------|--------------|--------------------------|----------|
| `/skill-eval` | 能（`agent._build_side_query(max_tokens=2400)`） | 有 | 人工查看 |
| 直接运行模块 | 不能 | 没有，只跑程序化规则 | 本地快速检查、脚本 |

只要报告、不写任何文件：

```python
evaluate_online_skill_evolution(write_report=False, write_artifacts=False)
```

## 输入

数据目录是 `.keelson/skill-evolution/`：

| 文件 | 内容 |
|------|------|
| `online_provenance.jsonl` | 每次在线沉淀的原始事件：action、skill、messages、decision、error |
| `online_skill_provenance.json` | 按 Skill 聚合的来源索引 |
| `skill_usage_stats.json` | 检索、相关、使用次数 |
| `usage.jsonl` | create、invoke、feedback、evolve、prune 等生命周期事件 |
| `history/*.jsonl` | Skill 每次演化前的快照 |

当前的 Skills 由 `keelson/skills.py::discover_skills()` 从 `~/.keelson/skills/` 和 `<project>/.keelson/skills/` 读取。

在上面任何一处出现过的 Skill 都会进报告。只存在 `SKILL.md`、没有样本也没有使用记录的 Skill 标为 `unobserved`；有记录但 `SKILL.md` 已经不在的，用记录里的说明代替正文，得到的规则会少一些。

项目没有单独的 Skill ID，lineage 按名称生成：`"skill-" + sha1({"name": skill_name})[:16]`。

## Replay 样本

样本来自 `online_provenance.jsonl` 和 `online_skill_provenance.json` 的 `sources`，是当时真实发生的一段对话：

```json
{
  "sample_id": "...",
  "source_type": "online_log",
  "split": "mutate_dev",
  "time": "...",
  "action": "add",
  "ok": true,
  "latest_user": "...",
  "latest_assistant": "...",
  "messages": []
}
```

- 只保留 `user` 和 `assistant` 消息；没有用户消息的片段不要。
- `sample_id` 由 Skill 名称和对话内容算出，同一段对话只留一份。
- 样本写入 `online-eval/datasets/<lineage_id>/replay_pool.jsonl`，以后每次评测都并入新样本。固定的样本池让多次评测可以互相比较。

`split` 决定样本的用途，由 `sample_id` 稳定算出：约 75% 是 `mutate_dev`（日常观察、挑选候选改法），约 25% 是 `promotion_test`（判断能否晋级）。有 2 条以上样本时，两类各至少 1 条；只有 1 条时归入 `mutate_dev`。

## 规则

规则由本地代码根据 Skill 的 `name`、`description`、`when_to_use`、`instructions` 和 `tags` 生成，每个 Skill 最多 8 条。

| rule_id | 类型 | 硬规则 | 何时生成 | 检查什么 |
|---------|------|--------|----------|----------|
| `response_nonempty` | 程序 | 是 | 总是 | 回复不为空 |
| `skill_instruction_alignment` | LLM judge | 否 | 能调用模型且 Skill 有可读文本 | 回复是否符合 Skill 的整体要求 |
| `must_cite_sources` | 程序 | 是 | “引用来源”“标注来源”“cite sources”等 | 有 URL、Markdown 链接或来源标签 |
| `paragraph_limit` | 程序 | 是 | “不超过 N 段”“at most N paragraph”等 | 段落数不超过 N |
| `lead_with_conclusion` | 程序 | 否 | “先给结论”“bottom line first”等 | 首段像结论，或不超过 100 个字符 |
| `json_parseable` | 程序 | 是 | “JSON”“结构化输出” | `json.loads()` 能解析 |
| `markdown_table` | 程序 | 否 | “表格”“markdown table” | 有 Markdown 表格 |
| `no_unfounded_claims` | LLM judge | 否 | 能调用模型，且写了“不要幻觉”“不确定就说”“do not hallucinate”等 | 没有无依据的断言 |
| `uncertainty_marked` | 程序 | 否 | 同上，但不能调用模型 | 回复里有表示不确定的词 |

每条规则在每个样本上得到一次判断。硬规则通过记 2 分，其他规则通过记 1 分，没通过记 0 分。汇总里有总分、按样本平均的分数、通过率、硬规则失败数，以及只算 `promotion_test` 样本的通过率和硬规则失败数。

### LLM judge

LLM judge 只判断历史回复是否满足一条规则，不重新回答用户的问题，也不会增加规则。它收到：

```json
{
  "requirement": "Avoid unfounded claims and state uncertainty when needed.",
  "skill_name": "...",
  "latest_user_message": "...",
  "response": "..."
}
```

必须返回：

```json
{"pass": true, "reason": "short reason"}
```

调用失败或返回的不是 JSON 时，按没通过记录，评测继续。没有样本的 Skill 会有 LLM 规则，但不会调用模型。

### 候选改法

只在 `/skill-eval` 里、并且有样本时进行：

1. 针对没通过的规则（全部通过时取 LLM judge 规则），在 Skill 正文后面补上对应的要求；有规则没通过时，再让模型改写一版。
2. 去掉重复的，最多试 4 个。每个都在 `mutate_dev` 样本上重新生成回复，用同一组规则评分。
3. 得分最高的一个再到 `promotion_test` 样本上评一次。

## 状态

使用统计换算成三个比例：

```text
relevance_rate = relevant / retrieved
used_rate = used / retrieved
used_when_relevant_rate = used / relevant
```

| 状态 | 含义 |
|------|------|
| `pruned` | 因长期不用已被归档 |
| `unobserved` | 没有样本，也没有检索记录 |
| `incubating` | 有记录，但样本、`promotion_test` 样本或检索次数不够 |
| `watch` | 数据够了，但有硬规则失败，或者规则通过率、相关率、使用率低于门槛 |
| `healthy` | 全部达到门槛 |

按表中的顺序判断，先满足哪个就是哪个。数据不够时停在 `incubating`，不会因为少数样本碰巧通过就算健康。

| 门槛 | 默认值 |
|------|--------|
| `DEFAULT_MIN_REPLAY_SAMPLES` | `2` |
| `DEFAULT_MIN_PROMOTION_TESTS` | `1` |
| `DEFAULT_MIN_RETRIEVED` | `5` |
| `DEFAULT_MIN_USED_RATE` | `0.2` |
| `DEFAULT_MIN_RELEVANCE_RATE` | `0.35` |
| `DEFAULT_MIN_RULE_PASS_RATE` | `0.8` |

## Champion

状态为 `healthy` 的 Skill 才能记为 champion。通常拿当前版本去比；如果最好的候选改法在 `mutate_dev` 样本上至少高出 0.01 分、硬规则失败不增加，并且在 `promotion_test` 样本上评过，就拿这个候选改法去比。

已有 champion 时，新的必须满足：

```text
candidate.average_score >= champion.average_score + DEFAULT_MIN_SCORE_DELTA   # 0.01
candidate.hard_failures <= champion.hard_failures
```

champion 只是一条本地记录，用作以后比较的基准，不会发布，也不会回滚正在使用的 Skill。

## 输出

报告写到 `.keelson/skill-evolution/online_eval_report.json`，顶层有 `methodology`、`llm_judge`、`thresholds`、`aggregate`、`skills` 和 `recent_failures`。其他文件都在 `.keelson/skill-evolution/online-eval/`：

| 文件 | 内容 |
|------|------|
| `datasets/<lineage_id>/replay_pool.jsonl` | 样本池 |
| `evals/<lineage_id>/eval_spec.json` | 这个 Skill 的规则 |
| `runs/<lineage_id>/<run_id>/outputs.jsonl` | 被评的回复：历史回复和候选改法生成的回复 |
| `runs/<lineage_id>/<run_id>/judgments.jsonl` | 每条规则在每个样本上的判断 |
| `runs/<lineage_id>/<run_id>/summary.json` | 本次的状态、分数和晋级结果 |
| `champions.json` | 所有 champion 的索引 |
| `champions/<lineage_id>/champion.json`、`SKILL.md` | 一个 Skill 的 champion 记录和对应正文 |

`run_id` 的格式是 `YYYYMMDDTHHMMSSZ-<lineage_id 的后几位>`。

## 看懂终端摘要

下面是一次输出，Skill 名称已替换，省略了两个情况相似的 Skill：

```text
Online skill eval:
  data_dir=/path/to/project/.keelson/skill-evolution
  aggregate: ingests=8, ok_rate=100.0%, candidate_events=1, acceptance_rate=100.0%, replay_samples=1, rule_pass_rate=50.0%, llm=on, llm_rules=4, llm_judgments=1, llm_pass_rate=0.0%, candidates=1
  actions: none=7, add=1, merge=0, discard=0, failed=0, denied=0
  statuses: incubating=3, unobserved=1
  champion_statuses: incubating=3, unobserved=1
  skills:
    formal-report: status=incubating, replay=1 (test=0), rules=2, llm_rules=1, llm_judgments=1, candidates=1, best_candidate_score=3.00, rule_pass=50.0%, hard_failures=0, retrieved=2, used_rate=50.0%, champion=incubating - only 1 replay sample(s); only 0 promotion-test sample(s); only 2 retrieval judgment(s); failures: skill_instruction_alignment: Response fails to deliver a ~500-word formal report as requested; it includes clarifying questions and a draft exceeding the word limit.
    ...
    code-review: status=unobserved, replay=0 (test=0), rules=2, llm_rules=1, llm_judgments=0, candidates=0, best_candidate_score=0.00, rule_pass=0.0%, hard_failures=0, retrieved=0, used_rate=0.0%, champion=unobserved - no online replay or usage signal yet
  report_file=/path/to/project/.keelson/skill-evolution/online_eval_report.json
```

- 一共记录了 8 次在线沉淀，其中 1 次新增了 Skill，其余 7 次没有改动。
- 只有 1 条样本，所以 4 条 LLM 规则里只执行了 1 次判断（`llm_judgments=1`）。
- `formal-report` 的 2 条规则通过了 1 条：回复不为空，但 LLM judge 认为回复没有按要求交付约 500 字的正式报告，所以 `rule_pass=50.0%`。
- 它只有 1 条样本、没有 `promotion_test` 样本、只被检索 2 次，所以是 `incubating`。行尾写的就是这些原因。
- `code-review` 没有样本，也没有检索记录，所以是 `unobserved`。
- 没有 Skill 达到 `healthy`，所以也没有 champion。

`llm=off` 表示这次不能调用模型，只执行了程序化规则。`llm=on` 而 `llm_judgments=0` 表示有 LLM 规则，但没有样本可评。

排列顺序是 `watch`、`incubating`、`unobserved`、`pruned`、`healthy`；同一状态里，样本和检索次数多的在前。最多列出 20 个 Skill，完整内容在报告文件里。

## 不做的事

- 不会自动覆盖、删除或归档当前的 `SKILL.md`。
- 不让模型临时编规则，也不从用户反馈或失败样本里归纳新规则。
- 不读取单独的 `eval.yaml`、`rules.json` 之类的配置文件。
