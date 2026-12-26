# 运行记录

## v0.1
本机 MySQL + Redis + 词法检索。Chrome 实际问答见 scripts/walk.py。缺订单追问，A101 命中缓存且可打开 v2，B201 走词法检索并拒绝拆封退货，390 px 单店身份命中运费 FAQ。隔离 SQLite 用例 4 通过，含撤回拦截。Milvus 已验证连接，尚未计入模型测试。

## v0.2
新增真实模型适配器、Milvus Strong 集合、事务任务、结构化导入、治理与核验。Milvus 2.6.6 已建 dense 1024 + sparse 集合，权重下载期间先做功能隔离验收。pytest 12 通过，含模型超时注入、撤回竞态、缓存预热、故障重投以及 Markdown、Excel、空白 PDF。真实推理另列在最终报告。

## v0.3
管理和评测页面接入，新增 scripts/admin-test.sh。隔离实例中 Chrome 暂停同步、上传 Markdown、预览、审核、发布、命中 FAQ 和缓存、撤回、验证转人工、恢复同步、回放、导出 JSON 均成功。390 px 页面无横向溢出。准备固定的 4 题开发集、13 题留出集及独立路由样本。
