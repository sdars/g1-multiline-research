# Pro 试用固定顺序工具

## 文件

| 文件 | 用途 |
|---|---|
| `trials.py` | 查询 4 个固定 SKU，校验顺序，拉起 Play 收银台并保存证据 |
| `checkout.py` | 在已拉起的收银台上做两次订阅点击、密码页处理、付款后弹窗关闭 |
| `setpw.js` / `setpw.c.js` | Play 密码页 `TextInputEditText` 的 Frida setText 工具；源代码不含密码 |
| `../probe/probe_generic.c.js` | 完整商品查询探针（结构化 offer/phases） |

## 用法

```bash
cd /root/gemini

# 只查询，确认 18 个月在第 4 位
/root/Knight/.venv/bin/python -u agent/trials.py --json

# 拉起收银台（自动截图、UI dump、核对 Play iabData 顺序）
/root/Knight/.venv/bin/python -u agent/trials.py --launch

# 检查当前收银台，不点击
/root/Knight/.venv/bin/python -u agent/checkout.py

# 真正点击两次订阅并处理密码页
read -rsp 'Google password: ' GOOGLE_ACCOUNT_PASSWORD; echo
export GOOGLE_ACCOUNT_PASSWORD
/root/Knight/.venv/bin/python -u agent/checkout.py --execute
unset GOOGLE_ACCOUNT_PASSWORD
```

## 约束

- 顺序固定，不排序：`2months -> play 3months -> 12months -> 18months`。
- 18 个月不在第 4 位时禁止拉起。
- 密码只从 `GOOGLE_ACCOUNT_PASSWORD` 读取，不写入脚本、报告、日志或 Git。
- `checkout.py` 默认 dry-run；只有 `--execute` 才点击。
- 购物车入口需满足：4 个 `Google AI Pro (5 TB)` 项、今天 US$0.00、存在 `以及另外 1 个`。
- `checkout.py` 也兼容“已在最终确认页/付款后推荐页/One 已 Pro”的续跑状态，避免重复点击。
