# 付费视频理解 API 选型与价格排名

2026-12-06 核价。场景是 B 站整片生成中文摘要并保留可检索的证据。仅此前的 Qwen3.8-Omni-Flash、GLM-4.6V 有本项目 API 回执。本次查价没有上传视频或发起新推理。

## 1　先看项目每小时成本

下表以原五条视频、合计 3,825.69 秒为样本。除两家已有回执外，输出一律假定沿用千问的 19,556 token（含思考）。各家真实输出及成功率会不同。报价均为人民币；海外换算固定采用预算汇率 1 USD = 7.00 CNY。读原声的方案另列；视觉路线的费用不含 ASR。

| 模型及原声 | 五条合计 | 折合每小时 | 证据及计法 |
|---|---:|---:|---|
| Qwen3.5-Flash · 画面 | ¥0.094 | ¥0.089 | 视觉代理估算：借用千问 Omni 的视觉与提示 token，未计外部字幕或 ASR。 |
| GLM-4.6V-FlashX · 画面 | ¥0.113 | ¥0.106 | 沿用完整版五条成功回执的长档用量；略去不足 ¥0.0001 的缓存差额。 |
| Qwen3.8-Omni-Flash · 音画 | ¥0.294 | ¥0.277 | 实测回执折价。五条均为 512×288、1 fps、完整原声。 |
| 豆包 Seed-2.0-mini · 音画 | ¥0.313 | ¥0.294 | 混合推算。非音频 token 借千问，音频按官方约 6.25 token/s，每条选价档。 |
| 小米 MiMo-V2.6-Flash · 音画 | ¥0.349 | ¥0.329 | 官方估算器。512×288、1 fps、default、mute=false，计入时间标记及每条 189 个文本 token。 |
| Nova Lite · 画面 | ¥0.485 | ¥0.456 | AWS 第一代 Nova 官方抽样估算：短片 1 fps、每帧约 288 token，超过 16 分钟封顶 960 帧。 |
| Gemini 2.5 Flash-Lite · 音画 | ¥0.489 | ¥0.460 | 官方静态低分辨率，1 fps、视觉 66 token/s、音频 32 token/s；未计少量元数据。仅限符合资格的存量账户。 |
| 豆包 Seed-2.1-lite · 音画 | ¥0.560 | ¥0.527 | 混合推算，同 mini；音频 ¥12/M。 |
| 豆包 Seed-2.0-lite · 音画 | ¥0.652 | ¥0.613 | 混合推算，同 mini；音频阶梯 ¥9/13.5。 |
| GLM-4.6V · 画面 | ¥0.695 | ¥0.654 | 实测回执折价。每条取一份成功整片，使用 1 fps、12 fps 或原片；另有失败请求。 |
| 小米 MiMo-V2.6-Pro · 音画 | ¥1.048 | ¥0.986 | 同一小米估算器。 |
| Gemini 3.1 Flash-Lite · 音画 | ¥1.076 | ¥1.012 | 同一 Google 静态估算。 |
| Gemini 3.5 Flash-Lite · 音画 | ¥1.130 | ¥1.063 | 同一 Google 静态估算。 |
| TwelveLabs Pegasus 1.5 / 1.2（Bedrock 美东）· 音画 | ¥14.149 | ¥13.314 | 视频输入 $0.00049/秒，文本输出 $7.50/M。独立站 Plus 为 $29/月，不能直接换算为同一份账单。 |

项目回执及原片规格见 [上轮实验](2026-12-06-omni-glm/README.md)。豆包的非音频用量是代理值。方舟 Seed-2.0 之后支持每帧 64–384 token、单片默认上限 81,920 个视觉 token，并在每帧前插入时间戳。改变采样参数或触发上限时，mini 与千问的费用顺序可能翻转。[火山视频抽帧规则](https://docs.volcengine.com/docs/ark/video-understanding)。小米及 Google 的编码数据源见下方厂商文档。Pegasus 价格来自 [AWS 价目文件](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonBedrockFoundationModels/current/us-east-1/index.json) 和 [TwelveLabs 直采套餐](https://www.twelvelabs.io/pricing)。

## 2　原厂标准单价排名

用相同工作量比较价目：一次请求含 60,000 个非音频输入 token 和 4,000 个计费输出 token。大小接近本项目单条视频均值（千问 60,411 入、3,911 出）。排序按标准在线推理、未命中缓存、无免费额度、无批量优惠；使用已公布常规价。金额为“单价预算”，不代表各家对同一文件会收相同 token。原声有单独的计费维度，直接看视频摘要的全包成本请用第 1 节。输入阶梯按每条请求选择；短档列采用 16K 输入。人民币为中国大陆价，美元为美东或 Google 标准美元价。

| 序 | 渠道 | 型号 | 币种 | 60K 档 输入 / 输出（每百万） | 16K 档 输入 / 输出 | 音频输入/M¹ | 统一工作量（元） | 备注 |
|---:|---|---|---|---:|---:|---:|---:|---|
| 1 | 千问 | Qwen3.5-Flash | CNY | 0.2 / 2 | 0.2 / 2 | — | 0.0200 |  |
| 2 | 智谱 | GLM-4.6V-FlashX | CNY | 0.3 / 3 | 0.15 / 1.5 | — | 0.0300 |  |
| 3 | AWS | Nova Lite | USD | 0.06 / 0.24 | 0.06 / 0.24 | — | 0.0319 | 美国东部；按视觉帧估算 |
| 4 | 千问 | Qwen4-35B-A3B | CNY | 0.4 / 2.4 | 0.4 / 2.4 | — | 0.0336 | 新系列，文件时长上限需实测 |
| 5 | 千问 | Qwen3.5-35B-A3B | CNY | 0.4 / 3.2 | 0.4 / 3.2 | — | 0.0368 |  |
| 6 | 豆包 | Seed-2.0-mini | CNY | 0.4 / 4 | 0.2 / 2 | 6 | 0.0400 | 短档音频 3；260428 LTS |
| 7 | 千问 | Qwen3.7-Flash | CNY | 0.6 / 2.4 | 0.2 / 0.8 | — | 0.0456 |  |
| 8 | Google | Gemini 2.5 Flash-Lite | USD | 0.1 / 0.4 | 0.1 / 0.4 | 0.3 | 0.0532 | 要求既有 Gemini 2.5 使用记录 |
| 9 | 千问 | Qwen3.5-27B | CNY | 0.6 / 4.8 | 0.6 / 4.8 | — | 0.0552 |  |
| 10 | 千问 | Qwen3.8-Flash | CNY | 0.8 / 2.7 | 0.8 / 2.7 | — | 0.0588 |  |
| 11 | 千问 | Qwen3.8-Omni-Flash | CNY | 0.8 / 2.7 | 0.8 / 2.7 | 0.8 | 0.0588 | 原声已实测 |
| 12 | 豆包 | Seed-2.1-lite | CNY | 0.8 / 2.7 | 0.8 / 2.7 | 12 | 0.0588 | 260915 |
| 13 | 智谱 | GLM-5.3-Flash | CNY | 0.8 / 2.8 | 0.8 / 2.8 | — | 0.0592 |  |
| 14 | 千问 | Qwen3.5-Plus | CNY | 0.8 / 4.8 | 0.8 / 4.8 | — | 0.0672 |  |
| 15 | 小米 | MiMo-V2.6-Flash | CNY | 1 / 2 | 1 / 2 | 1 | 0.0680 | 视频文档给出视觉及音频 token 公式 |
| 16 | 千问 | Qwen3.5-122B-A10B | CNY | 0.8 / 6.4 | 0.8 / 6.4 | — | 0.0736 |  |
| 17 | 豆包 | Seed-2.0-lite | CNY | 0.9 / 5.4 | 0.6 / 3.6 | 13.5 | 0.0756 | 短档音频 9；260428 LTS |
| 18 | MiniMax | MiniMax-M3.1-Flash | CNY | 1 / 4 | 1 / 4 | — | 0.0760 |  |
| 19 | 千问 | Qwen3.6-Flash | CNY | 1.2 / 7.2 | 1.2 / 7.2 | — | 0.1008 |  |
| 20 | 千问 | Qwen3.5-397B-A17B | CNY | 1.2 / 7.2 | 1.2 / 7.2 | — | 0.1008 |  |
| 21 | 阶跃 | step-3.7-flash | CNY | 1.35 / 8.1 | 1.35 / 8.1 | — | 0.1134 |  |
| 22 | 智谱 | GLM-4.6V | CNY | 2 / 6 | 1 / 3 | — | 0.1440 | 已实测；遮蔽画面后未识别原声 |
| 23 | Google | Gemini 3.1 Flash-Lite | USD | 0.25 / 1.5 | 0.25 / 1.5 | 0.5 | 0.1470 | 公布于 2027-05-07 下线 |
| 24 | 智谱 | GLM-5.3-FlashX | CNY | 2 / 7 | 2 / 7 | — | 0.1480 |  |
| 25 | 千问 | Qwen3-VL-Plus | CNY | 1.5 / 15 | 1 / 10 | — | 0.1500 |  |
| 26 | 千问 | Qwen3.6-35B-A3B | CNY | 1.8 / 10.8 | 1.8 / 10.8 | — | 0.1512 |  |
| 27 | 千问 | Qwen3.7-Plus | CNY | 2 / 8 | 2 / 8 | — | 0.1520 | 按原价，已剔除限时折扣 |
| 28 | MiniMax | MiniMax-M3 | CNY | 2.1 / 8.4 | 2.1 / 8.4 | — | 0.1596 | 历史型号，采用官方标注的永久价格 |
| 29 | 千问 | Qwen3.6-Plus | CNY | 2 / 12 | 2 / 12 | — | 0.1680 |  |
| 30 | 阶跃 | step-1o-turbo-vision | CNY | 2.5 / 8 | 2.5 / 8 | — | 0.1820 |  |
| 31 | 千问 | Qwen3.5-Omni-Flash | CNY | 2.2 / 13.3 | 2.2 / 13.3 | 18 | 0.1852 |  |
| 32 | Google | Gemini 3.5 Flash-Lite | USD | 0.3 / 2.5 | 0.3 / 2.5 | 0.3 | 0.1960 |  |
| 33 | 小米 | MiMo-V2.6-Pro | CNY | 3 / 6 | 3 / 6 | 3 | 0.2040 | 视频文档给出视觉及音频 token 公式 |
| 34 | AWS | Nova 2 Lite | USD | 0.33 / 2.75 | 0.33 / 2.75 | — | 0.2156 | 美国东部；按视觉帧估算 |
| 35 | 千问 | Qwen3.8-27B | CNY | 3 / 12 | 3 / 12 | — | 0.2280 |  |
| 36 | 豆包 | Seed-2.1-turbo | CNY | 3 / 15 | 3 / 15 | — | 0.2400 |  |
| 37 | 千问 | Qwen3-Omni-Flash | CNY | 3.3 / 12.7 | 3.3 / 12.7 | 15.8 | 0.2488 | 视觉输入价；提示文本单价 1.8 |
| 38 | 千问 | Qwen3.6-27B | CNY | 3 / 18 | 3 / 18 | — | 0.2520 |  |
| 39 | 智谱 | GLM-4.5V | CNY | 4 / 12 | 2 / 6 | — | 0.2880 | 最长档至 64K，长片可能需分块 |
| 40 | Google | Gemini 3 Flash Preview | USD | 0.5 / 3 | 0.5 / 3 | 1 | 0.2940 | 预览版 |
| 41 | MiniMax | MiniMax-M4 | CNY | 5 / 20 | 5 / 20 | — | 0.3800 | 单文件最长 30 分钟，另有总像素限制 |
| 42 | 豆包 | Seed-2.0-pro | CNY | 4.8 / 24 | 3.2 / 16 | — | 0.3840 |  |
| 43 | AWS | Nova Pro | USD | 0.8 / 3.2 | 0.8 / 3.2 | — | 0.4256 | 美国东部；按视觉帧估算 |
| 44 | 豆包 | Seed-2.1-pro | CNY | 6 / 30 | 6 / 30 | — | 0.4800 |  |
| 45 | 豆包 | Seed-Evolving | CNY | 6 / 30 | 6 / 30 | — | 0.4800 | 滚动版本 |
| 46 | 阶跃 | step-5 | CNY | 7 / 20 | 7 / 20 | — | 0.5000 |  |
| 47 | 阶跃 | step-5-preview | CNY | 7 / 20 | 7 / 20 | — | 0.5000 |  |
| 48 | 智谱 | GLM-5V-Turbo | CNY | 7 / 26 | 5 / 22 | — | 0.5240 |  |
| 49 | 千问 | Qwen3.5-Omni-Plus | CNY | 7 / 40 | 7 / 40 | 53 | 0.5800 |  |
| 50 | 智谱 | GLM-5.4 | CNY | 8 / 28 | 8 / 28 | — | 0.5920 |  |
| 51 | 千问 | Qwen4-Max | CNY | 10 / 30 | 10 / 30 | — | 0.7200 | 长片文件上限需要单独核验 |
| 52 | Google | Gemini 3.6 Flash | USD | 1.5 / 7.5 | 1.5 / 7.5 | 1.5 | 0.8400 | 按 2027-01-01 已公告的恢复价排序；当期 0.75 / 3.75 |
| 53 | Google | Gemini 3.8 Flash | USD | 1.5 / 7.5 | 1.5 / 7.5 | 1.5 | 0.8400 | 按 2027-01-01 已公告的恢复价排序；当期 0.75 / 3.75 |
| 54 | Google | Gemini 4 Hydrogen | USD | 1.5 / 7.5 | 1.5 / 7.5 | 1.5 | 0.8400 |  |
| 55 | 千问 | Qwen3.8-Max | CNY | 12 / 36 | 12 / 36 | — | 0.8640 |  |
| 56 | 千问 | Qwen3.8-2.4T-A95B | CNY | 12 / 36 | 12 / 36 | — | 0.8640 |  |
| 57 | Kimi | kimi-k3.1-pro | CNY | 13 / 68 | 13 / 68 | — | 1.0520 |  |
| 58 | Google | Gemini 3.1 Pro Preview | USD | 2 / 12 | 2 / 12 | 2 | 1.1760 | 预览版 |
| 59 | AWS | Nova Premier | USD | 2.5 / 12.5 | 2.5 / 12.5 | — | 1.4000 | 美国东部；按视觉帧估算 |
| 60 | Kimi | kimi-k3 | CNY | 20 / 100 | 20 / 100 | — | 1.6000 |  |
| 61 | Google | Gemini 4 Neon | USD | 3 / 15 | 3 / 15 | 3 | 1.6800 |  |
| 62 | 小米 | MiMo-V2.6-Pro-Ultraspeed | CNY | 30 / 60 | 30 / 60 | 30 | 2.0400 | 视频文档给出视觉及音频 token 公式 |
| 63 | Kimi | kimi-k3.1-pro-highspeed | CNY | 26 / 136 | 26 / 136 | — | 2.1040 |  |
| 64 | Google | Gemini 4 Carbon | USD | 4 / 20 | 4 / 20 | 4 | 2.2400 |  |
| 65 | Google | Gemini 4 Argon | USD | 4 / 20 | 4 / 20 | 4 | 2.2400 | 2026-12-15 自动转向 Carbon |

¹ 音频列表示已列入原声候选的 60K 档价格。空格仅表示本表按视觉使用该型号。GLM 完整版在本项目的无关画面＋原声实验没有恢复语音。Nova 视频文档明确按视觉帧处理。其他视觉模型即使成功复述画面字幕，也不能据此认定使用了音轨。

**有输入上限或不同计费单位的产品。** 腾讯混元 hunyuan-turbos-vision-video 的刊例价为输入 ¥3/M、输出 ¥9/M，最大输入 24K、最大输出 8K，60K 无法单次提交。理论上 60K 输入、4K 总输出本身约 ¥0.216，实际须分段，重叠、提示及汇总的增量另计。Pegasus 按输入秒数收费，见第 1 节。

## 3　聚合渠道的付费视频模型全表

以 OpenRouter 公开 Models API 的同日目录扩展原厂覆盖，列出当时声明支持 video 输入且只输出 text、具有正数公开输入和输出价的非别名、非批量、非免费端点。按同一 60K＋4K 预算排序；币种美元，成本换人民币。应用匹配的输入长度阶梯；有分时费率时按较高的适用报价作常规预算。上下文不足 64K 的条目单列。聚合目录给出模型路由报价，具体提供商支持的视频格式、实际可用性或平台购额手续费另核；音轨是否进入推理需按端点验证。相同模型可能在上一表出现，两表分别对应不同购买渠道。[模型目录](https://openrouter.ai/api/v1/models) · [视频接口说明](https://openrouter.ai/docs/features/multimodal/videos)

| 序 | 路由模型 ID | USD/M 输入 / 输出 | 统一工作量（元） |
|---:|---|---:|---:|
| 1 | inclusionai/ling-3.0-flash-vl | 0.06 / 0.18 | 0.0302 |
| 2 | qwen/qwen3.5-flash-02-23 | 0.065 / 0.26 | 0.0346 |
| 3 | google/gemma-4-26b-a4b-it | 0.0675 / 0.225 | 0.0347 |
| 4 | qwen/qwen4-35b-a3b | 0.06 / 0.36 | 0.0353 |
| 5 | qwen/qwen3.5-9b | 0.085 / 0.125 | 0.0392 |
| 6 | meta/muse-spark-1.2-contributor | 0.1 / 0.2 | 0.0476 |
| 7 | meta/muse-spark-1.3-contributor | 0.1 / 0.2 | 0.0476 |
| 8 | bytedance-seed/seed-2.0-mini | 0.1 / 0.4 | 0.0532 |
| 9 | google/gemini-2.5-flash-lite | 0.1 / 0.4 | 0.0532 |
| 10 | qwen/qwen3.7-flash | 0.1 / 0.4 | 0.0532 |
| 11 | meta/muse-ember | 0.1 / 0.5 | 0.0560 |
| 12 | xiaomi/mimo-v2.6-flash | 0.14 / 0.28 | 0.0666 |
| 13 | qwen/qwen3.6-35b-a3b | 0.12 / 0.9 | 0.0756 |
| 14 | nvidia/nemotron-3.5-super-vl | 0.15 / 0.47 | 0.0762 |
| 15 | qwen/qwen3.8-flash | 0.15 / 0.47 | 0.0762 |
| 16 | qwen/qwen3.8-omni-flash | 0.15 / 0.47 | 0.0762 |
| 17 | z-ai/glm-5.3-flash | 0.15 / 0.5 | 0.0770 |
| 18 | minimax/minimax-m3.1-flash | 0.15 / 0.6 | 0.0798 |
| 19 | qwen/qwen3.8-27b | 0.06 / 1.96 | 0.0801 |
| 20 | qwen/qwen3.5-35b-a3b | 0.14 / 1 | 0.0868 |
| 21 | google/gemma-4-31b-it | 0.2 / 0.4 | 0.0952 |
| 22 | qwen/qwen3.6-flash | 0.1875 / 1.125 | 0.1103 |
| 23 | stepfun/step-3.7-flash | 0.2 / 1.15 | 0.1162 |
| 24 | xiaomi/mimo-v2.6-flash-mopd | 0.25 / 0.5 | 0.1190 |
| 25 | google/gemini-3.1-flash-lite | 0.25 / 1.5 | 0.1470 |
| 26 | google/gemini-3.1-flash-lite-preview | 0.25 / 1.5 | 0.1470 |
| 27 | z-ai/glm-4.6v | 0.3 / 0.9 | 0.1512 |
| 28 | qwen/qwen3.5-plus-02-15 | 0.26 / 1.56 | 0.1529 |
| 29 | minimax/minimax-m3 | 0.3 / 1.2 | 0.1596 |
| 30 | bytedance-seed/seed-2.0-lite | 0.25 / 2 | 0.1610 |
| 31 | qwen/qwen3.6-27b | 0.25 / 2 | 0.1610 |
| 32 | qwen/qwen3.5-122b-a10b | 0.26 / 2.08 | 0.1674 |
| 33 | qwen/qwen3.5-plus-20260420 | 0.3 / 1.8 | 0.1764 |
| 34 | qwen/qwen3.5-27b | 0.26 / 2.6 | 0.1820 |
| 35 | z-ai/glm-5.3-flashx | 0.37 / 1.25 | 0.1904 |
| 36 | z-ai/glm-5.3-flashx-legal | 0.37 / 1.25 | 0.1904 |
| 37 | qwen/qwen3.6-plus | 0.325 / 1.95 | 0.1911 |
| 38 | google/gemini-3.5-flash-lite | 0.3 / 2.5 | 0.1960 |
| 39 | xiaomi/mimo-v2.6-pro | 0.435 / 0.87 | 0.2071 |
| 40 | amazon/nova-2-lite-v1 | 0.33 / 2.75 | 0.2156 |
| 41 | bytedance-seed/seed-2-1-turbo | 0.5 / 2.5 | 0.2800 |
| 42 | google/gemini-3-flash-preview | 0.5 / 3 | 0.2940 |
| 43 | qwen/qwen3.5-397b-a17b | 0.5 / 3.6 | 0.3108 |
| 44 | moonshotai/kimi-k3.1-pro | 0.253 / 8.1 | 0.3331 |
| 45 | elorian/glimpse | 0.6 / 3 | 0.3360 |
| 46 | google/gemini-3.6-flash | 0.75 / 3.75 | 0.4200 |
| 47 | google/gemini-3.7-flash | 0.75 / 3.75 | 0.4200 |
| 48 | minimax/minimax-m4 | 0.8 / 3.1 | 0.4228 |
| 49 | google/gemini-3.8-flash | 0.825 / 4.125 | 0.4620 |
| 50 | stepfun/step-5 | 1 / 2.7 | 0.4956 |
| 51 | moonshotai/kimi-k3 | 0.192 / 15.9 | 0.5258 |
| 52 | z-ai/glm-5v-turbo | 1.2 / 4 | 0.6160 |
| 53 | meta/muse-spark-1.1 | 1.25 / 4.25 | 0.6440 |
| 54 | meta/muse-spark-1.2 | 1.25 / 4.25 | 0.6440 |
| 55 | meta/muse-spark-1.3 | 1.25 / 4.25 | 0.6440 |
| 56 | meta/muse-spark-open | 1.25 / 4.25 | 0.6440 |
| 57 | z-ai/glm-5.4 | 1.4 / 4.4 | 0.7112 |
| 58 | qwen/qwen4-max | 1.425 / 4.275 | 0.7182 |
| 59 | google/gemini-4-hydrogen | 1.5 / 7.5 | 0.8400 |
| 60 | google/gemini-3.5-flash | 1.5 / 9 | 0.8820 |
| 61 | qwen/qwen3.8-max-0902 | 2 / 6 | 1.0080 |
| 62 | google/gemini-3.1-pro-preview | 2 / 12 | 1.1760 |
| 63 | google/gemini-3.1-pro-preview-customtools | 2 / 12 | 1.1760 |
| 64 | google/gemini-4-neon | 3 / 15 | 1.6800 |
| 65 | qwen/qwen3.8-max-prime | 4 / 12 | 2.0160 |
| 66 | xiaomi/mimo-v2.6-pro-ultraspeed | 4.35 / 8.7 | 2.0706 |
| 67 | google/gemini-4-argon | 4 / 20 | 2.2400 |
| 68 | google/gemini-4-carbon | 4 / 20 | 2.2400 |
| 69 | meta/muse-wonder | 4 / 20 | 2.2400 |


perceptron/perceptron-mk1.5 公布上下文 36,864，USD 0.15 / 1.5 每百万。需要分段后比较。


perceptron/perceptron-mk1 公布上下文 32,768，USD 0.15 / 1.5 每百万。需要分段后比较。


rekaai/reka-edge 公布上下文 16,384，USD 0.1 / 0.1 每百万。需要分段后比较。

## 4　采购取舍

**已有 B 站字幕的作者。** 低价视觉模型配已有字幕，字幕有误或缺失时再启用音画模型。以五条样本为例，若 GLM FlashX 完全沿用完整版 token 数，其视觉费约 ¥0.113。若额外采购小米 ASR（¥0.5/小时），五条再加约 ¥0.531，总计约 ¥0.644，尚未计入转写文本的输入。已有可靠字幕时，这项增量可以省掉。

**缺字幕的作者。** 千问 Omni 为已验证基线，首批挑战者为豆包 Seed-2.0-mini-260428 和小米 MiMo-V2.6-Flash。三个端点都可以用完整视频与音轨。低价档拟合整片摘要后，易错的数字、教程操作和逐字引文仍需在相关片段重看。代理多轮对话复用视频证据，避免每次重传整片。

**上线看每个合格结果的成本。** 把解析、首轮推理、重试、ASR、证据复核和必要的合并都算入分子；分母用通过既有核验题的素材小时。保留实际 video/audio/reasoning token、有效摘要、每小时费用及 P95 完成时长；先分开评估口播和录屏。跨境模型还要验证账号地域、文件上传耗时和对象存储流量。当前成功样本太少，无法对质量、失败率和延迟给出跨厂 P95 排名。

**结果可复算。** 固定篮子人民币成本 =（60,000 × 输入单价 + 4,000 × 输出单价）/ 1,000,000；美元行再乘 7。五条视频的原始时长约为 567.05、363.93、1037.10、972.43、885.18 秒；非音频输入依次为 40,943、26,111、74,351、70,031、63,839；对应输出为 4,656、3,463、2,807、4,847、3,783。阶梯一律按该条输入单独计算。

**目录边界。** 本文覆盖有可核验 API 能力与公开报价的渠道截面，不代表全市场采购最低价。OpenAI、Anthropic、xAI 的通用对话接口本次没有核得可按同口径直接提交整段 MP4 并返回总结的标准报价；生成视频、单独 ASR、客户端自行抽帧传图片都属于不同工序。百度千帆、硅基流动直连及商汤自营本次未核齐型号级视频能力与单价，未作价格推断。私有 GPU、企业协议折扣、促销、免费版和待退役的 Kimi K2 系不参加主榜。

## 原厂来源

- 千问　[百炼北京价格](https://help.aliyun.com/zh/model-studio/model-pricing) · [视频](https://help.aliyun.com/zh/model-studio/vision) · [Omni](https://help.aliyun.com/zh/model-studio/qwen-omni)
- 智谱　[智谱价格及输入模态](https://docs.bigmodel.cn/cn/guide/start/pricing) · [GLM-4.6V](https://docs.bigmodel.cn/cn/guide/models/vlm/glm-4.6v)
- 豆包　[方舟价格](https://docs.volcengine.com/docs/ark/model-pricing) · [模型清单](https://docs.volcengine.com/docs/ark/model-list) · [内嵌音轨](https://docs.volcengine.com/docs/ark/audio-understanding)
- MiniMax　[国内价格](https://platform.minimax.cn/docs/pricing/overview) · [视频规格](https://platform.minimax.io/docs/api-reference/text-anthropic-api)
- 阶跃　[阶跃价格](https://platform.stepfun.com/docs/zh/guides/pricing/details.md) · [视频及 token 示例](https://platform.stepfun.com/docs/zh/guides/developer/video-chat.md)
- 小米　[小米按量计费](https://mimo.mi.com/docs/zh-CN/price/pay-as-you-go) · [三款型号、抽帧及音轨公式](https://mimo.mi.com/docs/zh-CN/quick-start/usage-guide/multimodal-understanding/video-understanding)
- Kimi　[Kimi 国内价格](https://platform.kimi.com/docs/pricing/chat) · [视频输入](https://platform.kimi.com/docs/guide/use-kimi-vision-model) · [高速版](https://platform.kimi.com/docs/guide/kimi-k3-1-pro-quickstart)
- Google　[Gemini 价格](https://ai.google.dev/gemini-api/docs/pricing) · [视频编码](https://ai.google.dev/gemini-api/docs/video-understanding) · [型号生命周期](https://ai.google.dev/gemini-api/docs/deprecations)
- AWS　[美东 Bedrock 机器可读价目](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonBedrock/current/us-east-1/index.json) · [Nova 视频](https://docs.aws.amazon.com/nova/latest/userguide/modalities-video.html) · [Nova 2 视频](https://docs.aws.amazon.com/nova/latest/nova2-userguide/using-multimodal-models.html#video-understanding)
- 腾讯　[混元价格](https://cloud.tencent.com.cn/document/product/1729/97731) · [接口规格](https://cloud.tencent.com.cn/document/product/1729/104753)
