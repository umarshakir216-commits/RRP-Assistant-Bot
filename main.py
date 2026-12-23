
import os
import discord
from discord import app_commands
from discord.ext import commands
from datetime import datetime, timezone

# ==========================================
# RRP SUPPORT MANAGEMENT BOT
# ==========================================

TOKEN = os.getenv("DISCORD_TOKEN")

# ==========================================
# CHANNELS
# ==========================================

PROMOTION_CHANNEL = 1563964879755411459
ANNOUNCEMENT_CHANNEL = 1563964879755411460
LOG_CHANNEL = 1564237812209819768

# ==========================================
# PERMISSIONS
# ==========================================

SUPPORT_SUPERVISOR = 1574017512289468476

# ==========================================
# SUPPORT RANKS (HIGHEST TO LOWEST)
# ==========================================

SUPPORT_RANKS = [
    1574017512289468476,  # Support Supervisor
    1574017571144073216,  # Support Head
    1574017707274150040,  # Senior Support
    1574017763351986196   # Junior Support
]

JUNIOR_EXTRA_ROLE = 1574002457774661713

# ==========================================
# WARNING ROLES
# ==========================================

WARNING_1 = 1574028134024740864
WARNING_2 = 1574028090978598992

# ==========================================
# BOT SETUP
# ==========================================

intents = discord.Intents.default()
intents.members = True

bot = commands.Bot(
    command_prefix="!",
    intents=intents
)


# ==========================================
# GENERAL FUNCTIONS
# ==========================================

def timestamp():
    return datetime.now(timezone.utc).strftime("%d %B %Y | %H:%M UTC")


def get_role(guild, role_id):
    role = guild.get_role(role_id)
    if role is None:
        raise ValueError(f"Role ID {role_id} was not found.")
    return role


def get_member_rank(member):
    ranks = [
        role for role in member.roles
        if role.id in SUPPORT_RANKS
    ]

    if len(ranks) != 1:
        return None

    return ranks[0]


async def update_rank(member, new_rank):
    guild = member.guild

    old_roles = [
        get_role(guild, role_id)
        for role_id in SUPPORT_RANKS
        if any(role.id == role_id for role in member.roles)
    ]

    if old_roles:
        await member.remove_roles(
            *old_roles,
            reason="RRP Support Department rank update"
        )

    if new_rank:
        await member.add_roles(
            new_rank,
            reason="RRP Support Department rank update"
        )


async def remove_junior_roles(member):
    guild = member.guild

    junior = guild.get_role(1574017763351986196)
    extra = guild.get_role(JUNIOR_EXTRA_ROLE)

    roles_to_remove = [
        role for role in [junior, extra]
        if role and role in member.roles
    ]

    if roles_to_remove:
        await member.remove_roles(
            *roles_to_remove,
            reason="RRP Support Department demotion/removal"
        )


async def remove_warnings(member):
    guild = member.guild

    roles = [
        role for role in [
            guild.get_role(WARNING_1),
            guild.get_role(WARNING_2)
        ]
        if role and role in member.roles
    ]

    if roles:
        await member.remove_roles(
            *roles,
            reason="RRP warning reset"
        )


async def send_dm(member, embed):
    try:
        await member.send(embed=embed)
        return True
    except discord.Forbidden:
        return False


async def send_announcement(guild, channel_id, embed):
    channel = guild.get_channel(channel_id)

    if channel:
        await channel.send(embed=embed)


async def send_log(guild, embed):
    channel = guild.get_channel(LOG_CHANNEL)

    if channel:
        await channel.send(embed=embed)


def create_embed(title, member, issuer, reason, color):
    embed = discord.Embed(
        title=title,
        color=color,
        timestamp=datetime.now(timezone.utc)
    )

    embed.add_field(
        name="Member",
        value=f"{member.mention}\n`{member.id}`",
        inline=False
    )

    embed.add_field(
        name="Reason",
        value=reason,
        inline=False
    )

    embed.add_field(
        name="Issuer",
        value=issuer.mention,
        inline=False
    )

    embed.add_field(
        name="Date",
        value=timestamp(),
        inline=False
    )

    embed.set_footer(text="RRP Support Management")

    return embed


# ==========================================
# COMMAND PERMISSION CHECK
# ==========================================

async def is_authorized(interaction: discord.Interaction):

    if not interaction.guild:
        return False

    if interaction.user.guild_permissions.administrator:
        return True

    return any(
        role.id == SUPPORT_SUPERVISOR
        for role in interaction.user.roles
    )


# ==========================================
# 1. SUPPORT PROMOTION
# ==========================================

@bot.tree.command(
    name="support-promotion",
    description="Promote a Support Department member."
)
@app_commands.guild_only()
@app_commands.check(is_authorized)
@app_commands.describe(
    member="Member to promote",
    reason="Reason for promotion"
)
async def support_promotion(
    interaction: discord.Interaction,
    member: discord.Member,
    reason: str
):

    await interaction.response.defer(ephemeral=True)

    current = get_member_rank(member)

    if not current:
        return await interaction.followup.send(
            "Member must have exactly one Support Department rank.",
            ephemeral=True
        )

    index = SUPPORT_RANKS.index(current.id)

    if index == 0:
        return await interaction.followup.send(
            "This member already has the highest Support Department rank.",
            ephemeral=True
        )

    new_rank = get_role(
        interaction.guild,
        SUPPORT_RANKS[index - 1]
    )

    await update_rank(member, new_rank)

    embed = create_embed(
        "⬆️ Support Promotion",
        member,
        interaction.user,
        reason,
        discord.Color.green()
    )

    embed.add_field(
        name="Previous Rank",
        value=current.mention,
        inline=True
    )

    embed.add_field(
        name="New Rank",
        value=new_rank.mention,
        inline=True
    )

    await send_announcement(
        interaction.guild,
        PROMOTION_CHANNEL,
        embed
    )

    await send_log(interaction.guild, embed)

    await interaction.followup.send(
        f"Successfully promoted {member.mention} to {new_rank.mention}.",
        ephemeral=True
    )


# ==========================================
# 2. SUPPORT WARNING
# ==========================================

@bot.tree.command(
    name="support-warning",
    description="Issue a warning to a Support Department member."
)
@app_commands.guild_only()
@app_commands.check(is_authorized)
@app_commands.describe(
    member="Member receiving the warning",
    reason="Reason for warning"
)
async def support_warning(
    interaction: discord.Interaction,
    member: discord.Member,
    reason: str
):

    await interaction.response.defer(ephemeral=True)

    guild = interaction.guild

    warning1 = get_role(guild, WARNING_1)
    warning2 = get_role(guild, WARNING_2)

    current = get_member_rank(member)

    if not current:
        return await interaction.followup.send(
            "Member must have exactly one Support Department rank.",
            ephemeral=True
        )

    has_warning1 = warning1 in member.roles
    has_warning2 = warning2 in member.roles

    # FIRST WARNING

    if not has_warning1 and not has_warning2:

        await member.add_roles(
            warning1,
            reason=reason
        )

        warning_number = "Warning 1"

        result = "First warning issued."

    # SECOND WARNING

    elif has_warning1 and not has_warning2:

        await member.add_roles(
            warning2,
            reason=reason
        )

        warning_number = "Warning 2"

        result = "Second warning issued."

    # THIRD WARNING

    else:

        index = SUPPORT_RANKS.index(current.id)

        # Remove warning roles
        await remove_warnings(member)

        if index == len(SUPPORT_RANKS) - 1:

            # Junior Support: remove both roles
            await remove_junior_roles(member)

            new_rank_text = "Removed from Support Department"

        else:

            # Demote one rank
            new_rank = get_role(
                guild,
                SUPPORT_RANKS[index + 1]
            )

            await update_rank(member, new_rank)

            new_rank_text = new_rank.mention

        warning_number = "Warning 3"

        result = f"Third warning issued. Automatic demotion: {new_rank_text}"

    # WARNING EMBED

    embed = create_embed(
        f"⚠️ Support {warning_number}",
        member,
        interaction.user,
        reason,
        discord.Color.orange()
    )

    embed.add_field(
        name="Result",
        value=result,
        inline=False
    )

    # Announcement
    await send_announcement(
        guild,
        ANNOUNCEMENT_CHANNEL,
        embed
    )

    # Staff log
    await send_log(guild, embed)

    # DM
    dm_success = await send_dm(member, embed)

    await interaction.followup.send(
        f"Successfully issued {warning_number} to {member.mention}.\n"
        f"DM sent: {'Yes' if dm_success else 'No (DMs unavailable)'}",
        ephemeral=True
    )


# ==========================================
# 3. SUPPORT DEMOTION
# ==========================================

@bot.tree.command(
    name="support-demote",
    description="Demote a Support Department member."
)
@app_commands.guild_only()
@app_commands.check(is_authorized)
@app_commands.describe(
    member="Member to demote",
    reason="Reason for demotion"
)
async def support_demote(
    interaction: discord.Interaction,
    member: discord.Member,
    reason: str
):

    await interaction.response.defer(ephemeral=True)

    guild = interaction.guild

    current = get_member_rank(member)

    if not current:
        return await interaction.followup.send(
            "Member must have exactly one Support Department rank.",
            ephemeral=True
        )

    index = SUPPORT_RANKS.index(current.id)

    if index == len(SUPPORT_RANKS) - 1:

        # Junior Support demotion
        await remove_junior_roles(member)

        new_rank_text = "Removed from Support Department"

    else:

        new_rank = get_role(
            guild,
            SUPPORT_RANKS[index + 1]
        )

        await update_rank(member, new_rank)

        new_rank_text = new_rank.mention

    embed = create_embed(
        "⬇️ Support Demotion",
        member,
        interaction.user,
        reason,
        discord.Color.orange()
    )

    embed.add_field(
        name="Previous Rank",
        value=current.mention,
        inline=True
    )

    embed.add_field(
        name="New Rank",
        value=new_rank_text,
        inline=True
    )

    await send_announcement(
        guild,
        ANNOUNCEMENT_CHANNEL,
        embed
    )

    await send_log(guild, embed)

    dm_success = await send_dm(member, embed)

    await interaction.followup.send(
        f"Successfully demoted {member.mention}.\n"
        f"DM sent: {'Yes' if dm_success else 'No (DMs unavailable)'}",
        ephemeral=True
    )


# ==========================================
# 4. SUPPORT REMOVAL
# ==========================================

@bot.tree.command(
    name="support-removal",
    description="Remove a member from the Support Department."
)
@app_commands.guild_only()
@app_commands.check(is_authorized)
@app_commands.describe(
    member="Member to remove",
    reason="Reason for removal"
)
async def support_removal(
    interaction: discord.Interaction,
    member: discord.Member,
    reason: str
):

    await interaction.response.defer(ephemeral=True)

    guild = interaction.guild

    current_roles = [
        get_role(guild, role_id)
        for role_id in SUPPORT_RANKS
        if any(role.id == role_id for role in member.roles)
    ]

    if not current_roles:
        return await interaction.followup.send(
            "This member does not have a Support Department rank.",
            ephemeral=True
        )

    # Remove all support ranks
    await member.remove_roles(
        *current_roles,
        reason=reason
    )

    # Remove additional role if Junior Support
    if any(
        role.id == 1574017763351986196
        for role in current_roles
    ):
        extra = guild.get_role(JUNIOR_EXTRA_ROLE)

        if extra and extra in member.roles:
            await member.remove_roles(
                extra,
                reason=reason
            )

    # Remove warning roles too
    await remove_warnings(member)

    embed = create_embed(
        "❌ Support Department Removal",
        member,
        interaction.user,
        reason,
        discord.Color.red()
    )

    embed.add_field(
        name="Removed Ranks",
        value=", ".join(role.name for role in current_roles),
        inline=False
    )

    await send_announcement(
        guild,
        ANNOUNCEMENT_CHANNEL,
        embed
    )

    await send_log(guild, embed)

    dm_success = await send_dm(member, embed)

    await interaction.followup.send(
        f"Successfully removed {member.mention} from the Support Department.\n"
        f"DM sent: {'Yes' if dm_success else 'No (DMs unavailable)'}",
        ephemeral=True
    )


# ==========================================
# ERROR HANDLING
# ==========================================

@bot.tree.error
async def on_app_command_error(
    interaction: discord.Interaction,
    error: app_commands.AppCommandError
):

    if isinstance(error, app_commands.CheckFailure):
        message = "You do not have permission to use this command."

    elif isinstance(error, app_commands.CommandInvokeError):
        print(f"Command error: {error.original}")
        message = (
            "An error occurred while processing this command. "
            "Check bot permissions and role hierarchy."
        )

    else:
        print(f"Error: {error}")
        message = "An unexpected error occurred."

    if interaction.response.is_done():
        await interaction.followup.send(
            message,
            ephemeral=True
        )
    else:
        await interaction.response.send_message(
            message,
            ephemeral=True
        )


# ==========================================
# BOT STARTUP
# ==========================================

@bot.event
async def on_ready():

    try:
        synced = await bot.tree.sync()

        print("--------------------------------")
        print(f"Bot Online: {bot.user}")
        print(f"Commands Synced: {len(synced)}")
        print("--------------------------------")

    except Exception as error:
        print(f"Command sync error: {error}")


if not TOKEN:
    raise RuntimeError("DISCORD_TOKEN environment variable is missing.")

bot.run(TOKEN)
