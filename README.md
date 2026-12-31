# 青石 · Grey FGO Bot

面向 QQ 群的 FGO 机器人和配套网页。群管理员可以按群启用指令，成员可以管理本人绑定的多个账号、查看统计长图、导出好友名单，或加入五星从者报菜名房间。

## 功能入口

| 模块 | 入口与用途 |
| --- | --- |
| QQ 机器人 | 通过 AstrBot 接入 QQ 官方机器人，支持指令帮助、群权限、并发设置和消息回复。另附 Node.js 消息适配器。 |
| 账号管理 | `/connect` 支持本人 QQ 确认、国服 iOS 和安卓、日服授权、多账号与默认账号。新绑定在验证登录成功后才落库。 |
| 统计与导出 | 抓包、素材缺口、图鉴、羁绊圣晶石、五星召唤明细、最欧及最非卡池、统计长图。 |
| 强度分析 | `/strength/`。抓包-强度按全从者计分，图片仅展示五星。抓包-强度5星仅将五星纳入统计和排行。评分供参考。 |
| 好友档案 | `/friends` 查询好友、上次登录时间并导出 Excel。`/supports/` 按好友筛选普通、活动和冠位助战及礼装。 |
| 定时任务 | 预约上线、预约上线列表、取消预约上线，青苹果兑换与预约兑换。可分别设置群权限。 |
| 群服务 | 群日报、断签提醒、签到图片、B 站动态、今日猪猪、美食与 AI 聊天。部分服务需要另外配置数据源及平台权限。 |
| 五星报菜名 | `/roll/` 支持邀请码、最多 50 名参与者、观战、选座、个人图鉴、手动或自动上传、揭晓动画和回放。 |
| 管理台 | `/admin/` 管理分群权限、并发、提醒、订阅和管理员解绑。 |

指令以 [帮助菜单](app/astrbot-bridge.mjs) 和 [权限定义](app/astrbot_plugin_food_fgo/group_policy.py) 为准。网页只包含上表中的功能。云端运行数据、原始请求、账号、应用密钥、管理员密钥及部署历史均不随源码分发。

## 先运行本地检查

需要 Git、Python 3.12 和 Node.js 24。下面是 Linux 环境下的示例。统计渲染另用 Python 3.13，详见 Dockerfile。

~~~sh
python3.12 -m venv .venv
. .venv/bin/activate
pip install -r app/linux/requirements-bot.txt -r app/linux/requirements-jp.txt
sh prepare-exporter.sh
cd app
node astrbot-bridge.mjs --help-text
node --test *.test.mjs test_*.mjs test-*.cjs sites/qsnnn-connect/scripts/test-strength-qq.mjs
python -m unittest test_capture_sync test_profile_dispatch test_online_tasks test_friend_reminders test_support_search
(cd greyroll && python -m unittest discover)
~~~

准备脚本拉取固定版本的 [FGO Stat Exporter](https://github.com/ayamedog/fgo-stat-exporter/tree/39f4e5ff71d63625608b7c6b3745590520063c24)，应用卡池和统计字段补丁，再准备静态资料目录。已有 vendor 目录中的同名项目不会被覆盖。更新帮助图可在 app 内运行 `python make-astrbot-help-card.py`，需要中文字体。

## 自托管准备

部署模板使用 Docker Compose、Nginx 和 Caddy。请先在隔离环境验证。默认不会启动 QQ 消息消费进程。公开站点需要自己的 HTTPS 域名、QQ 开放平台应用和已完成初始配置的 AstrBot 环境。

1. 在仓库根目录运行一次准备脚本，然后复制 .env.example 为 .env，填写域名、对外 HTTPS 地址及管理员来源。ONLINE_ADMIN_QQ 需要同时匹配已登记的管理员身份。
2. 新环境可用以下命令创建本地状态密钥并初始化绑定服务。已有环境需保留原密钥和加密数据。容器内服务以 UID 10001 运行，请确保它能读取密钥、写入状态目录。不要覆盖现有密钥。

~~~sh
mkdir -p private/gateway state/data/protocol
(umask 077; set -C; head -c 32 /dev/urandom > private/state.key)
sudo chown 10001:10001 private/state.key state/data state/data/protocol
docker compose config --quiet
docker compose build binding-web
docker compose run --rm --no-deps --entrypoint python binding-web /app/linux/init_relay.py
~~~

3. 以下依赖按使用的功能提供。生产配置只放在仓库外或受忽略规则保护的本地目录中。

| 本地位置 | 用途 |
| --- | --- |
| state/data/astrbot/runtime/data/cmd_config.json | AstrBot 自行生成的配置，包含 QQ 平台和群白名单。 |
| state/data/protocol/game-protocol.json | 国服登录与扫码所需的应用参数，格式参考导出器项目。 |
| state/data/protocol/jp_app_parameters.json | 日服接入需要的独立配置，未配置时日服授权不可用。 |
| vendor/fgo-resources | 统计渲染需要先放入导出器生成的资源目录，包含 active.json。后续可使用 app/linux/update_chaldea_data.py 更新。 |
| private/gateway/ai-gateway.json | 可选的 AI 网关，需要 api_base、model、key 三个字段。 |
| vendor/dynamic-bot | 可选的 B 站采集器及其运行文件。今日猪猪另需在 AstrBot 安装 [对应插件](https://github.com/1023286457/astrbot_plugin_qq_pig)，资源同步见 app/linux/sync_pig_catalog.py。 |

4. 先在内网启动所需服务，核对回调域名、权限和数据目录。管理台首次启动生成 state/data/astrbot/admin/access-key.txt，建议再用访问控制限制后台来源。确认同一机器人没有旧实例在线后，才运行生产启用步骤。按需添加 roll-scan、friend-reminders、bili-collector 和 bili-delivery 等服务。

~~~sh
docker compose up -d binding-web friends supports greyroll admin nginx
docker compose run --rm --no-deps binding-web activate --old-client-stopped
docker compose --profile production up -d bot connect-agent
~~~

上述命令只启动内网反向代理。核对 DNS 与证书配置后，可按需启用 https 服务。第三方登录验证由账号本人完成。请仅处理获授权的账号数据，群日报采集前应告知群成员。避免在 issue、日志和截图中公开身份、登录响应或凭据。

## 数据与声明

非官方项目。游戏图像和文字归各自权利人所有。数据和工具参考 [Atlas Academy](https://atlasacademy.io/)、[Chaldea](https://github.com/chaldea-center/chaldea) 及 FGO Stat Exporter。各模块保留相应来源说明，详见 [羁绊](app/astrbot_plugin_food_fgo/BOND_QUARTZ_NOTICE.txt)、[素材](app/astrbot_plugin_food_fgo/MATERIAL_DATA_NOTICE.txt) 和 [日服适配](app/astrbot_plugin_food_fgo/JP_PROTOCOL_NOTICE.txt)。第三方项目和素材的许可由其各自权利人规定。
