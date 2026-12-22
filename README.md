# 灵灯 QQ（非官方） · LingDeng QQ

**[NeroNet 官方仓库](https://github.com/RinkaSK/NeroNet) · [原创部分 MIT](LICENSE) · [第三方许可与技术说明](THIRD_PARTY.md) · [群管理手册](QQ群管理.md)**

在 Unraid 上部署 QQ 群管和「梦幻精灵」。一个容器可运行两个独立的 QQ 客户端，副号按需启动。管理 QQ 可以直接私聊精灵，群内通过真实 @ 互动。Hermes 和飞书使用独立的适配器与授权。

本项目免费提供源码和自用构建脚本。整套集成仅供非商业使用，须遵守 [NeroNet 许可全文](LICENSES/NeroNet/LICENSE.zh-CN.md)。不包含 QQ 安装包、第三方发行包、登录资料、模型密钥或预制镜像。

## 从这里开始

- [首次部署](#首次部署) 前准备 Linux(我用的Unraid)、Docker Compose、已就绪的 Hermes 和 GPT 兼容模型服务。对照脚本检查路径、服务地址与专用网段。不要把运行数据放入仓库。
- 在「设置 → 动作权限 → 动作档案 → QQ 群管理」指定管理 QQ。逐群核验机器人身份，登记、接管后按需开启欢迎、问答、群规、日报和广告复核。仅允许接管机器人有管理权限的群。
- 在「日志与事件」按警告和错误筛选。正常退出与恢复连接记为信息。保留断线、清理失败、未识别通知和字段丢弃记录，便于核对。
- 还是让AI来搞定吧，省事。

## 两个客户端，一个容器

[主号控制台](http://192.0.2.10:5099/) 的「运行总览 → QQ 机器人管理」显示主号、备用档案和副号状态。日常只启动主号。点「启动副号」并确认后，可打开 [副号控制台](http://192.0.2.10:5101/) 登录第二个 QQ。两个在线客户端各自占用内存。用完点「停止副号」释放资源，保留本机登录资料。访问副号页面、查询状态、重启容器都不会启动副号。主号切换不重启副号。

| 授权 QQ 好友或绑定的飞书私聊 | 作用 |
| --- | --- |
| `/qq 机器人` | 查看全部主号档案，以及副号运行和在线状态 |
| `/qq 启动副号`、`/qq 停止副号` | 手动启停第二个客户端 |
| `/qq qr`、`/qq qr 副` | 分别返回主号或副号的扫码页。在受信局域网内验证管理密码，用对应手机 QQ 扫码 |
| `/qq 退出`、`/qq 退出副号` | 隔离本机 QQ 登录资料，下次需要扫码。主号返回扫码页，副号停止。手机 QQ 保持登录 |
| `/qq 切换 QQ号` | 使用已有主号档案或新建。无需先退出。固定副号请用启动副号。新档案的群管默认关闭 |
| `/qq 副 群列表 1`、`/qq 副 已管群`、`/qq 副 群管` | 查看副号群列表和群管功能。副号也接受独立管理 QQ 的 # 命令 |
| `/qq 取消账号` | 取消本次私聊中的待确认操作 |

启停、切换和退出需在原私聊 90 秒内亲自发送返回的 `/qq 确认账号 确认码`。模型只能预览。主号断开后使用飞书继续操作。登录页只在控制台显示实时二维码。群成员导出、普通 Hermes 对话和未加“副”的群管命令只使用主号。普通群聊和非授权账号不能操作登录。

「清除登录记录」仅在对应控制台可用，需要二次验证并输入当前账号。此操作会删除该档案的本机登录资料、已隔离的资料、缓存和本地聊天记录。保留账号绑定、控制台配置和群管数据库。切号无需清除。切换后可能需重新登录面板。

### 运行方式

主号 Linux 用户 1000 和副号用户 1001 各自运行 NeroNet、QQ 和独立虚拟显示，按用户停止进程。固定入口仅分配用户和处理退出信号，QQ 没有管理员权限。主号使用 /data 和 /data/profiles/账号，副号使用 /second。用户目录彼此不可读。共用群管容器和面板，按号分隔数据库与连接。没有挂载 Docker 套接字。容器启动时会丢弃副号的旧请求。空闲时仅保留轻量的启动监听，副号 QQ、NeroNet 和虚拟显示均不运行。

## 登录时的日志

先查看登录状态和近期心跳。NeroNet 2.3.2 的群公告动作由 `group-notice` 权限档案提供。单项动作解析器不接受以下划线开头的名称。升级旧部署可执行 `bash normalize-actions.sh` 清理三个重复选项。脚本会检查并备份原文件，保留原有权限档案。新的管理页面不再提交这些无效单项。

- `upperEnabledActionsUnsupported` 仅列出 `set_group_leave(is_dismiss)` 时，对应群主解散群的附加权限检查。其他动作需单独核对。
- `upperNoticeIgnored` 表示未识别或未处理某类通知。若确实缺少群事件，请对照通知类型和时间核查。
- `oneBotReverseUnavailable` 说明连接中断。检查后续是否出现 `oneBotReverseConnected` 及新的在线心跳。持续中断时请排查对应适配器。

## 日常使用

- 从「设置 → 动作权限 → 动作档案 → QQ 群管理」开始。请阅读[群管操作手册](QQ群管理.md)。

- Windows 可运行 `login-qq.cmd` 打开主号扫码页，`secondary.cmd` 打开主面板启停副号。
- 可信局域网直接打开 http://192.0.2.10:5099/ 。HTTP 不加密，请勿将端口转发到公网。也可以运行 `open-panel.cmd` 建立 SSH 隧道，在本机打开 http://127.0.0.1:5099/ 。助手会在本机终端显示初始密码。建议通过隧道完成首次登录，阅读使用须知和数据说明并设置新密码。关闭窗口会结束转发。地址与当前局域网绑定，换主机前请检查脚本和 Compose。
- 容器健康表示服务能响应。扫码状态请看面板。主号档案见 `control/registry.json`，当前档案的 `bot/startup-result.json` 记录启动状态。等待登录时不要反复重启。

### 梦幻精灵 QQ Companion

管理 QQ 普通私聊直接交给梦幻精灵。`#群管` 查看命令，`/qq` 和其他斜杠指令交给已绑定的 Hermes，`/hermes 问题` 可显式切换。群内仍然需要先接管、开启问答，再 @机器人。管理 QQ 在群内也遵守这一要求。

| 行为 | 范围和保留期限 |
| --- | --- |
| 自动整理 | 仅从当前管理 QQ 的普通文字私聊提取本人明确表达的事实。模型随回复给出候选，本地检查类别和原文，同类新信息覆盖旧信息。拒收常见敏感内容和引用。近况 3 天，其他 30 天，重复确认可延长至 90 天 |
| 短期上下文 | 按机器人、群和发言人分隔，最多回看最近 6 条。默认 7 天，取全局和精灵两处较短的期限。设为 0 清除短期记录、自动笔记和待跟进事项。手工固定的笔记单独保存，最多 20 条 |
| 主动联系 | 仅主号，默认关闭。在开启自动记忆和主动联系后，按具体计划选择时机。北京时间 08:00 至 23:00 内才可能联系，刚聊过、道晚安、没有新进展时可保持安静。没有每日次数上限，每次发送前复核当前管理 QQ，群聊和飞书不接收这类消息 |
| 公告 | 可单独启用。需要联网搜索、主动联系和相关游戏兴趣。最多每 6 小时检查一次官网，只有相关新内容才请求模型判断。没有定时闲聊或空轮询模型 |
| 指令 | `记忆列表`、`记住 内容`、`忘记 关键词`、`忘记`、`停止自动记忆`、`恢复自动记忆`、`别主动找我`、`恢复主动联系`。忘记操作同时清空对应会话的短期上下文和待跟进事项，不会撤回已发出的 QQ 消息 |

精灵独立使用 `qqdesk/state/companion-账号.db`，无需额外数据库容器。模型会接收相关上下文和笔记，提取与敏感信息过滤可能出错，请勿发送秘密。策略只覆盖本项目管理的数据，QQ 自身缓存和外部模型服务的留存各自独立。群日报与广告检查另按群开关处理。语音、图像和混合回复取决于媒体能否读取、模型服务和 OneBot 动作权限。旧版群管连接若启用了 `textOnly`，请在仅限 qqdesk 的两个发送动作上按需移除该限制，保留 Hermes 约束。

面板「QQ 群管理 → 梦幻精灵 · QQ 专用 AI」设置局域网 OpenAI 兼容地址、GPT 对话模型、思考等级、图像模型、音频模型、联网搜索和保留天数。图像接口采用 `/v1/images/generations`，音频采用兼容的转写与语音接口。没有填写图像模型时不会调用画图接口。模型密钥只保存在 qqdesk 的本机权限文件和 SQLite 设置中，不提交仓库。

DeepSeek Harness 使用固定目录 `/mnt/user/appdata/neronet/deepseek-harness`，映射到 qqdesk 的 `/workspace/deepseek-harness`。QQ 只允许 `#精灵 开发 状态` 和 `#精灵 开发 检查`，不接受任意 shell。Harness 项目与 Hermes 网关分离，未安装 `dsh` 时只报告未安装。
- Hermes 网关显示 connected 只说明监听器正常。还要确认 NeroNet 已登录且反向 WebSocket 已连上。用已授权私聊查询 `/qq 管理 已管群`。未接管的群不会触发群命令。
- QQ 登录和媒体数据保存在 `/mnt/user/appdata/neronet/data` 和 `/mnt/user/appdata/neronet/secondary/data`，包含私人内容。请限制共享访问。主机内使用独立 Docker 网络，VNC 关闭。请勿公开转发端口。

## 接入范围

授权 QQ 好友和单独绑定的飞书私聊都可以发送 `/qq help` 查看命令。飞书可直接问「QQ 机器人加入了哪些群？」。查询读取当前 NeroNet 的数据，不会从 QQ 账号代发任何消息。群内不展示账号和群目录。以下命令直接由插件处理，不经过模型、终端或会话数据库。

| 私聊输入 | 结果 |
| --- | --- |
| `/qq status` | 机器人账号、反向连接和最近心跳。心跳超过 75 秒显示在线状态未知 |
| `/qq count` 或「QQ 机器人加了多少个群？」 | 机器人已加入的群数 |
| `/groups` 或「QQ 机器人加入了哪些群？」 | 按群号排序，每页 15 个。下一页用 `/groups 2` |
| `/qq find 读书` 或 `/qq find 123456` | 按群名片段或完整群号匹配，显示人数、容量和全员禁言状态。末尾可加页码 |
| `/qq top` | 已知人数从多到少排列 |
| `/qq muted` | 明确开启全员禁言的群 |
| `/qq members 西游` 或「西游相关的群有哪些，以及群成员有哪些？」 | 汇总群名含“西游”或“西遊”的已加入群，标注群主、管理员、普通成员和未知身份 |
| `/qq members 123456` 或「123456 群成员有哪些？」 | 仅查完整群号，不查相似群号 |
| `/qq members 读书、西游` | 任一条件匹配即纳入统计，按群号去重 |
| `/qq admins 西游` | 仅列群主和管理员 |
| `/qq export 西游` | 绑定的飞书私聊强制导出 Excel，也支持完整群号 |

随插件安装的 [neronet:qq-bot](neronet/skills/qq-bot/SKILL.md) 指导 Hermes 处理自然语言问题。只读工具 `qq_lookup` 依据 Hermes 绑定的会话平台、私聊类型、会话账号和本轮发送者校验权限，拒绝其他渠道和后台任务。自然语言分析可能把当前页的群资料交给已配置的模型处理。群资料来自 NeroNet 的 `get_group_list`，允许使用缓存。统计时去重，字段未知不按零处理。没有开放好友列表权限。

成员名单只由授权私聊直接请求。模型工具无法读取成员名单。先核对已加入群目录，再用实际群号请求 `get_group_member_list`，每次新查询要求刷新名单。每群按 QQ 号去重，角色按该群记录计算。同一账号加入多个群会贡献多个人次，去重账号数只计一次。汇总另标出人数不符、身份不明和请求失败的群。

QQ 私聊每页最多 20 人，每批最多 3 页，按末尾提示发送下一条命令。每个渠道仅保留最近一次成功查询的内存快照，10 分钟后失效。飞书大名单自动以 Excel 发送，依赖 Hermes 环境的 `xlsxwriter`。文件仅发送至绑定私聊，发送后删除临时文件。文件不可用时回退到分批文字。Excel 包含群汇总、群主与管理员和成员明细，管理员查询省略成员明细。外部名称始终写成纯文本。请勿将导出文件提交到仓库。

飞书默认不开放。需要在 Hermes 数据目录私下创建 `neronet-feishu.json`，只保存经核对的飞书私聊 `chat_id` 和发送者 `user_id` 两个字符串字段，使用适配器实际解析的 ID。文件归属 99:100、权限 600。禁止提交到仓库。删除文件可撤销飞书查询。修改默认频道不会改变绑定。飞书中的普通群问题不会按 QQ 查询处理。

升级到 1.4 时一起更新 `plugins/neronet` 下的 Python、清单和 skills 子目录。在 OneBot 的 hermes 节点 `actionPolicy.allow` 中保留原权限和令牌，确认有 `"get_group_list": {"params": "none"}` 并增加 `"get_group_member_list": {}`。节点权限变化后重启 NeroNet，重新加载 Hermes 插件。若已有会话未出现新工具，可用 `/new` 开新会话。安装飞书与 NeroNet 插件后可在部署目录运行下面的检查，使用模拟消息和模拟群数据，不发 QQ 或飞书消息。测试环境需有 `openpyxl` 和 `xlsxwriter`。

```bash
docker exec -i -u 99:100 -e HOME=/opt/data -w /opt/hermes hermes /opt/hermes/.venv/bin/python - < test_hermes.py
```

Hermes 仅接收已绑定好友的文字私聊。该好友兼任群管时用 /hermes 加问题明确指定。管理 QQ 由网页独立设置。群内真实 @ 机器人加内容的命令和管理 QQ 私聊的 # 命令由单独的 qqdesk 服务处理。Hermes 最高权限私聊可用 /qq 管理 及 qq_manage，模型只能查询和预览，必须由用户本人直接发送操作或确认。

## 首次部署

先在解压的源码目录执行 `bash public-host.sh "$UNRAID_IP"`，把变量设为自己的服务器局域网 IPv4 地址。仓库中的 `192.0.2.10` 为文档示例。请核对同主机的 3000 模型端口、8080 搜索端口和 Hermes 目录，修改后只在本地构建。不要将替换后的文件推到公共仓库。

需要 x86-64 Unraid、Docker Compose、curl、jq、unzip，Hermes 使用 host 网络且运行用户为 99:100，Python 有 websockets 15。先确认网段及端口空闲。仓库内的路径是当前主机的部署约定。首次安装示意如下。

```bash
# 从腾讯官网下载与 release.conf 匹配的 amd64 包，检查上游版本和使用条款
bash build.sh /path/to/qq.deb
docker network create --subnet 172.23.0.0/16 --gateway 172.23.0.1 neronet_private
# 仅在没有旧配置时执行，替换为本机账号
bash configure.sh "$PRIMARY_QQ" "$OWNER_QQ"
P=/boot/config/plugins/compose.manager/projects/neronet
mkdir -m 700 "$P"
cp docker-compose.yml "$P/"
docker pull python:3.13-slim-bookworm
docker pull nginx:stable-alpine
bash build-qqdesk.sh
bash configure-qqdesk.sh
printf neronet > "$P/name"
docker compose -f "$P/docker-compose.yml" up -d --no-build neronet qqdesk qqdesk-panel
# 在 5099 完成管理密码和协议设置。此时不必扫码。
docker compose -f "$P/docker-compose.yml" stop
bash setup-dual.sh "$SECONDARY_QQ"
docker compose -f "$P/docker-compose.yml" up -d --no-build
# 加载新的 Hermes 适配器及主账号配置
docker exec -u 99:100 -e HOME=/opt/data -w /opt/hermes hermes /opt/hermes/.venv/bin/python -c 'from hermes_cli.plugins_activation import reload_running_gateway; print((reload_running_gateway() or {}).get("platforms_restarted"))'
```

已有旧版双容器部署时，先构建新镜像并停止两个旧副号服务。运行一次 `bash migrate-profiles.sh` 校验挂载并迁移，旧副号容器将移除，账号与群管数据保留。更新 Hermes 插件后重新启动编排并重新加载网关插件。切勿重复执行迁移。身份配置与本地备份不得上传仓库。

## 群管服务

个人非官方扩展 [NeroNet](https://github.com/RinkaSK/NeroNet)。只在本机构建，不发布镜像。保留原始基础镜像，在本地派生镜像中修改上层。qqdesk-panel 在 5099 和 5101 转发页面，提供本地编译的总览和设置视图。群管请求只接收同源 JSON，在转交独立群管服务前，使用原有动作档案接口检查登录。专用网桥固定 NeroNet 为 .2、qqdesk 为 .3、面板为 .4。不要在这个网桥加入其他容器。QQ 群管不向局域网开放独立端口。WebUI 使用 HTTP，仅限可信局域网或本地隧道。登录频率限制可能按代理地址共享。

群管配置、限额及签到计数保存在 qqdesk/state。qqdesk/config 的认证和局域网模型凭据由 configure-qqdesk.sh 写入，更新模型或密钥后重新运行。该脚本同步覆盖 Compose，在运行前保留当前自定义配置并检查差异。Hermes 的 qqdesk-local.key 只允许网关用户读取。不要把上述文件或备份上传到仓库。更换联系人后需单独核对 Hermes 最高权限。更新 NeroNet 时核对面板资源路径及组件接口，先验证再发布。

## 维护

每天 UTC 04:35（北京时间 12:35）检查上游发布并在 GitHub Actions 摘要显示结果。推送时也会检查编排、Shell 语法和模拟消息权限。更新需要手动审核新版本、兼容性、许可和校验值，修改 release.conf 和 Compose 标签后，在 Unraid 上本地构建。工作流不会登录服务器、发布镜像或更新在线容器。

群内日报、广告检查与保留期限见 [群管理手册](QQ群管理.md)。自用构建会修改 NeroNet 2.3.2 上层的消息入口、历史读取和持久化。升级后须核对这些位置。已有部署需在两个账号的 qqdesk 连接与动作权限中添加 `get_group_msg_history`、`get_stranger_info` 和 `qqdesk_recall_ad`，保持 Hermes 连接的权限不变。后者只允许撤回 120 秒内匹配群、发送人、时间、序号和一次性引用的广告候选。群管每天共享 20 条 GPT 复核额度，按 QQ 账号等级处置，20 级起累计三次警告移出。等级未知时撤回高置信广告，确认撤回后在群内警告，私聊提醒管理 QQ，警告不计入移出次数。
