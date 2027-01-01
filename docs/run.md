# 运行与排障

## 启动顺序

1. 确认 Docker 引擎可用。Compose 项目名为 `qinghe-policy-rag`。四个中间件各自使用项目卷，MinIO 仅在项目网络内，Milvus 内嵌 etcd。所有宿主端口绑定 127.0.0.1。
2. 首次运行 `scripts/setup.sh` 会生成仅本项目使用的随机数据库口令，保存在忽略提交的 .env 中。不要删除或覆盖已有 .env。脚本优先复用本机同版本的 Milvus 镜像。
3. 选择下表的一种方式。宿主模式运行在前台，停止时可以 Ctrl+C，再用 `scripts/stop.sh` 停止专属中间件。容器模式由 Docker 后台运行，停止命令相同。默认所有命令均从仓库根目录执行。

| 命令 | 用途 |
|---|---|
| `./scripts/start.sh` | 首次需要 uv 和 Python 3.11。自动建立 .venv，存在校验通过的模型文件时使用 BGE-M3，否则词法演示 |
| `./scripts/start.sh docker` | 构建并启动 Docker 版，默认只启用 BM25 与离线提取 |
| `./scripts/models.sh` | 拉取固定版本 INT8 模型，下载后对四个文件做 SHA-256 核验 |
| `./scripts/start.sh docker-search` | 完整检索容器，需要模型，首次构建需额外安装 CPU 推理库 |
| `./scripts/stop.sh` | 停止本项目，不移除卷 |
| `docker compose --profile web ps` | 查看容器和健康状态 |
| `curl -fsS http://127.0.0.1:18762/health` | 查看真实数据库、缓存、检索和生成模式 |
| `.venv/bin/python -m pytest -q` | 隔离逻辑回归 |
| `.venv/bin/python scripts/walk.py` | 运行中主站的 Chrome 客服流程 |
| `./scripts/admin-test.sh` | 在 18763 临时 SQLite 服务验证发布与撤回，使用 Chrome |
| `./scripts/bench.sh` | 独立评测，要求真实模型及本项目中间件。创建随机 qh_qa_ 数据库与 collection，使用 Redis 9 号库，覆盖 docs/results 同名文件 |
| `.venv/bin/python -m scripts.scale --n 5000 --seed 17` | 在 .local 新增合成 JSONL，仅用于负载造数，同名文件不覆盖 |

未安装开发依赖时执行 `uv venv --python 3.11` 和 `uv pip install -r requirements.txt -r requirements-search.txt pytest playwright`。仅跑 CI 可用 `python -m pip install -r requirements.txt pytest`。浏览器脚本使用本机已安装的 Chrome。所有自动验收仅限虚构数据。

## 服务与配置

- Web 18762，MySQL 23706，Redis 23709，Milvus 23730。MySQL 存政策、授权、事务任务和审计。向量检索读查询使用强一致模式，服务首次启动后由后台 worker 写入向量。管理台可查看失败原因并补偿。
- 默认检索预算 QH_K=10，稠密权重 QH_WEIGHT=0.6，稀疏权重为 1 减稠密权重。QH_THREADS=4 对应宿主 CPU 推理线程。调参时保持开发集与留出集隔离，变更后重启。
- 宿主机用本项目 .env 或当前进程环境配置 QH_API_KEY。默认模型为 deepseek-v4.1-flash，兼容地址为 https://dashscope.aliyuncs.com/compatible-mode/v1 。仅配置能访问相应模型的账号后启用。启用后，非 FAQ 政策问题和已授权证据会发送给所配服务，产生的费用取决于账号。演示请保留空配置。不要把口令或令牌放到提交、截图、日志或浏览器。
- 保留 Qwen2.5-14B-Instruct 的 vLLM 方案。在有足够 GPU 显存且已准备权重的独立推理机上，以 `vllm serve /models/Qwen2.5-14B-Instruct --served-model-name Qwen2.5-14B-Instruct --host 127.0.0.1 --port 18080` 提供接口。应用与服务同机时设 QH_ENDPOINT=http://127.0.0.1:18080/v1 和 QH_MODEL=Qwen2.5-14B-Instruct。跨机需另配受保护的连接。此部署方案未在本机执行。
- 权重来自 [gpahal/bge-m3-onnx-int8](https://huggingface.co/gpahal/bge-m3-onnx-int8) 与 [onnx-community/bge-reranker-v2-m3-ONNX](https://huggingface.co/onnx-community/bge-reranker-v2-m3-ONNX)。固定修订号见 scripts/models.sh。若校验失败，隔离对应文件后重新下载。

## 如何维护政策

一条父政策使用一份文档。支持 UTF-8 Markdown、带文字层的 PDF、xlsx。上传后记录草稿，预览父子分块与差异，审核通过后可发布。正式更新应沿用业务编号后缀、主题、时间依据和规格，生效日须递增。主题不同应使用独立编号。退货政策会计算天数和资格，只接受内置正文模板及可变天数，按签收日生效。其余主题按原文引用。新版本误发后只允许纠错撤回，需由运营另发新版本补足空档。

## 故障定位

- 端口占用时先检查本项目运行状态，不要停止其他项目。首次 Milvus 启动需要等待协调节点就绪。用 `docker compose logs --tail 50 milvus` 查错。
- 若知识管理台提示待同步，先确认消费未暂停。超时或失败在任务卡上点重试。删除了向量库但保留 MySQL 的情况下，需要逐条补偿或恢复匹配的索引备份。
- 点击已撤回的旧引用会收到不可用提示，重新查询可查看最新权威结果。模型断连、输出不规范或引用无法核验时，转人工并记录原因。
- 暂停消费仅对当前进程生效。独立评测库保留为实验快照，重复运行会增加磁盘用量。系统只支持单 Web 实例演示，勿开放到公网。

## 复查这次交付

完整检索容器可用 `./scripts/start.sh docker-search` 启动。已有容器已停机且配置和代码均未改变时，也可以用 `docker compose --profile web start` 恢复上次构建。用 `curl -fsS http://127.0.0.1:18762/ready` 检查任务是否追上当前检索模式。ready 代表探活和任务完成，不代表逐条索引对账。初次请求仍可能加载重排模型。

快速复算已保存的原始数据只需 `python3 scripts/verify_results.py`。完整重测要从仓库根目录运行，脚本会覆盖 docs/results 同名文件，保留 first 子目录。仅在本机空白演示环境、未配置外部生成服务时运行以下流程。

```sh
./scripts/bench.sh
.venv/bin/python -m scripts.probes
( . scripts/env.sh && .venv/bin/python -m scripts.trace )
.venv/bin/python scripts/verify_results.py
```

第一步使用独立数据库，后两项请求使用运行中的本地 Web。trace 会查对应 MySQL 审计与条款。probes 使用包装破损赔付和未查到退款进度两条合成转人工记录，输出保存在 .local/handoffs.json，在评测台最近记录中可回放。重测后的请求 ID 和耗时会变化。首次运行需有项目环境、模型及中间件，之前运行过的主库如有政策变更，结果也可能不同。

### 缓存数据异常时的行为

问答缓存缺字段、引用不一致或正文与实时计算不符时，系统重新查证。会话记录缺字段或订单与店铺类目不匹配时，系统放弃该段上下文。登录记录无法解析时需重新选择模拟身份。以上处理针对单条缓存内容损坏，连接中断时仍需要恢复 Redis 服务。可用以下命令复测。

```sh
python -m pytest -q -k 'cache or invalid_session or damaged_redis or invalid_login'
```

### 独立复验分流与最终引用

在仓库根目录执行 `python -m scripts.route_replay --out .local/routes.json`。脚本使用临时 SQLite、内存缓存、BM25 和离线提取，不连接主服务。输出路径必须尚不存在，避免覆盖历史结果。对照 `docs/results/routes-before.json` 和 `docs/results/routes-after.json` 检查每条样本的分流主题、路由、引用 ID 和实际回复。

## 对照原记录和本次重跑

在「检索与评测」按路由筛选最近 25 条本人可见的记录。「回放原记录」只看历史轨迹，「按当前政策重跑」通过 `POST /api/replay/{审计编号}` 使用已解析的问题和当前权限重新查证，跳过答案缓存并生成单独的审计记录。重跑沿用当前服务的检索与生成配置，启用外部复核时可能调用模型。

页面对照路由、增减的引用 ID 和正文摘要，导出 JSON 时依次保留两份轨迹。旧记录没有正文摘要时标记为未知。历史审计不会用来恢复已撤回条款的原文。列表在 SQL 中先按身份和范围过滤，再按时间取最近 25 条，旧表无需迁移。JSON 过滤和排序仍可能扫描整表，未做大规模吞吐验证。

运行 `PYTHON=.venv/bin/python ./scripts/history-test.sh` 单独测试 MySQL 8.0.43 和 Redis 7.2。脚本用随机 Compose 项目名、临时凭据和随机本机端口，结束时清理该测试项目。使用 28 次运费询问核对缓存与最近 25 条顺序，再撤回运费政策，检查重跑和后续普通提问都不再返回已撤回答案。该测试使用 BM25，不加载向量模型。

### 同一身份在两个窗口登录

在两个独立的 API 客户端分别选择 ops，保持默认 session。第一个客户端提交 A101 和退货问题，另一个只问“这单呢”。第二个客户端不能继承第一个客户端的订单。回到第一个客户端追问时，仍可沿用 A101。重新登录会重新开始会话。模拟账号共用同一操作员标识，因此可见的本人审计记录仍按账号和当前权限过滤。

- [main.ask](../app/main.py#L112)将登录令牌摘要纳入会话键，重新验证身份后才使用历史上下文。手工指定相同 session 也不会跨登录拼接。显式指定同一订单、身份、问题和政策版本的请求仍可复用经复查的答案。
- [engine.replay](../app/engine.py#L817)不读写对话上下文和答案缓存，仍会留下新的审计记录。普通请求传 fresh=true 时绕过答案读取，成功后仍可更新缓存。
- [store.Cache](../app/store.py#L117)按登录、会话、答案和 FAQ 分开管理，每类最多 512 条。使用单调时钟，读取时检查过期，写入时每隔 60 秒清理所有分区，容量不足时先删过期条目再淘汰最近最少使用的条目。清空答案不会清掉其他分区。多线程加锁仅覆盖本进程。
- Redis 模式继续使用服务端 TTL。连接故障时健康检查及登录返回 503，不切换到另一套本地登录记录。上面的隔离验收脚本还会验证两个登录互不继承、重跑不预热答案，最后停止测试项目的 Redis 并检查 503。不会停用其他实例。

### 校对讲解中的源码位置

`python scripts/doc_links.py` 检查演示、源码导读和运行指南中的应用代码行号，常规 pytest 也会检查。调整代码后运行 `python scripts/doc_links.py --write` 更新这些链接。脚本按函数、类或指定语句定位，若对应位置缺失或有多处匹配，会先报错并保留原文。

### 联系方式与问答记录

在 A101 输入“电话 139-0000-0000，退款进度”，问题气泡会用 ※ 代替识别出的联系方式。服务端在检索、会话缓存和审计写入前处理常见大陆手机号、带区号的固定电话及分机、明确标注的本地座机号、普通邮箱和明确标注的微信号。先识别完整邮箱或电话，再处理账号标签，避免“微信号：139 0000 0000”只隐藏前三位。对照检索、历史列表和重跑也会遮盖匹配内容，不批量改写旧数据库。

该功能不覆盖姓名、详细地址、任意账号或变形写法，也不改变浏览器提交原始请求的方式。仍请只使用合成资料，不要录入真实个人信息。
