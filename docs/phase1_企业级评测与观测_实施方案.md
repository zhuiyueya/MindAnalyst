# Phase 1 评测与观测实施方案

## 1. 文档目标

本文档给出一版适合当前项目阶段的、可直接落地的 Phase 1 实施方案。

这份方案只聚焦：

- Agent / RAG 观测
- Route / Retrieval / Answer / Citation 可追踪
- Eval 数据集
- Prompt / Strategy / Model 版本记录
- 失败样本回流

这份方案明确不追求“重型企业平台化”，而是追求：

- 现在就能落地
- 对当前项目侵入小
- 后面还能继续扩展

---

## 2. 适用范围

本方案覆盖：

- `/api/v1/chat`
- route
- query rewrite
- retrieval
- rerank
- answer generation
- verification
- citation output

本方案不覆盖：

- 全站基础设施监控
- Kubernetes 统一观测
- 多服务 trace
- 全量 BI 数仓
- 多模态链路

---

## 3. 方案结论

当前项目最适合的落地方案是：

### 保留

- 应用内结构化日志
- PostgreSQL 观测表
- Langfuse
- 本地 / 项目内 eval 数据集
- 失败样本回流机制

### 暂不引入

- Grafana
- ClickHouse
- OpenTelemetry
- OpenTelemetry Collector

原因很简单：

- 你当前主要需要的不是“企业基础设施级监控”
- 而是“Agent / RAG 质量可观测、可评测、可回流”

所以当前阶段最轻、最合适的架构是：

```text
FastAPI App
  -> PostgreSQL（业务数据 + 观测数据）
  -> Langfuse（LLM trace / prompt / eval）
  -> LLM Provider
  -> MinIO
```

---

## 4. 最终选型

本方案直接采用以下组合：

### 4.1 业务数据与观测数据

- `PostgreSQL`

用途：

- 保留业务主数据
- 增加 Agent / RAG 观测表
- 增加 eval case / failure case / experiment run 表

### 4.2 LLM / Agent 观测平台

- `Langfuse`

用途：

- route / rewrite / retrieval / answer 过程 trace
- prompt 版本管理
- 模型调用记录
- 评测结果挂载
- 失败案例定位

### 4.3 项目内评测数据

- `evals/` 目录下 JSONL 数据集

用途：

- route eval
- retrieval eval
- answer eval
- citation eval

---

## 5. 为什么选 Langfuse

对当前项目来说，Langfuse 的价值主要在这几件事：

1. 它比自己从零搭一套 LLM 观测后台更省事
2. 它比只打数据库日志更适合看 prompt / trace / model / response
3. 它比 Phoenix 更适合你后面长期做 prompt、dataset、eval 管理
4. 它不会像 Grafana / OTel 这套一样让你现在就背上太重的基础设施包袱

如果后面项目变大，再考虑：

- 接入 OTel
- 引入 Grafana
- 接入更统一的平台观测

但现在没必要。

---

## 6. 当前阶段目标架构

## 6.1 逻辑结构

```text
Client
  -> FastAPI /api/v1/chat
      -> Route
      -> Rewrite
      -> Retrieval
      -> Rerank
      -> Answer
      -> Verification
      -> Citation Build

FastAPI App
  -> PostgreSQL
  -> Langfuse
  -> LLM Provider
  -> MinIO
```

## 6.2 数据去向

### PostgreSQL 负责

- 结构化业务日志
- 观测结果表
- eval case
- failure case
- experiment run

### Langfuse 负责

- LLM trace
- prompt / model / version
- route / rewrite / retrieval / answer 流程观察
- 人工分析单次请求

---

## 7. 需要保留的观测点

以下观测点必须保留。

### 7.1 Route

记录：

- 原始 query
- route intent
- evidence_level
- need_decomposition
- need_verification
- answer_mode
- filters
- route source
- route version

### 7.2 Rewrite

记录：

- original query
- rewritten query
- multi-query variants
- hyde_enabled
- decomposition_enabled
- content_type_prior

### 7.3 Retrieval

记录：

- retrieval strategy
- retrieval layer
- top_k
- filters
- retrieved ids
- retrieved layers
- candidate_count
- final_count
- recursive_enabled

### 7.4 Rerank

记录：

- rerank strategy
- rerank stage
- rerank model
- input_count
- output_count

### 7.5 Answer

记录：

- answer_mode
- answer text
- groundedness score
- verification status
- abstain flag
- conflict flag
- citation_count
- model version
- prompt version

### 7.6 Citation

记录：

- citation index
- source type
- summary_id
- content_id
- segment_id 或 segment range
- title
- url
- tag

---

## 8. PostgreSQL 表设计

当前阶段建议直接新增 6 张表。

## 8.1 `rag_request_log`

用途：

- 记录一条完整 chat 请求的总览

建议字段：

- `id`
- `request_id`
- `session_id`
- `author_id`
- `query`
- `route_intent`
- `evidence_level`
- `answer_mode`
- `difficulty_level`
- `route_version`
- `retrieval_version`
- `rerank_version`
- `answer_version`
- `prompt_profile_version`
- `model_name`
- `status`
- `latency_ms`
- `cost_total`
- `created_at`

## 8.2 `rag_route_log`

用途：

- 单独记录 route 决策

建议字段：

- `id`
- `request_id`
- `query`
- `intent`
- `evidence_level`
- `need_decomposition`
- `need_verification`
- `answer_mode`
- `filters_json`
- `route_source`
- `route_confidence`
- `route_version`
- `created_at`

## 8.3 `rag_retrieval_log`

用途：

- 记录 retrieval 与 rerank 前后的关键信息

建议字段：

- `id`
- `request_id`
- `retrieval_strategy`
- `retrieval_layer`
- `query_original`
- `query_rewritten`
- `query_variants_json`
- `top_k`
- `filters_json`
- `candidate_count`
- `final_count`
- `retrieved_ids_json`
- `retrieved_layers_json`
- `rerank_strategy`
- `rerank_model`
- `rerank_stage`
- `created_at`

## 8.4 `rag_answer_log`

用途：

- 记录回答、验证、拒答等信息

建议字段：

- `id`
- `request_id`
- `answer_mode`
- `answer_text`
- `groundedness_score`
- `verification_status`
- `unsupported_sentence_count`
- `abstain_flag`
- `conflict_flag`
- `citation_count`
- `created_at`

## 8.5 `rag_eval_case`

用途：

- 保存评测集样本，也可以配合文件使用

建议字段：

- `id`
- `eval_type`
- `case_key`
- `input_json`
- `expected_json`
- `tags_json`
- `enabled`
- `created_at`

### `eval_type` 建议枚举

- `router`
- `retrieval`
- `answer`
- `citation`

## 8.6 `rag_failure_case`

用途：

- 保存失败样本和归因

建议字段：

- `id`
- `request_id`
- `failure_type`
- `root_cause`
- `detail_json`
- `added_to_eval`
- `added_to_prompt_samples`
- `created_at`

---

## 9. Langfuse 接入方案

## 9.1 接入范围

Langfuse 只接入 Agent / RAG 主链路，不接入全系统。

必须记录的 span / step：

- `chat.request`
- `route.decision`
- `rewrite.query`
- `retrieval.run`
- `rerank.run`
- `answer.generate`
- `answer.verify`
- `citation.build`

## 9.2 Langfuse 每步需要带的元数据

每一步至少带：

- `request_id`
- `author_id`
- `query`
- `route_version`
- `retrieval_version`
- `rerank_version`
- `answer_version`
- `prompt_profile_version`
- `model_name`

## 9.3 Langfuse 中要重点看什么

Langfuse 主要用于看：

- prompt 是否合理
- route 是否正确
- rewrite 是否把 query 改坏了
- retrieval 召回了什么
- rerank 是否把结果排歪了
- answer 是否答非所问
- verification 是否触发

也就是说，Langfuse 不是“日志存储替代品”，而是“LLM 调试与评测平台”。

---

## 10. Eval 数据集实施方案

所有评测文件建议放在：

- `evals/phase1/`

文件建议：

- `router_eval.jsonl`
- `retrieval_eval.jsonl`
- `answer_eval.jsonl`
- `citation_eval.jsonl`

## 10.1 `router_eval.jsonl`

示例：

```json
{"id":"router_001","query":"作者对内卷的核心观点是什么","author_id":"xxx","expected_intent":"opinion_summary","expected_evidence_level":"summary_chunk","expected_need_verification":true,"expected_answer_mode":"evidence_first"}
```

## 10.2 `retrieval_eval.jsonl`

示例：

```json
{"id":"retrieval_001","query":"作者在哪些视频反复讲过电池思维","author_id":"xxx","expected_content_ids":["c1","c2"],"expected_summary_ids":["s1","s2"],"expected_layers":["summary_short","summary_chunk"]}
```

## 10.3 `answer_eval.jsonl`

示例：

```json
{"id":"answer_001","query":"作者认为摆脱内耗最关键的做法是什么","author_id":"xxx","reference_answer":"......","must_include":["行动","减少空想"],"must_not_hallucinate":true}
```

## 10.4 `citation_eval.jsonl`

示例：

```json
{"id":"citation_001","query":"作者有没有提到朋友圈焦虑","author_id":"xxx","expected_supporting_content_ids":["c3"],"expected_supporting_summary_ids":["s9"]}
```

---

## 11. 评测运行方式

## 11.1 离线评测命令

建议项目内增加一组脚本，例如：

- `python scripts/eval_router.py`
- `python scripts/eval_retrieval.py`
- `python scripts/eval_answer.py`
- `python scripts/eval_citation.py`

这些脚本的职责是：

- 读取 JSONL
- 调用当前系统或核心模块
- 输出结果到文件
- 汇总指标

## 11.2 评测输出

建议每次评测输出：

- 本次运行版本信息
- 每条 case 的结果
- 总体指标
- 与上次基线的差异

---

## 12. 失败样本回流实施方案

## 12.1 失败样本来源

失败样本主要来自：

- route 错误
- retrieval 错误
- answer 幻觉
- citation 不支持答案
- 用户反馈不满意

## 12.2 回流规则

一条请求进入 `rag_failure_case` 的条件可以是：

- route 评估失败
- verification 失败
- groundedness 低于阈值
- abstain 应触发但未触发
- citation 数量为 0 且本该有证据
- 用户明确给出负反馈

## 12.3 回流后的用途

回流后的失败样本必须进入至少一个地方：

- eval 数据集
- prompt 样本库
- route 对比样本集
- retrieval 对比样本集

---

## 13. 版本管理实施方案

必须记录这些版本：

- `route_version`
- `rewrite_version`
- `retrieval_version`
- `rerank_version`
- `answer_version`
- `prompt_profile_version`
- `model_name`

要求：

- 每次策略改动都必须变更版本
- 每次评测都必须记录版本
- 每次日志都必须带版本

---

## 14. 轻量仪表盘需求

当前阶段不做 Grafana，也仍然需要看板。  
建议先做两种最轻量方式：

### 14.1 后台管理页或简易内部页面

至少展示：

- 最近请求量
- route 分布
- 平均 latency
- groundedness 均值
- abstain rate
- verification fail rate
- 失败样本数量

### 14.2 SQL 报表

先基于 PostgreSQL 直接做：

- route 错误统计
- retrieval 命中率统计
- answer 失败统计
- citation 缺失统计
- 成本统计

也就是说，当前阶段可以先用：

- Langfuse 看 trace
- PostgreSQL + SQL 看聚合结果

不需要先引入更重的看板系统。

---

## 15. SLO 建议

当前阶段先定义轻量 SLO：

- chat 请求成功率：`> 99%`
- 平均响应时长：`< 8s`
- route 评测正确率：持续上升
- retrieval recall@k：持续上升
- groundedness：持续上升
- citation accuracy：持续上升

说明：

当前阶段不要过度追求绝对值，先重点建立趋势可见性。

---

## 16. 实施顺序

建议按照下面顺序直接开工。

### 第 1 步

- 新增 PostgreSQL 观测表
- 接入 Langfuse

### 第 2 步

- 在 `/api/v1/chat` 主链路加 route / retrieval / answer / verification / citation 埋点

### 第 3 步

- 建 `router_eval.jsonl`
- 建 `retrieval_eval.jsonl`
- 建 `answer_eval.jsonl`
- 建 `citation_eval.jsonl`

### 第 4 步

- 增加 4 个评测脚本
- 输出指标汇总

### 第 5 步

- 增加失败样本表
- 增加失败样本回流逻辑

### 第 6 步

- 增加策略版本字段
- 所有日志和 Langfuse trace 都带版本

### 第 7 步

- 做一个轻量内部看板或 SQL 报表页面

---

## 17. 验收标准

这一阶段完成后，必须满足以下条件：

### 17.1 观测

- 任意一条 chat 请求都能查到：
  - route
  - rewrite
  - retrieval
  - rerank
  - answer
  - verification
  - citation

### 17.2 评测

- 4 类 eval 数据集存在
- 4 类 eval 脚本可运行
- 可以得到基础指标输出

### 17.3 治理

- 所有策略有版本号
- 失败样本可回流
- 失败样本能被重新用于 prompt / route / retrieval 优化

### 17.4 可用性

- 不引入新的重型基础设施
- 当前团队可以自己维护
- 后续可以继续扩展而不推翻现有方案

---

## 18. 最终结论

对当前项目来说，真正合适的落地方案不是“大一统企业观测平台”，而是：

- 用 `PostgreSQL` 存结构化观测数据
- 用 `Langfuse` 看 LLM / Agent / RAG trace
- 用 `evals/` 数据集和项目内脚本跑离线评测
- 用 `failure_case` 回流形成持续优化闭环

这套方案现在就能做，成本低，侵入小，而且足够支撑后续 agent / RAG 优化迭代。
