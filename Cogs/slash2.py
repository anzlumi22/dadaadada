import asyncio
import datetime
import json
import os
import random
import re
import uuid
import discord
from discord import app_commands, ui
from discord.ext import commands
import pytz

try:
    from utils import is_allowed
except Exception:
    def is_allowed():
        def predicate(_interaction: discord.Interaction) -> bool:
            return True
        return app_commands.check(predicate)

if not hasattr(discord.ui, "LayoutView"):
    raise RuntimeError(
        "Components V2（LayoutView / Container）を使うには discord.py 2.6 以上が必要です。\n"
        'pip install -U "discord.py>=2.6" でアップデートしてください。'
    )

FREE_LOTTERY_DATA_FILE = "free_lottery_data.json"
PANEL_DEV_TEXT = "Dev.@_4xl1"
PANEL_TEXT_LIMIT = 3900
NO_PING = discord.AllowedMentions.none()
JST = pytz.timezone("Asia/Tokyo")
RESTOCK_THRESHOLD = 100
CHANNEL_RENAME_COOLDOWN_SEC = 300
_last_channel_rename_at: dict[int, float] = {}


def _today_jst() -> str:
    return datetime.datetime.now(JST).strftime("%Y-%m-%d")


def load_lottery_data() -> dict:
    if os.path.exists(FREE_LOTTERY_DATA_FILE):
        try:
            with open(FREE_LOTTERY_DATA_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data if isinstance(data, dict) else {}
        except (OSError, json.JSONDecodeError):
            return {}
    return {}


def save_lottery_data(data: dict) -> None:
    tmp_path = f"{FREE_LOTTERY_DATA_FILE}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)
    os.replace(tmp_path, FREE_LOTTERY_DATA_FILE)


def _clip(text: str, limit: int) -> str:
    text = str(text or "")
    return text if len(text) <= limit else text[: max(0, limit - 1)] + "…"


def _pack_action_rows(items) -> list:
    rows = []
    row = None
    count = 0
    for item in items:
        if isinstance(item, discord.ui.Button):
            if row is None or count >= 5:
                row = discord.ui.ActionRow()
                rows.append(row)
                count = 0
            row.add_item(item)
            count += 1
        else:
            select_row = discord.ui.ActionRow()
            select_row.add_item(item)
            rows.append(select_row)
            row = None
            count = 0
    return rows


def build_panel_layout(
    title,
    description=None,
    *,
    color=None,
    fields=None,
    items=None,
    footer=None,
    mention=None,
    image_url=None,
    thumbnail_url=None,
    timeout=None,
    container_blocks=None,
    outside_items=None,
    include_dev_footer=True,
):
    """COMPONENTS V2 パネル共通ビルダー（Container 方式・タイトルなし説明のみ対応）"""
    head = f"## **{str(title).strip()}**" if title else ""
    blocks = []
    if description:
        blocks.append(str(description))
    for name, value in (fields or []):
        blocks.append(f"**{name}**\n{value}" if name else str(value))
    body = "\n\n".join(blocks)
    text = head + (("\n" if head else "") + body if body else "")

    foot_parts = []
    if footer:
        foot_parts.append(str(footer))
    if include_dev_footer and PANEL_DEV_TEXT and PANEL_DEV_TEXT not in (footer or ""):
        foot_parts.append(PANEL_DEV_TEXT)
    foot_text = "\n".join(f"-# {line}" for line in " | ".join(foot_parts).splitlines()) if foot_parts else ""

    budget = PANEL_TEXT_LIMIT - len(foot_text) - len(mention or "")
    text = _clip(text, max(200, budget)) or "\u200b"

    rows = _pack_action_rows(items or [])

    container = discord.ui.Container(accent_colour=color)
    if thumbnail_url and hasattr(discord.ui, "Section"):
        container.add_item(
            discord.ui.Section(
                discord.ui.TextDisplay(text),
                accessory=discord.ui.Thumbnail(thumbnail_url),
            )
        )
    else:
        if text != "\u200b" or not container_blocks:
            container.add_item(discord.ui.TextDisplay(text))

    if container_blocks:
        for blk in container_blocks:
            if blk is not None:
                container.add_item(blk)

    if image_url:
        if hasattr(discord.ui, "MediaGallery") and hasattr(discord.ui, "MediaGalleryItem"):
            container.add_item(discord.ui.MediaGallery(discord.ui.MediaGalleryItem(image_url)))
        else:
            container.add_item(discord.ui.TextDisplay(f"[画像]({image_url})"))

    if rows:
        container.add_item(discord.ui.Separator())
        for row in rows:
            container.add_item(row)

    if foot_text:
        container.add_item(discord.ui.Separator())
        container.add_item(discord.ui.TextDisplay(foot_text))

    layout = discord.ui.LayoutView(timeout=timeout)
    if mention:
        layout.add_item(discord.ui.TextDisplay(mention))
    layout.add_item(container)

    if outside_items:
        for out_row in _pack_action_rows(outside_items):
            layout.add_item(out_row)

    return layout


async def edit_panel_message(message: discord.Message, layout: discord.ui.LayoutView) -> None:
    try:
        await message.edit(view=layout, allowed_mentions=NO_PING)
    except discord.HTTPException as e:
        if e.status != 400:
            raise
        await message.edit(content=None, embed=None, view=layout, allowed_mentions=NO_PING)


def _get_user_daily_used(entry: dict, user_id: int) -> int:
    today = _today_jst()
    usage = entry.setdefault("daily_usage", {})
    user_rec = usage.get(str(user_id))
    if not isinstance(user_rec, dict) or user_rec.get("date") != today:
        return 0
    return max(0, int(user_rec.get("count", 0)))


def _consume_user_daily(entry: dict, user_id: int) -> tuple[int, int]:
    """(本日使用回数, 本日残り回数) を返す"""
    daily_limit = max(1, int(entry.get("daily_limit", 1)))
    today = _today_jst()
    usage = entry.setdefault("daily_usage", {})
    user_rec = usage.get(str(user_id))
    if not isinstance(user_rec, dict) or user_rec.get("date") != today:
        user_rec = {"date": today, "count": 0}
    used = int(user_rec.get("count", 0)) + 1
    user_rec["count"] = used
    usage[str(user_id)] = user_rec
    return used, max(0, daily_limit - used)


def _build_counter_channel_name(base_name: str, count: int) -> str:
    clean = re.sub(r"\s*-\d+$", "", str(base_name or "無料くじログ")).strip() or "無料くじログ"
    suffix = f" -{int(count)}"
    return f"{clean[: max(1, 100 - len(suffix))]}{suffix}"


async def sync_log_channel_counter(guild: discord.Guild | None, entry: dict, *, force: bool = False) -> None:
    """チャンネル名の右に -1 形式でカウント同期（429回避のためクールダウン＋非同期実行）"""
    if guild is None:
        return
    log_channel_id = entry.get("log_channel_id")
    if not log_channel_id:
        return
    ch_id = int(log_channel_id)
    channel = guild.get_channel(ch_id)
    if not isinstance(channel, discord.TextChannel):
        return

    if not entry.get("log_channel_base_name"):
        entry["log_channel_base_name"] = re.sub(r"\s*-\d+$", "", channel.name).strip() or channel.name

    target_name = _build_counter_channel_name(entry["log_channel_base_name"], int(entry.get("draw_count", 0)))
    if channel.name == target_name:
        return

    now = datetime.datetime.now(datetime.timezone.utc).timestamp()
    last_at = _last_channel_rename_at.get(ch_id, 0.0)
    if not force and (now - last_at) < CHANNEL_RENAME_COOLDOWN_SEC:
        return

    _last_channel_rename_at[ch_id] = now

    async def _do_rename():
        try:
            await asyncio.wait_for(channel.edit(name=target_name), timeout=5.0)
        except Exception:
            pass

    asyncio.create_task(_do_rename())


def build_lottery_panel_layout(lottery_id: str, entry: dict, cog) -> discord.ui.LayoutView:
    """無料くじパネル（Container 方式・100枚未満で在庫補充有効）"""
    daily_limit = max(1, int(entry.get("daily_limit", 1)))
    remaining_tickets = max(0, int(entry.get("remaining_tickets", 0)))
    can_restock = remaining_tickets < RESTOCK_THRESHOLD

    draw_btn = ui.Button(
        label="くじを引く",
        emoji="🎉",
        style=discord.ButtonStyle.success,
        custom_id=f"free_lottery_draw:{lottery_id}",
    )
    draw_btn.callback = cog.on_draw_button

    restock_btn = ui.Button(
        label="在庫補充",
        emoji="📦",
        style=discord.ButtonStyle.primary,
        disabled=not can_restock,
        custom_id=f"free_lottery_restock:{lottery_id}",
    )
    restock_btn.callback = cog.on_restock_button

    description = (
        "無料で引けるPayくじです！当たった場合はチケットにお越しください！\n\n"
        f"⚠️ **1日に引ける回数** **{daily_limit}個**\n"
        f"📦 **残りくじの枚数** **{remaining_tickets}個**"
    )

    return build_panel_layout(
        "🎁無料くじ",
        description,
        color=discord.Color.green(),
        items=[draw_btn, restock_btn],
        footer=f"Lottery ID: {lottery_id}",
        include_dev_footer=False,
        timeout=None,
    )


def build_lottery_log_layout(
    user: discord.abc.User,
    is_win: bool,
    remaining_daily: int,
    daily_limit: int,
    remaining_tickets: int,
    win_prize_label: str = "あたり",
) -> discord.ui.LayoutView:
    """ログ/DM用（タイトルなし・説明のみ）"""
    result_line = f"# 🎉{win_prize_label}" if is_win else "# 🥀ハズレ"
    avatar_url = user.display_avatar.url if getattr(user, "display_avatar", None) else None

    body = (
        "## 💸無料くじ引き💸\n"
        f"購入者 {user.mention}\n"
        "### 🏆結果は、、、\n\n"
        f"{result_line}\n\n"
        f"本日引ける枚数 {remaining_daily}/{daily_limit}個\n"
        f"残り枚数     {remaining_tickets}枚\n\n"
        "次回もお楽しみに♪"
    )

    return build_panel_layout(
        None,
        body,
        color=discord.Color.gold() if is_win else discord.Color.blurple(),
        thumbnail_url=avatar_url,
        include_dev_footer=False,
        timeout=None,
    )


def build_lottery_reply_text(
    is_win: bool,
    remaining_daily: int,
    daily_limit: int,
    remaining_tickets: int,
    win_prize_label: str = "あたり",
) -> str:
    """引いた後のメッセージ"""
    result_line = f"# 🎉{win_prize_label}" if is_win else "# 🥀ハズレ"
    return (
        "## 💸無料くじ引き💸\n"
        "### 🏆結果は、、、\n\n"
        f"{result_line}\n\n"
        f"本日引ける枚数 {remaining_daily}/{daily_limit}個\n"
        f"残り枚数    {remaining_tickets}枚\n\n"
        "次回もお楽しみに！\n"
        "-# 回数リセット: 毎日0時（日本時間）"
    )


def build_daily_limit_message(daily_limit: int, used_today: int) -> str:
    return (
        f"❌ 本日の上限に達しています（上限: {daily_limit}回 / 本日: {used_today}回）。\n"
        "※回数は **毎日0時（日本時間）** にリセットされます。"
    )


async def refresh_lottery_panel(bot: commands.Bot, lottery_id: str) -> None:
    data = load_lottery_data()
    entry = data.get(lottery_id)
    if not isinstance(entry, dict):
        return
    ch_id = entry.get("panel_channel_id")
    msg_id = entry.get("panel_message_id")
    if not ch_id or not msg_id:
        return
    channel = bot.get_channel(int(ch_id))
    if channel is None:
        try:
            channel = await bot.fetch_channel(int(ch_id))
        except Exception:
            return
    cog = bot.get_cog("FreeLotteryCog")
    if cog is None:
        return
    try:
        message = await channel.fetch_message(int(msg_id))
        layout = build_lottery_panel_layout(lottery_id, entry, cog)
        await edit_panel_message(message, layout)
    except Exception:
        pass


class RestockModal(ui.Modal, title="無料くじ在庫補充"):
    def __init__(self, lottery_id: str, cog: "FreeLotteryCog"):
        super().__init__(timeout=180)
        self.lottery_id = lottery_id
        self.cog = cog
        self.add_count = ui.TextInput(
            label="補充する枚数",
            placeholder="例: 500",
            required=True,
            max_length=7,
        )
        self.add_item(self.add_count)

    async def on_submit(self, interaction: discord.Interaction):
        raw = (self.add_count.value or "").strip()
        if not raw.isdigit() or int(raw) <= 0:
            return await interaction.response.send_message("1以上の半角数字を入力してください。", ephemeral=True)
        amount = int(raw)

        data = load_lottery_data()
        entry = data.get(self.lottery_id)
        if not isinstance(entry, dict):
            return await interaction.response.send_message("くじデータが見つかりません。", ephemeral=True)

        entry["remaining_tickets"] = int(entry.get("remaining_tickets", 0)) + amount
        save_lottery_data(data)

        await refresh_lottery_panel(self.cog.bot, self.lottery_id)
        await interaction.response.send_message(
            f"✅ `{amount}` 枚を補充しました（残り: `{entry['remaining_tickets']}` 枚）。",
            ephemeral=True,
        )


class FreeLotteryCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def cog_load(self):
        data = load_lottery_data()
        for lottery_id, entry in data.items():
            if isinstance(entry, dict):
                view = build_lottery_panel_layout(lottery_id, entry, self)
                self.bot.add_view(view)

    async def on_draw_button(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)

        custom_id = (interaction.data or {}).get("custom_id", "")
        lottery_id = custom_id.split(":", 1)[1] if ":" in custom_id else ""

        data = load_lottery_data()
        entry = data.get(lottery_id)
        if not isinstance(entry, dict):
            return await interaction.followup.send("このくじパネルのデータが見つかりません。", ephemeral=True)

        remaining_tickets = int(entry.get("remaining_tickets", 0))
        if remaining_tickets <= 0:
            return await interaction.followup.send("残りくじがなくなりました。在庫補充をお待ちください。", ephemeral=True)

        daily_limit = max(1, int(entry.get("daily_limit", 1)))
        used_today = _get_user_daily_used(entry, interaction.user.id)
        if used_today >= daily_limit:
            return await interaction.followup.send(
                build_daily_limit_message(daily_limit, used_today),
                ephemeral=True,
            )

        winning_tickets = max(0, int(entry.get("winning_tickets", 0)))
        effective_wins = min(winning_tickets, remaining_tickets)
        is_win = random.randrange(remaining_tickets) < effective_wins

        entry["remaining_tickets"] = remaining_tickets - 1
        if is_win:
            entry["winning_tickets"] = max(0, winning_tickets - 1)
        entry["draw_count"] = int(entry.get("draw_count", 0)) + 1
        _, remaining_daily = _consume_user_daily(entry, interaction.user.id)

        data[lottery_id] = entry
        save_lottery_data(data)

        log_layout = build_lottery_log_layout(
            user=interaction.user,
            is_win=is_win,
            remaining_daily=remaining_daily,
            daily_limit=daily_limit,
            remaining_tickets=entry["remaining_tickets"],
            win_prize_label=entry.get("win_label", "あたり"),
        )

        log_channel_id = entry.get("log_channel_id")
        if log_channel_id and interaction.guild:
            log_ch = interaction.guild.get_channel(int(log_channel_id))
            if isinstance(log_ch, discord.TextChannel):
                try:
                    await log_ch.send(view=log_layout, allowed_mentions=NO_PING)
                except discord.HTTPException:
                    pass
            await sync_log_channel_counter(interaction.guild, entry)

        try:
            await interaction.user.send(view=log_layout, allowed_mentions=NO_PING)
        except Exception:
            pass

        await refresh_lottery_panel(self.bot, lottery_id)

        reply_text = build_lottery_reply_text(
            is_win=is_win,
            remaining_daily=remaining_daily,
            daily_limit=daily_limit,
            remaining_tickets=entry["remaining_tickets"],
            win_prize_label=entry.get("win_label", "あたり"),
        )
        await interaction.followup.send(reply_text, ephemeral=True)

    async def on_restock_button(self, interaction: discord.Interaction):
        custom_id = (interaction.data or {}).get("custom_id", "")
        lottery_id = custom_id.split(":", 1)[1] if ":" in custom_id else ""

        data = load_lottery_data()
        entry = data.get(lottery_id)
        if not isinstance(entry, dict):
            return await interaction.response.send_message("このくじパネルのデータが見つかりません。", ephemeral=True)

        if int(entry.get("remaining_tickets", 0)) >= RESTOCK_THRESHOLD:
            return await interaction.response.send_message(
                f"残り枚数が {RESTOCK_THRESHOLD} 枚未満になったときのみ在庫補充できます。",
                ephemeral=True,
            )

        await interaction.response.send_modal(RestockModal(lottery_id, self))

    @app_commands.command(name="無料くじパネル", description="無料くじパネルを設置します")
    @is_allowed()
    @app_commands.describe(
        daily_limit="1日に引ける数",
        winning_tickets="あたりの数",
        total_tickets="何枚入れるか",
        log_channel="引いたログを送信するチャンネル",
    )
    async def lottery_panel(
        self,
        interaction: discord.Interaction,
        daily_limit: app_commands.Range[int, 1, 100],
        winning_tickets: app_commands.Range[int, 0, 1000000],
        total_tickets: app_commands.Range[int, 1, 1000000],
        log_channel: discord.TextChannel,
    ):
        await interaction.response.defer(ephemeral=True)

        if interaction.channel is None or interaction.guild is None:
            return await interaction.followup.send("サーバーのチャンネル内で実行してください。", ephemeral=True)

        if winning_tickets > total_tickets:
            return await interaction.followup.send("あたりの数は総枚数以下にしてください。", ephemeral=True)

        lottery_id = uuid.uuid4().hex[:10]
        base_name = re.sub(r"\s*-\d+$", "", log_channel.name).strip() or log_channel.name

        data = load_lottery_data()
        entry = {
            "guild_id": interaction.guild.id,
            "panel_channel_id": interaction.channel.id,
            "panel_message_id": None,
            "log_channel_id": log_channel.id,
            "log_channel_base_name": base_name,
            "daily_limit": int(daily_limit),
            "winning_tickets": int(winning_tickets),
            "remaining_tickets": int(total_tickets),
            "draw_count": 0,
            "daily_usage": {},
            "win_label": "あたり",
        }

        layout = build_lottery_panel_layout(lottery_id, entry, self)
        sent = await interaction.channel.send(view=layout, allowed_mentions=NO_PING)

        entry["panel_message_id"] = sent.id
        data[lottery_id] = entry
        save_lottery_data(data)

        await interaction.followup.send(
            f"✅ 無料くじパネルを設置しました（ID: `{lottery_id}` / ログ: {log_channel.mention}）。",
            ephemeral=True,
        )

    @app_commands.command(
        name="free-lottery-adjust",
        description="無料くじ追加・減量（枚数の増減・ログチャンネル変更）",
    )
    @is_allowed()
    @app_commands.describe(
        lottery_id="対象のLottery ID",
        delta="増減する枚数（例: 500 で追加、-100 で減量）",
        winning_delta="あたり枚数の増減（任意）",
        log_channel="ログ送信先チャンネルを変更する場合に指定（任意）",
    )
    async def lottery_adjust(
        self,
        interaction: discord.Interaction,
        lottery_id: str,
        delta: int,
        winning_delta: int = 0,
        log_channel: discord.TextChannel | None = None,
    ):
        await interaction.response.defer(ephemeral=True)

        data = load_lottery_data()
        entry = data.get(lottery_id)
        if not isinstance(entry, dict):
            return await interaction.followup.send("指定された Lottery ID が見つかりません。", ephemeral=True)

        new_remaining = max(0, int(entry.get("remaining_tickets", 0)) + int(delta))
        new_wins = max(0, int(entry.get("winning_tickets", 0)) + int(winning_delta))
        if new_wins > new_remaining:
            new_wins = new_remaining

        entry["remaining_tickets"] = new_remaining
        entry["winning_tickets"] = new_wins

        if log_channel is not None:
            entry["log_channel_id"] = log_channel.id
            entry["log_channel_base_name"] = re.sub(r"\s*-\d+$", "", log_channel.name).strip() or log_channel.name

        data[lottery_id] = entry
        save_lottery_data(data)

        await refresh_lottery_panel(self.bot, lottery_id)

        sign = "+" if delta >= 0 else ""
        await interaction.followup.send(
            f"✅ `{lottery_id}` を更新しました（枚数: `{sign}{delta}` → 残り `{new_remaining}` 枚 / あたり `{new_wins}` 枚）。",
            ephemeral=True,
        )


def _check_member_hierarchy(interaction: discord.Interaction, target: discord.Member, action_label: str) -> str | None:
    guild = interaction.guild
    actor = interaction.user
    if guild is None or not isinstance(actor, discord.Member):
        return "サーバー内で実行してください。"
    if target.id == actor.id:
        return f"自分自身を{action_label}することはできません。"
    if target.id == guild.owner_id:
        return f"サーバーオーナーを{action_label}することはできません。"
    if actor.id != guild.owner_id and target.top_role >= actor.top_role:
        return f"あなたより上位（または同位）のロールを持つユーザーを{action_label}することはできません。"
    me = guild.me
    if me is not None and target.top_role >= me.top_role:
        return f"Botより上位（または同位）のロールを持つユーザーを{action_label}することはできません。"
    return None


class ModerationCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(name="キック", description="指定したユーザーをサーバーからキックします")
    @app_commands.guild_only()
    @app_commands.default_permissions(kick_members=True)
    @is_allowed()
    @app_commands.describe(user="キックするユーザー", reason="理由（任意）")
    async def kick_user(
        self,
        interaction: discord.Interaction,
        user: discord.Member,
        reason: str | None = None,
    ):
        err = _check_member_hierarchy(interaction, user, "キック")
        if err:
            return await interaction.response.send_message(f"❌ {err}", ephemeral=True)

        audit_reason = (reason or "理由未記載").strip()[:512]
        try:
            await user.kick(reason=audit_reason)
        except discord.Forbidden:
            return await interaction.response.send_message("❌ キック権限が不足しています。", ephemeral=True)
        except discord.HTTPException as e:
            return await interaction.response.send_message(f"❌ キックに失敗しました: {e}", ephemeral=True)

        layout = build_panel_layout(
            "👢 ユーザーをキックしました",
            f"**対象:** {user.mention} (`{user.id}`)\n**実行者:** {interaction.user.mention}\n**理由:** {audit_reason}",
            color=discord.Color.orange(),
            include_dev_footer=False,
        )
        await interaction.response.send_message(view=layout, allowed_mentions=NO_PING, ephemeral=True)

    @app_commands.command(name="ban", description="指定したユーザーをサーバーからBANします")
    @app_commands.guild_only()
    @app_commands.default_permissions(ban_members=True)
    @is_allowed()
    @app_commands.describe(
        user="BANするユーザー",
        delete_message_days="削除する過去メッセージの日数（0〜7日）",
        reason="理由（任意）",
    )
    async def ban_user(
        self,
        interaction: discord.Interaction,
        user: discord.Member,
        delete_message_days: app_commands.Range[int, 0, 7] = 0,
        reason: str | None = None,
    ):
        err = _check_member_hierarchy(interaction, user, "BAN")
        if err:
            return await interaction.response.send_message(f"❌ {err}", ephemeral=True)

        audit_reason = (reason or "理由未記載").strip()[:512]
        try:
            await user.ban(
                delete_message_seconds=int(delete_message_days) * 86400,
                reason=audit_reason,
            )
        except discord.Forbidden:
            return await interaction.response.send_message("❌ BAN権限が不足しています。", ephemeral=True)
        except discord.HTTPException as e:
            return await interaction.response.send_message(f"❌ BANに失敗しました: {e}", ephemeral=True)

        layout = build_panel_layout(
            "🔨 ユーザーをBANしました",
            (
                f"**対象:** {user.mention} (`{user.id}`)\n"
                f"**実行者:** {interaction.user.mention}\n"
                f"**メッセージ削除:** {delete_message_days}日分\n"
                f"**理由:** {audit_reason}"
            ),
            color=discord.Color.red(),
            include_dev_footer=False,
        )
        await interaction.response.send_message(view=layout, allowed_mentions=NO_PING, ephemeral=True)

    @app_commands.command(name="ニックネーム設定", description="指定したユーザーのサーバーニックネームを設定します")
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_nicknames=True)
    @is_allowed()
    @app_commands.describe(
        user="対象ユーザー",
        nickname="新しいニックネーム（空欄または「解除」でリセット）",
    )
    async def set_nickname(
        self,
        interaction: discord.Interaction,
        user: discord.Member,
        nickname: str | None = None,
    ):
        guild = interaction.guild
        actor = interaction.user
        if guild is None or not isinstance(actor, discord.Member):
            return await interaction.response.send_message("❌ サーバー内で実行してください。", ephemeral=True)

        if actor.id != guild.owner_id and user.id != actor.id and user.top_role >= actor.top_role:
            return await interaction.response.send_message(
                "❌ あなたより上位（または同位）のロールを持つユーザーのニックネームは変更できません。",
                ephemeral=True,
            )
        if guild.me is not None and user.top_role >= guild.me.top_role:
            return await interaction.response.send_message(
                "❌ Botより上位（または同位）のロールを持つユーザーのニックネームは変更できません。",
                ephemeral=True,
            )

        cleaned = (nickname or "").strip()
        new_nick = None if (not cleaned or cleaned in {"解除", "リセット", "none", "None"}) else cleaned[:32]

        try:
            await user.edit(nick=new_nick, reason=f"Set by {actor} ({actor.id})")
        except discord.Forbidden:
            return await interaction.response.send_message("❌ ニックネーム管理権限が不足しています。", ephemeral=True)
        except discord.HTTPException as e:
            return await interaction.response.send_message(f"❌ ニックネーム変更に失敗しました: {e}", ephemeral=True)

        nick_display = f"`{new_nick}`" if new_nick else "解除（元の表示名）"
        layout = build_panel_layout(
            "🏷️ ニックネームを更新しました",
            f"**対象:** {user.mention} (`{user.id}`)\n**設定内容:** {nick_display}\n**実行者:** {actor.mention}",
            color=discord.Color.blurple(),
            include_dev_footer=False,
        )
        await interaction.response.send_message(view=layout, allowed_mentions=NO_PING, ephemeral=True)

    @app_commands.command(name="timeout", description="指定したユーザーをタイムアウトします")
    @app_commands.guild_only()
    @app_commands.default_permissions(moderate_members=True)
    @is_allowed()
    @app_commands.describe(
        user="タイムアウトするユーザー",
        minutes="タイムアウト時間（分・1〜40320分 / 最大28日）",
        reason="理由（任意）",
    )
    async def timeout_user(
        self,
        interaction: discord.Interaction,
        user: discord.Member,
        minutes: app_commands.Range[int, 1, 40320] = 10,
        reason: str | None = None,
    ):
        err = _check_member_hierarchy(interaction, user, "タイムアウト")
        if err:
            return await interaction.response.send_message(f"❌ {err}", ephemeral=True)

        audit_reason = (reason or "理由未記載").strip()[:512]
        until = discord.utils.utcnow() + datetime.timedelta(minutes=int(minutes))
        try:
            await user.timeout(until, reason=audit_reason)
        except discord.Forbidden:
            return await interaction.response.send_message("❌ メンバーのモデレート権限が不足しています。", ephemeral=True)
        except discord.HTTPException as e:
            return await interaction.response.send_message(f"❌ タイムアウトに失敗しました: {e}", ephemeral=True)

        until_jst = until.astimezone(JST).strftime("%Y-%m-%d %H:%M:%S JST")
        layout = build_panel_layout(
            "⏳ ユーザーをタイムアウトしました",
            (
                f"**対象:** {user.mention} (`{user.id}`)\n"
                f"**期間:** {minutes}分\n"
                f"**解除予定:** {until_jst}\n"
                f"**実行者:** {interaction.user.mention}\n"
                f"**理由:** {audit_reason}"
            ),
            color=discord.Color.gold(),
            include_dev_footer=False,
        )
        await interaction.response.send_message(view=layout, allowed_mentions=NO_PING, ephemeral=True)

    @app_commands.command(name="タイムアウト解除", description="指定したユーザーのタイムアウトを解除します")
    @app_commands.guild_only()
    @app_commands.default_permissions(moderate_members=True)
    @is_allowed()
    @app_commands.describe(user="タイムアウトを解除するユーザー", reason="理由（任意）")
    async def untimeout_user(
        self,
        interaction: discord.Interaction,
        user: discord.Member,
        reason: str | None = None,
    ):
        audit_reason = (reason or "理由未記載").strip()[:512]
        try:
            await user.timeout(None, reason=audit_reason)
        except discord.Forbidden:
            return await interaction.response.send_message("❌ メンバーのモデレート権限が不足しています。", ephemeral=True)
        except discord.HTTPException as e:
            return await interaction.response.send_message(f"❌ タイムアウト解除に失敗しました: {e}", ephemeral=True)

        layout = build_panel_layout(
            "✅ タイムアウトを解除しました",
            f"**対象:** {user.mention} (`{user.id}`)\n**実行者:** {interaction.user.mention}\n**理由:** {audit_reason}",
            color=discord.Color.green(),
            include_dev_footer=False,
        )
        await interaction.response.send_message(view=layout, allowed_mentions=NO_PING, ephemeral=True)

    @app_commands.command(name="ban解除", description="指定したユーザーIDのユーザーのBANを解除します")
    @app_commands.guild_only()
    @app_commands.default_permissions(ban_members=True)
    @is_allowed()
    @app_commands.describe(user_id="BANを解除するユーザーID（半角数字）", reason="理由（任意）")
    async def unban_user(
        self,
        interaction: discord.Interaction,
        user_id: str,
        reason: str | None = None,
    ):
        guild = interaction.guild
        if guild is None:
            return await interaction.response.send_message("❌ サーバー内で実行してください。", ephemeral=True)

        raw_id = user_id.strip()
        if not raw_id.isdigit():
            return await interaction.response.send_message("❌ 有効なユーザーID（半角数字）を指定してください。", ephemeral=True)

        target_obj = discord.Object(id=int(raw_id))
        audit_reason = (reason or "理由未記載").strip()[:512]
        try:
            await guild.unban(target_obj, reason=audit_reason)
        except discord.NotFound:
            return await interaction.response.send_message("❌ 指定されたユーザーIDのBAN情報が見つかりません。", ephemeral=True)
        except discord.Forbidden:
            return await interaction.response.send_message("❌ BAN解除権限が不足しています。", ephemeral=True)
        except discord.HTTPException as e:
            return await interaction.response.send_message(f"❌ BAN解除に失敗しました: {e}", ephemeral=True)

        layout = build_panel_layout(
            "🔓 BANを解除しました",
            f"**対象ID:** `{raw_id}`\n**実行者:** {interaction.user.mention}\n**理由:** {audit_reason}",
            color=discord.Color.teal(),
            include_dev_footer=False,
        )
        await interaction.response.send_message(view=layout, allowed_mentions=NO_PING, ephemeral=True)

    @app_commands.command(name="botメッセージ送信", description="指定したメッセージをBotがそのまま送信します（カスタム絵文字対応）")
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_messages=True)
    @is_allowed()
    @app_commands.describe(
        message="送信するメッセージ（<:絵文字名:ID>、<@ID>、<@&ID>、改行 \n も使えます）",
        channel="送信先チャンネル（省略時は現在のチャンネル）",
        allow_everyone="@everyone / @here のメンションを許可するか（既定: しない）",
    )
    async def send_bot_message(
        self,
        interaction: discord.Interaction,
        message: str,
        channel: discord.TextChannel | None = None,
        allow_everyone: bool = False,
    ):
        target_channel = channel or interaction.channel
        if not isinstance(target_channel, (discord.TextChannel, discord.Thread)):
            return await interaction.response.send_message(
                "❌ テキストチャンネルまたはスレッドを指定してください。",
                ephemeral=True,
            )

        content = message.replace("\r\n", "\n").replace("\n", "\n")
        if not content.strip():
            return await interaction.response.send_message("❌ 空のメッセージは送信できません。", ephemeral=True)

        if len(content) > 2000:
            return await interaction.response.send_message(
                "❌ メッセージは2000文字以内で入力してください。",
                ephemeral=True,
            )

        mentions = discord.AllowedMentions(
            users=True,
            roles=True,
            everyone=bool(allow_everyone),
        )

        try:
            await target_channel.send(content=content, allowed_mentions=mentions)
        except discord.Forbidden:
            return await interaction.response.send_message(
                f"❌ {target_channel.mention} にメッセージを送信する権限がありません。",
                ephemeral=True,
            )
        except discord.HTTPException as e:
            return await interaction.response.send_message(f"❌ 送信に失敗しました: {e}", ephemeral=True)

        await interaction.response.send_message(
            f"✅ {target_channel.mention} にメッセージを送信しました。",
            ephemeral=True,
        )




# =========================================================
# GAME / POINT SYSTEM
# 仮想ポイント専用。現金・現物との賭けや換金機能はありません。
# =========================================================
GAME_POINT_FILE = "game_point_data.json"
GAME_PRODUCT_FILE = "game_point_products.json"
GAME_DAILY_REWARD = 500
GAME_ENTRY_FEE = 300
GAME_MISSION_REWARDS = {"chat3": 150, "chat10": 300, "chat20": 500, "play1": 200, "play3": 450, "win1": 400, "win3": 700, "daily": 250, "transfer": 250, "exchange": 350}
GAME_NAMES = {
    "blackjack": "ブラックジャック",
    "coin": "コイントス",
    "nibuichi": "ニブイチルーレット",
    "russian": "ロシアンルーレット",
    "luck": "運試し",
    "dice": "サイコロ勝負",
    "slots": "スロット",
    "highlow": "ハイ＆ロー",
    "number": "数字当て",
}
GAME_RULES = (
    "**🃏 ブラックジャック**\n"
    "カードを引いて合計21に近づけます。21を超えるとバーストです。Botとの勝負で、勝利するとポイントを獲得します。\n\n"
    "**🪙 コイントス**\n"
    "表・裏を選び、結果を当てるゲームです。\n\n"
    "**🎯 ニブイチルーレット**\n"
    "2つの選択肢から当たりを予想します。\n\n"
    "**🎲 ロシアンルーレット**\n"
    "危険行為とは無関係の安全な抽選ゲームです。6つの結果から1つをランダムに選び、セーフなら成功です。\n\n"
    "**🍀 運試し**\n"
    "ランダムで結果が決まる運試しゲームです。\n\n"
    "**🎲 サイコロ勝負**\n"
    "サイコロの出目が4以上なら勝利です。\n\n"
    "**🎰 スロット**\n"
    "3つの絵柄をそろえると大当たり、2つそろってもポイント獲得です。\n\n"
    "**📈 ハイ＆ロー**\n"
    "奇数か偶数かを予想します。\n\n"
    "**🔢 数字当て**\n"
    "1〜5の数字を予想して当てるゲームです。\n\n"
    f"各ゲームの参加費は {GAME_ENTRY_FEE:,} ポイントです。勝利時はゲームごとの報酬を獲得できます。"
)

def load_game_points():
    data = load_lottery_data() if False else {}
    if os.path.exists(GAME_POINT_FILE):
        try:
            with open(GAME_POINT_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except (OSError, json.JSONDecodeError):
            return {}
    return {}

def save_game_points(data):
    tmp = GAME_POINT_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=4)
    os.replace(tmp, GAME_POINT_FILE)

def get_game_balance(data, guild_id, user_id):
    return max(0, int(data.get(str(guild_id), {}).get(str(user_id), {}).get("points", 0)))

def change_game_balance(data, guild_id, user_id, delta):
    guild = data.setdefault(str(guild_id), {})
    user = guild.setdefault(str(user_id), {"points": 0, "last_daily": None})
    user["points"] = max(0, int(user.get("points", 0)) + int(delta))
    return int(user["points"])

MISSION_DEFS = [
    ("chat3", "このサーバーで3回会話する", 3, "messages"),
    ("chat10", "このサーバーで10回会話する", 10, "messages"),
    ("chat20", "このサーバーで20回会話する", 20, "messages"),
    ("play1", "ゲームを1回プレイする", 1, "plays"),
    ("play3", "ゲームを3回プレイする", 3, "plays"),
    ("win1", "ゲームで1回勝利する", 1, "wins"),
    ("win3", "ゲームで3回勝利する", 3, "wins"),
    ("daily", "ログインボーナスを1回受け取る", 1, "daily"),
    ("transfer", "ポイントを1回送信する", 1, "transfers"),
    ("exchange", "ポイント商品を1回交換する", 1, "exchanges"),
]

def get_mission_user(data, guild_id, user_id):
    guild = data.setdefault(str(guild_id), {})
    user = guild.setdefault(str(user_id), {"points": 0, "last_daily": None})
    today = _today_jst()
    if user.get("mission_date") != today:
        user["mission_date"] = today
        user["mission_progress"] = {}
        user["mission_claimed"] = []
    user.setdefault("mission_progress", {})
    user.setdefault("mission_claimed", [])
    return user

def add_mission_progress(data, guild_id, user_id, counter, amount=1):
    user = get_mission_user(data, guild_id, user_id)
    progress = user.setdefault("mission_progress", {})
    progress[counter] = int(progress.get(counter, 0)) + int(amount)
    return user

def game_emoji(guild, name, fallback):
    if guild:
        found = discord.utils.get(guild.emojis, name=name)
        if found:
            return str(found)
    return fallback


class GameSendAmountModal(ui.Modal, title="ポイント送信"):
    amount = ui.TextInput(label="送信するポイント数", placeholder="例: 100", max_length=10)

    def __init__(self, target_id: int):
        super().__init__(timeout=180)
        self.target_id = target_id

    async def on_submit(self, interaction: discord.Interaction):
        raw = str(self.amount.value).strip()
        if not raw.isdigit() or int(raw) <= 0:
            return await interaction.response.send_message("1以上の半角数字を入力してください。", ephemeral=True)
        amount = int(raw)
        if self.target_id == interaction.user.id:
            return await interaction.response.send_message("自分自身には送信できません。", ephemeral=True)
        data = load_game_points()
        if get_game_balance(data, interaction.guild_id, interaction.user.id) < amount:
            return await interaction.response.send_message("ポイントが不足しています。", ephemeral=True)
        change_game_balance(data, interaction.guild_id, interaction.user.id, -amount)
        new_balance = change_game_balance(data, interaction.guild_id, self.target_id, amount)
        add_mission_progress(data, interaction.guild_id, interaction.user.id, "transfers", 1)
        save_game_points(data)
        await interaction.response.send_message(
            f"✅ <@{self.target_id}> に `{amount:,}` ポイント送信しました。\n"
            f"あなたの残高: `{get_game_balance(data, interaction.guild_id, interaction.user.id):,}` ポイント",
            ephemeral=True, allowed_mentions=NO_PING
        )


class GameMenuView(ui.View):
    def __init__(self, cog):
        super().__init__(timeout=None)
        self.cog = cog
        self.add_item(GameMenuSelect(cog))

class GameMenuSelect(ui.Select):
    def __init__(self, cog):
        self.cog = cog
        opts = [
            discord.SelectOption(label="商品交換", value="exchange", emoji="🎁", description="ポイントで自販機クーポンと交換"),
            discord.SelectOption(label="ポイント送信", value="send", emoji="🔁", description="メンバーにポイントを送信"),
            discord.SelectOption(label="ログインボーナス", value="daily", emoji="🔥", description="1日1回ポイントを受け取る"),
            discord.SelectOption(label="ミッション", value="missions", emoji="🎯", description="毎日更新されるミッションに挑戦"),
        ]
        super().__init__(placeholder="メニューを選択してください", min_values=1, max_values=1, options=opts)

    async def callback(self, interaction: discord.Interaction):
        action = self.values[0]
        if action == "daily":
            data = load_game_points()
            guild_data = data.setdefault(str(interaction.guild_id), {})
            user_data = guild_data.setdefault(str(interaction.user.id), {"points": 0, "last_daily": None})
            today = _today_jst()
            if user_data.get("last_daily") == today:
                return await interaction.response.send_message("本日のログインボーナスは受け取り済みです。毎日0時（日本時間）に再度受け取れます。", ephemeral=True)
            user_data["last_daily"] = today
            user_data["points"] = int(user_data.get("points", 0)) + GAME_DAILY_REWARD
            add_mission_progress(data, interaction.guild_id, interaction.user.id, "daily", 1)
            save_game_points(data)
            return await interaction.response.send_message(
                f"🔥 ログインボーナス `{GAME_DAILY_REWARD}` ポイントを受け取りました！\n残高: `{user_data['points']:,}` ポイント",
                ephemeral=True
            )
        if action == "send":
            view = GameTransferUserView()
            return await interaction.response.send_message("ポイントを送信するメンバーを選択してください（検索できます）。", view=view, ephemeral=True)
        if action == "missions":
            return await send_mission_panel(interaction)
        if action == "exchange":
            products = load_game_products()
            if not products:
                return await interaction.response.send_message("現在、交換できる商品はありません。", ephemeral=True)
            view = GameExchangeSelectView(products)
            return await interaction.response.send_message("交換する商品を選択してください。", view=view, ephemeral=True)


class GameTransferUserView(ui.View):
    def __init__(self):
        super().__init__(timeout=180)
        self.add_item(GameTransferUserSelect())

class GameTransferUserSelect(ui.UserSelect):
    def __init__(self):
        super().__init__(placeholder="送信先メンバーを検索・選択", min_values=1, max_values=1)
    async def callback(self, interaction: discord.Interaction):
        target = self.values[0]
        await interaction.response.send_modal(GameSendAmountModal(target.id))


def load_game_products():
    if os.path.exists(GAME_PRODUCT_FILE):
        try:
            with open(GAME_PRODUCT_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, list) else []
        except (OSError, json.JSONDecodeError):
            return []
    return []

def save_game_products(products):
    with open(GAME_PRODUCT_FILE, "w", encoding="utf-8") as f:
        json.dump(products, f, ensure_ascii=False, indent=4)

class GameExchangeSelectView(ui.View):
    def __init__(self, products):
        super().__init__(timeout=180)
        options = [discord.SelectOption(label=p["name"][:100], value=p["id"], description=f"{p['points']:,}ポイント"[:100]) for p in products[:25]]
        self.add_item(GameExchangeSelect(options))

class GameExchangeSelect(ui.Select):
    def __init__(self, options):
        super().__init__(placeholder="交換商品を選択", options=options)
    async def callback(self, interaction: discord.Interaction):
        products = load_game_products()
        product = next((p for p in products if p["id"] == self.values[0]), None)
        if not product:
            return await interaction.response.send_message("商品が見つかりません。", ephemeral=True)
        data = load_game_points()
        balance = get_game_balance(data, interaction.guild_id, interaction.user.id)
        cost = int(product["points"])
        if balance < cost:
            return await interaction.response.send_message(f"ポイントが不足しています。必要: `{cost:,}` / 所持: `{balance:,}`", ephemeral=True)
        # vending_fixed.py と共通の coupon_data.json / vending_data.json を利用
        try:
            with open("vending_data.json", "r", encoding="utf-8") as f:
                vending = json.load(f)
            with open("coupon_data.json", "r", encoding="utf-8") as f:
                coupons = json.load(f)
        except (OSError, json.JSONDecodeError):
            return await interaction.response.send_message("自販機またはクーポンデータを読み込めません。", ephemeral=True)
        vm = vending.get(product["vm_id"])
        item = next((x for x in (vm or {}).get("products", []) if x.get("product_id") == product["product_id"]), None)
        if not vm or not item:
            return await interaction.response.send_message("交換先の商品が自販機から削除されています。管理者に確認してください。", ephemeral=True)
        code = "CP-" + uuid.uuid4().hex[:10].upper()
        while code in coupons:
            code = "CP-" + uuid.uuid4().hex[:10].upper()
        discount = max(1, int(item.get("price", 0) or 0))
        coupons[code] = {
            "discount": discount, "quantity": 1, "owner_id": str(interaction.user.id),
            "vending_machine_id": product["vm_id"], "product_id": product["product_id"],
            "product_name": item.get("name"), "created_at": str(discord.utils.utcnow()),
            "game_points_cost": cost
        }
        coupons_tmp = "coupon_data.json.tmp"
        with open(coupons_tmp, "w", encoding="utf-8") as f:
            json.dump(coupons, f, ensure_ascii=False, indent=4)
        os.replace(coupons_tmp, "coupon_data.json")
        change_game_balance(data, interaction.guild_id, interaction.user.id, -cost)
        add_mission_progress(data, interaction.guild_id, interaction.user.id, "exchanges", 1)
        save_game_points(data)
        await interaction.response.send_message(
            f"🎁 商品交換が完了しました！\n商品: **{item.get('name', product['name'])}**\n"
            f"クーポン: `{code}`\n割引: `{discount:,}円`\n残高: `{get_game_balance(data, interaction.guild_id, interaction.user.id):,}`ポイント",
            ephemeral=True
        )


class GamePanelSelect(ui.Select):
    def __init__(self, cog):
        self.cog = cog
        options = [
            discord.SelectOption(label="ブラックジャック", value="blackjack", emoji="🃏"),
            discord.SelectOption(label="コイントス", value="coin", emoji="🪙"),
            discord.SelectOption(label="ニブイチルーレット", value="nibuichi", emoji="🎯"),
            discord.SelectOption(label="ロシアンルーレット", value="russian", emoji="🎲"),
            discord.SelectOption(label="運試し", value="luck", emoji="🍀"),
            discord.SelectOption(label="サイコロ勝負", value="dice", emoji="🎲"),
            discord.SelectOption(label="スロット", value="slots", emoji="🎰"),
            discord.SelectOption(label="ハイ＆ロー", value="highlow", emoji="📈"),
            discord.SelectOption(label="数字当て", value="number", emoji="🔢"),
        ]
        super().__init__(placeholder="遊ぶゲームを選択", options=options)
    async def callback(self, interaction: discord.Interaction):
        await self.cog.start_game(interaction, self.values[0])

class GamePanelView(ui.View):
    def __init__(self, cog):
        super().__init__(timeout=None)
        self.add_item(GamePanelSelect(cog))
        rules = ui.Button(label="ルール", emoji="📖", style=discord.ButtonStyle.secondary, row=1)
        async def show_rules(interaction):
            embed = discord.Embed(title="🎮 GAME RULES", description=GAME_RULES, color=discord.Color.blurple())
            await interaction.response.send_message(embed=embed, ephemeral=True)
        rules.callback = show_rules
        self.add_item(rules)

class SimpleGameView(ui.View):
    def __init__(self, cog, game_key, state=None):
        super().__init__(timeout=120)
        self.cog, self.game_key = cog, game_key
        self.state = state or {}
        self.finished = False
        if game_key == "blackjack":
            hit = ui.Button(label="カードを引く", emoji="🃏", style=discord.ButtonStyle.primary)
            stand = ui.Button(label="スタンド", style=discord.ButtonStyle.success)
            hit.callback = self.hit
            stand.callback = self.stand
            self.add_item(hit); self.add_item(stand)
        elif game_key in ("coin", "nibuichi", "highlow"):
            choices = ("表", "裏") if game_key == "coin" else (("A", "B") if game_key == "nibuichi" else ("奇数", "偶数"))
            for choice in choices:
                button = ui.Button(label=choice, style=discord.ButtonStyle.primary)
                async def choose(inter, picked=choice):
                    if self.game_key == "coin":
                        result = random.choice(["表", "裏"])
                    elif self.game_key == "nibuichi":
                        result = random.choice(["A", "B"])
                    else:
                        result = random.choice(["奇数", "偶数"])
                    win = picked == result
                    await self.finish(inter, f"結果は **{result}**！ {'的中！' if win else '残念！'}", win)
                button.callback = choose
                self.add_item(button)
        elif game_key == "number":
            for number in range(1, 6):
                button = ui.Button(label=str(number), style=discord.ButtonStyle.primary)
                async def choose(inter, picked=number):
                    result = random.randint(1, 5)
                    await self.finish(inter, f"正解は **{result}**！", picked == result, win_reward=1500)
                button.callback = choose
                self.add_item(button)
        else:
            button = ui.Button(label="抽選する", emoji="🎲", style=discord.ButtonStyle.success)
            button.callback = self.draw
            self.add_item(button)

    async def finish(self, interaction, message, win, win_reward=700, draw=False):
        if self.finished:
            return await interaction.response.send_message("このゲームは終了しています。", ephemeral=True)
        self.finished = True
        data = load_game_points()
        if win:
            balance = change_game_balance(data, interaction.guild_id, interaction.user.id, win_reward)
            add_mission_progress(data, interaction.guild_id, interaction.user.id, "wins", 1)
            message += f"\n🏆 {win_reward:,}ポイント獲得！ 残高: `{balance:,}`"
        elif draw:
            balance = change_game_balance(data, interaction.guild_id, interaction.user.id, GAME_ENTRY_FEE)
            message += f"\n引き分けのため参加費を返還しました。残高: `{balance:,}`"
        else:
            balance = get_game_balance(data, interaction.guild_id, interaction.user.id)
            message += f"\n今回は獲得なし。残高: `{balance:,}`"
        save_game_points(data)
        for child in self.children:
            child.disabled = True
        await interaction.response.edit_message(content=message, view=self)

    async def draw(self, interaction):
        if self.game_key == "russian":
            safe = random.randrange(6) != 0
            await self.finish(interaction, "🎲 抽選結果：🟢 セーフ！" if safe else "🎲 抽選結果：今回はハズレ！", safe, win_reward=650)
        elif self.game_key == "luck":
            roll = random.randint(1, 100)
            await self.finish(interaction, f"🍀 抽選結果: **{roll}** / 100。", roll >= 70, win_reward=900)
        elif self.game_key == "dice":
            roll = random.randint(1, 6)
            await self.finish(interaction, f"🎲 サイコロの目は **{roll}**！", roll >= 4, win_reward=650)
        elif self.game_key == "slots":
            icons = ["🍒", "⭐", "🔔", "🍀", "💎"]
            result = [random.choice(icons) for _ in range(3)]
            triple = len(set(result)) == 1
            pair = len(set(result)) == 2
            reward = 1800 if triple else 700
            await self.finish(interaction, "🎰 " + " | ".join(result), triple or pair, win_reward=reward)

    async def hit(self, interaction):
        if self.finished:
            return await interaction.response.send_message("このゲームは終了しています。", ephemeral=True)
        self.state["player"] += random.randint(1, 10)
        score = self.state["player"]
        if score > 21:
            self.finished = True
            for child in self.children: child.disabled = True
            data = load_game_points(); save_game_points(data)
            return await interaction.response.edit_message(content=f"🃏 合計 **{score}**。バースト！参加費 {GAME_ENTRY_FEE:,} ポイントを消費しました。", view=self)
        await interaction.response.edit_message(content=f"🃏 あなたの合計: **{score}**。続けるかスタンドを選んでください。", view=self)

    async def stand(self, interaction):
        if self.finished:
            return await interaction.response.send_message("このゲームは終了しています。", ephemeral=True)
        dealer = self.state["dealer"]
        while dealer < 17:
            dealer += random.randint(1, 10)
        player = self.state["player"]
        win = player <= 21 and (dealer > 21 or player > dealer)
        draw = player == dealer
        msg = f"あなた: **{player}** / Bot: **{dealer}**\n" + ("🏆 あなたの勝ち！" if win else ("引き分け！" if draw else "Botの勝ち！"))
        await self.finish(interaction, msg, win, win_reward=1000, draw=draw)



class MissionClaimButton(ui.Button):
    def __init__(self, cog, mission_key, label, disabled=False):
        super().__init__(label=label, style=discord.ButtonStyle.success if not disabled else discord.ButtonStyle.secondary, disabled=disabled)
        self.cog = cog
        self.mission_key = mission_key
    async def callback(self, interaction: discord.Interaction):
        data = load_game_points()
        user = get_mission_user(data, interaction.guild_id, interaction.user.id)
        mission = next((m for m in MISSION_DEFS if m[0] == self.mission_key), None)
        if not mission:
            return await interaction.response.send_message("ミッションが見つかりません。", ephemeral=True)
        key, title, target, counter = mission
        progress = int(user.get("mission_progress", {}).get(counter, 0))
        if key in user.get("mission_claimed", []):
            return await interaction.response.send_message("このミッションの報酬は受け取り済みです。", ephemeral=True)
        if progress < target:
            return await interaction.response.send_message("まだミッションを達成していません。", ephemeral=True)
        reward = GAME_MISSION_REWARDS[key]
        user["points"] = int(user.get("points", 0)) + reward
        user.setdefault("mission_claimed", []).append(key)
        save_game_points(data)
        await interaction.response.send_message(f"🎉 ミッション達成！ {reward:,}ポイントを受け取りました。\n残高: {user['points']:,}ポイント", ephemeral=True)

async def send_mission_panel(interaction: discord.Interaction):
    data = load_game_points()
    user = get_mission_user(data, interaction.guild_id, interaction.user.id)
    save_game_points(data)
    view = discord.ui.LayoutView(timeout=180)
    container = discord.ui.Container(accent_colour=discord.Color.blurple())
    container.add_item(discord.ui.TextDisplay("# DAILY MISSIONS\n毎日0時（日本時間）に更新されます。達成したミッションの右側のボタンから報酬を受け取れます。"))
    for key, title, target, counter in MISSION_DEFS:
        progress = int(user.get("mission_progress", {}).get(counter, 0))
        claimed = key in user.get("mission_claimed", [])
        done = progress >= target
        reward = GAME_MISSION_REWARDS[key]
        status = "受取済み" if claimed else ("達成" if done else "進行中")
        line = f"**{title}**\n進捗: {min(progress, target)}/{target}　報酬: {reward:,} pt　・{status}"
        button = MissionClaimButton(None, key, "受け取る" if done and not claimed else ("受取済み" if claimed else "未達成"), disabled=claimed or not done)
        container.add_item(discord.ui.Section(discord.ui.TextDisplay(line), accessory=button))
        container.add_item(discord.ui.Separator())
    view.add_item(container)
    await interaction.response.send_message(view=view, ephemeral=True)


class GameCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="ゲームメニューパネル", description="ポイントメニューを設置します")
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    async def game_menu_panel(self, interaction: discord.Interaction):
        gift = game_emoji(interaction.guild, "presente_gift", "🎁")
        trade = game_emoji(interaction.guild, "Trade", "🔁")
        fire = game_emoji(interaction.guild, "sippy_fire", "🔥")
        mission = game_emoji(interaction.guild, "RaveWeebTC", "🎯")
        embed = discord.Embed(
            title="𝗚𝗔𝗠𝗘 𝗠𝗘𝗡𝗨",
            description=f"{gift} **| 商品交換**\n{trade} **| ポイント送信**\n{fire} **| ログインボーナス**\n{mission} **| ミッション**",
            color=discord.Color.blurple()
        )
        await interaction.channel.send(embed=embed, view=GameMenuView(self))
        await interaction.response.send_message("✅ ゲームメニューパネルを設置しました。", ephemeral=True)

    @app_commands.command(name="ゲームパネル", description="ゲーム選択パネルを設置します")
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.describe(title="パネルタイトル", description="パネル説明")
    async def game_panel(self, interaction: discord.Interaction, title: str, description: str):
        embed = discord.Embed(title=title, description=description, color=discord.Color.blurple())
        await interaction.channel.send(embed=embed, view=GamePanelView(self))
        await interaction.response.send_message("✅ ゲームパネルを設置しました。", ephemeral=True)

    @app_commands.command(name="ゲームポイント確認", description="自分の所持ゲームポイントを確認します")
    @app_commands.guild_only()
    async def game_points_check(self, interaction: discord.Interaction):
        data = load_game_points()
        balance = get_game_balance(data, interaction.guild_id, interaction.user.id)
        await interaction.response.send_message(f"💰 現在の所持ポイント: **{balance:,} pt**", ephemeral=True)

    async def start_game(self, interaction, game_key):
        data = load_game_points()
        balance = get_game_balance(data, interaction.guild_id, interaction.user.id)
        if balance < GAME_ENTRY_FEE:
            return await interaction.response.send_message(
                f"ポイントが不足しています。参加費: {GAME_ENTRY_FEE:,} pt / 所持: {balance:,} pt", ephemeral=True
            )
        change_game_balance(data, interaction.guild_id, interaction.user.id, -GAME_ENTRY_FEE)
        add_mission_progress(data, interaction.guild_id, interaction.user.id, "plays", 1)
        save_game_points(data)
        balance_after = get_game_balance(data, interaction.guild_id, interaction.user.id)
        intro = f"参加費 {GAME_ENTRY_FEE:,}ポイントを使用しました。残高: {balance_after:,}ポイント\n"
        if game_key == "blackjack":
            state = {"player": random.randint(2, 11) + random.randint(2, 11), "dealer": random.randint(2, 11) + random.randint(2, 11)}
            await interaction.response.send_message(intro + f"🃏 ブラックジャック開始！\nあなたの合計: **{state['player']}**\nBotの見えている合計: **{state['dealer'] // 2} + ?**", view=SimpleGameView(self, game_key, state), ephemeral=True)
        elif game_key == "coin":
            await interaction.response.send_message(intro + "🪙 表か裏を選んでください。", view=SimpleGameView(self, game_key), ephemeral=True)
        elif game_key == "nibuichi":
            await interaction.response.send_message(intro + "🎯 当たりだと思う方を選んでください。", view=SimpleGameView(self, game_key), ephemeral=True)
        elif game_key == "russian":
            await interaction.response.send_message(intro + "🎲 安全なランダム抽選です。結果を確認しましょう。", view=SimpleGameView(self, game_key), ephemeral=True)
        elif game_key == "dice":
            await interaction.response.send_message(intro + "🎲 サイコロを振ります。", view=SimpleGameView(self, game_key), ephemeral=True)
        elif game_key == "slots":
            await interaction.response.send_message(intro + "🎰 スロットを回してください。", view=SimpleGameView(self, game_key), ephemeral=True)
        elif game_key == "highlow":
            await interaction.response.send_message(intro + "📈 奇数か偶数か予想してください。", view=SimpleGameView(self, game_key), ephemeral=True)
        elif game_key == "number":
            await interaction.response.send_message(intro + "🔢 1〜5から正解だと思う数字を選んでください。", view=SimpleGameView(self, game_key), ephemeral=True)
        else:
            await interaction.response.send_message(intro + "🍀 運試し！抽選してください。", view=SimpleGameView(self, game_key), ephemeral=True)

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or not message.guild:
            return
        data = load_game_points()
        add_mission_progress(data, message.guild.id, message.author.id, "messages", 1)
        save_game_points(data)

    @app_commands.command(name="ゲームポイント商品追加", description="ポイント交換商品を登録します")
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.describe(name="表示名", vending_machine_id="自販機ID", product_id="自販機の商品ID", points="交換に必要なポイント")
    async def game_product_add(self, interaction, name: str, vending_machine_id: str, product_id: str, points: app_commands.Range[int, 1, 100000000]):
        try:
            with open("vending_data.json", "r", encoding="utf-8") as f:
                vending = json.load(f)
        except (OSError, json.JSONDecodeError):
            return await interaction.response.send_message("vending_data.json を読み込めません。", ephemeral=True)
        vm = vending.get(vending_machine_id)
        product = next((p for p in (vm or {}).get("products", []) if p.get("product_id") == product_id), None)
        if not product:
            return await interaction.response.send_message("指定された自販機または商品IDが見つかりません。", ephemeral=True)
        products = load_game_products()
        products.append({"id": uuid.uuid4().hex[:10], "name": name, "vm_id": vending_machine_id, "product_id": product_id, "points": int(points)})
        save_game_products(products)
        created = products[-1]
        await interaction.response.send_message(
            f"✅ `{name}` を `{points:,}` ポイントで登録しました。\\n商品ID: `{created['id']}`",
            ephemeral=True
        )

    @app_commands.command(name="ゲームポイント商品削除", description="ポイント交換商品を削除します")
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.describe(product_id="削除する商品のID")
    async def game_product_delete(self, interaction, product_id: str):
        products = load_game_products()
        new = [p for p in products if p.get("id") != product_id]
        if len(new) == len(products):
            return await interaction.response.send_message("商品IDが見つかりません。", ephemeral=True)
        save_game_products(new)
        await interaction.response.send_message("✅ ポイント交換商品を削除しました。", ephemeral=True)

    @app_commands.command(name="ゲームポイント商品変更", description="交換ポイント数や表示名を変更します")
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.describe(product_id="変更する商品のID", points="新しい必要ポイント数", name="新しい表示名（省略可）")
    async def game_product_edit(self, interaction, product_id: str, points: app_commands.Range[int, 1, 100000000], name: str = None):
        products = load_game_products()
        product = next((p for p in products if p.get("id") == product_id), None)
        if not product:
            return await interaction.response.send_message("商品IDが見つかりません。", ephemeral=True)
        product["points"] = int(points)
        if name:
            product["name"] = name
        save_game_products(products)
        await interaction.response.send_message("✅ ポイント交換商品を変更しました。", ephemeral=True)

    @commands.command(name="point")
    @commands.guild_only()
    @commands.has_guild_permissions(manage_guild=True)
    async def prefix_point(self, ctx, amount: int, user_id: int):
        if amount <= 0:
            return await ctx.reply("付与ポイントは1以上にしてください。")
        data = load_game_points()
        balance = change_game_balance(data, ctx.guild.id, user_id, amount)
        save_game_points(data)
        await ctx.reply(f"✅ <@{user_id}> に `{amount:,}` ポイント付与しました。残高: `{balance:,}`", allowed_mentions=NO_PING)

    @commands.command(name="unpoint")
    @commands.guild_only()
    @commands.has_guild_permissions(manage_guild=True)
    async def prefix_unpoint(self, ctx, amount: int, user_id: int):
        if amount <= 0:
            return await ctx.reply("減らすポイントは1以上にしてください。")
        data = load_game_points()
        current = get_game_balance(data, ctx.guild.id, user_id)
        if current < amount:
            return await ctx.reply(f"ポイント不足です。現在: `{current:,}`")
        balance = change_game_balance(data, ctx.guild.id, user_id, -amount)
        save_game_points(data)
        await ctx.reply(f"✅ <@{user_id}> から `{amount:,}` ポイント減らしました。残高: `{balance:,}`", allowed_mentions=NO_PING)

    @commands.command(name="help")
    @commands.guild_only()
    @commands.has_guild_permissions(manage_guild=True)
    async def prefix_admin_help(self, ctx):
        embed = discord.Embed(title="🛠️ 管理者ポイントコマンド", color=discord.Color.blurple())
        embed.description = (
            "`?point 付与数 ユーザーID` - ポイント付与\n"
            "`?unpoint 減らす数 ユーザーID` - ポイント減算\n"
            "`?setpoint 設定数 ユーザーID` - 残高を直接設定\n"
            "`?rank` - サーバー内ポイントランキング\n"
            "`?resetpoint ユーザーID` - 残高リセット\n"
            "`?help` - このヘルプ"
        )
        await ctx.reply(embed=embed)

    @commands.command(name="setpoint")
    @commands.guild_only()
    @commands.has_guild_permissions(manage_guild=True)
    async def prefix_setpoint(self, ctx, amount: int, user_id: int):
        if amount < 0:
            return await ctx.reply("0以上を指定してください。")
        data = load_game_points()
        guild = data.setdefault(str(ctx.guild.id), {})
        user = guild.setdefault(str(user_id), {"points": 0, "last_daily": None})
        user["points"] = amount
        save_game_points(data)
        await ctx.reply(f"✅ <@{user_id}> の残高を `{amount:,}` に設定しました。", allowed_mentions=NO_PING)

    @commands.command(name="resetpoint")
    @commands.guild_only()
    @commands.has_guild_permissions(manage_guild=True)
    async def prefix_resetpoint(self, ctx, user_id: int):
        data = load_game_points()
        guild = data.setdefault(str(ctx.guild.id), {})
        user = guild.setdefault(str(user_id), {"points": 0, "last_daily": None})
        user["points"] = 0
        save_game_points(data)
        await ctx.reply(f"✅ <@{user_id}> のポイントを0にしました。", allowed_mentions=NO_PING)

    @commands.command(name="rank")
    @commands.guild_only()
    async def prefix_rank(self, ctx):
        data = load_game_points().get(str(ctx.guild.id), {})
        ranked = sorted(data.items(), key=lambda item: int(item[1].get("points", 0)), reverse=True)[:10]
        lines = [f"`{i}.` <@{uid}> — **{int(entry.get('points', 0)):,} pt**" for i, (uid, entry) in enumerate(ranked, 1)]
        await ctx.reply(embed=discord.Embed(title="🏆 ポイントランキング", description="\n".join(lines) or "データがありません。", color=discord.Color.gold()), allowed_mentions=NO_PING)




async def setup(bot: commands.Bot):
    await bot.add_cog(FreeLotteryCog(bot))
    await bot.add_cog(ModerationCog(bot))
    await bot.add_cog(GameCog(bot))
