import os
import sys
import traceback
from threading import Thread

from flask import Flask
from dotenv import load_dotenv

# .envファイルを読み込む（存在しなければ無視）
load_dotenv()

import discord
from discord.ext import commands, tasks

# ========================================
# 環境変数からトークン取得
TOKEN = os.getenv("DISCORD_TOKEN")
if not TOKEN:
    raise RuntimeError("環境変数 DISCORD_TOKEN が設定されていません")

# BOTのステータス（初期値）
STATES = "BOT製作者:@e1lx2"

# ========================================


class MyBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.message_content = True
        intents.members = True

        super().__init__(
            # ? / $ / ! の3種類を使用可能（! は既存コマンド互換のため維持）
            command_prefix=("?", "$", "!"),
            intents=intents,
            activity=discord.Game(name=STATES),
            status=discord.Status.online,
            help_command=None,
        )

    async def setup_hook(self):
        # ===== グローバルチェックを登録 =====
        try:
            from utils import is_authorized
            self.tree.interaction_check = is_authorized
            print("🔐 グローバル認証チェックを登録しました")
        except ImportError:
            print("⚠️ utils.is_authorized が見つからないため、認証チェックはスキップします")

        # ===== Cogの自動読み込み =====
        # 小文字 cogs / 大文字 Cogs の両方に対応
        base_dir = os.path.dirname(os.path.abspath(__file__))
        cogs_candidates = [
            os.path.join(base_dir, "cogs"),
            os.path.join(base_dir, "Cogs"),
        ]
        cogs_dir = next((d for d in cogs_candidates if os.path.isdir(d)), None)
        cogs_pkg_name = None

        if cogs_dir:
            cogs_pkg_name = os.path.basename(cogs_dir)

            if base_dir not in sys.path:
                sys.path.insert(0, base_dir)

            for filename in os.listdir(cogs_dir):
                if filename.endswith(".py") and not filename.startswith("_"):
                    extension = f"{cogs_pkg_name}.{filename[:-3]}"
                    try:
                        await self.load_extension(extension)
                        print(f"✅ Loaded: {extension}")
                    except Exception:
                        print(f"❌ Failed to load: {extension}")
                        traceback.print_exc()
        else:
            print("⚠️ cogs / Cogs ディレクトリが見つかりませんでした")

        # ===== スラッシュコマンド同期 =====
        try:
            synced = await self.tree.sync()
            print(f"🌐 Synced {len(synced)} slash commands")
        except Exception:
            traceback.print_exc()


bot = MyBot()


# ========================================
# Webサーバー（ヘルスチェック用）
# ========================================
app = Flask(__name__)


@app.route("/")
def home():
    return "Bot is running!"


def run_web():
    app.run(host="0.0.0.0", port=8080)


# ========================================
# ステータス定期更新
# ========================================
@tasks.loop(minutes=5)
async def update_status():
    guild_count = len(bot.guilds)
    member_count = sum(g.member_count or 0 for g in bot.guilds)

    await bot.change_presence(
        status=discord.Status.online,
        activity=discord.Game(
            name=f"{guild_count}つのサーバーで稼働中"
        ),
    )


# ========================================
# イベント
# ========================================
@bot.event
async def on_ready():
    print(f"ログインしました {bot.user} (ID: {bot.user.id})")
    print(f"Servers: {len(bot.guilds)}")
    print("------")

    if not update_status.is_running():
        update_status.start()


# ========================================
# 起動
# ========================================
if __name__ == "__main__":
    web_thread = Thread(target=run_web, daemon=True)
    web_thread.start()

    bot.run(TOKEN)
