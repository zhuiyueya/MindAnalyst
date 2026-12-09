# Phase 1 企业级评测与观测方案

## 1. 文档目标

本文档针对 [agent_rag_优化顺序排期.md](/Users/chasemoon/AllCode/PyCode/Mind-Analyst/docs/agent_rag_优化顺序排期.md) 中的第一阶段内容，给出一版面向商业化、企业级落地的详细方案。

本方案覆盖的范围是：

- `router eval`
- `retrieval eval`
- `answer eval`
- `citation eval`
- 统一日志 schema
- 主链路埋点
- 基线指标
- 策略版本化
- 失败样本回流
- 日志驱动的失败归因与样本回流闭环
- 在线实验日志
- 难度评估日志

本方案目标不是做一个“能跑”的 demo，而是建设一套可直接服务于商业化产品、企业客户和持续迭代的 LLM 质量与观测底座。

---

## 2. 商业化目标

这套底座需要同时满足以下要求：

### 2.1 产品目标

- 支持稳定的线上 RAG / Agent 服务
- 支持多轮会话、作者范围、任务类型、模型版本的质量对比
- 能快速定位错误来源
- 能明确评估每次改动到底有没有收益

### 2.2 工程目标

- 统一 trace / log / metric
- 统一评测数据和策略版本
- 支持线上与离线统一分析
- 支持灰度、A/B、回滚

### 2.3 企业目标

- 可自建 / 私有化 / 混合部署
- 可做权限隔离
- 可满足审计与留痕
- 可满足数据脱敏与合规要求
- 可支持多环境：dev / staging / prod

### 2.4 商业运营目标

- 可量化质量提升
- 可量化延迟变化
- 可量化成本变化
- 可量化不同模型 / prompt / route 策略 ROI

---

## 3. 建设原则

### 3.1 统一观测标准优先

不要为不同模块各自造日志格式。  
统一使用 `OpenTelemetry + 统一业务事件 schema`，把 trace、log、metric 串起来。

### 3.2 平台解耦优先

应用侧只负责：

- 埋点
- 打标签
- 发送 OTLP / 结构化事件

不要把平台能力直接硬编码进业务逻辑。  
这样后续无论接 Phoenix、Langfuse、LangSmith、Grafana 栈，都不需要大规模重写代码。

### 3.3 先可观测，再自动化

先让系统“看得见”，再做：

- 自动评测
- 自动回流
- 自动实验
- 自动优化

### 3.4 生产与实验隔离

生产数据、实验数据、评测数据要逻辑隔离：

- 生产 trace
- 离线 eval trace
- A/B trace
- 回归测试 trace

避免混淆。

---

## 4. 企业级目标架构

推荐采用四层架构：

### 4.1 应用埋点层

接入位置：

- API 入口
- route
- query rewrite
- retrieval
- rerank
- answer generation
- verification
- citation output

产出数据：

- trace
- log
- metric
- business event

### 4.2 采集与路由层

推荐使用：

- OpenTelemetry SDK
- OpenTelemetry Collector

Collector 负责：

- 接收 traces / logs / metrics
- 统一 enrich
- 统一脱敏
- 转发到多个后端

### 4.3 观测与评测平台层

推荐按功能拆分：

- LLM tracing / eval 平台
- 通用 observability 平台
- 数据仓库 / 分析平台

### 4.4 分析与治理层

负责：

- 失败归因
- 数据集沉淀
- prompt / route / retrieval 对比
- 成本与延迟治理
- A/B 分析

---

## 5. 推荐平台选型

## 5.1 推荐的企业级组合

### 方案 A：开源优先、自建优先

推荐组合：

- `OpenTelemetry + OpenTelemetry Collector`
- `Langfuse` 或 `Phoenix`
- `Grafana + Loki + Tempo + Prometheus`
- `PostgreSQL / ClickHouse` 作为事件分析存储

适用场景：

- 强调私有化部署
- 强调数据控制权
- 预算受控
- 愿意投入 DevOps / 平台工程能力

优势：

- 可控性强
- 锁定风险低
- 适合企业私有化

代价：

- 需要自己运维
- 需要自己搭权限、报表、治理流程

### 方案 B：商业化 SaaS / 半托管优先

推荐组合：

- `OpenTelemetry + OpenTelemetry Collector`
- `LangSmith` 或 `Langfuse Cloud`
- `Datadog / Grafana Cloud / New Relic` 监控通用系统指标
- 数仓用于业务分析

适用场景：

- 追求上线速度
- 团队不想维护太多平台
- 可接受 SaaS 费用

优势：

- 上线快
- 平台功能较完整
- UI 和实验能力成熟

代价：

- 成本更高
- 可能存在数据合规限制
- 平台锁定风险更高

### 方案 C：混合架构，最适合企业商业化

推荐组合：

- `应用侧统一 OTel`
- `Collector 统一入口`
- `生产观测` 用 Grafana 栈
- `LLM 评测与 prompt 治理` 用 Phoenix / Langfuse / LangSmith 其中之一
- `业务分析` 用数仓

适用场景：

- 线上生产和实验治理都要做
- 有一定平台能力
- 同时追求低锁定和高可用

这是最推荐方案。

---

## 6. 平台能力映射

### 6.1 OpenTelemetry

建议作为统一标准层，负责：

- traces
- logs
- metrics
- trace/log correlation
- vendor-neutral export

在企业场景下，OTel 的价值不是“某个具体 UI”，而是：

- 标准化埋点
- 标准化采集
- 标准化路由
- 降低后端锁定

### 6.2 OpenTelemetry Collector

建议作为统一入口，负责：

- OTLP 接收
- 统一脱敏
- 统一 enrich
- 统一采样
- 多后端分发

建议至少输出到两个后端：

- 一个 LLM 观测 / eval 平台
- 一个通用 observability 平台

### 6.3 Phoenix

适合作为：

- 自建 LLM tracing
- eval
- prompt playground
- dataset / experiment

适合：

- 希望开源优先
- 希望自建
- 希望围绕 tracing + eval + prompt 一体化

### 6.4 Langfuse

适合作为：

- 生产级 LLM tracing
- prompt management
- dataset / evaluation
- cost / usage tracking

适合：

- 更看重产品成熟度与 LLM 工程平台体验
- 希望观测、prompt、eval 一体化
- 需要自建或云托管两种路径

### 6.5 LangSmith

适合作为：

- SaaS 或托管优先场景
- 线上 / 离线 eval
- tracing
- prompt / dataset / experiment

适合：

- 追求快速验证
- 团队接受商业平台
- 不排斥一定平台锁定

### 6.6 Grafana / Loki / Tempo / Prometheus

适合作为：

- 基础设施监控
- 通用服务监控
- trace/log/metric 统一观察
- K8s / DB / Redis / API 基础服务观测

不替代 LLM 评测平台，但应作为生产监控底座。

---

## 7. 推荐落地架构

## 7.1 推荐最终方案

如果目标是“商业化、企业级、可长期演进”，推荐：

### 应用侧

- Python 应用使用 OpenTelemetry SDK 埋点
- 对 route / retrieval / answer / verification 打结构化 span
- 对业务关键信息打 custom event

### 采集侧

- 所有 trace / log / metric 统一进入 OpenTelemetry Collector
- Collector 做统一处理：
  - 租户标识
  - 环境标识
  - 用户 / 会话脱敏
  - 策略版本 enrich
  - 采样

### 观测侧

- `Phoenix 或 Langfuse` 作为 LLM tracing / eval / prompt / dataset 平台
- `Grafana + Loki + Tempo + Prometheus` 作为生产监控平面

### 分析侧

- 使用 `ClickHouse` 或企业现有数仓作为离线分析与 BI 底座
- 所有关键 business event 同步入仓

这是兼顾：

- 企业治理
- 平台灵活性
- 成本可控
- 可扩展性

的较优方案。

---

## 8. 数据模型设计

### 8.1 Trace 维度

每个请求建议至少包含：

- `request_id`
- `trace_id`
- `session_id`
- `environment`
- `tenant_id`
- `user_id_hash`
- `author_id`
- `query`
- `query_type`
- `difficulty_level`

### 8.2 Route 维度

建议记录：

- `route.intent`
- `route.evidence_level`
- `route.need_decomposition`
- `route.need_verification`
- `route.answer_mode`
- `route.filters`
- `route.source`
  - rule
  - classifier
  - llm
  - ensemble

### 8.3 Retrieval 维度

建议记录：

- `retrieval.strategy`
- `retrieval.query_original`
- `retrieval.query_rewritten`
- `retrieval.query_variants`
- `retrieval.hyde_enabled`
- `retrieval.top_k`
- `retrieval.source_layers`
- `retrieval.filters`
- `retrieval.candidate_count`
- `retrieval.final_count`

### 8.4 Rerank 维度

建议记录：

- `rerank.strategy`
- `rerank.stage`
- `rerank.model`
- `rerank.input_count`
- `rerank.output_count`

### 8.5 Answer / Verification 维度

建议记录：

- `answer_mode`
- `groundedness_score`
- `verification_status`
- `abstain_flag`
- `conflict_flag`
- `citation_count`
- `latency_ms`
- `token_usage`
- `cost`

### 8.6 Strategy Version 维度

每个请求必须带：

- `route_version`
- `rewrite_version`
- `retrieval_version`
- `rerank_version`
- `answer_version`
- `prompt_profile_version`

---

## 9. 企业级评测体系设计

### 9.1 离线评测

作为上线前门禁。

包括：

- route eval
- retrieval eval
- answer eval
- citation eval
- prompt 回归 eval

### 9.2 在线评测

作为生产质量监控。

包括：

- 在线抽样 LLM-as-judge
- 人工标注队列
- 关键路径规则评测
- 在线实验对比

### 9.3 人工评测

必须保留人工标注能力，用于：

- 标注 ground truth
- 审核边界案例
- 标注 route 是否正确
- 标注 citation 是否真实支持答案

### 9.4 高价值样本池

建议独立维护：

- 失败样本池
- 高歧义样本池
- 高价值业务样本池
- 对抗样本池

这些样本要可回流到：

- eval 集
- prompt 样本库
- A/B 对比集

---

## 10. 日志与评测闭环

### 10.1 闭环目标

要实现的不是“出了问题去查日志”，而是：

1. 线上发现坏例子
2. 自动归因问题环节
3. 自动沉淀进数据集
4. 自动进入对比实验
5. 自动支持后续 prompt / route / retrieval 优化

### 10.2 推荐闭环

建议闭环为：

1. 线上 trace 进入观测平台
2. 低分 / 高延迟 / 高成本 / 用户差评请求进入异常池
3. 异常池自动分类：
  - route 问题
  - retrieval 问题
  - answer 问题
  - citation 问题
4. 分类结果进入：
  - eval dataset
  - prompt samples
  - experiment queue
5. 新策略在离线数据集上验证
6. 通过后进入小流量 A/B
7. 再决定是否全量

这就是企业级持续优化闭环。

---

## 11. 环境与部署策略

### 11.1 环境划分

至少分为：

- `dev`
- `staging`
- `prod`

建议增加：

- `eval`
- `ab_test`

### 11.2 部署方式

推荐：

- 应用服务容器化
- OpenTelemetry Collector 独立部署
- Phoenix / Langfuse / Grafana 独立部署
- PostgreSQL / ClickHouse / object storage 独立部署

### 11.3 企业级部署建议

如果正式商用，建议：

- K8s 部署
- 分环境隔离
- 独立数据库
- 独立对象存储
- 独立日志保留策略

---

## 12. 安全、权限与合规

### 12.1 数据分级

建议把数据分成：

- 原始用户 query
- 脱敏用户 query
- LLM trace
- prompt / response
- citation / evidence
- 用户反馈

### 12.2 脱敏策略

建议默认对以下字段做脱敏或哈希：

- 用户标识
- session 标识
- IP
- 可能包含隐私的原始 query

### 12.3 权限模型

企业级方案建议支持：

- 管理员
- 平台工程师
- 算法 / LLM 工程师
- 运营分析师
- 只读审计角色

### 12.4 审计与留痕

至少要记录：

- 谁修改了 prompt
- 谁修改了 route 策略
- 谁上线了新版本
- 谁批准了 A/B 或全量切换

---

## 13. SLA / SLO 设计建议

### 13.1 可用性指标

建议定义：

- API 成功率
- 路由成功率
- 检索成功率
- 回答生成成功率

### 13.2 性能指标

建议定义：

- P50 / P95 / P99 latency
- retrieval latency
- rerank latency
- answer generation latency

### 13.3 质量指标

建议定义：

- route accuracy
- retrieval relevance
- groundedness
- citation accuracy
- abstain rate
- user feedback score

### 13.4 成本指标

建议定义：

- 每请求成本
- 每模型成本
- 每作者范围成本
- 每策略版本成本

---

## 14. 企业级上线阶段建议

## 14.1 第一阶段：平台落地

目标：

- 先把观测平台和采集链路搭起来

顺序：

1. 接入 OpenTelemetry SDK
2. 部署 OpenTelemetry Collector
3. 接入一个 LLM 观测 / eval 平台
4. 接入一个通用 observability 平台
5. 打通 trace / log / metric

### 14.2 第二阶段：评测落地

目标：

- 让系统具备基础质量判断能力

顺序：

1. 建立 route / retrieval / answer / citation 评测集
2. 建立离线评测 pipeline
3. 建立人工标注流
4. 建立回归门禁

### 14.3 第三阶段：实验落地

目标：

- 让变更可控

顺序：

1. 策略版本化
2. prompt 版本化
3. 小流量 A/B
4. 灰度发布
5. 回滚机制

### 14.4 第四阶段：闭环自动化

目标：

- 实现日志 -> 评测 -> 实验 -> 上线闭环

顺序：

1. 失败样本回流
2. 自动归因
3. 自动进入数据集
4. 自动对比实验
5. 评估通过再进入灰度

---

## 15. 推荐技术栈

### 15.1 开源优先推荐

- `OpenTelemetry`
- `OpenTelemetry Collector`
- `Phoenix` 或 `Langfuse`
- `Grafana + Tempo + Loki + Prometheus`
- `PostgreSQL`
- `ClickHouse`

### 15.2 商业优先推荐

- `OpenTelemetry`
- `OpenTelemetry Collector`
- `LangSmith` 或 `Langfuse Cloud`
- `Datadog / Grafana Cloud`
- 企业现有数仓

### 15.3 最推荐的商业化组合

对于你这个项目，我最推荐：

- `应用层统一 OTel`
- `Collector 做统一采集与分发`
- `Phoenix 或 Langfuse` 负责 LLM tracing / eval / prompt / datasets
- `Grafana 栈` 负责生产监控
- `ClickHouse 或企业数仓` 负责离线分析和 BI

原因：

- 商业化可行
- 企业级治理可做
- 私有化可落
- 后续扩展到 route / retrieval / prompt / A/B 很顺

---

## 16. 推荐执行结论

如果要用一句话概括这一阶段的企业级方案：

不是“给当前代码加一点日志”，而是建设一套以 `OpenTelemetry + Collector + LLM 观测 / 评测平台 + 通用监控平台 + 数据回流闭环` 为核心的企业级质量与观测底座。

如果要用一句话概括推荐路径：

优先选择“OTel 标准化 + Collector 汇聚 + Phoenix/Langfuse 做 LLM 评测观测 + Grafana 栈做生产监控 + 数仓做分析治理”的混合架构。

---

## 17. 参考平台与资料

- OpenTelemetry Documentation
- https://opentelemetry.io/docs/

- OpenTelemetry Collector
- https://opentelemetry.io/docs/collector/

- OpenTelemetry Logging
- https://opentelemetry.io/docs/specs/otel/logs/

- Phoenix Overview
- https://arize.com/docs/phoenix/get-started

- Phoenix Product Overview
- https://arize.com/docs/phoenix

- Phoenix Evaluations
- https://arize.com/docs/phoenix/evaluation/python-quickstart

- Langfuse
- https://langfuse.com/

- Langfuse GitHub
- https://github.com/langfuse/langfuse

- LangSmith Observability
- https://docs.langchain.com/langsmith/observability

- LangSmith Evaluation
- https://docs.langchain.com/langsmith/evaluation
