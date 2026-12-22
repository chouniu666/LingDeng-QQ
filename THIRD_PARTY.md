# 灵灯 QQ（非官方） · 技术说明与许可

[上游 NeroNet](https://github.com/RinkaSK/NeroNet) 允许符合其条件的非商业使用。灵灯 QQ 是独立的社区项目，与上游项目组、腾讯或网易没有隶属关系，未获其背书。源码仓库及 GitHub Release 均不提供预制镜像、QQ 安装包、Native 二进制、第三方角色或标识。

## 代码边界

[MIT](LICENSE) 适用于 chouniu666 原创的群管逻辑、梦幻精灵、Hermes 适配器、本地管理卡片、脚本、测试和文档。第三方代码、接口定位片段、依赖、外部服务及其商标保留各自的权利。MIT 不改变 NeroNet 的许可。使用整套集成时须遵守上游非商业许可和各服务条款。

| 组件 | 接入位置与分工 | 上游说明 |
| --- | --- | --- |
| [NeroNet v2.3.2](https://github.com/RinkaSK/NeroNet/releases/tag/v2.3.2) | 构建时核对归档散列。本地脚本在上层接入消息分流、保留策略、日报和日志级别，面板注入设置、账号和日志组件。匹配点改变时构建中止。Native 保持原样 | [中文许可全文](LICENSES/NeroNet/LICENSE.zh-CN.md) · [英文许可](LICENSES/NeroNet/LICENSE) · [上游第三方声明](LICENSES/NeroNet/THIRD_PARTY_NOTICES.md) |
| [Linux QQ](https://im.qq.com/linuxqq/) | 使用者另行提供符合校验值的客户端，自行确认登录 | 腾讯专有客户端，遵守其软件许可和账号规则 |
| [OneBot 11](https://github.com/botuniverse/onebot-11) | 反向 WebSocket 消息、通知及动作格式。扩展动作只在本机使用 | 协议参考，未打包实现 |
| [Hermes Agent](https://github.com/NousResearch/hermes-agent) | 可独立加载的适配器、只读查询工具和技能。飞书绑定与 QQ 精灵各自处理会话 | [原项目许可](https://github.com/NousResearch/hermes-agent/blob/main/LICENSE) |
| [websockets](https://github.com/python-websockets/websockets) 15.0.1 | 本地构建时按 SHA-256 校验 Python 依赖，提供群管连接服务 | BSD-3-Clause |
| [SearXNG](https://github.com/searxng/searxng) | 用户发起联网搜索时优先请求局域网搜索服务，没有结果时可使用 DuckDuckGo。查询词会交给搜索服务 | AGPL-3.0，单独部署 |
| [Python](https://www.python.org/)、[SQLite](https://sqlite.org/)、[nginx](https://nginx.org/) | 容器中的运行时、按账号隔离的本地存储和同源反代 | 分别遵循 PSF、SQLite 公有领域声明及 nginx 两条款 BSD 许可 |
| 兼容模型服务、[游戏公告](https://xyq.163.com/news/update/) | 模型按配置独立调用。可选公告检查只请求公开列表和官网正文，关键词在本地匹配。仓库不包含游戏资料库 | 适用相应服务的使用条款 |
| [Pillow](https://github.com/python-pillow/Pillow) 与 [Noto CJK](https://github.com/notofonts/noto-cjk) | 群聊日报在内存中绘制文字、热度图与榜单。三套夜景为本项目原创。字体从同一基础镜像中复制 | Pillow 依其随包许可，字体按 SIL OFL 1.1，镜像保留字体版权与许可文件 /app/fonts/copyright |
| 外部 DeepSeek Harness | 提供固定工作目录和状态、检查入口。未安装时报告不可用 | 不随项目提供，也不开放任意远程命令 |

## 设计参考

- [Mem0 的记忆更新设计](https://github.com/mem0ai/mem0/tree/01e71093f862b7a76d83384433f7be3a955da06e/mem0/configs)（Apache-2.0）启发了新增、更正、删除和忽略的区分。这里使用 SQLite、原文片段校验和有限类别，不需要向量服务。
- [MaiBot](https://github.com/Mai-with-u/MaiBot/tree/63208b6c22e29d8a2918e9624ab1ee3222bbcee7)（GPL-3.0）的主动唤醒和记忆生命周期设计，以及 [OpenClaw 的心跳机制](https://docs.openclaw.ai/gateway/heartbeat) 提供了选择沉默的思路。灵灯只在具体计划到期或出现相关新公告时调用模型判断。

这些参考项目没有作为依赖引入，也没有复制其代码、提示词或素材。更新上游版本时，请一并复核集成位置、散列、许可和声明。
