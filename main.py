
import os
import json
import sqlite3
import discord
from discord import app_commands
from discord.ext import commands
from datetime import datetime, timezone

# ==================================================
# RRP SUPPORT + TRAINING MANAGEMENT BOT
# ==================================================

TOKEN = os.getenv("DISCORD_TOKEN")
DB_FILE = "rrp_management.sqlite3"

# ==================================================
# CHANNEL CONFIGURATION
# ==================================================

PROMOTION_CHANNEL = 1563964879755411459
PROMOTION_LOG_CHANNEL = 1564237812209819768

DEMOTION_CHANNEL = 1574024732561375343
INFRACTION_REMOVAL_CHANNEL = 1563964879755411460

ALL_LOG_CHANNEL = 1564239531543236608

# ==================================================
# PERMISSIONS
# ==================================================

INFRACTION_PERMISSION = 1563964877394022415

SUPPORT_SUPERVISOR = 1574017512289468476
SUPPORT_HEAD = 1574017571144073216

TRAINING_SUPERVISOR = 1564262932945051699
HEAD_INSTRUCTOR = 1564263474199003156

# ==================================================
# SUPPORT ROLES
# ==================================================

SUPPORT_RANKS = [
    1574017512289468476,
    1574017571144073216,
    1574017707274150040,
    1574017763351986196
]

SUPPORT_EXTRA_ROLE = 1574002457774661713

SUPPORT_WARNING_1 = 1574028134024740864
SUPPORT_WARNING_2 = 1574028090978598992

# ==================================================
# TRAINING ROLES
# ==================================================

TRAINING_RANKS = [
    1564262932945051699,
    1564263474199003156,
    1564520276308402256,
    1564523685207871551,
    1564524045339201607
]

TRAINING_TEAM_ROLE = 1564262737331232788

TRAINING_WARNING_1 = 1585271860596318219
TRAINING_WARNING_2 = 1585271770104078388

SUPPORT_MANAGED = set(
    SUPPORT_RANKS + [
        SUPPORT_EXTRA_ROLE,
        SUPPORT_WARNING_1,
        SUPPORT_WARNING_2
    ]
)

TRAINING_MANAGED = set(
    TRAINING_RANKS + [
        TRAINING_TEAM_ROLE,
        TRAINING_WARNING_1,
        TRAINING_WARNING_2
    ]
)

# ==================================================
# DATABASE
# ==================================================

def database():
    return sqlite3.connect(DB_FILE)


def setup_database():
    with database() as db:
        db.execute("""
        CREATE TABLE IF NOT EXISTS actions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guild_id INTEGER NOT NULL,
            member_id INTEGER NOT NULL,
            department TEXT NOT NULL,
            action TEXT NOT NULL,
            reason TEXT NOT NULL,
            issuer_id INTEGER NOT NULL,
            before_roles TEXT NOT NULL,
            after_roles TEXT NOT NULL,
            revoked INTEGER DEFAULT 0,
            revoked_by INTEGER,
            revoke_reason TEXT,
            created_at TEXT NOT NULL
        )
        """)


def save_action(
    guild_id,
    member_id,
    department,
    action,
    reason,
    issuer_id,
    before_roles,
    after_roles
):
    with database() as db:
        cursor = db.execute("""
        INSERT INTO actions (
            guild_id,
            member_id,
            department,
            action,
            reason,
            issuer_id,
            before_roles,
            after_roles,
            created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            guild_id,
            member_id,
            department,
            action,
            reason,
            issuer_id,
            json.dumps(before_roles),
            json.dumps(after_roles),
            datetime.now(timezone.utc).isoformat()
        ))

        return cursor.lastrowid


def get_action(action_id):
    with database() as db:
        db.row_factory = sqlite3.Row
        return db.execute(
            "SELECT * FROM actions WHERE id = ?",
            (action_id,)
        ).fetchone()


def get_pending_actions():
    with database() as db:
        db.row_factory = sqlite3.Row
        return db.execute(
            "SELECT id FROM actions WHERE revoked = 0"
        ).fetchall()


def mark_revoked(action_id, issuer_id, reason):
    with database() as db:
        cursor = db.execute("""
        UPDATE actions
        SET revoked = 1,
            revoked_by = ?,
            revoke_reason = ?
        WHERE id = ? AND revoked = 0
        """, (issuer_id, reason, action_id))

        return cursor.rowcount == 1


# ==================================================
# BOT SETUP
# ==================================================

intents = discord.Intents.default()
intents.members = True


class RRPBot(commands.Bot):

    async def setup_hook(self):
        setup_database()

        for row in get_pending_actions():
            self.add_view(RevokeView(row["id"]))

        synced = await self.tree.sync()
        print(f"Synced {len(synced)} commands.")


bot = RRPBot(
    command_prefix="!",
    intents=intents
)

# ==================================================
# CHANNEL SENDER
# ==================================================

async def get_text_channel(channel_id):

    channel = bot.get_channel(channel_id)

    if channel is None:
        try:
            channel = await bot.fetch_channel(channel_id)
        except discord.HTTPException as error:
            print(f"Channel fetch failed ({channel_id}): {error}")
            return None

    if not hasattr(channel, "send"):
        print(f"Channel {channel_id} cannot receive messages.")
        return None

    return channel


async def send_channel(channel_id, embed, view=None):

    channel = await get_text_channel(channel_id)

    if channel is None:
        return None

    try:
        return await channel.send(
            embed=embed,
            view=view
        )
    except discord.HTTPException as error:
        print(f"Channel message failed ({channel_id}): {error}")
        return None


# ==================================================
# ANNOUNCEMENT + LOG + INFRACTION THREAD
# ==================================================

async def send_announcement_and_log(
    action,
    embed,
    view=None,
    member=None,
    action_id=None
):

    if action == "promotion":

        # Promotion announcement
        await send_channel(
            PROMOTION_CHANNEL,
            embed,
            view
        )

        # Separate promotion log
        await send_channel(
            PROMOTION_LOG_CHANNEL,
            embed
        )

    elif action == "demotion":

        await send_channel(
            DEMOTION_CHANNEL,
            embed,
            view
        )

        await send_channel(
            ALL_LOG_CHANNEL,
            embed
        )

    elif action == "warning":

        # Send warning announcement
        channel = await get_text_channel(
            INFRACTION_REMOVAL_CHANNEL
        )

        if channel is not None:

            try:
                message = await channel.send(
                    embed=embed,
                    view=view
                )

                # Automatically create thread under warning
                if member is not None and action_id is not None:

                    thread_name = (
                        f"⚠️・{member.name}・Action-{action_id}"
                    )

                    try:
                        await message.create_thread(
                            name=thread_name[:100],
                            auto_archive_duration=1440,
                            reason="Automatic RRP infraction discussion thread"
                        )

                        print(
                            f"Created infraction thread for action {action_id}"
                        )

                    except discord.HTTPException as error:
                        print(
                            f"Infraction thread creation failed: {error}"
                        )

            except discord.HTTPException as error:
                print(f"Warning announcement failed: {error}")

        # Warning log
        await send_channel(
            ALL_LOG_CHANNEL,
            embed
        )

    else:

        # Removal announcement
        await send_channel(
            INFRACTION_REMOVAL_CHANNEL,
            embed,
            view
        )

        await send_channel(
            ALL_LOG_CHANNEL,
            embed
        )


# ==================================================
# PERMISSION SYSTEM
# ==================================================

def is_admin(interaction):
    return interaction.user.guild_permissions.administrator


def has_role(interaction, role_ids):
    return any(
        role.id in role_ids
        for role in interaction.user.roles
    )


def can_use(interaction, department, action):

    if is_admin(interaction):
        return True

    if department == "support":

        if action == "warning":
            return has_role(interaction, {
                SUPPORT_SUPERVISOR,
                SUPPORT_HEAD,
                INFRACTION_PERMISSION
            })

        return has_role(interaction, {
            SUPPORT_SUPERVISOR
        })

    if department == "training":

        if action == "warning":
            return has_role(interaction, {
                TRAINING_SUPERVISOR,
                HEAD_INSTRUCTOR,
                INFRACTION_PERMISSION
            })

        return has_role(interaction, {
            TRAINING_SUPERVISOR
        })

    return False


def can_revoke(interaction, row):

    if is_admin(interaction):
        return True

    if row["department"] == "support":

        if row["action"] == "warning":
            return has_role(interaction, {
                SUPPORT_SUPERVISOR,
                SUPPORT_HEAD,
                INFRACTION_PERMISSION
            })

        return has_role(interaction, {
            SUPPORT_SUPERVISOR
        })

    if row["department"] == "training":

        if row["action"] == "warning":
            return has_role(interaction, {
                TRAINING_SUPERVISOR,
                HEAD_INSTRUCTOR,
                INFRACTION_PERMISSION
            })

        return has_role(interaction, {
            TRAINING_SUPERVISOR
        })

    return False


# ==================================================
# ROLE MANAGEMENT
# ==================================================

def calculate_roles(member, department, action):

    current = {role.id for role in member.roles}
    updated = set(current)

    if department == "support":
        ranks = SUPPORT_RANKS
        extra = SUPPORT_EXTRA_ROLE
        warning1 = SUPPORT_WARNING_1
        warning2 = SUPPORT_WARNING_2

    else:
        ranks = TRAINING_RANKS
        extra = TRAINING_TEAM_ROLE
        warning1 = TRAINING_WARNING_1
        warning2 = TRAINING_WARNING_2

    rank_index = next(
        (i for i, role_id in enumerate(ranks)
         if role_id in current),
        None
    )

    if action == "promotion":

        if rank_index is None:
            updated.add(ranks[-1])
            updated.add(extra)

        elif rank_index > 0:
            updated.discard(ranks[rank_index])
            updated.add(ranks[rank_index - 1])

    elif action == "demotion":

        if rank_index is not None:

            updated.discard(ranks[rank_index])

            if rank_index < len(ranks) - 1:
                updated.add(ranks[rank_index + 1])

                if rank_index + 1 == len(ranks) - 1:
                    updated.add(extra)

            else:
                updated.discard(extra)

        updated.discard(warning1)
        updated.discard(warning2)

    elif action == "removal":

        managed = (
            SUPPORT_MANAGED
            if department == "support"
            else TRAINING_MANAGED
        )

        updated.difference_update(managed)

    elif action == "warning":

        if warning1 not in current:
            updated.add(warning1)

        elif warning2 not in current:
            updated.add(warning2)

        else:
            # THIRD WARNING: DEMOTION

            updated.discard(warning1)
            updated.discard(warning2)

            if rank_index is not None:

                updated.discard(ranks[rank_index])

                if rank_index < len(ranks) - 1:
                    updated.add(ranks[rank_index + 1])

                    if rank_index + 1 == len(ranks) - 1:
                        updated.add(extra)

                else:
                    updated.discard(extra)

    return [
        role for role in member.guild.roles
        if role.id in updated
        and role.id != member.guild.id
    ]


# ==================================================
# EMBEDS AND DMS
# ==================================================

def create_embed(title, member, issuer, reason, department, action_id):

    embed = discord.Embed(
        title=title,
        color=discord.Color.blurple(),
        timestamp=datetime.now(timezone.utc)
    )

    embed.add_field(
        name="Member",
        value=f"{member.mention} (`{member.id}`)",
        inline=False
    )

    embed.add_field(
        name="Issuer",
        value=issuer.mention,
        inline=True
    )

    embed.add_field(
        name="Department",
        value=department.title(),
        inline=True
    )

    embed.add_field(
        name="Reason",
        value=reason,
        inline=False
    )

    embed.set_footer(
        text=f"Action ID: {action_id}"
    )

    return embed


async def send_dm(member, embed):

    try:
        await member.send(embed=embed)
    except discord.Forbidden:
        print(f"DM closed for member {member.id}")
    except discord.HTTPException as error:
        print(f"DM failed: {error}")


# ==================================================
# REVOCATION SYSTEM
# ==================================================

class RevokeModal(discord.ui.Modal):

    def __init__(self, action_id):
        super().__init__(title="Revoke Management Action")
        self.action_id = action_id

        self.reason = discord.ui.TextInput(
            label="Reason for revocation",
            placeholder="Enter the reason...",
            min_length=3,
            max_length=500,
            style=discord.TextStyle.paragraph
        )

        self.add_item(self.reason)

    async def on_submit(self, interaction):

        row = get_action(self.action_id)

        if row is None or row["revoked"]:
            await interaction.response.send_message(
                "This action has already been revoked.",
                ephemeral=True
            )
            return

        if not can_revoke(interaction, row):
            await interaction.response.send_message(
                "You do not have permission.",
                ephemeral=True
            )
            return

        if interaction.guild is None or interaction.guild.id != row["guild_id"]:
            await interaction.response.send_message(
                "This action belongs to another server.",
                ephemeral=True
            )
            return

        member = interaction.guild.get_member(row["member_id"])

        if member is None:
            try:
                member = await interaction.guild.fetch_member(
                    row["member_id"]
                )
            except discord.NotFound:
                await interaction.response.send_message(
                    "Member not found. Their roles cannot be restored.",
                    ephemeral=True
                )
                return

        managed = (
            SUPPORT_MANAGED
            if row["department"] == "support"
            else TRAINING_MANAGED
        )

        previous_roles = set(json.loads(row["before_roles"]))

        restored_roles = [
            role for role in member.roles
            if role.id not in managed
        ]

        for role_id in previous_roles:
            role = interaction.guild.get_role(role_id)

            if role is not None:
                restored_roles.append(role)

        try:
            await member.edit(
                roles=restored_roles,
                reason=f"Action {self.action_id} revoked."
            )

        except discord.Forbidden:
            await interaction.response.send_message(
                "I cannot restore the roles. Check my Manage Roles permission.",
                ephemeral=True
            )
            return

        except discord.HTTPException as error:
            await interaction.response.send_message(
                f"Role restoration failed: {error}",
                ephemeral=True
            )
            return

        if not mark_revoked(
            self.action_id,
            interaction.user.id,
            str(self.reason)
        ):
            await interaction.response.send_message(
                "This action was already revoked.",
                ephemeral=True
            )
            return

        await interaction.response.send_message(
            f"Action #{self.action_id} successfully revoked.",
            ephemeral=True
        )

        embed = discord.Embed(
            title="Management Action Revoked",
            color=discord.Color.green(),
            timestamp=datetime.now(timezone.utc)
        )

        embed.add_field(
            name="Member",
            value=member.mention,
            inline=True
        )

        embed.add_field(
            name="Revoked By",
            value=interaction.user.mention,
            inline=True
        )

        embed.add_field(
            name="Original Action",
            value=row["action"].title(),
            inline=True
        )

        embed.add_field(
            name="Reason",
            value=str(self.reason),
            inline=False
        )

        embed.set_footer(
            text=f"Action ID: {self.action_id}"
        )

        await send_announcement_and_log(
            row["action"],
            embed
        )

        await send_dm(member, embed)


class RevokeButton(discord.ui.Button):

    def __init__(self, action_id):
        super().__init__(
            label="Revoke Action",
            style=discord.ButtonStyle.danger,
            custom_id=f"rrp_revoke:{action_id}"
        )
        self.action_id = action_id

    async def callback(self, interaction):

        row = get_action(self.action_id)

        if row is None or row["revoked"]:
            await interaction.response.send_message(
                "This action is already revoked.",
                ephemeral=True
            )
            return

        if not can_revoke(interaction, row):
            await interaction.response.send_message(
                "You do not have permission to revoke this action.",
                ephemeral=True
            )
            return

        await interaction.response.send_modal(
            RevokeModal(self.action_id)
        )


class RevokeView(discord.ui.View):

    def __init__(self, action_id):
        super().__init__(timeout=None)
        self.add_item(RevokeButton(action_id))


# ==================================================
# MAIN ACTION HANDLER
# ==================================================

async def process_action(
    interaction,
    member,
    reason,
    department,
    action
):

    if not can_use(interaction, department, action):
        await interaction.response.send_message(
            "You do not have permission to use this command.",
            ephemeral=True
        )
        return

    if member.bot:
        await interaction.response.send_message(
            "You cannot use this command on a bot.",
            ephemeral=True
        )
        return

    if interaction.guild is None:
        await interaction.response.send_message(
            "This command can only be used in a server.",
            ephemeral=True
        )
        return

    managed = (
        SUPPORT_MANAGED
        if department == "support"
        else TRAINING_MANAGED
    )

    before_roles = [
        role.id for role in member.roles
        if role.id in managed
    ]

    try:
        new_roles = calculate_roles(
            member,
            department,
            action
        )

        await member.edit(
            roles=new_roles,
            reason=f"{department} {action} by {interaction.user}: {reason}"
        )

    except discord.Forbidden:
        await interaction.response.send_message(
            "I cannot update roles. Check my Manage Roles permission and role hierarchy.",
            ephemeral=True
        )
        return

    except discord.HTTPException as error:
        await interaction.response.send_message(
            f"Role update failed: {error}",
            ephemeral=True
        )
        return

    after_roles = [
        role.id for role in new_roles
        if role.id in managed
    ]

    action_id = save_action(
        interaction.guild.id,
        member.id,
        department,
        action,
        reason,
        interaction.user.id,
        before_roles,
        after_roles
    )

    embed = create_embed(
        f"{department.title()} {action.title()}",
        member,
        interaction.user,
        reason,
        department,
        action_id
    )

    view = RevokeView(action_id)

    # Warning actions automatically create an infraction thread.
    await send_announcement_and_log(
        action,
        embed,
        view,
        member=member,
        action_id=action_id
    )

    await send_dm(member, embed)

    await interaction.response.send_message(
        f"{department.title()} {action} completed for {member.mention}. "
        f"Action ID: `{action_id}`.",
        ephemeral=True
    )


# ==================================================
# SUPPORT COMMANDS
# ==================================================

@bot.tree.command(
    name="support-promotion",
    description="Promote a Support member."
)
@app_commands.describe(member="Member", reason="Reason")
async def support_promotion(interaction, member: discord.Member, reason: str):
    await process_action(
        interaction, member, reason, "support", "promotion"
    )


@bot.tree.command(
    name="support-warning",
    description="Issue a Support warning."
)
@app_commands.describe(member="Member", reason="Reason")
async def support_warning(interaction, member: discord.Member, reason: str):
    await process_action(
        interaction, member, reason, "support", "warning"
    )


@bot.tree.command(
    name="support-demote",
    description="Demote a Support member."
)
@app_commands.describe(member="Member", reason="Reason")
async def support_demote(interaction, member: discord.Member, reason: str):
    await process_action(
        interaction, member, reason, "support", "demotion"
    )


@bot.tree.command(
    name="support-removal",
    description="Remove a Support member."
)
@app_commands.describe(member="Member", reason="Reason")
async def support_removal(interaction, member: discord.Member, reason: str):
    await process_action(
        interaction, member, reason, "support", "removal"
    )


# ==================================================
# TRAINING COMMANDS
# ==================================================

@bot.tree.command(
    name="trainer-promotion",
    description="Promote a Training member."
)
@app_commands.describe(member="Member", reason="Reason")
async def trainer_promotion(interaction, member: discord.Member, reason: str):
    await process_action(
        interaction, member, reason, "training", "promotion"
    )


@bot.tree.command(
    name="trainer-warning",
    description="Issue a Training warning."
)
@app_commands.describe(member="Member", reason="Reason")
async def trainer_warning(interaction, member: discord.Member, reason: str):
    await process_action(
        interaction, member, reason, "training", "warning"
    )


@bot.tree.command(
    name="trainer-demotion",
    description="Demote a Training member."
)
@app_commands.describe(member="Member", reason="Reason")
async def trainer_demotion(interaction, member: discord.Member, reason: str):
    await process_action(
        interaction, member, reason, "training", "demotion"
    )


@bot.tree.command(
    name="trainer-removal",
    description="Remove a Training member."
)
@app_commands.describe(member="Member", reason="Reason")
async def trainer_removal(interaction, member: discord.Member, reason: str):
    await process_action(
        interaction, member, reason, "training", "removal"
    )


# ==================================================
# EVENTS
# ==================================================

@bot.event
async def on_ready():
    print(f"Logged in as {bot.user}")
    print("RRP Management Bot is online.")


# ==================================================
# START BOT
# ==================================================

if not TOKEN:
    raise RuntimeError(
        "DISCORD_TOKEN environment variable is missing."
    )

bot.run(TOKEN)
