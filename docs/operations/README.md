# 部署、运维、候选发布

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

`make ci` 生成 `work/ci-*/quality-gate.json` 和实际镜像检查记录。干净提交且门禁通过后 `make release RELEASE_ARGS='--gate work/ci-.../quality-gate.json'` 生成源码归档和版本清单。`release.yml` 手动执行同一门禁后打包，不自动上传镜像到公开 registry、不自动部署 ECS。候选是 A11 独立维护范围，不替代课程联合 `v0.9-rc`。正式上线需明确所选提交/镜像 ID、部署资源、检查结果与回退方案；先在隔离栈验证，故障时恢复上一个已验收镜像/配置，保留日志与输入。当前教学运行目录、历史 ECS 服务不得被隐式替换。
