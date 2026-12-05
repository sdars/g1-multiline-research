# 2026-12-05 · 0 刀 Pro 试用叠加经验

## 1. 顺序是第一约束

- 不要按试用时长自动排序。固定顺序是：
  `2months -> play 3months -> 12months -> 18months`。
- 18 个月必须第 4 位；第 4 位不是 `g1.2tb.ai.18months_eft` 就不要拉起收银台。
- 收银台里的 `以及另外 1 个` 是第 4 个 18 个月项，不是漏项。
- Play 真实顺序看 `iabData:...` Intent 日志，不要只看脚本内存里的列表。

## 2. 查询和拉起要分开

- 查询用 `probe/probe_generic.c.js`：能返回结构化 `ProductDetails`，适合过滤免费 phase。
- 拉起用 `agent/hook.c.js`：本机 Frida 17 + `probe.dex` 的 `launch` 返回 code=0，实际收银台也能弹。
- 完整探针的 `launch` 在本机没有回传 `launched` 事件；不要用“超时”判断 Play 拒绝，先看 UI。

## 3. 密码页的真实控件

- Buy-flow 密码页的输入框常是 `com.google.android.material.textfield.TextInputEditText`，不是普通的 `android.widget.EditText` 精确匹配。
- `adb shell input text` 在该页可能被忽略；不要用它判断密码错误。
- `agent/setpw.c.js` 通过 Frida `setText` 写值；密码只从 `GOOGLE_ACCOUNT_PASSWORD` 环境变量读。
- 不要把密码写进 shell 历史、日志、报告或 Git。

## 4. 购买成功后的现象

- Play 先显示 `付款成功`，随后弹“要启用购物身份验证设置吗？”；选 `不用了` 后点 `确定`。
- 再可能出现 `开启备用付款方式？`；点 `关闭` 或 `管理` 即可。
- 本机曾因注入的 BillingClient 在脚本 detach 后收到广播而崩溃，Google One 进程死亡；重启 One 后首页仍显示 Pro。
- 不要因为 `library.db` 没有 `g1.*` 或 Play 订阅页空白就重复提交；先看 One 首页、最终确认页和 `iabData`。

## 5. 判据顺序

1. 最终确认页：4 项、今日 US$0.00、18 个月第 4 位、2028-06-04 开始、US$79.96/month。
2. Play `iabData` Intent：四项顺序。
3. `付款成功`。
4. Google One 首页：`Google AI Pro (5 TB)`。
5. Google One 方案页：基础项可能只显示 12 个月试用期；不要把它误判为第 4 项缺失。

## 6. 下一个账号操作的坑

- 先杀游戏/浮窗：`adb shell am force-stop com.illusion.koikatsusunshine`，再启动 One。
- Play 购买验证偏好按账号名后缀存储；新账号没有键时会弹密码页，这是正常的。
- 多账号分享托盘/Play 列表可能滞后；切号后至少重启一次 Play + One。
- 购买完成后再清理：停 frida-server、删临时 DB、删调试截图、删 token 日志。

## 7. 常用命令

```bash
cd /root/gemini

# 只查询，检查 4 项和 18 个月第 4 位
/root/Knight/.venv/bin/python -u agent/trials.py --json

# 拉起收银台，自动抓证据并核对 iabData 顺序
/root/Knight/.venv/bin/python -u agent/trials.py --launch

# 从密码环境变量继续（默认只 dry-run）
read -rsp 'Google password: ' GOOGLE_ACCOUNT_PASSWORD; echo
export GOOGLE_ACCOUNT_PASSWORD
/root/Knight/.venv/bin/python -u agent/checkout.py --execute
unset GOOGLE_ACCOUNT_PASSWORD
```

## 8. 第二账号 h5 的追加经验

- 设备已只登录 `h***@gmail.com` 时，One 首页 `15 GB` 就是干净起点，不必再切号。
- 本轮 `launch` 后 4 秒内页面已经进入最终确认/处理阶段；只按购物车文本校验会误报。
- 判定必须兼容：购物车、最终确认页、付款处理页。Play `iabData` 的 4 项顺序仍是最终顺序证据。
- 收银台可能没有弹密码页，不能把“没看到密码页”当作失败。
- 最终确认页上的卡号只保留尾部，证据入库前必须脱敏；本次统一改成 `Visa-****`。
- 只要 One 首页已变为 `Google AI Pro (5 TB)`，不要因为 Play 订阅页空白或本地 `library.db` 未同步而重复拉起。

## 9. 代码改动点

- `evaluate_checkout_texts()` 统一评估购物车/最终页/付款页。
- `is_pro_plan_text()` 兼容 Compose 把 `Google AI Pro (5 TB)` 拆成多个 TextView 的情况。
- `checkout.py` 默认 dry-run；只有 `--execute` 才点击。
- 证据中的账号、卡号均在落盘前脱敏。

## 10. 第三账号 oq 的追加经验

- `checkout.py` 启动时不要假设一定在购物车；可能已经是最终确认页，也可能已经付款完成。
- 看到 `开启备用付款方式？` 不是失败，这是购买后的推荐弹窗；先关闭，再看 One 首页。
- 已经处于 `付款成功` / 推荐页时，不要再点“订阅”，直接进入收尾和权益核对。
- One 已是 `Google AI Pro (5 TB)` 时，`checkout.py` 直接返回，避免重复下单。
- oq 的方案管理页只显示 `US$0 / 月`，未显示 12 个月徽标；仍以最终确认页、`iabData` 和 One 首页共同判定。
