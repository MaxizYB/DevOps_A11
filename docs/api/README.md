# 平台 API

正式 Gateway 仍使用既有 `e11e12-1` wire 版本。`POST /v1/jobs` 请求只有 `idempotency_key` 与 `input`，默认完整流程使用 `mode=e12`，客户端指定阶段使用 `mode=custom`。原 e12 请求包含服务端 `/course/data/` 下的仓库及候选路径、不同的完整 base/target SHA、可选 project_profile、预期输出、正有限构建时限（不超过 600 秒）。cjson 还需独立失败候选路径。历史请求模式 `e11-a/e11-b` 只供离线参考，不是正式网关模式。

接口：`GET /health`、`POST /v1/jobs`（202）、`GET /v1/jobs/{id}`、`GET /v1/jobs/{id}/artifacts`、`GET /v1/jobs/{id}/files/{path}`、`GET /metrics`。同键同输入复用，冲突 409。业务失败返回状态而非成功产物；失败日志保留在服务端。默认 e12 成功任务公开五阶段、补丁和 environment 共七项，客户端下载时校验字节数和 SHA256。内部 `POST /v1/run` 由网关调用，不提供公网入口。

`contracts/public/` 和 `contracts/internal/` 描述产品协议。运行时由 `common/contracts.py`、Gateway、角色处理器和客户端实现业务一致性验证；JSON Schema 是结构契约，并非所有互字段与存储校验的替代。历史 E2 与编排契约见 `docs/course/contracts/`。

## v1 任务状态中的 `trace_id`

`POST /v1/jobs` 和 `GET /v1/jobs/{job_id}` 的任务状态响应已将 `trace_id` 标记为弃用（`deprecated: true`）。它在 v1 中仍为必填字段，同一任务首次提交、同键同输入重试和后续查询都会返回同一个值。

新客户端查进度只需保存提交响应中的 `job_id`，再用它调用 `GET /v1/jobs/{job_id}`。需要核对执行证据的 v1 客户端仍可用 `trace_id` 比对状态、产物清单和阶段报告。此次标记仅适用于公开的任务状态响应。若将来移除该响应字段，会另发新版契约，给现有客户端留出迁移期。

## 已验证的项目环境（#62）

客户端仍向 `POST /v1/jobs` 提交仓库、提交范围、候选 Dockerfile 和预期输出。环境由服务端构建并验证。内部协议随本次平台镜像整体升级。

| 内部调用 | 交接内容 |
|---|---|
| DRAFT → Gateway | 成功响应新增顶层 `image_id`，值与 `result.verification.image_id` 相同。格式为 `sha256:` 加 64 位小写十六进制。 |
| Gateway → BuildChecker | 两次全量和最终复检的 `POST /v1/run` 均携带 `project`、`out`、`job_id`、`trace_id`、`project_profile` 和必填的 `image_id`。基线和目标使用各自的源码目录。 |
| Gateway → EChecker / MDFixer | 原增量图、报告、补丁校验等字段继续生效，增加同一个必填 `image_id`。 |
| 阶段服务 → DRAFT 执行入口 | 内网 `POST /v1/execute/{role}` 接受本轮已登记的任务、镜像和固定阶段目录。DRAFT 代为创建容器，返回角色结果和 `execution`，其中实际 `image_id` 来自 Docker 容器检查。 |

成功任务的 `environment.json` 保留服务镜像标签 `roles`、DRAFT 项目镜像列表和交接布尔值，增加 `executions`。其中五条记录分别是基线全量、目标全量、增量、修复验证、最终复检，可以逐条核对镜像 ID、容器 ID 和任务身份。旧报告中 `false` 仍是当时的实测结论。缺失镜像、错误身份、执行失败会使本轮任务失败。直接调用旧版内部接口的调用方需随平台更新。[内部请求 Schema](../../contracts/internal/stage-request.schema.json)

## 客户端自定义阶段

`POST /v1/jobs` 的外层仍为 `idempotency_key` 和 `input`。例如，对登记在共享输入区的 Git 仓库做一次目标全量检测，input 可以写成：

```json
{
  "mode": "custom",
  "steps": ["target-check"],
  "repo": "/course/data/http",
  "target": "2343fd6b5214b2ded2cdcf76de2bf60903bb90cd",
  "make_targets": ["test_g", "test_fast"]
}
```

将 input 对象保存为 request.json，运行 `python -m a11_devops.gateway.client --url http://127.0.0.1:18280 --request request.json --key http-v294 --out work/http-v294`。客户端提交、轮询，然后校验每个下载的 SHA-256。查看 `downloads/target-full/findings.json` 和同目录下的两张图、Make 数据库及分进程 trace。下载的 `environment.json` 标识实际执行镜像。组内固定实验可以使用 SSH 本地端口转发访问服务器的回环端口。

| 阶段 | 输入与产出 |
|---|---|
| draft | 从 candidate 验证镜像，可单独运行。 |
| baseline-check / target-check | 分别分析 base 或 target 快照。默认 make profile 执行 make clean 和指定的 Make 目标。省略 make_targets 会执行默认目标。 |
| full-check | 一步获得基线和目标两份全量报告。 |
| incremental-check | make 模式接收 base 和 target，自建或复用基线。teaching/cjson 模式消费本任务的基线图和目标全量报告。 |
| repair / recheck | 修复消费本任务的增量报告，复检消费修复后的快照。 |

阶段按列表顺序调度。两次全量可交换顺序，重复产物、缺少生产者等情况在入队前返回 HTTP 400。通用 make profile 支持全量和独立增量检测。课程修复仍使用 teaching/cjson。包含 draft 时，后续阶段使用它验证的镜像。省略 draft 时，运维在 Compose 环境设置 `A11_PREPARED_IMAGE_ID` 为本机已准备好 Make、strace 和项目依赖的不可变镜像 ID。worker 仍由内部执行器在独立容器中启动。已有 e12 请求使用 workflows.json 中的默认顺序。

### BuildChecker 的证据与 RD 复核

全量结果的 `workspace` 记录源码发布包或独立 Git 检出及其 HEAD。Git 模式保留标签、索引和工作树中的未提交改动，以便在修复后重新检测。跨进程发布临时文件的 rename 证据保存在 `publications`；声明的中间目标继续保留自己的直接依赖。

`findings` 中的普通 RD 带有 `assessment=CANDIDATE`。构建定义文件和仅观察到元数据访问的声明依赖放入 `review_candidates`，附原因和证据。客户端应同时展示两个列表；待复核项只代表观察范围，不能据此自动删边。`--fail-on-findings` 只对 findings 执行告警门禁。

对于显式单行目标的普通前置依赖，可以独立进行受控删边实验。例如，将修改过一个宏的头文件保存在工作树外，运行：

```sh
PYTHONPATH=src python -m a11_devops.buildchecker review-rd \
  --fixture /path/to/http-parser --out work/review-header \
  --target test_fast --dependency http_parser.h --changed-input /path/to/modified-header.h
```

每组先做初始干净构建，再替换依赖内容、执行增量构建、清理并从头重建。两组使用同一绝对路径，分别保留和移除这条边。`review.json` 记录六个产物摘要和本次探针结论：保留边能跟上干净参考而删边留下旧产物为 REQUIRED_FOR_PROBE；删边后也能正确更新为 REDUNDANT_FOR_PROBE；改动未影响产物或对照不一致为 INCONCLUSIVE。每个阶段的命令输出保存在对应组目录。这个工具面向默认 GNU Make 目标、make clean、普通文件产物和可独立编辑的显式规则。

### 独立运行 EChecker

客户端提交一个 custom 任务，将 `steps` 设为 `["incremental-check"]`，`project_profile` 设为 `make`。输入同一 Git 仓库的 `repo`、两个完整提交 SHA（`base`、`target`），以及可选的 `make_targets`。使用已准备的不可变镜像时，只启动 api、echecker 和 draft（内部容器执行器）即可，例如 `docker compose up --no-deps -d draft echecker api`，需要与既有部署相同的 Compose 文件和环境变量。

首次从干净的 base 检出运行带跟踪的强制构建，然后在保留产物和时间戳的副本上检出 target，运行普通 Make。后续请求按仓库、版本、镜像、检测器和构建目标查找成功状态，只读挂载命中的基线。清理历史作业后，下次请求自动重建缺失的基线。构建目录与原始分进程日志位于该作业的 `evidence/runtime/incremental/`；下载的 `incremental-report.json` 包含图、告警、每个产物的观察来源、自然重建、定向重建及复用情况。`baseline_ms` 为冷启动成本，`elapsed_ms` 包含该成本与本次增量分析，不含排队、容器启动及下载。

当前支持单个 GNU Make 进程、能够按实际输出归属的文件目标。在 C/C++ 的简单编译命令上沿用实际宏和包含路径，用编译器补充头文件证据。报告将有独立 Make 配方的产物与编译器顺带写出的文件（如 .d）分列。无法归属的多输出、递归 Make、创建软链接等情况可能返回不支持。常规检测无需 BuildChecker，独立全量对照可另行提交 `target-check`。
