---
name: jmcomic-download
description: "禁漫天堂(JMComic)全能下载器：支持按编号/名称/收藏夹下载本子，自动打包zip或直接发送图片。当用户提到jmcomic、JM、禁漫、下载本子、下载漫画、jm编号、jm搜索、收藏夹、jm收藏、打包发送、发图等需求时触发。包括：`JM123456`、`下载JMxxxx`、`搜索xxx本子`、`下载收藏夹`、`打包发送`、`发图片`等场景。"
---

# JMComic 全能下载器

统一管理 JMComic 漫画的**搜索、下载、打包、发送**全流程。

---

## 功能概述

| 触发方式 | 说明 | 示例 |
|---------|------|------|
| 📥 **按编号下载** | 直接给 JM 编号，下载整个本子 | `JM1446782`、`下1446782` |
| 🔍 **按名称搜索** | 搜索名称→选结果→下载 | `搜索 勇者 本子`、`找一下超市後門` |
| ⭐ **收藏夹下载** | 登录账号后下载全部收藏 | `下载收藏夹`、`jm收藏` |
| 📦 **打包发送** | 下载完成后自动打包 zip | 自动触发 |
| 🖼️ **直接发图** | 下载完成后直接发图片 | `发图`、`预览` |

---

## 使用方式

### 方式一：按编号下载（最常用）

用户说 `JM1446782`、`下1446782`、`下载JM123456` 等：

1. 使用 `download_album()` 下载指定编号的本子
2. 下载完成后自动打包为 zip 或发送图片
3. 支持批量：`JM1446782 JM1446778` 多个编号一起下

### 方式二：按名称搜索下载

用户说 `搜索 xxx`、`找一下 xxx 本子` 等：

1. 使用 `client.search()` 或 `search_album()` 搜索
2. 展示搜索结果（编号 + 标题 + 预览）
3. 用户选择后下载

### 方式三：收藏夹下载

用户说 `下载收藏夹`、`jm收藏` 等：

1. 使用 `client.login()` 登录
2. 使用 `client.favorite_folder_gen()` 遍历收藏夹
3. 批量下载所有收藏的本子

---

## 核心脚本

脚本路径：`scripts/jm_downloader.py`

所有下载逻辑统一由该脚本处理，支持参数：

```bash
# 按编号下载
python scripts/jm_downloader.py --id 1446782
python scripts/jm_downloader.py --id 1446782,1446778  # 批量

# 按名称搜索
python scripts/jm_downloader.py --search "勇者"

# 下载收藏夹
python scripts/jm_downloader.py --favorites
python scripts/jm_downloader.py --favorites --login USER PASS

# 输出方式
python scripts/jm_downloader.py --id 1446782 --output zip    # 打包zip
python scripts/jm_downloader.py --id 1446782 --output images # 直接发图
python scripts/jm_downloader.py --id 1446782 --output preview # 只发预览图
```

---

## 错误处理

### Cloudflare / SSL 问题

JMComic 经常触发 Cloudflare 人机检测或 SSL 握手失败，脚本内置自动恢复：

1. **域名自动切换** — 内置多个备用域名列表，失败自动切换
2. **指数退避重试** — 最多 5 次重试，间隔递增
3. **会话复用** — 同一进程内复用 client，避免重复认证
4. **备用下载策略** — API 失败时尝试 photo 模式

### 常见故障

| 问题 | 解决方案 |
|------|---------|
| SSL 连接失败 | 脚本自动重试并切换域名 |
| Cloudflare 检测 | 等待后重试，或换时间段 |
| 下载中途断开 | 可重复运行，已下载的会跳过 |
| 登录失败 | 检查账号密码/cookie 是否过期 |

---

## 前置条件

```bash
pip install jmcomic --upgrade
```

需要有效的禁漫天堂账号（用于收藏夹下载）。

---

## 输出格式

### 打包 Zip
- 文件名格式：`JM{album_id}_{title}.zip`
- 包含全部图片（jpg 格式）
- 自动上传到临时网盘（litterbox）并返回链接

### 直接发图
- 发送第一页作为预览
- 或按章节分批发送

---

## 何时触发

- 用户提到任何 JM 编号（`JM123456`、`1446782`）
- 用户说"下载本子"、"下漫画"
- 用户说"搜索 xxx" + 禁漫相关
- 用户说"收藏夹"、"我的收藏"、"favorite"
- 用户说"打包"、"zip"、"发图"
- 用户说"下这个"（上下文中有 JM 编号时）
