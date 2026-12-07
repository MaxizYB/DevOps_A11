# 开发入口

从最新 main 按 [协作规范](collaboration.md) 建立任务分支。开发机需要 Python 3.11+、Git、Make；真实依赖检测测试需要 Linux、GCC、GNU Make 和 strace。可安装锁定的开发依赖：`python3 -m pip install --require-hashes -r requirements-dev.lock`（建议虚拟环境，镜像固定 Python 3.13）。无需复制实验目录或设置数字学号。镜像内使用相同正式 Python 包 `a11_devops`。

| 命令 | 含义 |
|---|---|
| `make doctor` | Docker 等宿主环境自检 |
| `make test-unit` | 局部函数与判定测试 |
| `make test-contract` | 接口、状态和报告约束 |
| `make test-integration` | 真实检测、增量对照、角色集成和故障回归 |
| `make test` | 上述全部本地测试 |
| `make build` | 构建标准平台镜像 |
| `make test-e2e` | 在独立 Compose + 合成项目中验证真实正常/停机/恢复、监控和产物 |
| `make ci` | 完整质量门禁，包含镜像内测试、扫描和真实 E2E |
| `make bench` | 六类增量/全量扫描，各五次；非完整构建速度 |

`PYTHONPATH=src:. python3 -m a11_devops.buildchecker full-check --fixture tests/fixtures/md-rd --out work/my-check --fail-on-findings` 可独立运行 BuildChecker。输出目录必须新建。`--fail-on-findings` 使存在依赖错误的正常检测进程退出 1，报告仍可 SUCCEEDED。

`tests/support` 保存测试 Oracle、固定场景、证据判定器；生产代码不导入测试支持包。课程专属打包/演示和个人记录测试保存在历史 tag 中，不纳入日常产品 CI。历史迁移与有效测试对应关系见 [课程索引](../course/README.md)。
