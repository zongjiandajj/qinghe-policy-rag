# 沿一笔真实请求读代码

**第一遍先看订单和引用，再看向量。** 买家问“这单拆封了还能退吗？”，能否给出答案取决于哪笔订单、按哪天选哪一版和拆掉了什么。检索负责找到相关证据，资格由适用政策与已知事实共同决定。

以下来自本机 Docker 主站和虚构订单。打开[原始响应、MySQL 审计与条款](results/request.json)，搜 `94392df3cc01`。运行 [scripts/trace.py](../scripts/trace.py) 会新建随机会话，两次请求均指定 fresh=true 以跳过答案缓存，会话仍保留。日志不含登录凭据。

## 1　先把两轮输入拼起来

| 步骤 | 真实输入和输出 | 源码 |
|---|---|---|
| 登录和鉴权 | 运营演示身份 ops。服务端把登录令牌解析成用户 ID，再从 permissions 查询四个店铺与类目组合 | [main.user](../app/main.py#L43)、[store.identity](../app/store.py#L87) |
| 第一轮 | POST /api/ask，q 为“这单拆封了还能退吗？”，未选订单。Pydantic 默认店铺 A、类目 wear，识别退货主题 | [main.ask](../app/main.py#L112)、[engine.topics](../app/engine.py#L62)、[engine.ask](../app/engine.py#L287) |
| 追问 | 当前 Redis 按身份、权限、本次登录及会话摘要保存问题。订单为空，返回“请提供订单号，我来核对店铺、商品和签收时间。”，审计 ID 为 3091a4c2eafb，向量、重排、生成模型均调用 0 次 | [会话键](../app/engine.py#L301)、[保存会话](../app/engine.py#L484)、[追问订单号](../app/engine.py#L559) |
| 第二轮 | 相同会话只发送 A101。通过服务端订单检查，恢复原问句，输入变成原问题加已核验订单，审计 ID 为 94392df3cc01 | [orders.resolve](../app/orders.py#L9)、[恢复上下文](../app/engine.py#L360) |

A101 来自[只读模拟订单](../app/data.py)，商品为云棉衬衫大号，购买日 2026-12-15，签收日 2026-12-17。演示业务日固定在 2026-12-20。向量模型无需猜测签收天数。

## 2　先确定允许查哪些记录

[store.applicable](../app/store.py#L98) 对政策逐条核对状态、店铺、类目、规格和生效区间。退货条款 basis 为 received，按签收日比较。A-WEAR-01-v1 截至 12 月 1 日前，v2 从 12 月 1 日生效。订单签收日在新区间内，小号规格、另一店及个护政策也都排除。此次白名单还剩 9 个父条款，完整表达式见原始数据中的 filter_expr。

[适用政策快照](../app/engine.py#L625) 取快照并记录摘要。系统已按主题知道要核对退货政策，还会要求检索确实找回它。这是一套规则与检索结合的小规模系统，只有一个主题和一条有效政策时，也不能绕过证据门槛。

## 3　看候选如何变化

[search.faq](../app/search.py#L29) 的 jieba 与 BM25 给出 6 个 FAQ 候选。最高分 1.23741 对应优惠券，第二名 1.12981 对应退货运费。没有标准问法与原问题规范化后全等，不能直接引用它们。

[vector.encode](../app/vector.py#L67) 将问题编码成 1024 维稠密向量与按 token ID 索引的学习型稀疏权重。[vector.rank](../app/vector.py#L98) 把同一个白名单传给两路。为了展示分数，先分别查询，再调用 Milvus hybrid_search 和 WeightedRanker。共 3 次向量库请求，1 次批量交叉重排。

| 阶段 | 实际数量 | 拆封例外 A-WEAR-01-v2#2 | 退货期限 A-WEAR-01-v2#1 |
|---|---:|---|---|
| 稠密 | 10 | 第 1，0.691109 | 第 4，0.640913 |
| 稀疏 | 7 | 第 1，0.110030 | 第 6，0.055565 |
| 融合，权重 0.6 / 0.4 | 10 | 第 1，0.629449 | 第 4，0.615922 |
| CrossEncoder | 10 | 第 1，−0.095559 | 第 3，−3.687608 |

各阶段分数使用不同尺度，只在同一列排名阶段内比较。重排分数是模型原始输出，负数也可以排第一。第二名 A-WEAR-05-v1#1 是一般退款时效，与当前退货资格无关。[父条款去重](../app/engine.py#L678) 将子片段去重为 6 个父条款。目标父条款排第一，拿回全文，保留期限和拆封例外。

## 4　最后一关是权威复查

MySQL 的 policies 表中，A-WEAR-01-v2 为 live，days=7，allow=true。outbox 的 A-WEAR-01-v2:live 状态为 done，backend 为 BGE-M3，attempts 为 2，包含此前模式切换的同步。原文来自模拟政策手册.md §01。

> 签收后 7 天内支持无理由退货。仅拆外包装可以退，吊牌须完整，商品须未穿洗。

[engine.action](../app/engine.py#L184) 算出 3 天，保留尚需确认的条件。[engine.generate](../app/engine.py#L228) 在本次离线模式下返回结构化结论和引用，语言模型调用 0 次。[权威复查](../app/engine.py#L434) 再查身份和 SQL 版本摘要，将 verified 限定为 A-WEAR-01-v2，写缓存，并在 [记录审计](../app/engine.py#L523) 写 audit。脚本对比了 audit.trace 和响应 trace，历史脚本通过 [main.source](../app/main.py#L130) 读取的条款与 MySQL 记录一致。当前问答台通过 [main.citation](../app/main.py#L124) 按原回答重新核对登录、订单和适用版本。

> 已签收 3 天。若仅拆外包装、吊牌完整且未穿洗，可申请退货。

本次引擎计时 759.42 ms，其中检索 748.44 ms，重排 577.29 ms 已包含在检索内。总计在写审计前采样，不代表浏览器端往返时间。

## 5　按这个顺序自己练习

1. 先把订单换成 A090、A104、A102、B201，预测哪个字段改变结果。再对照[业务实测](results/business.json)。
2. 问“退货运费谁承担”，在评测台查看 calls。第二次命中缓存时，找出 [读取缓存](../app/engine.py#L655) 和最后一次权威复查各负责什么。
3. 沿 [govern.change](../app/govern.py#L265) 的事务写入和 [govern.process](../app/govern.py#L300) 的任务补偿，解释[暂停同步记录](results/withdraw.json)里为什么还能查到两个向量、却已无法引用。
4. 打开[eval.score](../app/eval.py#L92)，用一道双证据题手算只找到其中一条时的 Recall@5 与 Hit@5，然后对比[口语失败样例](results/handoffs.json)。想一想为什么旧版检索第一名正确仍然会转人工。再查看[新版分流回放](results/routes-after.json)，找出系统在哪一步识别了口语中的拆封与反悔。
