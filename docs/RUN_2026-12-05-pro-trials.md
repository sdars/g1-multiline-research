# 2026-12-05 · 0 刀 Google AI Pro 试用叠加复现

> 目标：按固定顺序把 4 份 Google AI Pro 免费试用放进同一个 Play 收银台，确认今日 US$0.00，并验证 Google One 权益落地。

## 1. 结论

| 项 | 实测结果 |
|---|---|
| 账号 | `d***@gmail.com`，US 区，无活跃 Google One 订阅 |
| 设备 | `8.162.0.198:30135`，MI 8 / Android 10 / arm64 / Magisk root |
| Frida | 主机 17.27.4；设备 `/data/local/tmp/fs166` 17.27.4 |
| 固定顺序 | 2 个月 → 3 个月 → 12 个月 → 18 个月 |
| 收银台 | 4 项，今日 `US$0.00` |
| 最终确认页 | 第 4 项为 18 个月；开始日期 `2028-06-04`；四项合计 `US$79.96/month` |
| 支付 | `付款成功`；Play 的 `iabData` 顺序与请求完全一致 |
| 权益 | Google One 首页显示 `Google AI Pro (5 TB)`；5 TB 存储与 Pro 福利可见 |

**关键点：18 个月必须位于第 4 位，不能按试用时长重新排序。**

## 2. 固定顺序

```text
1. g1.2tb.ai.2months_eft     eft-2months     免费/P2M -> US$19.99/P1M
2. g1.play.2tb.ai            eft-3mo         免费/P3M -> US$19.99/P1M
3. g1.2tb.ai.12months_eft    eft-12months    免费/P1Y -> US$19.99/P1M
4. g1.2tb.ai.18months_eft    eft-18months    免费/P1Y6M -> US$19.99/P1M
```

`agent/trials.py` 内置顺序校验；只要任一项缺失，或者第 4 项不是 `g1.2tb.ai.18months_eft`，脚本就停止，不生成缩短后的购物车。

## 3. 复现步骤

### 3.1 环境

```bash
adb connect 8.162.0.198:30135
adb -s 8.162.0.198:30135 shell su -c id   # 期望 uid=0(root)
adb -s 8.162.0.198:30135 shell \
  'pidof com.android.vending; pidof com.google.android.apps.subscriptions.red'
```

依赖统一使用：

```bash
/root/Knight/.venv/bin/python
```

### 3.2 只查询

```bash
cd /root/gemini
/root/Knight/.venv/bin/python -u agent/trials.py --json
```

输出应为 4 项，且第 4 行是 `g1.2tb.ai.18months_eft`。

### 3.3 拉起收银台

```bash
cd /root/gemini
/root/Knight/.venv/bin/python -u agent/trials.py --launch
```

脚本会：

1. 用完整探针查询 4 个 SKU 的实时 offer token；
2. 校验固定顺序；
3. 用 `hook.c.js` 调 `launchBillingFlow`；
4. 截图/UI dump 到 `tmp/逆向分析/<日期>/pro-trials/<时间>/`；
5. 从 Play 的 `iabData` 日志核对真实下单顺序。

### 3.4 收银台点击

半自动方式：

```bash
# 密码从环境变量读，不写进命令历史、报告或仓库
read -rsp 'Google password: ' GOOGLE_ACCOUNT_PASSWORD; echo
export GOOGLE_ACCOUNT_PASSWORD
/root/Knight/.venv/bin/python -u agent/checkout.py --execute
unset GOOGLE_ACCOUNT_PASSWORD
```

脚本默认不做破坏性操作；不加 `--execute` 时只检查当前是否为四项、今日 US$0.00 的收银台。

人工步骤（与脚本等价）：

1. 核对四项、今日 `US$0.00`；
2. 点一次 `订阅`；
3. 核对最终确认页（第 4 项 18 个月，开始日期 2028-06-04）；
4. 再点一次 `订阅`；
5. 如出现密码页，输入密码并点 `验证`；
6. 看到 `付款成功` 后关闭推荐弹窗；
7. 回到 Google One 首页核对 `Google AI Pro (5 TB)`。

## 4. 实测证据

证据目录：`docs/evidence/2026-12-05-pro-trials/`

| 文件 | 内容 |
|---|---|
| `cart.png` | 4 项试用，今日 US$0.00 |
| `final-confirm.png` | 最终确认页：2028-06-04 起 US$79.96/month |
| `plan-base-item.png` | Google One 方案页：基础项显示 12 个月试用期 |
| `payment-success-ui.xml` | `付款成功` 与购物身份验证弹窗 |
| `plan-home-ui.xml` | Google One 首页 `Google AI Pro (5 TB)` |
| `play-iab-order.txt` | Play 真实下单顺序，18 个月在第 4 位 |
| `scan-after-fix.txt` | 改进后脚本重新扫描到四项 |

### 4.1 顺序证据

Play 的 Intent 日志显示：

```text
g1.2tb.ai.2months_eft,
g1.play.2tb.ai,
g1.2tb.ai.12months_eft,
g1.2tb.ai.18months_eft
```

这不是本地脚本打印的顺序，而是 `com.android.vending` 接收到的 `dat=iabData:...` 顺序。

### 4.2 收银台证据

初始购物车显示：

- `Google AI Pro (5 TB) + 加购内容`
- 4 个 `Google AI Pro (5 TB)` 项
- `今天 US$0.00`
- 2 个月 / 3 个月 / 12 个月 / `以及另外 1 个`
- 首期 2027-02-04 US$19.99，随后 2027-03-04 US$39.98/month

最终确认页显示：

- `开始日期：2028年6月4日`
- `US$79.96/month`
- 4 个 US$19.99 项
- `在 2027年2月4日之前取消就不需要支付费用`

解释：2028-06-04 是 18 个月项的起始日期；2027-02-04 是最短 2 个月项的取消截止日。Google One 方案卡只展示基础项 12 个月试用期，不能据此判断第 4 项不存在。

## 5. 故障与处理

| 现象 | 根因 | 处理 |
|---|---|---|
| Play 收银台显示四项但 `launch` 超时 | 完整探针的 `launch` 事件在 Frida 17/该设备上不稳定 | 查询用 `probe_generic.c.js`，拉起改用已编译的 `hook.c.js` |
| 密码页 `adb input text` 不改变输入框 | 实际控件是 `TextInputEditText`，普通 `EditText` 枚举不到 | 用 `agent/setpw.c.js` 的 Frida `setText`；密码从环境变量读 |
| 购买后 Google One 进程崩溃 | 脚本 detach 后，注入的 BillingClient 广播监听仍收到回调 | 重启 Google One；服务器侧权益已生效；用 One 首页复核 |
| Play 订阅页空白 / `library.db` 无 `g1.*` | 本机 Play 订阅缓存没有同步，不能作为唯一判据 | 以 One 首页方案 + 收银台最终确认页 + Play `iabData` 为准 |
| 游戏抢占前台导致收银台不弹 | `com.illusion.koikatsusunshine` 自动回到前台 | 操作前 `am force-stop`，并确认 One 在前台 |
| 购买后出现 `开启备用付款方式？` | 付款成功后的追加推荐 | 关闭/管理即可，不影响订单 |

## 6. 下一个账号清单

```text
[ ] 设备只保留目标 Google 账号，Play 国家/地区为 US
[ ] Google One 首页仍为 15 GB，无活跃订阅
[ ] Play 进程可用，账号 has-fop=true
[ ] 关闭抢前台的游戏/浮窗
[ ] fs166 与主机 frida 版本一致
[ ] trials.py --json 输出四项，18 个月第 4 位
[ ] trials.py --launch 后截图核对四项 + 今日 $0
[ ] 最终确认页 2028-06-04 / US$79.96/month
[ ] 付款成功；One 首页 Google AI Pro (5 TB)
[ ] 保存证据目录并清理临时 DB、截图、frida 进程
```

## 7. 目录约定

- 主脚本：`agent/trials.py`、`agent/checkout.py`、`agent/setpw.c.js`
- 完整探针：`probe/probe_generic.c.js`
- 证据：`docs/evidence/2026-12-05-pro-trials/`
- 临时运行数据：`tmp/逆向分析/2026-12-05/`，任务结束后清理

## 8. 第二账号回放（h5）

第二轮使用设备上唯一登录的 `h***@gmail.com`；初始 Google One 首页仍是 `15 GB`，无活跃订阅。

| 项 | 实测 |
|---|---|
| 商品查询 | 4 项全部命中 |
| Play `iabData` | 2 个月 → 3 个月 → 12 个月 → 18 个月 |
| 最终确认页 | 4 项、`以及另外 1 个`、2028-06-04 起 `US$79.96/month` |
| 付款 | `付款成功` |
| 权益 | Google One 首页 `Google AI Pro (5 TB)` |
| 方案页 | 基础项 `12 个月试用期`，与首轮相同 |

证据在 `docs/evidence/2026-12-05-pro-trials/h5/`。本轮收银台在脚本拉起后很快进入最终确认/处理页，没有出现密码页；脚本不能在“只识别购物车”的假设下判定失败。

### 脚本修正

`trials.py` 的收银台检查现在兼容三种页面：

1. 购物车：4 个 bullet、`今天 US$0.00`、`以及另外 1 个`；
2. 最终确认页：4 个 `Google AI Pro (5 TB)`、`以及另外 1 个`、18 个月日期；
3. 付款处理页：`付款成功` / `正在处理`，配合 `iabData` 顺序判定。

因此不会再把“直接进入最终确认/付款”误报为四项缺失。

## 9. 第三账号回放（oq）

第三轮设备账号为 `o***@gmail.com`；初始 One 首页为 `15 GB`，`library.db` 无 `g1.*` 行。

实测：

- `trials.py --launch` 返回 `code=0`，四项和 `iabData` 顺序均通过；18 个月仍在第 4 位。
- 初始购物车：`Google AI Pro (5 TB) + 另外 3 件`、4 个 bullet、`今天 US$0.00`。
- 最终确认页：4 项、`以及另外 1 个`、`开始日期：2028年6月4日`、`US$79.96/month`。
- 购买后 Play 停在 `开启备用付款方式？` 推荐页，说明订单已经提交成功；关闭后 One 首页显示 `Google AI Pro (5 TB)`。
- 方案管理页：`Google AI Pro (5 TB)`、`US$0 / 月`。

证据：`docs/evidence/2026-12-05-pro-trials/oq/`。

本轮暴露的脚本问题：如果启动 `checkout.py` 时页面已经在最终确认页或购买后推荐页，旧逻辑会拒绝执行。现在已支持：

- 购物车 → 自动点两次；
- 已在最终确认页 → 只点一次；
- 已是 `付款成功` / `开启备用付款方式？` → 不再点击订阅，直接收尾并核对 One；
- One 已是 Pro → 直接跳过重复购买。
