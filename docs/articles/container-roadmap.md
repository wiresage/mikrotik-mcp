# RouterOS `/container` 能力评估与扩展路线图

本文评估 MikroTik MCP 对 RouterOS 容器功能的支持，并给出实现完整 `/container` 管理能力的工作项和优先级。当前实现目标为 RouterOS **7.25.3**；所有命令和参数以官方 [RouterOS 7.25 Container 手册](https://manual.mikrotik.com/docs/7.25/containers/) 及其 [7.25 CLI reference](https://manual.mikrotik.com/docs/7.25/cli-reference/container/) 为准。设备实际 CLI 与 RouterOS 7.25.3 release changelog 是最终依据。

## 结论摘要

- **当前状态：P0 单测验证完成；P1 配置资源、常用运行属性、健康检查和资源状态读取已实现；P2 生命周期、保存、只读前置检查、网络检查/预览和有界单次命令已实现。** 已在实体 RB5009（RouterOS/container 7.25.3，ARM64）完成源码 MCP 只读检查、隔离 veth 容器生命周期、单平台归档导入、GHCR 镜像加速、shell timeout、env/mount 持久性及 save/repull/update 验证。其余设备型号与 RouterOS 版本覆盖、完整 devices 参数支持和网络自动变更仍未完成；`privileged` 按项目要求明确不实现，`check-update` 未见于官方 7.25 CLI reference。Firewall 检索不等于完整策略分析或端到端连通性判定。
- **能力边界比 `/container` 主菜单更大。** 实际容器工作流还涉及 `/container/config`、`/container/envs`、`/container/mounts`、`/container/shell` 和生命周期命令；网络接入通常还要配置 `/interface/veth`、bridge、IP 与 firewall。镜像文件可由已有文件传输能力上传，但镜像架构、设备存储和容器功能开关均需考虑。
- **建议按只读基础、配置资源、容器生命周期、受限命令执行、网络组合工作流逐步交付。** 不应把完整支持理解为一次性开放任意 RouterOS 命令。
- **风险等级高。** 官方警告容器功能默认禁用、启用需要设备侧物理确认，第三方镜像可能扩大攻击面甚至危及 RouterOS 主机。因此，初始版本应只提供面向显式目标的工具，镜像更新、强制终止、删除和容器 shell 等能力必须使用诚实的写入/破坏性注解并进行严格输入校验。

## 当前工程进度

| 项目 | 当前情况 | 对扩展的影响 |
|---|---|---|
| Scope 架构 | 已按 area 注册 `scope/container/`，主菜单和依赖资源模块保持扁平 | 后续属性和生命周期工具继续归入 container area；只有跨 area 复用的 helper 才移动到 `_shared/` |
| 工具约定 | MCP 工具使用 `READ`、`WRITE`、`WRITE_IDEMPOTENT`、`DESTRUCTIVE`、`DANGEROUS` 注解；命令经 SSH 执行 | 要明确区分建/改/启停/重拉镜像/删除/shell 执行等语义，并保持操作有界 |
| RouterOS 写入校验 | `scope/_shared/results.py` 提供拒绝与缺失判断；成功写操作需复核，空输出不代表成功 | add/set/remove、start/stop/update 等必须覆盖拒绝响应及结果验证 |
| 输入与秘密处理 | `ros_quoted()` 用于自由文本；敏感结果隐藏由 `configured_mcp_server.py` 配置 | env 值、registry 密码等需要转义、脱敏；不得在日志或 `ctx.info` 泄露秘密 |
| 自动化保障 | 每个工具域有单测；API 清单由 `docs/api-coverage.yml` 生成 | 新工具必须同步 manifest、测试、参考文档；RouterOS 版本差异需设备验证 |
| API 覆盖 | `/container`、config、envs、mounts、生命周期、save 和复合前置/网络检查已登记 | `check-update`、privileged/devices 和网络变更仍未覆盖；manifest 标明 planned/accepted gaps |
| P0 首批进度 | 基础列表、创建、更新、启停和删除工具已有单测、参考文档和 coverage 登记 | 本地验证完成；实体 RB5009 7.25.3 已通过隔离容器基本生命周期验证 |

## 完整能力范围

“完整”在本路线图中指可安全管理 RouterOS 暴露的容器相关控制面，而不是实现 Docker API 或任意 shell。覆盖面建议如下：

1. **发现和状态**：读取容器列表及状态/镜像架构/接口/启动策略等字段；读取全局 registry、tmpdir、内存限制设置；读取 env 和 mount 清单。对可能含秘密的字段实行隐藏或默认不返回。
2. **容器配置及生命周期**：创建容器（远程镜像或本地归档）、读取/修改/删除、start、stop、kill、repull、update；提供名称/id 选择与每次操作后的状态复核。
3. **容器运行属性**：RouterOS 7.25 支持 `interface` 多值、`envlists`、`mountlists`、`restart-policy`、`restart-interval`、`restart-max-count`、`memory-high`、`memory-max`、`swap-max` 等。MCP 已覆盖常见身份、网络、列表、资源、重启、healthcheck、hosts 和 tmpfs 属性；物理设备透传、privileged 仍待安全评审。
4. **依赖资源**：管理 `/container/envs`（list/key/value）和 `/container/mounts`（list/src/dst），以及 `/container/config`（registry-url、tmpdir、memory-high、username/password）。env 和 registry 凭据具有秘密属性。
5. **运行时入口**：支持有时限的容器 shell / run 命令，或明确排除交互式 shell，仅提供有界命令执行。避免无超时等待、无限流式输出及任意命令拼接；`no-sh`、user 和 timeout 等参数要经过单独审查。
6. **可选网络组合能力**：容器实际部署可能要求 veth、bridge、IP/IPv6、NAT、防火墙规则与端口转发。这些属于多个现有 area 的组合配置；宜先提供只读检查和方案/预览，再通过明确工具逐项变更，不要把其伪装成 `/container` CRUD。
7. **设备前置条件和边界**：container package、device-mode 开关/物理确认、CPU 架构、镜像架构、内存与外部存储空间。MCP 可以检查并解释前置条件，但不能绕过物理确认或代替用户安装 package。

## 工作列表与优先级

优先级含义：**P0** 为建立安全且有用的首个可交付版本；**P1** 为补齐日常管理及依赖资源；**P2** 为完整运行时和部署体验；**P3** 为高风险或版本依赖较强的增强能力。

| 优先级 | 工作项 | 验收要点 / 依赖 |
|---|---|---|
| P0 | 定义 area、工具命名、字段支持矩阵和 RouterOS 版本基线 | 列出 `/container` 子菜单、命令类型、只读/写入注解、敏感字段及版本差异；明确不支持任意命令代理 |
| P0 | 建立 `scope/container/`、app 注册、area charter 和参考页骨架 | 符合仓库 layout 规则；文档、manifest 和注册同步提交 |
| P0 | 容器列表、详情/状态 | 已实现列表和按名称查找；对 `print detail` 的 Flags legend 正确判断空结果；全局配置读取排在 P1 |
| P0 | 安全共用层：容器选择器、校验和写结果确认 | 不将 print 序号当作跨连接稳定 id；名称/路径/数字/枚举校验；任何写命令的 stdout 都按拒绝处理并确认落地 |
| P0 | 创建、修改、删除容器基础工具 | 已实现：`add` 支持 remote-image/file；set/remove 先确认目标存在；delete 使用 `DESTRUCTIVE` 并确认 stopped 或 download/extract failed 状态 |
| P0 | start / stop 和状态验证 | 已实现：start/stop 使用幂等写注解；识别拒绝并读取操作后的状态；响应不会把请求接受误报为已运行 |
| P0 | 单元测试覆盖与拒绝测试 | 已添加精确命令、拒绝、缺失、空列表、输入校验与停止态测试；新增写工具纳入全局写真实性测试 |
| P1 | `/container/config` 读取与安全修改 | 已实现 registry URL、tmpdir、layer-dir、memory-high、memory-max、swap-max、username/password；密码永不回读，命令和通知显式脱敏；swap 仍须设备侧 device-mode 前置配置 |
| P1 | `/container/envs` 管理 | 已实现按 list/key 的增删改查；列表只读名称、不返回 value；value 使用 `ros_quoted()` 并从日志/通知中脱敏 |
| P1 | `/container/mounts` 管理 | 已实现 list/src/dst/mode 增删改查；校验路径；文档说明 src 缺失时 RouterOS 可能初始化持久数据 |
| P1 | 扩展容器运行属性 | 已实现 `check-certificate`、`ignore-remote-image-change`、comment、直接 env、单个直接 mount、多个 veth、hostname/domain/workdir、DNS/default-dns、env/mount 列表、user、CPU 亲和、内存/Swap/SHM 限制、restart/stop policy、entrypoint/cmd、healthcheck、hosts、tmpfs；仅开放文档明确的 `serial0` 透传；其他 devices 映射仍待硬件验证；`privileged` 明确不实现 |
| P1 | 镜像文件工作流 | 已校验归档已上传并在前置检查报告目标架构；通过现有 SFTP 上传工具传输。MCP 不解析大镜像归档自动比对架构，需按目标 CPU 架构构建并由管理员确认 |
| P1 | API coverage 与参考文档完整更新 | 已登记当前已实现工具，生成 API checklist 并通过结构检查 |
| P2 | repull、update、kill、restart | 已实现精确名称目标、操作后状态复核；repull/update/kill 标记为破坏性，kill 要求显式信号 |
| P2 | save OCI archive | 已实现命名目标、文件路径校验、禁止覆盖已有文件和保存后文件存在性复核；文档说明 archive 可能含 env 与持久数据 |
| P2 | 有界 shell/命令执行 | 已实现仅限运行中容器的单次非交互命令；RouterOS timeout 限制 1–120 秒，SSH 收集上限 32 KiB，Safe Mode 下拒绝，敏感隐藏模式不注册该工具；持续交互式 shell 仍不支持 |
| P2 | 只读部署前检查 | 已实现 package、device-mode、目标 veth 与可选 env/mount list 检查；不可读字段返回 unknown，不自动启用容器功能 |
| P2 | 容器网络编排辅助 | 已实现 `/interface/veth` 的创建、读取、更新和安全删除，只读 veth/bridge-port/IPv4/IPv6 与基于地址/接口的 IPv4/IPv6 NAT/filter 检查，以及按官方 7.25 bridge+NAT 示例生成的 IPv4 配置预览；预览不下发，bridge/IP/NAT 配置仍由各自 area 工具或管理员执行。完整规则求值和端到端可达性仍待实现 |
| P3 | RouterOS 设备集成验证 | 已在实体 RB5009/7.25.3/ARM64 验证源码 MCP、veth、镜像拉取、归档、生命周期、shell timeout、env/mount 持久性、save/repull/update 及清理；后续主要覆盖其他硬件型号和 RouterOS 版本 |
| P3 | 高风险细节与前向兼容 | 覆盖新版容器属性和多 IP/IPv6 veth 组合；明确各参数最早版本，不以 beta 观察直接宣称普遍支持 |

### 设备验证记录

- **2026-12-13，实体 RouterBOARD 接入：** 本机 `mcp_servers.mikrotik` 已切换为从当前仓库以 `uv run --frozen mcp-server-mikrotik` 启动，原有连接环境变量保留。通过当前源码的 stdio MCP 客户端连接实体 RB5009UG+S+，识别 286 个工具。设备运行 RouterOS 7.25.3、container 包 7.25.3，架构 ARM64，device-mode 的 `container` 已启用；已有 `sing-box` 容器和 LAN veth，验证中保持不动。Codex 应用需重新加载配置后才会采用新启动项。
- **实体兼容问题修复：** 设备真实输出暴露三项 RouterOS 7.25.3 差异：device-mode 输出为 `container: yes`；`/container/config` 仅接受裸 `print`；IPv6 NAT 字段为 `to-address`，且 CLI 的 `bad parameter` 等拒绝文本需识别为错误。分别由提交 `26e1cd9`、`1c140ed`、`9d0f0eb` 修复；修复后的源码 MCP 已在设备上正确读取 device-mode、全局配置及 IPv4/IPv6 firewall 查询结果。
- **隔离 ARM64 容器验证：** 在不接入现有 LAN bridge 的临时 veth 上，以单平台 BusyBox 归档导入 ARM64 容器，验证创建、启动、运行有界 shell 命令、停止和删除；之后容器、veth 和上传归档均确认清理。直接通过 `docker.io/library/busybox:1.36` 拉取失败，RouterOS 日志报 `Address not available`。
- **镜像加速器对比与实测：** 对用户提供的四个地址进行本机探测，DaoCloud 的 `/v2/` 响应最快（约 0.19 秒）；Huecker 的 manifest 请求超时，Timeweb 的 BusyBox manifest 约 0.98 秒，noohub DNS 解析失败。随后实体设备通过 DaoCloud GHCR 地址 `ghcr.m.daocloud.io/containerd/busybox:1.36` 成功拉取，耗时约 11.7 秒，确认 ARM64、启动及 shell 命令成功；测试容器和 veth 均清理，既有 `sing-box` 保持运行。Docker Hub 镜像可使用 `docker.m.daocloud.io/<namespace>/<image>:<tag>`，GHCR 可使用 `ghcr.m.daocloud.io/<owner>/<image>:<tag>`；具体可用性仍取决于设备到加速器的网络路径。DaoCloud 前缀规则见[官方镜像说明](https://github.com/DaoCloud/public-image-mirror)。
- **实体 shell timeout 验证：** 在 RB5009 上运行 ARM64 BusyBox `sleep 600`，通过 MCP 执行 `sleep 30` 并设置 2 秒 RouterOS shell timeout；RouterOS 返回 `exited with signal 9`，工具报告命令未正常完成，实际约束符合预期。随后 `echo timeout-still-running` 成功，证明 timeout 不会破坏容器后续命令执行。
- **实体 env/mount 持久性验证：** 在 RouterOS 上创建临时 env list 和 mount list。首个容器读取 `APP_MODE=phase-one` 并将标记文件写入 `/state`；删除该容器后把 env 更新为 `phase-two`，创建第二个容器，确认读取更新值且之前写入的文件仍存在。env 工具结果未暴露变量值；测试容器、veth、env/mount 定义和文件目录均在结束后删除。
- **实体 save/repull/update 验证：** 对临时 ARM64 BusyBox 容器执行 save，将 tar 归档从设备下载并解析出有效成员，然后依次 repull、update；RouterOS 均回到 stopped，随后容器重新启动并成功运行有界 shell 命令。归档、容器及 veth 清理已确认。
- **2026-12-13，集成验证：** 启动 Docker Desktop 后，`uv run pytest -m integration -q` 得到 3 passed、1 skipped；现有用户管理集成通过，veth 用例因隔离 RouterOS 镜像没有启用 `container` 包而跳过。新 veth 生命周期和 direct mount 尚未得到设备实测证明。
- **2026-12-13，网络预览阶段后复验：** `uv run pytest -m integration -q` 再次得到 3 passed、1 skipped（228.44 秒）；跳过仍是测试镜像没有启用 `container` 包。新增 `plan_container_networking` 是纯本地命令预览，未对路由器执行变更，不依赖设备集成覆盖。
- **2026-12-13，本地 7.25.3 集成镜像验证：** 新建 `mikrotik-mcp/routeros:7.25.3-container`，以官方 install-image 中的 x86 `14.npk` 与单独的 `container-7.25.3.npk` 做字节一致性校验；按 package 上传/重启流程安装 container 包，并通过 CHR Stop/Start 确认 device-mode。最终读回 RouterOS 7.25.3、container package 7.25.3、`container: yes`。使用本地镜像运行集成测试得到 **4 passed**，包含 veth 创建、读取、属性更新与清理。复现步骤见 [`tests/integration/routeros-image/README.md`](../../tests/integration/routeros-image/README.md)。
- **2026-12-13，容器生命周期集成验证：** 在现有 7.25.3 CHR 镜像上新增端到端用例，通过远程拉取 `busybox:1.36` 验证 `/container` 创建、start 状态读取、有界 `shell` 单次命令、stop 状态读取和清理。BusyBox 默认命令会立即退出，因此测试以 `sleep 600` 保持容器运行；单项复验与完整集成组均通过，完整组结果 **5 passed**。这确认 CHR 上的远程镜像拉取与基本生命周期可用。
- **2026-12-13，本地归档上传与导入验证：** 新增集成用例用 Docker 29 导出 amd64 BusyBox 镜像，将 OCI image-store 内容转换为单平台 Docker archive，经 `upload_file` 上传，再用 `/container add file=...` 导入、启动并运行有界命令，最后清理容器、veth 和归档；7.25.3 CHR 单项验证通过。未经筛选的 Docker 29 多平台 OCI archive 在该 RouterOS 上进入 `DOWNLOAD/EXTRACT FAILED`，因此测试显式生成兼容的单平台 Docker archive。该失败状态也暴露删除工具未接受 RouterOS 的 `F` 终态；现已将明确的下载/解压失败状态视为非运行态并补充单测。
- **2026-12-13，env/mount 持久化验证：** 新增 RouterOS 7.25.3 集成测试，创建 `/container/envs` 与 `/container/mounts` 列表，启动 BusyBox 读取 env 值并写入挂载目录；删除首个容器后更新 env list，再创建第二个容器，确认读取到更新值且挂载文件仍存在。测试同时确认 env list 读取不暴露变量值。单项和完整集成组验证通过。
- **2026-12-13，save/repull/update 集成验证：** 在 7.25.3 CHR 上成功保存容器、经 `download_file` 读回非空 tar、执行 repull 与 update 并等待 RouterOS 回到 stopped，之后重启容器并运行命令；单项验证通过。保存归档（默认模式和 `commit_changes=true`）均可下载，但本机解析只观察到 `blobs/sha256/layer`，没有常规 `index.json`/`manifest.json`；因此目前只确认 RouterOS 内部保存、传输和镜像维护操作，不宣称该文件可直接导入 Docker/Podman。此格式差异仍需在其他 RouterOS 设备或版本上复核。命令超时和实体设备行为仍待验证。
- **2026-12-13，有界命令超时集成验证：** 在 7.25.3 CHR 运行 `sleep 30` 并设置 2 秒 RouterOS shell timeout，命令在 15 秒内返回 `exited with signal 9`；工具现在将该结果标为“未正常完成”，后续短命令仍能在容器内成功运行。单项集成验证通过；实体设备 timeout 行为仍待验证。
- **实体验证边界：** 所有验证使用隔离临时 veth，没有修改设备现有 bridge/IP/firewall 配置；最终确认设备仅保留原有 `sing-box` 容器和 `docker` veth，测试 env/mount list、临时归档均为零。当前实体证据仅覆盖 RB5009/7.25.3/ARM64；其他机型、架构和 RouterOS 版本仍需抽样验证。

### 建议交付切片

1. **切片 A：只读基础 + create/start/stop/delete**（P0）。工具、测试和实体 RB5009 7.25.3 基本生命周期验证已完成。
2. **切片 B：配置依赖**（P1）。全局配置、env 和 mount 工具与文档已完成；继续补齐容器属性后收尾。
3. **切片 C：镜像维护和运维入口**（P2）。实现 update/repull/kill；shell 需单独评审超时、输出与权限边界。
4. **切片 D：部署体验与兼容性**（P2/P3）。部署前检查、IPv4 网络预览和 RB5009 ARM64 重点验证已完成；剩余为跨型号/版本/架构覆盖及更完整的 firewall 策略评估。

## 设计与安全约束

- 容器启用开关由 Device-mode 控制，默认关闭且需要现场物理确认。MCP 工具应提示管理员手动完成前置步骤，不应提供绕过机制。
- `privileged` 容器属性按用户明确要求永久排除在本项目实现范围内；不得把它作为待办或通过其他工具间接开启。
- 不提供“执行任意 RouterOS 命令”或持续交互式 shell。容器单次命令工具属于 `DANGEROUS`，必须精确命名目标、用 RouterOS timeout 和 SSH 字节上限约束执行，并在 Safe Mode 与 sensitive-hiding 模式下禁用。
- 依据语义选择注解：读状态用 `READ`；add/create 用 `WRITE`；可重试的 set/start/stop 等根据幂等性选择 `WRITE_IDEMPOTENT`；remove/kill 用 `DESTRUCTIVE`；任何可能覆盖镜像、数据或导致设备失联的动作应评估 `DANGEROUS`。
- 所有 RouterOS 写操作需识别“成功无输出、拒绝有输出”的行为并验证结果。状态可能异步变化，工具应提供有界轮询或明确返回“已接受，仍在准备/提取”。
- 对任意文本统一用 `ros_quoted()`；对用户名、镜像名、接口、路径、timeout、CPU 列表等按类型校验。不要通过拼接列表查询构造未经验证的 `find`。
- 容器 env、registry 密码以及任何可由 `print detail` 暴露的 secret 均不能进入 `ctx.info`、日志或明文测试 fixture；敏感隐藏模式需要实际验证。
- 官方文档警告外部镜像可能危及 RouterOS 本身；交互结果应清楚标示目标镜像和设备。默认只触达用户明确指定的设备与容器，不自动批量启动或更新。

## 完成定义

当以下条件全部满足，才可把 `/container` 从 out-of-scope 移出：

- 对目标 RouterOS 7.x 版本确认命令与字段；工具、注册和 `docs/api-coverage.yml` 覆盖所有已承诺子能力。
- 每个写工具有成功/拒绝/缺失路径的单元测试；写真实性测试覆盖所有新增写入工具。
- 每个工具有诚实的安全注解、输入校验、结果复核；秘密在正常和 sensitive-hiding 模式下都不会泄露。
- 用户文档覆盖前置条件、持久存储、架构兼容、镜像来源、网络暴露、shell/更新/删除风险。
- `uv run python scripts/api_coverage.py --write`、`--check` 与 `uv run pytest -m "not integration"` 通过；需要设备行为证明的部分另有集成验证记录。

## 参考资料

- [RouterOS 7.25 Container 手册](https://manual.mikrotik.com/docs/7.25/containers/)：菜单属性、config、env、mount、镜像拉取、网络示例、shell 与资源提示。
- [RouterOS 7.25 Device-mode CLI reference](https://manual.mikrotik.com/docs/7.25/cli-reference/system/device-mode/)：容器功能开关和确认行为。
- [RouterOS 7.25.3 release notes](https://github.com/elseif/RouterOS/releases)：该版本修复 veth 延迟链路就绪后的 bridge port 状态问题。
