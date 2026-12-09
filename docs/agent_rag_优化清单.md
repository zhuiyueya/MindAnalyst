# Agent / RAG 优化清单

## 1. 总体判断

当前项目已经具备完整的内容分析闭环：

- 内容采集
- 字幕 / ASR
- 分段入库
- 单视频结构化摘要
- 作者报告
- 分类标签 / 分类报告
- RAG 检索问答

当前阶段的重点已经不是“能不能做 RAG / Agent”，而是：

- 如何提升路由准确率
- 如何提升召回质量
- 如何让回答更可信、更可追溯
- 如何控制成本与延迟
- 如何形成稳定评测闭环

对于本项目这种“作者长期内容分析”场景，优化重点天然集中在：

- 长上下文
- 多视频跨文档推理
- 内容类型差异
- 问题意图差异
- 引用证据能力
- 多层摘要 / 多层检索

---

## 2. 优先级最高的 8 件事

### 2.1 先补 Eval 体系，再谈微调和复杂 Agent

最缺的不是更多技巧，而是知道哪些技巧真正有效。

建议建立 4 类评测集：

- `router eval`
  - 输入：用户问题
  - 输出：正确 route / tags / 是否应该走 author_report / 是否需要拆解
- `retrieval eval`
  - 输入：用户问题
  - 输出：应该召回的 summary / chunk / transcript / report
- `answer eval`
  - 判断答案是否忠于证据、是否遗漏、是否幻觉
- `citation eval`
  - 判断引用是否真的支持答案

建议后续所有优化都走“改动前 baseline -> 改动后对比”的方式。

### 2.2 路由从单维分类改成多维判定

当前路由大致只有：

- `author_report`
- `summary_short`
- `summary_chunk`

建议改成多维输出：

- 任务类型
  - 事实问答
  - 观点总结
  - 实操建议
  - 作者画像
  - 对比分析
  - 时间线问题
  - 是否提到过
- 证据粒度
  - short summary
  - tagged summary chunk
  - transcript segment
  - author report
- 检索策略
  - 单跳
  - 多查询
  - 查询拆解
  - 需要时间过滤
- 输出策略
  - 直接回答
  - 先澄清
  - 明确拒答
  - 先列证据再总结

建议路由器输出类似结构：

```json
{
  "intent": "compare_opinions",
  "evidence_level": "summary_chunk",
  "need_decomposition": true,
  "need_verification": true,
  "filters": {
    "tags": ["观点"],
    "content_type": "insight"
  }
}
```

### 2.3 把索引从“只有摘要”升级成多层索引

当前索引主要基于：

- `summary.content` 的 tagged chunks
- `short_json`

建议升级成三层：

- `L1`: short summary 索引
  - 用于快速粗召回
- `L2`: structured summary / tagged chunk 索引
  - 用于观点、方法、金句类回答
- `L3`: transcript segment 索引
  - 用于精确事实核验和强证据引用

建议回答流程采用：

`summary -> summary_chunk -> transcript`

这样可以在速度、成本和真实性之间取得平衡。

### 2.4 升级 Chunking 策略

当前 chunking 偏“定长拼接”，对转写文本不够理想。

建议：

- 按句子边界切
- 按字幕时间边界切
- 引入 overlap
- 把文档上下文拼进 chunk 再做 embedding

例如给每个 chunk 增加：

- 作者名
- 视频标题
- 发布时间
- 内容类型
- 视频分类

这类 contextual chunking 对召回帮助很大。

### 2.5 增加 Query Rewrite / Multi-Query / Decomposition

建议至少增加三种查询增强：

- `rewrite`
  - 把口语问题改成更适合检索的问题
- `multi-query`
  - 从多个角度生成 3 到 5 个查询并融合结果
- `decomposition`
  - 把复杂问题拆成多个子问题分别检索
- `HyDE`
  - 先生成一段假设性答案 / 假设性文档，再用该文档做检索
  - 适合抽象观点类问题、用户表达与原文措辞差异较大的问题

典型适用问题：

- 作者对 A 和 B 的差异怎么看
- 他在哪些视频里反复讲过这个观点
- 先说核心观点，再给实操方法

### 2.6 给 Retrieval 加纠错层和置信度层

建议在检索后增加判断：

- 这批文档是否真的相关
- 证据是否足够回答
- 是否存在冲突证据
- 是否应该明确说“没有足够证据”

一旦判定质量不够，可以触发：

- 扩大召回
- 改写查询后重试
- 切换索引层级
- 降级为“基于现有内容只能确认……”

### 2.7 回答前后都做 Groundedness Check

建议增加两个小阶段：

- `pre-answer grounding`
  - 当前证据是否足够支持回答
- `post-answer verification`
  - 按句检查答案是否被引用支持

如果不满足支持条件，应：

- 降级成保守回答
- 或提示用户切换更细粒度证据检索

### 2.8 延迟做复杂多 Agent，先把单 Agent Workflow 做厚

对当前项目而言，优先级更高的是：

- Router
- Retriever
- Verifier
- Synthesizer

而不是一开始上复杂自治 Agent。

更合理路径是：

1. 先把单 Agent workflow 做可观测、可评测
2. 再逐步引入 planner / verifier / memory
3. 最后再考虑多 Agent 并行

---

## 3. 结合当前项目实现的具体优化建议

### 3.1 路由层优化

建议把 `RagRouter` 升级为三层结构：

- 一级：规则路由
  - 明显关键词
  - 强制 tag
  - 没有作者 id 时禁用 `author_report`
- 二级：轻量分类器 / 小模型
  - 判断任务类型、证据粒度、是否需要拆解
- 三级：LLM route decision
  - 处理模糊、复杂或多意图问题

建议加入 route ensemble：

- 规则结果
- 小模型结果
- LLM 结果

再做 voting 或优先级融合。

### 3.2 Prompt 中加入正反示例

这是非常值得做的。

建议在以下模块中加入 few-shot：

- router
- reranker
- groundedness judge
- answer verifier

不要只放正例，反例更重要：

- 看起来像作者画像，实际上是视频事实问答
- 看起来像总结，实际上是时间线问题
- 看起来像“观点”，其实只是“有没有提到过”

### 3.3 多路识别

多路识别不要只用于 route，也可以用于 retrieval：

- `summary_short` 路
- `summary_chunk` 路
- `transcript` 路

可以并行召回，然后：

- 直接融合
- 或让 judge 选择最佳证据集合

### 3.4 Retrieval 层优化

当前已经有 hybrid search，这是好基础。

后续建议增加：

- dense + sparse + metadata filter 三路融合
- reciprocal rank fusion
- 按 `content_type`、`video_category`、时间范围过滤
- query 改写后重召回
- top-k 动态调节
- 时间衰减权重
  - 默认适度优先近期内容
  - 问“最近怎么看”时强化近期内容
  - 问“观点演化”时保留时间分布，避免只命中新内容
- 递归检索
  - 先从 short summary 粗召回
  - 再进入 summary chunk
  - 最后必要时进入 transcript segment

### 3.5 Rerank 层优化

建议分成三级：

- first-stage retrieval
  - pgvector + BM25 / PostgreSQL FTS
- second-stage rerank
  - cross-encoder / late interaction reranker
- third-stage LLM rerank
  - 只对 top 10 做高质量判断

这样可以把成本压下来，同时保留高质量最终排序。

### 3.6 索引结构优化

建议把当前已有结构进一步组织成知识层级：

- video short summary
- video structured summary
- tagged summary chunk
- transcript segment
- category report
- author report

之后检索不再只是“搜某一类文本”，而是：

- 按问题类型决定检索层
- 按回答模式决定证据层级

### 3.7 引用系统增强

当前 citation 主要面向索引项文本。

建议增强为双层引用：

- 摘要级引用
- 原始 transcript 级引用

每条回答最好能保留：

- 召回项 id
- summary_id
- segment_id 或 segment range
- 来源视频
- tag

前端可支持双视图：

- “摘要证据”
- “原文证据”

### 3.8 内容类型体系真正参与路由与检索

当前项目已经有 `content_type`，这非常有价值。

建议进一步用于：

- route prior
- query rewrite prior
- retrieval prior
- rerank prior
- answer style prior

示例：

- `howto`
  - 更强调步骤、方法、实操 chunk
- `insight`
  - 更强调观点、认知、金句 chunk
- `news`
  - 更强调时间线、事实核验、冲突检测

---

## 4. Agent 方向的增强建议

### 4.1 Workflow 型 Agent

最适合当前阶段。

建议拆成固定子角色：

- 问题理解
- 检索策略制定
- 证据审查
- 答案生成
- 引用验证

本质上是可观测 workflow，而不是完全自治系统。

### 4.2 Planner-Executor 模式

适用于复杂问题：

- 对比多个观点
- 梳理作者认知演化
- 汇总同主题多视频证据

流程建议：

1. planner 拆 2 到 4 个子问题
2. executor 并行检索
3. synthesizer 汇总结果

建议补充子任务依赖关系管理：

- 标记哪些子任务必须串行执行
- 标记哪些子任务可以并行
- 汇总前校验依赖是否满足
- 避免“结论生成早于证据收集完成”

### 4.3 会话级 Memory / Reflexion

适用于连续追问同一作者。

可记录：

- 上一轮用了哪些证据
- 用户追问集中在哪些点
- 哪种 route 容易答偏
- 用户更偏好“短答 / 长答 / 引用优先 / 总结优先”

可以作为 session-level memory，而不是永久记忆。

可在高不确定性任务中增加自我一致性策略：

- 对 route decision 多次推理投票
- 对复杂 decomposition 生成多套方案后选择
- 对高价值报告类任务多次生成草稿后再汇总

不建议默认全链路启用，以免成本和延迟过高。

### 4.4 Search-Based Agent

适合后期做“深度研究模式”，不建议先作为主链路。

可用于：

- 自动生成作者全景报告
- 自动做跨视频主题聚类与验证
- 复杂跨主题发现

### 4.5 Cost-Aware Agent

建议给不同问题类型设置预算模式：

- 低预算
  - short summary + 小模型
- 中预算
  - summary chunk + rerank
- 高预算
  - decomposition + transcript retrieval + verification

这样能明显增强生产可控性。

---

## 5. 业界常见、适合本项目的优化方向

### 5.1 适合马上做

- 多查询召回
- 查询改写
- 查询拆解
- HyDE
- route ensemble
- retrieval confidence
- groundedness check
- citation verification
- contextual chunking
- 多层索引
- metadata filter
- 时间约束检索
- 时间衰减权重
- 自适应 top-k
- 递归检索
- answer abstention
- 失败样本回流到 eval

### 5.2 适合第二阶段做

- 路由器微调
- cross-encoder / ColBERT rerank
- 层次摘要树
- author knowledge graph / topic graph
- user preference memory
- 自动 prompt 优化
- cost-based model routing

### 5.3 适合第三阶段做

- 多 Agent 并行工作流
- planner-executor
- 自反思修正
- search / tree-based agent
- online learning
- active learning
- tool routing learned policy

---

## 6. 对几个已提出想法的判断

### 6.1 路由层微调

可以做，但不是第一步。

前提：

- 至少有 1000 到 5000 条高质量标注
- 明确路由 schema
- 有 baseline 可对比

如果没有这些基础，通常：

- 规则
- prompt
- few-shot
- ensemble

会比直接微调更划算。

如果做微调，建议目标不是单个 route label，而是多任务输出：

- `intent`
- `evidence_level`
- `need_decomposition`
- `need_verification`
- `filters`

### 6.2 Prompt 中加入正反示例

这是高性价比方案，强烈建议做。

建议样本来源：

- 真用户问题
- 错答案例
- 容易混淆的问题
- 对抗式表达

### 6.3 多路识别

非常值得做。

建议不只在 route 层做，也在 retrieval 层做：

- short summary route
- summary chunk route
- transcript route

最后通过融合或 judge 决定使用哪组证据。

---

## 7. 推荐的落地路线

### 第 1 阶段

- 建立 eval 集
- 把 route 输出改成多维结构
- 补 retrieval / answer / grounding 日志
- 增加 query rewrite + multi-query + RRF

### 第 2 阶段

- 做三层索引
- 增加 transcript evidence retrieval
- 增加 retrieval confidence / abstain
- 增加 post-answer verification

### 第 3 阶段

- 训练 route classifier
- 增加 cheap reranker + expensive reranker
- 做层次摘要树 / topic tree
- 引入 planner-executor

### 第 4 阶段

- 多 Agent
- 自反思 memory
- cost-aware orchestration
- 自动化 prompt optimizer
- 持续评测与回归

---

## 8. 建议优先建设的数据与日志能力

为了让后续优化可持续，建议统一补齐以下数据：

- 路由决策日志
  - 原问题
  - route 输出
  - 置信度
  - 是否命中规则
- 检索日志
  - query rewrite 前后
  - 多路 query
  - dense / sparse / fused 排名
  - rerank 前后顺序
- 回答日志
  - 最终使用的证据
  - 证据层级
  - groundedness 判定
  - 是否触发拒答 / 降级
- 用户反馈日志
  - 是否继续追问
  - 是否点击引用
  - 是否认为答案有帮助

这些日志后续可以直接反哺：

- 路由优化
- prompt 优化
- 检索优化
- 评测集构建

建议额外补充两类治理信息：

- 难度评估日志
  - 当前问题属于简单 / 中等 / 复杂哪一档
  - 当前分配了哪档资源预算
  - 是否因为难度切换了检索或推理策略
- 在线实验日志
  - 当前命中的 route / prompt / retrieval / answer 策略版本
  - 是否命中 A/B bucket
  - 用户后续点击、追问、引用查看行为

---

## 8.1 工具调用优化建议

如果后续把 route、retrieval、rerank、transcript fetch、report generation 等进一步工具化，建议补齐：

- 工具调用参数验证
  - 校验 `author_id` 是否存在
  - 校验 `content_type` 是否属于允许值
  - 校验 `top_k`、`tags`、时间范围等是否越界
  - 校验不同工具之间的参数约束是否一致
- 工具结果解析和验证
  - 统一 schema 校验
  - 对空结果做显式兜底
  - 对异常结果显式报错而非静默吞错
  - 对结果置信度和覆盖度做二次判定
- 工具编排中的结果冲突检查
  - 多路 retrieval 结果冲突
  - route 和 retrieval 目标不一致
  - 证据不足却进入强结论生成

这部分对于 Agent 化之后的稳定性非常重要。

---

## 8.2 难度评估与资源分配

建议增加一个前置“问题难度评估”模块，用于决定：

- 使用哪条 route
- 使用哪一层索引
- 是否需要 decomposition
- 是否需要 verification
- 使用便宜模型还是高质量模型

可粗分为三档：

- 简单问题
  - 如“有没有提到过 X”
  - 走 short summary / 小 top-k / 低成本路径
- 中等问题
  - 如“作者对 X 的主要观点是什么”
  - 走 summary chunk + rerank
- 复杂问题
  - 如“作者对 A 和 B 的关系怎么看，观点有没有变化”
  - 走 decomposition + 更高 top-k + transcript / verification

这部分本质上是成本控制和效果控制的中间层。

---

## 8.3 在线 A/B 测试框架

除了离线 eval，建议中长期建设在线 A/B 测试能力，用于对比：

- 不同 route 策略
- 不同 prompt 版本
- 不同 retrieval 组合
- 不同 rerank 方案
- 不同 citation 展示方式

建议重点跟踪：

- 用户是否继续追问
- 用户是否点击引用
- 用户是否停留更久
- 用户是否更少触发“答非所问”

在线 A/B 适合作为第二阶段能力，前提是先有基本日志与埋点。

---

## 9. 可重点参考的公开方向

### 9.1 Contextual Retrieval

适合本项目这种视频摘要 / 转写场景。

核心思路：

- 给 chunk 补充文档级上下文
- 改善 embedding 与检索命中率

参考：

- Anthropic, Contextual Retrieval
- https://www.anthropic.com/research/contextual-retrieval

### 9.2 Self-RAG

适合做：

- 是否需要检索
- 检索后是否继续
- 回答前后是否要自检

参考：

- Self-RAG, ICLR 2024
- https://openreview.net/forum?id=hSyW5go0v8

### 9.2.1 HyDE

适合做：

- 用户问题抽象但语义目标明确
- 检索语料与用户表达差距较大
- 需要先把问题扩展成更“像文档”的表达

参考：

- Precise Zero-Shot Dense Retrieval without Relevance Labels
- https://aclanthology.org/2023.acl-long.99/

### 9.3 Corrective RAG

适合做：

- 检索质量不足时触发补救
- 动态切换检索策略

参考：

- Corrective RAG
- https://www.sciencestack.ai/paper/2401.15884

### 9.4 RAPTOR

适合本项目做：

- 作者 -> 主题 -> 视频 的分层知识树
- 多层摘要检索

参考：

- RAPTOR, ICLR 2024
- https://proceedings.iclr.cc/paper_files/paper/2024/hash/8a2acd174940dbca361a6398a4f9df91-Abstract-Conference.html

### 9.5 GraphRAG

适合后期做复杂跨主题发现与关系挖掘。

参考：

- Microsoft GraphRAG
- https://www.microsoft.com/en-us/research/blog/graphrag-new-tool-for-complex-data-discovery-now-on-github/

### 9.6 Effective Agents

适合作为 Agent 系统建设原则。

核心启发：

- 先做简单 workflow
- 只在必要时引入更复杂 Agent 结构

参考：

- Anthropic, Building Effective Agents
- https://www.anthropic.com/engineering/building-effective-agents

### 9.7 OpenAI Evals / Agents

适合指导：

- 评测体系建设
- Agent 系统治理

参考：

- OpenAI Evaluation Best Practices
- https://platform.openai.com/docs/guides/evaluation-best-practices
- OpenAI Agents Guide
- https://platform.openai.com/docs/guides/agents

---

## 10. 最终建议

如果只选一个最重要方向，建议优先做：

`Eval + 多维路由 + 多层索引 + 检索后纠错`

如果只选两个最有性价比方向，建议是：

- Prompt 正反示例 + route ensemble
- Query rewrite / multi-query / decomposition

如果要为下一阶段做架构预埋，建议重点建设：

- 可观测日志
- 证据层级结构
- transcript 级引用能力
- retrieval / answer 评测集

一句话总结：

这个项目最值得走的路线，不是“尽快堆复杂 Agent”，而是先把单 Agent RAG workflow 做成一个可评测、可验证、可扩展、可控成本的内容分析引擎。
