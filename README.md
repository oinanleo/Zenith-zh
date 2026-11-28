# Zenith 汉化跟车工程

给 1372Slash/Zenith（Material 3 Expressive 数字健康应用，只有英文）做简体中文，并且**官方每次发版都自动跟上**。

## 一句话原理

> 上游源码 + `dict.tsv`（英→中）→ 现跑一遍脚本 → 中文源码 → 编译 → 自签 APK

仓库里**不保存任何"修改过的上游代码"**，只保存词典和脚本。所以永远不需要把上游改动和自己的改动 merge，没有冲突。

## 目录

```
i18n/
  dict.tsv        ← 词典（唯一资产）：英文原文 <TAB> 中文 [<TAB> 限定目录]
  glossary.md     ← 术语表，改术语前先看这个
  apply.py        ← 提取 / 待译清单 / 生成中文源码
  zh-build.yml    ← 放进 .github/workflows/ 的 CI
  strings_en.tsv  ← 全量英文清单（生成物，别手改）
  pending.txt     ← 待译清单（生成物）
upstream/         ← 官方源码（只读参考，不提交）
build/zh/         ← 套用后的中文源码（生成物，不提交）
```

## 常用命令

```bash
# 上游有新版后更新参考源码
git -C upstream fetch --depth 1 origin tag v1.6.6 && git -C upstream checkout v1.6.6

# 看还剩多少没翻
python3 i18n/apply.py pending --repo upstream --dict i18n/dict.tsv --out i18n/pending.txt

# 本地生成中文源码（编译需 Android SDK，日常交给 CI）
python3 i18n/apply.py apply --repo upstream --dict i18n/dict.tsv --dest build/zh
```

## 三条硬规则

1. **词典只做"精确整串替换"**，`apply.py` 只替换完全相同的 `"..."` 整串，不做子串匹配；中文里带 `$`、`%` 的占位符必须原样保留。
2. **机器值不动**：出现在 `==`、`!=`、`startsWith(`、`put(`、`when` 分支左侧等位置的字面量是"键/枚举值"，脚本自动跳过（会打印"受保护未替换"）。确实要改的在词典键前加 `!`。
3. **新句子默认留英文**并进 `pending.txt`，不阻塞编译；补译就是往 `dict.tsv` 加一行。

## 首次上线需要的东西

- 我的 GitHub 仓库（fork 或新建空仓库均可），开 Actions
- 一个自签 keystore，base64 后存进 secrets：`ZH_KEYSTORE_B64`、`ZH_KEYSTORE_PASS`、`ZH_KEY_ALIAS`
- 手机端 Obtainium 订阅我的仓库 releases，过滤标签含 `-zh.` 的
- 首次安装必须**先卸载官方版**（签名不同），本地数据和无障碍权限会清空
