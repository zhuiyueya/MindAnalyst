# Agent / RAG 优化顺序排期

## 1. 说明

本文档只做一件事：

将 [agent_rag_优化清单.md](/Users/chasemoon/AllCode/PyCode/Mind-Analyst/docs/agent_rag_优化清单.md) 中提到的优化点，按推荐推进顺序完整排列。

约束：

- 不做任务拆解
- 不补实现细节
- 不补模块设计
- 只保留“应该按什么顺序推进”
- 覆盖优化清单中的所有优化点

---

## 2. 第一阶段：先补评测、日志、版本和回流

这一阶段先解决“怎么判断优化是否有效”。

推进顺序：

1. 建立 `router eval`
2. 建立 `retrieval eval`
3. 建立 `answer eval`
4. 建立 `citation eval`
5. 建立统一日志 schema
6. 补主链路埋点
7. 建立基线指标
8. 建立 route accuracy 指标
9. 建立 retrieval recall@k 指标
10. 建立 MRR 指标
11. 建立 NDCG 指标
12. 建立 groundedness 指标
13. 建立 citation accuracy 指标
14. 建立 latency 指标
15. 建立 cost 指标
16. 策略版本化
17. 建立失败样本回流机制
18. 建立日志驱动的失败归因与样本回流闭环
19. 建立在线实验日志
20. 建立难度评估日志

---

## 3. 第二阶段：先把路由做成多维决策

这一阶段先解决“问题理解”和“策略选择”。

推进顺序：

1. 路由从单维分类改成多维判定
2. 定义任务类型维度
3. 加入事实问答
4. 加入观点总结
5. 加入实操建议
6. 加入作者画像
7. 加入对比分析
8. 加入时间线问题
9. 加入是否提到过
10. 定义证据粒度维度
11. 加入 short summary
12. 加入 tagged summary chunk
13. 加入 transcript segment
14. 加入 author report
15. 定义检索策略维度
16. 加入单跳
17. 加入多查询
18. 加入查询拆解
19. 加入需要时间过滤
20. 定义输出策略维度
21. 加入直接回答
22. 加入先澄清
23. 加入明确拒答
24. 加入先列证据再总结
25. 规则路由 + LLM 路由双层结构
26. route ensemble
27. router prompt 正反示例
28. router few-shot 样本库
29. 多路识别
30. `content_type` 作为 route prior 接入

---

## 4. 第三阶段：先把查询增强做好

这一阶段解决“用户怎么问”和“系统如何转成检索问题”。

推进顺序：

1. query rewrite
2. multi-query 扩展
3. reciprocal rank fusion
4. query decomposition
5. HyDE
6. `content_type` 作为 query rewrite prior 接入

---

## 5. 第四阶段：检索主链路优化

这一阶段是检索能力建设的核心。

推进顺序：

1. 混合检索强化
2. dense retrieval
3. sparse retrieval
4. BM25 + dense retrieval 组合
5. dense + sparse + metadata filter 三路融合
6. metadata filter
7. `content_type` 过滤
8. `video_category` 过滤
9. 时间范围过滤
10. 作者范围过滤
11. query 改写后重召回
12. 多层索引
13. 从“只有摘要”升级成多层索引
14. `L1: short summary 索引`
15. `L2: structured summary / tagged chunk 索引`
16. `L3: transcript segment 索引`
17. video short summary 层
18. video structured summary 层
19. tagged summary chunk 层
20. transcript segment 层
21. category report 层
22. author report 层
23. transcript segment 检索
24. `summary -> summary_chunk -> transcript` 递进式回答流程
25. contextual chunking
26. 按句子边界切
27. 按字幕时间边界切
28. 引入 overlap
29. 拼接作者名上下文
30. 拼接视频标题上下文
31. 拼接发布时间上下文
32. 拼接内容类型上下文
33. 拼接视频分类上下文
34. 多路 retrieval 并行
35. `summary_short` 路
36. `summary_chunk` 路
37. `transcript` 路
38. 多路检索结果直接融合
39. judge 选择最佳证据集合
40. evidence set scoring
41. 递归检索
42. 先从 short summary 粗召回
43. 再进入 summary chunk
44. 最后必要时进入 transcript segment
45. 多跳检索
46. 链式证据追溯
47. 自适应 top-k
48. 时间衰减权重
49. 时间敏感 query 识别
50. “最近怎么看”强化近期内容
51. “观点演化”保留时间分布
52. `content_type` 作为 retrieval prior 接入

---

## 6. 第五阶段：重排优化

这一阶段解决“召回到了，但排序不够准”的问题。

推进顺序：

1. 分层 rerank pipeline 设计与落地
2. first-stage retrieval
3. second-stage rerank
4. third-stage LLM rerank
5. cheap reranker + expensive reranker 分层
6. cross-encoder 重排序
7. late interaction reranker
8. 学习排序
9. 多阶段检索 + 重排序
10. 高级 reranker 试验
11. cross-encoder 对比
12. ColBERT / late interaction 对比
13. LLM rerank 对比
14. `content_type` 作为 rerank prior 接入

---

## 7. 第六阶段：证据链和回答可信度优化

这一阶段是“回答真实可信”的关键阶段。

推进顺序：

1. citation schema 增强
2. 摘要级引用
3. 原始 transcript 级引用
4. 保留召回项 id
5. 保留 summary_id
6. 保留 segment_id 或 segment range
7. 保留来源视频
8. 保留 tag
9. 前端双视图
10. “摘要证据”视图
11. “原文证据”视图
12. pre-answer grounding
13. post-answer verification
14. retrieval confidence
15. retrieval 相关性判断
16. retrieval 覆盖度判断
17. 冲突证据判断
18. answer abstention
19. 明确拒答
20. 保守回答
21. 冲突证据检测
22. 输出“存在不同表述 / 不同时期观点”
23. answer_mode 执行层落地
24. 直接答
25. 保守答
26. 证据优先答
27. 对比分析答
28. 时间线答
29. 先列证据再总结
30. clarification policy
31. 歧义识别
32. 澄清问题模板
33. 澄清结果回流 route
34. 澄清结果影响 retrieval / evidence_level

---

## 8. 第七阶段：Prompt 工程优化

这一阶段解决不同任务、不同场景下的 prompt 稳定性问题。

推进顺序：

1. Prompt 中加入正反示例
2. router few-shot 学习
3. rerank few-shot 学习
4. groundedness judge few-shot 学习
5. answer verifier few-shot 学习
6. 正例样本库
7. 反例样本库
8. 混淆样本库
9. 对抗式表达样本库
10. prompt profile 治理
11. prompt 版本治理
12. prompt 回归验证流程
13. 场景化 prompt 库
14. router prompt
15. rewrite prompt
16. rerank prompt
17. grounding prompt
18. answer prompt
19. author report prompt
20. answer_mode prompt
21. clarification prompt
22. 系统 prompt 优化
23. 角色设定明确化
24. 输出格式约束
25. 动态上下文窗口管理
26. context budget 策略
27. 相关性过滤
28. `content_type` 作为 answer style prior 接入
29. Prompt 自动优化

---

## 9. 第八阶段：自适应策略与成本控制

这一阶段解决“不同问题不该走同一条高成本链路”。

推进顺序：

1. 难度评估模块
2. 简单 / 中等 / 复杂问题分类
3. cost-aware agent 思路接入
4. 低预算路径
5. 中预算路径
6. 高预算路径
7. 成本分档策略
8. route / retrieval / model 联动分配
9. `content_type` 参与 route / rewrite / retrieval / rerank / answer 分配
10. Adaptive RAG
11. Adaptive RAG 深化
12. 回退矩阵
13. HyDE 失败回退 rewrite
14. transcript 检索失败回退 summary_chunk
15. verification 失败回退保守回答
16. 高成本路径失败回退低成本路径
17. 在线 A/B 测试框架

---

## 10. 第九阶段：工具治理和 workflow agent 基础

这一阶段为复杂编排和 Agent 化做基础设施。

推进顺序：

1. 工具调用参数验证
2. 校验 `author_id`
3. 校验 `content_type`
4. 校验 `top_k`
5. 校验 `tags`
6. 校验时间范围
7. 校验工具间参数约束一致性
8. 工具结果 schema 校验
9. 对空结果做显式兜底
10. 对异常结果显式报错
11. 对结果置信度做二次判定
12. 对结果覆盖度做二次判定
13. 工具结果冲突检查
14. 多路 retrieval 结果冲突
15. route 和 retrieval 目标不一致
16. 证据不足却进入强结论生成
17. workflow agent 抽象
18. Agent 共享状态管理
19. Agent 间通信协议

---

## 11. 第十阶段：复杂推理与 Agent 化

这一阶段开始进入多步推理和 Agent 能力建设。

推进顺序：

1. 先把单 Agent workflow 做厚
2. Workflow 型 Agent
3. 问题理解角色
4. 检索策略制定角色
5. 证据审查角色
6. 答案生成角色
7. 引用验证角色
8. Planner-Executor
9. 自动分解复杂问题为子任务
10. 子任务依赖关系管理
11. 标记哪些子任务必须串行执行
12. 标记哪些子任务可以并行
13. 汇总前校验依赖是否满足
14. 避免“结论生成早于证据收集完成”
15. session memory
16. 记录上一轮用了哪些证据
17. 记录用户追问集中点
18. 记录 route 容易答偏的位置
19. 记录用户回答偏好
20. 自我反思
21. 评估回答质量
22. 识别错误并修正
23. 从失败中学习
24. 自我一致性
25. 对 route decision 多次推理投票
26. 对复杂 decomposition 多套方案选择
27. 对高价值报告多草稿后汇总
28. Search-Based Agent
29. 多 Agent 协作
30. 专家 Agent 分工

---

## 12. 第十一阶段：高级架构

这一阶段属于中长期能力建设。

推进顺序：

1. 层次摘要树
2. 作者 -> 主题 -> 视频 的分层知识树
3. topic graph
4. author knowledge graph
5. GraphRAG
6. Modular RAG
7. 自适应 RAG 深化
8. online learning
9. active learning
10. tool routing learned policy

---

## 13. 当前不进入主排期

以下方向当前不建议进入主排期：

1. 多模态 RAG
2. 新工具自动发现

---

## 14. 覆盖核对

下面按优化清单的模块逐项核对，本排期已覆盖：

### 14.1 优先级最高的 8 件事

- Eval 体系
- 多维路由
- 多层索引
- chunking 升级
- query rewrite / multi-query / decomposition / HyDE
- retrieval 纠错层和置信度层
- pre-answer grounding / post-answer verification
- 先做单 Agent workflow

### 14.2 检索优化相关

- route ensemble
- router 正反示例
- 多路识别
- 混合检索
- BM25 + dense
- RRF
- metadata filter
- 时间范围过滤
- 自适应 top-k
- 时间衰减权重
- 递归检索
- 多跳检索
- 多层证据层
- category report
- author report
- transcript 检索
- 多路 evidence candidate fusion / judge selection

### 14.3 rerank 相关

- 分层 rerank pipeline
- cheap reranker + expensive reranker
- cross-encoder
- late interaction
- 学习排序
- 多阶段检索 + 重排序

### 14.4 回答与引用相关

- citation 增强
- 摘要级引用
- transcript 级引用
- answer_mode
- 直接答
- 保守答
- 证据优先答
- 对比分析答
- 时间线答
- 先列证据再总结
- clarification
- abstention
- 冲突证据检测

### 14.5 Prompt 工程相关

- few-shot
- 正反示例
- prompt profile 治理
- 场景化 prompt 库
- 系统 prompt 优化
- 角色设定
- 输出格式约束
- 动态上下文窗口管理
- 相关性过滤
- `content_type` 作为 answer style prior
- Prompt 自动优化

### 14.6 `content_type` prior 相关

- route prior
- query rewrite prior
- retrieval prior
- rerank prior
- answer style prior

### 14.7 Agent 相关

- Workflow 型 Agent
- Planner-Executor
- 子任务依赖关系管理
- session memory
- 自我反思
- 自我一致性
- Search-Based Agent
- 多 Agent 协作
- 专家 Agent 分工

### 14.8 工具治理相关

- 工具参数验证
- 工具结果解析和验证
- 工具结果冲突检查
- Agent 共享状态管理
- Agent 通信协议

### 14.9 评估与实验相关

- 精确率 / 召回率 / NDCG / MRR
- groundedness
- citation accuracy
- latency / cost
- 失败样本回流
- 日志反哺优化
- 在线 A/B 测试
- online learning
- active learning

### 14.10 高级架构相关

- 层次摘要树
- topic graph
- knowledge graph
- GraphRAG
- Modular RAG
- 自适应 RAG 深化
- tool routing learned policy

如果后续仍发现遗漏，原则上应在这里继续补覆盖核对，而不是只改上方顺序列表。

---

## 15. 最简主线顺序

如果只看主线，可以压缩成：

1. Eval / 日志 / 指标 / 回流
2. 多维路由
3. query rewrite / multi-query / RRF / decomposition / HyDE
4. 混合检索 / metadata filter / 多层检索 / transcript 检索
5. contextual chunking / 递归检索 / 多跳检索 / 自适应 top-k / 时间衰减
6. 分层 rerank pipeline
7. citation / grounding / verification / abstention / answer_mode / clarification
8. prompt 治理 / 场景 prompt / `content_type` prior
9. 难度评估 / 成本分档 / Adaptive RAG / 回退矩阵
10. 工具治理 / workflow agent / planner-executor / memory / self-reflection / multi-agent
11. 层次摘要树 / GraphRAG / Modular RAG / online learning / active learning
