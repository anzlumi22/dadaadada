import discord
from discord import ui, app_commands
from discord.ext import commands
import aiohttp
import datetime
import json
import os
import math
import logging
import re
import uuid

# 外部ファイルの読み込み
import paypayu
from Cogs.paypay import (
    load_paypay_data,
    PAYPAY_DATA_FILE,
    PayPayAuthView,
    PayPayModal,
)

# --- 設定・定数 ---
SETTINGS_FILE = "vending_settings.json"
SMM_API_URL = "https://smmjp.com/api/v2"
PRODUCTS_PER_PAGE = 25


# ↓自分に合わせて好きに変更する↓
# ========================================================

# BOTオーナーのユーザーID
ADMIN_USER_ID = 1522560755856183298

# APIキー
SMM_API_KEY = "f722ed02f212c13c65f071edce3d2754"

# 全サーバーの実績を送信する共通ログチャンネルID
GLOBAL_LOG_CHANNEL_ID = 1560637064754626630

# オーナー専用コマンドの名前(変えなくてもOK)
ADMIN_LABEL = "《オーナー専用》"

# フッター(とりあえず自分の名前にすればOK)
BOT_FUROPA = "BOT製作者:@e1lx2"

# SNSカテゴリーごとの絵文字と種類一覧
SNS_CONFIG = {
    "Instagram": {
        "emoji": "Instagram_app",
        "kinds": ["いいね", "その他", "インプレ", "コメント", "シェア", "フォロワー", "リポスト/RT", "保存", "再生数"],
    },
    "TikTok": {
        "emoji": "Tiktok_app",
        "kinds": ["いいね", "その他", "コメント", "シェア", "フォロワー", "保存", "再生数"],
    },
    "X / Twitter": {
        "emoji": "X_app",
        "kinds": ["いいね", "その他", "インプレ", "コメント", "シェア", "フォロワー", "リポスト/RT", "保存", "再生数"],
    },
    "Threads": {
        "emoji": "Thread_app",
        "kinds": ["いいね", "その他", "コメント", "フォロワー"],
    },
    "YouTube": {
        "emoji": "Youtube_app",
        "kinds": ["その他", "コメント", "再生数", "登録者"],
    },
}

ALL_KNOWN_KINDS = list(
    dict.fromkeys(k for cfg in SNS_CONFIG.values() for k in cfg.get("kinds", []))
)

# =========================================================

logger = logging.getLogger(__name__)


# --- Components V2 共通パネルビルダー（Container 方式） ---
def build_v2_panel(
    blocks: list[str],
    rows: list[list[ui.Item]] | None = None,
    accent_color: discord.Color | int = 0x7B2CBF,
    footer: str | None = BOT_FUROPA,
    divider: bool = True,
) -> tuple[ui.LayoutView, ui.Container]:
    layout = ui.LayoutView(timeout=None)
    container = ui.Container(accent_color=accent_color)

    for idx, text in enumerate(blocks):
        if text is not None and str(text).strip() != "":
            container.add_item(ui.TextDisplay(str(text)))
            if divider and idx < len(blocks) - 1:
                container.add_item(ui.Separator())

    if rows:
        for row_items in rows:
            valid_items = [item for item in row_items if item is not None]
            if valid_items:
                container.add_item(ui.ActionRow(*valid_items))

    if footer:
        container.add_item(ui.Separator())
        container.add_item(ui.TextDisplay(f"-# {footer}"))

    layout.add_item(container)
    return layout, container


# --- 絵文字ヘルパー ---
def _resolve_custom_emoji_from_bot(bot: commands.Bot | None, raw_str: str):
    if not raw_str:
        return None
    s = str(raw_str).strip()
    if not s:
        return None

    m = re.match(r"^<(a?):([A-Za-z0-9_]+):(\d+)>$", s)
    if m:
        eid = int(m.group(3))
        if bot:
            emoji = bot.get_emoji(eid)
            if emoji:
                return emoji
        return discord.PartialEmoji(name=m.group(2), id=eid, animated=bool(m.group(1)))

    m_col = re.match(r"^:([A-Za-z0-9_]+):$", s)
    name_target = m_col.group(1) if m_col else (s if re.fullmatch(r"[A-Za-z0-9_]+", s) else None)
    if name_target and bot:
        for em in bot.emojis:
            if em.name == name_target or str(em.id) == name_target:
                return em
        if name_target.isdigit():
            em = bot.get_emoji(int(name_target))
            if em:
                return em
    return None


def _format_emoji_for_text(emoji_val, bot: commands.Bot | None = None) -> str:
    if not emoji_val:
        return "📱"
    if isinstance(emoji_val, (discord.Emoji, discord.PartialEmoji)):
        return str(emoji_val)
    s = str(emoji_val).strip()
    if not s:
        return "📱"
    resolved = _resolve_custom_emoji_from_bot(bot, s)
    if resolved:
        return str(resolved)
    if re.fullmatch(r"[A-Za-z0-9_]+", s):
        return f":{s}:"
    return s


def _parse_emoji_for_component(emoji_val, bot: commands.Bot | None = None):
    if not emoji_val:
        return None
    if isinstance(emoji_val, discord.Emoji):
        return discord.PartialEmoji(name=emoji_val.name, id=emoji_val.id, animated=emoji_val.animated)
    if isinstance(emoji_val, discord.PartialEmoji):
        return emoji_val
    s = str(emoji_val).strip()
    if not s:
        return None

    m = re.match(r"^<(a?):([A-Za-z0-9_]+):(\d+)>$", s)
    if m:
        return discord.PartialEmoji(name=m.group(2), id=int(m.group(3)), animated=bool(m.group(1)))

    resolved = _resolve_custom_emoji_from_bot(bot, s)
    if isinstance(resolved, discord.Emoji):
        return discord.PartialEmoji(name=resolved.name, id=resolved.id, animated=resolved.animated)
    if isinstance(resolved, discord.PartialEmoji):
        return resolved

    if re.fullmatch(r":[A-Za-z0-9_]+:", s) or re.fullmatch(r"[A-Za-z0-9_]+", s):
        return None
    return s


# --- 商品・単価ヘルパー ---
def _detect_guarantee(service: dict) -> bool:
    if "guaranteed" in service and isinstance(service["guaranteed"], bool):
        return service["guaranteed"]
    name = str(service.get("name", ""))
    return ("保証あり" in name) or ("保証" in name and "保証なし" not in name) or ("HQ" in name)


def _detect_kind(service: dict) -> str:
    kind = str(service.get("kind", "")).strip()
    if kind:
        return kind
    name = str(service.get("name", ""))
    for k in ALL_KNOWN_KINDS:
        if k in name:
            return k
    return "その他"


def _unit_price(service: dict):
    """1個あたりの単価"""
    return float(service.get("price", 0))


def _format_price_per_piece(service_or_price) -> str:
    """1個あたり単価を `¥x.xx/個〜` 形式で返す。数値 or service dict を受け付ける。"""
    if isinstance(service_or_price, dict):
        price = _unit_price(service_or_price)
    else:
        price = float(service_or_price)
    if price.is_integer():
        return f"¥{int(price):,}/個〜"
    return f"¥{price:,.2f}/個〜"


def _calc_total_price(unit_price, quantity: int) -> int:
    """注文合計金額（円）を計算。1個単価 × 数量 を切り上げ。"""
    return math.ceil(float(unit_price) * int(quantity))


# --- 設定管理 ---
def load_settings():
    default_kinds = {cat: list(cfg.get("kinds", [])) for cat, cfg in SNS_CONFIG.items()}
    if os.path.exists(SETTINGS_FILE):
        with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            if not isinstance(data, dict):
                data = {}
            data.setdefault("guilds", {})
            data.setdefault("services", {})
            data.setdefault("kinds", {})
            data.setdefault("panels", [])
            data.setdefault("maintenance", False)
            data.setdefault("admin_stats", {"total_revenue": 0, "total_cost": 0})
            for cat in SNS_CONFIG.keys():
                existing = data["kinds"].get(cat, [])
                merged = list(dict.fromkeys(list(existing) + default_kinds.get(cat, [])))
                data["kinds"][cat] = merged
            return data

    return {
        "guilds": {},
        "services": {},
        "kinds": default_kinds,
        "panels": [],
        "maintenance": False,
        "admin_stats": {"total_revenue": 0, "total_cost": 0},
    }


def save_settings(data):
    with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)


def _register_vending_panel_message(channel_id: int, message_id: int):
    settings = load_settings()
    panels = settings.setdefault("panels", [])
    key = f"{channel_id}:{message_id}"
    filtered = [p for p in panels if f"{p.get('channel_id')}:{p.get('message_id')}" != key]
    filtered.append({"channel_id": int(channel_id), "message_id": int(message_id)})
    settings["panels"] = filtered[-50:]
    save_settings(settings)


async def refresh_all_vending_panels(bot: commands.Bot | None, settings: dict):
    """設置済みのフォロ爆自販機パネルを最新の最安価格などに更新する"""
    if not bot:
        return
    panels = settings.get("panels", [])
    if not isinstance(panels, list) or not panels:
        return

    layout = create_unified_vending_panel(settings.get("services", {}), settings.get("kinds", {}), bot=bot)
    valid_panels = []
    changed = False

    for entry in panels:
        ch_id = entry.get("channel_id")
        msg_id = entry.get("message_id")
        if not ch_id or not msg_id:
            continue
        channel = bot.get_channel(int(ch_id))
        if channel is None:
            try:
                channel = await bot.fetch_channel(int(ch_id))
            except Exception:
                valid_panels.append(entry)
                continue
        try:
            msg = await channel.fetch_message(int(msg_id))
            await msg.edit(view=layout)
            valid_panels.append(entry)
        except discord.NotFound:
            changed = True
        except Exception as e:
            logger.warning("フォロ爆パネル更新エラー (%s/%s): %s", ch_id, msg_id, e)
            valid_panels.append(entry)

    if changed:
        settings["panels"] = valid_panels
        save_settings(settings)


def _get_category_kinds(category: str, settings: dict | None = None) -> list[str]:
    """指定カテゴリーで利用可能な種類一覧（重複なし）を取得"""
    cfg = SNS_CONFIG.get(category, {})
    base_kinds = list(cfg.get("kinds", []))
    if settings is None:
        settings = load_settings()
    saved_kinds = list(settings.get("kinds", {}).get(category, []))
    return list(dict.fromkeys(base_kinds + saved_kinds))


# --- 権限チェック関数 ---
def is_admin():
    async def predicate(interaction: discord.Interaction):
        return interaction.user.id == ADMIN_USER_ID
    return app_commands.check(predicate)


def is_guild_owner():
    async def predicate(interaction: discord.Interaction):
        if not interaction.guild:
            return False
        return interaction.user.id == interaction.guild.owner_id or interaction.user.id == ADMIN_USER_ID
    return app_commands.check(predicate)


# --- 共通：注文状態確認＆減少補充モーダル ---
class OrderStatusModal(ui.Modal, title="📋 注文状態確認"):
    oid = ui.TextInput(label="注文ID (OrderID)", placeholder="例: 12345", required=True)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        params = {"key": SMM_API_KEY, "action": "status", "order": self.oid.value.strip()}
        try:
            async with aiohttp.ClientSession() as sess:
                async with sess.post(SMM_API_URL, data=params, timeout=15) as r:
                    res = await r.json(content_type=None)
            if isinstance(res, dict) and "status" in res:
                s_map = {
                    "Pending": "⏳ 待機中",
                    "In progress": "🚀 進行中",
                    "Completed": "✅ 完了",
                    "Partial": "⚠️ 一部完了",
                    "Canceled": "❌ キャンセル",
                }
                st = s_map.get(res["status"], res["status"])
                layout, _ = build_v2_panel(
                    blocks=[
                        "## 📋 注文状態確認",
                        f"**注文ID:** `{self.oid.value.strip()}`\n**ステータス:** **{st}**\n**残り数量:** {res.get('remains', '0')}",
                    ],
                    accent_color=0x3498DB,
                )
                await interaction.followup.send(view=layout, ephemeral=True)
            else:
                err_msg = res.get("error", "注文が見つかりませんでした。IDを確認してください。") if isinstance(res, dict) else "注文が見つかりませんでした。"
                await interaction.followup.send(f"❌ {err_msg}", ephemeral=True)
        except Exception as e:
            await interaction.followup.send(f"❌ 接続エラーが発生しました: {e}", ephemeral=True)


class RefillModal(ui.Modal, title="♻️ 減少補充"):
    oid = ui.TextInput(label="注文ID (OrderID)", placeholder="例: 12345", required=True)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        params = {"key": SMM_API_KEY, "action": "refill", "order": self.oid.value.strip()}
        try:
            async with aiohttp.ClientSession() as sess:
                async with sess.post(SMM_API_URL, data=params, timeout=15) as r:
                    res = await r.json(content_type=None)
            if isinstance(res, dict) and "refill" in res:
                layout, _ = build_v2_panel(
                    blocks=[
                        "## ♻️ 減少補充 申請完了",
                        f"補充申請を受け付けました。\nRefillID: `{res['refill']}`",
                    ],
                    accent_color=0x2ECC71,
                )
                await interaction.followup.send(view=layout, ephemeral=True)
            else:
                err_msg = res.get("error", "この注文は補充対象外か、まだ補充できません。") if isinstance(res, dict) else "補充申請に失敗しました。"
                await interaction.followup.send(f"❌ エラー: {err_msg}", ephemeral=True)
        except Exception as e:
            await interaction.followup.send(f"❌ 接続エラーが発生しました: {e}", ephemeral=True)


# --- [UI] 注文完了DMパネル（Components V2 Container） ---
def create_order_receipt_panel(
    order_id: str,
    product_name: str,
    quantity: int,
    total_price: int,
    has_guarantee: bool,
    bot: commands.Bot | None = None,
) -> ui.LayoutView:
    blocks = [
        "# 🧾 注文が受注されました",
        (
            f"**注文ID**  `{order_id}`\n"
            f"**商品**  {product_name}\n"
            f"**数量**  {quantity:,}個\n"
            f"**金額**  {total_price:,}円"
        ),
        (
            "注文状況の確認と補充申請は下のボタンから行えます。"
            + ("\n-# 保証付きサービスのみ補充対象です。減少があれば注文IDから申請できます。" if has_guarantee else "")
        ),
    ]

    btn_status = ui.Button(
        label="注文状況確認",
        style=discord.ButtonStyle.secondary,
        emoji="📋",
        custom_id="receipt_order_status",
    )
    btn_refill = None
    if has_guarantee:
        btn_refill = ui.Button(
            label="減少補充",
            style=discord.ButtonStyle.primary,
            emoji="♻️",
            custom_id="receipt_refill",
        )

    async def status_cb(interaction: discord.Interaction):
        await interaction.response.send_modal(OrderStatusModal())

    async def refill_cb(interaction: discord.Interaction):
        await interaction.response.send_modal(RefillModal())

    btn_status.callback = status_cb
    if btn_refill is not None:
        btn_refill.callback = refill_cb

    row_items = [btn_status]
    if btn_refill is not None:
        row_items.append(btn_refill)

    layout, _ = build_v2_panel(
        blocks=blocks,
        rows=[row_items],
        accent_color=0x2ECC71,
    )
    return layout


# --- [UI] サーバーオーナー用報酬管理パネル ---
def create_reward_management_panel(bot: commands.Bot) -> ui.LayoutView:
    btn_balance = ui.Button(label="残高確認", style=discord.ButtonStyle.primary, emoji="💰", custom_id="vending_reward_check_balance")
    btn_withdraw = ui.Button(label="出金申請", style=discord.ButtonStyle.danger, emoji="💸", custom_id="vending_reward_withdraw")

    async def check_balance_cb(interaction: discord.Interaction):
        settings = load_settings()
        guild_id = str(interaction.guild.id)
        data = settings.get("guilds", {}).get(guild_id, {"balance": 0, "total_sales": 0})
        balance = data.get("balance", 0)
        total_sales = data.get("total_sales", 0)

        layout, _ = build_v2_panel(
            blocks=[
                "## 💳 サーバー報酬残高",
                f"**現在の未出金報酬:** `¥{balance:,}`\n**累計売上額 (当サーバー):** `¥{total_sales:,}`\n**出金条件:** 1,000円から申請可能",
            ],
            accent_color=0x5865F2,
        )
        await interaction.response.send_message(view=layout, ephemeral=True)

    async def withdraw_request_cb(interaction: discord.Interaction):
        settings = load_settings()
        guild_id = str(interaction.guild.id)
        data = settings.get("guilds", {}).get(guild_id, {"balance": 0})
        balance = data.get("balance", 0)

        if balance < 1000:
            return await interaction.response.send_message(
                f"❌ 出金申請には最低 `¥1,000` 必要です。\n(現在の残高: ¥{balance:,})",
                ephemeral=True,
            )

        admin = await bot.fetch_user(ADMIN_USER_ID)
        if admin:
            req_id = str(uuid.uuid4())[:8].upper()
            w_emb = discord.Embed(title="📢 【出金申請】届きました", color=0xFFD700, timestamp=datetime.datetime.now())
            w_emb.add_field(name="申請元サーバー", value=f"{interaction.guild.name}\n(ID: `{guild_id}`)", inline=True)
            w_emb.add_field(name="申請ユーザー", value=f"{interaction.user.mention}\n({interaction.user})", inline=True)
            w_emb.add_field(name="申請額", value=f"## `¥{balance:,}`", inline=False)
            w_emb.add_field(name="照合コード", value=f"`{req_id}`", inline=True)
            w_emb.set_footer(text="送金完了後、管理コマンド /報酬リセット で残高をリセットしてください。")

            try:
                await admin.send(embed=w_emb)
                await interaction.response.send_message(
                    f"✅ 管理者へ `¥{balance:,}` の出金申請を送信しました。\n(照合コード: {req_id})",
                    ephemeral=True,
                )
            except discord.Forbidden:
                await interaction.response.send_message("❌ 管理者のDMが閉じられているため、申請を送信できませんでした。", ephemeral=True)

    btn_balance.callback = check_balance_cb
    btn_withdraw.callback = withdraw_request_cb

    layout, _ = build_v2_panel(
        blocks=[
            "## サーバー報酬システム",
            "利益の20%が報酬として貯まります。1,000円から申請可能。",
        ],
        rows=[[btn_balance, btn_withdraw]],
        accent_color=0x9B59B6,
    )
    return layout


# --- [UI ステップ4] PayPayリンク入力Modal ---
class PayPayInputModal(ui.Modal, title="最終決済"):
    def __init__(self, service_data, quantity, total_price, target_url):
        super().__init__()
        self.info = service_data
        self.quantity = quantity
        self.total_price = total_price
        self.target_url = target_url

        self.paylink = ui.TextInput(
            label=f"PayPay送金リンクを入力 (¥{total_price:,})",
            placeholder="https://pay.paypay.ne.jp/...",
            style=discord.TextStyle.short,
            required=True,
        )
        self.add_item(self.paylink)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)

        owner = load_paypay_data().get(str(ADMIN_USER_ID))
        if not owner:
            return await interaction.followup.send("❌ 決済システムエラー: 管理者のPayPay情報が未設定です。", ephemeral=True)

        link_info = await paypayu.check_link(self.paylink.value)
        if not link_info:
            return await interaction.followup.send("❌ このPayPayリンクは無効, またはすでに受け取り済みです。", ephemeral=True)

        try:
            actual_amount = int(link_info["payload"]["pendingP2PInfo"]["amount"])
            if actual_amount != self.total_price:
                return await interaction.followup.send(
                    f"❌ 金額が一致しません。\n請求額: ¥{self.total_price:,}\n送金額: ¥{actual_amount:,}\n正しい金額のリンクを再入力してください。",
                    ephemeral=True,
                )
        except (KeyError, TypeError):
            return await interaction.followup.send("❌ PayPayリンクの解析に失敗しました。", ephemeral=True)

        success = await paypayu.link_rev(
            self.paylink.value,
            owner["phone"],
            owner["password"],
            owner["uuid"],
        )

        if success is True:
            params = {
                "key": SMM_API_KEY,
                "action": "add",
                "service": self.info["id"],
                "link": self.target_url,
                "quantity": self.quantity,
            }
            try:
                async with aiohttp.ClientSession() as session:
                    async with session.post(SMM_API_URL, data=params, timeout=15) as r:
                        res = await r.json(content_type=None)
            except Exception as e:
                return await interaction.followup.send(
                    f"❌ API接続エラー: 決済は完了しましたがパネルへの注文に失敗しました。\nエラー: {e}",
                    ephemeral=True,
                )

            if "order" in res:
                settings = load_settings()
                guild_name = interaction.guild.name if interaction.guild else "DM/不明"
                if interaction.guild:
                    gid = str(interaction.guild.id)
                    if gid not in settings["guilds"]:
                        settings["guilds"][gid] = {"log_channel_id": None, "balance": 0, "total_sales": 0}

                    reward = math.floor(self.total_price * 0.2)
                    settings["guilds"][gid]["balance"] = settings["guilds"][gid].get("balance", 0) + reward
                    settings["guilds"][gid]["total_sales"] = settings["guilds"][gid].get("total_sales", 0) + self.total_price

                actual_cost = math.ceil(_unit_price(self.info) * self.quantity)
                settings["admin_stats"]["total_revenue"] += self.total_price
                settings["admin_stats"]["total_cost"] += actual_cost
                save_settings(settings)

                g_label = "保証あり" if _detect_guarantee(self.info) else "保証なし"
                k_label = _detect_kind(self.info)
                has_guarantee = _detect_guarantee(self.info)

                receipt_panel = create_order_receipt_panel(
                    order_id=str(res["order"]),
                    product_name=self.info["name"],
                    quantity=self.quantity,
                    total_price=self.total_price,
                    has_guarantee=has_guarantee,
                    bot=interaction.client,
                )

                try:
                    await interaction.user.send(view=receipt_panel)
                    await interaction.followup.send("✅ 注文が完了しました。DMにレシートを送信しました。", ephemeral=True)
                except discord.Forbidden:
                    await interaction.followup.send(
                        "✅ 注文完了！(DMが閉じられているため、ここにレシートを表示します)",
                        view=receipt_panel,
                        ephemeral=True,
                    )

                l_emb = discord.Embed(title="購入ログ", color=0x00FF00, timestamp=datetime.datetime.now())
                l_emb.add_field(name="購入サーバー", value=f"**{guild_name}**", inline=False)
                l_emb.add_field(name="購入者", value=f"{interaction.user.mention}")
                l_emb.add_field(name="内容", value=f"{self.info['name']} ({k_label} / {g_label} / ¥{self.total_price:,})")
                l_emb.add_field(name="数量", value=f"{self.quantity:,} 件")
                l_emb.add_field(name="OrderID", value=f"`{res['order']}`")
                l_emb.set_footer(text=BOT_FUROPA)

                if interaction.guild:
                    log_channel_id = settings.get("guilds", {}).get(str(interaction.guild.id), {}).get("log_channel_id")
                    if log_channel_id:
                        log_chan = interaction.client.get_channel(int(log_channel_id))
                        if log_chan:
                            try:
                                await log_chan.send(embed=l_emb)
                            except Exception:
                                pass

                global_chan = interaction.client.get_channel(GLOBAL_LOG_CHANNEL_ID)
                if global_chan:
                    try:
                        await global_chan.send(embed=l_emb)
                    except Exception:
                        pass

            else:
                await interaction.followup.send(
                    f"❌ パネルエラー: {res.get('error', '不明なエラー')}\n決済は完了しています。運営までお問い合わせください。",
                    ephemeral=True,
                )
        else:
            await interaction.followup.send("❌ PayPay決済失敗: リンクが無効、または期限切れです。", ephemeral=True)


# --- [UI ステップ3] 購入確認パネル ---
def create_confirm_purchase_panel(service_data, quantity, total_price, target_url) -> ui.LayoutView:
    g_label = "✅ 保証あり" if _detect_guarantee(service_data) else "❌ 保証なし"
    k_label = _detect_kind(service_data)
    unit_price_str = _format_price_per_piece(service_data)

    confirm_btn = ui.Button(label="購入を確定して決済へ", style=discord.ButtonStyle.green, emoji="💳")

    async def confirm_cb(interaction: discord.Interaction):
        await interaction.response.send_modal(PayPayInputModal(service_data, quantity, total_price, target_url))

    confirm_btn.callback = confirm_cb

    layout, _ = build_v2_panel(
        blocks=[
            "## 🛒 購入内容の確認",
            (
                "以下の内容で注文を受け付けます。金額を確認してください。\n\n"
                f"**■ サービス:** {service_data['category']}\n"
                f"**■ 種類:** {k_label}\n"
                f"**■ 保証:** {g_label}\n"
                f"**■ 商品名:** {service_data['name']}\n"
                f"**■ 1個単価:** {unit_price_str}\n"
                f"**■ 注文数量:** {quantity:,} 件\n"
                f"**■ 拡散先URL:** {target_url}\n\n"
                f"### 📥 合計金額: `¥{total_price:,}`"
            ),
        ],
        rows=[[confirm_btn]],
        accent_color=0x3498DB,
        footer="内容に間違いがなければ、下のボタンを押して決済へお進みください。",
    )
    return layout


# --- [UI ステップ2.5] 注文数量・URL入力Modal ---
class PurchaseInfoModal(ui.Modal, title="注文情報の入力"):
    def __init__(self, service_data):
        super().__init__()
        self.info = service_data
        min_val = service_data.get("min", 100)
        max_val = service_data.get("max", 1000000)

        self.qty = ui.TextInput(
            label=f"注文数量 ({min_val:,} 〜 {max_val:,})",
            default=str(min_val),
            style=discord.TextStyle.short,
            required=True,
        )
        self.url = ui.TextInput(
            label="拡散先URL",
            placeholder="対象のSNSリンクを入力してください",
            style=discord.TextStyle.short,
            required=True,
        )
        self.add_item(self.qty)
        self.add_item(self.url)

    async def on_submit(self, interaction: discord.Interaction):
        try:
            quantity = int(self.qty.value)
            min_limit = self.info.get("min", 0)
            max_limit = self.info.get("max", 99999999)

            if quantity < min_limit:
                return await interaction.response.send_message(f"❌ 最小注文数は {min_limit:,} です。", ephemeral=True)
            if quantity > max_limit:
                return await interaction.response.send_message(f"❌ 最大注文数は {max_limit:,} です。", ephemeral=True)

            total_price = _calc_total_price(_unit_price(self.info), quantity)
            panel = create_confirm_purchase_panel(self.info, quantity, total_price, self.url.value)
            await interaction.response.send_message(view=panel, ephemeral=True)
        except ValueError:
            await interaction.response.send_message("❌ 数量は半角数字で入力してください。", ephemeral=True)


# --- ステップ別ナビゲーション用パネル生成 ---
def create_product_select_panel(
    category: str,
    kind: str,
    guaranteed: bool,
    matched_services: dict,
    bot: commands.Bot | None = None,
    page: int = 0,
) -> ui.LayoutView:
    g_label = "✅ 保証あり" if guaranteed else "❌ 保証なし"
    items = list(matched_services.items())
    total_count = len(items)
    total_pages = max(1, math.ceil(total_count / PRODUCTS_PER_PAGE))
    current_page = max(0, min(page, total_pages - 1))

    start_idx = current_page * PRODUCTS_PER_PAGE
    end_idx = start_idx + PRODUCTS_PER_PAGE
    page_items = items[start_idx:end_idx]

    lines = [
        f"• **{s['name']}** — `{_format_price_per_piece(s)}` "
        f"(最小 {s.get('min', 100):,} 〜 最大 {s.get('max', 1000000):,})"
        for _, s in page_items
    ]

    options = [
        discord.SelectOption(
            label=s["name"][:100],
            value=k[:100],
            description=f"{_format_price_per_piece(s)} (最小{s.get('min', 100):,}〜)"[:100],
        )
        for k, s in page_items
    ]
    select = ui.Select(placeholder="購入する商品を選択してください", options=options)

    async def on_product_select(interaction: discord.Interaction):
        selected_key = interaction.data["values"][0]
        service_data = matched_services.get(selected_key)
        if not service_data:
            return await interaction.response.send_message("❌ 商品データが見つかりませんでした。", ephemeral=True)
        await interaction.response.send_modal(PurchaseInfoModal(service_data))

    select.callback = on_product_select

    back_btn = ui.Button(label="1つ前に戻る", style=discord.ButtonStyle.secondary, emoji="↩️")

    async def on_back(interaction: discord.Interaction):
        latest_services = load_settings().get("services", {})
        panel = create_guarantee_select_panel(category, kind, latest_services, bot=bot)
        await interaction.response.edit_message(view=panel)

    back_btn.callback = on_back
    nav_row = [back_btn]

    if total_pages > 1 and current_page < total_pages - 1:
        next_btn = ui.Button(label="次のページ", style=discord.ButtonStyle.primary, emoji="▶️")

        async def on_next_page(interaction: discord.Interaction):
            latest_services = load_settings().get("services", matched_services)
            latest_matched = {
                k: s
                for k, s in latest_services.items()
                if s.get("category") == category
                and _detect_kind(s) == kind
                and _detect_guarantee(s) is guaranteed
            }
            panel = create_product_select_panel(
                category,
                kind,
                guaranteed,
                latest_matched or matched_services,
                bot=bot,
                page=current_page + 1,
            )
            await interaction.response.edit_message(view=panel)

        next_btn.callback = on_next_page
        nav_row.append(next_btn)

    page_info = f"（全{total_count}件 / {current_page + 1}/{total_pages}ページ）" if total_pages > 1 else f"（全{total_count}件）"

    layout, _ = build_v2_panel(
        blocks=[
            f"## {category} / {kind}（{g_label}）{page_info}",
            "商品を選択すると、数量とURLの入力画面が開きます。\n\n" + ("\n".join(lines) if lines else "商品なし"),
        ],
        rows=[[select], nav_row],
        accent_color=0x2ECC71 if guaranteed else 0xE74C3C,
    )
    return layout


def create_guarantee_select_panel(
    category: str,
    kind: str,
    all_services: dict,
    bot: commands.Bot | None = None,
) -> ui.LayoutView:
    has_guaranteed = any(
        s.get("category") == category and _detect_kind(s) == kind and _detect_guarantee(s)
        for s in all_services.values()
    )
    has_non_guaranteed = any(
        s.get("category") == category and _detect_kind(s) == kind and not _detect_guarantee(s)
        for s in all_services.values()
    )

    btn_yes = ui.Button(label="保証あり", style=discord.ButtonStyle.success, emoji="✅", disabled=not has_guaranteed)
    btn_no = ui.Button(label="保証なし", style=discord.ButtonStyle.danger, emoji="❌", disabled=not has_non_guaranteed)
    btn_back = ui.Button(label="1つ前に戻る", style=discord.ButtonStyle.secondary, emoji="↩️")

    async def _open_products(interaction: discord.Interaction, guaranteed: bool):
        latest_services = load_settings().get("services", all_services)
        matched = {
            k: s
            for k, s in latest_services.items()
            if s.get("category") == category
            and _detect_kind(s) == kind
            and _detect_guarantee(s) is guaranteed
        }
        if not matched:
            g_text = "保証あり" if guaranteed else "保証なし"
            return await interaction.response.send_message(
                f"❌ **{category} / {kind}** の「{g_text}」商品は現在登録されていません。",
                ephemeral=True,
            )
        panel = create_product_select_panel(category, kind, guaranteed, matched, bot=bot, page=0)
        await interaction.response.edit_message(view=panel)

    async def on_yes(interaction: discord.Interaction):
        await _open_products(interaction, guaranteed=True)

    async def on_no(interaction: discord.Interaction):
        await _open_products(interaction, guaranteed=False)

    async def on_back(interaction: discord.Interaction):
        settings = load_settings()
        panel = create_kind_select_panel(category, settings.get("services", {}), settings.get("kinds", {}), bot=bot)
        await interaction.response.edit_message(view=panel)

    btn_yes.callback = on_yes
    btn_no.callback = on_no
    btn_back.callback = on_back

    layout, _ = build_v2_panel(
        blocks=[
            "## 保証あり・なし",
            f"**サービス:** {category}\n**種類:** {kind}\n\n保証ありまたはなしを選択してください。",
        ],
        rows=[[btn_yes, btn_no], [btn_back]],
        accent_color=0x7B2CBF,
    )
    return layout


def create_kind_select_panel(
    category: str,
    all_services: dict,
    kinds_map: dict,
    bot: commands.Bot | None = None,
) -> ui.LayoutView:
    emoji_str = _format_emoji_for_text(SNS_CONFIG.get(category, {}).get("emoji"), bot)
    cat_services = [s for s in all_services.values() if s.get("category") == category]
    default_k = SNS_CONFIG.get(category, {}).get("kinds", [])
    registered_kinds = list(kinds_map.get(category, default_k))
    service_kinds = [_detect_kind(s) for s in cat_services]
    all_kinds = list(dict.fromkeys(registered_kinds + service_kinds))

    options = []
    for k in all_kinds[:25]:
        k_services = [s for s in cat_services if _detect_kind(s) == k]
        count = len(k_services)
        if k_services:
            min_service = min(k_services, key=lambda s: _unit_price(s))
            desc = f"最安 {_format_price_per_piece(min_service)} ({count}個)"
        else:
            desc = f"最安 xx/個〜 ({count}個)"
        options.append(discord.SelectOption(label=k[:100], value=k[:100], description=desc[:100]))

    select = ui.Select(placeholder=f"{category} の種類を選択してください", options=options)

    async def on_kind_select(interaction: discord.Interaction):
        selected_kind = interaction.data["values"][0]
        latest_services = load_settings().get("services", all_services)
        panel = create_guarantee_select_panel(category, selected_kind, latest_services, bot=bot)
        await interaction.response.edit_message(view=panel)

    select.callback = on_kind_select

    back_btn = ui.Button(label="1つ前に戻る", style=discord.ButtonStyle.secondary, emoji="↩️")

    async def on_back(interaction: discord.Interaction):
        settings = load_settings()
        panel = create_unified_vending_panel(settings.get("services", {}), settings.get("kinds", {}), bot=bot)
        await interaction.response.edit_message(view=panel)

    back_btn.callback = on_back

    layout, _ = build_v2_panel(
        blocks=[
            f"## {emoji_str} {category} — 種類選択",
            "種類を選択すると、保証あり・なしの選択画面へ進みます。",
        ],
        rows=[[select], [back_btn]],
        accent_color=0x7B2CBF,
    )
    return layout


# --- [UI] メイン統合自販機パネル生成 ---
def create_unified_vending_panel(
    services: dict,
    kinds_map: dict | None = None,
    bot: commands.Bot | None = None,
) -> ui.LayoutView:
    all_services = services or {}
    active_kinds_map = kinds_map or {cat: list(cfg.get("kinds", [])) for cat, cfg in SNS_CONFIG.items()}

    blocks: list[str] = [
        "# 🚀 SNS フォロ爆 自販機\nPayPay決済対応 | 24時間稼働中"
    ]

    for cat, conf in SNS_CONFIG.items():
        emoji_str = _format_emoji_for_text(conf.get("emoji"), bot)
        cat_services = [s for s in all_services.values() if s.get("category") == cat]
        registered_kinds = list(active_kinds_map.get(cat, conf.get("kinds", [])))
        service_kinds = [_detect_kind(s) for s in cat_services]
        kinds_to_show = list(dict.fromkeys(registered_kinds + service_kinds))

        lines = []
        for kind in kinds_to_show:
            matched = [s for s in cat_services if _detect_kind(s) == kind]
            if matched:
                min_service = min(matched, key=lambda s: _unit_price(s))
                price_str = f"`{_format_price_per_piece(min_service)}`"
            else:
                price_str = "`xx/個〜`"
            lines.append(f"└ **{kind}** ｜ 最安 {price_str}")

        section_text = f"### {emoji_str} {cat}\n" + ("\n".join(lines) if lines else "└ **その他** ｜ 最安 `xx/個〜`")
        blocks.append(section_text)

    options = [
        discord.SelectOption(
            label=cat,
            value=cat,
            emoji=_parse_emoji_for_component(SNS_CONFIG.get(cat, {}).get("emoji"), bot),
        )
        for cat in SNS_CONFIG.keys()
    ]
    sns_select = ui.Select(custom_id="unified_vending_sns_select", placeholder="SNS（サービス）を選択してください", options=options)

    async def sns_cb(interaction: discord.Interaction):
        selected_cat = interaction.data["values"][0]
        settings = load_settings()
        panel = create_kind_select_panel(
            category=selected_cat,
            all_services=settings.get("services", {}),
            kinds_map=settings.get("kinds", {}),
            bot=bot,
        )
        await interaction.response.send_message(view=panel, ephemeral=True)

    sns_select.callback = sns_cb

    btn_status = ui.Button(label="注文状態確認", style=discord.ButtonStyle.secondary, emoji="📋", custom_id="unified_vending_order_status")
    btn_refill = ui.Button(label="減少補充", style=discord.ButtonStyle.primary, emoji="♻️", custom_id="unified_vending_refill")

    async def status_cb(interaction: discord.Interaction):
        await interaction.response.send_modal(OrderStatusModal())

    async def refill_cb(interaction: discord.Interaction):
        await interaction.response.send_modal(RefillModal())

    btn_status.callback = status_cb
    btn_refill.callback = refill_cb

    layout, _ = build_v2_panel(
        blocks=blocks,
        rows=[[sns_select], [btn_status, btn_refill]],
        accent_color=0x7B2CBF,
        divider=False,
    )
    return layout


# --- 永続ビュー＆設置パネル更新ヘルパー ---
def _refresh_persistent_vending_view(client: discord.Client, settings: dict, bot: commands.Bot | None):
    try:
        panel = create_unified_vending_panel(settings.get("services", {}), settings.get("kinds", {}), bot=bot)
        client.add_view(panel)
    except Exception as e:
        logger.warning("自販機パネルの永続ビュー再登録に失敗: %s", e)


# --- [UI] 商品削除パネル ---
def create_delete_product_panel(services: dict, bot: commands.Bot | None = None) -> ui.LayoutView:
    all_services = services or {}

    if not all_services:
        layout, _ = build_v2_panel(blocks=["## 🗑️ 商品削除", "登録されている商品がありません。"], accent_color=0xE74C3C)
        return layout

    sorted_items = sorted(
        all_services.items(),
        key=lambda kv: (kv[1].get("category", ""), _detect_kind(kv[1]), kv[1].get("name", "")),
    )

    options = []
    for key, s in sorted_items[:25]:
        g_label = "保証あり" if _detect_guarantee(s) else "保証なし"
        k_label = _detect_kind(s)
        label = f"{s.get('name', '名称未設定')}"[:100]
        desc = f"{s.get('category', '?')} / {k_label} / {g_label} / {_format_price_per_piece(s)} / ID:{s.get('id', '?')}"[:100]
        options.append(discord.SelectOption(label=label, value=key[:100], description=desc))

    select = ui.Select(placeholder="削除する商品を選択してください", options=options, custom_id="vending_delete_product_select")

    async def on_select(interaction: discord.Interaction):
        selected_key = interaction.data["values"][0]
        settings = load_settings()
        target = settings.get("services", {}).get(selected_key)
        if not target:
            return await interaction.response.send_message("❌ 対象の商品が見つかりませんでした。（既に削除済みの可能性があります）", ephemeral=True)

        g_label = "保証あり" if _detect_guarantee(target) else "保証なし"
        k_label = _detect_kind(target)

        btn_confirm = ui.Button(label="この商品を削除する", style=discord.ButtonStyle.danger, emoji="🗑️")
        btn_cancel = ui.Button(label="キャンセル", style=discord.ButtonStyle.secondary, emoji="↩️")

        async def on_confirm(inter: discord.Interaction):
            s = load_settings()
            svc = s.get("services", {})
            if selected_key not in svc:
                return await inter.response.send_message("❌ 既に削除されています。", ephemeral=True)
            removed = svc.pop(selected_key)
            save_settings(s)
            _refresh_persistent_vending_view(inter.client, s, bot)
            await refresh_all_vending_panels(bot or inter.client, s)

            layout_ok, _ = build_v2_panel(
                blocks=[
                    "## ✅ 商品を削除しました",
                    f"**商品名:** {removed.get('name', '?')}\n"
                    f"**カテゴリ:** {removed.get('category', '?')}\n"
                    f"**種類:** {k_label}\n"
                    f"**保証:** {g_label}\n"
                    f"**1個単価:** {_format_price_per_piece(removed)}\n"
                    f"**サービスID:** `{removed.get('id', '?')}`",
                ],
                accent_color=0x2ECC71,
            )
            await inter.response.edit_message(view=layout_ok)

        async def on_cancel(inter: discord.Interaction):
            s = load_settings()
            panel = create_delete_product_panel(s.get("services", {}), bot)
            await inter.response.edit_message(view=panel)

        btn_confirm.callback = on_confirm
        btn_cancel.callback = on_cancel

        layout_confirm, _ = build_v2_panel(
            blocks=[
                "## 🗑️ 削除確認",
                f"以下の商品を削除しますか？この操作は取り消せません。\n\n"
                f"**■ 商品名:** {target.get('name', '?')}\n"
                f"**■ カテゴリ:** {target.get('category', '?')}\n"
                f"**■ 種類:** {k_label}\n"
                f"**■ 保証:** {g_label}\n"
                f"**■ 1個単価:** {_format_price_per_piece(target)}\n"
                f"**■ サービスID:** `{target.get('id', '?')}`\n"
                f"**■ 最小/最大:** {target.get('min', 100):,} 〜 {target.get('max', 1000000):,}",
            ],
            rows=[[btn_confirm, btn_cancel]],
            accent_color=0xE74C3C,
        )
        await interaction.response.edit_message(view=layout_confirm)

    select.callback = on_select

    btn_close = ui.Button(label="閉じる", style=discord.ButtonStyle.secondary, emoji="✖️")

    async def on_close(interaction: discord.Interaction):
        await interaction.response.edit_message(view=None)

    btn_close.callback = on_close

    layout, _ = build_v2_panel(
        blocks=[
            "## 🗑️ 商品削除",
            "削除する商品をセレクトメニューから選択してください。\n※ 削除後、自販機パネルにも反映されます。",
        ],
        rows=[[select], [btn_close]],
        accent_color=0xE74C3C,
    )
    return layout


# --- [Cog] コマンド統合 ---
class VendingCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def cog_load(self):
        settings = load_settings()
        self.bot.add_view(create_reward_management_panel(self.bot))
        self.bot.add_view(create_unified_vending_panel(settings.get("services", {}), settings.get("kinds", {}), bot=self.bot))

    async def _kind_autocomplete(
        self,
        interaction: discord.Interaction,
        current: str,
    ) -> list[app_commands.Choice[str]]:
        selected_cat = getattr(interaction.namespace, "category", None)
        if not selected_cat:
            return []

        settings = load_settings()
        available_kinds = _get_category_kinds(selected_cat, settings)
        query = (current or "").strip().lower()

        filtered = [
            k for k in available_kinds
            if not query or query in k.lower()
        ]
        return [
            app_commands.Choice(name=k[:100], value=k[:100])
            for k in filtered[:25]
        ]

    @app_commands.command(name="フォロ爆種類追加", description=f"{ADMIN_LABEL}サービス内に種類（いいね爆・フォロ爆など）を追加します")
    @app_commands.choices(category=[app_commands.Choice(name=k, value=k) for k in SNS_CONFIG.keys()])
    @is_admin()
    async def add_kind(self, interaction: discord.Interaction, category: app_commands.Choice[str], kind_name: str):
        kind_clean = kind_name.strip()
        if not kind_clean:
            return await interaction.response.send_message("❌ 種類名を入力してください。", ephemeral=True)

        settings = load_settings()
        default_k = SNS_CONFIG.get(category.value, {}).get("kinds", [])
        cat_kinds = settings.setdefault("kinds", {}).setdefault(category.value, list(default_k))
        if kind_clean not in cat_kinds:
            cat_kinds.append(kind_clean)
            save_settings(settings)
            await refresh_all_vending_panels(self.bot, settings)

        await interaction.response.send_message(f"✅ `{category.value}` に種類 **`{kind_clean}`** を追加しました。", ephemeral=True)

    @app_commands.command(name="フォロ爆商品追加", description=f"{ADMIN_LABEL}自販機に商品を追加します（priceは1個あたりの単価）")
    @app_commands.choices(
        category=[app_commands.Choice(name=k, value=k) for k in SNS_CONFIG.keys()],
        guarantee=[
            app_commands.Choice(name="保証あり", value="yes"),
            app_commands.Choice(name="保証なし", value="no"),
        ],
    )
    @app_commands.autocomplete(kind=_kind_autocomplete)
    @is_admin()
    async def add_service(
        self,
        interaction: discord.Interaction,
        category: app_commands.Choice[str],
        kind: str,
        guarantee: app_commands.Choice[str],
        name: str,
        service_id: int,
        price: float,
        min_qty: int = 100,
        max_qty: int = 1000000,
    ):
        """price は1個あたりの単価（例: 0.5 や 12.3）"""
        kind_clean = kind.strip()
        settings = load_settings()
        allowed_kinds = _get_category_kinds(category.value, settings)

        if kind_clean not in allowed_kinds:
            choices_str = " / ".join(allowed_kinds) if allowed_kinds else "なし"
            return await interaction.response.send_message(
                f"❌ `{category.value}` の種類は一覧から選択してください。\n候補: {choices_str}",
                ephemeral=True,
            )

        is_guaranteed = guarantee.value == "yes"

        key = f"{category.value}_{kind_clean}_{guarantee.value}_{service_id}_{uuid.uuid4().hex[:6]}"
        settings["services"][key] = {
            "category": category.value,
            "kind": kind_clean,
            "guaranteed": is_guaranteed,
            "name": name,
            "id": service_id,
            "price": price,  # 1個あたり単価
            "min": min_qty,
            "max": max_qty,
        }
        save_settings(settings)

        _refresh_persistent_vending_view(interaction.client, settings, self.bot)
        await refresh_all_vending_panels(self.bot, settings)

        g_label = "保証あり" if is_guaranteed else "保証なし"
        price_disp = f"¥{price:,.2f}" if not float(price).is_integer() else f"¥{int(price):,}"
        await interaction.response.send_message(
            f"✅ `{category.value}` / **`{kind_clean}`**（{g_label}）に `{name}` を登録しました。\n"
            f"(ID: {service_id} / 1個単価: {price_disp} / 最小:{min_qty:,} / 最大:{max_qty:,})",
            ephemeral=True,
        )

    @app_commands.command(name="フォロ爆商品削除", description=f"{ADMIN_LABEL}自販機から商品を削除します")
    @is_admin()
    async def delete_service(self, interaction: discord.Interaction):
        settings = load_settings()
        layout = create_delete_product_panel(settings.get("services", {}), bot=self.bot)
        await interaction.response.send_message(view=layout, ephemeral=True)

    # スラッシュコマンドには登録しない内部メソッドとして残す
    async def paypay_login(self, interaction: discord.Interaction, phone: str, password: str):
        set_uuid = str(uuid.uuid4())
        result = await paypayu.login(phone, password, set_uuid)
        if (
            not isinstance(result, dict)
            or result.get("response_type") == "ErrorResponse"
            or "otp_reference_id" not in result
        ):
            layout, _ = build_v2_panel(blocks=["## PayPayログインエラー", "```ログイン情報が一致しないか、OTP認証を開始できませんでした。```"], accent_color=0xFF3333)
            await interaction.response.send_message(view=layout, ephemeral=True)
            return

        otpid = result["otp_reference_id"]
        otp_pre = result.get("otp_prefix", "")

        view = PayPayAuthView(
            user_id=interaction.user.id,
            phone=phone,
            password=password,
            uuid_str=set_uuid,
            otpid=otpid,
            otp_pre=otp_pre,
        )
        prefix_line = f"認証番号プレフィックス：**`{otp_pre}`**\n" if otp_pre else ""
        embed = discord.Embed(
            title="🔐 PayPay OTP認証待ち",
            description=(
                f"{prefix_line}"
                "SMSに届いた4桁のワンタイムパスワードを確認してください。\n"
                "下の **「OTPコードを入力」** ボタンからコードを入力して送信してください。\n\n"
                "⏳ **有効時間：10分**"
            ),
            color=discord.Color.blurple(),
        )
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)
        try:
            view.message = await interaction.original_response()
        except Exception:
            view.message = None

    # スラッシュコマンドには登録しない内部メソッドとして残す
    async def paypay_logout(self, interaction: discord.Interaction):
        data = load_paypay_data()
        if str(ADMIN_USER_ID) in data:
            del data[str(ADMIN_USER_ID)]
            with open(PAYPAY_DATA_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=4, ensure_ascii=False)
            await interaction.response.send_message("PayPay情報を削除しました。", ephemeral=True)
        else:
            await interaction.response.send_message("登録情報がありません。", ephemeral=True)

    @app_commands.command(name="報酬リセット", description=f"{ADMIN_LABEL}報酬をリセットします")
    @is_admin()
    async def reward_reset(self, interaction: discord.Interaction, guild_id: str):
        settings = load_settings()
        if guild_id not in settings.get("guilds", {}):
            return await interaction.response.send_message("データが見つかりません。", ephemeral=True)
        settings["guilds"][guild_id]["balance"] = 0
        save_settings(settings)
        await interaction.response.send_message(f"サーバー `{guild_id}` の報酬を0にリセットしました。", ephemeral=True)

    @app_commands.command(name="総合利益", description=f"{ADMIN_LABEL}システム全体の収支統計をDMに送信します")
    @is_admin()
    async def admin_stats(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        settings = load_settings()
        stats = settings.get("admin_stats", {"total_revenue": 0, "total_cost": 0})
        total_rev = stats["total_revenue"]

        emb = discord.Embed(title="システム総合収支統計レポート", color=0x2ECC71, timestamp=datetime.datetime.now())
        emb.add_field(name="総売上", value=f"```json\n¥{total_rev:,}\n```", inline=False)

        sorted_guilds = sorted(settings.get("guilds", {}).items(), key=lambda x: x[1].get("total_sales", 0), reverse=True)[:50]
        rank_text = "".join([f"{i}位: ID `{gid}` | 売上 ¥{data.get('total_sales',0):,}\n" for i, (gid, data) in enumerate(sorted_guilds, 1)])
        if rank_text:
            emb.add_field(name="サーバー別売上", value=f"```\n{rank_text}```", inline=False)

        emb.set_footer(text=BOT_FUROPA)

        try:
            await interaction.user.send(embed=emb)
            await interaction.followup.send("詳細レポートをDMに送信しました。", ephemeral=True)
        except discord.Forbidden:
            await interaction.followup.send(embed=emb, ephemeral=True)

    @app_commands.command(name="フォロ爆自販機パネル設置", description="《鯖主用》自販機パネルを設置します")
    @is_guild_owner()
    async def panel(self, interaction: discord.Interaction):
        settings = load_settings()
        layout = create_unified_vending_panel(settings.get("services", {}), settings.get("kinds", {}), bot=self.bot)
        self.bot.add_view(layout)
        await interaction.response.send_message(view=layout)
        try:
            sent_msg = await interaction.original_response()
            if sent_msg and interaction.channel:
                _register_vending_panel_message(interaction.channel.id, sent_msg.id)
        except Exception:
            pass

    @app_commands.command(name="実績送信チャンネル", description="《鯖主用》実績送信先チャンネルを設定します")
    @is_guild_owner()
    async def log_set(self, interaction: discord.Interaction, channel: discord.TextChannel):
        settings = load_settings()
        gid = str(interaction.guild.id)
        if gid not in settings["guilds"]:
            settings["guilds"][gid] = {"balance": 0, "total_sales": 0}
        settings["guilds"][gid]["log_channel_id"] = channel.id
        save_settings(settings)
        await interaction.response.send_message(f"通知先を {channel.mention} に設定。", ephemeral=True)

    @app_commands.command(name="出金申請", description="《鯖主用》報酬確認と出金申請")
    @is_guild_owner()
    async def reward_panel(self, interaction: discord.Interaction):
        layout = create_reward_management_panel(self.bot)
        await interaction.response.send_message(view=layout, ephemeral=True)

    @add_kind.error
    @add_service.error
    @delete_service.error
    @log_set.error
    @panel.error
    @reward_reset.error
    @reward_panel.error
    async def generic_error_handler(self, interaction: discord.Interaction, error: app_commands.AppCommandError):
        if isinstance(error, app_commands.CheckFailure):
            await interaction.response.send_message("実行権限がありません。", ephemeral=True)


async def setup(bot):
    await bot.add_cog(VendingCog(bot))