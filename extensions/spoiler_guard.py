import asyncio
import discord
from discord import app_commands
from discord.ext import commands, tasks
import config

from . import base_cog
from extensions import _date_parser

import datetime
import icalendar
import uuid

class EnableDisableSpoilerGuard(base_cog.Cog):
    db_structure = """
CREATE TABLE IF NOT EXISTS "spoiler_channels" (
	"id"	  INTEGER NOT NULL UNIQUE,
	"guild"	  INTEGER NOT NULL,
	"channel" INTEGER NOT NULL,
	"last_message" INTEGER,
	PRIMARY KEY("id" AUTOINCREMENT)
);
"""
    @app_commands.command(
        name="guard_spoilers",
        description="Mask last message in this thread's preview."
    )
    async def enable(
        self,
        interaction: discord.Interaction,
    ):
        channel = interaction.channel
        if not isinstance(channel, (discord.Thread, discord.ForumChannel)):
            await interaction.response.send_message(
                f"This action is only supported in threads.",
                ephemeral=True
            )
            return
        # Check if a matching row already exists
        cursor = self.bot.dbconn.execute(
            "SELECT id FROM spoiler_channels WHERE guild=? AND channel=?",
            (interaction.guild_id, channel.id)
        )
        if (row := cursor.fetchone()):
            await interaction.response.send_message(
                f"Spoiler guard already enabled for {channel.mention}."
            )
        else:
            self.bot.dbconn.execute(
                "INSERT INTO spoiler_channels (guild, channel) VALUES (?, ?)",
                (interaction.guild_id, channel.id)
            )
            self.bot.dbconn.commit()
            await interaction.response.send_message(
                f"Spoiler guard enabled for {channel.mention}."
            )
    
    @app_commands.command(
        name="unguard_spoilers",
        description="Disable spoiler masking for this thread."
    )
    async def disable(
        self,
        interaction: discord.Interaction,
    ):
        channel = interaction.channel
        if not isinstance(channel, (discord.Thread, discord.ForumChannel)):
            await interaction.response.send_message(
                f"This action is only supported in threads.",
                ephemeral=True
            )
            return
        cursor = self.bot.dbconn.execute(
            "DELETE FROM spoiler_channels WHERE guild=? AND channel=?",
            (interaction.guild_id, channel.id)
        )
        # Confirm with the user if the deletion was succesful
        if cursor.rowcount:
            await interaction.response.send_message(f"Spoiler guard disabled for {channel.mention}.")
        else:
            await interaction.response.send_message(f"No spoiler guard enabled for {channel.mention}.", ephemeral=True)


class SpoilerGuard(base_cog.Cog):
    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        channel = message.channel
        guild = message.guild
        # Exit early for a bunch of edge cases
        if (
            guild is None # we're in DMs
            or not isinstance(channel, (discord.Thread, discord.ForumChannel))
            or message.author == self.bot.user # don't get stuck in an infinite loop
        ):
            return

        # Check if this channel is marked for guarding
        cursor = self.bot.dbconn.execute(
            "SELECT id, last_message FROM spoiler_channels WHERE guild=? AND channel=?",
            (guild.id, channel.id)
        )
        if (row := cursor.fetchone()):
            # Send a guarding message
            new_message = await channel.send(
                f"Spoiler thread! Enter at your own risk."
            )
            self.bot.dbconn.execute(
                "UPDATE spoiler_channels SET last_message=? WHERE guild=? AND channel=?",
                (new_message.id, guild.id, channel.id)
            )

            # Delete the old message (if it exists)
            old_message_id = row["last_message"]
            if old_message_id is not None:
                try:
                    old_message = await channel.fetch_message(old_message_id)
                    await old_message.delete()
                except discord.errors.NotFound:
                    # Message was deleted already
                    pass


async def setup(bot):
    await bot.add_cog(EnableDisableSpoilerGuard(bot))
    await bot.add_cog(SpoilerGuard(bot))