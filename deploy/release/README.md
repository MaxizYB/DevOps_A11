# A11 安装与验收

适用环境为 Linux/amd64、Docker Engine（本机 Unix socket）、Compose v2.20 或更新版本、GNU Make、Python 3.10+、curl、tar 和 gzip。使用有 Docker 权限的账户。DRAFT 会访问宿主机 Docker，只在私有环境处理可信项目。客户端、Git、编译器和检测工具随平台镜像提供。

## 下载一个版本

以下用首版举例。在新的空目录执行，随后进入解压目录。校验文件和部署包应来自同一个 Release。

```bash
version=v0.1.0
url="https://github.com/MaxizYB/DevOps_A11/releases/download/$version"
curl -fLO "$url/a11-platform-$version.tar.gz"
curl -fLO "$url/SHA256SUMS"
grep "  a11-platform-$version.tar.gz$" SHA256SUMS | sha256sum -c -
tar -xzf "a11-platform-$version.tar.gz"
cd "a11-platform-$version"
```

## 安装并启动

```bash
make install
make up
make status
make smoke
```

- `install` 读取内置的 `release.json`，按摘要拉取平台镜像；若拉取失败，自动下载同一 Release 的镜像归档并校验 SHA-256。也可以事先把 `a11-platform-v0.1.0-linux-amd64.tar.gz` 放在此目录。安装过程核验源码版本、镜像层和架构，重复安装保留现有配置。
- 首次安装会生成权限为 600 的 `.env`，含随机 Grafana 管理密码及独立的 Compose 项目名。默认只绑定主机回环地址，API、Prometheus、Grafana 端口分别为 18280、19392、13302。运行其他实例时先调整 `.env` 中的三个端口，再启动。各版本各用一个解压目录。
- 监控镜像另行从 Docker Hub 拉取。网络受限时，可在 `.env` 设置 `PROMETHEUS_IMAGE`、`GRAFANA_IMAGE` 为可访问的镜像来源，保留 compose.yaml 里各自的完整 @sha256 摘要。镜像已在本机时可以复用。
- `up` 启动五个业务容器及 Prometheus、Grafana。独立检测的预备环境默认使用已安装的平台镜像。默认五阶段任务的 DRAFT 仍按项目候选 Dockerfile 构建环境，可能需要访问基础镜像和软件源。
- `smoke` 核对五个业务容器的镜像及网关版本，在容器内用真实客户端创建一项全量和增量检测任务。两份报告均应识别 main.o 缺失 extra.h，输出 SUCCEEDED、job_id 和本轮证据目录。每次验收使用新输入目录和新幂等键。
- `make logs` 查看各服务最近的日志。`make down` 移除当前项目的容器和网络，保留数据和监控卷。执行命令时始终进入对应版本的解压目录。

## 升级与回退

保留旧目录、旧镜像、私有配置和项目数据。新版本解压到独立目录，确认端口、数据目录和项目名。先用独立端口验收，切换服务前等待在途任务完成。需回退时在新目录执行 `make down`，回旧目录执行 `make up`、`make status` 和 `make smoke`。各目录的 data 和 work 分别存储，切换版本时按需迁移兼容数据。若旧镜像已清理，先在旧目录重新安装。
