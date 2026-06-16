#!/usr/bin/env python3
"""
JMComic 全能下载器 — 融合版

支持：
  - 按编号下载（单个/批量）
  - 按名称搜索并下载
  - 收藏夹批量下载
  - 打包 zip / 直接发图 / 预览

用法：
  # 按编号
  python jm_downloader.py --id 1446782
  python jm_downloader.py --id 1446782,1446778

  # 按名称搜索
  python jm_downloader.py --search "勇者"

  # 收藏夹
  python jm_downloader.py --favorites --login user pass

  # 指定输出
  python jm_downloader.py --id 1446782 --output zip
  python jm_downloader.py --id 1446782 --output images

  # JSON 输出（供程序调用）
  python jm_downloader.py --id 1446782 --json
"""

import argparse
import json
import os
import shutil
import sys
import tempfile
import time
import traceback
import zipfile
from pathlib import Path

# ============================================================
# 全局配置
# ============================================================

# 备用域名列表
FALLBACK_DOMAINS = [
    "www.cdnhjk.net",
    "www.cdngwc.cc",
    "www.cdngwc.net",
    "www.cdngwc.club",
    "www.cdnutc.me",
    "18comic.vip",
    "jmcomic.me",
]

DEFAULT_DOWNLOAD_DIR = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "..", "..", "..",
    "workspaces", "default_GroupMessage_647847216", "downloads"
)


def _build_option(out_dir, retry_times=5):
    """构建 JmOption，移除代理，设置自定义目录"""
    from jmcomic import JmOption
    cfg = JmOption.default_dict()
    cfg["client"]["retry_times"] = retry_times
    cfg["client"]["domain"] = FALLBACK_DOMAINS
    cfg["dir_rule"]["base_dir"] = out_dir

    # 移除默认代理（本地可能没有）
    meta = cfg.get("client", {}).get("postman", {}).get("meta_data", {})
    meta.pop("proxies", None)

    return JmOption.construct(cfg)


# ============================================================
# 核心下载器
# ============================================================

class JmDownloader:
    """JMComic 下载器，带自动重试和域名切换"""

    def __init__(self, download_dir=None, retry_times=5):
        self.download_dir = os.path.abspath(download_dir or DEFAULT_DOWNLOAD_DIR)
        self.retry_times = retry_times
        self.client = None
        self.option = None
        self._init_client()

    def _init_client(self):
        """初始化 jmcomic 客户端"""
        from jmcomic import JmOption, JmModuleConfig

        os.makedirs(self.download_dir, exist_ok=True)
        self.option = _build_option(self.download_dir, self.retry_times)
        self.client = self.option.build_jm_client()

    def download_by_id(self, album_id, output_dir=None):
        """按编号下载单个本子"""
        out_dir = output_dir or self.download_dir
        os.makedirs(out_dir, exist_ok=True)
        option = _build_option(out_dir, self.retry_times)
        client = option.build_jm_client()

        album_id_str = str(album_id)
        print(f"  📥 正在获取专辑信息: JM{album_id_str}")

        for attempt in range(self.retry_times + 1):
            try:
                detail = client.get_album_detail(album_id_str)
                title = detail.name
                print(f"  📖 标题: {title}")

                # 下载
                print(f"  ⬇️ 开始下载...")
                album_detail = option.download_album(album_id_str)

                # 找实际下载目录（按 Bd_Pname 规则，目录名 = 标题）
                # 取最近创建的目录作为结果
                result_dir = None
                candidates = [
                    os.path.join(out_dir, d)
                    for d in os.listdir(out_dir)
                    if os.path.isdir(os.path.join(out_dir, d))
                ]
                if candidates:
                    result_dir = max(candidates, key=os.path.getmtime)

                print(f"  ✅ 下载完成")
                if result_dir:
                    img_count = len([f for f in os.listdir(result_dir)
                                     if f.lower().endswith(('.jpg', '.jpeg', '.png', '.webp'))])
                    print(f"  📂 保存目录: {result_dir} ({img_count} 张)")

                return {
                    "album_id": album_id_str,
                    "title": title,
                    "path": result_dir,
                    "success": True,
                }

            except Exception as e:
                err_msg = str(e)
                if attempt < self.retry_times:
                    wait = 3 * (attempt + 1)
                    print(f"  ⚠️ 失败 (尝试 {attempt+1}/{self.retry_times+1}): {err_msg[:60]}")
                    print(f"  ⏳ 等待 {wait}s 后重试...")
                    time.sleep(wait)
                else:
                    print(f"  ❌ 下载失败: {err_msg[:120]}")
                    return {
                        "album_id": album_id_str,
                        "title": "未知",
                        "path": None,
                        "success": False,
                        "error": err_msg,
                    }

        return {
            "album_id": album_id_str,
            "title": "未知",
            "path": None,
            "success": False,
            "error": f"重试 {self.retry_times+1} 次后仍失败",
        }

    def search(self, keyword, page=1):
        """按名称搜索"""
        from jmcomic import JmMagicConstants

        for attempt in range(3):
            try:
                search_page = self.client.search(
                    search_query=keyword,
                    page=page,
                    main_tag=0,
                    order_by=JmMagicConstants.ORDER_BY_VIEW,
                    time=JmMagicConstants.TIME_ALL,
                    category="",
                    sub_category=None,
                )

                # JmSearchPage 可以遍历得到 (album_id, title) 元组
                results = []
                for aid, title in search_page.iter_id_title():
                    results.append({"id": str(aid), "title": title})

                return {"total": len(results), "page": page, "results": results}

            except Exception as e:
                if attempt < 2:
                    time.sleep(2)
                    continue
                return {"total": 0, "page": page, "results": [], "error": str(e)}

    def download_favorites(self, login_user=None, login_pass=None, max_pages=0):
        """下载收藏夹"""
        from jmcomic import JmOption, JmMagicConstants

        if login_user and login_pass:
            option = _build_option(self.download_dir, self.retry_times)
            client = option.build_jm_client()
            print(f"  🔑 登录: {login_user}")
            client.login(login_user, login_pass)
            print("  ✅ 登录成功")
        else:
            option = self.option
            client = self.client

        results = []
        page_count = 0
        total = 0

        for page in client.favorite_folder_gen():
            if max_pages > 0 and page_count >= max_pages:
                break

            folders = list(page.iter_folder_id_name())
            if folders:
                for fid, fname in folders:
                    print(f"  📁 收藏夹: {fname} (id={fid})")

            items = list(page.iter_id_title())
            if not items:
                break

            print(f"  📖 第 {page_count + 1} 页 - {len(items)} 本")
            for aid, atitle in items:
                print(f"    ⬇️ [{aid}] {atitle}")
                try:
                    option.download_album(aid)
                    total += 1
                    results.append({"id": aid, "title": atitle, "success": True})
                except Exception as e:
                    print(f"    ⚠️ 失败: {str(e)[:60]}")
                    results.append({"id": aid, "title": atitle, "success": False, "error": str(e)})
            page_count += 1

        return {"total": total, "pages": page_count, "results": results}

    @staticmethod
    def find_images(source_dir):
        """获取目录下所有图片文件"""
        images = []
        if source_dir and os.path.isdir(source_dir):
            for root, _, files in os.walk(source_dir):
                for fname in sorted(files):
                    if fname.lower().endswith(('.jpg', '.jpeg', '.png', '.webp')):
                        images.append(os.path.join(root, fname))
        return images

    def pack_to_zip(self, album_id, title, source_dir):
        """将下载的漫画打包为 zip"""
        if not source_dir or not os.path.isdir(source_dir):
            return None

        safe_title = "".join(c if c.isalnum() or c in " _-." else "_" for c in title)[:60] if title else "unknown"
        zip_name = f"JM{album_id}_{safe_title}.zip"
        zip_path = os.path.join(self.download_dir, zip_name)

        images = self.find_images(source_dir)
        if not images:
            print(f"  ⚠️ 没有找到图片文件: {source_dir}")
            return None

        with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
            for img_path in images:
                arcname = os.path.relpath(img_path, source_dir)
                zf.write(img_path, arcname)

        size_mb = os.path.getsize(zip_path) / 1024 / 1024
        print(f"  📦 已打包: {zip_path}")
        print(f"  📏 大小: {size_mb:.1f} MB ({len(images)} 张)")
        return zip_path

    def get_preview_images(self, source_dir, max_count=3):
        """获取预览图（前几张）"""
        images = self.find_images(source_dir)
        return images[:max_count]


# ============================================================
# CLI 入口
# ============================================================

def main():
    parser = argparse.ArgumentParser(
        description="JMComic 全能下载器 — 融合版",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    input_group = parser.add_mutually_exclusive_group()
    input_group.add_argument("--id", type=str, help="JM编号，多个用逗号分隔")
    input_group.add_argument("--search", type=str, help="按名称搜索")
    input_group.add_argument("--favorites", action="store_true", help="下载收藏夹")

    parser.add_argument("--login", nargs=2, metavar=("USER", "PASS"), help="收藏夹登录")
    parser.add_argument("--output", type=str, default="auto",
                        choices=["zip", "images", "preview", "auto"],
                        help="输出方式")
    parser.add_argument("--dir", type=str, default=DEFAULT_DOWNLOAD_DIR, help="下载目录")
    parser.add_argument("--retry", type=int, default=5, help="重试次数")
    parser.add_argument("--json", action="store_true", help="JSON 格式输出")

    args = parser.parse_args()

    if not args.id and not args.search and not args.favorites:
        parser.print_help()
        sys.exit(1)

    try:
        downloader = JmDownloader(download_dir=args.dir, retry_times=args.retry)
    except Exception as e:
        result = {"success": False, "error": f"初始化失败: {str(e)[:200]}"}
        print(json.dumps(result, ensure_ascii=False) if args.json else f"❌ {result['error']}")
        sys.exit(1)

    result = {"success": True, "outputs": []}

    if args.id:
        ids = [x.strip() for x in args.id.split(",") if x.strip()]
        print(f"📥 开始下载 {len(ids)} 个本子...\n")

        for aid in ids:
            print(f"{'='*50}")
            print(f"🎯 正在下载: JM{aid}")
            print(f"{'='*50}")

            dl_result = downloader.download_by_id(aid)

            if dl_result["success"] and dl_result["path"]:
                dl_result["images"] = downloader.find_images(dl_result["path"])
                dl_result["image_count"] = len(dl_result.get("images", []))

                if args.output in ("zip", "auto"):
                    zip_path = downloader.pack_to_zip(
                        dl_result["album_id"], dl_result["title"], dl_result["path"]
                    )
                    dl_result["zip_path"] = zip_path

                if args.output in ("preview",):
                    previews = downloader.get_preview_images(dl_result["path"], 3)
                    dl_result["previews"] = previews

            result["outputs"].append(dl_result)
            print()

    elif args.search:
        print(f"🔍 搜索: {args.search}\n")
        search_result = downloader.search(args.search)

        if search_result["results"]:
            print(f"📋 找到 {len(search_result['results'])} 个结果:\n")
            for i, r in enumerate(search_result["results"]):
                print(f"  {i+1}. JM{r['id']} — {r['title']}")

            result["search_results"] = search_result["results"]

            if len(search_result["results"]) == 1:
                first = search_result["results"][0]
                print(f"\n⬇️ 自动下载: JM{first['id']}")
                dl_result = downloader.download_by_id(first["id"])
                if dl_result["success"] and dl_result["path"]:
                    dl_result["images"] = downloader.find_images(dl_result["path"])
                    zip_path = downloader.pack_to_zip(
                        dl_result["album_id"], dl_result["title"], dl_result["path"]
                    )
                    dl_result["zip_path"] = zip_path
                result["outputs"].append(dl_result)
            else:
                print(f"\n💡 发送对应编号即可下载")
        else:
            msg = f"未找到 \"{args.search}\" 的相关结果"
            if search_result.get("error"):
                msg += f"（{search_result['error'][:60]}）"
            print(f"❌ {msg}")
            result = {"success": False, "error": msg}

    elif args.favorites:
        print("⭐ 开始下载收藏夹...\n")
        login = args.login
        fav_result = downloader.download_favorites(
            login_user=login[0] if login else None,
            login_pass=login[1] if login else None,
        )
        result = fav_result

    if args.json:
        # 路径转字符串，便于 JSON 序列化
        def clean(o):
            if isinstance(o, dict):
                return {k: clean(v) for k, v in o.items()}
            elif isinstance(o, list):
                return [clean(v) for v in o]
            elif isinstance(o, Path):
                return str(o)
            return o
        print(json.dumps(clean(result), ensure_ascii=False, default=str))
    else:
        if result.get("success"):
            print(f"\n✅ 全部完成！")
        elif result.get("error"):
            print(f"\n❌ {result['error']}")


if __name__ == "__main__":
    main()
