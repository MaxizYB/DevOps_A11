# 部署、运维与版本发布

从 GitHub Release 在新主机安装时，使用[部署包操作说明](../../deploy/release/README.md)。下面的源码开发流程适合从 Git 仓库构建和验证。

## 本机开发与可信 Linux 私有部署

新 Ubuntu 22.04/24.04 主机如果尚未准备 Docker 等依赖，可由管理员检查并按需运行 `sudo bash deploy/host/bootstrap_ubuntu.sh`；已有环境无需重复执行。

1. `make doctor`，`make build`（可通过 `A11_IMAGE=a11-platform:my-version` 指定标签）。构建保存镜像实际工具链版本和源码身份；部署仅使用该固定镜像。不直接运行任意不可信项目。
2. `cp .env.example .env`，`chmod 600 .env`，填写私有 Grafana 管理密码。没有真实密码进入源码。使用 Docker Compose 默认网络，API、Prometheus、Grafana 默认仅绑定回环；授权 SSH 通道访问。可用环境变量调整端口和 Compose 项目名。
3. `make prepare` 创建一次新的 `data/platform-demo/`（已存在时不覆盖）；实际项目另放 data，保留完整 SHA。`make up` 启动完整七容器栈；`make status` 校验状态。
4. `PYTHONPATH=src:. python3 -m a11_devops.gateway.client --request data/platform-demo/request.json --key demo-001 --out work/demo-001`。同键同输入重复请求复用已执行任务；新任务使用新键及新输出目录。
5. `make logs` 查看日志；`make down` 仅停止当前 Compose 项目，不清除其他服务、卷或原始运行数据。

## 验证和监控

`make test-e2e` 在新的隔离 Compose 项目、随机回环端口和临时生成项目中运行，不操作正式部署。正常、停掉本次 EChecker、恢复后新任务均核对状态、产物及监控样本。仅清理此次隔离项目的容器/卷，保留证据。

Prometheus 4 秒采集 API/EChecker，Grafana 展示 UP/DOWN、终态计数及平均耗时；计数重启会复位。通过 job_id 与 trace_id 查询结构化日志。无需将所有内部角色端口对公网发布。服务健康不代表业务验收成功。仅对连接被拒绝/暂时 DNS 失败最多三次尝试；读取超时/明确业务拒绝不盲目重复执行。人工恢复不是自动故障转移。

## 候选和回退

`make ci` 生成 `work/ci-*/quality-gate.json` 和实际镜像检查记录。在干净的 Git 提交上，`make release RELEASE_ARGS='--gate work/ci-.../quality-gate.json'` 生成源码归档和候选清单。手动在分支上运行 A11 release 工作流也可以生成候选。

正式发版时，在已合入 main 且通过检查的提交上创建与 pyproject.toml 版本相符的稳定标签，例如 `git tag v0.1.0 <提交SHA>`，再单独推送这一个标签。工作流重跑门禁，按受测 ID 推送镜像，记录 GHCR 摘要，同时导出同版镜像归档。第二台执行机仅下载制品，分别用镜像仓库和归档安装、启动并运行客户端。两次都成功后才发布 GitHub Release。首次发布 GHCR 包需在包设置中检查公开可见性。公开镜像归档也可独立安装。

目标主机由维护者选择版本并部署。保存上一版目录、镜像、私有配置和业务数据，待在途任务完成后切换，失败时恢复旧版并用新任务复验。A11 独立发布与历史课程联合候选分别记录。
