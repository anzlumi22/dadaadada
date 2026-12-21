import asyncio
import json
import os
import random
import re
import time
import uuid
import datetime

import pytz

import discord
from discord import app_commands
from discord.ext import commands


# =========================================================
# 権限チェック（ダミー）
# =========================================================

def is_allowed():
    async def predicate(interaction: discord.Interaction) -> bool:
        return True
    return app_commands.check(predicate)


# =========================================================
# 定数
# =========================================================

MEMBER_LOG_DATA_FILE = "member_log_data.json"
ROLE_PANEL_DATA_FILE = "role_panel_data.json"
ANTIRAID_DATA_FILE = "antiraid_data.json"
FIXED_MESSAGE_DATA_FILE = "fixed_message_data.json"
AUTO_REACTION_DATA_FILE = "auto_reaction_data.json"
TICKET_PANEL_DATA_FILE = "ticket_panel_data.json"
STATUS_STAFF_DATA_FILE = "status_staff_data.json"
STATUS_PANEL_DATA_FILE = "status_panel_data.json"
INVITE_CAMPAIGN_DATA_FILE = "invite_campaign_data.json"
PERIODIC_MESSAGE_DATA_FILE = "periodic_message_data.json"
MEDIATION_DATA_FILE = "mediation_data.json"
TICKET_SETTINGS_DRAFT_FILE = "ticket_settings_draft.json"
MEDIATION_LEVEL_DATA_FILE = "mediation_level_data.json"


# =========================================================
# 共通
# =========================================================

def parse_duration(value: str) -> int:
    match = re.fullmatch(
        r"\s*(\d+)\s*(m|h|d|w|minute|minutes|hour|hours|day|days|week|weeks)\s*",
        value.lower()
    )
    if not match:
        raise ValueError("例: 30m、2h、1d、1week")
    amount = int(match.group(1))
    unit = match.group(2)
    multipliers = {
        "m": 60, "minute": 60, "minutes": 60,
        "h": 3600, "hour": 3600, "hours": 3600,
        "d": 86400, "day": 86400, "days": 86400,
        "w": 604800, "week": 604800, "weeks": 604800
    }
    seconds = amount * multipliers[unit]
    if amount < 1 or seconds > 365 * 86400:
        raise ValueError("時間は1以上、1年以内にしてください。")
    return seconds


def parse_color(value: str):
    if not value:
        return None
    value = value.strip().lstrip("#")
    try:
        return discord.Color(int(value, 16))
    except ValueError:
        return None


def resolve_reaction_emoji(guild: discord.Guild, raw: str):
    if raw is None:
        return None
    raw = raw.strip()
    if not raw:
        return None
    m = re.fullmatch(r":([A-Za-z0-9_~]+):", raw)
    if m:
        name = m.group(1)
        emoji = discord.utils.get(guild.emojis, name=name)
        return emoji
    return raw


def display_emoji(guild: discord.Guild, raw: str) -> str:
    if not raw:
        return ""
    m = re.fullmatch(r":([A-Za-z0-9_~]+):", raw.strip())
    if m:
        em = discord.utils.get(guild.emojis, name=m.group(1))
        if em:
            return str(em)
    return raw


def level_role_ids(level: dict) -> list:
    """level から role_id のリストを取り出す（後方互換: role_id 単一にも対応）"""
    if not level:
        return []
    if "role_ids" in level and isinstance(level["role_ids"], list):
        return [rid for rid in level["role_ids"] if rid]
    rid = level.get("role_id")
    return [rid] if rid else []


async def respond_error(interaction, message):
    if interaction.response.is_done():
        await interaction.followup.send(message, ephemeral=True)
    else:
        await interaction.response.send_message(message, ephemeral=True)


def load_json(path):
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            try:
                return json.load(f)
            except json.JSONDecodeError:
                return {}
    return {}


def save_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)


def load_member_log_data(): return load_json(MEMBER_LOG_DATA_FILE)
def save_member_log_data(data): save_json(MEMBER_LOG_DATA_FILE, data)
def load_role_panel_data(): return load_json(ROLE_PANEL_DATA_FILE)
def save_role_panel_data(data): save_json(ROLE_PANEL_DATA_FILE, data)
def load_antiraid_data(): return load_json(ANTIRAID_DATA_FILE)
def save_antiraid_data(data): save_json(ANTIRAID_DATA_FILE, data)
def load_fixed_message_data(): return load_json(FIXED_MESSAGE_DATA_FILE)
def save_fixed_message_data(data): save_json(FIXED_MESSAGE_DATA_FILE, data)
def load_auto_reaction_data(): return load_json(AUTO_REACTION_DATA_FILE)
def save_auto_reaction_data(data): save_json(AUTO_REACTION_DATA_FILE, data)
def load_ticket_panel_data(): return load_json(TICKET_PANEL_DATA_FILE)
def save_ticket_panel_data(data): save_json(TICKET_PANEL_DATA_FILE, data)
def load_status_staff_data(): return load_json(STATUS_STAFF_DATA_FILE)
def save_status_staff_data(data): save_json(STATUS_STAFF_DATA_FILE, data)
def load_status_panel_data(): return load_json(STATUS_PANEL_DATA_FILE)
def save_status_panel_data(data): save_json(STATUS_PANEL_DATA_FILE, data)
def load_invite_campaign_data(): return load_json(INVITE_CAMPAIGN_DATA_FILE)
def save_invite_campaign_data(data): save_json(INVITE_CAMPAIGN_DATA_FILE, data)
def load_periodic_message_data(): return load_json(PERIODIC_MESSAGE_DATA_FILE)
def save_periodic_message_data(data): save_json(PERIODIC_MESSAGE_DATA_FILE, data)
def load_mediation_data(): return load_json(MEDIATION_DATA_FILE)
def save_mediation_data(data): save_json(MEDIATION_DATA_FILE, data)
def load_ticket_settings_draft(): return load_json(TICKET_SETTINGS_DRAFT_FILE)
def save_ticket_settings_draft(data): save_json(TICKET_SETTINGS_DRAFT_FILE, data)
def load_mediation_level_data(): return load_json(MEDIATION_LEVEL_DATA_FILE)
def save_mediation_level_data(data): save_json(MEDIATION_LEVEL_DATA_FILE, data)


def default_ticket_settings():
    return {
        "panel_title": "購入・お問い合わせ",
        "panel_description": "チケットを開きましたらスタッフが対応するまでお待ちください。",
        "mention_role_id": None,
        "access_role_ids": [],
        "access_user_ids": [],
        "embed_title": None,
        "embed_description": None,
        "category_id": None,
        "archive_channel_id": None,
        "types": [],
        "requirements": [],
        "max_tickets": 1,
        "delete_permission": "admin",
        "welcome_message": None,
        "mode": "multi",
        "button_label": "🎫 チケットを作成",
    }


def get_guild_draft(guild_id: int) -> dict:
    data = load_ticket_settings_draft()
    gid = str(guild_id)
    if gid not in data:
        data[gid] = default_ticket_settings()
        save_ticket_settings_draft(data)
    merged = default_ticket_settings()
    merged.update(data[gid])
    return merged


def update_guild_draft(guild_id: int, settings: dict):
    data = load_ticket_settings_draft()
    data[str(guild_id)] = settings
    save_ticket_settings_draft(data)


def format_account_age(created_at: datetime.datetime):
    jst = pytz.timezone("Asia/Tokyo")
    created_jst = created_at.astimezone(jst)
    now = datetime.datetime.now(jst)
    delta = now - created_jst
    days = delta.days
    hours = delta.seconds // 3600
    minutes = (delta.seconds % 3600) // 60
    created_str = created_jst.strftime("%Y-%m-%d %H:%M:%S JST")
    elapsed_str = f"{days}日 {hours:02d}時間 {minutes:02d}分"
    return created_str, elapsed_str


# =========================================================
# COMPONENTS V2 パネル共通ビルダー（Container 方式）
#   枠線 + 左端アクセントカラー + 仕切り線の中に、
#   タイトル/説明 → 仕切り線 → ボタン → 仕切り線 → 開発者表記 をまとめます。
#   ※ discord.py 2.6 以降が必要です（pip install -U "discord.py>=2.6"）
#   ※ Components V2 のメッセージには content / embed を同時に付けられません
# =========================================================

if not hasattr(discord.ui, "LayoutView"):
    raise RuntimeError(
        "Components V2（LayoutView / Container）を使うには discord.py 2.6 以上が必要です。\n"
        "pip install -U \"discord.py>=2.6\" でアップデートしてください。"
    )

# パネル最下部に表示する開発者表記（不要なら空文字にしてください）
PANEL_DEV_TEXT = "Dev.@_4xl1"

# Components V2 は 1 メッセージ内の TextDisplay 合計が 4000 文字まで
PANEL_TEXT_LIMIT = 3900

# パネル内のメンション表記で通知が飛ばないようにする（Embed と同じ挙動）
NO_PING = discord.AllowedMentions.none()
# チケットなど、メンションで呼び出したいメッセージ用
PING_USERS_ROLES = discord.AllowedMentions(users=True, roles=True, everyone=False)


def upper_title(text) -> str:
    """英字を大文字にする（<@123> や <:emoji:123> のような <...> の中身は壊さない）"""
    parts = re.split(r"(<[^>\n]*>)", str(text or ""))
    return "".join(
        p if (len(p) > 1 and p.startswith("<") and p.endswith(">")) else p.upper()
        for p in parts
    )


def _clip(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: max(0, limit - 1)] + "…"


def clone_button(item: discord.ui.Button) -> discord.ui.Button:
    """既存ボタンを複製する（コールバックはそのまま引き継ぐ）。パネルを作り直す用途向け。"""
    new_button = discord.ui.Button(
        style=item.style,
        label=item.label,
        emoji=item.emoji,
        custom_id=item.custom_id,
        disabled=item.disabled,
    )
    new_button.callback = item.callback
    return new_button


def _pack_action_rows(items) -> list:
    """ボタンは 1 行に最大 5 個、セレクトなどは 1 行に 1 個で ActionRow に詰める"""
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


def resolve_ticket_emoji(guild: discord.Guild, raw: str, bot=None):
    """SelectOption / reaction 用に絵文字を解決する（:222:, <:name:id>, Unicode 対応）"""
    if not raw:
        return None
    raw = str(raw).strip()
    if not raw:
        return None
    m = re.fullmatch(r":([A-Za-z0-9_~]+):", raw)
    if m:
        name = m.group(1)
        em = discord.utils.get(guild.emojis, name=name) if guild else None
        if em is None and bot is not None:
            em = discord.utils.get(bot.emojis, name=name)
        return em
    m2 = re.fullmatch(r"<(a?):([A-Za-z0-9_~]+):(\d+)>", raw)
    if m2:
        try:
            return discord.PartialEmoji.from_str(raw)
        except Exception:
            return None
    return raw


def display_ticket_emoji(guild: discord.Guild, raw: str, bot=None) -> str:
    """テキスト表示用に絵文字文字列を解決する（:222: -> <:222:id>）"""
    if not raw:
        return ""
    raw = str(raw).strip()
    if not raw:
        return ""
    m = re.fullmatch(r":([A-Za-z0-9_~]+):", raw)
    if m:
        name = m.group(1)
        em = discord.utils.get(guild.emojis, name=name) if guild else None
        if em is None and bot is not None:
            em = discord.utils.get(bot.emojis, name=name)
        if em:
            return str(em)
    return raw


def build_panel_layout(
    title,
    description=None,
    *,
    color=None,
    fields=None,
    view=None,
    items=None,
    sections=None,
    footer=None,
    mention=None,
    timeout=None,
    container_blocks=None,
    include_dev_footer=True,
):
    """
    パネルを Components V2 の Container で組み立てて LayoutView を返す。

        ┃ # **TITLE**           ← 太字の大文字タイトル
        ┃ 説明文 / フィールド
        ┃ ─────────────        ← 仕切り線
        ┃ [ボタン] [ボタン]      ← view.children / items をそのまま収める
        ┃ ─────────────        ← 仕切り線
        ┃ -# フッター | Dev.@_4xl1

    view    : 従来の discord.ui.View（ボタン/セレクトのコールバックをそのまま使う）
    items   : view を使わず Item を直接渡す場合
    sections: [(text, items), ...] セクションごとに仕切り線で区切って並べる場合
    fields  : [(名前, 値), ...]  従来の embed.add_field 相当
    mention : Container の外（上）に出すメンション行（チケット作成時の呼び出し用）
    """
    foot_parts = []
    if footer:
        foot_parts.append(str(footer))
    if include_dev_footer and PANEL_DEV_TEXT and PANEL_DEV_TEXT not in (footer or ""):
        foot_parts.append(PANEL_DEV_TEXT)
    foot_text = "\n".join(f"-# {line}" for line in " | ".join(foot_parts).splitlines())

    container = discord.ui.Container(accent_colour=color)

    if container_blocks is not None:
        for block in container_blocks:
            container.add_item(block)
        custom_items = list(items or [])
        if view is not None:
            custom_items.extend(list(view.children))
            for item in list(view.children):
                view.remove_item(item)
        custom_rows = _pack_action_rows(custom_items)
        if custom_rows:
            container.add_item(discord.ui.Separator())
            for row in custom_rows:
                container.add_item(row)
        if foot_text:
            container.add_item(discord.ui.Separator())
            container.add_item(discord.ui.TextDisplay(foot_text))
        layout = discord.ui.LayoutView(timeout=timeout)
        if mention:
            layout.add_item(discord.ui.TextDisplay(mention))
        layout.add_item(container)
        return layout

    if sections is not None:
        budget = max(200, PANEL_TEXT_LIMIT - len(foot_text) - len(mention or ""))
        used = 0
        for idx, (sec_text, sec_items) in enumerate(sections):
            if idx > 0:
                container.add_item(discord.ui.Separator())
            remaining = max(50, budget - used)
            clipped_sec = _clip(str(sec_text or "\u200b"), remaining) or "\u200b"
            used += len(clipped_sec)
            container.add_item(discord.ui.TextDisplay(clipped_sec))
            sec_rows = _pack_action_rows(sec_items or [])
            for row in sec_rows:
                container.add_item(row)
        if foot_text:
            container.add_item(discord.ui.Separator())
            container.add_item(discord.ui.TextDisplay(foot_text))
        layout = discord.ui.LayoutView(timeout=timeout)
        if mention:
            layout.add_item(discord.ui.TextDisplay(mention))
        layout.add_item(container)
        return layout

    head = f"# **{upper_title(str(title).strip())}**" if title else ""
    blocks = []
    if description:
        blocks.append(str(description))
    for name, value in (fields or []):
        blocks.append(f"**{name}**\n{value}" if name else str(value))
    body = "\n\n".join(blocks)
    text = head + (("\n" if head else "") + body if body else "")

    budget = PANEL_TEXT_LIMIT - len(foot_text) - len(mention or "")
    text = _clip(text, max(200, budget)) or "\u200b"

    if view is not None:
        items = list(view.children)
        for item in items:
            view.remove_item(item)
    rows = _pack_action_rows(items or [])

    container.add_item(discord.ui.TextDisplay(text))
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
    return layout


async def edit_panel_message(message: discord.Message, layout: discord.ui.LayoutView):
    """パネルを Components V2 の内容に更新する（旧 Embed 形式のメッセージも置き換える）"""
    try:
        await message.edit(view=layout, allowed_mentions=NO_PING)
    except discord.HTTPException as e:
        if e.status != 400:
            raise
        await message.edit(content=None, embed=None, view=layout, allowed_mentions=NO_PING)


def build_verify_layout(title, description, role, guild_id, view):
    return build_panel_layout(
        title,
        f"{description}\n\n認証後 {role.mention} が付与されます",
        color=discord.Color.blurple(),
        view=view,
        footer=str(guild_id),
    )


def build_ticket_panel_layout(title, description, requirements, max_tickets, view, *, types=None, guild=None, cog=None, panel_id=None):
    if types:
        bot = cog.bot if cog else None
        sections = []
        for t in types:
            t_emoji = display_ticket_emoji(guild, t.get("emoji", ""), bot=bot)
            t_name = t.get("name", "無題")
            header = f"## {t_emoji} **{t_name}**" if t_emoji else f"## **{t_name}**"
            parts = [header]
            t_desc = (t.get("description") or "").strip()
            if t_desc:
                quoted = "\n".join(f"> {line}" if line.strip() else ">" for line in t_desc.splitlines())
                parts.append(quoted)
            t_note = (t.get("note") or "").strip()
            if t_note:
                parts.append(t_note)
            sec_text = "\n\n".join(parts)
            sec_items = []
            if cog and panel_id:
                sec_items.append(TicketTypeSelectMenu(cog, panel_id, t, guild=guild))
            sections.append((sec_text, sec_items))
        return build_panel_layout(
            None,
            None,
            color=discord.Color.blurple(),
            sections=sections,
            footer=f"1人につき最大 {max_tickets} 件まで",
            timeout=None,
        )

    req_lines = [
        f"{i}. **{r.get('name', '無題')}**"
        for i, r in enumerate(requirements or [], start=1)
    ]
    return build_panel_layout(
        title or "購入・お問い合わせ",
        description or "チケットを開きましたらスタッフが対応するまでお待ちください。",
        color=discord.Color.blurple(),
        fields=[("要件一覧", "\n".join(req_lines))] if req_lines else None,
        view=view,
        footer=f"1人につき最大 {max_tickets} 件まで",
    )


# =========================================================
# チケット設定 表示ヘルパー
# =========================================================

def _format_assignees(role_ids: list, user_ids: list) -> str:
    mentions = [f"<@&{rid}>" for rid in (role_ids or [])] + [f"<@{uid}>" for uid in (user_ids or [])]
    return " ".join(mentions) if mentions else "未設定"


def build_ticket_settings_embed(panel: dict, guild: discord.Guild = None, bot=None) -> discord.Embed:
    types = panel.get("types") or []

    if types:
        type_lines = []
        for idx, t in enumerate(types, start=1):
            t_emoji = display_ticket_emoji(guild, t.get("emoji", ""), bot=bot)
            t_name = t.get("name", "無題")
            t_assign = _format_assignees(t.get("role_ids"), t.get("user_ids"))
            header = f"**{idx}. {t_emoji + ' ' if t_emoji else ''}{t_name}** (担当: {t_assign})"
            t_desc = (t.get("description") or "").strip()
            if t_desc:
                preview = t_desc.splitlines()[0][:40]
                header += f"\n　└ 説明: {preview}{'…' if len(t_desc) > 40 or chr(10) in t_desc else ''}"
            reqs = t.get("requirements") or []
            if reqs:
                for r_idx, r in enumerate(reqs, start=1):
                    r_emoji = display_ticket_emoji(guild, r.get("emoji", ""), bot=bot)
                    r_name = r.get("name", "無題")
                    r_assign = _format_assignees(r.get("role_ids"), r.get("user_ids"))
                    assign_note = f" (担当: {r_assign})" if (r.get("role_ids") or r.get("user_ids")) else ""
                    header += f"\n　・{r_idx}) {r_emoji + ' ' if r_emoji else ''}{r_name}{assign_note}"
            else:
                header += "\n　・（要件なし）"
            type_lines.append(header)
        types_value = "\n".join(type_lines)
    else:
        types_value = "なし（「パネル設定」から種類を追加してください）"

    if len(types_value) > 1024:
        types_value = types_value[:1021] + "..."

    mention_role_id = panel.get("mention_role_id")
    default_roles = list(panel.get("access_role_ids") or [])
    if mention_role_id and mention_role_id not in default_roles:
        default_roles.insert(0, mention_role_id)
    default_users = list(panel.get("access_user_ids") or [])
    default_assign_text = _format_assignees(default_roles, default_users)
    embed_desc = panel.get("embed_description") or "未設定"

    embed = discord.Embed(
        title="チケット設定",
        description=(
            f"**チケット作成後の埋め込みタイトル**\n自動（作成した種類 - 要件を表示）\n\n"
            f"**チケット作成後の埋め込み説明**\n{embed_desc}\n\n"
            f"**全体デフォルト担当（ロール / メンバー）**\n{default_assign_text}\n\n"
            f"**種類・要件一覧**\n{types_value}\n\n"
            f"下のドロップダウン（検索可）からチケット作成するカテゴリーを設定できます。\n"
            f"下のドロップダウン（検索可）からチケットを削除したときのスクリプトなどを送信されるチャンネルを設定できます。"
        ),
        color=discord.Color.blurple()
    )

    category_id = panel.get("category_id")
    embed.add_field(
        name="チケット作成するカテゴリー",
        value=f"<#{category_id}>" if category_id else "設定なし",
        inline=False
    )
    archive_id = panel.get("archive_channel_id")
    embed.add_field(
        name="チケットを削除したときのスクリプトなどを送信されるチャンネル",
        value=f"<#{archive_id}>" if archive_id else "設定なし",
        inline=False
    )
    panel_message_id = panel.get("panel_message_id")
    panel_channel_id = panel.get("panel_channel_id")
    if panel_message_id and panel_channel_id:
        embed.add_field(
            name="作成済みパネル",
            value=f"<#{panel_channel_id}> (message: {panel_message_id})",
            inline=False
        )
    return embed


# =========================================================
# 仲介レベル設定 表示ヘルパー
# =========================================================

def default_mediation_levels():
    return []


def get_guild_mediation_levels(guild_id: int) -> list:
    data = load_mediation_level_data()
    gid = str(guild_id)
    if gid not in data:
        data[gid] = {"levels": default_mediation_levels()}
        save_mediation_level_data(data)
    return data[gid].get("levels", [])


def set_guild_mediation_levels(guild_id: int, levels: list):
    data = load_mediation_level_data()
    gid = str(guild_id)
    if gid not in data:
        data[gid] = {}
    data[gid]["levels"] = levels
    save_mediation_level_data(data)


def build_mediation_levels_embed(guild: discord.Guild) -> discord.Embed:
    levels = get_guild_mediation_levels(guild.id)
    embed = discord.Embed(
        title="仲介レベル詳細",
        description=(
            f"サーバー名: {guild.id}\n"
            f"下の設定ボタンから仲介レベルの設定をできます。"
        ),
        color=discord.Color.blurple()
    )
    if levels:
        lines = []
        for i, lv in enumerate(levels, start=1):
            role_ids = level_role_ids(lv)
            roles_text_list = []
            for rid in role_ids:
                role = guild.get_role(rid) if rid else None
                roles_text_list.append(role.mention if role else "未設定")
            roles_text = "\n".join(roles_text_list) if roles_text_list else "未設定"
            lines.append(
                f"{i}. {lv.get('name', '無題')}\n"
                f"　{display_emoji(guild, lv.get('emoji', '📝'))}\n"
                f"　{lv.get('description') or '説明なし'}\n"
                f"スタッフロール\n"
                f"{roles_text}"
            )
        value = "\n".join(lines)
        if len(value) > 1024:
            value = value[:1021] + "..."
        embed.add_field(name="**仲介レベルリスト**", value=value, inline=False)
    else:
        embed.add_field(name="**仲介レベルリスト**", value="まだ設定されていません。", inline=False)
    return embed


# =========================================================
# NUKE
# =========================================================

class ConfirmNukeView(discord.ui.View):
    def __init__(self, channel):
        super().__init__(timeout=60)
        self.channel = channel

    @discord.ui.button(label="チャンネルを再作成", style=discord.ButtonStyle.danger)
    async def confirm(self, interaction, button):
        if not interaction.user.guild_permissions.manage_channels:
            await interaction.response.send_message("チャンネル管理権限が必要です。", ephemeral=True)
            return
        if interaction.channel_id != self.channel.id:
            await interaction.response.send_message("実行対象のチャンネルが異なります。", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        old_channel = self.channel
        try:
            new_channel = await old_channel.clone(reason=f"Nuke requested by {interaction.user}")
            await new_channel.edit(category=old_channel.category, position=old_channel.position)
            await old_channel.delete(reason=f"Nuke requested by {interaction.user}")
            await new_channel.send("**nukeが完了しました。**")
        except discord.Forbidden:
            await interaction.followup.send("Botにチャンネル管理権限がありません。", ephemeral=True)
        except discord.HTTPException as error:
            await interaction.followup.send(f"再作成に失敗しました: {error}", ephemeral=True)
        self.stop()

    @discord.ui.button(label="キャンセル", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction, button):
        await interaction.response.edit_message(content="キャンセルしました。", view=None)
        self.stop()


# =========================================================
# GIVEAWAY
# =========================================================

class GiveawayPrizeSelect(discord.ui.Select):
    def __init__(self, giveaway, mode):
        self.giveaway = giveaway
        self.mode = mode
        options = [
            discord.SelectOption(
                label=str(item["name"])[:100],
                description=f"当選枠 {item['winners']}人 / 参加 {len(item['participants'])}人",
                value=str(item["id"]),
            )
            for item in giveaway.prizes[:25]
        ]
        super().__init__(
            placeholder="参加する商品を選択" if mode == "join" else "参加を取り消す商品を選択",
            min_values=1,
            max_values=max(1, len(options)),
            options=options,
            custom_id=f"gw_{mode}_select_{giveaway.giveaway_id}",
        )

    async def callback(self, interaction):
        if self.giveaway.ended or self.giveaway.cancelled:
            return await interaction.response.send_message("この配布は終了しています。", ephemeral=True)
        uid = str(interaction.user.id)
        has_bonus = bool(
            self.giveaway.bonus_role_id
            and isinstance(interaction.user, discord.Member)
            and any(r.id == self.giveaway.bonus_role_id for r in interaction.user.roles)
        )
        weight = self.giveaway.bonus_multiplier if has_bonus else 1
        changed = []
        for prize_id in self.values:
            item = next((x for x in self.giveaway.prizes if str(x["id"]) == prize_id), None)
            if not item:
                continue
            if self.mode == "join":
                item["participants"][uid] = weight
                changed.append(item["name"])
            else:
                item["participants"].pop(uid, None)
                changed.append(item["name"])
        await interaction.response.send_message(
            ("参加登録しました: " if self.mode == "join" else "参加を取り消しました: ")
            + "、".join(changed),
            ephemeral=True,
        )
        await self.giveaway.refresh()


class GiveawayActionView(discord.ui.View):
    def __init__(self, giveaway, mode):
        super().__init__(timeout=120)
        self.add_item(GiveawayPrizeSelect(giveaway, mode))


class GiveawayView(discord.ui.View):
    def __init__(self, cog, giveaway_id, prizes, end_time, host_id, title="BREAK TOKYO｜配布企画", bonus_role_id=None, bonus_multiplier=1):
        super().__init__(timeout=None)
        self.cog = cog
        self.giveaway_id = str(giveaway_id)
        self.prizes = [
            {
                "id": str(item.get("id") or uuid.uuid4().hex[:8]),
                "name": str(item["name"]),
                "winners": max(1, int(item.get("winners", 1))),
                "participants": dict(item.get("participants", {})),
            }
            for item in prizes
        ]
        self.end_time = int(end_time)
        self.host_id = int(host_id)
        self.title = str(title or "BREAK TOKYO｜配布企画").strip()[:200]
        self.bonus_role_id = int(bonus_role_id) if bonus_role_id else None
        self.bonus_multiplier = max(1, int(bonus_multiplier))
        self.started = True
        self.ended = False
        self.cancelled = False
        self.message = None
        self.winners = {}
        self.join_button.custom_id = f"gw_join_{self.giveaway_id}"
        self.cancel_button.custom_id = f"gw_cancel_{self.giveaway_id}"
        self.status_button.custom_id = f"gw_status_{self.giveaway_id}"

    @property
    def participants(self):
        ids = set()
        for item in self.prizes:
            ids.update(int(uid) for uid in item["participants"])
        return ids

    @property
    def prize(self):
        return "、".join(item["name"] for item in self.prizes)

    @property
    def winner_count(self):
        return sum(item["winners"] for item in self.prizes)

    def _state(self):
        return "中止" if self.cancelled else ("終了" if self.ended else "開催中")

    def make_layout(self):
        state = self._state()
        end_text = f"<t:{self.end_time}:F> (<t:{self.end_time}:R>)"
        condition = (
            f"<@&{self.bonus_role_id}> は当選確率 ×{self.bonus_multiplier}"
            if self.bonus_role_id else "なし"
        )
        lines = [
            f"# 🎁 {self.title}",
            f"**{state}** ｜ 終了 {end_text}",
            "**参加方式:** 商品を複数選択可能",
            f"**条件:** {condition}",
            f"**主催:** <@{self.host_id}>",
        ]
        for i, item in enumerate(self.prizes, 1):
            lines.append(
                f"**{i}. {item['name']}**　当選枠 {item['winners']}人｜参加 {len(item['participants'])}人"
            )
        lines.append("-# 参加無料・各商品1人1口。ロール特典は抽選ウェイトに反映されます。")
        return build_panel_layout(
            None,
            color=discord.Color.gold() if not self.ended else discord.Color.dark_grey(),
            container_blocks=[discord.ui.TextDisplay("\n".join(lines))],
            items=[
                clone_button(self.join_button),
                clone_button(self.cancel_button),
                clone_button(self.status_button),
            ],
            include_dev_footer=False,
        )

    async def refresh(self):
        if self.message:
            try:
                await edit_panel_message(self.message, self.make_layout())
            except discord.HTTPException:
                pass

    def draw_winners(self):
        result = {}
        for item in self.prizes:
            pool = [(int(uid), max(1, int(weight))) for uid, weight in item["participants"].items()]
            chosen = []
            pool = pool[:]
            while pool and len(chosen) < item["winners"]:
                ids = [x[0] for x in pool]
                weights = [x[1] for x in pool]
                selected = random.choices(ids, weights=weights, k=1)[0]
                chosen.append(selected)
                pool = [x for x in pool if x[0] != selected]
            result[item["id"]] = chosen
        self.winners = result
        return result

    def make_result_layout(self):
        """抽選結果だけを共通ビルダーのComponents V2 Containerで表示する。"""
        winner_ids = []
        prize_lines = []
        for item in self.prizes:
            chosen = self.winners.get(item["id"], [])
            for user_id in chosen:
                if user_id not in winner_ids:
                    winner_ids.append(user_id)
            winners_text = ", ".join(f"<@{user_id}>" for user_id in chosen) if chosen else "当選者なし"
            prize_lines.append(f"**{item['name']}** : {winners_text}")

        winner_text = "、".join(f"**<@{uid}>**" for uid in winner_ids) if winner_ids else "当選者なし"
        result_blocks = [
            discord.ui.TextDisplay("# 🎉GIVEAWAY END🎉"),
            discord.ui.Separator(),
            discord.ui.TextDisplay(f"# **当選者発表**\n{winner_text} が当選しました。"),
            discord.ui.Separator(),
            discord.ui.TextDisplay("## **景品**\n" + "\n".join(prize_lines)),
            discord.ui.Separator(),
            discord.ui.TextDisplay("**Developer @e1lx2**"),
        ]
        return build_panel_layout(
            None,
            color=discord.Color.gold(),
            container_blocks=result_blocks,
            include_dev_footer=False,
        )

    async def send_result(self, channel):
        layout = self.make_result_layout()
        await channel.send(
            view=layout,
            reference=self.message,
            mention_author=False,
            allowed_mentions=discord.AllowedMentions(users=True, roles=False, everyone=False),
        )

    @discord.ui.button(label="🎉 参加する", style=discord.ButtonStyle.success, custom_id="gw_join_default")
    async def join_button(self, interaction, button):
        if self.ended or self.cancelled:
            return await interaction.response.send_message("この配布は終了しています。", ephemeral=True)
        await interaction.response.send_message(
            "参加する商品を選択してください。",
            view=GiveawayActionView(self, "join"),
            ephemeral=True,
        )

    @discord.ui.button(label="参加取り消し", style=discord.ButtonStyle.secondary, custom_id="gw_cancel_default")
    async def cancel_button(self, interaction, button):
        if self.ended or self.cancelled:
            return await interaction.response.send_message("この配布は終了しています。", ephemeral=True)
        await interaction.response.send_message(
            "参加を取り消す商品を選択してください。",
            view=GiveawayActionView(self, "cancel"),
            ephemeral=True,
        )

    @discord.ui.button(label="参加状況", style=discord.ButtonStyle.primary, custom_id="gw_status_default")
    async def status_button(self, interaction, button):
        sections = ["# 📋 参加状況"]
        for i, item in enumerate(self.prizes, 1):
            participant_ids = sorted(int(uid) for uid in item["participants"])
            mentions = [f"<@{uid}>" for uid in participant_ids]
            participant_text = ", ".join(mentions) if mentions else "参加者はいません。"
            sections.append(
                f"\n## {i}. {item['name']}\n"
                f"参加者: {len(participant_ids)}人 / 当選枠: {item['winners']}人\n"
                f"{participant_text}"
            )
        status_text = "\n".join(sections)
        if len(status_text) > 3900:
            status_text = status_text[:3800].rsplit(",", 1)[0] + "\n…参加者が多いため一部省略しました。"
        layout = build_panel_layout(
            None,
            color=discord.Color.blurple(),
            container_blocks=[discord.ui.TextDisplay(status_text)],
            include_dev_footer=False,
        )
        await interaction.response.send_message(view=layout, ephemeral=True)



class StopGiveawayView(discord.ui.View):
    def __init__(self, cog, options):
        super().__init__(timeout=60)
        self.cog = cog
        self.select.options = options

    @discord.ui.select(placeholder="終了する配布を選択", custom_id="giveaway_stop_select")
    async def select(self, interaction, select):
        message_id = int(select.values[0])
        view = self.cog.active_giveaways.get(message_id)
        if not view:
            await interaction.response.edit_message(content="配布が見つかりません。既に終了している可能性があります。", view=None)
            return
        if interaction.guild_id != view.message.guild.id:
            await interaction.response.edit_message(content="このサーバーの配布ではありません。", view=None)
            return
        view.ended = True
        view.stop()
        await view.refresh()
        view.draw_winners()
        try:
            await view.send_result(view.message.channel)
        except discord.HTTPException:
            pass
        self.cog.active_giveaways.pop(message_id, None)
        self.cog.ended_giveaways[message_id] = view
        await interaction.response.edit_message(content=f"配布「{view.prize}」を終了しました。", view=None)


class RedrawGiveawayView(discord.ui.View):
    def __init__(self, cog, options):
        super().__init__(timeout=60)
        self.cog = cog
        self.select.options = options

    @discord.ui.select(placeholder="再抽選する配布を選択", custom_id="giveaway_redraw_select")
    async def select(self, interaction, select):
        message_id = int(select.values[0])
        view = self.cog.ended_giveaways.get(message_id)
        if not view:
            await interaction.response.edit_message(content="配布が見つかりません。", view=None)
            return
        if interaction.guild_id != view.message.guild.id:
            await interaction.response.edit_message(content="このサーバーの配布ではありません。", view=None)
            return
        if not view.participants:
            await interaction.response.edit_message(content="参加者がいないため、再抽選できません。", view=None)
            return
        view.draw_winners()
        try:
            await view.send_result(view.message.channel)
        except discord.HTTPException:
            pass
        await interaction.response.edit_message(content=f"配布「{view.prize}」の再抽選を実行しました。", view=None)


# =========================================================
# VERIFY
# =========================================================

def build_verify_embed(title: str, description: str, role: discord.Role, guild_id: int):
    return discord.Embed(
        title=title,
        description=(
            f"{description}\n\n"
            f"認証後 {role.mention} が付与されます\n"
            f"**{guild_id} | Dev.@_4xl1**"
        ),
        color=discord.Color.blurple()
    )


class VerifyMathModal(discord.ui.Modal):
    def __init__(self, cog, role, answer):
        super().__init__(title="計算認証")
        self.cog = cog
        self.role = role
        self.answer = answer
        self.answer_input = discord.ui.TextInput(label="答えを入力してください", placeholder="半角数字で入力", max_length=10, required=True)
        self.add_item(self.answer_input)

    async def on_submit(self, interaction):
        if self.answer_input.value.strip() != str(self.answer):
            await interaction.response.send_message("❌ 答えが違います。もう一度お試しください。", ephemeral=True)
            return
        try:
            await interaction.user.add_roles(self.role, reason="Verify (math)")
        except discord.Forbidden:
            await interaction.response.send_message("ロールを付与できません。Botの権限を確認してください。", ephemeral=True)
            return
        except discord.HTTPException:
            await interaction.response.send_message("ロールの付与に失敗しました。", ephemeral=True)
            return
        await interaction.response.send_message("✅ 認証が完了しました！", ephemeral=True)


class VerifyView(discord.ui.View):
    def __init__(self, cog, role, verify_type):
        super().__init__(timeout=None)
        self.cog = cog
        self.role = role
        self.verify_type = verify_type
        self.verify_button.custom_id = f"verify_{role.id}_{verify_type}"
        self.verify_button.label = "認証 ✅"

    @discord.ui.button(label="認証 ✅", style=discord.ButtonStyle.success, custom_id="verify_default")
    async def verify_button(self, interaction, button):
        if self.verify_type == "button":
            try:
                await interaction.user.add_roles(self.role, reason="Verify (button)")
            except discord.Forbidden:
                await interaction.response.send_message("ロールを付与できません。Botの権限を確認してください。", ephemeral=True)
                return
            except discord.HTTPException:
                await interaction.response.send_message("ロールの付与に失敗しました。", ephemeral=True)
                return
            await interaction.response.send_message("✅ 認証が完了しました！", ephemeral=True)
        elif self.verify_type == "math":
            a = random.randint(1, 20)
            b = random.randint(1, 20)
            answer = a + b
            modal = VerifyMathModal(self.cog, self.role, answer)
            modal.title = f"計算認証: {a} + {b} = ?"
            await interaction.response.send_modal(modal)


class VerifyRoleSelectView(discord.ui.View):
    def __init__(self, cog, verify_type, title, description):
        super().__init__(timeout=120)
        self.cog = cog
        self.verify_type = verify_type
        self.title = title
        self.description = description
        self.role_select.options = []

    @discord.ui.select(placeholder="認証後に付与するロールを選択", custom_id="verify_role_select")
    async def role_select(self, interaction, select):
        role = interaction.guild.get_role(int(select.values[0]))
        if not role:
            await interaction.response.edit_message(content="ロールが見つかりません。", view=None)
            return
        view = VerifyView(self.cog, role, self.verify_type)
        layout = build_verify_layout(self.title, self.description, role, interaction.guild_id, view)
        await interaction.channel.send(view=layout, allowed_mentions=NO_PING)
        await interaction.response.edit_message(content=f"✅ 認証パネルを作成しました（ロール: {role.mention}）", view=None)


# =========================================================
# TICKET (旧・対話式セットアップ / 互換維持)
# =========================================================

class TicketSetupModeView(discord.ui.View):
    def __init__(self, cog, user_id):
        super().__init__(timeout=300)
        self.cog = cog
        self.user_id = user_id

    async def interaction_check(self, interaction):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("このセットアップは実行者本人のみ操作できます。", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="1ボタン式（シンプル）", style=discord.ButtonStyle.primary, emoji="🎫")
    async def simple_mode(self, interaction, button):
        view = TicketSetupSimpleView(self.cog, self.user_id)
        await interaction.response.edit_message(
            content=(
                "**1ボタン式**を選択しました。\n"
                "以下の項目を設定してください。\n"
                "（ボタン名・カテゴリー・メンションロールは必須です）"
            ),
            view=view
        )

    @discord.ui.button(label="複数項目から選ぶ式", style=discord.ButtonStyle.success, emoji="📋")
    async def multi_mode(self, interaction, button):
        view = TicketSetupMultiView(self.cog, self.user_id)
        await interaction.response.edit_message(
            content=(
                "**複数項目から選ぶ式**を選択しました。\n"
                "チケットパネルの下に要件を表示し、ユーザーが選択できるようにします。\n"
                "まずは基本設定を行います。"
            ),
            view=view
        )


class TicketSetupSimpleView(discord.ui.View):
    def __init__(self, cog, user_id):
        super().__init__(timeout=600)
        self.cog = cog
        self.user_id = user_id
        self.settings = {
            "mode": "simple",
            "button_label": "🎫 チケットを作成",
            "max_tickets": 1,
            "mention_role_id": None,
            "category_id": None,
            "delete_permission": "admin",
            "panel_title": "購入・お問い合わせ",
            "panel_description": "チケットを開きましたらスタッフが対応するまでお待ちください。",
            "embed_title": None,
            "embed_description": None,
            "welcome_message": None,
            "archive_channel_id": None,
            "requirements": [{"name": "その他", "description": "", "emoji": "📝", "placeholder": "チケットの種類を選択してください"}],
        }

    async def interaction_check(self, interaction):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("このセットアップは実行者本人のみ操作できます。", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="ボタン名を設定", style=discord.ButtonStyle.secondary, emoji="✏️")
    async def set_button_label(self, interaction, button):
        await interaction.response.send_modal(TicketSetupTextModal(self, "button_label", "ボタン名", "チケット作成ボタンの名前"))

    @discord.ui.button(label="カテゴリーを設定", style=discord.ButtonStyle.secondary, emoji="📁")
    async def set_category(self, interaction, button):
        categories = interaction.guild.categories[:25]
        if not categories:
            await interaction.response.send_message("カテゴリーがありません。", ephemeral=True)
            return
        options = [discord.SelectOption(label=c.name[:100], value=str(c.id)) for c in categories]
        await interaction.response.edit_message(content="チケットを作成するカテゴリーを選択してください。", view=TicketSetupObjectSelectView(self, "category_id", options))

    @discord.ui.button(label="メンションロールを設定", style=discord.ButtonStyle.secondary, emoji="🔔")
    async def set_mention_role(self, interaction, button):
        roles = [r for r in interaction.guild.roles if not r.is_default() and not r.managed][:25]
        if not roles:
            await interaction.response.send_message("ロールがありません。", ephemeral=True)
            return
        options = [discord.SelectOption(label=r.name[:100], value=str(r.id)) for r in roles]
        await interaction.response.edit_message(content="チケット作成時にメンションするロールを選択してください。", view=TicketSetupObjectSelectView(self, "mention_role_id", options))

    @discord.ui.button(label="最大チケット数を設定", style=discord.ButtonStyle.secondary, emoji="🔢")
    async def set_max_tickets(self, interaction, button):
        await interaction.response.send_modal(TicketSetupTextModal(self, "max_tickets", "最大チケット数", "1〜10の数字"))

    @discord.ui.button(label="削除権限を設定", style=discord.ButtonStyle.secondary, emoji="🔒")
    async def set_delete_permission(self, interaction, button):
        options = [discord.SelectOption(label="管理者のみ", value="admin"), discord.SelectOption(label="全員", value="everyone")]
        await interaction.response.edit_message(content="チケット削除権限を選択してください。", view=TicketSetupObjectSelectView(self, "delete_permission", options))

    @discord.ui.button(label="パネルタイトル/説明を設定", style=discord.ButtonStyle.secondary, emoji="📝")
    async def set_panel_text(self, interaction, button):
        await interaction.response.send_modal(TicketSetupPanelTextModal(self))

    @discord.ui.button(label="埋め込み設定", style=discord.ButtonStyle.secondary, emoji="🖼️")
    async def set_embed(self, interaction, button):
        await interaction.response.send_modal(TicketSetupEmbedModal(self))

    @discord.ui.button(label="ウェルカムメッセージ", style=discord.ButtonStyle.secondary, emoji="👋")
    async def set_welcome(self, interaction, button):
        await interaction.response.send_modal(TicketSetupTextModal(self, "welcome_message", "ウェルカムメッセージ", "チケット作成後のメッセージ"))

    @discord.ui.button(label="アーカイブチャンネル", style=discord.ButtonStyle.secondary, emoji="📦")
    async def set_archive(self, interaction, button):
        channels = interaction.guild.text_channels[:25]
        if not channels:
            await interaction.response.send_message("テキストチャンネルがありません。", ephemeral=True)
            return
        options = [discord.SelectOption(label=c.name[:100], value=str(c.id)) for c in channels]
        await interaction.response.edit_message(content="アーカイブ（削除ログ）チャンネルを選択してください。", view=TicketSetupObjectSelectView(self, "archive_channel_id", options))

    @discord.ui.button(label="✅ パネルを作成", style=discord.ButtonStyle.success, emoji="✅")
    async def create_panel(self, interaction, button):
        s = self.settings
        if not s["category_id"]:
            await interaction.response.send_message("カテゴリーを設定してください。", ephemeral=True)
            return
        if not s["mention_role_id"]:
            await interaction.response.send_message("メンションロールを設定してください。", ephemeral=True)
            return

        panel_id = uuid.uuid4().hex[:10]
        self.cog.ticket_panels[panel_id] = {
            "id": panel_id,
            "creator_id": interaction.user.id,
            "mode": "simple",
            "button_label": s["button_label"],
            "max_tickets": s["max_tickets"],
            "mention_role_id": s["mention_role_id"],
            "embed_title": s["embed_title"],
            "embed_description": s["embed_description"],
            "welcome_message": s["welcome_message"],
            "delete_permission": s["delete_permission"],
            "category_id": s["category_id"],
            "archive_channel_id": s["archive_channel_id"],
            "channel_id": interaction.channel.id,
            "message_id": None,
            "panel_title": s["panel_title"],
            "panel_description": s["panel_description"],
            "requirements": s["requirements"],
            "access_role_ids": [],
            "access_user_ids": [],
        }

        view = TicketPanelView(self.cog, panel_id)
        layout = build_ticket_panel_layout(
            s["panel_title"], s["panel_description"], s["requirements"], s["max_tickets"], view
        )
        await interaction.response.send_message("チケットパネルを作成しました。", ephemeral=True)
        message = await interaction.channel.send(view=layout, allowed_mentions=NO_PING)
        self.cog.ticket_panels[panel_id]["message_id"] = message.id

        data = load_ticket_panel_data()
        data[panel_id] = self.cog.ticket_panels[panel_id]
        save_ticket_panel_data(data)
        self.stop()


class TicketSetupMultiView(discord.ui.View):
    def __init__(self, cog, user_id):
        super().__init__(timeout=900)
        self.cog = cog
        self.user_id = user_id
        self.settings = {
            "mode": "multi",
            "button_label": "🎫 チケットを作成",
            "max_tickets": 1,
            "mention_role_id": None,
            "category_id": None,
            "delete_permission": "admin",
            "panel_title": "購入・お問い合わせ",
            "panel_description": "チケットを開きましたらスタッフが対応するまでお待ちください。",
            "embed_title": None,
            "embed_description": None,
            "welcome_message": None,
            "archive_channel_id": None,
            "requirements": [],
        }

    async def interaction_check(self, interaction):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("このセットアップは実行者本人のみ操作できます。", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="基本設定", style=discord.ButtonStyle.primary, emoji="⚙️")
    async def basic_settings(self, interaction, button):
        await interaction.response.send_message("基本設定を行います。各項目を設定してください。", view=TicketSetupMultiBasicView(self), ephemeral=True)

    @discord.ui.button(label="要件を追加", style=discord.ButtonStyle.success, emoji="➕")
    async def add_requirement(self, interaction, button):
        if len(self.settings["requirements"]) >= 25:
            await interaction.response.send_message("要件は最大25個までです。", ephemeral=True)
            return
        await interaction.response.send_modal(TicketRequirementModal(self))

    @discord.ui.button(label="要件を確認", style=discord.ButtonStyle.secondary, emoji="📋")
    async def view_requirements(self, interaction, button):
        reqs = self.settings["requirements"]
        if not reqs:
            await interaction.response.send_message("要件がまだありません。", ephemeral=True)
            return
        lines = [f"{i}. **{r.get('name', '無題')}**" for i, r in enumerate(reqs, start=1)]
        embed = discord.Embed(title="登録済みの要件", description="\n".join(lines), color=discord.Color.blurple())
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @discord.ui.button(label="要件を削除", style=discord.ButtonStyle.danger, emoji="🗑️")
    async def remove_requirement(self, interaction, button):
        reqs = self.settings["requirements"]
        if not reqs:
            await interaction.response.send_message("要件がまだありません。", ephemeral=True)
            return
        options = [
            discord.SelectOption(
                label=r["name"][:100],
                value=str(i),
                emoji=r.get("emoji", "📝")[:1] if r.get("emoji") else None
            )
            for i, r in enumerate(reqs[:25])
        ]
        await interaction.response.edit_message(content="削除する要件を選択してください。", view=TicketRequirementRemoveView(self, options))

    @discord.ui.button(label="✅ パネルを作成", style=discord.ButtonStyle.success, emoji="✅")
    async def create_panel(self, interaction, button):
        s = self.settings
        if not s["category_id"]:
            await interaction.response.send_message("カテゴリーを設定してください。", ephemeral=True)
            return
        if not s["mention_role_id"]:
            await interaction.response.send_message("メンションロールを設定してください。", ephemeral=True)
            return
        if not s["requirements"]:
            await interaction.response.send_message("要件を1つ以上追加してください。", ephemeral=True)
            return

        panel_id = uuid.uuid4().hex[:10]
        self.cog.ticket_panels[panel_id] = {
            "id": panel_id,
            "creator_id": interaction.user.id,
            "mode": "multi",
            "button_label": s["button_label"],
            "max_tickets": s["max_tickets"],
            "mention_role_id": s["mention_role_id"],
            "embed_title": s["embed_title"],
            "embed_description": s["embed_description"],
            "welcome_message": s["welcome_message"],
            "delete_permission": s["delete_permission"],
            "category_id": s["category_id"],
            "archive_channel_id": s["archive_channel_id"],
            "channel_id": interaction.channel.id,
            "message_id": None,
            "panel_title": s["panel_title"],
            "panel_description": s["panel_description"],
            "requirements": s["requirements"],
            "access_role_ids": [],
            "access_user_ids": [],
        }

        view = TicketPanelView(self.cog, panel_id)
        layout = build_ticket_panel_layout(
            s["panel_title"], s["panel_description"], s["requirements"], s["max_tickets"], view
        )
        await interaction.response.send_message("チケットパネルを作成しました。", ephemeral=True)
        message = await interaction.channel.send(view=layout, allowed_mentions=NO_PING)
        self.cog.ticket_panels[panel_id]["message_id"] = message.id

        data = load_ticket_panel_data()
        data[panel_id] = self.cog.ticket_panels[panel_id]
        save_ticket_panel_data(data)
        self.stop()


class TicketSetupMultiBasicView(discord.ui.View):
    def __init__(self, parent: TicketSetupMultiView):
        super().__init__(timeout=600)
        self.parent = parent

    async def interaction_check(self, interaction):
        if interaction.user.id != self.parent.user_id:
            await interaction.response.send_message("このセットアップは実行者本人のみ操作できます。", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="ボタン名", style=discord.ButtonStyle.secondary, emoji="✏️")
    async def set_button_label(self, interaction, button):
        await interaction.response.send_modal(TicketSetupTextModal(self.parent, "button_label", "ボタン名", "チケット作成ボタンの名前"))

    @discord.ui.button(label="カテゴリー", style=discord.ButtonStyle.secondary, emoji="📁")
    async def set_category(self, interaction, button):
        categories = interaction.guild.categories[:25]
        if not categories:
            await interaction.response.send_message("カテゴリーがありません。", ephemeral=True)
            return
        options = [discord.SelectOption(label=c.name[:100], value=str(c.id)) for c in categories]
        await interaction.response.edit_message(content="カテゴリーを選択してください。", view=TicketSetupObjectSelectView(self.parent, "category_id", options, back_view=self))

    @discord.ui.button(label="メンションロール", style=discord.ButtonStyle.secondary, emoji="🔔")
    async def set_mention_role(self, interaction, button):
        roles = [r for r in interaction.guild.roles if not r.is_default() and not r.managed][:25]
        if not roles:
            await interaction.response.send_message("ロールがありません。", ephemeral=True)
            return
        options = [discord.SelectOption(label=r.name[:100], value=str(r.id)) for r in roles]
        await interaction.response.edit_message(content="メンションロールを選択してください。", view=TicketSetupObjectSelectView(self.parent, "mention_role_id", options, back_view=self))

    @discord.ui.button(label="最大チケット数", style=discord.ButtonStyle.secondary, emoji="🔢")
    async def set_max_tickets(self, interaction, button):
        await interaction.response.send_modal(TicketSetupTextModal(self.parent, "max_tickets", "最大チケット数", "1〜10の数字"))

    @discord.ui.button(label="削除権限", style=discord.ButtonStyle.secondary, emoji="🔒")
    async def set_delete_permission(self, interaction, button):
        options = [discord.SelectOption(label="管理者のみ", value="admin"), discord.SelectOption(label="全員", value="everyone")]
        await interaction.response.edit_message(content="削除権限を選択してください。", view=TicketSetupObjectSelectView(self.parent, "delete_permission", options, back_view=self))

    @discord.ui.button(label="パネルタイトル/説明", style=discord.ButtonStyle.secondary, emoji="📝")
    async def set_panel_text(self, interaction, button):
        await interaction.response.send_modal(TicketSetupPanelTextModal(self.parent))

    @discord.ui.button(label="埋め込み設定", style=discord.ButtonStyle.secondary, emoji="🖼️")
    async def set_embed(self, interaction, button):
        await interaction.response.send_modal(TicketSetupEmbedModal(self.parent))

    @discord.ui.button(label="ウェルカムメッセージ", style=discord.ButtonStyle.secondary, emoji="👋")
    async def set_welcome(self, interaction, button):
        await interaction.response.send_modal(TicketSetupTextModal(self.parent, "welcome_message", "ウェルカムメッセージ", "チケット作成後のメッセージ"))

    @discord.ui.button(label="アーカイブチャンネル", style=discord.ButtonStyle.secondary, emoji="📦")
    async def set_archive(self, interaction, button):
        channels = interaction.guild.text_channels[:25]
        if not channels:
            await interaction.response.send_message("テキストチャンネルがありません。", ephemeral=True)
            return
        options = [discord.SelectOption(label=c.name[:100], value=str(c.id)) for c in channels]
        await interaction.response.edit_message(content="アーカイブチャンネルを選択してください。", view=TicketSetupObjectSelectView(self.parent, "archive_channel_id", options, back_view=self))

    @discord.ui.button(label="戻る", style=discord.ButtonStyle.primary, emoji="↩️")
    async def back(self, interaction, button):
        await interaction.response.edit_message(
            content=("**複数項目から選ぶ式**の設定画面です。\n「基本設定」で詳細を、「要件を追加」で項目を追加してください。"),
            view=self.parent
        )


class TicketSetupTextModal(discord.ui.Modal):
    def __init__(self, setup_view, field, label, placeholder):
        super().__init__(title=f"設定: {label}")
        self.setup_view = setup_view
        self.field = field
        self.input = discord.ui.TextInput(label=label, placeholder=placeholder, max_length=1000, required=False)
        self.add_item(self.input)

    async def on_submit(self, interaction):
        value = self.input.value.strip()
        if self.field == "max_tickets":
            try:
                value = int(value)
                if value < 1 or value > 10:
                    raise ValueError
            except ValueError:
                await interaction.response.send_message("1〜10の数字で入力してください。", ephemeral=True)
                return
        self.setup_view.settings[self.field] = value if value else self.setup_view.settings.get(self.field)
        await interaction.response.send_message(f"`{self.field}` を更新しました。", ephemeral=True)


class TicketSetupPanelTextModal(discord.ui.Modal):
    def __init__(self, setup_view):
        super().__init__(title="パネルタイトル/説明")
        self.setup_view = setup_view
        self.title_input = discord.ui.TextInput(label="パネルタイトル", required=False, max_length=200)
        self.desc_input = discord.ui.TextInput(label="パネル説明", style=discord.TextStyle.paragraph, required=False, max_length=1000)
        self.add_item(self.title_input)
        self.add_item(self.desc_input)

    async def on_submit(self, interaction):
        if self.title_input.value.strip():
            self.setup_view.settings["panel_title"] = self.title_input.value.strip()
        if self.desc_input.value.strip():
            self.setup_view.settings["panel_description"] = self.desc_input.value.strip()
        await interaction.response.send_message("パネルタイトル/説明を更新しました。", ephemeral=True)


class TicketSetupEmbedModal(discord.ui.Modal):
    def __init__(self, setup_view):
        super().__init__(title="チケット埋め込み設定")
        self.setup_view = setup_view
        self.title_input = discord.ui.TextInput(label="埋め込みタイトル", required=False, max_length=200)
        self.desc_input = discord.ui.TextInput(label="埋め込み説明", style=discord.TextStyle.paragraph, required=False, max_length=1000)
        self.add_item(self.title_input)
        self.add_item(self.desc_input)

    async def on_submit(self, interaction):
        if self.title_input.value.strip():
            self.setup_view.settings["embed_title"] = self.title_input.value.strip()
        if self.desc_input.value.strip():
            self.setup_view.settings["embed_description"] = self.desc_input.value.strip()
        await interaction.response.send_message("埋め込み設定を更新しました。", ephemeral=True)


class TicketRequirementModal(discord.ui.Modal):
    def __init__(self, multi_view):
        super().__init__(title="要件を追加")
        self.multi_view = multi_view
        self.name_input = discord.ui.TextInput(label="要件名", placeholder="例: 購入希望", max_length=100, required=True)
        self.desc_input = discord.ui.TextInput(label="説明", placeholder="例: 商品の購入について", max_length=200, required=False)
        self.emoji_input = discord.ui.TextInput(label="絵文字", placeholder="例: 🛒", max_length=10, required=False)
        self.placeholder_input = discord.ui.TextInput(
            label="セレクトのプレースホルダー文言",
            placeholder="例: Please choose your payment method.",
            max_length=150, required=False
        )
        self.add_item(self.name_input)
        self.add_item(self.desc_input)
        self.add_item(self.emoji_input)
        self.add_item(self.placeholder_input)

    async def on_submit(self, interaction):
        self.multi_view.settings["requirements"].append({
            "name": self.name_input.value.strip(),
            "description": self.desc_input.value.strip() or "",
            "emoji": self.emoji_input.value.strip() or "📝",
            "placeholder": self.placeholder_input.value.strip() or "Please choose an option."
        })
        await interaction.response.send_message(f"要件「{self.name_input.value.strip()}」を追加しました。", ephemeral=True)


class TicketRequirementRemoveView(discord.ui.View):
    def __init__(self, multi_view, options):
        super().__init__(timeout=120)
        self.multi_view = multi_view
        self.select.options = options

    @discord.ui.select(placeholder="削除する要件を選択", custom_id="ticket_req_remove")
    async def select(self, interaction, select):
        idx = int(select.values[0])
        reqs = self.multi_view.settings["requirements"]
        if 0 <= idx < len(reqs):
            removed = reqs.pop(idx)
            await interaction.response.edit_message(content=f"要件「{removed['name']}」を削除しました。", view=None)
        else:
            await interaction.response.edit_message(content="削除に失敗しました。", view=None)


class TicketSetupObjectSelectView(discord.ui.View):
    def __init__(self, setup_view, field, options, back_view=None):
        super().__init__(timeout=120)
        self.setup_view = setup_view
        self.field = field
        self.back_view = back_view
        self.select.options = options

    @discord.ui.select(placeholder="選択してください", custom_id="ticket_setup_object_select")
    async def select(self, interaction, select):
        value = select.values[0]
        if self.field in ("max_tickets",):
            value = int(value)
        self.setup_view.settings[self.field] = value
        await interaction.response.edit_message(content=f"`{self.field}` を更新しました。", view=self.back_view or self.setup_view)


# =========================================================
# TICKET PANEL (セレクトメニュー方式)
# =========================================================

def _resolve_ticket_assignees(panel: dict, ticket_type: dict = None, req: dict = None):
    """種類・要件・パネル全体から、そのチケットの担当ロールIDとメンバーIDを解決する"""
    if req and (req.get("role_ids") or req.get("user_ids")):
        return list(req.get("role_ids") or []), list(req.get("user_ids") or [])
    if ticket_type and (ticket_type.get("role_ids") or ticket_type.get("user_ids")):
        return list(ticket_type.get("role_ids") or []), list(ticket_type.get("user_ids") or [])
    role_ids = list(panel.get("access_role_ids") or [])
    mention_role_id = panel.get("mention_role_id")
    if mention_role_id and mention_role_id not in role_ids:
        role_ids.insert(0, mention_role_id)
    user_ids = list(panel.get("access_user_ids") or [])
    return role_ids, user_ids


def _is_ticket_staff(member: discord.Member, allowed_role_ids: list, allowed_user_ids: list) -> bool:
    if allowed_role_ids or allowed_user_ids:
        if member.id in allowed_user_ids:
            return True
        member_role_ids = {r.id for r in getattr(member, "roles", [])}
        return any(rid in member_role_ids for rid in allowed_role_ids)
    return bool(getattr(member.guild_permissions, "manage_channels", False))


def build_ticket_message_layout(cog, guild: discord.Guild, ticket: dict):
    """チケット作成後メッセージの Components V2 Container を組み立てる"""
    bot = cog.bot if cog else None
    t_emoji = display_ticket_emoji(guild, ticket.get("type_emoji", ""), bot=bot)
    t_name = ticket.get("type_name") or ""
    r_emoji = display_ticket_emoji(guild, ticket.get("req_emoji", ""), bot=bot)
    r_name = ticket.get("req_name") or "チケット"

    t_part = f"{t_emoji}{t_name}" if t_emoji else t_name
    r_part = f"{r_emoji}{r_name}" if r_emoji else r_name
    if t_part and r_part:
        title = f"🎟️ {t_part} - {r_part}"
    else:
        title = f"🎟️ {t_part or r_part}"

    mention_parts = [f"<@{ticket['creator_id']}>"]
    for rid in ticket.get("allowed_role_ids", []):
        m = f"<@&{rid}>"
        if m not in mention_parts:
            mention_parts.append(m)
    for uid in ticket.get("allowed_user_ids", []):
        m = f"<@{uid}>"
        if m not in mention_parts:
            mention_parts.append(m)
    mentions_line = " ".join(mention_parts)

    embed_desc = (ticket.get("embed_description") or "").strip()
    description = f"{mentions_line}\n{embed_desc}" if embed_desc else mentions_line

    claimed_by = ticket.get("claimed_by")
    if claimed_by:
        claim_text = f"<@{claimed_by}> が担当しています。"
    else:
        claim_text = "未担当 － 対応者は「担当する」を押してください。"

    fields = [
        ("購入商品", ticket.get("product") or "未入力"),
        ("購入数", ticket.get("quantity") or "未入力"),
        ("支払い方法", ticket.get("payment") or "未入力"),
        ("質問したいことなど", ticket.get("question") or "なし"),
        ("担当状況", claim_text),
    ]

    return build_panel_layout(
        title,
        description,
        color=discord.Color.blurple(),
        fields=fields,
        view=TicketControlView(cog, ticket["panel_id"], ticket["id"]),
        timeout=None,
    )


class TicketTypeSelectMenu(discord.ui.Select):
    """種類ごとの要件選択セレクトメニュー"""
    def __init__(self, cog, panel_id: str, ticket_type: dict, guild: discord.Guild = None):
        self.cog = cog
        self.panel_id = panel_id
        self.type_id = ticket_type.get("id") or ""
        self.type_name = ticket_type.get("name") or "無題"

        reqs = ticket_type.get("requirements") or []
        options = []
        if guild is None:
            panel = cog.ticket_panels.get(panel_id) or {}
            if panel.get("channel_id"):
                ch = cog.bot.get_channel(panel["channel_id"])
                if ch:
                    guild = ch.guild

        if reqs:
            for req in reqs[:25]:
                r_id = req.get("id") or req.get("name", "無題")
                r_name = req.get("name", "無題")
                r_desc = req.get("description", "") or ""
                resolved_emoji = resolve_ticket_emoji(guild, req.get("emoji", ""), bot=cog.bot)
                try:
                    options.append(discord.SelectOption(
                        label=r_name[:100],
                        value=str(r_id)[:100],
                        description=r_desc[:100] if r_desc else None,
                        emoji=resolved_emoji,
                    ))
                except Exception:
                    options.append(discord.SelectOption(
                        label=r_name[:100],
                        value=str(r_id)[:100],
                        description=r_desc[:100] if r_desc else None,
                    ))
            disabled = False
        else:
            options.append(discord.SelectOption(label="要件がまだ登録されていません", value="__empty__"))
            disabled = True

        placeholder = ticket_type.get("placeholder") or "▼カテゴリを選択"
        super().__init__(
            placeholder=placeholder[:150],
            options=options,
            disabled=disabled,
            custom_id=f"ticket_select_{panel_id}_{self.type_id}",
        )

    async def callback(self, interaction: discord.Interaction):
        panel = self.cog.ticket_panels.get(self.panel_id)
        if not panel or not interaction.guild:
            await interaction.response.send_message("パネルが見つかりません。", ephemeral=True)
            return

        if not self.values or self.values[0] == "__empty__":
            await interaction.response.send_message("この種類にはまだ要件が登録されていません。", ephemeral=True)
            return

        user_tickets = [
            ch for ch in interaction.guild.channels
            if isinstance(ch, discord.TextChannel)
            and ch.topic and ch.topic.startswith(f"ticket_owner:{interaction.user.id}:panel:{self.panel_id}")
        ]
        if len(user_tickets) >= panel.get("max_tickets", 1):
            await interaction.response.send_message(
                f"あなたは既に {panel.get('max_tickets', 1)} 件のチケットを作成しています。", ephemeral=True
            )
            return

        ticket_type = None
        for t in panel.get("types", []):
            if t.get("id") == self.type_id or t.get("name") == self.type_name:
                ticket_type = t
                break

        selected_val = self.values[0]
        req_obj = None
        if ticket_type:
            for r in ticket_type.get("requirements", []):
                if r.get("id") == selected_val or r.get("name") == selected_val:
                    req_obj = r
                    break

        if not ticket_type or not req_obj:
            await interaction.response.send_message("選択された要件が見つかりません。", ephemeral=True)
            return

        modal = TicketDetailModal(self.cog, self.panel_id, panel, ticket_type=ticket_type, req=req_obj)
        await interaction.response.send_modal(modal)


class TicketSelectMenu(discord.ui.Select):
    def __init__(self, cog, panel_id, panel):
        self.cog = cog
        self.panel_id = panel_id
        self.panel = panel

        requirements = panel.get("requirements") or [
            {"name": "その他", "description": "", "emoji": "📝", "placeholder": "チケットの種類を選択してください"}
        ]

        guild = None
        if panel.get("channel_id"):
            ch = cog.bot.get_channel(panel["channel_id"])
            if ch:
                guild = ch.guild

        options = []
        for req in requirements[:25]:
            name = req.get("name", "無題")
            desc = req.get("description", "") or ""
            resolved_emoji = resolve_ticket_emoji(guild, req.get("emoji", "📝"), bot=cog.bot)
            try:
                options.append(discord.SelectOption(
                    label=name[:100], value=name,
                    description=desc[:100] if desc else None,
                    emoji=resolved_emoji,
                ))
            except Exception:
                options.append(discord.SelectOption(
                    label=name[:100], value=name,
                    description=desc[:100] if desc else None,
                ))

        placeholder = requirements[0].get("placeholder", "チケットの種類を選択してください")
        super().__init__(placeholder=placeholder[:150], options=options, custom_id=f"ticket_select_{panel_id}")

    async def callback(self, interaction: discord.Interaction):
        panel = self.cog.ticket_panels.get(self.panel_id)
        if not panel or not interaction.guild:
            await interaction.response.send_message("パネルが見つかりません。", ephemeral=True)
            return

        user_tickets = [
            ch for ch in interaction.guild.channels
            if isinstance(ch, discord.TextChannel)
            and ch.topic and ch.topic.startswith(f"ticket_owner:{interaction.user.id}:panel:{self.panel_id}")
        ]
        if len(user_tickets) >= panel.get("max_tickets", 1):
            await interaction.response.send_message(
                f"あなたは既に {panel.get('max_tickets', 1)} 件のチケットを作成しています。", ephemeral=True
            )
            return

        requirement_name = self.values[0]
        req_obj = None
        for req in panel.get("requirements", []):
            if req.get("name") == requirement_name:
                req_obj = req
                break

        modal = TicketDetailModal(
            self.cog, self.panel_id, panel,
            requirement_name=requirement_name,
            requirement_desc=(req_obj.get("description", "") if req_obj else ""),
            req=req_obj,
        )
        await interaction.response.send_modal(modal)


class TicketPanelView(discord.ui.View):
    def __init__(self, cog, panel_id):
        super().__init__(timeout=None)
        self.cog = cog
        self.panel_id = panel_id
        panel = cog.ticket_panels.get(panel_id)
        if panel:
            if panel.get("types"):
                for t in panel.get("types", []):
                    self.add_item(TicketTypeSelectMenu(cog, panel_id, t))
            else:
                self.add_item(TicketSelectMenu(cog, panel_id, panel))


class TicketDetailModal(discord.ui.Modal):
    def __init__(self, cog, panel_id, panel, requirement_name=None, requirement_desc="", *, ticket_type=None, req=None):
        super().__init__(title="チケット内容を記入")
        self.cog = cog
        self.panel_id = panel_id
        self.panel = panel
        self.ticket_type = ticket_type
        self.req = req
        self.requirement_name = (req.get("name") if req else requirement_name) or "チケット"
        self.requirement_desc = (req.get("description") if req else requirement_desc) or ""

        self.product_input = discord.ui.TextInput(
            label="購入商品を記入してください",
            placeholder="例 : Netflix / fortnite垢 ・ または、買った時の商品、交換する商品や、聞きたい商品など書いてください。",
            style=discord.TextStyle.short,
            required=True,
            max_length=300,
        )
        self.quantity_input = discord.ui.TextInput(
            label="購入数を記入してください",
            placeholder="例 : 1個 / 1つ ・ または、買った時の数、交換する数、など。",
            style=discord.TextStyle.short,
            required=True,
            max_length=100,
        )
        self.payment_input = discord.ui.TextInput(
            label="支払い方法",
            placeholder="例 : paypay (このサーバーはpaypay支払いのみ) ・ 交換する場合は適当に書いてください。",
            style=discord.TextStyle.short,
            required=True,
            max_length=200,
        )
        self.question_input = discord.ui.TextInput(
            label="質問したいことなど",
            placeholder="例 : これはどうやって使うの？/ これ交換できる？などなど。",
            style=discord.TextStyle.paragraph,
            required=False,
            max_length=1000,
        )
        self.add_item(self.product_input)
        self.add_item(self.quantity_input)
        self.add_item(self.payment_input)
        self.add_item(self.question_input)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        panel = self.cog.ticket_panels.get(self.panel_id)
        if not panel or not interaction.guild:
            return await interaction.followup.send("パネルが見つかりません。", ephemeral=True)

        category = interaction.guild.get_channel(panel["category_id"])
        if not isinstance(category, discord.CategoryChannel):
            return await interaction.followup.send("カテゴリーが見つかりません。", ephemeral=True)

        allowed_role_ids, allowed_user_ids = _resolve_ticket_assignees(panel, self.ticket_type, self.req)

        overwrites = {
            interaction.guild.default_role: discord.PermissionOverwrite(view_channel=False),
            interaction.user: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True),
            interaction.guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_channels=True, read_message_history=True),
        }
        for rid in allowed_role_ids:
            role = interaction.guild.get_role(rid)
            if role:
                ow = overwrites.get(role) or discord.PermissionOverwrite()
                ow.view_channel = True
                ow.send_messages = True
                ow.read_message_history = True
                overwrites[role] = ow
        for uid in allowed_user_ids:
            member = interaction.guild.get_member(uid)
            if member:
                ow = overwrites.get(member) or discord.PermissionOverwrite()
                ow.view_channel = True
                ow.send_messages = True
                ow.read_message_history = True
                overwrites[member] = ow

        ticket_id = uuid.uuid4().hex[:10]
        channel_name = f"ticket-{interaction.user.name}"[:100]
        try:
            channel = await interaction.guild.create_text_channel(
                name=channel_name,
                category=category,
                overwrites=overwrites,
                topic=f"ticket_owner:{interaction.user.id}:panel:{self.panel_id}:ticket:{ticket_id}",
            )
        except discord.HTTPException as error:
            return await interaction.followup.send(f"チケットの作成に失敗しました: {error}", ephemeral=True)

        ticket_data = {
            "id": ticket_id,
            "panel_id": self.panel_id,
            "guild_id": interaction.guild.id,
            "channel_id": channel.id,
            "message_id": None,
            "creator_id": interaction.user.id,
            "type_name": (self.ticket_type.get("name") if self.ticket_type else "") or "",
            "type_emoji": (self.ticket_type.get("emoji") if self.ticket_type else "") or "",
            "req_name": self.requirement_name,
            "req_emoji": (self.req.get("emoji") if self.req else "") or "",
            "embed_description": panel.get("embed_description") or "",
            "product": self.product_input.value.strip(),
            "quantity": self.quantity_input.value.strip(),
            "payment": self.payment_input.value.strip(),
            "question": self.question_input.value.strip() if self.question_input.value else "",
            "allowed_role_ids": allowed_role_ids,
            "allowed_user_ids": allowed_user_ids,
            "claimed_by": None,
        }
        self.cog.active_tickets[ticket_id] = ticket_data

        ticket_layout = build_ticket_message_layout(self.cog, interaction.guild, ticket_data)
        sent_msg = await channel.send(view=ticket_layout, allowed_mentions=PING_USERS_ROLES)
        ticket_data["message_id"] = sent_msg.id

        await interaction.followup.send(f"チケットを作成しました: {channel.mention}", ephemeral=True)


# =========================================================
# TICKET CONTROL
# =========================================================

class TicketConfirmDeleteView(discord.ui.View):
    def __init__(self, cog, panel_id, ticket_id=None):
        super().__init__(timeout=60)
        self.cog = cog
        self.panel_id = panel_id
        self.ticket_id = ticket_id

    def _is_staff(self, interaction: discord.Interaction) -> bool:
        ticket = self.cog.active_tickets.get(self.ticket_id) if self.ticket_id else None
        if ticket:
            return _is_ticket_staff(
                interaction.user,
                ticket.get("allowed_role_ids", []),
                ticket.get("allowed_user_ids", []),
            ) or bool(interaction.user.guild_permissions.manage_channels)
        panel = self.cog.ticket_panels.get(self.panel_id) or {}
        role_ids, user_ids = _resolve_ticket_assignees(panel)
        return _is_ticket_staff(interaction.user, role_ids, user_ids) or bool(interaction.user.guild_permissions.manage_channels)

    @discord.ui.button(label="はい（削除する）", style=discord.ButtonStyle.danger, emoji="🗑️")
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not self._is_staff(interaction):
            await interaction.response.send_message(
                "削除にはチャンネル管理権限、または担当ロールが必要です。", ephemeral=True
            )
            return
        await interaction.response.send_message("5秒後にこのチケットを削除します…", ephemeral=True)

        panel = self.cog.ticket_panels.get(self.panel_id) or {}
        archive_id = panel.get("archive_channel_id")
        if archive_id and interaction.guild:
            archive_ch = interaction.guild.get_channel(archive_id)
            if isinstance(archive_ch, discord.TextChannel):
                ticket = self.cog.active_tickets.get(self.ticket_id) or {}
                try:
                    log_embed = discord.Embed(
                        title="🗑️ チケット削除ログ",
                        color=discord.Color.red(),
                        timestamp=discord.utils.utcnow(),
                    )
                    log_embed.add_field(name="チャンネル", value=f"#{interaction.channel.name}", inline=True)
                    log_embed.add_field(name="削除者", value=interaction.user.mention, inline=True)
                    if ticket.get("creator_id"):
                        log_embed.add_field(name="作成者", value=f"<@{ticket['creator_id']}>", inline=True)
                    if ticket.get("type_name") or ticket.get("req_name"):
                        log_embed.add_field(
                            name="種類 / 要件",
                            value=f"{ticket.get('type_name', '')} - {ticket.get('req_name', '')}".strip(" -"),
                            inline=False,
                        )
                    if ticket.get("product"):
                        log_embed.add_field(name="購入商品", value=ticket["product"][:1000], inline=False)
                    await archive_ch.send(embed=log_embed)
                except discord.HTTPException:
                    pass

        await asyncio.sleep(5)
        if self.ticket_id:
            self.cog.active_tickets.pop(self.ticket_id, None)
        try:
            await interaction.channel.delete(reason=f"Ticket deleted by {interaction.user}")
        except discord.HTTPException:
            pass

    @discord.ui.button(label="いいえ（キャンセル）", style=discord.ButtonStyle.secondary, emoji="↩️")
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(content="削除をキャンセルしました。", view=None)


class TicketClaimCancelView(discord.ui.View):
    def __init__(self, cog, ticket_id: str, claimer_id: int):
        super().__init__(timeout=None)
        self.cog = cog
        self.ticket_id = ticket_id
        self.claimer_id = claimer_id
        self.cancel_button.custom_id = f"ticket_claim_cancel_{ticket_id}"

    @discord.ui.button(label="対応キャンセル", style=discord.ButtonStyle.danger, emoji="⛔", custom_id="ticket_claim_cancel_default")
    async def cancel_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.claimer_id:
            await interaction.response.send_message("対応者本人のみキャンセルできます。", ephemeral=True)
            return

        ticket = self.cog.active_tickets.get(self.ticket_id)
        if ticket and ticket.get("claimed_by") == self.claimer_id:
            ticket["claimed_by"] = None
            ch = interaction.guild.get_channel(ticket["channel_id"]) if interaction.guild else None
            if isinstance(ch, discord.TextChannel) and ticket.get("message_id"):
                try:
                    ticket_msg = await ch.fetch_message(ticket["message_id"])
                    updated_layout = build_ticket_message_layout(self.cog, interaction.guild, ticket)
                    await edit_panel_message(ticket_msg, updated_layout)
                except discord.HTTPException:
                    pass

        cancelled_layout = build_panel_layout(
            f"<@{self.claimer_id}> 対応キャンセル",
            "対応がキャンセルされました。他の対応者は「担当する」を押してください。",
            color=discord.Color.red(),
        )
        await interaction.response.edit_message(view=cancelled_layout, allowed_mentions=NO_PING)


class TicketControlView(discord.ui.View):
    def __init__(self, cog, panel_id, ticket_id=None):
        super().__init__(timeout=None)
        self.cog = cog
        self.panel_id = panel_id
        self.ticket_id = ticket_id or panel_id
        self.claim_button.custom_id = f"ticket_claim_{self.ticket_id}"
        self.delete_button.custom_id = f"ticket_delete_{self.ticket_id}"

    def _get_ticket(self, channel) -> dict:
        if self.ticket_id and self.ticket_id in self.cog.active_tickets:
            return self.cog.active_tickets[self.ticket_id]
        topic = getattr(channel, "topic", None) or ""
        m = re.search(r":ticket:([a-f0-9]+)", topic)
        if m and m.group(1) in self.cog.active_tickets:
            return self.cog.active_tickets[m.group(1)]
        return None

    def _can_claim(self, interaction: discord.Interaction, ticket: dict) -> bool:
        if ticket:
            return _is_ticket_staff(
                interaction.user,
                ticket.get("allowed_role_ids", []),
                ticket.get("allowed_user_ids", []),
            )
        panel = self.cog.ticket_panels.get(self.panel_id) or {}
        role_ids, user_ids = _resolve_ticket_assignees(panel)
        return _is_ticket_staff(interaction.user, role_ids, user_ids)

    @discord.ui.button(label="担当する", style=discord.ButtonStyle.primary, emoji="🙋", custom_id="ticket_claim_default")
    async def claim_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        panel = self.cog.ticket_panels.get(self.panel_id)
        if not panel:
            await interaction.response.send_message("パネルが見つかりません。", ephemeral=True)
            return

        ticket = self._get_ticket(interaction.channel)
        if not self._can_claim(interaction, ticket):
            await interaction.response.send_message(
                "ロール設定で指定された担当者・ロールのみ「担当する」を押せます。", ephemeral=True
            )
            return

        if ticket and ticket.get("claimed_by"):
            await interaction.response.send_message(
                f"現在 <@{ticket['claimed_by']}> が担当しています。", ephemeral=True
            )
            return

        if ticket:
            ticket["claimed_by"] = interaction.user.id
            if interaction.guild and ticket.get("message_id"):
                try:
                    ticket_msg = await interaction.channel.fetch_message(ticket["message_id"])
                    updated_layout = build_ticket_message_layout(self.cog, interaction.guild, ticket)
                    await edit_panel_message(ticket_msg, updated_layout)
                except discord.HTTPException:
                    pass

        claim_view = TicketClaimCancelView(self.cog, ticket["id"] if ticket else self.ticket_id, interaction.user.id)
        claim_layout = build_panel_layout(
            f"{interaction.user.mention} が対応します！",
            "対応者は対応がこれからできない・遅れる場合は↓の対応キャンセルボタンを押してください。",
            color=discord.Color.green(),
            view=claim_view,
            timeout=None,
        )
        await interaction.response.send_message(view=claim_layout, allowed_mentions=NO_PING)

    @discord.ui.button(label="チケット削除", style=discord.ButtonStyle.danger, emoji="🗑️", custom_id="ticket_delete_default")
    async def delete_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        panel = self.cog.ticket_panels.get(self.panel_id)
        if not panel:
            await interaction.response.send_message("パネルが見つかりません。", ephemeral=True)
            return

        ticket = self._get_ticket(interaction.channel)
        is_staff = self._can_claim(interaction, ticket) or bool(interaction.user.guild_permissions.manage_channels)
        if not is_staff:
            await interaction.response.send_message("担当ロールを持つ人、または管理者のみ実行できます。", ephemeral=True)
            return

        view = TicketConfirmDeleteView(self.cog, self.panel_id, ticket["id"] if ticket else None)
        await interaction.response.send_message(
            "本当にこのチケットを削除しますか？\n（「はい」を押すと 5 秒後に削除されます）",
            view=view, ephemeral=True,
        )


# =========================================================
# TICKET SETTINGS (即時パネル表示 / 下書き永続化)
# =========================================================

class TicketSettingsCategorySelect(discord.ui.ChannelSelect):
    def __init__(self, settings_view: "TicketSettingsView", row: int = 0):
        super().__init__(
            placeholder="🔎 チケット作成するカテゴリーを選択（検索可）",
            channel_types=[discord.ChannelType.category],
            min_values=1, max_values=1,
            custom_id=f"ticket_settings_category_{uuid.uuid4().hex[:8]}",
            row=row
        )
        self.settings_view = settings_view

    async def callback(self, interaction: discord.Interaction):
        if self.settings_view is None:
            await interaction.response.send_message(
                "設定画面の有効期限が切れました。もう一度 `/チケット` を実行してください。", ephemeral=True
            )
            return
        category_id = self.values[0].id
        category = interaction.guild.get_channel(category_id) if interaction.guild else None
        if category is None:
            try:
                category = await interaction.guild.fetch_channel(category_id)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                category = None
        if category is None:
            await interaction.response.send_message("カテゴリーが見つかりません。", ephemeral=True)
            return

        self.settings_view.settings["category_id"] = category.id
        self.settings_view.save_draft()
        embed = build_ticket_settings_embed(self.settings_view.settings, interaction.guild, self.settings_view.cog.bot)
        await interaction.response.edit_message(embed=embed, view=self.settings_view)


class TicketSettingsArchiveSelect(discord.ui.ChannelSelect):
    def __init__(self, settings_view: "TicketSettingsView", row: int = 1):
        super().__init__(
            placeholder="🔎 チケット削除時のログ送信チャンネルを選択（検索可）",
            channel_types=[discord.ChannelType.text],
            min_values=1, max_values=1,
            custom_id=f"ticket_settings_archive_{uuid.uuid4().hex[:8]}",
            row=row
        )
        self.settings_view = settings_view

    async def callback(self, interaction: discord.Interaction):
        if self.settings_view is None:
            await interaction.response.send_message(
                "設定画面の有効期限が切れました。もう一度 `/チケット` を実行してください。", ephemeral=True
            )
            return
        channel_id = self.values[0].id
        channel = interaction.guild.get_channel(channel_id) if interaction.guild else None
        if channel is None:
            try:
                channel = await interaction.guild.fetch_channel(channel_id)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                channel = None
        if channel is None:
            await interaction.response.send_message("チャンネルが見つかりません。", ephemeral=True)
            return

        self.settings_view.settings["archive_channel_id"] = channel.id
        self.settings_view.save_draft()
        embed = build_ticket_settings_embed(self.settings_view.settings, interaction.guild, self.settings_view.cog.bot)
        await interaction.response.edit_message(embed=embed, view=self.settings_view)


class TicketTypeEditModal(discord.ui.Modal):
    def __init__(self, parent: "TicketSettingsView", ticket_type: dict = None):
        is_edit = ticket_type is not None
        super().__init__(title="種類を編集" if is_edit else "新しい種類を作成")
        self.parent = parent
        self.ticket_type = ticket_type

        self.name_input = discord.ui.TextInput(
            label="種類名",
            placeholder="例: サブスク関連",
            default=(ticket_type.get("name", "") if ticket_type else ""),
            required=True,
            max_length=100,
        )
        self.emoji_input = discord.ui.TextInput(
            label="種類の絵文字（:222: なども可）",
            placeholder="例: 🛒 または :222:",
            default=(ticket_type.get("emoji", "") if ticket_type else ""),
            required=False,
            max_length=100,
        )
        self.desc_input = discord.ui.TextInput(
            label="種類の説明（パネルで横に縦線が入ります）",
            placeholder="例:\n・1 完全手動では...\n・2 商品交換では...",
            default=(ticket_type.get("description", "") if ticket_type else ""),
            style=discord.TextStyle.paragraph,
            required=False,
            max_length=1000,
        )
        self.note_input = discord.ui.TextInput(
            label="補足・注意文（縦線なし・任意）",
            placeholder="例: 無言チケットは控えてください。余りにも酷い場合は処罰が与えられます。",
            default=(ticket_type.get("note", "") if ticket_type else ""),
            style=discord.TextStyle.paragraph,
            required=False,
            max_length=500,
        )
        self.placeholder_input = discord.ui.TextInput(
            label="セレクトの表示文（任意）",
            placeholder="例: ▼カテゴリを選択",
            default=(ticket_type.get("placeholder", "▼カテゴリを選択") if ticket_type else "▼カテゴリを選択"),
            required=False,
            max_length=100,
        )
        self.add_item(self.name_input)
        self.add_item(self.emoji_input)
        self.add_item(self.desc_input)
        self.add_item(self.note_input)
        self.add_item(self.placeholder_input)

    async def on_submit(self, interaction: discord.Interaction):
        raw_emoji = self.emoji_input.value.strip()
        if raw_emoji:
            m = re.fullmatch(r":([A-Za-z0-9_~]+):", raw_emoji)
            if m and resolve_ticket_emoji(interaction.guild, raw_emoji, bot=self.parent.cog.bot) is None:
                await interaction.response.send_message(
                    f"カスタム絵文字 `{raw_emoji}` がサーバーに見つかりません。", ephemeral=True
                )
                return

        types = self.parent.settings.setdefault("types", [])
        if self.ticket_type is not None:
            self.ticket_type["name"] = self.name_input.value.strip()
            self.ticket_type["emoji"] = raw_emoji
            self.ticket_type["description"] = self.desc_input.value.strip()
            self.ticket_type["note"] = self.note_input.value.strip()
            self.ticket_type["placeholder"] = self.placeholder_input.value.strip() or "▼カテゴリを選択"
            msg = f"種類「{self.ticket_type['name']}」を更新しました。"
        else:
            if len(types) >= 8:
                await interaction.response.send_message("種類は最大8個まで作成できます。", ephemeral=True)
                return
            new_type = {
                "id": uuid.uuid4().hex[:8],
                "name": self.name_input.value.strip(),
                "emoji": raw_emoji,
                "description": self.desc_input.value.strip(),
                "note": self.note_input.value.strip(),
                "placeholder": self.placeholder_input.value.strip() or "▼カテゴリを選択",
                "role_ids": [],
                "user_ids": [],
                "requirements": [],
            }
            types.append(new_type)
            msg = f"種類「{new_type['name']}」を作成しました。"

        self.parent.save_draft()
        await self.parent.refresh_settings_message(interaction.guild)
        await interaction.response.send_message(msg, ephemeral=True)


class TicketSettingsMaxModal(discord.ui.Modal):
    def __init__(self, parent: "TicketSettingsView"):
        super().__init__(title="最大チケット数設定")
        self.parent = parent
        self.max_input = discord.ui.TextInput(
            label="1人あたりの最大チケット作成数（1〜10）",
            default=str(parent.settings.get("max_tickets", 1)),
            required=True,
            max_length=2,
        )
        self.add_item(self.max_input)

    async def on_submit(self, interaction: discord.Interaction):
        try:
            val = int(self.max_input.value.strip())
            if val < 1 or val > 10:
                raise ValueError
        except ValueError:
            await interaction.response.send_message("1〜10の数字で入力してください。", ephemeral=True)
            return
        self.parent.settings["max_tickets"] = val
        self.parent.save_draft()
        await self.parent.refresh_settings_message(interaction.guild)
        await interaction.response.send_message(f"最大チケット数を {val} 件に設定しました。", ephemeral=True)


class TicketSettingsTypeSelectForEdit(discord.ui.Select):
    def __init__(self, parent: "TicketSettingsView", guild: discord.Guild):
        self.settings_view = parent
        types = parent.settings.get("types") or []
        options = [discord.SelectOption(label="➕ 新しい種類を作成", value="__new__", description="新しい種類を追加します")]
        for t in types[:24]:
            t_emoji = resolve_ticket_emoji(guild, t.get("emoji", ""), bot=parent.cog.bot)
            desc = (t.get("description") or "").strip().splitlines()[0][:80] if t.get("description") else "説明なし"
            try:
                options.append(discord.SelectOption(
                    label=f"編集: {t.get('name', '無題')}"[:100],
                    value=t["id"],
                    description=desc[:100],
                    emoji=t_emoji,
                ))
            except Exception:
                options.append(discord.SelectOption(
                    label=f"編集: {t.get('name', '無題')}"[:100],
                    value=t["id"],
                    description=desc[:100],
                ))
        super().__init__(
            placeholder="種類を選択して編集、または新規作成",
            options=options,
            custom_id=f"ticket_type_edit_sel_{uuid.uuid4().hex[:8]}",
            row=0,
        )

    async def callback(self, interaction: discord.Interaction):
        val = self.values[0]
        if val == "__new__":
            await interaction.response.send_modal(TicketTypeEditModal(self.settings_view, None))
            return
        target = next((t for t in self.settings_view.settings.get("types", []) if t.get("id") == val), None)
        if not target:
            await interaction.response.send_message("種類が見つかりません。", ephemeral=True)
            return
        await interaction.response.send_modal(TicketTypeEditModal(self.settings_view, target))


class TicketSettingsTypeMenuView(discord.ui.View):
    def __init__(self, parent: "TicketSettingsView", guild: discord.Guild):
        super().__init__(timeout=300)
        self.parent = parent
        self.add_item(TicketSettingsTypeSelectForEdit(parent, guild))

    @discord.ui.button(label="新規種類を作成", style=discord.ButtonStyle.success, emoji="➕", row=1)
    async def add_new_type(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(TicketTypeEditModal(self.parent, None))

    @discord.ui.button(label="最大チケット数設定", style=discord.ButtonStyle.secondary, emoji="🔢", row=1)
    async def set_max(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(TicketSettingsMaxModal(self.parent))


class TicketSettingsRolePickerView(discord.ui.View):
    """検索・複数選択可能なロール/メンバー設定ビュー"""
    def __init__(self, parent: "TicketSettingsView", target_kind: str, type_id: str = None, req_id: str = None):
        super().__init__(timeout=300)
        self.parent = parent
        self.target_kind = target_kind  # "default" | "type" | "req"
        self.type_id = type_id
        self.req_id = req_id

        types = parent.settings.get("types") or []
        if target_kind in ("type", "req") and type_id:
            t_obj = next((t for t in types if t.get("id") == type_id), None)
            if t_obj and t_obj.get("requirements"):
                scope_opts = [
                    discord.SelectOption(
                        label=f"📁 【{t_obj.get('name', '無題')}】種類全体に設定"[:100],
                        value=f"type:{type_id}",
                        default=(target_kind == "type"),
                    )
                ]
                for r in t_obj["requirements"][:24]:
                    scope_opts.append(discord.SelectOption(
                        label=f"📝 要件: {r.get('name', '無題')}"[:100],
                        value=f"req:{type_id}:{r['id']}",
                        default=(target_kind == "req" and req_id == r["id"]),
                    ))
                scope_select = discord.ui.Select(
                    placeholder="設定対象（種類全体 / 個別要件）を切り替え",
                    options=scope_opts,
                    custom_id=f"ticket_role_scope_{uuid.uuid4().hex[:8]}",
                    row=0,
                )
                scope_select.callback = self._on_scope_change
                self.add_item(scope_select)

        role_select = discord.ui.RoleSelect(
            placeholder="🔍 担当ロールを選択（検索・複数選択可）",
            min_values=0,
            max_values=25,
            custom_id=f"ticket_role_multi_{uuid.uuid4().hex[:8]}",
            row=1,
        )
        role_select.callback = self._on_role_select
        self.add_item(role_select)

        user_select = discord.ui.UserSelect(
            placeholder="🔍 担当メンバーを選択（検索・複数選択可）",
            min_values=0,
            max_values=25,
            custom_id=f"ticket_user_multi_{uuid.uuid4().hex[:8]}",
            row=2,
        )
        user_select.callback = self._on_user_select
        self.add_item(user_select)

        clear_btn = discord.ui.Button(
            label="担当設定をクリア",
            style=discord.ButtonStyle.danger,
            emoji="🗑️",
            row=3,
        )
        clear_btn.callback = self._on_clear
        self.add_item(clear_btn)

    def _get_target_dict(self):
        if self.target_kind == "default":
            return self.parent.settings, "全体デフォルト"
        t_obj = next((t for t in self.parent.settings.get("types", []) if t.get("id") == self.type_id), None)
        if not t_obj:
            return None, "不明"
        if self.target_kind == "type":
            return t_obj, f"種類「{t_obj.get('name', '無題')}」全体"
        r_obj = next((r for r in t_obj.get("requirements", []) if r.get("id") == self.req_id), None)
        if not r_obj:
            return None, "不明"
        return r_obj, f"種類「{t_obj.get('name', '無題')}」> 要件「{r_obj.get('name', '無題')}」"

    def status_text(self) -> str:
        target, label = self._get_target_dict()
        if target is None:
            return "対象が見つかりません。"
        if self.target_kind == "default":
            r_ids = list(target.get("access_role_ids") or [])
            if target.get("mention_role_id") and target["mention_role_id"] not in r_ids:
                r_ids.insert(0, target["mention_role_id"])
            u_ids = list(target.get("access_user_ids") or [])
        else:
            r_ids = list(target.get("role_ids") or [])
            u_ids = list(target.get("user_ids") or [])
        return (
            f"**ロール・担当者設定**\n"
            f"対象: **{label}**\n"
            f"現在の設定: {_format_assignees(r_ids, u_ids)}\n\n"
            f"下のメニューから検索して、ロールや人を複数選択できます。"
        )

    async def _on_scope_change(self, interaction: discord.Interaction):
        val = interaction.data["values"][0]
        if val.startswith("type:"):
            tid = val.split(":", 1)[1]
            new_view = TicketSettingsRolePickerView(self.parent, "type", type_id=tid)
        else:
            _, tid, rid = val.split(":", 2)
            new_view = TicketSettingsRolePickerView(self.parent, "req", type_id=tid, req_id=rid)
        await interaction.response.edit_message(content=new_view.status_text(), view=new_view)

    async def _on_role_select(self, interaction: discord.Interaction):
        target, _ = self._get_target_dict()
        if target is None:
            await interaction.response.send_message("対象が見つかりません。", ephemeral=True)
            return
        selected_ids = [int(v) for v in interaction.data.get("values", [])]
        if self.target_kind == "default":
            target["access_role_ids"] = selected_ids
            target["mention_role_id"] = selected_ids[0] if selected_ids else None
        else:
            target["role_ids"] = selected_ids
        self.parent.save_draft()
        await self.parent.refresh_settings_message(interaction.guild)
        await interaction.response.edit_message(content=self.status_text(), view=self)

    async def _on_user_select(self, interaction: discord.Interaction):
        target, _ = self._get_target_dict()
        if target is None:
            await interaction.response.send_message("対象が見つかりません。", ephemeral=True)
            return
        selected_ids = [int(v) for v in interaction.data.get("values", [])]
        if self.target_kind == "default":
            target["access_user_ids"] = selected_ids
        else:
            target["user_ids"] = selected_ids
        self.parent.save_draft()
        await self.parent.refresh_settings_message(interaction.guild)
        await interaction.response.edit_message(content=self.status_text(), view=self)

    async def _on_clear(self, interaction: discord.Interaction):
        target, _ = self._get_target_dict()
        if target is None:
            await interaction.response.send_message("対象が見つかりません。", ephemeral=True)
            return
        if self.target_kind == "default":
            target["access_role_ids"] = []
            target["access_user_ids"] = []
            target["mention_role_id"] = None
        else:
            target["role_ids"] = []
            target["user_ids"] = []
        self.parent.save_draft()
        await self.parent.refresh_settings_message(interaction.guild)
        await interaction.response.edit_message(content=self.status_text(), view=self)


class TicketSettingsRoleGroupSelect(discord.ui.Select):
    def __init__(self, parent: "TicketSettingsView", guild: discord.Guild):
        self.settings_view = parent
        options = [
            discord.SelectOption(
                label="🌐 全体デフォルト（パネル全体）",
                value="__default__",
                description="種類・要件に個別設定がない場合に使われる担当者",
            )
        ]
        for t in (parent.settings.get("types") or [])[:24]:
            t_emoji = resolve_ticket_emoji(guild, t.get("emoji", ""), bot=parent.cog.bot)
            try:
                options.append(discord.SelectOption(
                    label=f"📁 種類: {t.get('name', '無題')}"[:100],
                    value=t["id"],
                    description="この種類全体、または中の要件ごとにロール/人を設定",
                    emoji=t_emoji,
                ))
            except Exception:
                options.append(discord.SelectOption(
                    label=f"📁 種類: {t.get('name', '無題')}"[:100],
                    value=t["id"],
                    description="この種類全体、または中の要件ごとにロール/人を設定",
                ))
        super().__init__(
            placeholder="担当を設定する種類（または全体デフォルト）を選択",
            options=options,
            custom_id=f"ticket_role_group_{uuid.uuid4().hex[:8]}",
        )

    async def callback(self, interaction: discord.Interaction):
        val = self.values[0]
        if val == "__default__":
            view = TicketSettingsRolePickerView(self.settings_view, "default")
        else:
            view = TicketSettingsRolePickerView(self.settings_view, "type", type_id=val)
        await interaction.response.edit_message(content=view.status_text(), view=view)


class TicketSettingsRoleGroupView(discord.ui.View):
    def __init__(self, parent: "TicketSettingsView", guild: discord.Guild):
        super().__init__(timeout=300)
        self.add_item(TicketSettingsRoleGroupSelect(parent, guild))


class TicketSettingsEmbedModal(discord.ui.Modal):
    def __init__(self, parent: "TicketSettingsView"):
        super().__init__(title="埋め込み設定")
        self.parent = parent
        self.desc_input = discord.ui.TextInput(
            label="チケット作成後の埋め込み説明（タイトルは種類と要件が自動表示）",
            placeholder="例: order idと問題点が分かる説明または動画orスクショを撮って貼ってお待ちください",
            default=parent.settings.get("embed_description") or "",
            style=discord.TextStyle.paragraph,
            required=False,
            max_length=1500,
        )
        self.add_item(self.desc_input)

    async def on_submit(self, interaction: discord.Interaction):
        self.parent.settings["embed_description"] = self.desc_input.value.strip() or None
        self.parent.save_draft()
        await self.parent.refresh_settings_message(interaction.guild)
        await interaction.response.send_message("埋め込み設定を更新しました。", ephemeral=True)


class TicketSettingsRequirementModal(discord.ui.Modal):
    def __init__(self, parent: "TicketSettingsView", type_id: str):
        super().__init__(title="要件追加")
        self.parent = parent
        self.type_id = type_id
        self.name_input = discord.ui.TextInput(label="タイトル", placeholder="例: 商品交換-service replacement", max_length=100, required=True)
        self.emoji_input = discord.ui.TextInput(label="絵文字（:222: なども可）", placeholder="例: 🛒 または :222:", max_length=100, required=False)
        self.desc_input = discord.ui.TextInput(label="説明（任意）", style=discord.TextStyle.paragraph, max_length=100, required=False)
        self.add_item(self.name_input)
        self.add_item(self.emoji_input)
        self.add_item(self.desc_input)

    async def on_submit(self, interaction: discord.Interaction):
        raw_emoji = self.emoji_input.value.strip()
        if raw_emoji:
            m = re.fullmatch(r":([A-Za-z0-9_~]+):", raw_emoji)
            if m and resolve_ticket_emoji(interaction.guild, raw_emoji, bot=self.parent.cog.bot) is None:
                await interaction.response.send_message(
                    f"カスタム絵文字 `{raw_emoji}` がサーバーに見つかりません。", ephemeral=True
                )
                return

        target_type = next((t for t in self.parent.settings.get("types", []) if t.get("id") == self.type_id), None)
        if not target_type:
            await interaction.response.send_message("対象の種類が見つかりません。", ephemeral=True)
            return

        reqs = target_type.setdefault("requirements", [])
        if len(reqs) >= 25:
            await interaction.response.send_message("1つの種類につき要件は最大25個までです。", ephemeral=True)
            return

        reqs.append({
            "id": uuid.uuid4().hex[:8],
            "name": self.name_input.value.strip(),
            "description": self.desc_input.value.strip() or "",
            "emoji": raw_emoji or "📝",
            "role_ids": [],
            "user_ids": [],
        })
        self.parent.save_draft()
        await self.parent.refresh_settings_message(interaction.guild)
        await interaction.response.send_message(
            f"種類「{target_type.get('name', '無題')}」に要件「{self.name_input.value.strip()}」を追加しました。",
            ephemeral=True,
        )


class TicketRequirementSelectTypeSelect(discord.ui.Select):
    def __init__(self, parent: "TicketSettingsView", guild: discord.Guild):
        self.settings_view = parent
        options = []
        for t in (parent.settings.get("types") or [])[:25]:
            t_emoji = resolve_ticket_emoji(guild, t.get("emoji", ""), bot=parent.cog.bot)
            try:
                options.append(discord.SelectOption(
                    label=t.get("name", "無題")[:100],
                    value=t["id"],
                    description=f"現在の要件数: {len(t.get('requirements', []))}件",
                    emoji=t_emoji,
                ))
            except Exception:
                options.append(discord.SelectOption(
                    label=t.get("name", "無題")[:100],
                    value=t["id"],
                    description=f"現在の要件数: {len(t.get('requirements', []))}件",
                ))
        super().__init__(
            placeholder="要件を追加する種類を選択してください",
            options=options,
            custom_id=f"ticket_req_pick_type_{uuid.uuid4().hex[:8]}",
        )

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.send_modal(TicketSettingsRequirementModal(self.settings_view, self.values[0]))


class TicketRequirementSelectTypeView(discord.ui.View):
    def __init__(self, parent: "TicketSettingsView", guild: discord.Guild):
        super().__init__(timeout=180)
        self.add_item(TicketRequirementSelectTypeSelect(parent, guild))


class TicketSettingsRequirementsRemoveSelect(discord.ui.Select):
    def __init__(self, parent: "TicketSettingsView", type_id: str, options):
        self.settings_view = parent
        self.type_id = type_id
        super().__init__(placeholder="削除する要件を選択", options=options, custom_id=f"ticket_settings_req_remove_{uuid.uuid4().hex[:8]}")

    async def callback(self, interaction: discord.Interaction):
        req_id = self.values[0]
        target_type = next((t for t in self.settings_view.settings.get("types", []) if t.get("id") == self.type_id), None)
        if not target_type:
            await interaction.response.edit_message(content="種類が見つかりません。", view=None)
            return
        reqs = target_type.get("requirements", [])
        idx = next((i for i, r in enumerate(reqs) if r.get("id") == req_id), None)
        if idx is not None:
            removed = reqs.pop(idx)
            self.settings_view.save_draft()
            await self.settings_view.refresh_settings_message(interaction.guild)
            await interaction.response.edit_message(content=f"要件「{removed.get('name', '')}」を削除しました。", view=None)
        else:
            await interaction.response.edit_message(content="削除に失敗しました。", view=None)


class TicketSettingsRequirementsRemoveTypeSelect(discord.ui.Select):
    def __init__(self, parent: "TicketSettingsView", guild: discord.Guild):
        self.settings_view = parent
        options = []
        for t in (parent.settings.get("types") or []):
            if t.get("requirements"):
                t_emoji = resolve_ticket_emoji(guild, t.get("emoji", ""), bot=parent.cog.bot)
                try:
                    options.append(discord.SelectOption(
                        label=t.get("name", "無題")[:100],
                        value=t["id"],
                        description=f"要件数: {len(t['requirements'])}件",
                        emoji=t_emoji,
                    ))
                except Exception:
                    options.append(discord.SelectOption(
                        label=t.get("name", "無題")[:100],
                        value=t["id"],
                        description=f"要件数: {len(t['requirements'])}件",
                    ))
        super().__init__(
            placeholder="要件を削除する種類を選択",
            options=options[:25],
            custom_id=f"ticket_req_remove_type_{uuid.uuid4().hex[:8]}",
        )

    async def callback(self, interaction: discord.Interaction):
        type_id = self.values[0]
        t_obj = next((t for t in self.settings_view.settings.get("types", []) if t.get("id") == type_id), None)
        if not t_obj or not t_obj.get("requirements"):
            await interaction.response.edit_message(content="削除できる要件がありません。", view=None)
            return
        options = []
        for i, r in enumerate(t_obj["requirements"][:25]):
            r_emoji = resolve_ticket_emoji(interaction.guild, r.get("emoji", ""), bot=self.settings_view.cog.bot)
            try:
                options.append(discord.SelectOption(
                    label=f"{i+1}. {r.get('name', '無題')}"[:100],
                    value=r["id"],
                    emoji=r_emoji,
                ))
            except Exception:
                options.append(discord.SelectOption(
                    label=f"{i+1}. {r.get('name', '無題')}"[:100],
                    value=r["id"],
                ))
        view = TicketSettingsRequirementsRemoveView(self.settings_view, options, type_id=type_id)
        await interaction.response.edit_message(content=f"種類「{t_obj.get('name', '無題')}」から削除する要件を選択してください。", view=view)


class TicketSettingsRequirementsRemoveView(discord.ui.View):
    def __init__(self, parent: "TicketSettingsView", options=None, *, type_id: str = None, guild: discord.Guild = None):
        super().__init__(timeout=120)
        if type_id is not None and options is not None:
            self.add_item(TicketSettingsRequirementsRemoveSelect(parent, type_id, options))
        elif guild is not None:
            self.add_item(TicketSettingsRequirementsRemoveTypeSelect(parent, guild))


class TicketSettingsTypeRemoveSelect(discord.ui.Select):
    def __init__(self, parent: "TicketSettingsView", guild: discord.Guild):
        self.settings_view = parent
        options = []
        for t in (parent.settings.get("types") or [])[:25]:
            t_emoji = resolve_ticket_emoji(guild, t.get("emoji", ""), bot=parent.cog.bot)
            try:
                options.append(discord.SelectOption(
                    label=t.get("name", "無題")[:100],
                    value=t["id"],
                    description=f"中の要件数: {len(t.get('requirements', []))}件",
                    emoji=t_emoji,
                ))
            except Exception:
                options.append(discord.SelectOption(
                    label=t.get("name", "無題")[:100],
                    value=t["id"],
                    description=f"中の要件数: {len(t.get('requirements', []))}件",
                ))
        super().__init__(
            placeholder="削除する種類を選択",
            options=options,
            custom_id=f"ticket_type_remove_{uuid.uuid4().hex[:8]}",
        )

    async def callback(self, interaction: discord.Interaction):
        tid = self.values[0]
        types = self.settings_view.settings.get("types", [])
        idx = next((i for i, t in enumerate(types) if t.get("id") == tid), None)
        if idx is not None:
            removed = types.pop(idx)
            self.settings_view.save_draft()
            await self.settings_view.refresh_settings_message(interaction.guild)
            await interaction.response.edit_message(content=f"種類「{removed.get('name', '')}」を削除しました。", view=None)
        else:
            await interaction.response.edit_message(content="削除に失敗しました。", view=None)


class TicketSettingsTypeRemoveView(discord.ui.View):
    def __init__(self, parent: "TicketSettingsView", guild: discord.Guild):
        super().__init__(timeout=120)
        self.add_item(TicketSettingsTypeRemoveSelect(parent, guild))


class TicketSettingsView(discord.ui.View):
    def __init__(self, cog, user_id, guild_id, settings=None):
        super().__init__(timeout=1800)
        self.cog = cog
        self.user_id = user_id
        self.guild_id = guild_id
        self.root_interaction = None
        if settings is None:
            settings = get_guild_draft(guild_id)
        self.settings = settings
        self.add_item(TicketSettingsCategorySelect(self, row=0))
        self.add_item(TicketSettingsArchiveSelect(self, row=1))

    def save_draft(self):
        update_guild_draft(self.guild_id, self.settings)

    async def refresh_settings_message(self, guild: discord.Guild):
        if self.root_interaction is None:
            return
        embed = build_ticket_settings_embed(self.settings, guild, self.cog.bot)
        try:
            await self.root_interaction.edit_original_response(embed=embed, view=self)
        except discord.HTTPException:
            pass

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("この設定は実行者本人のみ操作できます。", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="パネル設定", style=discord.ButtonStyle.secondary, emoji="📝", row=2)
    async def panel_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        view = TicketSettingsTypeMenuView(self, interaction.guild)
        await interaction.response.send_message(
            "種類を選択して設定を入れるか、「新規種類を作成」から種類を作成してください。",
            view=view,
            ephemeral=True,
        )

    @discord.ui.button(label="ロール設定", style=discord.ButtonStyle.secondary, emoji="🔔", row=2)
    async def role_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        view = TicketSettingsRoleGroupView(self, interaction.guild)
        await interaction.response.send_message(
            "担当ロール・担当者を設定する種類（または全体デフォルト）を選択してください。",
            view=view,
            ephemeral=True,
        )

    @discord.ui.button(label="埋め込み設定", style=discord.ButtonStyle.secondary, emoji="🖼️", row=2)
    async def embed_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(TicketSettingsEmbedModal(self))

    @discord.ui.button(label="要件追加", style=discord.ButtonStyle.success, emoji="➕", row=2)
    async def req_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        types = self.settings.get("types") or []
        if not types:
            await interaction.response.send_message(
                "先に「パネル設定」から種類を作成してください。", ephemeral=True
            )
            return
        view = TicketRequirementSelectTypeView(self, interaction.guild)
        await interaction.response.send_message("どの種類に要件を追加しますか？", view=view, ephemeral=True)

    @discord.ui.button(label="要件削除", style=discord.ButtonStyle.danger, emoji="🗑️", row=3)
    async def req_remove_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        types = self.settings.get("types") or []
        if not any(t.get("requirements") for t in types):
            await interaction.response.send_message("削除できる要件がありません。", ephemeral=True)
            return
        view = TicketSettingsRequirementsRemoveView(self, guild=interaction.guild)
        await interaction.response.send_message("要件を削除する種類を選択してください。", view=view, ephemeral=True)

    @discord.ui.button(label="種類削除", style=discord.ButtonStyle.danger, emoji="❌", row=3)
    async def type_remove_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        types = self.settings.get("types") or []
        if not types:
            await interaction.response.send_message("削除できる種類がありません。", ephemeral=True)
            return
        view = TicketSettingsTypeRemoveView(self, interaction.guild)
        await interaction.response.send_message("削除する種類を選択してください。", view=view, ephemeral=True)

    @discord.ui.button(label="✅ パネルを作成", style=discord.ButtonStyle.success, emoji="✅", row=4)
    async def create_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        s = self.settings
        if not s.get("category_id"):
            await interaction.response.send_message("カテゴリーを設定してください。", ephemeral=True)
            return

        types = s.get("types") or []
        if not types:
            await interaction.response.send_message("「パネル設定」から種類を1つ以上作成してください。", ephemeral=True)
            return

        if not any(t.get("requirements") for t in types):
            await interaction.response.send_message("少なくとも1つの種類に要件を追加してください。", ephemeral=True)
            return

        has_default_assignee = bool(
            s.get("mention_role_id") or s.get("access_role_ids") or s.get("access_user_ids")
        )
        has_type_or_req_assignee = any(
            t.get("role_ids") or t.get("user_ids") or any(r.get("role_ids") or r.get("user_ids") for r in t.get("requirements", []))
            for t in types
        )
        if not (has_default_assignee or has_type_or_req_assignee):
            await interaction.response.send_message("「ロール設定」から担当ロールまたは担当者を設定してください。", ephemeral=True)
            return

        category = interaction.guild.get_channel(s["category_id"])
        if not isinstance(category, discord.CategoryChannel):
            await interaction.response.send_message(
                "設定されたカテゴリーが見つかりません。選び直してください。", ephemeral=True
            )
            return

        panel_id = s.get("panel_id")
        existing_panel = None
        if panel_id and panel_id in self.cog.ticket_panels:
            existing_panel = self.cog.ticket_panels[panel_id]

        if existing_panel is None:
            panel_id = uuid.uuid4().hex[:10]

        panel_data = {
            "id": panel_id,
            "creator_id": interaction.user.id,
            "mode": s.get("mode", "multi"),
            "button_label": s.get("button_label", "🎫 チケットを作成"),
            "max_tickets": s.get("max_tickets", 1),
            "mention_role_id": s.get("mention_role_id"),
            "embed_title": s.get("embed_title"),
            "embed_description": s.get("embed_description"),
            "welcome_message": s.get("welcome_message"),
            "delete_permission": s.get("delete_permission", "admin"),
            "category_id": s["category_id"],
            "archive_channel_id": s.get("archive_channel_id"),
            "channel_id": s.get("panel_channel_id") or interaction.channel.id,
            "message_id": s.get("panel_message_id"),
            "panel_title": s.get("panel_title"),
            "panel_description": s.get("panel_description"),
            "types": types,
            "requirements": s.get("requirements") or [],
            "access_role_ids": list(s.get("access_role_ids") or []),
            "access_user_ids": list(s.get("access_user_ids") or []),
        }
        self.cog.ticket_panels[panel_id] = panel_data

        layout = build_ticket_panel_layout(
            s.get("panel_title"), s.get("panel_description"),
            s.get("requirements") or [], s.get("max_tickets", 1), None,
            types=types, guild=interaction.guild, cog=self.cog, panel_id=panel_id,
        )

        target_channel_id = panel_data.get("channel_id")
        target_message_id = panel_data.get("message_id")
        edited = False
        if target_channel_id and target_message_id:
            ch = interaction.guild.get_channel(target_channel_id)
            if isinstance(ch, discord.TextChannel):
                try:
                    msg = await ch.fetch_message(target_message_id)
                    await edit_panel_message(msg, layout)
                    edited = True
                except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                    edited = False

        if not edited:
            try:
                message = await interaction.channel.send(view=layout, allowed_mentions=NO_PING)
            except discord.HTTPException as e:
                await interaction.response.send_message(f"パネル作成に失敗しました: {e}", ephemeral=True)
                return
            panel_data["channel_id"] = interaction.channel.id
            panel_data["message_id"] = message.id

        self.cog.ticket_panels[panel_id] = panel_data

        self.settings["panel_id"] = panel_id
        self.settings["panel_channel_id"] = panel_data["channel_id"]
        self.settings["panel_message_id"] = panel_data["message_id"]
        self.save_draft()
        await self.refresh_settings_message(interaction.guild)

        data = load_ticket_panel_data()
        data[panel_id] = panel_data
        save_ticket_panel_data(data)

        if edited:
            await interaction.response.send_message("✅ 既存パネルを更新しました。", ephemeral=True)
        else:
            await interaction.response.send_message(
                "✅ チケットパネルを作成しました。\n"
                "（削除されても、同じ画面から「✅ パネルを作成」を再度押せば再作成できます）",
                ephemeral=True
            )


_vouch_repost_locks = {}
_vouch_repost_channels = set()


async def refresh_vouch_panel_to_bottom(cog, guild, panel_id):
    panel = cog.vouch_panels.get(str(panel_id))
    if not panel:
        return
    channel_id = panel.get("channel_id") or panel.get("panel_channel_id")
    if not channel_id:
        return
    channel = guild.get_channel(int(channel_id))
    if not isinstance(channel, discord.TextChannel):
        return
    lock = _vouch_repost_locks.setdefault(str(panel_id), asyncio.Lock())
    async with lock:
        _vouch_repost_channels.add(channel.id)
        try:
            old_id = panel.get("message_id") or panel.get("panel_message_id")
            old_message = None
            if old_id:
                try:
                    old_message = await channel.fetch_message(int(old_id))
                except discord.HTTPException:
                    old_message = None
            layout = build_vouch_panel_layout(cog, guild, str(panel_id), panel)
            new_message = await channel.send(view=layout, allowed_mentions=NO_PING)
            panel["message_id"] = new_message.id
            panel.pop("panel_message_id", None)
            save_vouch_panel_data(cog.vouch_panels)
            if old_message:
                try:
                    await old_message.delete()
                except discord.HTTPException:
                    pass
        except Exception as error:
            print(f"[Vouch] Repost error ({panel_id}): {error}")
        finally:
            _vouch_repost_channels.discard(channel.id)


def save_vouch_panel_data(data: dict):
    """Vouch PanelのデータをJSONに保存する。"""
    try:
        with open("vouch_panels.json", "w", encoding="utf-8") as f:
            json.dump(
                data,
                f,
                ensure_ascii=False,
                indent=4
            )
    except Exception as e:
        print(f"[Vouch Panel] 保存エラー: {e}")


# ==================== VOUCH PANEL (COMPLETE) ====================
# Required existing project objects:
#   load_json, build_panel_layout, NO_PING
# Imports required:
#   import discord
#   import json
#   import re
#
# IMPORTANT:
# Set VOUCH_PANEL_DATA_FILE to the SAME JSON file used by your
# existing Vouch Panel loader. Do not create a second data file.

VOUCH_PANEL_DATA_FILE = "vouch_panels.json"
VENDING_DATA_FILE = "vending_data.json"
_vouch_order_locks = {}

VENDING_ORDER_FILES = (
    "vending_orders.json",
    "orders.json",
    "vending_data.json",
    "vending.json",
    "Cogs/vending_orders.json",
)


def save_vouch_panel_data(data: dict):
    """Save Vouch panel data and its counter."""
    try:
        with open(VOUCH_PANEL_DATA_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=4)
    except Exception as e:
        print(f"[Vouch Panel] Save error: {e}")


def _normalize_order_id(order_id: str) -> str:
    return re.sub(r"[^A-Za-z0-9]", "", (order_id or "")).upper()


def lookup_vm_order(order_id: str) -> dict | None:
    """Find a VM Order ID in the supported vending JSON formats."""
    target = _normalize_order_id(order_id)
    if not target:
        return None

    for path in VENDING_ORDER_FILES:
        data = load_json(path)
        if not isinstance(data, dict):
            continue

        # vending_data.json may be structured as {vm_id: {orders: {...}}}
        for vm_id, vm_data in data.items():
            if not isinstance(vm_data, dict):
                continue

            orders = vm_data.get("orders")
            if isinstance(orders, dict):
                for key, order in orders.items():
                    if not isinstance(order, dict):
                        continue
                    oid = (
                        order.get("vm_order_id")
                        or order.get("order_id")
                        or order.get("id")
                        or key
                    )
                    if _normalize_order_id(str(oid)) == target:
                        qty = order.get("quantity") or order.get("qty") or 1
                        try:
                            qty = max(1, int(qty))
                        except (TypeError, ValueError):
                            qty = 1
                        return {
                            "order_id": str(oid),
                            "product_name": str(
                                order.get("product_name")
                                or order.get("item_name")
                                or order.get("name")
                                or "不明"
                            ),
                            "quantity": qty,
                            "vm_id": str(vm_id),
                            "user_id": str(order.get("user_id") or ""),
                            "vouch_submitted": bool(order.get("vouch_submitted", False)),
                            "delivery_status": str(order.get("delivery_status") or ""),
                            "order_data": order,
                            "staff_id": None,
                        }

        # Also support {orders: {...}}, {vm_orders: {...}}, or direct mappings.
        mappings = []
        if isinstance(data.get("orders"), dict):
            mappings.append(data["orders"])
        if isinstance(data.get("vm_orders"), dict):
            mappings.append(data["vm_orders"])
        mappings.append(data)

        for mapping in mappings:
            for key, order in mapping.items():
                if not isinstance(order, dict):
                    continue
                oid = (
                    order.get("order_id")
                    or order.get("vm_order_id")
                    or order.get("id")
                    or key
                )
                if _normalize_order_id(str(oid)) != target:
                    continue

                qty = (
                    order.get("quantity")
                    or order.get("qty")
                    or order.get("count")
                    or 1
                )
                try:
                    qty = max(1, int(qty))
                except (TypeError, ValueError):
                    qty = 1

                return {
                    "order_id": str(oid),
                    "product_name": str(
                        order.get("product_name")
                        or order.get("item_name")
                        or order.get("name")
                        or order.get("product")
                        or f"VM Order {oid}"
                    ),
                    "quantity": qty,
                    "vm_id": None,
                    "staff_id": None,
                }

    return None


def _parse_emoji_token(
    guild: discord.Guild,
    name: str,
    bot=None,
) -> tuple[str, discord.PartialEmoji | None]:
    """Resolve a custom emoji by name, with a Unicode fallback."""
    emoji = discord.utils.get(guild.emojis, name=name)

    if emoji is None and bot is not None:
        emoji = discord.utils.get(bot.emojis, name=name)

    if emoji is not None:
        partial = discord.PartialEmoji(
            name=emoji.name,
            id=emoji.id,
            animated=emoji.animated,
        )
        return str(partial), partial

    return ("⭐" if "star" in name else "🛍️"), None


async def _deliver_vending_order_after_vouch(
    bot: commands.Bot,
    interaction: discord.Interaction,
    order_id: str,
    vouch_message: discord.Message,
) -> tuple[bool, str]:
    """Record the Vouch and deliver the stored product once, by DM."""
    data = load_json(VENDING_DATA_FILE)
    target = _normalize_order_id(order_id)
    found_vm = None
    found_order = None
    for vm_id, vm_data in data.items():
        if not isinstance(vm_data, dict):
            continue
        orders = vm_data.get("orders", {})
        if not isinstance(orders, dict):
            continue
        for key, order in orders.items():
            if not isinstance(order, dict):
                continue
            oid = order.get("vm_order_id") or order.get("order_id") or key
            if _normalize_order_id(str(oid)) == target:
                found_vm, found_order = vm_data, order
                break
        if found_order:
            break

    if not found_order:
        return False, "注文データを再確認できませんでした。管理者に連絡してください。"
    if str(found_order.get("user_id") or "") != str(interaction.user.id):
        return False, "このOrder IDはあなたの購入ではありません。"
    if found_order.get("vouch_submitted"):
        return False, "この注文の実績は既に投稿されています。"

    # Save proof status before attempting delivery, preventing repeated Vouch
    # submissions from triggering duplicate product delivery.
    previous_delivery_status = str(found_order.get("delivery_status") or "")
    found_order["vouch_submitted"] = True
    found_order["vouch_message_id"] = vouch_message.id
    found_order["vouch_channel_id"] = vouch_message.channel.id
    found_order["vouch_submitted_by"] = str(interaction.user.id)

    if previous_delivery_status == "delivered":
        save_json(VENDING_DATA_FILE, data)
        return True, "実績を記録しました。商品は既に配達済みです。"
    if previous_delivery_status != "awaiting_vouch":
        save_json(VENDING_DATA_FILE, data)
        return False, (
            "実績は記録しましたが、この注文は自動配達待ち状態ではありません。"
            "二重配達防止のため自動送信していません。管理者に確認してください。"
        )

    found_order["delivery_status"] = "delivering"
    save_json(VENDING_DATA_FILE, data)

    content = str(found_order.get("content") or "なし")
    product_name = str(found_order.get("product_name") or "商品")
    quantity = int(found_order.get("quantity") or 1)
    price = int(found_order.get("price") or 0)
    price_display = "0円" if price == 0 else f"{price}円"
    payment_method = str(found_order.get("payment_method") or ("無料クーポン" if price == 0 else "PayPay"))
    created_at = str(found_order.get("created_at") or "")
    purchase_message = str(found_order.get("purchase_message_text") or "").strip()
    product_link = str(found_order.get("product_link") or "").strip()
    support_message = str(found_order.get("support_message") or "").strip()

    delivery_lines = [
        f"**商品名:** {product_name}（{quantity}個 / {price_display}）",
        f"**決済方法:** {payment_method}",
        "", "**VM Order ID**", f"`{order_id}`", "", "**内容**",
    ]
    if purchase_message:
        delivery_lines.append(purchase_message)
    delivery_lines.append(f"`{content}`")
    if product_link:
        delivery_lines.extend(["", "**商品リンク:**", product_link])
    if support_message:
        delivery_lines.extend(["", "**サポート**", support_message])
    if created_at:
        delivery_lines.extend(["", f"-# {created_at}"])

    copy_product = discord.ui.Button(
        label="商品コピー", style=discord.ButtonStyle.secondary, emoji="📋"
    )
    copy_order = discord.ui.Button(
        label="VM IDコピー", style=discord.ButtonStyle.secondary, emoji="🆔"
    )

    async def copy_product_callback(inter: discord.Interaction):
        if inter.user.id != interaction.user.id:
            await inter.response.send_message("購入者本人のみ使用できます。", ephemeral=True)
            return
        await inter.response.send_message(content, ephemeral=True)

    async def copy_order_callback(inter: discord.Interaction):
        if inter.user.id != interaction.user.id:
            await inter.response.send_message("購入者本人のみ使用できます。", ephemeral=True)
            return
        await inter.response.send_message(order_id, ephemeral=True)

    copy_product.callback = copy_product_callback
    copy_order.callback = copy_order_callback
    delivery_layout = build_panel_layout(
        "🛍️ 商品をお届けします",
        "\n".join(delivery_lines),
        color=discord.Color.green(),
        items=[copy_product, copy_order],
        footer="商品のお届け",
    )

    try:
        dm_message = await interaction.user.send(
            view=delivery_layout, allowed_mentions=NO_PING
        )
    except Exception as e:
        found_order["delivery_status"] = "delivery_failed"
        found_order["delivery_error"] = str(e)[:500]
        save_json(VENDING_DATA_FILE, data)
        return False, "実績は記録しましたがDMを送れませんでした。DMを受信できる設定にして管理者に連絡してください。"

    found_order["delivery_status"] = "delivered"
    found_order["delivered_at"] = datetime.datetime.now(pytz.timezone("Asia/Tokyo")).strftime("%Y/%m/%d %H:%M:%S(JST)")
    found_order["delivery_dm_message_id"] = dm_message.id
    found_order.pop("delivery_error", None)
    save_json(VENDING_DATA_FILE, data)
    return True, "実績を確認しました。商品をDMにお届けしました！"


# ==================== VOUCH SUBMISSION ====================

async def _send_vouch_from_modal(
    cog,
    interaction: discord.Interaction,
    panel_id: str,
    *,
    mode: str,
    product_name: str,
    quantity: int,
    stars_raw: str,
    impression_raw: str,
    order_id: str | None = None,
):
    panel = cog.vouch_panels.get(panel_id)

    if not panel or not interaction.guild:
        await interaction.response.send_message(
            "パネルが見つかりません。",
            ephemeral=True,
        )
        return

    stars_digits = re.findall(r"[1-5]", str(stars_raw or ""))
    if not stars_digits:
        await interaction.response.send_message(
            "評価を選択してください。",
            ephemeral=True,
        )
        return

    stars = int(stars_digits[0])

    dest = interaction.guild.get_channel(int(panel["destination_id"]))
    if not isinstance(dest, discord.TextChannel):
        await interaction.response.send_message(
            "実績送信先チャンネルが見つかりません。",
            ephemeral=True,
        )
        return

    # Count is the last successfully used Vouch number.
    # No.1, No.2, No.3 ... No.111 ... No.112
    current_count = int(panel.get("count", 0) or 0)
    vouch_no = current_count + 1

    bot = cog.bot if cog else None
    vouche_token, _ = _parse_emoji_token(
        interaction.guild, "vouche", bot=bot
    )
    star_token, _ = _parse_emoji_token(
        interaction.guild, "star_icon_star", bot=bot
    )
    stars_line = " ".join([star_token] * stars)

    order_line = (
        f"🧾 **Order ID:** `{order_id}`\n"
        if order_id else ""
    )

    # Build the Vouch card through the shared Components V2 Container builder.
    details = (
        f"👤 **実績投稿者:** {interaction.user.mention}\n"
        f"🛒 **商品名:** {product_name} × {quantity}\n"
        f"{order_line}"
        f"✍️ **感想文:** {impression_raw.strip()}"
    )
    result_view = build_panel_layout(
        None,
        None,
        color=discord.Color.gold(),
        container_blocks=[
            discord.ui.Section(
                discord.ui.TextDisplay(
                    f"# {vouche_token} Vouch No.{vouch_no}\n{stars_line}"
                ),
                accessory=discord.ui.Thumbnail(
                    interaction.user.display_avatar.url
                ),
            ),
            discord.ui.TextDisplay("-# ご購入ありがとうございました！"),
            discord.ui.Separator(),
            discord.ui.TextDisplay(details),
            discord.ui.Separator(),
            discord.ui.TextDisplay("Developer @katsuchiyan06038"),
        ],
        include_dev_footer=False,
    )

    # Posting the Vouch and delivering the product can take longer than
    # Discord's 3-second initial interaction deadline. Acknowledge first.
    await interaction.response.defer(ephemeral=True, thinking=True)
    try:
        sent_message = await dest.send(
            view=result_view,
            allowed_mentions=NO_PING,
        )
    except discord.HTTPException as e:
        await interaction.followup.send(
            f"実績の送信に失敗しました: {e}",
            ephemeral=True,
        )
        return

    # Only increase and save the number after Discord accepted the post.
    panel["count"] = vouch_no
    panel.pop("use_111_start", None)
    save_vouch_panel_data(cog.vouch_panels)

    counter_id = panel.get("counter_id")
    if counter_id:
        counter = interaction.guild.get_channel(int(counter_id))
        if isinstance(counter, discord.TextChannel):
            try:
                base_name = panel.get("counter_base_name", counter.name)
                await counter.edit(
                    name=f"{base_name} -{vouch_no}"[:100]
                )
            except discord.HTTPException:
                pass

    if order_id:
        delivered, delivery_message = await _deliver_vending_order_after_vouch(
            cog.bot, interaction, order_id, sent_message
        )
        await interaction.followup.send(
            f"✅ Vouch No.{vouch_no} を送信しました。\n{delivery_message}",
            ephemeral=True,
        )
    else:
        await interaction.followup.send(
            f"✅ Vouch No.{vouch_no} を送信しました。",
            ephemeral=True,
        )


# ==================== ID MODAL ====================

class VouchIdModal(discord.ui.Modal):
    def __init__(self, cog, panel_id: str):
        super().__init__(title="実績を記入")
        self.cog = cog
        self.panel_id = panel_id

        self.order_id = discord.ui.TextInput(
            placeholder="例：AA-7K3QZ9XM4TPD",
            required=True,
            max_length=100,
        )
        self.add_item(
            discord.ui.Label(
                text="Order IDを記入",
                description="購入時に届いたOrder IDを入力してください。",
                component=self.order_id,
            )
        )

        self.rating = discord.ui.RadioGroup(
            options=[
                discord.RadioGroupOption(
                    label="⭐" * i,
                    value=str(i),
                )
                for i in range(1, 6)
            ],
            required=True,
        )
        self.add_item(
            discord.ui.Label(
                text="⭐評価1～5",
                description="商品に付ける星の数を選択してください。",
                component=self.rating,
            )
        )

        self.impression = discord.ui.TextInput(
            placeholder="例：発送が早く、無事に商品を受け取れました。",
            style=discord.TextStyle.paragraph,
            required=True,
            max_length=500,
        )
        self.add_item(
            discord.ui.Label(
                text="感想",
                component=self.impression,
            )
        )

    async def on_submit(self, interaction: discord.Interaction):
        raw_oid = self.order_id.value.strip()
        normalized_oid = _normalize_order_id(raw_oid)
        lock = _vouch_order_locks.setdefault(normalized_oid, asyncio.Lock())

        async with lock:
            vm_order = lookup_vm_order(raw_oid)

            if not vm_order:
                await interaction.response.send_message(
                    f"VM Order ID `{raw_oid}` に一致する商品が見つかりませんでした。"
                    " Vending.py の注文データを確認するか「手動で記入」をご利用ください。",
                    ephemeral=True,
                )
                return

            if vm_order.get("user_id") and vm_order["user_id"] != str(interaction.user.id):
                await interaction.response.send_message(
                    "このOrder IDはあなたの購入ではありません。購入者本人のIDを入力してください。",
                    ephemeral=True,
                )
                return

            if vm_order.get("vouch_submitted"):
                await interaction.response.send_message(
                    "この注文の実績は既に投稿されています。商品配達の二重実行も防止されています。",
                    ephemeral=True,
                )
                return

            await _send_vouch_from_modal(
                self.cog,
                interaction,
                self.panel_id,
                mode="id",
                product_name=vm_order["product_name"],
                quantity=vm_order["quantity"],
                stars_raw=self.rating.value,
                impression_raw=self.impression.value,
                order_id=vm_order["order_id"],
            )


# ==================== MANUAL MODAL ====================

class VouchManualModal(discord.ui.Modal):
    def __init__(self, cog, panel_id: str):
        super().__init__(title="実績を記入")
        self.cog = cog
        self.panel_id = panel_id

        self.product_name = discord.ui.TextInput(
            placeholder="例：ご購入した商品名",
            required=True,
            max_length=100,
        )
        self.add_item(
            discord.ui.Label(
                text="商品名を記入",
                component=self.product_name,
            )
        )

        self.rating = discord.ui.RadioGroup(
            options=[
                discord.RadioGroupOption(
                    label="⭐" * i,
                    value=str(i),
                )
                for i in range(1, 6)
            ],
            required=True,
        )
        self.add_item(
            discord.ui.Label(
                text="⭐評価1～5",
                description="商品に付ける星の数を選択してください。",
                component=self.rating,
            )
        )

        self.impression = discord.ui.TextInput(
            placeholder="例：発送が早く、無事に商品を受け取れました。",
            style=discord.TextStyle.paragraph,
            required=True,
            max_length=500,
        )
        self.add_item(
            discord.ui.Label(
                text="感想",
                component=self.impression,
            )
        )

    async def on_submit(self, interaction: discord.Interaction):
        await _send_vouch_from_modal(
            self.cog,
            interaction,
            self.panel_id,
            mode="manual",
            product_name=self.product_name.value.strip(),
            quantity=1,
            stars_raw=self.rating.value,
            impression_raw=self.impression.value,
        )


# ==================== PERSISTENT VOUCH VIEW ====================

class VouchView(discord.ui.View):
    def __init__(self, cog, panel_id: str):
        super().__init__(timeout=None)
        self.cog = cog
        self.panel_id = str(panel_id)

        self.by_id_button.custom_id = f"vouch_by_id_{self.panel_id}"
        self.manual_button.custom_id = f"vouch_manual_{self.panel_id}"

    @discord.ui.button(
        label="📝IDから記入",
        style=discord.ButtonStyle.success,
        custom_id="vouch_by_id_default",
    )
    async def by_id_button(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button,
    ):
        await interaction.response.send_modal(
            VouchIdModal(self.cog, self.panel_id)
        )

    @discord.ui.button(
        label="📝手動で記入",
        style=discord.ButtonStyle.primary,
        custom_id="vouch_manual_default",
    )
    async def manual_button(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button,
    ):
        await interaction.response.send_modal(
            VouchManualModal(self.cog, self.panel_id)
        )


# ==================== VOUCH PANEL LAYOUT ====================

def build_vouch_panel_layout(
    cog,
    guild: discord.Guild,
    panel_id: str,
    panel: dict,
):
    view = VouchView(cog, str(panel_id))
    desc = panel.get("description", "").strip()

    # Keep using the project's shared Components V2 panel builder.
    return build_panel_layout(
        panel.get("title", "実績記入パネル"),
        desc,
        color=discord.Color.gold(),
        view=view,
        footer=f"Vouch Panel: {panel_id} | 固定メッセージ有効",
        timeout=None,
    )


# ==================== PERSISTENT VIEW REGISTRATION ====================
# Call this after cog.vouch_panels has been loaded from its JSON file.
# If the Cog already has cog_load(), add this loop to that existing method;
# do not define a second cog_load().

def register_vouch_persistent_views(cog):
    for panel_id in cog.vouch_panels.keys():
        cog.bot.add_view(VouchView(cog, str(panel_id)))
        print(f"[Vouch] Persistent View registered: {panel_id}")


# =========================================================
# STATUS PANEL
# =========================================================

def status_embed(guild, staff_list):
    colors = {"対応不可": discord.Color.red(), "対応遅延": discord.Color.orange(), "対応可能": discord.Color.green()}
    priority = {"対応不可": 0, "対応遅延": 1, "対応可能": 2}
    if staff_list:
        worst = min(staff_list, key=lambda s: priority.get(s["status"], 3))
        color = colors.get(worst["status"], discord.Color.blurple())
    else:
        color = discord.Color.blurple()
    embed = discord.Embed(title="対応状況", color=color)
    if not staff_list:
        embed.description = "登録されているスタッフがいません。"
        return embed
    lines = []
    for staff in staff_list:
        member = guild.get_member(staff["user_id"])
        mention = member.mention if member else f"<@{staff['user_id']}>"
        lines.append(
            f"# {mention}\n"
            f"現在の状態\n"
            f"**{staff['emoji']} {staff['status']}**\n"
            f"一言\n"
            f"{staff['message'] or '設定なし'}"
        )
    embed.description = "\n\n".join(lines)
    return embed


def build_status_layout(guild, staff_list, view=None, description=None):
    colors = {"対応不可": discord.Color.red(), "対応遅延": discord.Color.orange(), "対応可能": discord.Color.green()}
    priority = {"対応不可": 0, "対応遅延": 1, "対応可能": 2}
    if staff_list:
        worst = min(staff_list, key=lambda s: priority.get(s["status"], 3))
        color = colors.get(worst["status"], discord.Color.blurple())
    else:
        color = discord.Color.blurple()
    if not staff_list:
        body = "登録されているスタッフがいません。"
    else:
        lines = []
        for staff in staff_list:
            member = guild.get_member(staff["user_id"])
            mention = member.mention if member else f"<@{staff['user_id']}>"
            lines.append(
                f"## {mention}\n"
                f"現在の状態\n"
                f"**{staff['emoji']} {staff['status']}**\n"
                f"一言\n"
                f"{staff['message'] or '設定なし'}"
            )
        body = "\n\n".join(lines)
    if description:
        body = f"{description}\n\n{body}"
    return build_panel_layout("対応状況", body, color=color, view=view)


class StatusMessageModal(discord.ui.Modal):
    def __init__(self, cog, panel_id, user_id):
        super().__init__(title="一言を変更")
        self.cog = cog
        self.panel_id = panel_id
        self.user_id = user_id
        self.message_input = discord.ui.TextInput(label="一言", placeholder="現在の状況など", required=False, max_length=200)
        self.add_item(self.message_input)

    async def on_submit(self, interaction):
        panel = self.cog.status_panels.get(self.panel_id)
        if not panel:
            await interaction.response.send_message("パネルが見つかりません。", ephemeral=True); return
        target = None
        for s in panel.get("staff", []):
            if s["user_id"] == self.user_id:
                target = s; break
        if not target:
            await interaction.response.send_message("あなたはこのパネルのスタッフではありません。", ephemeral=True); return
        target["message"] = self.message_input.value.strip()
        await self.cog.refresh_status(panel)
        await interaction.response.send_message("一言を更新しました。", ephemeral=True)


class StatusSelectView(discord.ui.View):
    def __init__(self, cog, panel_id):
        super().__init__(timeout=None)
        self.cog = cog
        self.panel_id = panel_id
        self.select.custom_id = f"status_select_{panel_id}"
        self.message_button.custom_id = f"status_message_{panel_id}"

    @discord.ui.select(
        placeholder="対応状況を変更",
        options=[
            discord.SelectOption(label="対応不可", value="対応不可", emoji="🔴"),
            discord.SelectOption(label="対応遅延", value="対応遅延", emoji="🟠"),
            discord.SelectOption(label="対応可能", value="対応可能", emoji="🟢"),
        ],
        custom_id="status_select_default"
    )
    async def select(self, interaction, select):
        panel = self.cog.status_panels.get(self.panel_id)
        if not panel:
            await interaction.response.send_message("パネルが見つかりません。", ephemeral=True); return
        target = None
        for s in panel.get("staff", []):
            if s["user_id"] == interaction.user.id:
                target = s; break
        if not target:
            await interaction.response.send_message(
                "あなたはこのパネルのスタッフではありません。\n"
                "管理者に `/対応状況スタッフ追加` を依頼してください。", ephemeral=True
            ); return
        status = select.values[0]
        emojis = {"対応不可": "🔴", "対応遅延": "🟠", "対応可能": "🟢"}
        target["status"] = status
        target["emoji"] = emojis[status]
        await self.cog.refresh_status(panel)
        await interaction.response.send_message(f"あなたの状態を「{status}」に変更しました。", ephemeral=True)

    @discord.ui.button(label="✏️ 一言変更", style=discord.ButtonStyle.primary, custom_id="status_message_default")
    async def message_button(self, interaction, button):
        panel = self.cog.status_panels.get(self.panel_id)
        if not panel:
            await interaction.response.send_message("パネルが見つかりません。", ephemeral=True); return
        staff_ids = [s["user_id"] for s in panel.get("staff", [])]
        if interaction.user.id not in staff_ids:
            await interaction.response.send_message("あなたはこのパネルのスタッフではありません。", ephemeral=True); return
        await interaction.response.send_modal(StatusMessageModal(self.cog, self.panel_id, interaction.user.id))


# =========================================================
# TICKET EDIT (パネル編集メニュー)
# =========================================================

class TicketEditSelectView(discord.ui.View):
    def __init__(self, cog, options):
        super().__init__(timeout=120)
        self.cog = cog
        self.select.options = options

    @discord.ui.select(placeholder="編集するチケットパネルを選択", custom_id="ticket_edit_select")
    async def select(self, interaction, select):
        panel_id = select.values[0]
        panel = self.cog.ticket_panels.get(panel_id)
        if not panel:
            await interaction.response.edit_message(content="パネルが見つかりません。", view=None)
            return
        view = TicketEditMenuView(self.cog, panel_id)
        await interaction.response.edit_message(content=f"パネル `{panel_id}` の編集メニューです。", view=view)


class TicketEditMenuView(discord.ui.View):
    def __init__(self, cog, panel_id):
        super().__init__(timeout=180)
        self.cog = cog
        self.panel_id = panel_id
        self.field_select.options = [
            discord.SelectOption(label="ボタン名", value="button_label"),
            discord.SelectOption(label="最大チケット数", value="max_tickets"),
            discord.SelectOption(label="メンションロール", value="mention_role"),
            discord.SelectOption(label="埋め込みタイトル", value="embed_title"),
            discord.SelectOption(label="埋め込み説明", value="embed_description"),
            discord.SelectOption(label="ウェルカムメッセージ", value="welcome_message"),
            discord.SelectOption(label="削除権限", value="delete_permission"),
            discord.SelectOption(label="カテゴリー", value="category"),
            discord.SelectOption(label="アーカイブチャンネル", value="archive_channel"),
        ]

    @discord.ui.select(placeholder="編集する項目を選択", options=[], custom_id="ticket_edit_field")
    async def field_select(self, interaction, select):
        field = select.values[0]

        if field == "category":
            categories = interaction.guild.categories[:25]
            if not categories:
                await interaction.response.send_message("カテゴリーがありません。", ephemeral=True); return
            options = [discord.SelectOption(label=c.name[:100], value=str(c.id)) for c in categories]
            view = TicketEditObjectSelectView(self.cog, self.panel_id, field, options)
            await interaction.response.edit_message(content="新しいカテゴリーを選択してください。", view=view)
        elif field == "mention_role":
            roles = [r for r in interaction.guild.roles if not r.is_default() and not r.managed][:25]
            if not roles:
                await interaction.response.send_message("ロールがありません。", ephemeral=True); return
            options = [discord.SelectOption(label=r.name[:100], value=str(r.id)) for r in roles]
            view = TicketEditObjectSelectView(self.cog, self.panel_id, field, options)
            await interaction.response.edit_message(content="新しいメンションロールを選択してください。", view=view)
        elif field == "archive_channel":
            channels = [c for c in interaction.guild.text_channels][:25]
            if not channels:
                await interaction.response.send_message("テキストチャンネルがありません。", ephemeral=True); return
            options = [discord.SelectOption(label=c.name[:100], value=str(c.id)) for c in channels]
            view = TicketEditObjectSelectView(self.cog, self.panel_id, field, options)
            await interaction.response.edit_message(content="新しいアーカイブチャンネルを選択してください。", view=view)
        else:
            await interaction.response.send_modal(TicketEditModal(self.cog, self.panel_id, field))


class TicketEditObjectSelectView(discord.ui.View):
    def __init__(self, cog, panel_id, field, options):
        super().__init__(timeout=120)
        self.cog = cog
        self.panel_id = panel_id
        self.field = field
        self.select.options = options

    @discord.ui.select(placeholder="選択してください", custom_id="ticket_edit_object_select")
    async def select(self, interaction, select):
        panel = self.cog.ticket_panels.get(self.panel_id)
        if not panel:
            await interaction.response.edit_message(content="パネルが見つかりません。", view=None)
            return
        value = int(select.values[0])
        if self.field == "category":
            panel["category_id"] = value
        elif self.field == "mention_role":
            panel["mention_role_id"] = value
        elif self.field == "archive_channel":
            panel["archive_channel_id"] = value
        data = load_ticket_panel_data()
        data[self.panel_id] = panel
        save_ticket_panel_data(data)
        await interaction.response.edit_message(content=f"`{self.field}` を更新しました。", view=None)


class TicketEditModal(discord.ui.Modal):
    def __init__(self, cog, panel_id, field):
        super().__init__(title=f"編集: {field}")
        self.cog = cog
        self.panel_id = panel_id
        self.field = field
        self.value_input = discord.ui.TextInput(label="新しい値", placeholder="新しい値を入力してください", required=False, max_length=1000)
        self.add_item(self.value_input)

    async def on_submit(self, interaction):
        panel = self.cog.ticket_panels.get(self.panel_id)
        if not panel:
            await interaction.response.send_message("パネルが見つかりません。", ephemeral=True); return
        value = self.value_input.value.strip()
        field = self.field
        try:
            if field == "button_label":
                panel["button_label"] = value or panel["button_label"]
            elif field == "max_tickets":
                panel["max_tickets"] = int(value) if value else panel["max_tickets"]
            elif field == "embed_title":
                panel["embed_title"] = value
            elif field == "embed_description":
                panel["embed_description"] = value
            elif field == "welcome_message":
                panel["welcome_message"] = value
            elif field == "delete_permission":
                if value in ("admin", "everyone"):
                    panel["delete_permission"] = value
                else:
                    raise ValueError("admin または everyone を指定してください。")
        except ValueError as error:
            await interaction.response.send_message(f"値が不正です: {error}", ephemeral=True); return
        data = load_ticket_panel_data()
        data[self.panel_id] = panel
        save_ticket_panel_data(data)
        await interaction.response.send_message(f"`{field}` を更新しました。", ephemeral=True)


# =========================================================
# MEMBER LOG SETTING
# =========================================================

def _member_log_default(guild_id: int):
    data = load_member_log_data()
    entry = data.get(str(guild_id), {})
    entry.setdefault("display_fields", ["member_count", "account_age"])
    entry.setdefault("join_title", "ようこそ！")
    entry.setdefault("join_message", "{user} さん、サーバーへようこそ！")
    entry.setdefault("leave_title", "メンバーが退出しました")
    entry.setdefault("leave_message", "{user} さんがサーバーを退出しました。")
    return entry


def build_member_log_layout(guild_id: int, entry: dict, view=None):
    join_text = f"<#{entry.get('join_channel_id')}>" if entry.get("join_channel_id") else "設定なし"
    leave_text = f"<#{entry.get('leave_channel_id')}>" if entry.get("leave_channel_id") else "設定なし"
    selected = entry.get("display_fields", ["member_count", "account_age"])
    field_names = {"member_count": "サーバー人数", "account_age": "アカウント作成からの経過時間"}
    field_text = "、".join(field_names.get(x, x) for x in selected) or "なし"
    return build_panel_layout(
        "入退出通知設定",
        f"**入室通知:** {join_text}\n**退室通知:** {leave_text}\n"
        f"**表示項目:** {field_text}\n\n"
        f"**入室タイトル:** {entry.get('join_title', 'ようこそ！')}\n"
        f"**入室メッセージ:** {entry.get('join_message', '{user} さん、サーバーへようこそ！')}\n"
        f"**退室タイトル:** {entry.get('leave_title', 'メンバーが退出しました')}\n"
        f"**退室メッセージ:** {entry.get('leave_message', '{user} さんがサーバーを退出しました。')}\n\n"
        "チャンネル、表示項目、メッセージを下の操作から設定できます。",
        color=discord.Color.blurple(),
        view=view,
        footer="Member Log Settings",
        timeout=300,
    )


class MemberLogChannelSelect(discord.ui.ChannelSelect):
    def __init__(self, cog, log_type: str):
        self.cog = cog
        self.log_type = log_type
        placeholder = "入室通知チャンネルを選択" if log_type == "join" else "退室通知チャンネルを選択"
        super().__init__(
            placeholder=placeholder,
            channel_types=[discord.ChannelType.text],
            min_values=1, max_values=1,
            custom_id=f"member_log_select_{log_type}_{uuid.uuid4().hex[:8]}"
        )

    async def callback(self, interaction: discord.Interaction):
        if not interaction.guild:
            return await interaction.response.send_message("サーバー内で実行してください。", ephemeral=True)
        channel = self.values[0]
        data = load_member_log_data()
        gid = str(interaction.guild.id)
        data.setdefault(gid, {})
        data[gid][f"{self.log_type}_channel_id"] = channel.id
        data[gid].setdefault("display_fields", ["member_count", "account_age"])
        save_member_log_data(data)
        await interaction.response.edit_message(
            view=build_member_log_layout(interaction.guild.id, data[gid], MemberLogSettingView(self.cog, data[gid]))
        )


class MemberLogFieldsSelect(discord.ui.Select):
    def __init__(self, cog, entry):
        self.cog = cog
        options = [
            discord.SelectOption(label="サーバー人数表示", value="member_count",
                                 default="member_count" in entry.get("display_fields", ["member_count", "account_age"])),
            discord.SelectOption(label="アカウント作成からの経過時間", value="account_age",
                                 default="account_age" in entry.get("display_fields", ["member_count", "account_age"])),
        ]
        super().__init__(
            placeholder="通知に表示する項目を複数選択",
            min_values=0, max_values=2, options=options,
            custom_id=f"member_log_fields_{uuid.uuid4().hex[:8]}"
        )

    async def callback(self, interaction: discord.Interaction):
        data = load_member_log_data()
        gid = str(interaction.guild.id)
        data.setdefault(gid, {})
        data[gid]["display_fields"] = list(self.values)
        save_member_log_data(data)
        await interaction.response.edit_message(
            view=build_member_log_layout(interaction.guild.id, data[gid], MemberLogSettingView(self.cog, data[gid]))
        )


class MemberLogTextModal(discord.ui.Modal):
    def __init__(self, cog, log_type, entry):
        super().__init__(title="入退出通知の文章設定")
        self.cog = cog
        self.log_type = log_type
        prefix = "join" if log_type == "join" else "leave"
        title_default = entry.get(f"{prefix}_title", "ようこそ！" if prefix == "join" else "メンバーが退出しました")
        msg_default = entry.get(f"{prefix}_message", "{user} さん、サーバーへようこそ！" if prefix == "join" else "{user} さんがサーバーを退出しました。")
        self.title_input = discord.ui.TextInput(label="タイトル", default=title_default[:100], max_length=100)
        self.message_input = discord.ui.TextInput(
            label="メッセージ（{user} がメンションに置換）",
            default=msg_default[:1000], style=discord.TextStyle.paragraph, max_length=1000
        )
        self.add_item(self.title_input)
        self.add_item(self.message_input)

    async def on_submit(self, interaction):
        data = load_member_log_data()
        gid = str(interaction.guild.id)
        data.setdefault(gid, {})
        prefix = "join" if self.log_type == "join" else "leave"
        data[gid][f"{prefix}_title"] = self.title_input.value
        data[gid][f"{prefix}_message"] = self.message_input.value
        data[gid].setdefault("display_fields", ["member_count", "account_age"])
        save_member_log_data(data)
        await interaction.response.send_message("通知のタイトルとメッセージを保存しました。", ephemeral=True)


class MemberLogTextButton(discord.ui.Button):
    def __init__(self, cog, log_type):
        self.cog = cog
        self.log_type = log_type
        super().__init__(
            label="入室文章を編集" if log_type == "join" else "退室文章を編集",
            style=discord.ButtonStyle.secondary
        )

    async def callback(self, interaction):
        entry = _member_log_default(interaction.guild.id)
        await interaction.response.send_modal(MemberLogTextModal(self.cog, self.log_type, entry))


class MemberLogRemoveButton(discord.ui.Button):
    def __init__(self, cog, log_type: str):
        self.cog = cog
        self.log_type = log_type
        label = "入室通知 解除" if log_type == "join" else "退室通知 解除"
        super().__init__(label=label, style=discord.ButtonStyle.danger)

    async def callback(self, interaction: discord.Interaction):
        data = load_member_log_data()
        gid = str(interaction.guild.id)
        if gid in data:
            data[gid][f"{self.log_type}_channel_id"] = None
            save_member_log_data(data)
        entry = _member_log_default(interaction.guild.id)
        entry.update(data.get(gid, {}))
        await interaction.response.edit_message(
            view=build_member_log_layout(interaction.guild.id, entry, MemberLogSettingView(self.cog, entry))
        )


class MemberLogSettingView(discord.ui.View):
    def __init__(self, cog, entry=None):
        super().__init__(timeout=300)
        self.cog = cog
        entry = entry or {}
        self.add_item(MemberLogChannelSelect(cog, "join"))
        self.add_item(MemberLogChannelSelect(cog, "leave"))
        self.add_item(MemberLogFieldsSelect(cog, entry))
        self.add_item(MemberLogTextButton(cog, "join"))
        self.add_item(MemberLogTextButton(cog, "leave"))
        self.add_item(MemberLogRemoveButton(cog, "join"))
        self.add_item(MemberLogRemoveButton(cog, "leave"))


# =========================================================
# ANTIRAID
# =========================================================

def build_antiraid_embed(guild, data):
    embed = discord.Embed(
        title="荒らし対策設定",
        description=(f"サーバー名: {guild.name} ({guild.id})\n下のドロップダウン（検索可）から各種設定を変更できます。"),
        color=discord.Color.red()
    )
    embed.add_field(name="連投スパム", value="オン" if data.get("spam_enabled") else "オフ", inline=False)
    embed.add_field(name="リンク検知", value="オン" if data.get("link_enabled") else "オフ", inline=False)
    ignore_users = data.get("ignore_user_ids", [])
    embed.add_field(name="荒らし対策を検知しないメンバー", value="\n".join(f"<@{uid}>" for uid in ignore_users) if ignore_users else "なし", inline=False)
    ignore_roles = data.get("ignore_role_ids", [])
    embed.add_field(name="荒らし対策を検知しないロール", value="\n".join(f"<@&{rid}>" for rid in ignore_roles) if ignore_roles else "なし", inline=False)
    return embed


class AntiraidIgnoreUserSelect(discord.ui.UserSelect):
    def __init__(self, cog):
        super().__init__(placeholder="🔍 荒らし対策を検知しないメンバー（検索できます）", min_values=0, max_values=25, custom_id=f"antiraid_ignore_users_{uuid.uuid4().hex[:8]}")
        self.cog = cog

    async def callback(self, interaction: discord.Interaction):
        if not interaction.guild:
            return await interaction.response.send_message("サーバー内で実行してください。", ephemeral=True)
        data = load_antiraid_data()
        gid = str(interaction.guild.id)
        if gid not in data:
            data[gid] = {"spam_enabled": False, "link_enabled": False, "ignore_user_ids": [], "ignore_role_ids": []}
        data[gid]["ignore_user_ids"] = [u.id for u in self.values]
        save_antiraid_data(data)
        embed = build_antiraid_embed(interaction.guild, data[gid])
        await interaction.response.edit_message(embed=embed, view=self.view)


class AntiraidIgnoreRoleSelect(discord.ui.RoleSelect):
    def __init__(self, cog):
        super().__init__(placeholder="🔍 荒らし対策を検知しないロール（検索できます）", min_values=0, max_values=25, custom_id=f"antiraid_ignore_roles_{uuid.uuid4().hex[:8]}")
        self.cog = cog

    async def callback(self, interaction: discord.Interaction):
        if not interaction.guild:
            return await interaction.response.send_message("サーバー内で実行してください。", ephemeral=True)
        data = load_antiraid_data()
        gid = str(interaction.guild.id)
        if gid not in data:
            data[gid] = {"spam_enabled": False, "link_enabled": False, "ignore_user_ids": [], "ignore_role_ids": []}
        data[gid]["ignore_role_ids"] = [r.id for r in self.values]
        save_antiraid_data(data)
        embed = build_antiraid_embed(interaction.guild, data[gid])
        await interaction.response.edit_message(embed=embed, view=self.view)


class AntiraidToggleButton(discord.ui.Button):
    def __init__(self, cog, toggle_type):
        self.cog = cog
        self.toggle_type = toggle_type
        label = "連投スパム 切替" if toggle_type == "spam" else "リンク検知 切替"
        super().__init__(label=label, style=discord.ButtonStyle.primary, custom_id=f"antiraid_toggle_{toggle_type}_{uuid.uuid4().hex[:8]}")

    async def callback(self, interaction: discord.Interaction):
        if not interaction.guild:
            return await interaction.response.send_message("サーバー内で実行してください。", ephemeral=True)
        data = load_antiraid_data()
        gid = str(interaction.guild.id)
        if gid not in data:
            data[gid] = {"spam_enabled": False, "link_enabled": False, "ignore_user_ids": [], "ignore_role_ids": []}
        if self.toggle_type == "spam":
            data[gid]["spam_enabled"] = not data[gid].get("spam_enabled", False)
        else:
            data[gid]["link_enabled"] = not data[gid].get("link_enabled", False)
        save_antiraid_data(data)
        embed = build_antiraid_embed(interaction.guild, data[gid])
        await interaction.response.edit_message(embed=embed, view=self.view)


class AntiraidSettingView(discord.ui.View):
    def __init__(self, cog):
        super().__init__(timeout=300)
        self.cog = cog
        self.add_item(AntiraidToggleButton(cog, "spam"))
        self.add_item(AntiraidToggleButton(cog, "link"))
        self.add_item(AntiraidIgnoreUserSelect(cog))
        self.add_item(AntiraidIgnoreRoleSelect(cog))


class AntiraidPunishView(discord.ui.View):
    def __init__(self, member, reason):
        super().__init__(timeout=300)
        self.member = member
        self.reason = reason

    async def interaction_check(self, interaction):
        if not interaction.user.guild_permissions.kick_members and \
           not interaction.user.guild_permissions.ban_members and \
           not interaction.user.guild_permissions.moderate_members:
            await interaction.response.send_message("この操作にはモデレーション権限が必要です。", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="BAN", style=discord.ButtonStyle.danger, emoji="🔨")
    async def ban_button(self, interaction, button):
        try:
            await self.member.ban(reason=f"Anti-raid: {self.reason} / by {interaction.user}")
            await interaction.response.send_message(f"{self.member.mention} をBANしました。", ephemeral=True)
        except discord.Forbidden:
            await interaction.response.send_message("BANできません。権限を確認してください。", ephemeral=True)
        except discord.HTTPException as e:
            await interaction.response.send_message(f"BANに失敗しました: {e}", ephemeral=True)

    @discord.ui.button(label="KICK", style=discord.ButtonStyle.danger, emoji="👢")
    async def kick_button(self, interaction, button):
        try:
            await self.member.kick(reason=f"Anti-raid: {self.reason} / by {interaction.user}")
            await interaction.response.send_message(f"{self.member.mention} をKICKしました。", ephemeral=True)
        except discord.Forbidden:
            await interaction.response.send_message("KICKできません。権限を確認してください。", ephemeral=True)
        except discord.HTTPException as e:
            await interaction.response.send_message(f"KICKに失敗しました: {e}", ephemeral=True)

    @discord.ui.button(label="TIMEOUT", style=discord.ButtonStyle.primary, emoji="⏳")
    async def timeout_button(self, interaction, button):
        view = TimeoutDurationView(self.member, self.reason)
        await interaction.response.send_message("TIMEOUT期間を選択してください。", view=view, ephemeral=True)


class TimeoutDurationView(discord.ui.View):
    def __init__(self, member, reason):
        super().__init__(timeout=120)
        self.member = member
        self.reason = reason

    async def apply_timeout(self, interaction, seconds):
        try:
            until = discord.utils.utcnow() + datetime.timedelta(seconds=seconds)
            await self.member.timeout(until, reason=f"Anti-raid: {self.reason} / by {interaction.user}")
            await interaction.response.send_message(f"{self.member.mention} を {seconds}秒間 TIMEOUT にしました。", ephemeral=True)
        except discord.Forbidden:
            await interaction.response.send_message("TIMEOUTできません。権限を確認してください。", ephemeral=True)
        except discord.HTTPException as e:
            await interaction.response.send_message(f"TIMEOUTに失敗しました: {e}", ephemeral=True)

    @discord.ui.button(label="5分", style=discord.ButtonStyle.secondary)
    async def t5m(self, interaction, button): await self.apply_timeout(interaction, 5 * 60)

    @discord.ui.button(label="10分", style=discord.ButtonStyle.secondary)
    async def t10m(self, interaction, button): await self.apply_timeout(interaction, 10 * 60)

    @discord.ui.button(label="1時間", style=discord.ButtonStyle.secondary)
    async def t1h(self, interaction, button): await self.apply_timeout(interaction, 60 * 60)

    @discord.ui.button(label="1週間", style=discord.ButtonStyle.secondary)
    async def t1w(self, interaction, button): await self.apply_timeout(interaction, 7 * 24 * 60 * 60)


# =========================================================
# FIXED MESSAGE
# =========================================================

class FixedMessageRemoveSelect(discord.ui.Select):
    def __init__(self, options):
        super().__init__(placeholder="解除する固定メッセージを選択", options=options, custom_id=f"fixed_remove_{uuid.uuid4().hex[:8]}")

    async def callback(self, interaction: discord.Interaction):
        data = load_fixed_message_data()
        gid = str(interaction.guild.id)
        cid = self.values[0]
        if gid in data and cid in data[gid]:
            info = data[gid].pop(cid)
            save_fixed_message_data(data)
            channel = interaction.guild.get_channel(info["channel_id"])
            if isinstance(channel, discord.TextChannel):
                if info.get("message_id"):
                    try:
                        msg = await channel.fetch_message(info["message_id"])
                        await msg.delete()
                    except discord.HTTPException:
                        pass
            await interaction.response.edit_message(content="固定メッセージを解除しました。", view=None)
        else:
            await interaction.response.edit_message(content="設定が見つかりません。", view=None)


class FixedMessageRemoveView(discord.ui.View):
    def __init__(self, options):
        super().__init__(timeout=120)
        self.add_item(FixedMessageRemoveSelect(options))


# =========================================================
# AUTO REACTION
# =========================================================

def build_auto_reaction_embed(guild, data):
    embed = discord.Embed(
        title="自動リアクション設定",
        description=(f"サーバー名: {guild.name} ({guild.id})\n下のドロップダウン（検索可）から各種設定を変更できます。"),
        color=discord.Color.blurple()
    )
    embed.add_field(name="自動リアクション", value="オン" if data else "オフ", inline=False)
    if data:
        lines = []
        for cid, emojis in data.items():
            channel = guild.get_channel(int(cid))
            ch_name = channel.mention if channel else f"<#{cid}>"
            display = " ".join(display_emoji(guild, e) for e in emojis)
            lines.append(f"{ch_name} → {display}")
        embed.add_field(name="リアクションするチャンネル", value="\n".join(lines)[:1024] if lines else "なし", inline=False)
    else:
        embed.add_field(name="リアクションするチャンネル", value="なし", inline=False)
    return embed


class AutoReactionChannelSelect(discord.ui.ChannelSelect):
    def __init__(self, cog, index):
        self.cog = cog
        self.index = index
        super().__init__(
            placeholder="🔍 リアクションチャンネル（検索できます）" if index == 0 else f"🔍 リアクションチャンネル{index + 1}",
            channel_types=[discord.ChannelType.text],
            min_values=1, max_values=1,
            custom_id=f"auto_reaction_channel_{index}_{uuid.uuid4().hex[:8]}"
        )

    async def callback(self, interaction: discord.Interaction):
        if not interaction.guild:
            return await interaction.response.send_message("サーバー内で実行してください。", ephemeral=True)
        modal = AutoReactionEmojiModal(self.cog, self.values[0].id)
        await interaction.response.send_modal(modal)


class AutoReactionEmojiModal(discord.ui.Modal):
    def __init__(self, cog, channel_id):
        super().__init__(title="絵文字を設定")
        self.cog = cog
        self.channel_id = channel_id
        self.emoji_input = discord.ui.TextInput(
            label="絵文字（カンマ区切りで最大4つ）",
            placeholder="例: 👍,:akjdbahhab:,🎉",
            required=True,
            max_length=200,
        )
        self.add_item(self.emoji_input)

    async def on_submit(self, interaction):
        emojis = [e.strip() for e in self.emoji_input.value.split(",") if e.strip()]
        if not emojis:
            await interaction.response.send_message("絵文字を1つ以上指定してください。", ephemeral=True); return
        if len(emojis) > 4:
            await interaction.response.send_message("絵文字は最大4つまでです。", ephemeral=True); return
        invalid = []
        normalized = []
        for e in emojis:
            m = re.fullmatch(r":([A-Za-z0-9_~]+):", e)
            if m:
                if discord.utils.get(interaction.guild.emojis, name=m.group(1)) is None:
                    invalid.append(e)
                else:
                    normalized.append(e)
            else:
                normalized.append(e)
        if invalid:
            await interaction.response.send_message(
                "以下のカスタム絵文字がこのサーバーに見つかりません:\n" + "\n".join(invalid),
                ephemeral=True,
            )
            return
        data = load_auto_reaction_data()
        gid = str(interaction.guild.id)
        if gid not in data:
            data[gid] = {}
        data[gid][str(self.channel_id)] = normalized
        save_auto_reaction_data(data)
        embed = build_auto_reaction_embed(interaction.guild, data[gid])
        view = AutoReactionSettingView(self.cog)
        await interaction.response.edit_message(embed=embed, view=view)


class AutoReactionSettingView(discord.ui.View):
    def __init__(self, cog):
        super().__init__(timeout=300)
        self.cog = cog
        for i in range(3):
            self.add_item(AutoReactionChannelSelect(cog, i))


class AutoReactionRemoveSelect(discord.ui.Select):
    def __init__(self, options):
        super().__init__(placeholder="解除するチャンネルの絵文字を選択（複数可）", min_values=1, max_values=25, options=options, custom_id=f"auto_reaction_remove_{uuid.uuid4().hex[:8]}")

    async def callback(self, interaction: discord.Interaction):
        data = load_auto_reaction_data()
        gid = str(interaction.guild.id)
        if gid not in data:
            await interaction.response.edit_message(content="設定がありません。", view=None); return
        removed = []
        for val in self.values:
            cid, emoji = val.split(":", 1)
            if cid in data[gid] and emoji in data[gid][cid]:
                data[gid][cid].remove(emoji)
                removed.append(emoji)
                if not data[gid][cid]:
                    del data[gid][cid]
        save_auto_reaction_data(data)
        await interaction.response.edit_message(content=f"以下の自動リアクションを解除しました: {' '.join(removed)}", view=None)


class AutoReactionRemoveView(discord.ui.View):
    def __init__(self, options):
        super().__init__(timeout=120)
        self.add_item(AutoReactionRemoveSelect(options))


# =========================================================
# INVITE CAMPAIGN
# =========================================================

class InviteCampaignView(discord.ui.View):
    def __init__(self, cog, campaign_id):
        super().__init__(timeout=None)
        self.cog = cog
        self.campaign_id = campaign_id
        self.create_link.custom_id = f"invite_create_{campaign_id}"
        self.participants.custom_id = f"invite_participants_{campaign_id}"
        self.ranking.custom_id = f"invite_ranking_{campaign_id}"

    @discord.ui.button(label="🔗 招待リンク作成", style=discord.ButtonStyle.primary)
    async def create_link(self, interaction, button):
        data = load_invite_campaign_data()
        campaign = data.get(self.campaign_id)
        if not campaign or not campaign.get("active"):
            await interaction.response.send_message("このキャンペーンは終了しています。", ephemeral=True); return
        user_links = campaign.setdefault("user_links", {})
        uid = str(interaction.user.id)
        if uid in user_links:
            invite_url = user_links[uid]
        else:
            try:
                target_channel = interaction.guild.get_channel(campaign["channel_id"])
                if not isinstance(target_channel, discord.TextChannel):
                    target_channel = interaction.channel
                invite = await target_channel.create_invite(max_age=0, max_uses=0, unique=True, reason=f"Invite campaign {self.campaign_id} by {interaction.user}")
                invite_url = invite.url
                user_links[uid] = invite_url
                campaign.setdefault("invite_map", {})[invite.code] = uid
                save_invite_campaign_data(data)
            except discord.HTTPException as e:
                await interaction.response.send_message(f"招待リンクの作成に失敗しました: {e}", ephemeral=True); return
        await interaction.response.send_message(f"あなた専用の招待リンクです。\n\n{invite_url}", ephemeral=True)

    @discord.ui.button(label="👤 現在の参加人数", style=discord.ButtonStyle.secondary)
    async def participants(self, interaction, button):
        data = load_invite_campaign_data()
        campaign = data.get(self.campaign_id)
        if not campaign:
            await interaction.response.send_message("キャンペーンが見つかりません。", ephemeral=True); return
        uid = str(interaction.user.id)
        counts = campaign.get("counts", {})
        my_count = counts.get(uid, 0)
        total_joins = campaign.get("total_joins", 0)
        max_count = max(counts.values()) if counts else 0
        needed = max(0, max_count - my_count + 1) if max_count > 0 else 0
        embed = discord.Embed(title="あなたの招待状況", color=discord.Color.blurple())
        embed.add_field(name="招待した人数", value=f"{my_count}人", inline=False)
        embed.add_field(name="現在の参加人数", value=f"{total_joins}人", inline=False)
        embed.add_field(name="1位になるまでの招待数", value=f"{needed}回", inline=False)
        embed.set_footer(text="有効条件: 招待された人がサーバーに現在も在籍していること")
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @discord.ui.button(label="🏆 ランキング", style=discord.ButtonStyle.success)
    async def ranking(self, interaction, button):
        data = load_invite_campaign_data()
        campaign = data.get(self.campaign_id)
        if not campaign:
            await interaction.response.send_message("キャンペーンが見つかりません。", ephemeral=True); return
        counts = campaign.get("counts", {})
        if not counts:
            await interaction.response.send_message("まだ招待実績がありません。", ephemeral=True); return
        sorted_counts = sorted(counts.items(), key=lambda x: x[1], reverse=True)
        lines = []
        for i, (uid, cnt) in enumerate(sorted_counts[:10], start=1):
            member = interaction.guild.get_member(int(uid))
            name = member.mention if member else f"<@{uid}>"
            lines.append(f"{i}位 - {name} {cnt}回")
        embed = discord.Embed(title="🏆 招待ランキング", description="\n".join(lines), color=discord.Color.gold())
        uid = str(interaction.user.id)
        my_count = counts.get(uid, 0)
        my_rank = 0
        for i, (u, c) in enumerate(sorted_counts, start=1):
            if u == uid:
                my_rank = i; break
        if my_rank > 0:
            member = interaction.guild.get_member(int(uid))
            name = member.mention if member else f"<@{uid}>"
            embed.add_field(name="自分の成績", value=f"{my_rank}位 - {name} {my_count}回", inline=False)
        await interaction.response.send_message(embed=embed, ephemeral=True)


class InviteCampaignStopSelect(discord.ui.Select):
    def __init__(self, options):
        super().__init__(placeholder="停止するキャンペーンを選択", options=options, custom_id=f"invite_stop_{uuid.uuid4().hex[:8]}")

    async def callback(self, interaction: discord.Interaction):
        data = load_invite_campaign_data()
        cid = self.values[0]
        campaign = data.get(cid)
        if not campaign:
            await interaction.response.edit_message(content="キャンペーンが見つかりません。", view=None); return
        campaign["active"] = False
        save_invite_campaign_data(data)
        await interaction.response.edit_message(content=f"キャンペーン「{campaign.get('title', cid)}」を停止しました。", view=None)


class InviteCampaignStopView(discord.ui.View):
    def __init__(self, options):
        super().__init__(timeout=120)
        self.add_item(InviteCampaignStopSelect(options))


# =========================================================
# PERIODIC MESSAGE
# =========================================================

class PeriodicMessageModal(discord.ui.Modal):
    def __init__(self, cog, channel: discord.TextChannel):
        super().__init__(title="定期メッセージ設定")
        self.cog = cog
        self.channel = channel
        self.text_input = discord.ui.TextInput(label="送信するテキスト", style=discord.TextStyle.paragraph, required=True, max_length=2000)
        self.interval_input = discord.ui.TextInput(label="送信間隔（例: 1m, 1h, 1d, 1w）", placeholder="1m / 1h / 1d / 1w", required=True, max_length=20)
        self.image_input = discord.ui.TextInput(label="画像URL（任意）", required=False, max_length=500)
        self.add_item(self.text_input)
        self.add_item(self.interval_input)
        self.add_item(self.image_input)

    async def on_submit(self, interaction):
        try:
            seconds = parse_duration(self.interval_input.value.strip())
        except ValueError as e:
            await interaction.response.send_message(str(e), ephemeral=True); return
        pm_id = uuid.uuid4().hex[:10]
        data = load_periodic_message_data()
        gid = str(interaction.guild.id)
        if gid not in data:
            data[gid] = {}
        data[gid][pm_id] = {
            "id": pm_id, "channel_id": self.channel.id,
            "text": self.text_input.value, "interval": seconds,
            "image_url": self.image_input.value.strip() or None,
            "last_sent": 0, "active": True
        }
        save_periodic_message_data(data)
        await interaction.response.send_message(
            f"定期メッセージを設定しました。\nチャンネル: {self.channel.mention}\n間隔: {self.interval_input.value.strip()}",
            ephemeral=True
        )


class PeriodicMessageRemoveSelect(discord.ui.Select):
    def __init__(self, options):
        super().__init__(placeholder="解除する定期メッセージを選択", options=options, custom_id=f"periodic_remove_{uuid.uuid4().hex[:8]}")

    async def callback(self, interaction: discord.Interaction):
        data = load_periodic_message_data()
        gid = str(interaction.guild.id)
        pid = self.values[0]
        if gid in data and pid in data[gid]:
            data[gid][pid]["active"] = False
            save_periodic_message_data(data)
            await interaction.response.edit_message(content="定期メッセージを解除しました。", view=None)
        else:
            await interaction.response.edit_message(content="設定が見つかりません。", view=None)


class PeriodicMessageRemoveView(discord.ui.View):
    def __init__(self, options):
        super().__init__(timeout=120)
        self.add_item(PeriodicMessageRemoveSelect(options))


# =========================================================
# 仲介レベル設定
# =========================================================

class MediationLevelAddModal(discord.ui.Modal):
    def __init__(self, cog):
        super().__init__(title="仲介レベル追加")
        self.cog = cog
        self.name_input = discord.ui.TextInput(label="レベル名", placeholder="例: 0k－6k仲介 (〜150mまで)", max_length=100, required=True)
        self.emoji_input = discord.ui.TextInput(label="絵文字", placeholder="例: 📝 / :New_Noobini_Pizzanini:", max_length=50, required=False)
        self.desc_input = discord.ui.TextInput(label="説明", placeholder="例: 0k－6k仲介 (〜150mまで)の仲介依頼", style=discord.TextStyle.paragraph, max_length=200, required=False)
        self.add_item(self.name_input)
        self.add_item(self.emoji_input)
        self.add_item(self.desc_input)

    async def on_submit(self, interaction):
        raw_emoji = self.emoji_input.value.strip() or "📝"
        m = re.fullmatch(r":([A-Za-z0-9_~]+):", raw_emoji)
        if m and discord.utils.get(interaction.guild.emojis, name=m.group(1)) is None:
            await interaction.response.send_message(
                f"カスタム絵文字 `{raw_emoji}` がこのサーバーに見つかりません。",
                ephemeral=True,
            )
            return
        view = MediationLevelRoleSelectView(
            self.cog,
            self.name_input.value.strip(),
            raw_emoji,
            self.desc_input.value.strip() or "",
        )
        await interaction.response.send_message(
            "スタッフロールを選択してください（検索・複数選択可）。",
            view=view,
            ephemeral=True,
        )


class MediationLevelRoleSelect(discord.ui.RoleSelect):
    def __init__(self, settings_view: "MediationLevelRoleSelectView"):
        super().__init__(
            placeholder="🔍 スタッフロールを選択（検索・複数選択可）",
            min_values=1,
            max_values=25,
            custom_id=f"mediation_level_role_select_{uuid.uuid4().hex[:8]}",
        )
        self.settings_view = settings_view

    async def callback(self, interaction: discord.Interaction):
        if self.settings_view is None:
            await interaction.response.send_message(
                "設定画面の有効期限が切れました。もう一度 `/仲介パネル詳細` を実行してください。",
                ephemeral=True,
            )
            return
        roles = list(self.values)
        if not roles:
            await interaction.response.send_message("ロールを1つ以上選択してください。", ephemeral=True)
            return

        levels = get_guild_mediation_levels(interaction.guild.id)
        levels.append({
            "name": self.settings_view.level_name,
            "emoji": self.settings_view.emoji,
            "description": self.settings_view.description,
            "role_ids": [r.id for r in roles],
        })
        set_guild_mediation_levels(interaction.guild.id, levels)
        embed = build_mediation_levels_embed(interaction.guild)
        await interaction.response.edit_message(
            embed=embed,
            view=MediationLevelSettingView(self.settings_view.cog),
        )


class MediationLevelRoleSelectView(discord.ui.View):
    def __init__(self, cog, level_name, emoji, description):
        super().__init__(timeout=180)
        self.cog = cog
        self.level_name = level_name
        self.emoji = emoji
        self.description = description
        self.add_item(MediationLevelRoleSelect(self))

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if not interaction.guild:
            await interaction.response.send_message("サーバー内で実行してください。", ephemeral=True)
            return False
        return True


class MediationLevelRemoveSelect(discord.ui.Select):
    def __init__(self, cog, options):
        super().__init__(placeholder="削除する仲介レベルを選択", options=options, custom_id=f"mediation_level_remove_{uuid.uuid4().hex[:8]}")
        self.cog = cog

    async def callback(self, interaction: discord.Interaction):
        try:
            idx = int(self.values[0])
        except (ValueError, TypeError):
            await interaction.response.edit_message(content="削除に失敗しました。", view=None)
            return
        levels = get_guild_mediation_levels(interaction.guild.id)
        if 0 <= idx < len(levels):
            levels.pop(idx)
            set_guild_mediation_levels(interaction.guild.id, levels)
            embed = build_mediation_levels_embed(interaction.guild)
            await interaction.response.edit_message(embed=embed, view=MediationLevelSettingView(self.cog))
        else:
            await interaction.response.edit_message(content="削除に失敗しました。", view=None)


class MediationLevelRemoveView(discord.ui.View):
    def __init__(self, cog, options):
        super().__init__(timeout=120)
        self.cog = cog
        self.add_item(MediationLevelRemoveSelect(cog, options))


class MediationLevelSettingView(discord.ui.View):
    def __init__(self, cog):
        super().__init__(timeout=300)
        self.cog = cog

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if not interaction.guild:
            await interaction.response.send_message("サーバー内で実行してください。", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="レベル追加", style=discord.ButtonStyle.success, emoji="➕", custom_id="mediation_level_add")
    async def add_level(self, interaction, button):
        await interaction.response.send_modal(MediationLevelAddModal(self.cog))

    @discord.ui.button(label="レベル削除", style=discord.ButtonStyle.danger, emoji="🗑️", custom_id="mediation_level_remove")
    async def remove_level(self, interaction, button):
        levels = get_guild_mediation_levels(interaction.guild.id)
        if not levels:
            await interaction.response.send_message("削除できる仲介レベルがありません。", ephemeral=True)
            return
        options = []
        for i, lv in enumerate(levels[:25]):
            label = lv.get("name", "無題")[:100]
            raw = lv.get("emoji")
            resolved = resolve_reaction_emoji(interaction.guild, raw) if raw else None
            emoji_value = resolved if isinstance(resolved, (discord.Emoji, discord.PartialEmoji, str)) else None
            options.append(discord.SelectOption(
                label=f"{i+1}. {label}",
                value=str(i),
                emoji=emoji_value,
            ))
        view = MediationLevelRemoveView(self.cog, options)
        await interaction.response.send_message("削除する仲介レベルを選択してください。", view=view, ephemeral=True)


# =========================================================
# MEDIATION
# =========================================================

def build_mediation_channel_embed(guild, data):
    request_category_id = data.get("request_category_id")
    counter_id = data.get("counter_channel_id")
    counter_enabled = data.get("counter_enabled", False)
    counter_count = data.get("counter_count", 0)
    category_text = f"<#{request_category_id}>" if request_category_id else "設定なし"
    counter_text = f"<#{counter_id}>" if counter_id else "設定なし"
    embed = discord.Embed(
        title="仲介詳細設定",
        description=(f"サーバー名: {guild.name} ({guild.id})\n下のドロップダウン（検索可）から仲介依頼のチケット作成カテゴリーを設定できます。"),
        color=discord.Color.blurple()
    )
    embed.add_field(name="仲介依頼のチケット作成カテゴリー", value=category_text, inline=False)
    embed.add_field(name="実績カウントチャンネル", value=counter_text, inline=False)
    embed.add_field(name="カウント", value=f"する（現在: -{counter_count}）" if counter_enabled else "しない", inline=False)
    return embed


class MediationRequestCategorySelect(discord.ui.ChannelSelect):
    def __init__(self, cog):
        super().__init__(placeholder="🔎 仲介依頼のチケット作成カテゴリーを選択（検索できます）", channel_types=[discord.ChannelType.category], min_values=1, max_values=1, custom_id=f"mediation_request_category_{uuid.uuid4().hex[:8]}")
        self.cog = cog

    async def callback(self, interaction: discord.Interaction):
        if not interaction.guild:
            return await interaction.response.send_message("サーバー内で実行してください。", ephemeral=True)
        data = load_mediation_data()
        gid = str(interaction.guild.id)
        if gid not in data:
            data[gid] = {}
        data[gid]["request_category_id"] = self.values[0].id
        save_mediation_data(data)
        embed = build_mediation_channel_embed(interaction.guild, data[gid])
        await interaction.response.edit_message(embed=embed, view=self.view)


class MediationCounterChannelSelect(discord.ui.ChannelSelect):
    def __init__(self, cog):
        super().__init__(placeholder="🔎 実績カウントチャンネルを選択（検索できます）", channel_types=[discord.ChannelType.text], min_values=1, max_values=1, custom_id=f"mediation_counter_channel_{uuid.uuid4().hex[:8]}")
        self.cog = cog

    async def callback(self, interaction: discord.Interaction):
        if not interaction.guild:
            return await interaction.response.send_message("サーバー内で実行してください。", ephemeral=True)
        data = load_mediation_data()
        gid = str(interaction.guild.id)
        if gid not in data:
            data[gid] = {}
        data[gid]["counter_channel_id"] = self.values[0].id
        save_mediation_data(data)
        embed = build_mediation_channel_embed(interaction.guild, data[gid])
        await interaction.response.edit_message(embed=embed, view=self.view)


class MediationCounterToggleButton(discord.ui.Button):
    def __init__(self, cog):
        super().__init__(label="カウントする/しない 切替", style=discord.ButtonStyle.primary, custom_id=f"mediation_counter_toggle_{uuid.uuid4().hex[:8]}")
        self.cog = cog

    async def callback(self, interaction: discord.Interaction):
        if not interaction.guild:
            return await interaction.response.send_message("サーバー内で実行してください。", ephemeral=True)
        data = load_mediation_data()
        gid = str(interaction.guild.id)
        if gid not in data:
            data[gid] = {}
        data[gid]["counter_enabled"] = not data[gid].get("counter_enabled", False)
        if "counter_count" not in data[gid]:
            data[gid]["counter_count"] = 0
        save_mediation_data(data)
        embed = build_mediation_channel_embed(interaction.guild, data[gid])
        await interaction.response.edit_message(embed=embed, view=self.view)


class MediationChannelSettingView(discord.ui.View):
    def __init__(self, cog):
        super().__init__(timeout=300)
        self.cog = cog
        self.add_item(MediationRequestCategorySelect(cog))
        self.add_item(MediationCounterChannelSelect(cog))
        self.add_item(MediationCounterToggleButton(cog))


class MediationRequestPanelView(discord.ui.View):
    def __init__(self, cog, panel_id):
        super().__init__(timeout=None)
        self.cog = cog
        self.panel_id = panel_id
        self.request_button.custom_id = f"mediation_request_{panel_id}"
        self.reserve_check_button.custom_id = f"mediation_reserve_check_{panel_id}"
        self.reserve_cancel_button.custom_id = f"mediation_reserve_cancel_{panel_id}"

    @discord.ui.button(label="仲介依頼", style=discord.ButtonStyle.success, emoji="🤝", custom_id="mediation_request_default")
    async def request_button(self, interaction, button):
        view = MediationStartMethodView(self.cog, self.panel_id)
        await interaction.response.send_message("開始方法を選択してください", view=view, ephemeral=True)

    @discord.ui.button(label="予約確認", style=discord.ButtonStyle.primary, emoji="📅", custom_id="mediation_reserve_check_default")
    async def reserve_check_button(self, interaction, button):
        await self.cog.show_mediation_reservations(interaction)

    @discord.ui.button(label="予約キャンセル", style=discord.ButtonStyle.danger, emoji="🗑️", custom_id="mediation_reserve_cancel_default")
    async def reserve_cancel_button(self, interaction, button):
        await self.cog.cancel_mediation_reservation(interaction)


class MediationStartMethodSelect(discord.ui.Select):
    def __init__(self, cog, panel_id):
        options = [
            discord.SelectOption(label="⚡今すぐ始める", value="now", description="すぐに仲介依頼を開始します"),
            discord.SelectOption(label="⏰時間指定（予約）", value="reserve", description="日時を指定して予約します"),
        ]
        super().__init__(placeholder="開始方法を選択してください", options=options, custom_id=f"mediation_start_method_{uuid.uuid4().hex[:8]}")
        self.cog = cog
        self.panel_id = panel_id

    async def callback(self, interaction: discord.Interaction):
        if self.values[0] == "now":
            view = MediationPartnerSelectView(self.cog, self.panel_id, None)
            await interaction.response.edit_message(content="取引相手を選択してください（検索可能）", view=view)
        else:
            view = MediationPartnerSelectView(self.cog, self.panel_id, None, reserve=True)
            await interaction.response.edit_message(content="取引相手を選択してください（検索可能）", view=view)


class MediationStartMethodView(discord.ui.View):
    def __init__(self, cog, panel_id):
        super().__init__(timeout=300)
        self.cog = cog
        self.panel_id = panel_id
        self.add_item(MediationStartMethodSelect(cog, panel_id))


class MediationPartnerSelect(discord.ui.UserSelect):
    def __init__(self, cog, panel_id, reserve):
        super().__init__(placeholder="🔍 取引相手を選択（検索可能）", min_values=1, max_values=1, custom_id=f"mediation_partner_{uuid.uuid4().hex[:8]}")
        self.cog = cog
        self.panel_id = panel_id
        self.reserve = reserve

    async def callback(self, interaction: discord.Interaction):
        partner = self.values[0]
        view = MediationTradeTypeView(self.cog, self.panel_id, partner.id, self.reserve)
        await interaction.response.edit_message(content=f"取引相手: {partner.mention}\n取引内容を選択してください。", view=view)


class MediationPartnerSelectView(discord.ui.View):
    def __init__(self, cog, panel_id, partner_id, reserve=False):
        super().__init__(timeout=300)
        self.cog = cog
        self.panel_id = panel_id
        self.partner_id = partner_id
        self.reserve = reserve
        self.add_item(MediationPartnerSelect(cog, panel_id, reserve))


class MediationTradeTypeView(discord.ui.View):
    def __init__(self, cog, panel_id, partner_id, reserve):
        super().__init__(timeout=300)
        self.cog = cog
        self.panel_id = panel_id
        self.partner_id = partner_id
        self.reserve = reserve

    @discord.ui.button(label="💰売買", style=discord.ButtonStyle.success, custom_id="mediation_trade_buy")
    async def trade_buy(self, interaction, button):
        await self._open_trade(interaction, "売買")

    @discord.ui.button(label="🔄️交換", style=discord.ButtonStyle.primary, custom_id="mediation_trade_exchange")
    async def trade_exchange(self, interaction, button):
        await self._open_trade(interaction, "交換")

    async def _open_trade(self, interaction: discord.Interaction, trade_type: str):
        levels = get_guild_mediation_levels(interaction.guild.id)
        if levels:
            view = MediationLevelSelectView(
                self.cog, self.panel_id, self.partner_id, trade_type,
                self.reserve, levels, interaction.guild,
            )
            await interaction.response.edit_message(
                content=f"取引内容: **{trade_type}**\n仲介レベルを選択してください。",
                view=view,
            )
        else:
            modal = MediationTradeDetailModal(
                self.cog, self.panel_id, self.partner_id, trade_type, self.reserve, None
            )
            await interaction.response.send_modal(modal)


class MediationLevelSelect(discord.ui.Select):
    def __init__(self, cog, panel_id, partner_id, trade_type, reserve, levels, guild: discord.Guild):
        options = []
        for i, lv in enumerate(levels[:25]):
            raw = lv.get("emoji")
            resolved = resolve_reaction_emoji(guild, raw) if raw else None
            emoji_value = resolved if isinstance(resolved, (discord.Emoji, discord.PartialEmoji, str)) else None
            options.append(discord.SelectOption(
                label=lv.get("name", "無題")[:100],
                value=str(i),
                description=(lv.get("description") or "")[:100] or None,
                emoji=emoji_value,
            ))
        super().__init__(placeholder="仲介レベルを選択してください", options=options, custom_id=f"mediation_level_select_{uuid.uuid4().hex[:8]}")
        self.cog = cog
        self.panel_id = panel_id
        self.partner_id = partner_id
        self.trade_type = trade_type
        self.reserve = reserve
        self.levels = levels

    async def callback(self, interaction: discord.Interaction):
        try:
            idx = int(self.values[0])
        except (ValueError, TypeError):
            await interaction.response.send_message("選択に失敗しました。", ephemeral=True)
            return
        if not (0 <= idx < len(self.levels)):
            await interaction.response.send_message("選択に失敗しました。", ephemeral=True)
            return
        level = self.levels[idx]
        modal = MediationTradeDetailModal(
            self.cog, self.panel_id, self.partner_id, self.trade_type, self.reserve, level
        )
        await interaction.response.send_modal(modal)


class MediationLevelSelectView(discord.ui.View):
    def __init__(self, cog, panel_id, partner_id, trade_type, reserve, levels, guild):
        super().__init__(timeout=300)
        self.cog = cog
        self.panel_id = panel_id
        self.partner_id = partner_id
        self.trade_type = trade_type
        self.reserve = reserve
        self.levels = levels
        self.add_item(MediationLevelSelect(cog, panel_id, partner_id, trade_type, reserve, levels, guild))


class MediationTradeDetailModal(discord.ui.Modal):
    def __init__(self, cog, panel_id, partner_id, trade_type, reserve, level=None):
        super().__init__(title=f"取引内容（{trade_type}）")
        self.cog = cog
        self.panel_id = panel_id
        self.partner_id = partner_id
        self.trade_type = trade_type
        self.reserve = reserve
        self.level = level
        self.content_input = discord.ui.TextInput(
            label="内容",
            placeholder="取引の内容を入力してください",
            style=discord.TextStyle.paragraph,
            required=True,
            max_length=500,
        )
        self.my_item_input = discord.ui.TextInput(
            label="自分の出す内容",
            placeholder="自分が提供するもの",
            required=True,
            max_length=300,
        )
        self.partner_item_input = discord.ui.TextInput(
            label="相手を出す内容",
            placeholder="相手が提供するもの",
            required=True,
            max_length=300,
        )
        self.fee_input = discord.ui.TextInput(
            label="仲介料",
            placeholder="例: 1000円 / 10% など",
            required=False,
            max_length=100,
        )
        self.add_item(self.content_input)
        self.add_item(self.my_item_input)
        self.add_item(self.partner_item_input)
        self.add_item(self.fee_input)

    async def on_submit(self, interaction):
        view = MediationMediatorChoiceView(
            self.cog, self.panel_id, self.partner_id, self.trade_type,
            self.content_input.value, self.my_item_input.value, self.partner_item_input.value,
            self.fee_input.value.strip(),
            self.reserve, self.level,
        )
        if self.level:
            await interaction.response.send_message(
                f"仲介レベル: **{self.level.get('name', '無題')}**\n"
                "このレベルのスタッフロールに所属するメンバーから仲介人を指定しますか？",
                view=view,
                ephemeral=True,
            )
        else:
            await interaction.response.send_message("仲介人を指定しますか？", view=view, ephemeral=True)


class MediationMediatorChoiceView(discord.ui.View):
    def __init__(self, cog, panel_id, partner_id, trade_type, content, my_item, partner_item, fee, reserve, level=None):
        super().__init__(timeout=300)
        self.cog = cog
        self.panel_id = panel_id
        self.partner_id = partner_id
        self.trade_type = trade_type
        self.content = content
        self.my_item = my_item
        self.partner_item = partner_item
        self.fee = fee
        self.reserve = reserve
        self.level = level

    def _build_mediator_options(self, guild: discord.Guild):
        options = []
        seen = set()

        # レベル選択済みなら、そのレベルに紐づくスタッフロールのメンバーのみ
        if self.level:
            for rid in level_role_ids(self.level):
                role = guild.get_role(rid)
                if not role:
                    continue
                for m in role.members:
                    if m.bot or m.id in seen:
                        continue
                    seen.add(m.id)
                    options.append(discord.SelectOption(label=m.display_name[:100], value=str(m.id)))
            return options

        # レベル未選択時は従来の仲介設定（role_ids / member_ids）へフォールバック
        data = load_mediation_data()
        g = data.get(str(guild.id), {})
        for rid in g.get("role_ids", []):
            role = guild.get_role(rid)
            if not role:
                continue
            for m in role.members:
                if m.bot or m.id in seen:
                    continue
                seen.add(m.id)
                options.append(discord.SelectOption(label=m.display_name[:100], value=str(m.id)))
        for uid in g.get("member_ids", []):
            if uid in seen:
                continue
            m = guild.get_member(uid)
            if not m or m.bot:
                continue
            seen.add(m.id)
            options.append(discord.SelectOption(label=m.display_name[:100], value=str(m.id)))
        return options

    @discord.ui.button(label="指定する", style=discord.ButtonStyle.success, custom_id="mediation_mediator_yes")
    async def yes(self, interaction, button):
        options = self._build_mediator_options(interaction.guild)
        if not options:
            if self.level:
                await interaction.response.send_message(
                    "選択した仲介レベルのスタッフロールに所属するメンバーが見つかりません。",
                    ephemeral=True,
                )
            else:
                await interaction.response.send_message(
                    "仲介できるメンバーが見つかりません。",
                    ephemeral=True,
                )
            return
        view = MediationMediatorSelectView(
            self.cog, self.panel_id, self.partner_id, self.trade_type,
            self.content, self.my_item, self.partner_item, self.fee,
            self.reserve, options[:25], self.level,
        )
        await interaction.response.edit_message(content="仲介人を選択してください。", view=view)

    @discord.ui.button(label="指定しない", style=discord.ButtonStyle.secondary, custom_id="mediation_mediator_no")
    async def no(self, interaction, button):
        await self._create_ticket(interaction, None)

    async def _create_ticket(self, interaction, mediator_id):
        data = load_mediation_data()
        gid = str(interaction.guild.id)
        g = data.get(gid, {})
        request_category_id = g.get("request_category_id")
        if not request_category_id:
            await interaction.response.send_message("仲介依頼のチケット作成カテゴリーが設定されていません。", ephemeral=True); return
        category = interaction.guild.get_channel(request_category_id)
        if not isinstance(category, discord.CategoryChannel):
            await interaction.response.send_message("チケット作成カテゴリーが見つかりません。", ephemeral=True); return
        if self.reserve:
            modal = MediationReserveTimeModal(
                self.cog, self.panel_id, self.partner_id, self.trade_type,
                self.content, self.my_item, self.partner_item, self.fee,
                mediator_id, self.level,
            )
            await interaction.response.send_modal(modal); return
        await self.cog.create_mediation_ticket(
            interaction.guild, interaction.user, self.partner_id, mediator_id,
            self.trade_type, self.content, self.my_item, self.partner_item,
            category, fee=self.fee, level=self.level,
        )
        await interaction.response.send_message("仲介依頼チケットを作成しました。", ephemeral=True)


class MediationMediatorSelect(discord.ui.Select):
    def __init__(self, cog, panel_id, partner_id, trade_type, content, my_item, partner_item, fee, reserve, options, level=None):
        super().__init__(placeholder="🔍 仲介人を選択（検索可能）", options=options, custom_id=f"mediation_mediator_select_{uuid.uuid4().hex[:8]}")
        self.cog = cog
        self.panel_id = panel_id
        self.partner_id = partner_id
        self.trade_type = trade_type
        self.content = content
        self.my_item = my_item
        self.partner_item = partner_item
        self.fee = fee
        self.reserve = reserve
        self.level = level

    async def callback(self, interaction: discord.Interaction):
        mediator_id = int(self.values[0])
        view = MediationMediatorConfirmView(
            self.cog, self.panel_id, self.partner_id, self.trade_type,
            self.content, self.my_item, self.partner_item, self.fee,
            self.reserve, mediator_id, self.level,
        )
        await interaction.response.edit_message(content=f"仲介人: <@{mediator_id}>\nこの内容でチケットを作成しますか？", view=view)


class MediationMediatorSelectView(discord.ui.View):
    def __init__(self, cog, panel_id, partner_id, trade_type, content, my_item, partner_item, fee, reserve, options, level=None):
        super().__init__(timeout=300)
        self.cog = cog
        self.panel_id = panel_id
        self.partner_id = partner_id
        self.trade_type = trade_type
        self.content = content
        self.my_item = my_item
        self.partner_item = partner_item
        self.fee = fee
        self.reserve = reserve
        self.level = level
        self.add_item(MediationMediatorSelect(
            cog, panel_id, partner_id, trade_type,
            content, my_item, partner_item, fee, reserve, options, level,
        ))


class MediationMediatorConfirmView(discord.ui.View):
    def __init__(self, cog, panel_id, partner_id, trade_type, content, my_item, partner_item, fee, reserve, mediator_id, level=None):
        super().__init__(timeout=300)
        self.cog = cog
        self.panel_id = panel_id
        self.partner_id = partner_id
        self.trade_type = trade_type
        self.content = content
        self.my_item = my_item
        self.partner_item = partner_item
        self.fee = fee
        self.reserve = reserve
        self.mediator_id = mediator_id
        self.level = level

    @discord.ui.button(label="作成", style=discord.ButtonStyle.success, custom_id="mediation_confirm_create")
    async def create(self, interaction, button): await self._create(interaction)

    @discord.ui.button(label="キャンセル", style=discord.ButtonStyle.secondary, custom_id="mediation_confirm_cancel")
    async def cancel(self, interaction, button):
        await interaction.response.edit_message(content="キャンセルしました。", view=None)

    async def _create(self, interaction):
        data = load_mediation_data()
        gid = str(interaction.guild.id)
        g = data.get(gid, {})
        request_category_id = g.get("request_category_id")
        if not request_category_id:
            await interaction.response.send_message("仲介依頼のチケット作成カテゴリーが設定されていません。", ephemeral=True); return
        category = interaction.guild.get_channel(request_category_id)
        if not isinstance(category, discord.CategoryChannel):
            await interaction.response.send_message("チケット作成カテゴリーが見つかりません。", ephemeral=True); return
        if self.reserve:
            modal = MediationReserveTimeModal(
                self.cog, self.panel_id, self.partner_id, self.trade_type,
                self.content, self.my_item, self.partner_item, self.fee,
                self.mediator_id, self.level,
            )
            await interaction.response.send_modal(modal); return
        await self.cog.create_mediation_ticket(
            interaction.guild, interaction.user, self.partner_id, self.mediator_id,
            self.trade_type, self.content, self.my_item, self.partner_item,
            category, fee=self.fee, level=self.level,
        )
        await interaction.response.send_message("仲介依頼チケットを作成しました。", ephemeral=True)


class MediationReserveTimeModal(discord.ui.Modal):
    def __init__(self, cog, panel_id, partner_id, trade_type, content, my_item, partner_item, fee, mediator_id, level=None):
        super().__init__(title="予約時間の指定")
        self.cog = cog
        self.panel_id = panel_id
        self.partner_id = partner_id
        self.trade_type = trade_type
        self.content = content
        self.my_item = my_item
        self.partner_item = partner_item
        self.fee = fee
        self.mediator_id = mediator_id
        self.level = level
        self.time_input = discord.ui.TextInput(label="予約時間（例: 2026-10-15 21:00）", placeholder="YYYY-MM-DD HH:MM (JST)", required=True, max_length=30)
        self.add_item(self.time_input)

    async def on_submit(self, interaction):
        try:
            jst = pytz.timezone("Asia/Tokyo")
            dt = datetime.datetime.strptime(self.time_input.value.strip(), "%Y-%m-%d %H:%M")
            dt = jst.localize(dt)
            timestamp = int(dt.timestamp())
        except Exception:
            await interaction.response.send_message("時間の形式が正しくありません。例: 2026-10-15 21:00", ephemeral=True); return
        data = load_mediation_data()
        gid = str(interaction.guild.id)
        if gid not in data:
            data[gid] = {}
        reservations = data[gid].setdefault("reservations", [])
        res_id = uuid.uuid4().hex[:10]
        reservations.append({
            "id": res_id, "guild_id": interaction.guild.id,
            "requester_id": interaction.user.id, "partner_id": self.partner_id,
            "mediator_id": self.mediator_id, "trade_type": self.trade_type,
            "content": self.content, "my_item": self.my_item, "partner_item": self.partner_item,
            "fee": self.fee,
            "timestamp": timestamp, "channel_id": data[gid].get("request_category_id"),
            "level": self.level,
        })
        save_mediation_data(data)
        self.cog.schedule_mediation_reservation(res_id, timestamp)
        await interaction.response.send_message(
            f"予約を受け付けました。\n指定時刻: <t:{timestamp}:F> (<t:{timestamp}:R>)", ephemeral=True
        )


def build_mediation_ticket_embed(guild, requester_id, partner_id, mediator_id, trade_type, content, my_item, partner_item, fee="", embed_title=None, embed_description=None, status="進行中", level=None):
    embed = discord.Embed(
        title=embed_title or "🤝 仲介依頼",
        description=embed_description or "仲介依頼が作成されました。",
        color=discord.Color.blurple()
    )
    embed.add_field(name="仲介依頼者", value=f"<@{requester_id}>", inline=True)
    embed.add_field(name="取引相手", value=f"<@{partner_id}>", inline=True)
    if mediator_id:
        embed.add_field(name="仲介者", value=f"<@{mediator_id}>", inline=True)
    else:
        embed.add_field(name="仲介者", value="未指定（スタッフロールをメンション）", inline=True)
    embed.add_field(name="取引内容", value=trade_type, inline=True)
    if level:
        role_ids = level_role_ids(level)
        roles_text_list = []
        for rid in role_ids:
            role = guild.get_role(rid) if rid else None
            roles_text_list.append(role.mention if role else "未設定")
        role_text = "\n".join(roles_text_list) if roles_text_list else "未設定"
        embed.add_field(
            name="仲介レベル",
            value=f"{display_emoji(guild, level.get('emoji', '📝'))} **{level.get('name', '無題')}**\n{level.get('description') or '説明なし'}\nスタッフロール: {role_text}",
            inline=False
        )
    embed.add_field(name="📝 内容", value=f"```{content or 'なし'}```", inline=False)
    embed.add_field(name="📤 自分の出す内容", value=f"```{my_item or 'なし'}```", inline=False)
    embed.add_field(name="📥 相手を出す内容", value=f"```{partner_item or 'なし'}```", inline=False)
    embed.add_field(name="💰 仲介料", value=f"```{fee or 'なし'}```", inline=False)
    embed.add_field(name="ステータス", value=status, inline=False)
    return embed


def build_mediation_ticket_layout(guild, requester_id, partner_id, mediator_id, trade_type, content, my_item, partner_item, fee="", embed_title=None, embed_description=None, status="進行中", level=None, view=None, mention=None):
    mediator_text = f"<@{mediator_id}>" if mediator_id else "未指定（スタッフロールをメンション）"
    description = (
        f"{embed_description or '仲介依頼が作成されました。'}\n\n"
        f"**仲介依頼者:** <@{requester_id}>\n"
        f"**取引相手:** <@{partner_id}>\n"
        f"**仲介者:** {mediator_text}\n"
        f"**取引内容:** {trade_type}"
    )
    fields = []
    if level:
        role_ids = level_role_ids(level)
        roles_text_list = []
        for rid in role_ids:
            role = guild.get_role(rid) if rid else None
            roles_text_list.append(role.mention if role else "未設定")
        role_text = "\n".join(roles_text_list) if roles_text_list else "未設定"
        fields.append((
            "仲介レベル",
            f"{display_emoji(guild, level.get('emoji', '📝'))} **{level.get('name', '無題')}**\n{level.get('description') or '説明なし'}\nスタッフロール: {role_text}",
        ))
    fields.append(("📝 内容", f"```{content or 'なし'}```"))
    fields.append(("📤 自分の出す内容", f"```{my_item or 'なし'}```"))
    fields.append(("📥 相手を出す内容", f"```{partner_item or 'なし'}```"))
    fields.append(("💰 仲介料", f"```{fee or 'なし'}```"))
    fields.append(("ステータス", status))
    return build_panel_layout(
        embed_title or "🤝 仲介依頼",
        description,
        color=discord.Color.blurple(),
        fields=fields,
        view=view,
        mention=mention,
    )


class MediationTicketControlView(discord.ui.View):
    def __init__(self, cog, ticket_id):
        super().__init__(timeout=None)
        self.cog = cog
        self.ticket_id = ticket_id
        self.abort_button.custom_id = f"med_abort_{ticket_id}"
        self.support_button.custom_id = f"med_support_{ticket_id}"
        self.complete_button.custom_id = f"med_complete_{ticket_id}"

    @discord.ui.button(label="仲介依頼中断", style=discord.ButtonStyle.danger, emoji="⛔", custom_id="med_abort_default")
    async def abort_button(self, interaction, button):
        ticket = self.cog.mediation_tickets.get(self.ticket_id)
        if not ticket:
            await interaction.response.send_message("チケット情報が見つかりません。", ephemeral=True); return
        if interaction.user.id not in self.cog.get_mediation_staff_ids(interaction.guild, ticket):
            await interaction.response.send_message("仲介人のみ実行できます。", ephemeral=True); return
        await interaction.response.send_message("中断処理を開始します。", ephemeral=True)
        requester = ticket["requester_id"]
        partner = ticket["partner_id"]
        resume_layout = build_panel_layout(
            "仲介依頼の中断",
            "5分後にこの仲介依頼は中断されます。",
            color=discord.Color.orange(),
            view=MediationResumeView(self.cog, self.ticket_id),
            mention=f"<@{requester}> <@{partner}>",
        )
        await interaction.channel.send(view=resume_layout, allowed_mentions=PING_USERS_ROLES)

        async def abort_after():
            await asyncio.sleep(300)
            t = self.cog.mediation_tickets.get(self.ticket_id)
            if not t or t.get("resumed"):
                return
            try:
                await interaction.channel.delete(reason="仲介依頼中断")
            except discord.HTTPException:
                pass
            self.cog.mediation_tickets.pop(self.ticket_id, None)

        asyncio.create_task(abort_after())

    @discord.ui.button(label="仲介対応", style=discord.ButtonStyle.primary, emoji="🤝", custom_id="med_support_default")
    async def support_button(self, interaction, button):
        ticket = self.cog.mediation_tickets.get(self.ticket_id)
        if not ticket:
            await interaction.response.send_message("チケット情報が見つかりません。", ephemeral=True); return
        if interaction.user.id not in self.cog.get_mediation_staff_ids(interaction.guild, ticket):
            await interaction.response.send_message("仲介人のみ実行できます。", ephemeral=True); return
        await interaction.response.send_message("対応を開始しました。", ephemeral=True)
        ticket["supported_by"] = interaction.user.id
        guild = interaction.guild
        channel = interaction.channel
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_channels=True, read_message_history=True),
        }
        requester = guild.get_member(ticket["requester_id"])
        if requester:
            overwrites[requester] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)
        partner = guild.get_member(ticket["partner_id"])
        if partner:
            overwrites[partner] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)
        overwrites[interaction.user] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)
        try:
            await channel.edit(overwrites=overwrites)
        except discord.HTTPException:
            pass
        await interaction.channel.send(f"{interaction.user.mention} が対応を開始します🤝🥳")

    @discord.ui.button(label="対応完了", style=discord.ButtonStyle.success, emoji="✅", custom_id="med_complete_default")
    async def complete_button(self, interaction, button):
        ticket = self.cog.mediation_tickets.get(self.ticket_id)
        if not ticket:
            await interaction.response.send_message("チケット情報が見つかりません。", ephemeral=True); return
        if interaction.user.id not in self.cog.get_mediation_staff_ids(interaction.guild, ticket):
            await interaction.response.send_message("仲介人のみ実行できます。", ephemeral=True); return
        requester = ticket["requester_id"]
        partner = ticket["partner_id"]
        mediator = ticket.get("supported_by") or ticket.get("mediator_id")
        complete_layout = build_panel_layout(
            "仲介が完了しました。",
            (f"仲介者 <@{mediator}>" if mediator else "仲介者 未指定")
            + "\n\nご利用ありがとうございました、\n↓下の**評価する**から仲介人の評価をお願い致します。",
            color=discord.Color.green(),
            view=MediationReviewStartView(self.cog, self.ticket_id),
            mention=f"<@{requester}> <@{partner}>",
        )
        await interaction.response.send_message("完了処理を実行しました。", ephemeral=True)
        await interaction.channel.send(view=complete_layout, allowed_mentions=PING_USERS_ROLES)
        ticket["status"] = "完了"


class MediationResumeView(discord.ui.View):
    def __init__(self, cog, ticket_id):
        super().__init__(timeout=None)
        self.cog = cog
        self.ticket_id = ticket_id
        self.resume_button.custom_id = f"med_resume_{ticket_id}"

    @discord.ui.button(label="依頼を再開する", style=discord.ButtonStyle.success, custom_id="med_resume_default")
    async def resume_button(self, interaction, button):
        ticket = self.cog.mediation_tickets.get(self.ticket_id)
        if not ticket:
            await interaction.response.send_message("チケット情報が見つかりません。", ephemeral=True); return
        ticket["resumed"] = True
        await interaction.response.send_message("依頼を再開しました。", ephemeral=True)
        try:
            await interaction.message.delete()
        except discord.HTTPException:
            pass


class MediationReviewStartView(discord.ui.View):
    def __init__(self, cog, ticket_id):
        super().__init__(timeout=None)
        self.cog = cog
        self.ticket_id = ticket_id
        self.review_button.custom_id = f"med_review_{ticket_id}"
        self.end_button.custom_id = f"med_end_{ticket_id}"

    def _build_review_options(self, guild: discord.Guild, ticket: dict):
        options = []
        seen = set()

        def add_member(m):
            if not m or m.bot or m.id in seen:
                return
            seen.add(m.id)
            options.append(discord.SelectOption(label=m.display_name[:100], value=str(m.id)))

        # 1) 実際に対応した人（supported_by）
        if ticket.get("supported_by"):
            add_member(guild.get_member(ticket["supported_by"]))

        # 2) 明示的に指定された仲介者（mediator_id）
        if ticket.get("mediator_id"):
            add_member(guild.get_member(ticket["mediator_id"]))

        # 3) 追加された人（extra_mediators）
        for uid in ticket.get("extra_mediators", []):
            add_member(guild.get_member(uid))

        # 4) チケット作成時に選んだレベルに紐づくスタッフロール保持者
        level = ticket.get("level")
        if isinstance(level, dict):
            for rid in level_role_ids(level):
                role = guild.get_role(rid)
                if not role:
                    continue
                for m in role.members:
                    add_member(m)

        # 5) フォールバック: 上記いずれも無い場合のみ /仲介設定 の設定を使う
        if not options:
            data = load_mediation_data()
            g = data.get(str(guild.id), {})
            for rid in g.get("role_ids", []):
                role = guild.get_role(rid)
                if not role:
                    continue
                for m in role.members:
                    add_member(m)
            for uid in g.get("member_ids", []):
                add_member(guild.get_member(uid))

        return options

    @discord.ui.button(label="評価する", style=discord.ButtonStyle.primary, emoji="⭐", custom_id="med_review_default")
    async def review_button(self, interaction, button):
        ticket = self.cog.mediation_tickets.get(self.ticket_id)
        if not ticket:
            await interaction.response.send_message("チケット情報が見つかりません。", ephemeral=True)
            return
        options = self._build_review_options(interaction.guild, ticket)
        if not options:
            await interaction.response.send_message("評価できる仲介者が見つかりません。", ephemeral=True)
            return
        view = MediationReviewMediatorSelectView(self.cog, self.ticket_id, options[:25])
        await interaction.response.send_message("仲介者を選んでください。", view=view, ephemeral=True)

    @discord.ui.button(label="仲介依頼を終了する", style=discord.ButtonStyle.danger, emoji="🔚", custom_id="med_end_default")
    async def end_button(self, interaction, button):
        ticket = self.cog.mediation_tickets.get(self.ticket_id)
        if not ticket:
            await interaction.response.send_message("チケット情報が見つかりません。", ephemeral=True)
            return
        supported_by = ticket.get("supported_by")
        if not supported_by or interaction.user.id != supported_by:
            await interaction.response.send_message("仲介対応した人のみ実行できます。", ephemeral=True)
            return
        await interaction.response.send_message("5秒以内に削除します。", ephemeral=True)

        async def delete_later():
            await asyncio.sleep(5)
            try:
                await interaction.channel.delete(reason="仲介依頼終了")
            except discord.HTTPException:
                pass
            self.cog.mediation_tickets.pop(self.ticket_id, None)

        asyncio.create_task(delete_later())


class MediationReviewMediatorSelect(discord.ui.Select):
    def __init__(self, cog, ticket_id, options):
        super().__init__(placeholder="仲介者を選択", options=options, custom_id=f"med_review_mediator_{uuid.uuid4().hex[:8]}")
        self.cog = cog
        self.ticket_id = ticket_id

    async def callback(self, interaction: discord.Interaction):
        mediator_id = int(self.values[0])
        modal = MediationReviewModal(self.cog, self.ticket_id, mediator_id)
        await interaction.response.send_modal(modal)


class MediationReviewMediatorSelectView(discord.ui.View):
    def __init__(self, cog, ticket_id, options):
        super().__init__(timeout=300)
        self.cog = cog
        self.ticket_id = ticket_id
        self.add_item(MediationReviewMediatorSelect(cog, ticket_id, options))


class MediationReviewModal(discord.ui.Modal):
    def __init__(self, cog, ticket_id, mediator_id):
        super().__init__(title="仲介実績レビュー")
        self.cog = cog
        self.ticket_id = ticket_id
        self.mediator_id = mediator_id
        self.rating_input = discord.ui.TextInput(label="評価（1〜5）", placeholder="5", required=True, max_length=1)
        self.review_input = discord.ui.TextInput(label="レビュー", style=discord.TextStyle.paragraph, required=True, max_length=1000)
        self.add_item(self.rating_input)
        self.add_item(self.review_input)

    async def on_submit(self, interaction):
        try:
            rating = int(self.rating_input.value.strip())
            if rating < 1 or rating > 5:
                raise ValueError
        except ValueError:
            await interaction.response.send_message("評価は1〜5の数字で入力してください。", ephemeral=True); return
        ticket = self.cog.mediation_tickets.get(self.ticket_id)
        if not ticket:
            await interaction.response.send_message("チケット情報が見つかりません。", ephemeral=True); return
        data = load_mediation_data()
        gid = str(interaction.guild.id)
        g = data.get(gid, {})
        counter_id = g.get("counter_channel_id")
        embed = discord.Embed(title="🤝 仲介実績レビュー", color=discord.Color.green(), timestamp=discord.utils.utcnow())
        embed.add_field(name="仲介依頼者", value=f"<@{ticket['requester_id']}>", inline=True)
        embed.add_field(name="仲介者", value=f"<@{self.mediator_id}>", inline=True)
        embed.add_field(name="評価", value=f"{'⭐' * rating} {rating}/5", inline=False)
        embed.add_field(name="レビュー", value=self.review_input.value, inline=False)
        embed.set_footer(text=f"Review by {interaction.user.display_name} / ID: {interaction.user.id}")
        if counter_id:
            counter = interaction.guild.get_channel(counter_id)
            if isinstance(counter, discord.TextChannel):
                try:
                    await counter.send(embed=embed)
                except discord.HTTPException:
                    pass
                if g.get("counter_enabled"):
                    count = g.get("counter_count", 0) + 1
                    g["counter_count"] = count
                    save_mediation_data(data)
                    try:
                        await counter.edit(name=f"{counter.name.split(' -')[0]} -{count}")
                    except discord.HTTPException:
                        pass
        await interaction.response.send_message("レビューを送信しました。", ephemeral=True)


class MediationReservationCancelSelect(discord.ui.Select):
    def __init__(self, cog, options):
        super().__init__(placeholder="キャンセルする予約を選択", options=options, custom_id=f"mediation_reservation_cancel_{uuid.uuid4().hex[:8]}")
        self.cog = cog

    async def callback(self, interaction: discord.Interaction):
        res_id = self.values[0]
        data = load_mediation_data()
        gid = str(interaction.guild.id)
        g = data.get(gid, {})
        reservations = g.get("reservations", [])
        target = None
        for r in reservations:
            if r.get("id") == res_id:
                target = r; break
        if not target:
            await interaction.response.edit_message(content="予約が見つかりません。", view=None); return
        is_staff = interaction.user.id in self.cog.get_mediation_staff_ids(interaction.guild, {})
        if not is_staff and target.get("requester_id") != interaction.user.id:
            await interaction.response.edit_message(content="この予約をキャンセルする権限がありません。", view=None); return
        g["reservations"] = [r for r in reservations if r.get("id") != res_id]
        save_mediation_data(data)
        self.cog.mediation_reservation_tasks.pop(res_id, None)
        await interaction.response.edit_message(content=f"予約ID `{res_id}` をキャンセルしました。", view=None)


class MediationReservationCancelView(discord.ui.View):
    def __init__(self, cog, options):
        super().__init__(timeout=120)
        self.cog = cog
        self.add_item(MediationReservationCancelSelect(cog, options))


# =========================================================
# MAIN COG
# =========================================================

class SlashCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.active_giveaways = {}
        self.ended_giveaways = {}
        loaded_vouch_panels = load_json("vouch_panels.json")
        self.vouch_panels = loaded_vouch_panels if isinstance(loaded_vouch_panels, dict) else {}
        self.status_panels = load_status_panel_data()
        self.ticket_panels = load_ticket_panel_data()
        self.active_tickets = {}
        self.periodic_tasks = {}
        self.invite_cache = {}
        self.mediation_tickets = {}
        self.mediation_reservation_tasks = {}

    async def cog_load(self):
        # Restore persistent Vouch panel buttons after restart.
        try:
            register_vouch_persistent_views(self)
        except Exception as error:
            print(f"[Vouch] Persistent view registration error: {error}")

        data = load_periodic_message_data()
        for gid, items in data.items():
            for pid, info in items.items():
                if info.get("active"):
                    self._start_periodic_task(gid, pid, info)
        med = load_mediation_data()
        for gid, g in med.items():
            for r in g.get("reservations", []):
                self.schedule_mediation_reservation(r["id"], r["timestamp"])

    async def refresh_status(self, panel):
        channel = self.bot.get_channel(panel["channel_id"])
        if not isinstance(channel, discord.TextChannel):
            return
        try:
            message = await channel.fetch_message(panel["message_id"])
            view = StatusSelectView(self, panel["id"])
            layout = build_status_layout(channel.guild, panel["staff"], view, panel.get("description"))
            await edit_panel_message(message, layout)
        except discord.HTTPException:
            pass

    def _start_periodic_task(self, gid, pid, info):
        key = f"{gid}:{pid}"
        if key in self.periodic_tasks:
            return

        async def runner():
            while True:
                data = load_periodic_message_data()
                cur = data.get(gid, {}).get(pid)
                if not cur or not cur.get("active"):
                    break
                interval = cur["interval"]
                now = time.time()
                last = cur.get("last_sent", 0)
                wait = max(1, interval - (now - last))
                await asyncio.sleep(wait)
                data = load_periodic_message_data()
                cur = data.get(gid, {}).get(pid)
                if not cur or not cur.get("active"):
                    break
                channel = self.bot.get_channel(int(cur["channel_id"]))
                if isinstance(channel, discord.TextChannel):
                    try:
                        if cur.get("image_url"):
                            embed = discord.Embed(description=cur["text"])
                            embed.set_image(url=cur["image_url"])
                            await channel.send(embed=embed)
                        else:
                            await channel.send(cur["text"])
                    except discord.HTTPException:
                        pass
                cur["last_sent"] = time.time()
                data[gid][pid] = cur
                save_periodic_message_data(data)
            self.periodic_tasks.pop(key, None)

        task = asyncio.create_task(runner())
        self.periodic_tasks[key] = task

    def get_mediation_staff_ids(self, guild, ticket):
        """チケットで許可されるスタッフ ID を返す。
        - 明示的に指定された mediator
        - 追加された extra_mediators
        - チケット作成時に選ばれたレベルのロール保持者
        - 上記いずれも無い場合は mediation_data の role_ids / member_ids
        """
        ids = set()

        level = ticket.get("level")
        if isinstance(level, dict):
            for rid in level_role_ids(level):
                role = guild.get_role(rid)
                if role:
                    for m in role.members:
                        ids.add(m.id)

        mid = ticket.get("mediator_id")
        if mid:
            ids.add(mid)

        for uid in ticket.get("extra_mediators", []):
            ids.add(uid)

        if not ids:
            data = load_mediation_data()
            g = data.get(str(guild.id), {})
            for uid in g.get("member_ids", []):
                ids.add(uid)
            for rid in g.get("role_ids", []):
                role = guild.get_role(rid)
                if role:
                    for m in role.members:
                        ids.add(m.id)
        return ids

    async def create_mediation_ticket(self, guild, requester, partner_id, mediator_id, trade_type, content, my_item, partner_item, category, fee="", level=None):
        ticket_id = uuid.uuid4().hex[:10]
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            requester: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True),
            guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_channels=True, read_message_history=True),
        }
        partner = guild.get_member(partner_id)
        if partner:
            overwrites[partner] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)
        if mediator_id:
            mediator = guild.get_member(mediator_id)
            if mediator:
                overwrites[mediator] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)
        else:
            data = load_mediation_data()
            g = data.get(str(guild.id), {})
            for rid in g.get("role_ids", []):
                role = guild.get_role(rid)
                if role:
                    overwrites[role] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)
        level_roles = []
        if level:
            for rid in level_role_ids(level):
                r = guild.get_role(rid)
                if r:
                    level_roles.append(r)
                    overwrites[r] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)
        try:
            ticket_channel = await guild.create_text_channel(
                name=f"mediation-{requester.name}"[:100], category=category,
                overwrites=overwrites, topic=f"mediation_ticket:{ticket_id}"
            )
        except discord.HTTPException:
            return None
        data = load_mediation_data()
        g = data.get(str(guild.id), {})
        mention_text = f"{requester.mention} <@{partner_id}>"
        if mediator_id:
            mention_text += f" <@{mediator_id}>"
        else:
            for rid in g.get("role_ids", []):
                role = guild.get_role(rid)
                if role:
                    mention_text += f" {role.mention}"
        for r in level_roles:
            mention_text += f" {r.mention}"
        view = MediationTicketControlView(self, ticket_id)
        layout = build_mediation_ticket_layout(
            guild, requester.id, partner_id, mediator_id,
            trade_type, content, my_item, partner_item, fee,
            g.get("ticket_embed_title"), g.get("ticket_embed_description"),
            level=level, view=view, mention=mention_text,
        )
        message = await ticket_channel.send(view=layout, allowed_mentions=PING_USERS_ROLES)
        self.mediation_tickets[ticket_id] = {
            "id": ticket_id, "guild_id": guild.id,
            "channel_id": ticket_channel.id, "message_id": message.id,
            "requester_id": requester.id, "partner_id": partner_id,
            "mediator_id": mediator_id, "trade_type": trade_type,
            "content": content, "my_item": my_item, "partner_item": partner_item,
            "fee": fee,
            "status": "進行中", "resumed": False, "supported_by": None,
            "level": level,
        }
        return ticket_channel

    def schedule_mediation_reservation(self, res_id, timestamp):
        if res_id in self.mediation_reservation_tasks:
            return

        async def runner():
            wait = max(1, timestamp - time.time())
            await asyncio.sleep(wait)
            data = load_mediation_data()
            target = None
            for g, gdata in data.items():
                for r in gdata.get("reservations", []):
                    if r["id"] == res_id:
                        target = r; break
                if target:
                    break
            if not target:
                self.mediation_reservation_tasks.pop(res_id, None); return
            guild = self.bot.get_guild(target["guild_id"])
            if not guild:
                self.mediation_reservation_tasks.pop(res_id, None); return
            category_id = target.get("channel_id")
            category = guild.get_channel(category_id) if category_id else None
            if not isinstance(category, discord.CategoryChannel):
                self.mediation_reservation_tasks.pop(res_id, None); return
            requester = guild.get_member(target["requester_id"])
            if not requester:
                self.mediation_reservation_tasks.pop(res_id, None); return
            await self.create_mediation_ticket(
                guild, requester, target["partner_id"], target.get("mediator_id"),
                target["trade_type"], target["content"], target["my_item"], target["partner_item"], category,
                fee=target.get("fee", ""),
                level=target.get("level"),
            )
            data = load_mediation_data()
            for g, gdata in data.items():
                gdata["reservations"] = [r for r in gdata.get("reservations", []) if r["id"] != res_id]
            save_mediation_data(data)
            self.mediation_reservation_tasks.pop(res_id, None)

        task = asyncio.create_task(runner())
        self.mediation_reservation_tasks[res_id] = task

    async def show_mediation_reservations(self, interaction: discord.Interaction):
        if not interaction.guild:
            return await interaction.response.send_message("サーバー内で実行してください。", ephemeral=True)
        data = load_mediation_data()
        gid = str(interaction.guild.id)
        g = data.get(gid, {})
        reservations = g.get("reservations", [])
        if not reservations:
            return await interaction.response.send_message("予約はありません。", ephemeral=True)
        is_staff = interaction.user.id in self.get_mediation_staff_ids(interaction.guild, {})
        targets = reservations if is_staff else [r for r in reservations if r.get("requester_id") == interaction.user.id]
        if not targets:
            return await interaction.response.send_message("あなたの予約はありません。", ephemeral=True)
        embed = discord.Embed(title="📅 仲介予約一覧", color=discord.Color.blurple())
        for r in targets[:25]:
            ts = r.get("timestamp", 0)
            partner = f"<@{r.get('partner_id')}>" if r.get("partner_id") else "未設定"
            mediator = f"<@{r.get('mediator_id')}>" if r.get("mediator_id") else "未指定"
            level = r.get("level")
            level_text = f"{display_emoji(interaction.guild, level.get('emoji', '📝'))} {level.get('name', '')}" if level else "未設定"
            embed.add_field(
                name=f"予約ID: {r.get('id', '不明')}",
                value=(
                    f"依頼者: <@{r.get('requester_id')}>\n"
                    f"取引相手: {partner}\n"
                    f"仲介者: {mediator}\n"
                    f"取引内容: {r.get('trade_type', '不明')}\n"
                    f"仲介レベル: {level_text}\n"
                    f"内容: {r.get('content', '')[:100]}\n"
                    f"仲介料: {r.get('fee') or 'なし'}\n"
                    f"予定時刻: <t:{ts}:F> (<t:{ts}:R>)"
                ),
                inline=False
            )
        await interaction.response.send_message(embed=embed, ephemeral=True)

    async def cancel_mediation_reservation(self, interaction: discord.Interaction):
        if not interaction.guild:
            return await interaction.response.send_message("サーバー内で実行してください。", ephemeral=True)
        data = load_mediation_data()
        gid = str(interaction.guild.id)
        g = data.get(gid, {})
        reservations = g.get("reservations", [])
        if not reservations:
            return await interaction.response.send_message("予約はありません。", ephemeral=True)
        is_staff = interaction.user.id in self.get_mediation_staff_ids(interaction.guild, {})
        targets = reservations if is_staff else [r for r in reservations if r.get("requester_id") == interaction.user.id]
        if not targets:
            return await interaction.response.send_message("キャンセルできる予約がありません。", ephemeral=True)
        options = []
        for r in targets[:25]:
            ts = r.get("timestamp", 0)
            options.append(discord.SelectOption(
                label=f"予約ID: {r.get('id', '不明')}"[:100],
                description=f"<t:{ts}:F> / 相手: <@{r.get('partner_id')}>"[:100],
                value=r.get("id")
            ))
        view = MediationReservationCancelView(self, options)
        await interaction.response.send_message("キャンセルする予約を選択してください。", view=view, ephemeral=True)

    # -----------------------------------------------------
    # /nuke
    # -----------------------------------------------------

    @app_commands.command(name="nuke", description="現在のテキストチャンネルを再作成します")
    async def nuke(self, interaction):
        if not isinstance(interaction.channel, discord.TextChannel):
            await interaction.response.send_message("テキストチャンネルで使用してください。", ephemeral=True); return
        await interaction.response.send_message("本当にこのチャンネルを再作成しますか？", view=ConfirmNukeView(interaction.channel), ephemeral=True)

    # -----------------------------------------------------
    # /ロック
    # -----------------------------------------------------

    @app_commands.command(name="ロック", description="チャンネルをロックします")
    @app_commands.describe(role="任意：@everyone以外に送信を禁止するロール（省略時は@everyoneのみ）")
    async def lock(self, interaction: discord.Interaction, role: discord.Role = None):
        if not interaction.guild or not isinstance(interaction.channel, discord.TextChannel):
            await interaction.response.send_message("テキストチャンネルで使用してください。", ephemeral=True); return
        channel = interaction.channel
        overwrites = channel.overwrites
        everyone_ow = overwrites.get(interaction.guild.default_role) or discord.PermissionOverwrite()
        everyone_ow.send_messages = False
        everyone_ow.create_public_threads = False
        everyone_ow.create_private_threads = False
        overwrites[interaction.guild.default_role] = everyone_ow
        if role is not None and not role.is_default():
            role_ow = overwrites.get(role) or discord.PermissionOverwrite()
            role_ow.send_messages = False
            role_ow.create_public_threads = False
            role_ow.create_private_threads = False
            overwrites[role] = role_ow
        try:
            await channel.edit(overwrites=overwrites)
        except discord.Forbidden:
            await interaction.response.send_message("Botにチャンネル管理権限がありません。", ephemeral=True); return
        except discord.HTTPException as e:
            await interaction.response.send_message(f"ロックに失敗しました: {e}", ephemeral=True); return
        embed = discord.Embed(
            description=(f"⚠️ {interaction.user.mention} : {channel.mention} をロックしました。\n`/アンロック` でチャンネルをアンロックできます"),
            color=discord.Color.orange()
        )
        await interaction.response.send_message(embed=embed)

    # -----------------------------------------------------
    # /アンロック
    # -----------------------------------------------------

    @app_commands.command(name="アンロック", description="チャンネルのロックを解除します")
    @app_commands.describe(role="任意：@everyone以外に解除するロール（省略時は@everyoneのみ）")
    async def unlock(self, interaction: discord.Interaction, role: discord.Role = None):
        if not interaction.guild or not isinstance(interaction.channel, discord.TextChannel):
            await interaction.response.send_message("テキストチャンネルで使用してください。", ephemeral=True); return
        channel = interaction.channel
        overwrites = channel.overwrites
        everyone_ow = overwrites.get(interaction.guild.default_role) or discord.PermissionOverwrite()
        everyone_ow.send_messages = None
        everyone_ow.create_public_threads = None
        everyone_ow.create_private_threads = None
        overwrites[interaction.guild.default_role] = everyone_ow
        if role is not None and not role.is_default():
            role_ow = overwrites.get(role) or discord.PermissionOverwrite()
            role_ow.send_messages = None
            role_ow.create_public_threads = None
            role_ow.create_private_threads = None
            overwrites[role] = role_ow
        try:
            await channel.edit(overwrites=overwrites)
        except discord.Forbidden:
            await interaction.response.send_message("Botにチャンネル管理権限がありません。", ephemeral=True); return
        except discord.HTTPException as e:
            await interaction.response.send_message(f"アンロックに失敗しました: {e}", ephemeral=True); return
        embed = discord.Embed(
            description=(f"✅ {interaction.user.mention} : {channel.mention} をアンロックしました。\n再び `/ロック` でチャンネルをロックできます"),
            color=discord.Color.green()
        )
        await interaction.response.send_message(embed=embed)

    # -----------------------------------------------------
    # /ロール付与
    # -----------------------------------------------------

    @app_commands.command(name="ロール付与", description="指定したユーザーまたは全員にロールを付与します")
    @app_commands.describe(role="付与するロール", target="付与対象（省略時は全員）")
    async def role_grant(self, interaction: discord.Interaction, role: discord.Role, target: discord.Member = None):
        if not interaction.guild:
            await interaction.response.send_message("サーバー内で使用してください。", ephemeral=True); return
        if role.is_default() or role.managed:
            await interaction.response.send_message("このロールは付与できません。", ephemeral=True); return
        await interaction.response.defer(ephemeral=True)
        if target is not None:
            targets = [target]
        else:
            targets = [m for m in interaction.guild.members if not m.bot and role not in m.roles]
        success = 0
        failed = 0
        for member in targets:
            try:
                await member.add_roles(role, reason=f"/ロール付与 by {interaction.user}")
                success += 1
            except (discord.Forbidden, discord.HTTPException):
                failed += 1
        if target is not None:
            msg = f"{target.mention} に {role.mention} を付与しました。"
        else:
            msg = f"{role.mention} を {success}人 に付与しました。"
            if failed:
                msg += f"（失敗: {failed}人）"
        await interaction.followup.send(msg, ephemeral=True)

    # -----------------------------------------------------
    # /配布作成
    # -----------------------------------------------------

    @app_commands.command(name="配布作成", description="複数商品を選べる配布企画を作成します")
    @app_commands.describe(
        title="配布パネルに表示するタイトル（タイトルのみ）",
        prizes="商品ごとに「商品名|当選枠」を入力。複数は ; で区切る（例: PayPay1000円|1;LTC|2）",
        duration="配布期間（例: 30m、1h、1d、1week）",
        bonus_role="当選確率を上げるロール（任意）",
        bonus_multiplier="対象ロールの抽選ウェイト倍率（例: 2）",
    )
    async def giveaway_create(
        self,
        interaction: discord.Interaction,
        title: str,
        prizes: str,
        duration: str,
        bonus_role: discord.Role = None,
        bonus_multiplier: app_commands.Range[int, 1, 20] = 2,
    ):
        if not isinstance(interaction.channel, discord.TextChannel):
            await interaction.response.send_message("テキストチャンネルで使用してください。", ephemeral=True)
            return
        try:
            seconds = parse_duration(duration)
        except ValueError as error:
            await interaction.response.send_message(str(error), ephemeral=True)
            return

        parsed = []
        for raw in prizes.split(";"):
            raw = raw.strip()
            if not raw:
                continue
            if "|" in raw:
                name, count_raw = raw.rsplit("|", 1)
                try:
                    count = int(count_raw.strip())
                except ValueError:
                    await interaction.response.send_message(
                        f"当選枠が数字ではありません: `{raw}`", ephemeral=True
                    )
                    return
            else:
                name, count = raw, 1
            name = name.strip()
            if not name or not 1 <= count <= 20:
                await interaction.response.send_message(
                    "商品名と当選枠（1～20）を正しく入力してください。", ephemeral=True
                )
                return
            parsed.append({"id": uuid.uuid4().hex[:8], "name": name, "winners": count})
        if not parsed or len(parsed) > 25:
            await interaction.response.send_message(
                "商品は1～25種類で指定してください。", ephemeral=True
            )
            return

        title = title.strip()
        if not title:
            await interaction.response.send_message("タイトルを入力してください。", ephemeral=True)
            return
        giveaway_id = uuid.uuid4().hex[:12]
        end_time = int(time.time() + seconds)
        view = GiveawayView(
            self, giveaway_id, parsed, end_time, interaction.user.id,
            title, bonus_role.id if bonus_role else None, bonus_multiplier
        )
        message = await interaction.channel.send(
            view=view.make_layout(), allowed_mentions=NO_PING
        )
        view.message = message
        self.active_giveaways[message.id] = view
        await interaction.response.send_message(
            f"配布企画を作成しました。商品{len(parsed)}種類・終了: <t:{end_time}:R>",
            ephemeral=True,
        )

        async def finish():
            try:
                await asyncio.sleep(seconds)
                if view.ended or view.cancelled:
                    return
                view.ended = True
                await view.refresh()
                view.draw_winners()
                try:
                    await view.send_result(view.message.channel)
                except discord.HTTPException:
                    pass
            except asyncio.CancelledError:
                pass
            except discord.HTTPException:
                pass
            finally:
                self.active_giveaways.pop(message.id, None)
                self.ended_giveaways[message.id] = view

        asyncio.create_task(finish())

    @app_commands.command(name="配布終了", description="開催中の配布を選択して即座に終了し、当選者を発表します")
    async def giveaway_stop(self, interaction):
        guild_giveaways = {}
        for mid, view in self.active_giveaways.items():
            if view.message and view.message.guild and view.message.guild.id == interaction.guild_id and not view.ended and not view.cancelled:
                guild_giveaways[mid] = view
        if not guild_giveaways:
            await interaction.response.send_message("開催中の配布が見つかりません。", ephemeral=True); return
        options = []
        for mid, view in list(guild_giveaways.items())[:25]:
            options.append(discord.SelectOption(
                label=f"{view.prize[:50]}",
                description=f"ID: {mid} / 参加者: {len(view.participants)}人",
                value=str(mid)
            ))
        view = StopGiveawayView(self, options)
        await interaction.response.send_message("終了する配布を選択してください。", view=view, ephemeral=True)

    @app_commands.command(name="配布再抽選", description="終了した配布を選択して当選者を再抽選します")
    async def giveaway_redraw(self, interaction):
        guild_giveaways = {}
        for mid, view in self.ended_giveaways.items():
            if view.message and view.message.guild and view.message.guild.id == interaction.guild_id and not view.cancelled:
                guild_giveaways[mid] = view
        if not guild_giveaways:
            await interaction.response.send_message("再抽選できる配布が見つかりません。", ephemeral=True); return
        options = []
        for mid, view in list(guild_giveaways.items())[:25]:
            options.append(discord.SelectOption(
                label=f"{view.prize[:50]}",
                description=f"ID: {mid} / 参加者: {len(view.participants)}人",
                value=str(mid)
            ))
        view = RedrawGiveawayView(self, options)
        await interaction.response.send_message("再抽選する配布を選択してください。", view=view, ephemeral=True)

    @app_commands.command(name="埋め込み送信", description="埋め込みメッセージを送信します（画像はファイル選択）")
    @app_commands.describe(title="埋め込みのタイトル", description="埋め込みの説明", color="色（例: ff0000、00ff00）", footer="フッター", image="画像ファイル（自分のPCから選択）")
    async def embed(self, interaction, title: str, description: str, color: str = None, footer: str = None, image: discord.Attachment = None):
        if not isinstance(interaction.channel, discord.TextChannel):
            await interaction.response.send_message("テキストチャンネルで使用してください。", ephemeral=True); return
        embed = discord.Embed(title=title, description=description, color=parse_color(color) or discord.Color.blurple())
        if footer:
            embed.set_footer(text=footer)
        file = None
        if image:
            file = await image.to_file()
            embed.set_image(url=f"attachment://{image.filename}")
        await interaction.response.send_message("埋め込みを送信しました。", ephemeral=True)
        if file:
            await interaction.channel.send(embed=embed, file=file)
        else:
            await interaction.channel.send(embed=embed)

    @app_commands.command(name="dm送信", description="指定したユーザーにDMを送信します")
    @app_commands.describe(user="送信先のユーザー", message="送信するメッセージ")
    async def dm_anc(self, interaction, user: discord.User, message: str):
        try:
            await user.send(message)
        except discord.Forbidden:
            await interaction.response.send_message("このユーザーにはDMを送信できません（DMを拒否している可能性があります）。", ephemeral=True); return
        except discord.HTTPException:
            await interaction.response.send_message("DMの送信に失敗しました。", ephemeral=True); return
        await interaction.response.send_message(f"{user.mention} にDMを送信しました。", ephemeral=True)

    @app_commands.command(name="認証パネル", description="認証パネルを作成します")
    @app_commands.describe(type="認証方法（計算認証 or ボタン認証）", title="パネルのタイトル（任意）", description="パネルの説明（任意）", role="認証後に付与するロール（省略時は選択メニュー）")
    @app_commands.choices(type=[
        app_commands.Choice(name="計算認証", value="math"),
        app_commands.Choice(name="ボタン認証", value="button")
    ])
    async def verify(self, interaction, type: app_commands.Choice[str] = None, title: str = "認証", description: str = "下のボタンから認証してください。", role: discord.Role = None):
        if not interaction.guild:
            await interaction.response.send_message("サーバー内で使用してください。", ephemeral=True); return
        verify_type = type.value if type else "button"
        if role is not None:
            if role.is_default() or role.managed:
                await interaction.response.send_message("このロールは設定できません。", ephemeral=True); return
            view = VerifyView(self, role, verify_type)
            layout = build_verify_layout(title, description, role, interaction.guild_id, view)
            await interaction.response.send_message("認証パネルを作成しました。", ephemeral=True)
            await interaction.channel.send(view=layout, allowed_mentions=NO_PING)
            return
        roles = [r for r in interaction.guild.roles if not r.is_default() and not r.managed and not r.is_premium_subscriber()]
        if not roles:
            await interaction.response.send_message("設定できるロールがありません。", ephemeral=True); return
        options = [discord.SelectOption(label=r.name[:100], value=str(r.id)) for r in roles[:25]]
        view = VerifyRoleSelectView(self, verify_type, title, description)
        view.role_select.options = options
        await interaction.response.send_message("認証後に付与するロールを選択してください。", view=view, ephemeral=True)

    @app_commands.command(name="実績パネル", description="実績記入パネルを作成します（固定メッセージ対応）")
    @app_commands.describe(
        destination="実績を送信するチャンネル",
        title="パネルタイトル",
        description="パネル説明",
        staff_role="任意：担当者選択肢に含めるロール",
        counter_channel="任意：実績数を表示するチャンネル",
    )
    async def vouch_panel(
        self,
        interaction: discord.Interaction,
        destination: discord.TextChannel,
        title: str,
        description: str,
        staff_role: discord.Role = None,
        counter_channel: discord.TextChannel = None,
    ):
        if not isinstance(interaction.channel, discord.TextChannel):
            await interaction.response.send_message("テキストチャンネルで使用してください。", ephemeral=True)
            return
        panel_id = uuid.uuid4().hex[:10]
        panel_data = {
            "id": panel_id,
            "guild_id": interaction.guild.id,
            "channel_id": interaction.channel.id,
            "message_id": None,
            "destination_id": destination.id,
            "staff_role_id": staff_role.id if staff_role else None,
            "title": title,
            "description": description,
            "count": 0,
            "use_111_start": True,
            "counter_id": counter_channel.id if counter_channel else None,
            "counter_base_name": counter_channel.name if counter_channel else None,
        }
        self.vouch_panels[panel_id] = panel_data
        layout = build_vouch_panel_layout(self, interaction.guild, panel_id, panel_data)
        await interaction.response.send_message("実績パネルを作成しました。", ephemeral=True)
        msg = await interaction.channel.send(view=layout, allowed_mentions=NO_PING)
        panel_data["message_id"] = msg.id
        save_vouch_panel_data(self.vouch_panels)


    @app_commands.command(name="実績パネル解除", description="実績記入パネルの固定・登録を解除します")
    async def vouch_panel_remove(self, interaction: discord.Interaction):
        if not interaction.guild:
            await interaction.response.send_message("サーバー内で使用してください。", ephemeral=True)
            return
        targets = [
            (pid, p) for pid, p in self.vouch_panels.items()
            if p.get("guild_id") == interaction.guild.id and p.get("channel_id") == interaction.channel_id
        ]
        if not targets:
            await interaction.response.send_message("このチャンネルに実績パネルはありません。", ephemeral=True)
            return
        for pid, p in targets:
            ch = interaction.guild.get_channel(p["channel_id"])
            if isinstance(ch, discord.TextChannel) and p.get("message_id"):
                try:
                    old_msg = await ch.fetch_message(p["message_id"])
                    await old_msg.delete()
                except discord.HTTPException:
                    pass
            self.vouch_panels.pop(pid, None)
        save_vouch_panel_data(self.vouch_panels)
        await interaction.response.send_message("実績パネルを解除しました。", ephemeral=True)

    @app_commands.command(name="対応状況スタッフ追加", description="対応状況パネルに表示するスタッフを追加します")
    @app_commands.describe(user="追加するスタッフ")
    async def status_staff_add(self, interaction: discord.Interaction, user: discord.Member):
        if not interaction.guild:
            await interaction.response.send_message("サーバー内で使用してください。", ephemeral=True); return
        data = load_status_staff_data()
        gid = str(interaction.guild.id)
        staff_ids = data.get(gid, [])
        if user.id in staff_ids:
            await interaction.response.send_message(f"{user.mention} は既にスタッフとして登録されています。", ephemeral=True); return
        staff_ids.append(user.id)
        data[gid] = staff_ids
        save_status_staff_data(data)
        for panel in self.status_panels.values():
            if panel.get("channel_id") and interaction.guild.get_channel(panel["channel_id"]):
                if not any(s["user_id"] == user.id for s in panel["staff"]):
                    panel["staff"].append({"user_id": user.id, "status": "対応可能", "emoji": "🟢", "message": ""})
                    await self.refresh_status(panel)
        await interaction.response.send_message(f"{user.mention} を対応状況スタッフに追加しました。", ephemeral=True)

    @app_commands.command(name="対応状況スタッフ削除", description="対応状況パネルからスタッフを削除します")
    @app_commands.describe(user="削除するスタッフ")
    async def status_staff_remove(self, interaction: discord.Interaction, user: discord.Member):
        if not interaction.guild:
            await interaction.response.send_message("サーバー内で使用してください。", ephemeral=True); return
        data = load_status_staff_data()
        gid = str(interaction.guild.id)
        staff_ids = data.get(gid, [])
        if user.id not in staff_ids:
            await interaction.response.send_message(f"{user.mention} はスタッフとして登録されていません。", ephemeral=True); return
        staff_ids.remove(user.id)
        data[gid] = staff_ids
        save_status_staff_data(data)
        for panel in self.status_panels.values():
            panel["staff"] = [s for s in panel["staff"] if s["user_id"] != user.id]
            await self.refresh_status(panel)
        await interaction.response.send_message(f"{user.mention} を対応状況スタッフから削除しました。", ephemeral=True)

    # -----------------------------------------------------
    # /チケット
    # -----------------------------------------------------

    @app_commands.command(name="チケット", description="チケット設定パネルを表示します（前回の設定を引き継ぎます）")
    async def ticket(self, interaction: discord.Interaction):
        if not interaction.guild:
            await interaction.response.send_message("サーバー内で使用してください。", ephemeral=True); return

        settings = get_guild_draft(interaction.guild.id)
        view = TicketSettingsView(self, interaction.user.id, interaction.guild.id, settings)
        view.root_interaction = interaction
        embed = build_ticket_settings_embed(view.settings, interaction.guild, self.bot)
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)

    @app_commands.command(name="チケットパネル編集", description="既存のチケットパネルを編集します")
    async def ticket_edit(self, interaction):
        guild_panels = {pid: panel for pid, panel in self.ticket_panels.items() if panel.get("channel_id")}
        if not guild_panels:
            await interaction.response.send_message("編集できるチケットパネルがありません。", ephemeral=True); return
        options = []
        for pid, panel in list(guild_panels.items())[:25]:
            options.append(discord.SelectOption(
                label=f"{panel.get('panel_title', panel.get('button_label', 'パネル'))[:50]}",
                description=f"ID: {pid}",
                value=pid
            ))
        view = TicketEditSelectView(self, options)
        await interaction.response.send_message("編集するチケットパネルを選択してください。", view=view, ephemeral=True)

    @app_commands.command(name="入室退出通知", description="メンバーの入室・退室通知を設定します")
    async def member_log(self, interaction: discord.Interaction):
        if not interaction.guild:
            return await interaction.response.send_message("サーバー内で実行してください。", ephemeral=True)
        data = load_member_log_data()
        gid = str(interaction.guild.id)
        entry = data.get(gid, {})
        entry = _member_log_default(interaction.guild.id)
        data[gid] = entry
        save_member_log_data(data)
        view = MemberLogSettingView(self, entry)
        await interaction.response.send_message(
            view=build_member_log_layout(interaction.guild.id, entry, view),
            ephemeral=True,
        )

    @app_commands.command(name="荒らし対策", description="荒らし対策の設定を行います")
    async def antiraid(self, interaction: discord.Interaction):
        if not interaction.guild:
            return await interaction.response.send_message("サーバー内で実行してください。", ephemeral=True)
        data = load_antiraid_data()
        gid = str(interaction.guild.id)
        if gid not in data:
            data[gid] = {"spam_enabled": False, "link_enabled": False, "ignore_user_ids": [], "ignore_role_ids": []}
            save_antiraid_data(data)
        embed = build_antiraid_embed(interaction.guild, data[gid])
        view = AntiraidSettingView(self)
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)

    @app_commands.command(name="固定メッセージ", description="固定メッセージを設定します")
    @app_commands.describe(channel="対象チャンネル", text="固定メッセージ本文")
    async def fixed_message(self, interaction: discord.Interaction, channel: discord.TextChannel, text: str):
        await interaction.response.defer(ephemeral=True)
        formatted = f"__**Stickied Message:**__\n\n{text}"
        data = load_fixed_message_data()
        gid = str(interaction.guild.id)
        if gid not in data:
            data[gid] = {}
        old = data[gid].get(str(channel.id))
        if old and old.get("message_id"):
            old_channel = interaction.guild.get_channel(old["channel_id"])
            if isinstance(old_channel, discord.TextChannel):
                try:
                    old_msg = await old_channel.fetch_message(old["message_id"])
                    await old_msg.delete()
                except discord.HTTPException:
                    pass
        data[gid][str(channel.id)] = {"channel_id": channel.id, "text": formatted, "message_id": None, "last_trigger_user_id": None}
        save_fixed_message_data(data)
        try:
            msg = await channel.send(formatted)
            data[gid][str(channel.id)]["message_id"] = msg.id
            save_fixed_message_data(data)
        except discord.HTTPException as e:
            await interaction.followup.send(f"送信に失敗しました: {e}", ephemeral=True); return
        await interaction.followup.send(
            "固定メッセージを設定しました。\nこのチャンネルにメッセージが送信されると、Botが自動で固定メッセージを投稿します。",
            ephemeral=True
        )

    @app_commands.command(name="固定メッセージ解除", description="固定メッセージを解除します")
    async def fixed_message_remove(self, interaction: discord.Interaction):
        if not interaction.guild:
            return await interaction.response.send_message("サーバー内で実行してください。", ephemeral=True)
        data = load_fixed_message_data()
        gid = str(interaction.guild.id)
        if gid not in data or not data[gid]:
            return await interaction.response.send_message("固定メッセージが設定されていません。", ephemeral=True)
        options = []
        for cid, info in list(data[gid].items())[:25]:
            channel = interaction.guild.get_channel(int(cid))
            ch_name = channel.name if channel else cid
            preview = info["text"][:50] + ("..." if len(info["text"]) > 50 else "")
            options.append(discord.SelectOption(label=f"#{ch_name}: {preview}", value=cid))
        view = FixedMessageRemoveView(options)
        await interaction.response.send_message("解除する固定メッセージを選択してください。", view=view, ephemeral=True)

    @app_commands.command(name="自動リアクション", description="指定チャンネルのメッセージに自動でリアクションします")
    async def auto_reaction(self, interaction: discord.Interaction):
        if not interaction.guild:
            return await interaction.response.send_message("サーバー内で実行してください。", ephemeral=True)
        data = load_auto_reaction_data()
        gid = str(interaction.guild.id)
        guild_data = data.get(gid, {})
        embed = build_auto_reaction_embed(interaction.guild, guild_data)
        view = AutoReactionSettingView(self)
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)

    @app_commands.command(name="自動リアクション解除", description="自動リアクションを解除します")
    async def auto_reaction_remove(self, interaction: discord.Interaction):
        if not interaction.guild:
            return await interaction.response.send_message("サーバー内で実行してください。", ephemeral=True)
        data = load_auto_reaction_data()
        gid = str(interaction.guild.id)
        if gid not in data or not data[gid]:
            return await interaction.response.send_message("自動リアクションが設定されていません。", ephemeral=True)
        options = []
        for cid, emojis in data[gid].items():
            channel = interaction.guild.get_channel(int(cid))
            ch_name = channel.name if channel else cid
            for e in emojis:
                options.append(discord.SelectOption(label=f"#{ch_name} : {e}", value=f"{cid}:{e}"))
        if not options:
            return await interaction.response.send_message("解除できるリアクションがありません。", ephemeral=True)
        view = AutoReactionRemoveView(options)
        await interaction.response.send_message("解除する絵文字を選択してください（複数可）。", view=view, ephemeral=True)

    @app_commands.command(name="ロール付与パネル", description="リアクションでロールを付与するパネルを作成します")
    @app_commands.describe(
        role1="1つ目のロール", emoji1="1つ目のロールの絵文字",
        role2="2つ目のロール（任意）", emoji2="2つ目のロールの絵文字（任意）",
        role3="3つ目のロール（任意）", emoji3="3つ目のロールの絵文字（任意）",
        role4="4つ目のロール（任意）", emoji4="4つ目のロールの絵文字（任意）",
        role5="5つ目のロール（任意）", emoji5="5つ目のロールの絵文字（任意）",
        role6="6つ目のロール（任意）", emoji6="6つ目のロールの絵文字（任意）",
        title="パネルのタイトル（任意）", description="パネルの説明（任意）",
    )
    async def role_panel(
        self, interaction: discord.Interaction,
        role1: discord.Role, emoji1: str,
        role2: discord.Role = None, emoji2: str = None,
        role3: discord.Role = None, emoji3: str = None,
        role4: discord.Role = None, emoji4: str = None,
        role5: discord.Role = None, emoji5: str = None,
        role6: discord.Role = None, emoji6: str = None,
        title: str = "ロール付与パネル",
        description: str = "以下のリアクションからロールを受け取ってください",
    ):
        if not interaction.channel or not isinstance(interaction.channel, discord.TextChannel):
            return await interaction.response.send_message("テキストチャンネルで使用してください。", ephemeral=True)
        pairs = []
        for role, emoji in [(role1, emoji1), (role2, emoji2), (role3, emoji3), (role4, emoji4), (role5, emoji5), (role6, emoji6)]:
            if role and emoji:
                if role.is_default() or role.managed:
                    continue
                pairs.append({"role_id": role.id, "emoji": emoji})
        if not pairs:
            return await interaction.response.send_message("有効なロールと絵文字の組み合わせがありません。", ephemeral=True)
        lines = []
        for p in pairs:
            role = interaction.guild.get_role(p["role_id"])
            if role:
                lines.append(f"{p['emoji']} → {role.mention}")
        layout = build_panel_layout(
            title, description,
            color=discord.Color.blurple(),
            fields=[("リアクション一覧", "\n".join(lines) if lines else "設定なし")],
            footer="もう一度押すとロールが外れます",
        )
        await interaction.response.send_message("パネルを作成しました。", ephemeral=True)
        message = await interaction.channel.send(view=layout, allowed_mentions=NO_PING)
        for p in pairs:
            try:
                await message.add_reaction(p["emoji"])
            except Exception as e:
                print(f"リアクション付与失敗: {e}")
        data = load_role_panel_data()
        data[str(message.id)] = {"guild_id": interaction.guild.id, "pairs": pairs}
        save_role_panel_data(data)

    @app_commands.command(name="招待キャンペーン", description="招待キャンペーンを作成します")
    @app_commands.describe(duration="キャンペーン期間（例: 1d, 1w）", title="キャンペーンタイトル", description="キャンペーン説明")
    async def invite_campaign(self, interaction: discord.Interaction, duration: str, title: str, description: str):
        if not interaction.guild:
            return await interaction.response.send_message("サーバー内で実行してください。", ephemeral=True)
        try:
            seconds = parse_duration(duration)
        except ValueError as e:
            return await interaction.response.send_message(str(e), ephemeral=True)
        campaign_id = uuid.uuid4().hex[:10]
        end_time = int(time.time() + seconds)
        data = load_invite_campaign_data()
        data[campaign_id] = {
            "id": campaign_id, "guild_id": interaction.guild.id, "channel_id": interaction.channel.id,
            "title": title, "description": description, "end_time": end_time, "active": True,
            "user_links": {}, "invite_map": {}, "counts": {}, "total_joins": 0, "join_members": []
        }
        save_invite_campaign_data(data)
        view = InviteCampaignView(self, campaign_id)
        layout = build_panel_layout(
            title, description,
            color=discord.Color.blurple(),
            fields=[("期間", f"<t:{end_time}:R>")],
            view=view,
        )
        await interaction.response.send_message("キャンペーンを作成しました。", ephemeral=True)
        await interaction.channel.send(view=layout, allowed_mentions=NO_PING)

        async def finish():
            await asyncio.sleep(seconds)
            d = load_invite_campaign_data()
            c = d.get(campaign_id)
            if not c or not c.get("active"):
                return
            c["active"] = False
            save_invite_campaign_data(d)

        asyncio.create_task(finish())

    @app_commands.command(name="招待キャンペーン停止", description="招待キャンペーンを停止します")
    async def invite_campaign_stop(self, interaction: discord.Interaction):
        if not interaction.guild:
            return await interaction.response.send_message("サーバー内で実行してください。", ephemeral=True)
        data = load_invite_campaign_data()
        options = []
        for cid, c in data.items():
            if c.get("guild_id") == interaction.guild.id and c.get("active"):
                options.append(discord.SelectOption(label=c.get("title", cid)[:100], value=cid))
        if not options:
            return await interaction.response.send_message("停止できるキャンペーンがありません。", ephemeral=True)
        view = InviteCampaignStopView(options)
        await interaction.response.send_message("停止するキャンペーンを選択してください。", view=view, ephemeral=True)

    @app_commands.command(name="定期メッセージ送信", description="指定したチャンネルに定期的にメッセージを送信します")
    @app_commands.describe(channel="送信先チャンネル", text="送信するテキスト", interval="送信間隔（例: 1m, 1h, 1d, 1w）", image_url="画像URL（任意）")
    async def periodic_message(self, interaction: discord.Interaction, channel: discord.TextChannel, text: str, interval: str, image_url: str = None):
        if not interaction.guild:
            return await interaction.response.send_message("サーバー内で実行してください。", ephemeral=True)
        try:
            seconds = parse_duration(interval)
        except ValueError as e:
            return await interaction.response.send_message(str(e), ephemeral=True)
        pm_id = uuid.uuid4().hex[:10]
        data = load_periodic_message_data()
        gid = str(interaction.guild.id)
        if gid not in data:
            data[gid] = {}
        data[gid][pm_id] = {
            "id": pm_id, "channel_id": channel.id, "text": text, "interval": seconds,
            "image_url": image_url, "last_sent": 0, "active": True
        }
        save_periodic_message_data(data)
        self._start_periodic_task(gid, pm_id, data[gid][pm_id])
        await interaction.response.send_message(
            f"定期メッセージを設定しました。\nチャンネル: {channel.mention}\n間隔: {interval}", ephemeral=True
        )

    @app_commands.command(name="定期メッセージ送信解除", description="定期メッセージを解除します")
    async def periodic_message_remove(self, interaction: discord.Interaction):
        if not interaction.guild:
            return await interaction.response.send_message("サーバー内で実行してください。", ephemeral=True)
        data = load_periodic_message_data()
        gid = str(interaction.guild.id)
        if gid not in data or not data[gid]:
            return await interaction.response.send_message("定期メッセージが設定されていません。", ephemeral=True)
        options = []
        for pid, info in data[gid].items():
            if info.get("active"):
                channel = interaction.guild.get_channel(info["channel_id"])
                ch_name = channel.name if channel else str(info["channel_id"])
                options.append(discord.SelectOption(label=f"#{ch_name}: {info['text'][:50]}", value=pid))
        if not options:
            return await interaction.response.send_message("解除できる定期メッセージがありません。", ephemeral=True)
        view = PeriodicMessageRemoveView(options)
        await interaction.response.send_message("解除する定期メッセージを選択してください。", view=view, ephemeral=True)

    @app_commands.command(name="定期メッセージ送信確認", description="設定済みの定期メッセージを確認します")
    async def periodic_message_check(self, interaction: discord.Interaction):
        if not interaction.guild:
            return await interaction.response.send_message("サーバー内で実行してください。", ephemeral=True)
        data = load_periodic_message_data()
        gid = str(interaction.guild.id)
        items = data.get(gid, {})
        active_items = {k: v for k, v in items.items() if v.get("active")}
        if not active_items:
            return await interaction.response.send_message("設定済みの定期メッセージはありません。", ephemeral=True)
        embed = discord.Embed(title="定期メッセージ一覧", color=discord.Color.blurple())
        for pid, info in active_items.items():
            channel = interaction.guild.get_channel(info["channel_id"])
            ch_name = channel.mention if channel else f"<#{info['channel_id']}>"
            embed.add_field(
                name=f"ID: {pid} / {ch_name}",
                value=(f"間隔: {info['interval']}秒\nテキスト: {info['text'][:100]}\n画像: {info.get('image_url') or 'なし'}"),
                inline=False
            )
        await interaction.response.send_message(embed=embed, ephemeral=True)

    # -----------------------------------------------------
    # /仲介パネル詳細
    # -----------------------------------------------------

    @app_commands.command(name="仲介パネル詳細", description="仲介レベルの設定を行います")
    async def mediation_panel_detail(self, interaction: discord.Interaction):
        if not interaction.guild:
            return await interaction.response.send_message("サーバー内で実行してください。", ephemeral=True)
        embed = build_mediation_levels_embed(interaction.guild)
        view = MediationLevelSettingView(self)
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)

    @app_commands.command(name="仲介チケット詳細", description="仲介チケットの埋め込みタイトル・説明を設定します")
    @app_commands.describe(title="埋め込みタイトル", description="埋め込み説明")
    async def mediation_ticket_detail(self, interaction: discord.Interaction, title: str, description: str):
        if not interaction.guild:
            return await interaction.response.send_message("サーバー内で実行してください。", ephemeral=True)
        data = load_mediation_data()
        gid = str(interaction.guild.id)
        if gid not in data:
            data[gid] = {}
        data[gid]["ticket_embed_title"] = title
        data[gid]["ticket_embed_description"] = description
        save_mediation_data(data)
        await interaction.response.send_message("仲介チケットの埋め込みタイトル・説明を保存しました。", ephemeral=True)

    @app_commands.command(name="仲介依頼パネル作成", description="仲介依頼パネルを作成します")
    @app_commands.describe(title="パネルのタイトル", description="パネルの説明")
    async def mediation_request_panel(self, interaction: discord.Interaction, title: str, description: str):
        if not interaction.guild:
            return await interaction.response.send_message("サーバー内で実行してください。", ephemeral=True)
        panel_id = uuid.uuid4().hex[:10]
        view = MediationRequestPanelView(self, panel_id)
        layout = build_panel_layout(
            title, description,
            color=discord.Color.blurple(),
            fields=[("使い方", "下の 仲介依頼 ボタンから、今すぐ依頼または時間指定予約を選べます。")],
            view=view,
            footer="仲介依頼ボタンから依頼できます",
        )
        await interaction.response.send_message("仲介依頼パネルを作成しました。", ephemeral=True)
        await interaction.channel.send(view=layout, allowed_mentions=NO_PING)

    @app_commands.command(name="仲介実績チャンネル", description="仲介実績の送信チャンネル・カウント設定を行います")
    async def mediation_channel(self, interaction: discord.Interaction):
        if not interaction.guild:
            return await interaction.response.send_message("サーバー内で実行してください。", ephemeral=True)
        data = load_mediation_data()
        gid = str(interaction.guild.id)
        if gid not in data:
            data[gid] = {}
            save_mediation_data(data)
        embed = build_mediation_channel_embed(interaction.guild, data[gid])
        view = MediationChannelSettingView(self)
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)

    @app_commands.command(name="人を追加", description="現在の仲介チケットにスタッフを追加します")
    @app_commands.describe(user="追加するスタッフ")
    async def mediation_add_mediator(self, interaction: discord.Interaction, user: discord.Member):
        if not interaction.guild:
            return await interaction.response.send_message("サーバー内で実行してください。", ephemeral=True)
        channel = interaction.channel
        if not isinstance(channel, discord.TextChannel):
            return await interaction.response.send_message("テキストチャンネルで実行してください。", ephemeral=True)
        topic = channel.topic or ""
        if not topic.startswith("mediation_ticket:"):
            return await interaction.response.send_message("このチャンネルは仲介チケットではありません。", ephemeral=True)
        ticket_id = topic.split(":", 1)[1]
        ticket = self.mediation_tickets.get(ticket_id)
        if not ticket:
            return await interaction.response.send_message("チケット情報が見つかりません。", ephemeral=True)
        try:
            await channel.set_permissions(user, view_channel=True, send_messages=True, read_message_history=True)
        except discord.HTTPException:
            return await interaction.response.send_message("権限の付与に失敗しました。", ephemeral=True)
        ticket.setdefault("extra_mediators", [])
        if user.id not in ticket["extra_mediators"]:
            ticket["extra_mediators"].append(user.id)
        await interaction.response.send_message(f"{user.mention} を仲介人として追加しました。", ephemeral=True)

    @app_commands.command(name="人を削除", description="現在の仲介チケットからスタッフを削除します")
    @app_commands.describe(user="削除するスタッフ")
    async def mediation_remove_mediator(self, interaction: discord.Interaction, user: discord.Member):
        if not interaction.guild:
            return await interaction.response.send_message("サーバー内で実行してください。", ephemeral=True)
        channel = interaction.channel
        if not isinstance(channel, discord.TextChannel):
            return await interaction.response.send_message("テキストチャンネルで実行してください。", ephemeral=True)
        topic = channel.topic or ""
        if not topic.startswith("mediation_ticket:"):
            return await interaction.response.send_message("このチャンネルは仲介チケットではありません。", ephemeral=True)
        ticket_id = topic.split(":", 1)[1]
        ticket = self.mediation_tickets.get(ticket_id)
        if not ticket:
            return await interaction.response.send_message("チケット情報が見つかりません。", ephemeral=True)
        try:
            await channel.set_permissions(user, overwrite=None)
        except discord.HTTPException:
            return await interaction.response.send_message("権限の削除に失敗しました。", ephemeral=True)
        extras = ticket.get("extra_mediators", [])
        if user.id in extras:
            extras.remove(user.id)
        await interaction.response.send_message(f"{user.mention} を仲介人から削除しました。", ephemeral=True)

    # -----------------------------------------------------
    # リアクションイベント
    # -----------------------------------------------------

    @commands.Cog.listener()
    async def on_raw_reaction_add(self, payload: discord.RawReactionActionEvent):
        if payload.user_id == self.bot.user.id:
            return
        data = load_role_panel_data()
        panel = data.get(str(payload.message_id))
        if not panel:
            return
        if payload.guild_id != panel.get("guild_id"):
            return
        emoji_str = str(payload.emoji)
        target = None
        for p in panel.get("pairs", []):
            if p["emoji"] == emoji_str:
                target = p; break
        if not target:
            return
        guild = self.bot.get_guild(payload.guild_id)
        if not guild:
            return
        member = guild.get_member(payload.user_id)
        if not member:
            return
        role = guild.get_role(target["role_id"])
        if not role:
            return
        try:
            if role in member.roles:
                await member.remove_roles(role, reason="ロール付与パネル（解除）")
            else:
                await member.add_roles(role, reason="ロール付与パネル（付与）")
        except discord.Forbidden:
            pass
        except discord.HTTPException:
            pass

    @commands.Cog.listener()
    async def on_raw_reaction_remove(self, payload: discord.RawReactionActionEvent):
        if payload.user_id == self.bot.user.id:
            return
        data = load_role_panel_data()
        panel = data.get(str(payload.message_id))
        if not panel:
            return
        if payload.guild_id != panel.get("guild_id"):
            return
        emoji_str = str(payload.emoji)
        target = None
        for p in panel.get("pairs", []):
            if p["emoji"] == emoji_str:
                target = p; break
        if not target:
            return
        guild = self.bot.get_guild(payload.guild_id)
        if not guild:
            return
        member = guild.get_member(payload.user_id)
        if not member:
            return
        role = guild.get_role(target["role_id"])
        if not role:
            return
        try:
            if role in member.roles:
                await member.remove_roles(role, reason="ロール付与パネル（リアクション解除）")
        except discord.Forbidden:
            pass
        except discord.HTTPException:
            pass

    # -----------------------------------------------------
    # 自動リアクション & 荒らし対策 & 固定メッセージ イベント
    # -----------------------------------------------------

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if not message.guild:
            return

        # Keep each registered Vouch entry panel at the bottom of its channel.
        # Run this before the bot-author return so other bots' posts also trigger it.
        if message.channel.id not in _vouch_repost_channels:
            for panel_id, panel in list(self.vouch_panels.items()):
                target_channel_id = panel.get("channel_id") or panel.get("panel_channel_id")
                panel_message_id = panel.get("message_id") or panel.get("panel_message_id")
                if not target_channel_id or int(target_channel_id) != message.channel.id:
                    continue
                if panel_message_id and int(panel_message_id) == message.id:
                    continue
                await refresh_vouch_panel_to_bottom(self, message.guild, str(panel_id))

        if message.author.bot:
            return
        data_ar = load_auto_reaction_data()
        gid = str(message.guild.id)
        if gid in data_ar and str(message.channel.id) in data_ar[gid]:
            for emoji in data_ar[gid][str(message.channel.id)]:
                resolved = resolve_reaction_emoji(message.guild, emoji)
                if resolved is None:
                    continue
                try:
                    await message.add_reaction(resolved)
                except discord.HTTPException:
                    pass
        fixed_data = load_fixed_message_data()
        if gid in fixed_data and str(message.channel.id) in fixed_data[gid]:
            info = fixed_data[gid][str(message.channel.id)]
            if info.get("message_id"):
                try:
                    old_msg = await message.channel.fetch_message(info["message_id"])
                    await old_msg.delete()
                except discord.HTTPException:
                    pass
            try:
                new_msg = await message.channel.send(info["text"])
                info["message_id"] = new_msg.id
                info["last_trigger_user_id"] = message.author.id
                fixed_data[gid][str(message.channel.id)] = info
                save_fixed_message_data(fixed_data)
            except discord.HTTPException:
                pass
        antiraid = load_antiraid_data()
        if gid not in antiraid:
            return
        settings = antiraid[gid]
        if message.author.id in settings.get("ignore_user_ids", []):
            return
        for role in message.author.roles:
            if role.id in settings.get("ignore_role_ids", []):
                return
        if settings.get("link_enabled"):
            if re.search(r"https?://\S+", message.content):
                await self._handle_antiraid_detection(message, "リンク検知しました。", "リンクの送信は禁止されています。")
                return
        if settings.get("spam_enabled"):
            try:
                recent = []
                async for msg in message.channel.history(limit=10, before=message):
                    if msg.author.id == message.author.id:
                        recent.append(msg)
                if len(recent) >= 2:
                    now = message.created_at.timestamp()
                    if now - recent[0].created_at.timestamp() < 3:
                        await self._handle_antiraid_detection(message, "連投スパムを検知しました。", "連投は禁止されています。")
            except discord.HTTPException:
                pass

    async def _handle_antiraid_detection(self, message, title, description):
        try:
            try:
                await message.delete()
            except discord.HTTPException:
                pass
            embed = discord.Embed(
                title=f"🚨 {title}",
                description=(
                    f"{message.author.mention}\n\n{description}\n\n"
                    f"**メッセージ内容:**\n```{message.content[:1000]}```"
                ),
                color=discord.Color.red(),
                timestamp=discord.utils.utcnow()
            )
            embed.set_footer(text=f"User ID: {message.author.id}")
            view = AntiraidPunishView(message.author, f"{title} / メッセージID: {message.id}")
            await message.channel.send(content=message.author.mention, embed=embed, view=view)
        except Exception as e:
            print(f"_handle_antiraid_detection error: {e}")

    # -----------------------------------------------------
    # 入室・退室イベント
    # -----------------------------------------------------

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        try:
            # Preserve the existing invite campaign tracking.
            data = load_invite_campaign_data()
            for cid, campaign in data.items():
                if campaign.get("guild_id") != member.guild.id or not campaign.get("active"):
                    continue
                try:
                    invites = await member.guild.invites()
                except discord.HTTPException:
                    invites = []
                used_code = None
                for inv in invites:
                    if inv.uses and inv.uses > 0:
                        key = f"{member.guild.id}:{inv.code}"
                        old_uses = self.invite_cache.get(key, 0)
                        if inv.uses > old_uses:
                            used_code = inv.code
                            self.invite_cache[key] = inv.uses
                            break
                if used_code and used_code in campaign.get("invite_map", {}):
                    inviter_id = campaign["invite_map"][used_code]
                    campaign.setdefault("counts", {})
                    campaign["counts"][inviter_id] = campaign["counts"].get(inviter_id, 0) + 1
                    campaign["total_joins"] = campaign.get("total_joins", 0) + 1
                    campaign.setdefault("join_members", []).append(member.id)
                    save_invite_campaign_data(data)

            log_data = load_member_log_data()
            entry = _member_log_default(member.guild.id)
            entry.update(log_data.get(str(member.guild.id), {}))
            channel_id = entry.get("join_channel_id")
            channel = member.guild.get_channel(int(channel_id)) if channel_id else None
            if not isinstance(channel, discord.TextChannel):
                return

            msg = str(entry.get("join_message", "{user} さん、サーバーへようこそ！")).replace("{user}", member.mention)
            blocks = [
                discord.ui.Section(
                    discord.ui.TextDisplay(f"# {entry.get('join_title', 'ようこそ！')}\n{msg}"),
                    accessory=discord.ui.Thumbnail(member.display_avatar.url),
                )
            ]
            fields = entry.get("display_fields", ["member_count", "account_age"])
            details = []
            if "member_count" in fields:
                details.append(f"👥 **現在のサーバー人数:** {member.guild.member_count}人")
            if "account_age" in fields:
                created_str, elapsed_str = format_account_age(member.created_at)
                details.append(f"🕰️ **アカウント作成:** {created_str}\n**経過時間:** {elapsed_str}")
            if details:
                blocks.extend([discord.ui.Separator(), discord.ui.TextDisplay("\n\n".join(details))])
            await channel.send(
                view=build_panel_layout(None, color=discord.Color.green(), container_blocks=blocks, include_dev_footer=False),
                allowed_mentions=NO_PING,
            )
        except Exception as e:
            print(f"on_member_join error: {e}")

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member):
        try:
            log_data = load_member_log_data()
            entry = _member_log_default(member.guild.id)
            entry.update(log_data.get(str(member.guild.id), {}))
            channel_id = entry.get("leave_channel_id")
            channel = member.guild.get_channel(int(channel_id)) if channel_id else None
            if not isinstance(channel, discord.TextChannel):
                return

            msg = str(entry.get("leave_message", "{user} さんがサーバーを退出しました。")).replace("{user}", member.mention)
            blocks = [
                discord.ui.Section(
                    discord.ui.TextDisplay(f"# {entry.get('leave_title', 'メンバーが退出しました')}\n{msg}"),
                    accessory=discord.ui.Thumbnail(member.display_avatar.url),
                )
            ]
            fields = entry.get("display_fields", ["member_count", "account_age"])
            details = []
            if "member_count" in fields:
                details.append(f"👥 **現在のサーバー人数:** {member.guild.member_count}人")
            if "account_age" in fields:
                created_str, elapsed_str = format_account_age(member.created_at)
                details.append(f"🕰️ **アカウント作成:** {created_str}\n**経過時間:** {elapsed_str}")
            if details:
                blocks.extend([discord.ui.Separator(), discord.ui.TextDisplay("\n\n".join(details))])
            await channel.send(
                view=build_panel_layout(None, color=discord.Color.red(), container_blocks=blocks, include_dev_footer=False),
                allowed_mentions=NO_PING,
            )
        except Exception as e:
            print(f"on_member_remove error: {e}")

    @commands.Cog.listener()
    async def on_ready(self):
        for guild in self.bot.guilds:
            try:
                invites = await guild.invites()
                for inv in invites:
                    self.invite_cache[f"{guild.id}:{inv.code}"] = inv.uses or 0
            except discord.HTTPException:
                pass


# =========================================================
# EXTENSION SETUP
# =========================================================

async def setup(bot: commands.Bot):
    await bot.add_cog(SlashCog(bot))