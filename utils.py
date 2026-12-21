import os
import json
import time

import discord
from discord import app_commands


# =========================================================
# データファイル
# =========================================================

VENDING_DATA_FILE = "vending_data.json"

WEEK_SECONDS = 7 * 24 * 60 * 60
MONTH_SECONDS = 30 * 24 * 60 * 60


def _load_json(file_path):
    if os.path.exists(file_path):
        with open(file_path, "r", encoding="utf-8") as f:
            try:
                return json.load(f)
            except json.JSONDecodeError:
                return {}
    return {}


def _save_json(file_path, data):
    with open(file_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)


# =========================================================
# 利用権限データ操作（license_entries 方式）
# =========================================================

def load_license_entries():
    config = _load_json(VENDING_DATA_FILE)
    entries = config.get("license_entries", [])
    if not isinstance(entries, list):
        return []
    normalized = []
    for e in entries:
        try:
            normalized.append({
                "user_id": int(e["user_id"]),
                "guild_id": int(e["guild_id"]) if e.get("guild_id") is not None else None,
                "expires_at": int(e["expires_at"]) if e.get("expires_at") is not None else None,
            })
        except (KeyError, TypeError, ValueError):
            continue
    return normalized


def save_license_entries(entries):
    config = _load_json(VENDING_DATA_FILE)
    config["license_entries"] = entries
    _save_json(VENDING_DATA_FILE, config)


def find_entry(entries, user_id, guild_id):
    for e in entries:
        if e["user_id"] == user_id and e["guild_id"] == guild_id:
            return e
    return None


def format_expires(expires_at):
    if expires_at is None:
        return "永久"
    remaining = expires_at - int(time.time())
    if remaining <= 0:
        return "期限切れ"
    days = remaining // 86400
    hours = (remaining % 86400) // 3600
    minutes = (remaining % 3600) // 60
    if days > 0:
        return f"{days}日 {hours}時間後"
    if hours > 0:
        return f"{hours}時間 {minutes}分後"
    return f"{minutes}分後"


def set_entry(entries, user_id, guild_id, expires_at):
    e = find_entry(entries, user_id, guild_id)
    if e:
        e["expires_at"] = expires_at
    else:
        entries.append({
            "user_id": user_id,
            "guild_id": guild_id,
            "expires_at": expires_at,
        })


def remove_entry(entries, user_id, guild_id):
    before = len(entries)
    entries[:] = [
        e for e in entries
        if not (e["user_id"] == user_id and e["guild_id"] == guild_id)
    ]
    return len(entries) != before


def extend_entry(entries, user_id, guild_id, seconds):
    e = find_entry(entries, user_id, guild_id)
    if not e:
        return False
    if e["expires_at"] is None:
        return True
    e["expires_at"] += seconds
    return True


def make_permanent(entries, user_id, guild_id):
    e = find_entry(entries, user_id, guild_id)
    if not e:
        return False
    e["expires_at"] = None
    return True


# =========================================================
# 利用権限データ操作（allowed_user_ids 方式 / 後方互換）
# =========================================================

def load_allowed_users():
    """vending_data.json の 'allowed_user_ids' を文字列リストで返す"""
    config = _load_json(VENDING_DATA_FILE)
    raw = config.get("allowed_user_ids", [])
    if not isinstance(raw, list):
        return []
    return [str(uid) for uid in raw]


# =========================================================
# 利用権限チェック（同期版）
# =========================================================

def has_license_sync(user_id: int, guild_id) -> bool:
    """
    利用権限チェック（厳密版）。
    - guild_id が None のエントリ → 全サーバーで有効
    - guild_id が指定されたエントリ → そのサーバーでのみ有効
    - guild_id が None（DM等）で、サーバー限定エントリしかない場合は拒否
    - 後方互換: allowed_user_ids に含まれていれば有効
    """
    now = int(time.time())
    for e in load_license_entries():
        if e["user_id"] != user_id:
            continue

        if e["guild_id"] is not None:
            if guild_id is None:
                continue
            if e["guild_id"] != guild_id:
                continue

        if e["expires_at"] is None:
            return True
        if e["expires_at"] > now:
            return True

    # 後方互換: allowed_user_ids に含まれていれば許可
    if str(user_id) in load_allowed_users():
        return True

    return False


# =========================================================
# グローバルチェック（既存コードの self.tree.interaction_check 用）
# =========================================================

async def is_authorized(interaction: discord.Interaction) -> bool:
    """
    グローバルチェック。
    許可条件:
      1. Botオーナー
      2. サーバーオーナー
      3. license_entries に登録済み（期限内 / サーバーID一致）
      4. allowed_user_ids に登録済み
    ただし /利用権限管理 は Botオーナーのみ。
    """
    # ===== 1. Botオーナー =====
    try:
        if await interaction.client.is_owner(interaction.user):
            return True
    except Exception:
        pass

    # ===== 2. サーバーオーナー =====
    if interaction.guild and interaction.user.id == interaction.guild.owner_id:
        return True

    # ===== /利用権限管理 は Botオーナーのみ =====
    if interaction.command and interaction.command.name == "利用権限管理":
        try:
            embed = discord.Embed(
                title="🚫 権限がありません",
                description="このコマンドはBotオーナーのみ使用できます。",
                color=discord.Color.red()
            )
            embed.set_footer(text="Developer @anzy1m")

            if interaction.response.is_done():
                await interaction.followup.send(embed=embed, ephemeral=True)
            else:
                await interaction.response.send_message(embed=embed, ephemeral=True)
        except Exception:
            pass
        return False

    # ===== 3-4. 利用権限チェック =====
    if has_license_sync(interaction.user.id, interaction.guild_id):
        return True

    # ===== 拒否 =====
    try:
        embed = discord.Embed(
            title="🚫 利用権限がありません",
            description=(
                "このコマンドを実行するには利用権限が必要です。\n"
                "管理者に `/利用権限管理` での付与を依頼してください。"
            ),
            color=discord.Color.red()
        )
        embed.set_footer(text="Developer @anzy1m")

        if interaction.response.is_done():
            await interaction.followup.send(embed=embed, ephemeral=True)
        else:
            await interaction.response.send_message(embed=embed, ephemeral=True)
    except Exception:
        pass

    return False


# =========================================================
# 権限チェック用デコレータ（両方式に対応）
# =========================================================

def is_allowed():
    """
    @app_commands.check 用デコレータ。
    許可条件:
      1. Botオーナー
      2. サーバーオーナー
      3. license_entries に登録済み
      4. allowed_user_ids に登録済み
    """
    async def predicate(interaction: discord.Interaction) -> bool:
        # 1. Botオーナー
        try:
            if await interaction.client.is_owner(interaction.user):
                return True
        except Exception:
            pass

        # 2. サーバーオーナー
        if interaction.guild and interaction.user.id == interaction.guild.owner_id:
            return True

        # 3-4. 利用権限（license_entries + allowed_user_ids）
        if has_license_sync(interaction.user.id, interaction.guild_id):
            return True

        # 拒否メッセージ
        try:
            if not interaction.response.is_done():
                await interaction.response.send_message(
                    "🚫 権限がありません。管理者のみ実行可能です。",
                    ephemeral=True,
                )
            else:
                await interaction.followup.send(
                    "🚫 権限がありません。管理者のみ実行可能です。",
                    ephemeral=True,
                )
        except Exception:
            pass

        return False

    return app_commands.check(predicate)