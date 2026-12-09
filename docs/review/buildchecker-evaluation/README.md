# BuildChecker 真实项目评估

A11 在服务器部署独立 Compose 实验栈，冻结检测器于 `f1764c3227e2dbc6ace99ee856fda3def905dff3`。本地客户端经 SSH 转发访问回环网关，提交四个仅包含 `target-check` 的 HTTP 任务，轮询并下载核验全部 138 个产物。客户端收到的每份报告都带独立 Git SHA、任务 ID、镜像证据和对应 trace。两个项目按构建工具和论文覆盖面选取，版本使用上游发布标签。告警在实验后复核，以下结果对应冻结的实现。[逐条判定与证据行号](findings-review.csv)

## 检测与复核

| 项目和版本 | Make 目标 | 观察到的输出 | MD | RD | 确认 | 误报 | 未决 |
|---|---|---:|---:|---:|---:|---:|---:|
| http-parser v2.9.3 | test_g、test_fast | 6 | 0 | 5 | 1 | 4 | 0 |
| http-parser v2.9.4 | test_g、test_fast | 6 | 0 | 5 | 1 | 4 | 0 |
| IANA tz 2024a | tzdata.zi、zic | 12 | 20 | 68 | 0 | 88 | 0 |
| IANA tz 2025b | tzdata.zi、zic | 12 | 20 | 68 | 0 | 88 | 0 |

判定依据是项目开发者是否应该按告警修改当前构建规则。每条记录由项目、版本、告警类型、输出、输入共同标识。共 186 条，确认 2 条、误报 184 条，**已报结果中的误报占比为 184/186，即 98.9%**。两版本重复发现同一组边，按项目和边去重后是 93 条，其中 1 条确认、92 条误报。此次没有独立穷举所有应报和不应报的依赖，无法估计召回率或以全部真负例作分母的假阳性率。论文表 3 包含 http-parser，论文的版本、工具和目标范围与本次实验并未对齐，计数只用于本实现评价。[论文表 3](../../course/papers/_TSE__BuildChecker.pdf)

### http-parser 的一条真实冗余边

`test_fast` 声明依赖 `http_parser.o test.o http_parser.h`。链接只消费前两个对象文件，两者自身都声明依赖 `http_parser.h`。在临时副本中仅删除链接目标到头文件的直接边，两次运行 `make -o Makefile -n -W http_parser.h test_fast` 的输出一致，仍会执行两次编译和一次链接。这一条 RD 在两个版本均确认。其余四条均建议去掉对象文件对 Makefile 的依赖。实际把 Makefile 中 debug 和 fast 的优化级别分别从 O0、O3 改为 O2、O1 并重建后，四个对象文件的 SHA-256 全部改变。这四条依赖负责在编译配方变化时触发重编译。[v2.9.4 构建规则](https://github.com/nodejs/http-parser/blob/2343fd6b5214b2ded2cdcf76de2bf60903bb90cd/Makefile#L79-L101)

### tz 的临时产物与 Git 版本号

- **每版 35 条误报来自临时文件。** 例如 `main.zi` 的第一行配方用 awk 读取时区数据、写出 `main.zi.out`，下一行用 mv 发布为 `main.zi`。2025b 的下载日志 `trace/t.22:14` 记录了 awk 打开 africa，`trace/t.23:41` 记录了 renameat2 成功。两行对应同一个 Make 目标，进程图却把它们分给两个输出。逐条核对表明，20 条 MD 与其余 15 条 RD 都属于这一类。图中十二个观察输出也包含五个随后被改名的临时文件。[2025b 的 Make 配方](https://github.com/eggert/tz/blob/7e1145bfdb9630c127841dc8ce808a937a300938/Makefile#L678-L728)
- **每版 53 条 RD 来自 Git 工作树状态。** `version` 的值来自 `git describe --dirty`。检测器复制源码时排除了 .git，构建走回退路径。在保留 Git 元数据的独立检出中，逐一向每个被报告的文件追加换行并运行 `make version`，再还原原内容并重建。两个版本各自 53 次都从发布标签变成带 -dirty 的标签，然后恢复原标签。跟踪器对导出源码的观察不足以支持给原项目删除这些依赖的建议。[2024a 的版本依赖与配方](https://github.com/eggert/tz/blob/380c07cef01c71c1f93e9709d9f8c79b91cff063/Makefile#L616-L676)

## 重跑条件

服务器预置镜像 ID 为 `sha256:548752eeae6ae6ea598e0a5aa9e26874bb27c3065b22e554e800a6595b1e8d53`，工具链为 GNU Make 4.4.1、GCC 14.2.0、mawk 1.3.4、strace 6.13、coreutils 9.7。每次检测新建独立容器，先在快照副本运行 `make clean`，再跟踪表中目标。客户端得到成功状态表示检测完成，结论按上表单独判定。

| 仓库 | 发布版本 | target 提交 |
|---|---|---|
| nodejs/http-parser | v2.9.3 | a0c034c0c7698c08f8dc8c8d0257305f6280c27b |
| nodejs/http-parser | v2.9.4 | 2343fd6b5214b2ded2cdcf76de2bf60903bb90cd |
| eggert/tz | 2024a | 380c07cef01c71c1f93e9709d9f8c79b91cff063 |
| eggert/tz | 2025b | 7e1145bfdb9630c127841dc8ce808a937a300938 |

将两仓库分别登记在 data/http 和 data/tz，设置 A11_PREPARED_IMAGE_ID，启动网关、BuildChecker 和内部容器执行器。用上表的提交与目标代入 API 文档的 target-check 示例，分别指定新的 key 和输出目录。复核 CSV 的行号以对应任务的 downloads/target-full 为根目录。原始下载、对照脚本与结果保存在本地 work/buildchecker-general。[客户端请求与下载命令](../../api/README.md)
