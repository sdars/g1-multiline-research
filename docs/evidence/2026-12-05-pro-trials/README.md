# 2026-12-05 Pro 试用叠加证据

账号已脱敏；支付方式卡号统一写成 `Visa-****`；本目录不保存密码、offer token、purchase token 或完整账号数据。

| 文件 | 说明 |
|---|---|
| `cart.png` | 初始 Play 收银台：4 项，今天 US$0.00 |
| `final-confirm.png` | 最终确认页：18 个月项 2028-06-04 开始，四项 US$79.96/month |
| `plan-base-item.png` | Google One 方案页：基础项 12 个月试用期 |
| `cart-ui.xml` | 初始收银台 UI 层级 |
| `final-confirm-ui.xml` | 最终确认页 UI 层级 |
| `payment-success-ui.xml` | 付款成功与身份验证推荐弹窗 |
| `plan-home-ui.xml` | Google One 首页 Pro 方案 |
| `plan-details-ui.xml` | 方案管理页 |
| `play-iab-order.txt` | Play 真实 `iabData` 顺序摘录（18 个月第 4 位） |
| `scan-after-fix.txt` | 改进后的 `trials.py --json` 输出（仅 token 前缀） |
| `trials-launch.txt` | 固定顺序拉起收银台时的脚本日志（仅 token 前缀） |

采集时间：2026-12-05（设备本地时间 09:27-09:53）。

第二账号 `h***@gmail.com` 的收银台、付款成功、Pro 首页和方案页证据在 `h5/` 子目录；`h5/report.json` 已把本轮检查修正为三项通过。

第三账号 `o***@gmail.com` 的购物车、最终确认页、购买后推荐页和 Pro 首页证据在 `oq/` 子目录；`oq/report.json` 同时记录购物车与最终页检查结果。
