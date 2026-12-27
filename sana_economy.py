"""The Economy plugin: pretend coins, games and a shop (/coins). Options are in
sana_plugins.py. The coins have no value outside the server."""

import random
from datetime import datetime, timedelta, timezone
from typing import Optional

import discord
from discord import app_commands

from sana_hub import fill_variables
from sana_plugin_bot import PINK, Part, guild_names, ping
from sana_plugins import SHOP_TYPES, ensure_plugins_schema, local_moment, moment, set_plugin_item

MAX_COINS = 1_000_000
MAX_COPIES = 200
MAX_BOOST = 500
STREAK = (1, 1.1, 1.2, 1.4, 1.8, 2.5, 4)
WORK_TIME = timedelta(hours=1)
luck = random.SystemRandom()


class NotPossible(Exception):
    """The member can't do this, with the reason to show them."""


# -- the money itself (run these one at a time for each server) ------------

def account(connection, guild_id, user_id, username=""):
    ensure_plugins_schema(connection)
    key = (str(guild_id), str(user_id))
    connection.execute("INSERT INTO coin_accounts (guild_id, user_id, username) VALUES (?, ?, ?) "
                       "ON CONFLICT(guild_id, user_id) DO UPDATE SET username = CASE WHEN excluded.username = '' THEN coin_accounts.username ELSE excluded.username END",
                       (*key, str(username)[:100]))
    return dict(connection.execute("SELECT * FROM coin_accounts WHERE guild_id = ? AND user_id = ?", key).fetchone())


def change_coins(connection, guild_id, user_id, username, amount):
    """Add coins (or take them, down to 0). Returns the new balance."""
    balance = max(0, min(MAX_COINS, account(connection, guild_id, user_id, username)["balance"] + int(amount)))
    connection.execute("UPDATE coin_accounts SET balance = ? WHERE guild_id = ? AND user_id = ?", (balance, str(guild_id), str(user_id)))
    return balance


def pay(connection, guild_id, user_id, username, amount):
    """Take coins, or refuse if there aren't enough."""
    have = account(connection, guild_id, user_id, username)["balance"]
    if amount > have:
        raise NotPossible(f"You only have {have:,}.")
    return change_coins(connection, guild_id, user_id, username, -amount)


def claim_daily(connection, guild_id, user_id, username, boost, now=None, roll=None):
    now = now or datetime.now(timezone.utc)
    row = account(connection, guild_id, user_id, username)
    last = moment(row["daily_at"])
    if last and now - last < timedelta(hours=24):
        raise NotPossible(f"You already had today's. Come back {discord.utils.format_dt(last + timedelta(hours=24), 'R')}.")
    streak = row["streak"] + 1 if last and now - last < timedelta(hours=48) else 1
    amount = round((roll or luck.randint(50, 120)) * STREAK[min(streak, len(STREAK)) - 1] * (100 + boost) / 100)
    connection.execute("UPDATE coin_accounts SET daily_at = ?, streak = ? WHERE guild_id = ? AND user_id = ?", (now.isoformat(), streak, str(guild_id), str(user_id)))
    return amount, streak, change_coins(connection, guild_id, user_id, username, amount)


def work(connection, guild_id, user_id, username, boost, now=None):
    """Start an hour of work, or get paid for it. Returns (when it's done, pay)."""
    now = now or datetime.now(timezone.utc)
    started = moment(account(connection, guild_id, user_id, username)["work_at"])
    key = (str(guild_id), str(user_id))
    if started and now - started < WORK_TIME:
        raise NotPossible(f"You're still at work. Your pay is ready {discord.utils.format_dt(started + WORK_TIME, 'R')}.")
    if not started:
        connection.execute("UPDATE coin_accounts SET work_at = ? WHERE guild_id = ? AND user_id = ?", (now.isoformat(), *key))
        return now + WORK_TIME, 0
    connection.execute("UPDATE coin_accounts SET work_at = '' WHERE guild_id = ? AND user_id = ?", key)
    amount = round(luck.randint(60, 150) * (100 + boost) / 100)
    change_coins(connection, guild_id, user_id, username, amount)
    return None, amount


def owned(connection, guild_id, user_id):
    ensure_plugins_schema(connection)
    return {int(row["item_id"]): int(row["count"]) for row in connection.execute(
        "SELECT item_id, count FROM coin_inventory WHERE guild_id = ? AND user_id = ? AND count > 0", (str(guild_id), str(user_id))).fetchall()}


def change_owned(connection, guild_id, user_id, item_id, amount):
    have = owned(connection, guild_id, user_id).get(int(item_id), 0)
    if have + amount < 0:
        raise NotPossible("There aren't that many of it.")
    if have + amount > MAX_COPIES:
        raise NotPossible(f"Nobody can own more than {MAX_COPIES} of the same item.")
    connection.execute("INSERT INTO coin_inventory (guild_id, user_id, item_id, count) VALUES (?, ?, ?, ?) "
                       "ON CONFLICT(guild_id, user_id, item_id) DO UPDATE SET count = excluded.count", (str(guild_id), str(user_id), int(item_id), have + amount))
    return have + amount


def buy(connection, guild_id, user_id, username, item):
    """Pay for an item and put it in the inventory."""
    d = item["d"]
    if not d["on"]["many"] and owned(connection, guild_id, user_id).get(item["id"]):
        raise NotPossible("You already have it, and one is the most you can own.")
    sold = int(item["state"].get("sold") or 0)
    if d["on"]["stock"] and sold >= d["stock"]:
        raise NotPossible("It's sold out.")
    balance = pay(connection, guild_id, user_id, username, d["price"])
    change_owned(connection, guild_id, user_id, item["id"], 1)
    set_plugin_item(connection, item["id"], state={"sold": sold + 1})
    item["state"]["sold"] = sold + 1
    return balance


# -- games: each returns (what the member wins on top of their bet, text) --

def play_dice(bet):
    mine, hers = luck.randint(1, 6) + luck.randint(1, 6), luck.randint(1, 6) + luck.randint(1, 6)
    return (0 if mine == hers else bet if mine > hers else -bet), f"🎲 You rolled **{mine}**, Sana rolled **{hers}**."


def play_guess(bet, guess, number=None):
    number = number or luck.randint(1, 100)
    away = abs(number - guess)
    won = 9 * bet if away == 0 else 2 * bet if away <= 5 else bet if away <= 10 else 0 if away <= 20 else -bet
    return won, f"The number was **{number}**, and you were {'exactly right' if away == 0 else f'{away} away'}."


def play_rps(bet, choice, hers=None):
    names = {"rock": "🪨 rock", "paper": "📄 paper", "scissors": "✂️ scissors"}
    beats = {"rock": "scissors", "paper": "rock", "scissors": "paper"}
    hers = hers or luck.choice(list(names))
    won = 0 if hers == choice else bet if beats[choice] == hers else -bet
    return won, f"You chose {names[choice]}, Sana chose {names[hers]}."


def play_roulette(bet, chamber=None):
    chamber = luck.randint(1, 6) if chamber is None else chamber
    return (-bet, "💥 Bang.") if chamber == 1 else (max(1, bet // 6), "Click. Nothing happened.")


class Economy(Part):
    KEY = "economy"

    # -- small helpers -----------------------------------------------------

    def money(self, guild_id, amount):
        settings = self.hub.settings(guild_id, self.KEY)
        own = settings["on"]["currency"]
        return f"{settings['emoji'] if own else '🪙'} {amount:,} {settings['currency'] if own and settings['currency'] else 'coins'}"

    def boost(self, guild_id):
        now, total = self.hub.now(guild_id), 0
        for item in self.hub.of(guild_id, self.KEY, "boost"):
            d = item["d"]
            if d["on"]["days"] and str(now.weekday()) not in d["days"]:
                continue
            if d["on"]["dates"]:
                starts, ends = (local_moment(d[name], now.tzinfo) for name in ("starts", "ends"))
                if (starts and now < starts) or (ends and now >= ends):
                    continue
            total += d["percent"]
        return min(MAX_BOOST, total)

    def shop(self, guild_id):
        return self.hub.of(guild_id, self.KEY, "item")

    def item(self, guild_id, name, enabled=True):
        """A shop item by the ID the list gives, or by its name."""
        rows = self.hub.of(guild_id, self.KEY, "item", enabled=enabled)
        found = next((item for item in rows if str(item["id"]) == name), None) or next((item for item in rows if item["name"].casefold() == name.strip().casefold()), None)
        if found is None:
            raise NotPossible("There is no such item. Pick one from the list.")
        return found

    @staticmethod
    def title(item):
        return f"{item['d']['emoji']} {item['name']}".strip()

    async def run(self, interaction, work, admin=False, private=False):
        """Check who and where, do the work, and show its answer: text, an
        embed, or (text or embed, members to ping)."""
        settings = self.hub.settings(interaction.guild_id, self.KEY)
        problem = ""
        if admin and not interaction.permissions.manage_guild:
            problem = "You need the **Manage Server** permission for that."
        elif not admin and settings["on"]["places"]:
            here = {str(interaction.channel_id), str(getattr(interaction.channel, "parent_id", None) or "")}
            if bool(here & set(settings["place_ids"])) != (settings["place_mode"] == "allow"):
                places = " ".join(f"<#{channel_id}>" for channel_id in settings["place_ids"][:5])
                problem = f"Use it in {places}." if settings["place_mode"] == "allow" and places else "Coins don't work in this channel."
        if problem:
            await self.hub.refuse(interaction, problem)
            return
        await interaction.response.defer(ephemeral=private or admin)
        try:
            answer = await work()
        except NotPossible as error:
            await interaction.followup.send(str(error), ephemeral=True)
            return
        answer, members = answer if isinstance(answer, tuple) else (answer, [])
        given = {"embed": answer} if isinstance(answer, discord.Embed) else {"content": answer[:2000]}
        await interaction.followup.send(**given, allowed_mentions=ping(*members), ephemeral=private or admin)

    async def bank(self, interaction, function, *args, **kwargs):
        """A change to the server's coins, one at a time."""
        async with self.hub.lock("coins", interaction.guild_id):
            return await self.hub.db(function, interaction.guild_id, *args, **kwargs)

    async def game(self, interaction, bet, play):
        async def work():
            settings = self.hub.settings(interaction.guild_id, self.KEY)

            def run(connection, guild_id):
                have = account(connection, guild_id, interaction.user.id, interaction.user.display_name)["balance"]
                if bet > have:
                    raise NotPossible(f"You only have {self.money(guild_id, have)}.")
                won, text = play()
                if won > 0 and settings["on"]["limits"]:
                    won = min(won, settings["game_limit"])
                return won, text, change_coins(connection, guild_id, interaction.user.id, "", won)
            won, text, balance = await self.bank(interaction, run)
            result = f"You win {self.money(interaction.guild_id, won)}!" if won > 0 else f"You lose {self.money(interaction.guild_id, -won)}." if won else "You get your bet back."
            return f"{text} {result}\nYou have {self.money(interaction.guild_id, balance)}."
        await self.run(interaction, work)

    async def use(self, interaction, item):
        """Use an item someone owns. Returns the message to show."""
        d, member = item["d"], interaction.user
        if d["type"] == "static":
            raise NotPossible("That item is only to own. It doesn't do anything.")
        if d["type"] == "role":
            problem = await self.hub.change_role(member, d["give_role"], True, self.KEY, f"Used {item['name']}")
            if problem:
                raise NotPossible("Sana couldn't give you the role, so the item wasn't used. Ask an admin to check it.")
        if d["on"]["destroy"]:
            await self.bank(interaction, change_owned, member.id, item["id"], -1)
        text = d["use_message"] if d["on"]["use_text"] else "You used {item}."
        return fill_variables(text, guild_names(interaction.guild, member, item=self.title(item)))

    # -- commands ----------------------------------------------------------

    def commands(self):
        group = app_commands.Group(name="coins", description="This server's own coins, games and shop", guild_only=True)
        Bet = app_commands.Range[int, 1, MAX_COINS]

        async def from_shop(interaction, current):
            return [app_commands.Choice(name=f"{item['name']} ({item['d']['price']:,})"[:100], value=str(item["id"])) for item in self.shop(interaction.guild_id)
                    if current.casefold() in item["name"].casefold()][:25]

        async def from_mine(interaction, current):
            mine = await self.hub.db(owned, interaction.guild_id, interaction.user.id)
            return [app_commands.Choice(name=item["name"][:100], value=str(item["id"])) for item in self.hub.of(interaction.guild_id, self.KEY, "item", enabled=None)
                    if item["id"] in mine and current.casefold() in item["name"].casefold()][:25]

        @group.command(name="daily", description="Your free coins for today")
        async def daily(interaction: discord.Interaction):
            async def work_():
                amount, streak, balance = await self.bank(interaction, claim_daily, interaction.user.id, interaction.user.display_name, self.boost(interaction.guild_id))
                return (f"You got {self.money(interaction.guild_id, amount)}. That's {streak} day{'' if streak == 1 else 's'} in a row.\n"
                        f"You have {self.money(interaction.guild_id, balance)}.")
            await self.run(interaction, work_)

        @group.command(name="balance", description="How many coins you have, or someone else")
        async def balance_(interaction: discord.Interaction, member: Optional[discord.Member] = None):
            async def work_():
                user = member or interaction.user
                row = await self.bank(interaction, account, user.id, user.display_name)
                return f"{user.mention} has {self.money(interaction.guild_id, row['balance'])}."
            await self.run(interaction, work_)

        @group.command(name="work", description="Work for an hour, then use it again to get paid")
        async def work_command(interaction: discord.Interaction):
            async def work_():
                done, amount = await self.bank(interaction, work, interaction.user.id, interaction.user.display_name, self.boost(interaction.guild_id))
                if done:
                    return f"You started working. Use this command again {discord.utils.format_dt(done, 'R')} to get paid."
                return f"Payday! You earned {self.money(interaction.guild_id, amount)}."
            await self.run(interaction, work_)

        @group.command(name="dice", description="Roll higher than Sana to double your coins")
        async def dice(interaction: discord.Interaction, amount: Bet):
            await self.game(interaction, amount, lambda: play_dice(amount))

        @group.command(name="guess", description="Guess a number from 1 to 100. Closer wins more")
        async def guess(interaction: discord.Interaction, amount: Bet, number: app_commands.Range[int, 1, 100]):
            await self.game(interaction, amount, lambda: play_guess(amount, number))

        @group.command(name="rps", description="Rock, paper, scissors against Sana")
        @app_commands.choices(choice=[app_commands.Choice(name=name.title(), value=name) for name in ("rock", "paper", "scissors")])
        async def rps(interaction: discord.Interaction, amount: Bet, choice: str):
            await self.game(interaction, amount, lambda: play_rps(amount, choice))

        @group.command(name="roulette", description="Five chances in six to win a little, one to lose it all")
        async def roulette(interaction: discord.Interaction, amount: Bet):
            await self.game(interaction, amount, lambda: play_roulette(amount))

        @group.command(name="shop", description="What you can buy here")
        async def shop(interaction: discord.Interaction, page: app_commands.Range[int, 1, 30] = 1):
            async def work_():
                items = self.shop(interaction.guild_id)
                embed = discord.Embed(title=f"{interaction.guild.name} shop"[:256], color=PINK, description=None if items else "The shop is empty.")
                for item in items[(page - 1) * 10:page * 10]:
                    d = item["d"]
                    left = f" {max(0, d['stock'] - int(item['state'].get('sold') or 0)):,} left." if d["on"]["stock"] else ""
                    about = d["about"] + (f"\nGives <@&{d['give_role']}>." if d["type"] == "role" else "")
                    embed.add_field(name=f"{self.title(item)}: {self.money(interaction.guild_id, d['price'])}"[:256], value=(about + left).strip() or SHOP_TYPES[d["type"]], inline=False)
                embed.set_footer(text=f"Page {page} of {max(1, -(-len(items) // 10))}. Buy with /coins buy.")
                return embed
            await self.run(interaction, work_)

        @group.command(name="buy", description="Buy something from the shop")
        @app_commands.autocomplete(item=from_shop)
        async def buy_command(interaction: discord.Interaction, item: app_commands.Range[str, 1, 100]):
            async def work_():
                found = self.item(interaction.guild_id, item)
                d = found["d"]
                balance = await self.bank(interaction, buy, interaction.user.id, interaction.user.display_name, found)
                text = d["buy_message"] if d["on"]["buy_text"] else "You bought {item}."
                text = fill_variables(text, guild_names(interaction.guild, interaction.user, item=self.title(found)))
                if d["on"]["use_on_buy"] and d["type"] != "static":
                    try:
                        text += "\n" + await self.use(interaction, found)
                    except NotPossible as error:
                        text += f"\n{error}"
                text += f"\nYou have {self.money(interaction.guild_id, balance)} left."
                if d["image"]:
                    embed = discord.Embed(description=text[:4000], color=PINK)
                    embed.set_thumbnail(url=d["image"])
                    return embed
                return text, [interaction.user]
            await self.run(interaction, work_)

        @group.command(name="use", description="Use something you own")
        @app_commands.autocomplete(item=from_mine)
        async def use_command(interaction: discord.Interaction, item: app_commands.Range[str, 1, 100]):
            async def work_():
                found = self.item(interaction.guild_id, item, enabled=None)
                async with self.hub.lock("use", interaction.guild_id, interaction.user.id):
                    if not (await self.hub.db(owned, interaction.guild_id, interaction.user.id)).get(found["id"]):
                        raise NotPossible("You don't have that.")
                    return await self.use(interaction, found), [interaction.user]
            await self.run(interaction, work_)

        @group.command(name="items", description="What you own, or someone else")
        async def items(interaction: discord.Interaction, member: Optional[discord.Member] = None):
            async def work_():
                user = member or interaction.user
                mine = await self.hub.db(owned, interaction.guild_id, user.id)
                lines = [f"{self.title(item)}" + (f" x{mine[item['id']]}" if mine[item["id"]] > 1 else "")
                         for item in self.hub.of(interaction.guild_id, self.KEY, "item", enabled=None) if item["id"] in mine]
                return discord.Embed(title=f"{user.display_name}'s items"[:256], description="\n".join(lines)[:4000] or "Nothing yet.", color=PINK)
            await self.run(interaction, work_)

        def gifts(interaction, member):
            if not self.hub.settings(interaction.guild_id, self.KEY)["on"]["gifts"]:
                raise NotPossible("Gifts between members are turned off here.")
            if member.bot or member.id == interaction.user.id:
                raise NotPossible("Pick another member.")

        @group.command(name="give", description="Give some of your coins to someone")
        async def give(interaction: discord.Interaction, member: discord.Member, amount: Bet):
            async def work_():
                gifts(interaction, member)

                def move(connection, guild_id):
                    if account(connection, guild_id, member.id, member.display_name)["balance"] + amount > MAX_COINS:
                        raise NotPossible(f"They can't hold more than {MAX_COINS:,}.")
                    pay(connection, guild_id, interaction.user.id, interaction.user.display_name, amount)
                    change_coins(connection, guild_id, member.id, member.display_name, amount)
                await self.bank(interaction, move)
                return f"{interaction.user.mention} gave {member.mention} {self.money(interaction.guild_id, amount)}.", [member]
            await self.run(interaction, work_)

        @group.command(name="give-item", description="Give something you own to someone")
        @app_commands.autocomplete(item=from_mine)
        async def give_item(interaction: discord.Interaction, member: discord.Member, item: app_commands.Range[str, 1, 100], amount: app_commands.Range[int, 1, MAX_COPIES] = 1):
            async def work_():
                gifts(interaction, member)
                found = self.item(interaction.guild_id, item, enabled=None)

                def move(connection, guild_id):
                    if not found["d"]["on"]["many"] and (amount > 1 or owned(connection, guild_id, member.id).get(found["id"])):
                        raise NotPossible("One is the most anyone can own of that.")
                    change_owned(connection, guild_id, interaction.user.id, found["id"], -amount)
                    change_owned(connection, guild_id, member.id, found["id"], amount)
                async with self.hub.lock("use", interaction.guild_id, interaction.user.id):
                    await self.bank(interaction, move)
                return f"{interaction.user.mention} gave {member.mention} {self.title(found)}{f' x{amount}' if amount > 1 else ''}.", [member]
            await self.run(interaction, work_)

        @group.command(name="richest", description="Who has the most coins")
        async def richest(interaction: discord.Interaction):
            async def work_():
                rows = await self.hub.db(lambda connection: (ensure_plugins_schema(connection), connection.execute(
                    "SELECT user_id, balance FROM coin_accounts WHERE guild_id = ? AND balance > 0 ORDER BY balance DESC LIMIT 10", (str(interaction.guild_id),)).fetchall())[1])
                lines = [f"**{place}.** <@{row['user_id']}>: {self.money(interaction.guild_id, row['balance'])}" for place, row in enumerate(rows, start=1)]
                return discord.Embed(title="Richest members", description="\n".join(lines) or "Nobody has any yet. Start with /coins daily.", color=PINK)
            await self.run(interaction, work_)

        @group.command(name="info", description="How coins work here")
        async def info(interaction: discord.Interaction):
            async def work_():
                boost, settings = self.boost(interaction.guild_id), self.hub.settings(interaction.guild_id, self.KEY)
                embed = discord.Embed(title="How coins work", color=PINK, description="They're only for fun, and have no value outside this server.")
                embed.add_field(name="Earn", value="`/coins daily` gives 50 to 120 a day, and up to 4 times as much after 7 days in a row.\n`/coins work` pays 60 to 150 for an hour.", inline=False)
                embed.add_field(name="Play", value="`dice`, `rps`, `guess` (exact wins 9 times your bet, within 5 twice, within 10 once), `roulette`."
                                + (f"\nA game wins at most {self.money(interaction.guild_id, settings['game_limit'])}." if settings["on"]["limits"] else ""), inline=False)
                embed.add_field(name="Spend", value="`/coins shop` and `/coins buy`.", inline=False)
                if boost:
                    embed.add_field(name="Boost", value=f"Daily coins and pay are {boost}% higher right now.", inline=False)
                return embed
            await self.run(interaction, work_, private=True)

        def admin_coins(name, about, sign):
            @group.command(name=name, description=about)
            async def change(interaction: discord.Interaction, member: discord.Member, amount: Bet):
                async def work_():
                    balance = await self.bank(interaction, change_coins, member.id, member.display_name, sign * amount)
                    return f"{member.mention} now has {self.money(interaction.guild_id, balance)}."
                await self.run(interaction, work_, admin=True)

        def admin_items(name, about, sign):
            @group.command(name=name, description=about)
            @app_commands.autocomplete(item=from_shop)
            async def change(interaction: discord.Interaction, member: discord.Member, item: app_commands.Range[str, 1, 100], amount: app_commands.Range[int, 1, MAX_COPIES] = 1):
                async def work_():
                    found = self.item(interaction.guild_id, item, enabled=None)
                    count = await self.bank(interaction, change_owned, member.id, found["id"], sign * amount)
                    return f"{member.mention} now has {count} of {self.title(found)}."
                await self.run(interaction, work_, admin=True)

        admin_coins("add", "Add coins to a member (moderators)", 1)
        admin_coins("remove", "Take coins from a member (moderators)", -1)
        admin_items("spawn-item", "Put an item in a member's inventory (moderators)", 1)
        admin_items("remove-item", "Take an item from a member's inventory (moderators)", -1)
        return [group]


def reset_coins(connection, guild_id):
    """Everyone back to 0. Items, the shop and other settings stay."""
    ensure_plugins_schema(connection)
    connection.execute("UPDATE coin_accounts SET balance = 0, daily_at = '', streak = 0, work_at = '' WHERE guild_id = ?", (str(guild_id),))


